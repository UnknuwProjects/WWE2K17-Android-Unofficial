// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the launcher's activity, the app's entry point.
// The launcher itself is native (src/launcher_mobile, liblauncher.so: Dear ImGui on SDL); this class
// does what only Android can: the file pickers (the game file, DLC, save import / export), the share sheet, the
// update check's web request, and starting the game. The native side calls the j* methods on SDL's thread and gets
// answers through nativeEvent (kinds = mobile_platform.h Event::Kind).
//
// The game runs in its own process (GameActivity, android:process=":game"): PLAY starts it and closes the launcher, so
// each game starts fresh and the launcher's memory is free for it.
//
// Skeleton status: the pickers, the user-folder flow, the update check, the driver-feed fetch, the restart marker,
// the last-exit report, starting the game, and downloading / installing updates and driver packs are here. The native
// launcher (src/launcher_mobile) calls the j* methods below. The mod pickers are here too (the MODS page): picked
// songs, pictures, videos and texture packs are copied into a staging folder, the native side installs them into the
// mods folder, and only then is the picked original removed. Save import / export is here too (SaveZip.java):
// the whole saves folder as a .zip, cache/ left out, an import replacing the save
// only when the whole .zip unpacked, the old save kept as <save>.before_import.
package com.unknuw.wwe2k17.unofficial;

import android.app.ActivityManager;
import android.app.AlertDialog;
import android.app.ApplicationExitInfo;
import android.content.ClipData;
import android.content.Intent;
import android.database.Cursor;
import android.graphics.BitmapFactory;
import android.net.Uri;
import android.os.Build;
import android.os.Bundle;
import android.os.ParcelFileDescriptor;
import android.provider.DocumentsContract;
import android.provider.OpenableColumns;
import android.text.InputType;
import android.util.Log;
import android.webkit.MimeTypeMap;
import android.widget.EditText;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.FileOutputStream;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.HttpURLConnection;
import java.net.URL;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;
import java.util.concurrent.ConcurrentHashMap;

import org.libsdl.app.SDLActivity;

