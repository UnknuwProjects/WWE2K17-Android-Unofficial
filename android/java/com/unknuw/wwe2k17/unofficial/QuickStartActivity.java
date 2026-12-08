// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the plain-Java start screen (round 89).
//
// The native launcher (LauncherActivity + liblauncher.so) never opens on
// the player's phone: four builds in a row close at once with no log at
// all, which points at the native library dying while it loads, before
// SDL_main or onCreate can write anything. This activity is the bypass
// for that: a plain Activity that loads no native library at all, reads
// the saved game file and settings, builds the same arguments the native
// launcher's Play() builds, and starts GameActivity with the intent
// protocol it already speaks. It is the LAUNCHER activity while the
// native launcher is unproven; LauncherActivity stays in the app,
// untouched, so the native launcher can come back by flipping the
// manifest.
//
// A cold tap of the icon goes straight into the game when a game file is
// already picked. This activity only stops on a small start screen when
// something needs the player: no game file picked yet (pick one, then
// PLAY), a file move left unfinished, or a return from the game (quit, or
// a restart it did not ask for). A settings restart (EXTRA_RESTART_GAME)
// plays again at once, exactly like the native launcher's
// restart_play.txt auto-PLAY.
//
// What it does NOT do (the native launcher's UI is gone for this build):
// pick a driver or a DLC pack, change settings, edit the touch layout,
// move mods, or check for updates. The saved values are used as they
// are; the game reads its settings at start, so a hand-edited
// 0/WWE2K17/launcher_settings.txt takes effect at the next PLAY.
package com.unknuw.wwe2k17.unofficial;

import android.app.Activity;
import android.app.ActivityManager;
import android.app.ApplicationExitInfo;
import android.content.Intent;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.util.Log;
import android.view.Gravity;
import android.view.ViewGroup;
import android.widget.Button;
import android.widget.LinearLayout;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Date;
import java.util.List;
import java.util.Locale;

public class QuickStartActivity extends Activity {
    private static final String TAG = "wwe2k17";
    private static final int REQ_GAME = 7201;