public class LauncherActivity extends SDLActivity {
    private static final String TAG = "wwe2k17";
    // mobile_platform.h Event::Kind (kept in the same order as the native launcher's
    // event table; TODO: confirm against src/launcher_mobile when it lands).
    static final int EV_GAME_PICKED = 0, EV_DLC_ADDED = 1, EV_SAVES_EXPORTED = 2, EV_SAVES_IMPORTED = 3, EV_UPDATE = 4,
            EV_BACK = 5, EV_MESSAGE = 6, EV_DRIVER_IMPORTED = 7, EV_UPDATE_PROGRESS = 8, EV_UPDATE_DOWNLOADED = 9,
            EV_SONGS_ADDED = 11, EV_LOGOS_PICKED = 14, EV_VIDEO_PICKED = 15, EV_TEXTURES_PICKED = 17;
    private static final int REQ_GAME = 7101, REQ_DLC = 7102, REQ_EXPORT = 7103, REQ_IMPORT = 7104, REQ_DRIVER = 7105;
    static final int EV_USER_FOLDER = 13;
    private static final int REQ_FOLDER = 7108, REQ_STORAGE = 7109;
    static final int EV_DRIVER_FEED = 16;
    static final int EV_TEXT = 12;
    private static final int REQ_AUDIO = 7112, REQ_LOGOS = 7110, REQ_VIDEO = 7111, REQ_TEXTURES = 7113;
    // The video files the game plays (2K17 plays Bink 2) and the
    // song files the pickers accept (= the native side's mods.h lists, kept in step).
    private static final String[] VIDEO_EXTS = {".mp4", ".mov", ".mkv", ".bik2"};
    private static final String[] SONG_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".wma", ".aac", ".ogg", ".opus", ".oga", ".mp4"};
    private String pendingDir;  // the DLC / save folder of the picker that is open
    private String pendingStem;  // the audio picker's stem, or the video picker's purpose (travels back in the answer)
    private String pendingLogoDir;  // the staging folder of the logo picker that is open
    private String pendingFolder;  // the shared folder waiting for All files access
    private boolean askedAccess;   // the system's All files access screen (or Android 9 / 10's question) is open for pendingFolder
    private boolean leftForAccess;
    private long moveSaidAt;       // when the last progress line of a move was sent (the move's thread only)
    private OnBackInvokedCallback backCallback;

    static native void nativeEvent(int kind, boolean ok, String a, String b);

    @Override
    protected String[] getLibraries() {
        return new String[] {"c++_shared", "launcher"};
    }

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        // The icon tapped while a game runs brings that game forward; a second launcher here would only start a second
        // game over it. The process ends here, so SDL's onCreate never runs.
        if (!getIntent().getBooleanExtra(GameActivity.EXTRA_FROM_GAME, false) && gameProcessAlive()) {
            Log.i(TAG, "the game is running: bringing it forward");
            startActivity(new Intent(this, GameActivity.class).putExtra(GameActivity.EXTRA_BRING_BACK, true));
            finish();
            overridePendingTransition(0, 0);
            android.os.Process.killProcess(android.os.Process.myPid());
            return;
        }
        // First-start setup, before the native launcher starts. One guard for all three: any of them throwing here
        // kills the app before SDL runs, with no launcher.log to show for it — so a failure only logs and the
        // launcher carries on without it.
        try {
            writeLastGameExit();  // before the native launcher starts (it reads the file at its start)
            writeLastLauncherExit();
            UserFolder.migrateIfNeeded(this);  // first-start setup of 0/WWE2K17
        } catch (Throwable t) {
            Log.w(TAG, "launcher: first-start setup failed, carrying on without it", t);
        }
        if (savedInstanceState != null) {
            pendingDir = savedInstanceState.getString("pendingDir");
            pendingStem = savedInstanceState.getString("pendingStem");
            pendingLogoDir = savedInstanceState.getString("pendingLogoDir");
            pendingFolder = savedInstanceState.getString("pendingFolder");
            askedAccess = savedInstanceState.getBoolean("askedAccess");
            leftForAccess = askedAccess;
        }
        super.onCreate(savedInstanceState);
        Lang.init(this);
        Lang.refresh();
        if (savedInstanceState == null && getIntent().getBooleanExtra(GameActivity.EXTRA_RESTART_GAME, false)) {
            // The settings panel restarted the game for new settings. The native launcher auto-PLAYs once
            // at its start when it finds this marker: it deletes the marker first, so a refused PLAY never loops
            // and the player just stays here with the reason. Nothing else writes this file.
            try (FileOutputStream out = new FileOutputStream(new File(filesDir(), "restart_play.txt"))) {
                out.write("restart\n".getBytes(StandardCharsets.UTF_8));
            } catch (Exception e) {
                Log.w(TAG, "launcher: cannot write the restart marker, PLAY stays manual", e);
            }
        }
        // Back = the launcher's own page back (the main page leaves the app). Android 13+ with predictive back
        // (the manifest opts in) sends it here; older versions send the Back key to SDL, which the native side reads.
        if (Build.VERSION.SDK_INT >= 33) {
            backCallback = () -> event(EV_BACK, true, null, null);
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, backCallback);
        }
        String unfinished = UserFolder.moving(this);
        if (unfinished != null) startMove(unfinished.equals(UserFolder.DEFAULT) ? null : new File(unfinished), true);
    }

    @Override
    protected void onSaveInstanceState(Bundle out) {
        super.onSaveInstanceState(out);
        if (pendingDir != null) out.putString("pendingDir", pendingDir);
        if (pendingStem != null) out.putString("pendingStem", pendingStem);
        if (pendingLogoDir != null) out.putString("pendingLogoDir", pendingLogoDir);
        if (pendingFolder != null) out.putString("pendingFolder", pendingFolder);
        out.putBoolean("askedAccess", askedAccess);
    }

    @Override
    protected void onDestroy() {
        if (Build.VERSION.SDK_INT >= 33 && backCallback != null)
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(backCallback);
        super.onDestroy();
        // A fresh process for the next launcher start (SDL's state is per process). The game, if starting, has its own.
        if (isFinishing()) {
            // Leave a clean-exit marker before the self-kill: the kill reads as REASON_SIGNALED, the same reason a
            // signal from anything else reads as, so without this the next launch cannot tell a clean finish from
            // a kill (see writeLastLauncherExit).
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

    private boolean gameProcessAlive() { return processAlive(":game"); }

    private boolean processAlive(String suffix) {
        ActivityManager am = getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> running = am != null ? am.getRunningAppProcesses() : null;
        if (running == null) return false;
        for (ActivityManager.RunningAppProcessInfo p : running)
            if (p.processName != null && p.processName.endsWith(suffix)) return true;
        return false;
    }

    private static void event(int kind, boolean ok, String a, String b) {
        Lang.refresh();  // the language may have changed in the launcher since the last message
        try {
            nativeEvent(kind, ok, a, b);
        } catch (UnsatisfiedLinkError e) {
            Log.w(TAG, "launcher: native side not loaded", e);
        }
    }

    // How Android ended the last game process (":game") — a native crash, a low-memory kill, not responding,
    // killed... — into logs/last_game_exit.txt for the native launcher and the shared logs. Each exit written once.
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

    private File filesDir() {
        return UserFolder.homeDir(this);
    }

    // ------------------------------------------------------------------ called by the native launcher

    public String jFilesDir() { return filesDir().getAbsolutePath(); }

    public String jDriversDir() { return new File(getFilesDir(), "drivers").getAbsolutePath(); }

    public void jImportDriver(String dir) {
        runOnUiThread(() -> {
            pendingDir = dir;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            startActivityForResult(i, REQ_DRIVER);
        });
    }

    public int[] jScreenSize() {
        android.graphics.Rect r = Build.VERSION.SDK_INT >= 30 ? getWindowManager().getMaximumWindowMetrics().getBounds() : null;
        if (r != null) return new int[] {r.width(), r.height()};
        android.util.DisplayMetrics m = new android.util.DisplayMetrics();
        getWindowManager().getDefaultDisplay().getRealMetrics(m);
        return new int[] {m.widthPixels, m.heightPixels};
    }

    public void jPickGame() {
        runOnUiThread(() -> {
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_GRANT_PERSISTABLE_URI_PERMISSION);
            startActivityForResult(i, REQ_GAME);
        });
    }

    /** The picked game file opened for reading; the caller owns the descriptor. -1 when it can't be opened. */
    public int jOpenFd(String uri) {
        try {
            ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(Uri.parse(uri), "r");
            if (pfd == null) return -1;
            try {
                android.system.Os.lseek(pfd.getFileDescriptor(), 0, android.system.OsConstants.SEEK_END);
                android.system.Os.lseek(pfd.getFileDescriptor(), 0, android.system.OsConstants.SEEK_SET);
            } catch (android.system.ErrnoException e) {
                Log.w(TAG, "launcher: " + uri + " cannot seek (" + e.getMessage() + "): not usable in place");
                pfd.close();
                return -2;
            }
            return pfd.detachFd();
        } catch (Exception e) {
            Log.w(TAG, "launcher: cannot open " + uri, e);
            return -1;
        }
    }

    public void jAddDlc(String dir) {
        runOnUiThread(() -> {
            pendingDir = dir;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(i, REQ_DLC);
        });
    }

    /** A one-line text box. The answer is EV_TEXT with the same tag. */
    public void jPromptText(String title, String initial, String tag) {
        runOnUiThread(() -> {
            final EditText box = new EditText(this);
            box.setInputType(InputType.TYPE_CLASS_TEXT | InputType.TYPE_TEXT_FLAG_CAP_CHARACTERS);
            box.setText(initial);
            box.setSelection(box.getText().length());
            new AlertDialog.Builder(this).setTitle(title).setView(box)
                    .setPositiveButton("OK", (d, w) -> event(EV_TEXT, true, box.getText().toString(), tag))
                    .setNegativeButton(Lang.t("Cancel", "Batal"), (d, w) -> event(EV_TEXT, false, "", tag))
                    .setOnCancelListener(d -> event(EV_TEXT, false, "", tag)).show();
        });
    }

    public void jShare(String[] paths) {
        runOnUiThread(() -> {
            ArrayList<Uri> uris = new ArrayList<>();
            ClipData clip = null;
            for (String p : paths) {
                File f = new File(p);
                if (!f.isFile()) continue;
                try {
                    Uri u = FileShareProvider.uriFor(filesDir(), f);
                    uris.add(u);
                    if (clip == null) clip = ClipData.newRawUri(f.getName(), u);
                    else clip.addItem(new ClipData.Item(u));
                } catch (Exception e) {
                    Log.w(TAG, "launcher: cannot share " + p, e);
                }
            }
            if (uris.isEmpty()) {
                event(EV_MESSAGE, false, Lang.t("No log to share yet", "Belum ada log untuk dibagikan"), null);
                return;
            }
            boolean zip = uris.size() == 1 && uris.get(0).getPath() != null && uris.get(0).getPath().endsWith(".zip");
            Intent send = new Intent(Intent.ACTION_SEND_MULTIPLE).setType(zip ? "application/zip" : "text/plain")
                    .putParcelableArrayListExtra(Intent.EXTRA_STREAM, uris)
                    .putExtra(Intent.EXTRA_SUBJECT, "WWE 2K17 log")
                    .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION);
            send.setClipData(clip);
            startActivity(Intent.createChooser(send, Lang.t("Share the log", "Bagikan log")));
        });
    }

    public void jExportSaves(String dir) {
        runOnUiThread(() -> {
            pendingDir = dir;
            String name = "wwe2k17_save_" + new SimpleDateFormat("yyyyMMdd_HHmm", Locale.US).format(new Date()) + ".zip";
            Intent i = new Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                    .setType("application/zip").putExtra(Intent.EXTRA_TITLE, name);
            startActivityForResult(i, REQ_EXPORT);
        });
    }

    public void jImportSaves(String dir) {
        runOnUiThread(() -> {
            pendingDir = dir;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*");
            startActivityForResult(i, REQ_IMPORT);
        });
    }

    // ------------------------------------------------------------------ the player's files folder (UserFolder.java)

    /** state, the folder of mods / dlc / game, the save folder, the shared folder offered first. */
    public String[] jUserFolder() {
        return new String[] {UserFolder.state(this), UserFolder.root(this).getAbsolutePath(), UserFolder.saves(this).getAbsolutePath(),
                UserFolder.defaultDir().getAbsolutePath()};
    }

    /** how: "default" (the WWE 2K17 folder on the phone's storage), "pick" (the system's folder picker). Ends with EV_USER_FOLDER. */
    public void jChangeUserFolder(String how) {
        runOnUiThread(() -> {
            if ("default".equals(how)) {
                withAccess(UserFolder.defaultDir());
                return;
            }
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT_TREE).putExtra(android.provider.DocumentsContract.EXTRA_INITIAL_URI,
                    android.provider.DocumentsContract.buildDocumentUri("com.android.externalstorage.documents",
                            "primary:"));
            try {
                startActivityForResult(i, REQ_FOLDER);
            } catch (Exception e) {
                Log.w(TAG, "launcher: no folder picker", e);
                event(EV_USER_FOLDER, false, Lang.t("This phone has no folder picker: use the WWE 2K17 folder instead.", "HP ini tidak punya pemilih folder: pakai folder WWE 2K17 saja."), null);
            }
        });
    }

    private void withAccess(File dir) {
        if (UserFolder.allowed(this)) {
            startMove(dir, false);
            return;
        }
        pendingFolder = dir.getAbsolutePath();
        askedAccess = true;
        leftForAccess = false;
        if (Build.VERSION.SDK_INT >= 30) {
            event(EV_MESSAGE, true, Lang.t("Allow All files access for WWE 2K17, then come back", "Izinkan akses Semua file untuk WWE 2K17, lalu kembali"), null);
            try {
                startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_APP_ALL_FILES_ACCESS_PERMISSION,
                        Uri.parse("package:" + getPackageName())));
            } catch (Exception e) {
                try {
                    startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_ALL_FILES_ACCESS_PERMISSION));
                } catch (Exception e2) {
                    Log.w(TAG, "launcher: no All files access screen", e2);
                    askedAccess = false;
                    pendingFolder = null;
                    event(EV_USER_FOLDER, false, Lang.t("This phone has no All files access screen: your files stay where they are.", "HP ini tidak punya layar akses Semua file: file kamu tetap di tempatnya."), null);
                }
            }
        } else {
            requestPermissions(new String[] {android.Manifest.permission.WRITE_EXTERNAL_STORAGE,
                    android.Manifest.permission.READ_EXTERNAL_STORAGE}, REQ_STORAGE);
        }
    }

    private void afterAccess() {
        if (!askedAccess) return;
        askedAccess = false;
        leftForAccess = false;
        String dir = pendingFolder;
        pendingFolder = null;
        if (dir == null) return;
        if (UserFolder.allowed(this)) startMove(new File(dir), false);
        else event(EV_USER_FOLDER, false, Lang.t("All files access was not allowed: your files stay where they are.", "Akses Semua file tidak diizinkan: file kamu tetap di tempatnya."), null);
    }

    @Override
    protected void onPause() {
        super.onPause();
        if (askedAccess) leftForAccess = true;
    }

    @Override
    protected void onResume() {
        super.onResume();
        if (Build.VERSION.SDK_INT >= 30 && leftForAccess) afterAccess();
    }

    @Override
    public void onRequestPermissionsResult(int requestCode, String[] permissions, int[] grantResults) {
        if (requestCode != REQ_STORAGE) {
            super.onRequestPermissionsResult(requestCode, permissions, grantResults);
            return;
        }
        afterAccess();
    }

    // The move on its own thread (a copy can take minutes): a progress line every 2 s, then EV_USER_FOLDER.
    private void startMove(File target, boolean resume) {
        String busy = resume ? null
                : processAlive(":game") ? Lang.t("The game is still running: close it, then move your files.", "Game masih berjalan: tutup dulu, lalu pindahkan file kamu.") : null;
        if (busy != null) {
            event(EV_USER_FOLDER, false, busy, null);
            return;
        }
        event(EV_MESSAGE, true, resume ? Lang.t("Finishing the move of your files...", "Menyelesaikan pemindahan file kamu...") : Lang.t("Moving your files...", "Memindahkan file kamu..."), null);
        new Thread(() -> {
            UserFolder.Result r = UserFolder.move(this, target, resume, (done, total) -> {
                long now = System.currentTimeMillis();
                if (now - moveSaidAt < 2000) return;
                moveSaidAt = now;
                event(EV_MESSAGE, true, Lang.t("Moving your files: ", "Memindahkan file kamu: ") + (done >> 20) + Lang.t(" of ", " dari ") + (total >> 20) + " MB", null);
            });
            Log.i(TAG, "launcher: user folder " + (r.ok ? "changed" : "unchanged") + ": " + r.message);
            event(EV_USER_FOLDER, r.ok, r.message, null);
        }, "wwe2k17-user-folder").start();
    }

    /** GET the address (GitHub's latest release) on a thread; the body and the HTTP status go back as EV_UPDATE. */
    public void jCheckUpdate(String address) {
        new Thread(() -> {
            String body = "";
            int status = 0;
            HttpURLConnection c = null;
            try {
                c = (HttpURLConnection) new URL(address).openConnection();
                c.setConnectTimeout(6000);
                c.setReadTimeout(6000);
                c.setRequestProperty("Accept", "application/vnd.github+json");
                c.setRequestProperty("X-GitHub-Api-Version", "2022-11-28");
                c.setRequestProperty("User-Agent", "wwe2k17-launcher-android");
                status = c.getResponseCode();
                if (status == 200) {
                    try (InputStream in = c.getInputStream()) {
                        ByteArrayOutputStream out = new ByteArrayOutputStream();
                        byte[] buf = new byte[16384];
                        for (int n; (n = in.read(buf)) > 0 && out.size() < (4 << 20); ) out.write(buf, 0, n);
                        body = new String(out.toByteArray(), StandardCharsets.UTF_8);
                    }
                }
            } catch (Exception e) {
                Log.w(TAG, "launcher: update check failed", e);
            } finally {
                if (c != null) c.disconnect();
            }
            event(EV_UPDATE, status == 200, body, Integer.toString(status));
        }, "wwe2k17-update").start();
    }

    // The driver feed for one driver repo — its GitHub releases, newest first. Only the driver
    // repos' API addresses are fetched (the native side asks by repo). Answers EV_DRIVER_FEED with the releases
    // list; the native side picks the packs for this phone's GPU. (The driver packs are
    // game-independent, so the feed list is shared.)
    private static final String[] DRIVER_FEED_REPOS = {
            "bmdhacks/armsx2-turnip", "bmdhacks/malisx2", "StevenMXZ/Adreno-Tools-Drivers",
            "WearyConcern1165/ExynosTools", "JimVulkan/mali-panvk", "JimVulkan/radv-xclipse"};

    public void jFetchDriverFeed(String address) {
        new Thread(() -> {
            String body = "";
            int status = 0;
            HttpURLConnection c = null;
            try {
                boolean allowed = false;
                for (String repo : DRIVER_FEED_REPOS)
                    if (address.equals("https://api.github.com/repos/" + repo + "/releases?per_page=5")) allowed = true;
                if (!allowed) throw new java.io.IOException("unexpected feed address");
                c = (HttpURLConnection) new URL(address).openConnection();
                c.setConnectTimeout(6000);
                c.setReadTimeout(6000);
                c.setRequestProperty("Accept", "application/vnd.github+json");
                c.setRequestProperty("X-GitHub-Api-Version", "2022-11-28");
                c.setRequestProperty("User-Agent", "wwe2k17-launcher-android");
                status = c.getResponseCode();
                if (status == 200) {
                    try (InputStream in = c.getInputStream()) {
                        ByteArrayOutputStream out = new ByteArrayOutputStream();
                        byte[] buf = new byte[16384];
                        for (int n; (n = in.read(buf)) > 0 && out.size() < (4 << 20); ) out.write(buf, 0, n);
                        body = new String(out.toByteArray(), StandardCharsets.UTF_8);
                    }
                }
            } catch (Exception e) {
                Log.w(TAG, "launcher: driver feed fetch failed", e);
            } finally {
                if (c != null) c.disconnect();
            }
            event(EV_DRIVER_FEED, status == 200, body, Integer.toString(status));
        }, "wwe2k17-driver-feed").start();
    }

    /** PLAY: the game in its own process with these arguments, then the launcher closes. */
    public void jStartGame(String[] args, String gameUri, int[] touch) {
        runOnUiThread(() -> {
            Intent i = new Intent(this, GameActivity.class)
                    .putExtra(GameActivity.EXTRA_ARGS, args)
                    .putExtra(GameActivity.EXTRA_GAME_URI, gameUri)
                    .putExtra(GameActivity.EXTRA_TOUCH, touch);
            // A fresh activity with these arguments, never Android's saved record of an earlier run (a killed :game).
            i.addFlags(Intent.FLAG_ACTIVITY_NEW_TASK | Intent.FLAG_ACTIVITY_CLEAR_TASK);
            startActivity(i);
            finish();
        });
    }

    /** Is the game's process (":game") alive (the launcher's view of a running game). */
    public boolean jGameAlive() { return gameProcessAlive(); }

    /** STOP on a stuck run: ends the game's process (same app, same user: allowed). */
    public void jKillGame() {
        ActivityManager am = getSystemService(ActivityManager.class);
        List<ActivityManager.RunningAppProcessInfo> running = am != null ? am.getRunningAppProcesses() : null;
        if (running == null) return;
        for (ActivityManager.RunningAppProcessInfo p : running)
            if (p.processName != null && p.processName.endsWith(":game")) {
                Log.i(TAG, "launcher: stopping the game's process " + p.pid + " (a stuck run)");
                android.os.Process.killProcess(p.pid);
            }
    }

    public void jQuit() {
        runOnUiThread(this::finish);
    }

    public void jOpenUrl(String url) {
        if (url == null || !url.startsWith("https://github.com/")) return;  // only ever GitHub pages
        runOnUiThread(() -> {
            try {
                startActivity(new Intent(Intent.ACTION_VIEW, Uri.parse(url)));
            } catch (Exception e) {
                Log.w(TAG, "launcher: no browser for " + url, e);
            }
        });
    }

    // The launcher installs its own updates. The player presses UPDATE NOW; the APK is downloaded
    // to 0/WWE2K17/update/, checked against GitHub's SHA-256 and then handed to Android's own
    // installer (one tap on its "Update this app?" screen; the first time the player also allows installs from this
    // app). Updates only install over the same signing key. Any failure is an EV_UPDATE_DOWNLOADED with the reason.
    private static final String UPDATE_PREFIX = "https://github.com/UnknuwProjects/WWE2K17-Android-Unofficial/releases/download/";

    private boolean isDebuggableBuild() {
        return (getApplicationInfo().flags & android.content.pm.ApplicationInfo.FLAG_DEBUGGABLE) != 0;
    }

    private File updateDir() {
        return new File(filesDir(), "update");
    }

    /** arg = "ADDRESS SHA256". Progress goes back as EV_UPDATE_PROGRESS ("done total"). */
    public void jDownloadUpdate(String arg) {
        new Thread(() -> {
            String err = null;
            File dir = updateDir();
            File part = dir == null ? null : new File(dir, "update.apk.part"), apk = dir == null ? null : new File(dir, "update.apk");
            HttpURLConnection c = null;
            try {
                String[] p = arg.split(" ");
                // (a development build also takes file:/// addresses: a test APK pushed into the WWE 2K17 folder)
                if (dir == null || p.length != 2 || !(p[0].startsWith(UPDATE_PREFIX) || (isDebuggableBuild() && p[0].startsWith("file:///")))) throw new java.io.IOException(Lang.t("unexpected download address", "alamat unduhan tak terduga"));
                dir.mkdirs();
                if (apk.exists()) apk.delete();
                InputStream src;
                long total;
                if (p[0].startsWith("file:///")) {  // development builds: a file in the WWE 2K17 folder (test hook)
                    File f = new File(p[0].substring(7));
                    src = new java.io.FileInputStream(f);
                    total = f.length();
                } else {
                    c = (HttpURLConnection) new URL(p[0]).openConnection();
                    c.setConnectTimeout(10000);
                    c.setReadTimeout(20000);
                    c.setRequestProperty("User-Agent", "wwe2k17-launcher-android");
                    int status = c.getResponseCode();
                    if (status != 200) throw new java.io.IOException(Lang.t("GitHub answered ", "GitHub menjawab ") + status);
                    total = c.getContentLengthLong();
                    src = c.getInputStream();
                }
                long done = 0, last = 0;
                java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
                try (InputStream in = src; OutputStream out = new FileOutputStream(part)) {
                    byte[] buf = new byte[65536];
                    for (int n; (n = in.read(buf)) > 0; ) {
                        out.write(buf, 0, n);
                        md.update(buf, 0, n);
                        done += n;
                        long now = System.currentTimeMillis();
                        if (now - last > 300) {
                            last = now;
                            event(EV_UPDATE_PROGRESS, true, done + " " + total, null);
                        }
                    }
                }
                StringBuilder hex = new StringBuilder();
                for (byte b : md.digest()) hex.append(String.format(Locale.ROOT, "%02x", b));
                if (!hex.toString().equalsIgnoreCase(p[1]))
                    throw new java.io.IOException(Lang.t("the download did not match GitHub's checksum; nothing was changed", "unduhan tidak cocok dengan checksum GitHub; tidak ada yang berubah"));
                if (!part.renameTo(apk)) throw new java.io.IOException(Lang.t("the download could not be saved", "unduhan tidak bisa disimpan"));
            } catch (Exception e) {
                Log.w(TAG, "launcher: update download failed", e);
                err = (e.getMessage() == null ? e.toString() : e.getMessage());
                if (part != null) part.delete();
            } finally {
                if (c != null) c.disconnect();
            }
            event(EV_UPDATE_DOWNLOADED, err == null, err == null ? "" : err, null);
        }, "wwe2k17-update-dl").start();
    }

    /** Hands the downloaded APK to Android's installer. */
    public void jInstallUpdate() {
        runOnUiThread(() -> {
            try {
                File dir = updateDir();
                File apk = dir == null ? null : new File(dir, "update.apk");
                if (apk == null || !apk.isFile()) {
                    event(EV_MESSAGE, false, Lang.t("The update file is gone: download it again", "File update hilang: unduh lagi"), null);
                    return;
                }
                if (Build.VERSION.SDK_INT >= 26 && !getPackageManager().canRequestPackageInstalls()) {
                    event(EV_MESSAGE, true, Lang.t("Allow installs from this app, then come back and press INSTALL again", "Izinkan pemasangan dari aplikasi ini, lalu kembali dan tekan PASANG lagi"), null);
                    startActivity(new Intent(android.provider.Settings.ACTION_MANAGE_UNKNOWN_APP_SOURCES,
                            Uri.parse("package:" + getPackageName())));
                    return;
                }
                Uri u = FileShareProvider.uriFor(filesDir(), apk);
                startActivity(new Intent(Intent.ACTION_VIEW).setDataAndType(u, "application/vnd.android.package-archive")
                        .addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION | Intent.FLAG_ACTIVITY_NEW_TASK));
            } catch (Exception e) {
                Log.w(TAG, "launcher: update install failed", e);
                event(EV_MESSAGE, false, Lang.t("The update could not be started: ", "Update tidak bisa dimulai: ") + e.getMessage(), null);
            }
        });
    }

    /** The app is up to date (an update was installed or none was needed): the downloaded file is not needed any more. */
    public void jClearUpdate() {
        new Thread(() -> {
            File dir = updateDir();
            File[] files = dir == null ? null : dir.listFiles();
            if (files != null) for (File f : files) f.delete();
            if (dir != null) dir.delete();
        }, "wwe2k17-update-clean").start();
    }

    // One offered driver pack, downloaded from its project's GitHub release and imported through
    // DriverImport — the same path as a picked file, into getFilesDir()/drivers/ (internal storage: the external
    // folders cannot hold code that loads). Only the driver repos' release downloads are allowed. arg =
    // "ADDRESS SHA256" (SHA256 empty when the release notes carry none: the import's own checks and the driver
    // trial still watch it). Answers EV_DRIVER_IMPORTED, like a picked file — the launcher then chooses it.
    public void jDownloadDriver(String arg) {
        new Thread(() -> {
            String err = null;
            DriverImport.Result r = null;
            File dir = new File(getFilesDir(), "drivers");
            File zip = new File(dir, ".incoming-driver.zip");
            HttpURLConnection c = null;
            try {
                String[] p = arg.split(" ", 2);
                if (p.length < 1 || p[0].isEmpty()) throw new java.io.IOException(Lang.t("unexpected download address", "alamat unduhan tak terduga"));
                String sha = p.length > 1 ? p[1].trim() : "";
                boolean allowed = false;
                for (String repo : DRIVER_FEED_REPOS)
                    if (p[0].startsWith("https://github.com/" + repo + "/releases/download/")) allowed = true;
                if (!allowed) throw new java.io.IOException(Lang.t("unexpected download address", "alamat unduhan tak terduga"));
                String file = p[0].substring(p[0].lastIndexOf('/') + 1);
                dir.mkdirs();
                c = (HttpURLConnection) new URL(p[0]).openConnection();
                c.setConnectTimeout(10000);
                c.setReadTimeout(20000);
                c.setRequestProperty("User-Agent", "wwe2k17-launcher-android");
                int status = c.getResponseCode();
                if (status != 200) throw new java.io.IOException(Lang.t("GitHub answered ", "GitHub menjawab ") + status);
                java.security.MessageDigest md = java.security.MessageDigest.getInstance("SHA-256");
                long downloaded = 0;
                try (InputStream in = c.getInputStream(); OutputStream out = new FileOutputStream(zip)) {
                    byte[] buf = new byte[65536];
                    for (int n; (n = in.read(buf)) > 0; ) {
                        downloaded += n;
                        if (downloaded > (256L << 20)) throw new java.io.IOException(Lang.t("the driver pack is too big", "paket driver terlalu besar"));
                        out.write(buf, 0, n);
                        md.update(buf, 0, n);
                    }
                }
                if (!sha.isEmpty()) {
                    StringBuilder hex = new StringBuilder();
                    for (byte b : md.digest()) hex.append(String.format(Locale.ROOT, "%02x", b));
                    if (!hex.toString().equalsIgnoreCase(sha))
                        throw new java.io.IOException(Lang.t("the download did not match the release's checksum; nothing was changed", "unduhan tidak cocok dengan checksum rilis; tidak ada yang berubah"));
                }
                try (InputStream in = new java.io.FileInputStream(zip)) {
                    r = DriverImport.run(in, file, dir);
                }
            } catch (Exception e) {
                Log.w(TAG, "launcher: driver download failed", e);
                err = (e.getMessage() == null ? e.toString() : e.getMessage());
            } finally {
                if (c != null) c.disconnect();
                zip.delete();
            }
            if (r != null) {
                event(EV_DRIVER_IMPORTED, r.ok, r.message, r.folder);
            } else {
                event(EV_DRIVER_IMPORTED, false, err == null ? Lang.t("The driver could not be downloaded", "Driver tidak bisa diunduh") : err, null);
            }
        }, "wwe2k17-driver-dl").start();
    }

    // The mod pickers (the MODS page). Each opens the system's file picker; the answer copies what the player chose
    // into the staging folder dir, through a ".part" file renamed when whole, and the native side installs the staged
    // files into the mods folder (mods.h). The picked original is removed only after that install, by
    // jModSourceInstalled — a file that is refused or never installed keeps its original. The logo picker
    // stages the picked picture as it is (checked decodable first); the save writer has no use for a decoded
    // PNG yet;
    // and the video picker follows the same uniform move rule as the others instead of deleting its original
    // straight after the staged copy.
    /** The touch layout edit screen (TouchEditActivity): the launcher's Size / Opacity, saved to touch_layout.txt. */
    public void jEditTouch(int[] look) {
        runOnUiThread(() -> {
            Intent i = new Intent(this, TouchEditActivity.class).putExtra(TouchEditActivity.EXTRA_LOOK, look);
            startActivity(i);
        });
    }

    /** Pick songs (the MUSIC group of the MODS page). stem "" = several files; a stem such as "343" = one file. */
    public void jPickAudio(String dir, String stem) {
        runOnUiThread(() -> {
            pendingDir = dir;
            pendingStem = stem == null ? "" : stem;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"audio/*", "application/ogg", "application/octet-stream"})
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, pendingStem.isEmpty());
            startActivityForResult(i, REQ_AUDIO);
        });
    }

    /** Pick pictures for LOGOS (the MODS page), several at once. */
    public void jPickLogos(String dir) {
        runOnUiThread(() -> {
            pendingLogoDir = dir;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("image/*")
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(i, REQ_LOGOS);
        });
    }

    /** Pick one video for MODS > VIDEOS. purpose is the launcher's tag, carried back unchanged. */
    public void jPickVideo(String dir, String purpose) {
        runOnUiThread(() -> {
            pendingDir = dir;
            pendingStem = purpose == null ? "" : purpose;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"video/*", "application/octet-stream"});
            startActivityForResult(i, REQ_VIDEO);
        });
    }

    /** Pick texture-pack files for MODS > TEXTURE PACKS (.png / .dds named _<hash>), several at once. */
    public void jPickTextures(String dir) {
        runOnUiThread(() -> {
            pendingDir = dir;
            Intent i = new Intent(Intent.ACTION_OPEN_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE).setType("*/*")
                    .putExtra(Intent.EXTRA_MIME_TYPES, new String[] {"image/*", "application/octet-stream"})
                    .putExtra(Intent.EXTRA_ALLOW_MULTIPLE, true);
            startActivityForResult(i, REQ_TEXTURES);
        });
    }

    private static boolean isSongName(String name) {
        String n = name.toLowerCase(Locale.ROOT);
        for (String e : SONG_EXTS) if (n.endsWith(e)) return true;
        return false;
    }

    private static String extOf(String name) {
        int dot = name.lastIndexOf('.');
        return dot < 0 ? "" : name.substring(dot).toLowerCase(Locale.ROOT);
    }

    /** A texture-pack file name by wwe12_texture_packs.h's rule: .png / .dds ending with _<16 hex digits> (or just them). */
    private static boolean isTexturePackName(String name) {
        String lower = name.toLowerCase(Locale.ROOT);
        if (!lower.endsWith(".png") && !lower.endsWith(".dds")) return false;
        int dot = lower.lastIndexOf('.');
        String stem = lower.substring(0, dot);
        String hash = stem.length() >= 17 && stem.charAt(stem.length() - 17) == '_'
                ? stem.substring(stem.length() - 16)
                : (stem.length() == 16 ? stem : "");
        if (hash.length() != 16) return false;
        for (int i = 0; i < 16; i++) {
            char c = hash.charAt(i);
            if (!((c >= '0' && c <= '9') || (c >= 'a' && c <= 'f'))) return false;
        }
        return true;
    }

    private long sizeOf(Uri u) {
        try (Cursor c = getContentResolver().query(u, new String[] {OpenableColumns.SIZE}, null, null, null)) {
            if (c != null && c.moveToFirst() && !c.isNull(0)) return c.getLong(0);
        } catch (Exception ignored) {
        }
        return 0;
    }

    /** Moves the picked songs into dir. A "x.part" file first, renamed when whole, so a stopped copy leaves no half
     * song. The picked original is removed only after the native side installs the staged file (jModSourceInstalled);
     * a song that is refused or cancelled leaves it alone. */
    private void copySongs(ArrayList<Uri> uris, File dir, String purpose) {
        try {
            copySongsImpl(uris, dir, purpose);
        } catch (Throwable t) {  // never an uncaught exception on the copy thread (a null name, a vanished file ...)
            Log.w(TAG, "launcher: song copy crashed", t);
            event(EV_SONGS_ADDED, false, Lang.t("The songs could not be moved: ", "Lagu tidak bisa dipindahkan: ") + t.getMessage(), purpose);
        }
    }

    private void copySongsImpl(ArrayList<Uri> uris, File dir, String purpose) {
        final String stem = purpose;  // "" = keep each file's name
        dir.mkdirs();
        long need = 0;
        for (Uri u : uris) need += sizeOf(u);
        if (need > 0 && dir.getUsableSpace() < need + (64L << 20)) {
            event(EV_SONGS_ADDED, false, Lang.t("Not enough free storage for these songs: they need ", "Penyimpanan tidak cukup untuk lagu-lagu ini: perlu ") + (need >> 20) + Lang.t(" MB and the phone has ", " MB dan HP punya ")
                    + (dir.getUsableSpace() >> 20) + Lang.t(" MB free.", " MB kosong."), purpose);
            return;
        }
        int copied = 0, skipped = 0;
        String failed = null;  int failedCount = 0;  // the first failed name and how many
        for (Uri u : uris) {
            String name = displayName(u).replaceAll("[\\\\/:*?\"<>|]", "_").replaceAll("^\\.+", "");
            if (!isSongName(name)) { skipped++; continue; }
            String target = stem.isEmpty() ? name : stem + extOf(name);
            File out = new File(dir, target), part = new File(dir, target + ".part");
            if (stem.isEmpty() && out.exists()) {  // the same file name again: a second copy keeps both
                int dot = name.lastIndexOf('.');
                String base = name.substring(0, dot), ext = name.substring(dot);
                for (int k = 2; out.exists() && k < 100; k++) out = new File(dir, base + " (" + k + ")" + ext);
            }
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(part)) {
                if (in == null) throw new java.io.IOException("cannot read");
                byte[] buf = new byte[1 << 20];
                for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
            } catch (Exception e) {
                Log.w(TAG, "launcher: song copy failed for " + u, e);
                part.delete();
                if (failed == null) failed = name;  failedCount++;
                continue;
            }
            long expect = sizeOf(u);
            if (expect > 0 && part.length() != expect) {  // a stream that ended early: not a whole song
                part.delete();
                if (failed == null) failed = name;  failedCount++;
                continue;
            }
            if (!stem.isEmpty()) for (String e : SONG_EXTS) new File(dir, stem + e).delete();  // one theme per stem in staging
            if (part.renameTo(out)) {
                copied++;
                pendingSourceDelete.put(out.getAbsolutePath(), u);  // removed by jModSourceInstalled once the song is installed
            } else { part.delete(); if (failed == null) failed = name;  failedCount++; }
        }
        String msg = copied + Lang.t(" song(s) added", " lagu ditambahkan") + (skipped > 0 ? ", " + skipped + Lang.t(" not a song file (mp3, m4a, wav, flac, ogg, opus, aac, wma)", " bukan file lagu (mp3, m4a, wav, flac, ogg, opus, aac, wma)") : "")
                + (failed != null ? ", " + (failedCount > 1 ? failed + Lang.t(" and ", " dan ") + (failedCount - 1) + Lang.t(" more", " lagi") : failed) + Lang.t(" failed", " gagal") : "");
        event(EV_SONGS_ADDED, copied > 0, msg, purpose);  // ok = something was copied (the rest is in the message)
    }

    /** Moves the picked pictures into dir. Each file through a ".part" first, renamed when whole; a picture the phone
     * cannot open is refused (its staged copy is deleted). The picked original is removed only after the native side
     * installs the staged file (jModSourceInstalled). */
    private void copyLogos(ArrayList<Uri> uris, File dir) {
        try {
            copyLogosImpl(uris, dir);
        } catch (Throwable t) {  // never an uncaught exception on the copy thread (a null name, a picture too big ...)
            Log.w(TAG, "launcher: logo copy crashed", t);
            event(EV_LOGOS_PICKED, false, Lang.t("The pictures could not be moved: ", "Gambar tidak bisa dipindahkan: ") + t.getMessage(), null);
        }
    }

    private void copyLogosImpl(ArrayList<Uri> uris, File dir) {
        dir.mkdirs();
        long need = 0;
        for (Uri u : uris) need += sizeOf(u);
        if (need > 0 && dir.getUsableSpace() < need + (64L << 20)) {
            event(EV_LOGOS_PICKED, false, Lang.t("Not enough free storage for these pictures: the phone has ", "Penyimpanan tidak cukup untuk gambar-gambar ini: HP punya ") + (dir.getUsableSpace() >> 20)
                    + Lang.t(" MB free.", " MB kosong."), null);
            return;
        }
        int added = 0, notPicture = 0, failedCount = 0;
        String failed = null;
        for (Uri u : uris) {
            String name = displayName(u).replaceAll("[\\\\/:*?\"<>|]", "_").replaceAll("^\\.+", "");
            File out = new File(dir, name), part = new File(dir, name + ".part");
            if (out.exists()) {  // the same file name again: a second copy keeps both
                int dot = name.lastIndexOf('.');
                String base = dot < 0 ? name : name.substring(0, dot), ext = dot < 0 ? "" : name.substring(dot);
                for (int k = 2; out.exists() && k < 100; k++) out = new File(dir, base + " (" + k + ")" + ext);
            }
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(part)) {
                if (in == null) throw new java.io.IOException("cannot read");
                byte[] buf = new byte[1 << 20];
                for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
            } catch (Exception e) {
                Log.w(TAG, "launcher: logo copy failed for " + u, e);
                part.delete();
                if (failed == null) failed = name;
                failedCount++;
                continue;
            }
            long expect = sizeOf(u);
            if (expect > 0 && part.length() != expect) {  // a stream that ended early: not a whole picture
                part.delete();
                if (failed == null) failed = name;
                failedCount++;
                continue;
            }
            if (!part.renameTo(out)) {
                part.delete();
                if (failed == null) failed = name;
                failedCount++;
                continue;
            }
            // A picture the phone can open, nothing more: the bounds decode reads no pixels, so a big photo costs nothing.
            BitmapFactory.Options bounds = new BitmapFactory.Options();
            bounds.inJustDecodeBounds = true;
            BitmapFactory.decodeFile(out.getAbsolutePath(), bounds);
            if (bounds.outWidth <= 0 || bounds.outHeight <= 0) {
                out.delete();
                notPicture++;
                continue;
            }
            added++;
            pendingSourceDelete.put(out.getAbsolutePath(), u);  // removed by jModSourceInstalled once the picture is installed
        }
        String msg = added + Lang.t(" picture(s) added", " gambar ditambahkan") + (notPicture > 0 ? ", " + notPicture + Lang.t(" not a picture the phone can open", " bukan gambar yang bisa dibuka HP") : "")
                + (failed != null ? ", " + (failedCount > 1 ? failed + Lang.t(" and ", " dan ") + (failedCount - 1) + Lang.t(" more", " lagi") : failed) + Lang.t(" failed", " gagal") : "");
        event(EV_LOGOS_PICKED, added > 0, msg, null);
    }

    /** Moves the picked video into dir, through a ".part" renamed when whole. The picked original is removed only
     * after the native side installs the staged file (jModSourceInstalled); a video that cannot be saved leaves it alone. */
    private void copyVideo(Uri u, File dir, String purpose) {
        try {
            String name = displayName(u).replaceAll("[\\\\/:*?\"<>|]", "_").replaceAll("^\\.+", "");
            String lower = name.toLowerCase(Locale.ROOT);
            boolean known = false;
            for (String e : VIDEO_EXTS) if (lower.endsWith(e)) known = true;
            if (!known) {  // a name with no video extension (some apps give none): its type says which
                String type = getContentResolver().getType(u);
                String ext = type == null ? null : MimeTypeMap.getSingleton().getExtensionFromMimeType(type);
                if ("video/quicktime".equals(type)) ext = "mov";
                if (ext != null && (ext.equals("mp4") || ext.equals("mov") || ext.equals("mkv"))) { name = name + "." + ext; known = true; }
            }
            if (!known) {
                event(EV_VIDEO_PICKED, false, name + Lang.t(" is not a video the game plays (MP4, MOV, MKV or BIK2)", " bukan video yang dimainkan game (MP4, MOV, MKV atau BIK2)"), purpose);
                return;
            }
            dir.mkdirs();
            long need = sizeOf(u);
            if (need > 0 && dir.getUsableSpace() < need + (64L << 20)) {
                event(EV_VIDEO_PICKED, false, Lang.t("Not enough free storage for this video: it needs ", "Penyimpanan tidak cukup untuk video ini: perlu ") + (need >> 20) + Lang.t(" MB and the phone has ", " MB dan HP punya ")
                        + (dir.getUsableSpace() >> 20) + Lang.t(" MB free.", " MB kosong."), purpose);
                return;
            }
            File out = new File(dir, name), part = new File(dir, name + ".part");
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(part)) {
                if (in == null) throw new java.io.IOException("cannot read");
                byte[] buf = new byte[1 << 20];
                for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
            }
            if (need > 0 && part.length() != need) {  // a stream that ended early: not a whole video
                part.delete();
                event(EV_VIDEO_PICKED, false, Lang.t("The video could not be moved (the file came out short)", "Video tidak bisa dipindahkan (filenya keluar pendek)"), purpose);
                return;
            }
            out.delete();
            if (!part.renameTo(out)) {
                part.delete();
                event(EV_VIDEO_PICKED, false, Lang.t("The video could not be saved", "Video tidak bisa disimpan"), purpose);
                return;
            }
            pendingSourceDelete.put(out.getAbsolutePath(), u);  // removed by jModSourceInstalled once the video is installed
            event(EV_VIDEO_PICKED, true, name, purpose);
        } catch (Throwable t) {  // never an uncaught exception on the copy thread (a vanished file, a full phone ...)
            Log.w(TAG, "launcher: video copy failed", t);
            event(EV_VIDEO_PICKED, false, Lang.t("The video could not be moved: ", "Video tidak bisa dipindahkan: ") + t.getMessage(), purpose);
        }
    }

    /** Moves the picked texture-pack files into dir, through a ".part" renamed when whole. A file that is not a
     * texture pack (a .png / .dds named _<hash>) is skipped with its name in the message. The picked original is
     * removed only after the native side installs the staged file (jModSourceInstalled). */
    private void copyTextures(ArrayList<Uri> uris, File dir) {
        try {
            copyTexturesImpl(uris, dir);
        } catch (Throwable t) {  // never an uncaught exception on the copy thread (a null name, a vanished file ...)
            Log.w(TAG, "launcher: texture copy crashed", t);
            event(EV_TEXTURES_PICKED, false, Lang.t("The texture packs could not be moved: ", "Paket tekstur tidak bisa dipindahkan: ") + t.getMessage(), null);
        }
    }

    private void copyTexturesImpl(ArrayList<Uri> uris, File dir) {
        dir.mkdirs();
        long need = 0;
        for (Uri u : uris) need += sizeOf(u);
        if (need > 0 && dir.getUsableSpace() < need + (64L << 20)) {
            event(EV_TEXTURES_PICKED, false, Lang.t("Not enough free storage for these texture packs: they need ", "Penyimpanan tidak cukup untuk paket tekstur ini: perlu ") + (need >> 20) + Lang.t(" MB and the phone has ", " MB dan HP punya ")
                    + (dir.getUsableSpace() >> 20) + Lang.t(" MB free.", " MB kosong."), null);
            return;
        }
        int copied = 0, skipped = 0;
        String failed = null;  int failedCount = 0;
        for (Uri u : uris) {
            String name = displayName(u).replaceAll("[\\\\/:*?\"<>|]", "_").replaceAll("^\\.+", "");
            if (!isTexturePackName(name)) { skipped++; continue; }
            File out = new File(dir, name), part = new File(dir, name + ".part");
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(part)) {
                if (in == null) throw new java.io.IOException("cannot read");
                byte[] buf = new byte[1 << 20];
                for (int n; (n = in.read(buf)) > 0; ) o.write(buf, 0, n);
            } catch (Exception e) {
                Log.w(TAG, "launcher: texture copy failed for " + u, e);
                part.delete();
                if (failed == null) failed = name;  failedCount++;
                continue;
            }
            long expect = sizeOf(u);
            if (expect > 0 && part.length() != expect) {  // a stream that ended early: not a whole file
                part.delete();
                if (failed == null) failed = name;  failedCount++;
                continue;
            }
            out.delete();
            if (part.renameTo(out)) {
                copied++;
                pendingSourceDelete.put(out.getAbsolutePath(), u);  // removed by jModSourceInstalled once the pack is installed
            } else { part.delete(); if (failed == null) failed = name;  failedCount++; }
        }
        String msg = copied + Lang.t(" texture pack(s) added", " paket tekstur ditambahkan") + (skipped > 0 ? ", " + skipped + Lang.t(" not a texture pack file (.png / .dds named _<hash>)", " bukan file paket tekstur (.png / .dds bernama _<hash>)") : "")
                + (failed != null ? ", " + (failedCount > 1 ? failed + Lang.t(" and ", " dan ") + (failedCount - 1) + Lang.t(" more", " lagi") : failed) + Lang.t(" failed", " gagal") : "");
        event(EV_TEXTURES_PICKED, copied > 0, msg, null);
    }

    /** Moves the picked DLC packs into dir (the game's DLC inbox). A ".part" file first, renamed when whole, so a
     * stopped copy leaves no half pack for the game to try to install. The inbox copy is the install: the game
     * installs each pack once at start and deletes the inbox copy — so the picked original may go as soon as the
     * inbox copy is verified whole. An original that cannot be removed stays as a copy, and the message says so. */
    private void copyDlc(ArrayList<Uri> uris, File dir) {
        try {
            copyDlcImpl(uris, dir);
        } catch (Throwable t) {  // never an uncaught exception on the copy thread (a null name, a vanished file ...)
            Log.w(TAG, "launcher: DLC copy crashed", t);
            event(EV_DLC_ADDED, false, Lang.t("The files could not be moved: ", "File tidak bisa dipindahkan: ") + t.getMessage(), null);
        }
    }

    private void copyDlcImpl(ArrayList<Uri> uris, File dir) {
        dir.mkdirs();
        long need = 0;
        for (Uri u : uris) need += sizeOf(u);
        if (need > 0 && dir.getUsableSpace() < need + (64L << 20)) {
            event(EV_DLC_ADDED, false, Lang.t("Not enough free storage for these files: they need ", "Penyimpanan tidak cukup untuk file-file ini: perlu ") + (need >> 20) + Lang.t(" MB and the phone has ", " MB dan HP punya ")
                    + (dir.getUsableSpace() >> 20) + Lang.t(" MB free. Free some space and try again.", " MB kosong. Kosongkan ruang lalu coba lagi."), null);
            return;
        }
        int copied = 0;
        long bytes = 0;
        String failed = null, kept = null;  // kept = an original that could not be removed after its install
        for (Uri u : uris) {
            String name = displayName(u).replaceAll("[\\\\/:*?\"<>|]", "_");
            File out = new File(dir, name), part = new File(dir, name + ".part");
            long expect = sizeOf(u), written = 0;
            try (InputStream in = getContentResolver().openInputStream(u); OutputStream o = new FileOutputStream(part)) {
                if (in == null) throw new java.io.IOException("cannot read");
                byte[] buf = new byte[1 << 20];
                for (int n; (n = in.read(buf)) > 0; ) { o.write(buf, 0, n); bytes += n; written += n; }
                if (expect > 0 && written != expect) throw new java.io.IOException("the file came out short");
            } catch (Exception e) {
                Log.w(TAG, "launcher: DLC copy failed for " + u, e);
                part.delete();
                failed = name;
                continue;
            }
            out.delete();
            if (!part.renameTo(out)) {
                part.delete();
                failed = name;
                continue;
            }
            copied++;
            // The installed copy is verified whole: the picked original may go now.
            if (!ModSourceDelete.deleteSource(this, u) && kept == null) kept = name;
        }
        String msg = Lang.t("Moved ", "Dipindahkan ") + copied + Lang.t(" of ", " dari ") + uris.size() + Lang.t(" file(s), ", " file, ") + (bytes >> 20) + " MB"
                + (failed != null ? " (" + failed + Lang.t(" failed)", " gagal)") : "")
                + (kept != null ? " (" + Lang.t("the original of ", "asli dari ") + kept + Lang.t(" could not be removed, so it stays as a copy)", " tidak bisa dihapus, jadi tetap sebagai salinan)") : "");
        event(EV_DLC_ADDED, failed == null, msg, null);
    }

    private String displayName(Uri uri) {
        try (Cursor c = getContentResolver().query(uri, new String[] {OpenableColumns.DISPLAY_NAME}, null, null, null)) {
            if (c != null && c.moveToFirst()) {
                String n = c.getString(0);
                if (n != null && !n.isEmpty()) return n;
            }
        } catch (Exception ignored) {
        }
        String s = uri.getLastPathSegment();
        return s != null ? s : "file";
    }

    // ------------------------------------------------------------------ picker answers

    // The move system: a staged file's absolute path -> the picked original it came from.
    // The copy thread records it once the staged copy is verified whole; the native side
    // calls jModSourceInstalled once the file is installed in its final place, and only
    // then is the original removed. A file that is never installed (refused, cancelled,
    // the app killed first) simply stays in the map and its original is never touched.
    private final ConcurrentHashMap<String, Uri> pendingSourceDelete = new ConcurrentHashMap<>();

    /** Called by the native side when a staged mod file is installed: its picked original may go now. */
    public void jModSourceInstalled(String stagedPath) {
        Uri uri = stagedPath == null ? null : pendingSourceDelete.remove(stagedPath);
        if (uri == null && stagedPath != null) {  // the native side may hand back the same file under a rebuilt path: match by name
            String name = new File(stagedPath).getName();
            for (String key : pendingSourceDelete.keySet())
                if (new File(key).getName().equals(name)) { uri = pendingSourceDelete.remove(key); break; }
        }
        if (uri == null) return;
        final Uri src = uri;
        new Thread(() -> {
            if (!ModSourceDelete.deleteSource(LauncherActivity.this, src))
                event(EV_MESSAGE, true, Lang.t("Installed, but the original file could not be removed, so it stays as a copy.", "Terpasang, tapi file asli tidak bisa dihapus, jadi tetap sebagai salinan."), null);
        }, "wwe2k17-modmove").start();
    }

    @Override
    protected void onActivityResult(int requestCode, int resultCode, Intent data) {
        super.onActivityResult(requestCode, resultCode, data);
        boolean ok = resultCode == RESULT_OK;
        if (data == null) {
            if (requestCode == REQ_GAME) event(EV_GAME_PICKED, false, "", null);
            else if (requestCode == REQ_DLC) event(EV_DLC_ADDED, false, "", null);
            else if (requestCode == REQ_EXPORT) event(EV_SAVES_EXPORTED, false, "", null);
            else if (requestCode == REQ_IMPORT) event(EV_SAVES_IMPORTED, false, "", null);
            else if (requestCode == REQ_DRIVER) event(EV_DRIVER_IMPORTED, false, "", null);
            else if (requestCode == REQ_AUDIO) event(EV_SONGS_ADDED, false, "", pendingStem);
            else if (requestCode == REQ_LOGOS) event(EV_LOGOS_PICKED, false, "", null);
            else if (requestCode == REQ_VIDEO) event(EV_VIDEO_PICKED, false, "", pendingStem);
            else if (requestCode == REQ_TEXTURES) event(EV_TEXTURES_PICKED, false, "", null);
            return;
        }
        Uri uri = data.getData();
        if (uri == null) {
            if (requestCode == REQ_FOLDER) event(EV_USER_FOLDER, false, "", null);
            else if (requestCode == REQ_EXPORT) event(EV_SAVES_EXPORTED, false, "", null);
            else if (requestCode == REQ_IMPORT) event(EV_SAVES_IMPORTED, false, "", null);
            return;
        }
        switch (requestCode) {
            case REQ_GAME:
                event(EV_GAME_PICKED, true, uri.toString(), null);
                break;
            case REQ_DLC: {
                if (!ok) { event(EV_DLC_ADDED, false, "", null); break; }
                ArrayList<Uri> uris = new ArrayList<>();
                if (data.getClipData() != null)
                    for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
                else if (data.getData() != null) uris.add(data.getData());
                final String dir = pendingDir;
                if (uris.isEmpty() || dir == null) break;
                event(EV_MESSAGE, true, Lang.t("Moving ", "Memindahkan ") + uris.size() + Lang.t(" file(s)...", " file..."), null);
                final ArrayList<Uri> picked = uris;
                new Thread(() -> copyDlc(picked, new File(dir)), "wwe2k17-dlc").start();
                break;
            }
            case REQ_AUDIO: {
                if (!ok) { event(EV_SONGS_ADDED, false, "", pendingStem); break; }
                ArrayList<Uri> uris = new ArrayList<>();
                if (data.getClipData() != null)
                    for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
                else if (data.getData() != null) uris.add(data.getData());
                final String dir = pendingDir, purpose = pendingStem;
                if (uris.isEmpty() || dir == null) break;
                event(EV_MESSAGE, true, Lang.t("Moving ", "Memindahkan ") + uris.size() + Lang.t(" song(s)...", " lagu..."), null);
                final ArrayList<Uri> picked = uris;
                new Thread(() -> copySongs(picked, new File(dir), purpose == null ? "" : purpose), "wwe2k17-songs").start();
                break;
            }
            case REQ_LOGOS: {
                if (!ok) { event(EV_LOGOS_PICKED, false, "", null); break; }
                ArrayList<Uri> uris = new ArrayList<>();
                if (data.getClipData() != null)
                    for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
                else if (data.getData() != null) uris.add(data.getData());
                final String dir = pendingLogoDir;
                if (uris.isEmpty() || dir == null) break;
                event(EV_MESSAGE, true, Lang.t("Moving ", "Memindahkan ") + uris.size() + Lang.t(" picture(s)...", " gambar..."), null);
                final ArrayList<Uri> picked = uris;
                new Thread(() -> copyLogos(picked, new File(dir)), "wwe2k17-logos").start();
                break;
            }
            case REQ_VIDEO: {
                if (!ok || data.getData() == null || pendingDir == null) {
                    event(EV_VIDEO_PICKED, false, "", pendingStem);  // cancelled: the launcher says nothing
                    break;
                }
                final Uri picked = data.getData();
                final String dir = pendingDir, purpose = pendingStem;
                event(EV_MESSAGE, true, Lang.t("Moving the video...", "Memindahkan video..."), null);
                new Thread(() -> copyVideo(picked, new File(dir), purpose == null ? "" : purpose), "wwe2k17-video").start();
                break;
            }
            case REQ_TEXTURES: {
                if (!ok) { event(EV_TEXTURES_PICKED, false, "", null); break; }
                ArrayList<Uri> uris = new ArrayList<>();
                if (data.getClipData() != null)
                    for (int k = 0; k < data.getClipData().getItemCount(); k++) uris.add(data.getClipData().getItemAt(k).getUri());
                else if (data.getData() != null) uris.add(data.getData());
                final String dir = pendingDir;
                if (uris.isEmpty() || dir == null) break;
                event(EV_MESSAGE, true, Lang.t("Moving ", "Memindahkan ") + uris.size() + Lang.t(" texture pack(s)...", " paket tekstur..."), null);
                final ArrayList<Uri> picked = uris;
                new Thread(() -> copyTextures(picked, new File(dir)), "wwe2k17-textures").start();
                break;
            }
            case REQ_EXPORT: {
                if (!ok || pendingDir == null) { event(EV_SAVES_EXPORTED, false, "", null); break; }
                final Uri picked = uri;
                final File dir = new File(pendingDir);
                new Thread(() -> {
                    try (OutputStream out = getContentResolver().openOutputStream(picked, "w")) {
                        if (out == null) throw new java.io.IOException("cannot open the picked file");
                        int n = SaveZip.export(dir, out);
                        event(EV_SAVES_EXPORTED, true, Lang.t("Save exported (", "Save diekspor (") + n + Lang.t(" files)", " file)"), null);
                    } catch (Exception e) {
                        Log.w(TAG, "launcher: export failed", e);
                        event(EV_SAVES_EXPORTED, false, Lang.t("Export failed: ", "Ekspor gagal: ") + e.getMessage(), null);
                    }
                }, "wwe2k17-export").start();
                break;
            }
            case REQ_IMPORT: {
                if (!ok || pendingDir == null) { event(EV_SAVES_IMPORTED, false, "", null); break; }
                final Uri picked = uri;
                final File dir = new File(pendingDir);
                new Thread(() -> {
                    try (InputStream in = getContentResolver().openInputStream(picked)) {
                        if (in == null) throw new java.io.IOException("cannot read the picked file");
                        int n = SaveZip.importTo(in, dir);
                        event(EV_SAVES_IMPORTED, true, Lang.t("Save imported (", "Save diimpor (") + n + Lang.t(" files); the old one is kept as a backup", " file); yang lama disimpan sebagai cadangan"), null);
                    } catch (Exception e) {
                        Log.w(TAG, "launcher: import failed", e);
                        event(EV_SAVES_IMPORTED, false, Lang.t("Import failed: ", "Impor gagal: ") + e.getMessage(), null);
                    }
                }, "wwe2k17-import").start();
                break;
            }
            case REQ_DRIVER: {
                final Uri picked = uri;
                final String name = displayName(picked);
                final File dir = pendingDir != null ? new File(pendingDir) : new File(getFilesDir(), "drivers");
                event(EV_MESSAGE, true, Lang.t("Adding ", "Menambahkan ") + name + "...", null);
                new Thread(() -> {
                    DriverImport.Result r;
                    try (InputStream in = getContentResolver().openInputStream(picked)) {
                        if (in == null) throw new java.io.IOException("cannot read");
                        r = DriverImport.run(in, name, dir);
                    } catch (Exception e) {
                        Log.w(TAG, "launcher: driver import failed", e);
                        r = new DriverImport.Result();
                        r.message = Lang.t("Could not read ", "Tidak bisa membaca ") + name + ": " + e.getMessage();
                    }
                    event(EV_DRIVER_IMPORTED, r.ok, r.message, r.folder);
                }, "wwe2k17-driver").start();
                break;
            }
            case REQ_FOLDER: {
                File picked = UserFolder.fromTree(this, uri);
                if (picked == null) {
                    event(EV_USER_FOLDER, false, Lang.t("That folder has no path on this phone: use the WWE 2K17 folder instead.", "Folder itu tidak punya path di HP ini: pakai folder WWE 2K17 saja."), null);
                    break;
                }
                withAccess(UserFolder.rootFor(picked));
                break;
            }
            default:
                break;
        }
    }
}