    private File filesDir;
    private QuickStartSettings settings;
    private String gameAddress;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        // First thing this activity does (see writeQuickStartMarker below): one timestamped line
        // in logs/quickstart.txt, before anything else in onCreate can run. super.onCreate stays
        // first — the framework requires it; this is the first statement of our own code.
        writeQuickStartMarker();
        Lang.init(this);
        Lang.refresh();
        // The icon tapped while a game runs brings that game forward; a second start here would only start a second
        // game over it. The process ends here, so nothing else in this activity runs.
        if (!getIntent().getBooleanExtra(GameActivity.EXTRA_FROM_GAME, false) && gameProcessAlive()) {
            Log.i(TAG, "quick start: the game is running, bringing it forward");
            startActivity(new Intent(this, GameActivity.class).putExtra(GameActivity.EXTRA_BRING_BACK, true));
            finish();
            overridePendingTransition(0, 0);
            android.os.Process.killProcess(android.os.Process.myPid());
            return;
        }
        // First-start setup, before anything else reads the folder. One guard for all three: any of them throwing
        // here kills the app before the game starts, with no launcher.log to show for it — so a failure only logs
        // and the start carries on without it. (The same guard LauncherActivity.onCreate uses.)
        try {
            writeLastGameExit();  // before the game starts (the native launcher reads the file at its start)
            writeLastLauncherExit();
            UserFolder.migrateIfNeeded(this);  // first-start setup of 0/WWE2K17
        } catch (Throwable t) {
            Log.w(TAG, "quick start: first-start setup failed, carrying on without it", t);
        }
        filesDir = UserFolder.homeDir(this);
        settings = QuickStartSettings.load(new File(filesDir, "launcher_settings.txt"));
        // The seed files the game reads from the cache folder (the shader seed, the pipeline seeds, the Indonesian
        // payload, the music slot map): the native launcher installs them at its start and before PLAY. Without
        // this the bypass would play in English even with language "id", because the payload is never installed.
        try {
            ensureSeedFiles();
        } catch (Throwable t) {
            Log.w(TAG, "quick start: seed install failed, the game starts without it", t);
        }
        // The startup checks the native launcher's App::Init runs before Play.
        String bootNote = startupChecks();
        gameAddress = readGameAddress();
        boolean restart = savedInstanceState == null
                && getIntent().getBooleanExtra(GameActivity.EXTRA_RESTART_GAME, false);
        boolean fromGame = getIntent().getBooleanExtra(GameActivity.EXTRA_FROM_GAME, false);
        String moving = UserFolder.moving(this);
        if (restart && gameAddress != null) {
            play();  // the settings panel asked to come back: play again at once, no screen
            return;
        }
        if (!fromGame && savedInstanceState == null && moving == null && gameAddress != null) {
            play();  // a cold tap with a game file picked: straight into the game
            return;
        }
        String status;
        if (restart) {
            status = Lang.t("The settings restart needs a game file first.",
                    "Restart pengaturan butuh file game dulu.");
        } else if (moving != null) {
            // A move the native launcher started and never finished: the game data is half moved, so PLAY stays
            // off. This activity cannot finish the move (no move UI or thread here); the full launcher does.
            status = Lang.t("A file move did not finish. PLAY is off until it does — the full launcher finishes it.",
                    "Pemindahan file belum selesai. MAIN nonaktif sampai selesai — launcher lengkap yang menyelesaikannya.");
        } else if (gameAddress == null) {
            status = Lang.t("No game file picked yet. Pick your game file, then PLAY.",
                    "Belum ada file game yang dipilih. Pilih file game dulu, lalu MAIN.");
        } else {
            status = Lang.t("Back from the game. Tap PLAY to go again.",
                    "Kembali dari game. Ketuk MAIN untuk bermain lagi.");
        }
        if (bootNote != null) status = bootNote + "\n\n" + status;
        showStartScreen(status);
    }

    @Override
    protected void onDestroy() {
        super.onDestroy();
        // A fresh process for the next start. When finishing, leave a clean-exit marker before the self-kill: the
        // kill reads as REASON_SIGNALED, the same reason a signal from anything else reads as, so without this the
        // next launch cannot tell a clean finish from a kill (see writeLastLauncherExit).
        if (isFinishing()) {
            try {
                File logs = new File(filesDir(), "logs");
                if (logs.isDirectory() || logs.mkdirs()) {
                    try (OutputStream out = new FileOutputStream(new File(logs, "clean_exit.txt"))) {
                        out.write("clean exit\n".getBytes(StandardCharsets.UTF_8));
                    }
                }
            } catch (Exception e) {
                Log.w(TAG, "could not write the clean-exit marker", e);
            }
            android.os.Process.killProcess(android.os.Process.myPid());
        }
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        if (requestCode != REQ_GAME) return;
        if (resultCode != RESULT_OK || data == null || data.getData() == null) {
            showStartScreen(Lang.t("Pick cancelled. Pick your game file, then PLAY.",
                    "Pemilihan dibatalkan. Pilih file game dulu, lalu MAIN."));
            return;
        }
        Uri uri = data.getData();
        if (!gameFileUsable(uri)) {
            showStartScreen(Lang.t("That file cannot be opened. Pick another one.",
                    "File itu tidak bisa dibuka. Pilih yang lain."));
            return;
        }
        // The native launcher stores the picked URI the same way (game_address.txt, one trailing newline) and
        // passes it to GameActivity, which opens the file itself. The pick uses the same intent and flags as
        // the native launcher's jPickGame, so the URI permission behaves the same in both launchers.
        gameAddress = uri.toString();
        writeText(new File(filesDir, "game_address.txt"), gameAddress + "\n");
        play();  // picked to play: go straight in
    }

    // The native launcher's Play(), without the UI: the same arguments, in the same order, with the same trial
    // markers. GameActivity appends --user_data_root, --cache_root, --wwe2k17_photo_dir and the driver folders.
    private void play() {
        if (gameAddress == null) {
            showStartScreen(Lang.t("Pick your game file first.",
                    "Pilih file game dulu."));
            return;
        }
        List<String> args = settings.gameArgs();
        // "@GAME_FD@" must stay this exact string: GameActivity.getArguments() replaces it with the fd it opens
        // itself (see its GAME_FD_TOKEN).
        args.add("--game_data_root=@GAME_FD@");
        // A custom driver: its trial file goes before PLAY (the game deletes it after 600 drawn frames), and the
        // driver arguments with it. No trial when the pack has no library to name: the phone's driver runs instead.
        File driversDir = new File(getFilesDir(), "drivers");
        if (!settings.driver.isEmpty()
                && !QuickStartSettings.driverLibrary(new File(driversDir, settings.driver)).isEmpty()) {
            File trial = new File(filesDir, "driver_trial");
            if (writeText(trial, settings.driver + "\n")) {
                args.addAll(settings.driverArgs(driversDir, trial));
            }
        }
        // The boot trial: GameActivity deletes this file when the player quits cleanly, so a file still here at
        // the next start means the game never got to quit. Its content names the suspects at this PLAY: the driver
        // in use, and how many DLC packs are waiting in the inbox.
        File bootTrial = new File(filesDir, "boot_trial");
        String bootContext = "driver=" + (settings.driver.isEmpty() ? "phone" : settings.driver)
                + " dlc_pending=" + countDlcInbox();
        if (writeText(bootTrial, bootContext + "\n")) {
            args.add("--wwe2k17_boot_trial=" + bootTrial.getAbsolutePath());
        }
        Intent i = new Intent(this, GameActivity.class)
                .putExtra(GameActivity.EXTRA_ARGS, args.toArray(new String[0]))
                .putExtra(GameActivity.EXTRA_GAME_URI, gameAddress)
                .putExtra(GameActivity.EXTRA_TOUCH, new int[]{
                        settings.touchMode, settings.touchSize, settings.touchOpacity,
                        settings.touchVibrate ? 1 : 0});
        startActivity(i);
        finish();
        overridePendingTransition(0, 0);
    }

    private void pickGame() {
        Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
        startActivityForResult(i, REQ_GAME);
    }

    // A driver trial left behind means the last run with a custom driver never drew 600 frames: back to the
    // phone's driver. (A quit in the first 10 seconds leaves it too — conservative by design: the player picks
    // the driver again.) A boot trial left behind means the last game run never quit cleanly: GameActivity
    // deletes it on every clean exit, so the game died after PLAY or Android killed it. A chosen driver whose
    // folder is gone (deleted) is no choice. Returns the boot-trial note, if any, for the start screen.
    private String startupChecks() {
        String driverNote = null;
        String bootNote = null;
        File driverTrial = new File(filesDir, "driver_trial");
        if (driverTrial.isFile()) {
            driverTrial.delete();
            if (!settings.driver.isEmpty()) {
                Log.i(TAG, "quick start: driver trial left: " + settings.driver
                        + " never got going, back to the phone's driver");
                settings.driver = "";
                settings.save(new File(filesDir, "launcher_settings.txt"));
                driverNote = Lang.t("The last driver did not start: back to the phone's driver.",
                        "Driver terakhir tidak jalan: kembali ke driver bawaan HP.");
            }
        }
        File bootTrial = new File(filesDir, "boot_trial");
        if (bootTrial.isFile()) {
            String trial = readText(bootTrial);
            bootTrial.delete();
            if (trial != null) {
                trial = trial.trim();
                Log.i(TAG, "quick start: boot trial left (" + (trial.isEmpty() ? "?" : trial)
                        + "): the last game run never quit cleanly");
                bootNote = Lang.t("The last game run ended without a clean quit.",
                        "Game terakhir berakhir tanpa keluar bersih.");
            }
        }
        if (!settings.driver.isEmpty()
                && !new File(new File(getFilesDir(), "drivers"), settings.driver).isDirectory()) {
            Log.i(TAG, "quick start: the chosen driver folder is gone: back to the phone's driver");
            settings.driver = "";
            settings.save(new File(filesDir, "launcher_settings.txt"));
        }
        if (driverNote != null && bootNote != null) return driverNote + "\n" + bootNote;
        if (driverNote != null) return driverNote;
        return bootNote;
    }

    // The seed files the game reads from the cache folder (saves/cache), installed from the APK's assets — the
    // same install the native launcher's EnsureSeedFiles() runs at its start and before PLAY (see
    // src/launcher_mobile/seed_files.h for the rules: write via .part, verify, rename, so an interrupted
    // install never leaves a half file for the game to read). A seed the APK does not have is not an error
    // here: the game picture stays black without the shader seed, and the game plays in English without the
    // Indonesian payload — the start screen says neither; the log says both.
    private void ensureSeedFiles() {
        File cache = UserFolder.cache(this);
        installSeed(cache, "shader_seed.bin", InstallKind.SHADER_SEED);
        installSeed(cache, "pipelines_seed.w12p", InstallKind.IF_DIFFERENT);
        installSeed(cache, "declarations_seed.w12d", InstallKind.IF_DIFFERENT);
        installSeed(cache, "indonesian_strings.bin", InstallKind.INDONESIAN);
        installSeed(cache, "music_slots.txt", InstallKind.MUSIC_SLOTS);
    }

    private enum InstallKind { SHADER_SEED, IF_DIFFERENT, INDONESIAN, MUSIC_SLOTS }

    private void installSeed(File cache, String name, InstallKind kind) {
        byte[] asset;
        try (InputStream in = getAssets().open(name)) {
            asset = readAll(in);
        } catch (Exception e) {
            Log.i(TAG, "seed files: " + name + " not in this build");
            return;
        }
        String note;
        switch (kind) {
            case SHADER_SEED:
                if (!isSeed(asset)) {
                    note = "shader_seed.bin in this build is not a seed file (bad magic): ignored";
                    break;
                }
                note = installIfDifferent(cache, name, asset, true);
                break;
            case INDONESIAN:
                if (asset.length < 16 || !startsWith(asset, "INDOSTR1")) {
                    note = "indonesian_strings.bin in this build is not an Indonesian payload (bad magic): ignored";
                    break;
                }
                note = installIfDifferent(cache, name, asset, false);
                break;
            case MUSIC_SLOTS:
                if (!startsWith(asset, "# WWE 2K17 music slot map")) {
                    note = "music_slots.txt in this build is not the WWE 2K17 music slot map (bad header): ignored";
                    break;
                }
                note = installIfDifferent(cache, name, asset, false);
                break;
            default:
                note = installIfDifferent(cache, name, asset, false);
                break;
        }
        Log.i(TAG, "seed files: " + note);
    }

    // The shader seed is reinstalled only when its tag differs from the asset's (the first 8 bytes carry the
    // magic + the converter tag); the other seeds are reinstalled when their bytes differ.
    private String installIfDifferent(File cache, String name, byte[] asset, boolean tagOnly) {
        File target = new File(cache, name);
        if (target.isFile()) {
            byte[] installed = readFile(target);
            if (installed != null) {
                if (tagOnly) {
                    if (installed.length >= 8 && asset.length >= 8
                            && Arrays.equals(Arrays.copyOf(installed, 8), Arrays.copyOf(asset, 8))) {
                        return "shader seed already installed";
                    }
                } else if (Arrays.equals(installed, asset)) {
                    return name + " already installed";
                }
            }
        }
        if (!cache.isDirectory() && !cache.mkdirs()) return "could not write " + name;
        if (!writeViaPart(target, asset)) return "could not write " + name;
        return tagOnly ? "shader seed installed" : name + " installed";
    }

    private boolean writeViaPart(File target, byte[] data) {
        File part = new File(target.getAbsolutePath() + ".part");
        try (OutputStream out = new FileOutputStream(part)) {
            out.write(data);
            out.flush();
        } catch (Exception e) {
            return false;
        }
        if (!part.isFile() || part.length() != data.length) return false;
        return part.renameTo(target);
    }

    // The seed file's first 8 bytes: magic W2KS + the converter tag.
    private static boolean isSeed(byte[] data) {
        return data.length >= 8 && data[0] == 'W' && data[1] == '2' && data[2] == 'K' && data[3] == 'S';
    }

    private static boolean startsWith(byte[] data, String prefix) {
        byte[] p = prefix.getBytes(StandardCharsets.UTF_8);
        if (data.length < p.length) return false;
        for (int i = 0; i < p.length; i++) if (data[i] != p[i]) return false;
        return true;
    }

    private static byte[] readAll(InputStream in) throws java.io.IOException {
        ByteArrayOutputStream out = new ByteArrayOutputStream();
        byte[] buf = new byte[8192];
        int n;
        while ((n = in.read(buf)) >= 0) out.write(buf, 0, n);
        return out.toByteArray();
    }

    private static byte[] readFile(File file) {
        try (InputStream in = new FileInputStream(file)) {
            return readAll(in);
        } catch (Exception e) {
            return null;
        }
    }

    // The start screen: a title, one status line, PLAY, and the game-file picker. Nothing else — this activity
    // is a way into the game, not a launcher.
    private void showStartScreen(String status) {
        LinearLayout root = new LinearLayout(this);
        root.setOrientation(LinearLayout.VERTICAL);
        root.setGravity(Gravity.CENTER);
        root.setPadding(64, 64, 64, 64);
        root.setBackgroundColor(0xFF141414);
        TextView title = new TextView(this);
        title.setText("WWE 2K17");
        title.setTextSize(28);
        title.setTextColor(0xFFFFFFFF);
        title.setGravity(Gravity.CENTER);
        root.addView(title, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        TextView statusView = new TextView(this);
        statusView.setText(status);
        statusView.setTextSize(16);
        statusView.setTextColor(0xFFCCCCCC);
        statusView.setGravity(Gravity.CENTER);
        LinearLayout.LayoutParams statusParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        statusParams.topMargin = 32;
        statusParams.bottomMargin = 48;
        root.addView(statusView, statusParams);
        Button play = new Button(this);
        play.setText(Lang.t("PLAY", "MAIN"));
        play.setEnabled(gameAddress != null);
        play.setOnClickListener(v -> play());
        root.addView(play, new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT));
        Button pick = new Button(this);
        pick.setText(Lang.t("Pick game file", "Pilih file game"));
        pick.setOnClickListener(v -> pickGame());
        LinearLayout.LayoutParams pickParams = new LinearLayout.LayoutParams(
                ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT);
        pickParams.topMargin = 24;
        root.addView(pick, pickParams);
        setContentView(root);
    }

    private String readGameAddress() {
        String address = readText(new File(filesDir, "game_address.txt"));
        if (address == null || address.isEmpty()) return null;
        if (address.endsWith("\n")) address = address.substring(0, address.length() - 1);
        return address.isEmpty() ? null : address;
    }

    // How many DLC packs are waiting in the inbox (saves/dlc_inbox): regular files only.
    private int countDlcInbox() {
        File inbox = new File(UserFolder.saves(this), "dlc_inbox");
        File[] files = inbox.listFiles();
        if (files == null) return 0;
        int n = 0;
        for (File f : files) if (f.isFile()) n++;
        return n;
    }

    // The picked game file must open and seek, like the native launcher's jOpenFd check: the game reads the file
    // in place through the fd GameActivity opens, so a file that cannot seek is not usable.
    private boolean gameFileUsable(Uri uri) {
        try {
            ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(uri, "r");
            if (pfd == null) return false;
            try {
                android.system.Os.lseek(pfd.getFileDescriptor(), 0, android.system.OsConstants.SEEK_END);
                android.system.Os.lseek(pfd.getFileDescriptor(), 0, android.system.OsConstants.SEEK_SET);
            } catch (android.system.ErrnoException e) {
                Log.w(TAG, "quick start: " + uri + " cannot seek (" + e.getMessage() + "): not usable in place");
                pfd.close();
                return false;
            }
            pfd.close();
            return true;
        } catch (Exception e) {
            Log.w(TAG, "quick start: cannot open " + uri, e);
            return false;
        }
    }

    private boolean gameProcessAlive() { return processAlive(":game"); }

    private boolean processAlive(String suffix) {
        ActivityManager am = getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> running = am != null ? am.getRunningAppProcesses() : null;
        if (running == null) return false;
        for (ActivityManager.RunningAppProcessInfo p : running)
            if (p.processName != null && p.processName.endsWith(suffix)) return true;
        return false;
    }

    // How Android ended the last game process (":game") — a native crash, a low-memory kill, not responding,
    // killed... — into logs/last_game_exit.txt for the shared logs. Each exit written once.
    // A copy of LauncherActivity.writeLastGameExit, kept in step with it: this activity is the launcher while
    // the bypass is on, so it owns the same record.
    private void writeLastGameExit() {
        if (Build.VERSION.SDK_INT < 30) return;
        try {
            ActivityManager am = getSystemService(ActivityManager.class);
            List<ApplicationExitInfo> exits = am.getHistoricalProcessExitReasons(getPackageName(), 0, 8);
            ApplicationExitInfo game = null;
            for (ApplicationExitInfo e : exits) {
                if (e.getProcessName() != null && e.getProcessName().endsWith(":game")) {
                    game = e;
                    break;
                }
            }
            if (game == null) return;
            File logs = new File(filesDir(), "logs");
            if (!logs.isDirectory() && !logs.mkdirs()) return;
            File seen = new File(logs, "last_game_exit.seen");
            String stamp = Long.toString(game.getTimestamp());
            if (seen.isFile() && stamp.equals(new String(java.nio.file.Files.readAllBytes(seen.toPath()),
                    StandardCharsets.UTF_8).trim())) {
                return;
            }
            String[] reasons = {"UNKNOWN", "EXIT_SELF", "SIGNALED", "LOW_MEMORY", "CRASH", "CRASH_NATIVE", "ANR",
                    "INITIALIZATION_FAILURE", "PERMISSION_CHANGE", "EXCESSIVE_RESOURCE_USAGE", "USER_REQUESTED",
                    "USER_STOPPED", "DEPENDENCY_DIED", "OTHER", "FREEZER", "PACKAGE_STATE_CHANGE", "PACKAGE_UPDATED"};
            int r = game.getReason();
            String text = "time: " + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date(game.getTimestamp()))
                    + "\nreason: " + (r >= 0 && r < reasons.length ? reasons[r] : "REASON_" + r)
                    + "\nstatus: " + game.getStatus()
                    + "\ndescription: " + game.getDescription()
                    + "\nimportance: " + game.getImportance()
                    + "\npss_kb: " + game.getPss() + "\nrss_kb: " + game.getRss() + "\n";
            try (OutputStream out = new FileOutputStream(new File(logs, "last_game_exit.txt"))) {
                out.write(text.getBytes(StandardCharsets.UTF_8));
            }
            try (OutputStream out = new FileOutputStream(seen)) {
                out.write(stamp.getBytes(StandardCharsets.UTF_8));
            }
            Log.i(TAG, "last game exit: " + text.replace("\n", "; "));
        } catch (Exception e) {
            Log.w(TAG, "could not read the last game exit", e);
        }
    }

    // How Android ended this process last time, into logs/last_launcher_exit.txt. A copy of
    // LauncherActivity.writeLastLauncherExit, kept in step with it.
    private void writeLastLauncherExit() {
        if (Build.VERSION.SDK_INT < 30) return;
        try {
            ActivityManager am = getSystemService(ActivityManager.class);
            List<ApplicationExitInfo> exits = am.getHistoricalProcessExitReasons(getPackageName(), 0, 8);
            // A clean finish leaves its marker (onDestroy writes it before the self-kill below); take it now so a
            // later exit cannot claim it. A signaled exit WITH the marker is our own clean finish; one WITHOUT it
            // is a signal from something else.
            File logs = new File(filesDir(), "logs");
            File cleanExit = new File(logs, "clean_exit.txt");
            boolean clean = cleanExit.delete();
            for (ApplicationExitInfo e : exits) {
                if (e.getProcessName() == null || !e.getProcessName().equals(getPackageName())) continue;
                int r = e.getReason();
                // REASON_SIGNALED is recorded too: onDestroy kills this process on every clean finish, so a
                // signaled exit is the normal end of a run — and without the marker above it is indistinguishable
                // from a kill by anything else.
                boolean bad = r == ApplicationExitInfo.REASON_CRASH || r == ApplicationExitInfo.REASON_CRASH_NATIVE
                        || r == ApplicationExitInfo.REASON_LOW_MEMORY || r == ApplicationExitInfo.REASON_ANR
                        || r == ApplicationExitInfo.REASON_INITIALIZATION_FAILURE
                        || r == ApplicationExitInfo.REASON_SIGNALED;
                if (!bad) return;
                if (!logs.isDirectory() && !logs.mkdirs()) return;
                String text = "time: " + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date(e.getTimestamp()))
                        + "\nreason_code: " + r + "\nstatus: " + e.getStatus() + "\ndescription: " + e.getDescription()
                        + "\nimportance: " + e.getImportance()
                        + (r == ApplicationExitInfo.REASON_SIGNALED ? "\nclean_exit: " + (clean ? "yes" : "no") : "")
                        + "\n";
                try (OutputStream out = new FileOutputStream(new File(logs, "last_launcher_exit.txt"))) {
                    out.write(text.getBytes(StandardCharsets.UTF_8));
                }
                return;
            }
        } catch (Exception e) {
            Log.w(TAG, "could not read the launcher's last exit", e);
        }
    }

    // Round 90: a first-line marker for the launch crash. Five phone runs close at once with no log
    // at all, and this activity writes nothing at entry, so a run cannot tell whether onCreate ran.
    // This appends one timestamped line to logs/quickstart.txt as the first thing onCreate does:
    // the file present after a run means onCreate ran and the death is later in this activity; absent
    // means the death is in process start or class loading, before any of our code. A temporary
    // diagnostic: it stays while the launch crash is open and comes out in the round that proves
    // the launcher opens (or with this activity, if the native launcher is restored). It never
    // throws and never blocks the start: every failure is swallowed here.
    private void writeQuickStartMarker() {
        try {
            File logs = new File(filesDir(), "logs");
            if (!logs.isDirectory() && !logs.mkdirs()) return;
            String line = "quickstart onCreate: "
                    + new SimpleDateFormat("yyyy-MM-dd HH:mm:ss", Locale.US).format(new Date()) + "\n";
            appendText(new File(logs, "quickstart.txt"), line);
        } catch (Throwable t) {
            Log.w(TAG, "could not write the quickstart marker", t);
        }
    }

    private static boolean appendText(File file, String text) {
        try (OutputStream out = new FileOutputStream(file, true)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
            out.flush();
            return true;
        } catch (Exception e) {
            return false;
        }
    }

    private File filesDir() {
        return UserFolder.homeDir(this);
    }

    private static String readText(File file) {
        try (BufferedReader r = new BufferedReader(new InputStreamReader(
                new FileInputStream(file), StandardCharsets.UTF_8))) {
            StringBuilder out = new StringBuilder();
            for (String line; (line = r.readLine()) != null; ) out.append(line).append('\n');
            return out.toString();
        } catch (Exception e) {
            return null;
        }
    }

    private static boolean writeText(File file, String text) {
        try (OutputStream out = new FileOutputStream(file)) {
            out.write(text.getBytes(StandardCharsets.UTF_8));
            return true;
        } catch (Exception e) {
            return false;
        }
    }
}
