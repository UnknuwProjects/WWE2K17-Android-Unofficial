// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the game's activity, in its own process (android:process=":game").
// SDL's activity (org.libsdl.app, zlib licence, vendored in the SDK) owns the window, input and sound; this class
// names our libraries, the WWE 2K17 folder and the run's arguments, and asks before Back leaves the game
// ("Quit after a confirm", back to the launcher).
//
// Skeleton status: the process split, the files-folder setup, the arguments (args.txt or the launcher's),
// the exit-request poll and the quit dialog are here, and the touch overlay over the game (TouchOverlay,
// from the launcher's EXTRA_TOUCH choices). NOT here yet, and marked TODO below:
//   - the settings-gear button over the game (it comes back with the in-game settings panel, a later stage);
//   - the shader precompile watch (whether 2K17 needs one is undecided);
//   - the native library names in getLibraries(): {"c++_shared", "rexruntime", "main"} — the 2K17 Android CMake
//     wiring does not exist yet, so these names are unconfirmed.
//   - the native methods (nativeBatteryTemperature, nativeDeviceRam, nativeDevicePower) have their native side in
//     android/perf_overlay_jni.cpp; nativeAppInFront and nativePanelRestartRequested have no native side yet;
//     every call is guarded so a missing library cannot crash the activity.
package com.unknuw.wwe2k17.unofficial;

import android.app.ActivityManager;
import android.app.AlertDialog;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.pm.ActivityInfo;
import android.net.Uri;
import android.os.BatteryManager;
import android.os.Build;
import android.os.Bundle;
import android.os.Handler;
import android.os.Looper;
import android.os.ParcelFileDescriptor;
import android.system.ErrnoException;
import android.system.Os;
import android.util.Log;
import android.view.View;
import android.view.ViewGroup;
import android.view.WindowManager;
import android.window.OnBackInvokedCallback;
import android.window.OnBackInvokedDispatcher;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.text.SimpleDateFormat;
import java.util.ArrayList;
import java.util.Date;
import java.util.List;
import java.util.Locale;

import org.libsdl.app.SDLActivity;

public class GameActivity extends SDLActivity {
    private static final String TAG = "wwe2k17";
    static final String EXTRA_ARGS = "wwe2k17.args", EXTRA_GAME_URI = "wwe2k17.game_uri", EXTRA_TOUCH = "wwe2k17.touch";
    static final String EXTRA_FROM_GAME = "wwe2k17.from_game", EXTRA_BRING_BACK = "wwe2k17.bring_back";
    static final String EXTRA_RESTART_GAME = "wwe2k17.restart_game";
    // The launcher's placeholder for the game file the game's process opens itself.
    private static final String GAME_FD_TOKEN = "@GAME_FD@";
    private static final String BOOT_TRIAL_ARG = "--wwe2k17_boot_trial=";
    private String bootTrial;

    private OnBackInvokedCallback backCallback;
    private AlertDialog quitDialog;
    private boolean fromArgsFile;
    private BroadcastReceiver batteryReceiver;
    private TouchOverlay overlay;

    // Every in-game exit lands in the launcher. The game writes logs/exit_request.txt, this
    // activity polls for it, always, in every kind of run.
    private Handler exitHandler;
    private static final long EXIT_POLL_MS = 400;

    // The overlay's other readings (src/perf_overlay.h): the RAM % and the watts, pushed every 2 s while the game
    // runs (THPS4's overlay-stats cadence). Both are official APIs, which answer on every phone - unlike the
    // sysfs nodes the native readers fall back to.
    private Handler statsHandler;

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        Lang.init(this);
        Lang.refresh();
        UserFolder.migrateIfNeeded(this);  // first-start setup of 0/WWE2K17, before anything reads it
        // The WWE 2K17 folder (0/WWE2K17, or the folder the player picked): the native side makes it the working folder and HOME
        // (logs, user data, files the PC build keeps next to its exe). Set before SDL starts the native thread.
        File files = filesDir();
        try {
            Os.setenv("WWE2K17_FILES_DIR", files.getAbsolutePath(), true);
        } catch (ErrnoException e) {
            Log.e(TAG, "setenv WWE2K17_FILES_DIR failed", e);
        }
        fromArgsFile = new File(files, "args.txt").isFile();
        // Android rebuilding this activity (the process was killed in the background and the player came back, or a
        // bring-back found no game) would start a whole new game with the old arguments. Back to the launcher instead, which says
        // what ended the run. The process ends here, so SDL's onCreate never runs.
        if (!fromArgsFile && (savedInstanceState != null || getIntent().getBooleanExtra(EXTRA_BRING_BACK, false))) {
            Log.i(TAG, "rebuilt by Android: back to the launcher");
            blackBoxNote("Android rebuilt the game's activity after the run ended: back to the launcher, no new game");
            leaveForLauncher();
            return;
        }
        if (new File(new File(files, "logs"), "exit_request.txt").delete()) Log.i(TAG, "removed an old exit request");
        super.onCreate(savedInstanceState);
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
        getWindow().addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON);
        // The picture reaches the screen's edges past the camera cut-out. By default a landscape
        // window stops short of a cut-out on the short edge (a black strip on that side) before Android 15.
        WindowManager.LayoutParams lp = getWindow().getAttributes();
        lp.layoutInDisplayCutoutMode = WindowManager.LayoutParams.LAYOUT_IN_DISPLAY_CUTOUT_MODE_SHORT_EDGES;
        getWindow().setAttributes(lp);

        // Touch controls over the game (the launcher's choices; test runs started with args.txt get none).
        // The view sits above SDL's surface in SDLActivity's layout; the game library gets the pad state
        // through an SDL virtual pad (src/android_touch.h).
        int[] touch = getIntent().getIntArrayExtra(EXTRA_TOUCH);
        int mode = touch != null && touch.length == 4 ? touch[0] : TouchOverlay.MODE_OFF;
        if (fromArgsFile) mode = TouchOverlay.MODE_OFF;
        if (mode != TouchOverlay.MODE_OFF && mLayout != null) {
            overlay = new TouchOverlay(this, mode, touch[1], touch[2], touch[3] != 0);
            mLayout.addView(overlay, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT));
        }

        // The settings gear (the in-game panel): over the game and the touch controls, added even when the touch
        // controls are off (a gear of its own then); its tap toggles the panel, every other touch falls through.
        if (mLayout != null) {
            View gear = overlay != null ? overlay.gear() : new TouchOverlay.GearButton(this);
            mLayout.addView(gear, new ViewGroup.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT,
                    ViewGroup.LayoutParams.MATCH_PARENT));
        }

        exitHandler = new Handler(Looper.getMainLooper());
        exitHandler.postDelayed(this::pollExitRequest, EXIT_POLL_MS);

        // Back asks first (Android 13+ with predictive back: this callback; older: onBackPressed below).
        if (Build.VERSION.SDK_INT >= 33) {
            backCallback = this::askQuit;
            getOnBackInvokedDispatcher().registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, backCallback);
        }

        // The battery's temperature for the performance overlay. Android's battery
        // broadcast, which every app may receive: at once (it is sticky) and whenever it changes.
        batteryReceiver = new BroadcastReceiver() {
            @Override
            public void onReceive(Context context, Intent intent) {
                int tenths = intent.getIntExtra(BatteryManager.EXTRA_TEMPERATURE, Integer.MIN_VALUE);
                if (tenths == Integer.MIN_VALUE) return;
                try {
                    nativeBatteryTemperature(tenths);
                } catch (UnsatisfiedLinkError e) {
                    // (The game's library not loaded yet: the next broadcast brings it.)
                }
            }
        };
        registerReceiver(batteryReceiver, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
        statsHandler = new Handler(Looper.getMainLooper());
        statsHandler.postDelayed(this::pushDeviceStats, 2000);
    }

    // Every 2 s while the game runs: the RAM % from ActivityManager and the watts from BatteryManager's
    // current_now x the broadcast voltage. A property the phone does not implement comes back MIN_VALUE
    // or 0 and nothing is pushed for it: the meter keeps showing "--" instead of a made-up number.
    private void pushDeviceStats() {
        try {
            ActivityManager am = (ActivityManager) getSystemService(ACTIVITY_SERVICE);
            if (am != null) {
                ActivityManager.MemoryInfo info = new ActivityManager.MemoryInfo();
                am.getMemoryInfo(info);
                if (info.totalMem > 0) {
                    int pct = (int) ((info.totalMem - info.availMem) * 100 / info.totalMem);
                    if (pct >= 0 && pct <= 100) nativeDeviceRam(pct);
                }
            }
            BatteryManager bm = (BatteryManager) getSystemService(BATTERY_SERVICE);
            Intent intent = registerReceiver(null, new IntentFilter(Intent.ACTION_BATTERY_CHANGED));
            if (bm != null && intent != null) {
                int ua = bm.getIntProperty(BatteryManager.BATTERY_PROPERTY_CURRENT_NOW);
                int mv = intent.getIntExtra(BatteryManager.EXTRA_VOLTAGE, -1);
                if (ua != Integer.MIN_VALUE && ua != 0 && mv > 0) {
                    long mw = Math.abs((long) ua) * mv / 1000000L;
                    if (mw >= 0 && mw <= Integer.MAX_VALUE) nativeDevicePower((int) mw);
                }
            }
        } catch (Exception e) {
            // (No value this round: the next push tries again.)
        } catch (UnsatisfiedLinkError e) {
            // (The game's library not loaded yet: the next push tries again.)
        }
        if (statsHandler != null) statsHandler.postDelayed(this::pushDeviceStats, 2000);
    }

    @Override
    protected void onDestroy() {
        if (overlay != null) overlay.release();
        if (exitHandler != null) exitHandler.removeCallbacksAndMessages(null);
        if (statsHandler != null) statsHandler.removeCallbacksAndMessages(null);
        if (batteryReceiver != null) {
            try {
                unregisterReceiver(batteryReceiver);
            } catch (IllegalArgumentException e) {
                // (Not registered.)
            }
        }
        if (Build.VERSION.SDK_INT >= 33 && backCallback != null)
            getOnBackInvokedDispatcher().unregisterOnBackInvokedCallback(backCallback);
        super.onDestroy();
        // The native main ended without the game's own exit request (a startup failure, the guest's main thread ending):
        // SDL finishes this activity and the player would land on Home. The launcher instead.
        if (mSDLMainFinished) {
            leaveForLauncher();
        }
    }

    @Override
    protected void onPause() {
        appInFront(false);
        super.onPause();
    }

    @Override
    protected void onResume() {
        super.onResume();
        appInFront(true);
    }

    private static void appInFront(boolean front) {
        try {
            nativeAppInFront(front);
        } catch (UnsatisfiedLinkError e) {
            // (The game's library not loaded yet: nothing is running to tell.)
        }
    }

    // The game is landscape only. SDL asks for an orientation from the game's window when it is made: a resizable window
    // with no SDL_HINT_ORIENTATIONS gets FULL_USER (any way the phone is held), which overrode the manifest's
    // sensorLandscape.
    @Override
    public void setOrientationBis(int w, int h, boolean resizable, String hint) {
        setRequestedOrientation(ActivityInfo.SCREEN_ORIENTATION_SENSOR_LANDSCAPE);
    }

    @Override
    @SuppressWarnings("deprecation")
    public void onBackPressed() {
        askQuit();
    }

    private void askQuit() {
        if (quitDialog != null && quitDialog.isShowing()) return;
        AlertDialog.Builder b = new AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
                .setTitle(Lang.t("Quit to the launcher?", "Keluar ke launcher?"))
                .setMessage(Lang.t("Anything not saved in the game is lost.", "Yang belum disimpan di game akan hilang."))
                .setPositiveButton(Lang.t("Quit", "Keluar"), (d, w) -> quitToLauncher())
                .setNegativeButton(Lang.t("Keep playing", "Lanjut bermain"), null);
        quitDialog = b.create();
        quitDialog.show();
    }

    // The launcher in the same task, then this process ends at once: no game shutdown to wait for. finish() first so Android
    // does not bring this activity back.
    private void quitToLauncher() {
        Log.i(TAG, "quit to the launcher");
        blackBoxNote("the player quit to the launcher");
        leaveForLauncher();
    }

    // Every way out of the game: the launcher, marked as started from here, then this process ends at once.
    private void leaveForLauncher() {
        leaveForLauncher(false);
    }

    // restart = the settings panel asked to come back (EXTRA_RESTART_GAME); the launcher
    // auto-PLAYs once from the restart flag — see QuickStartActivity.
    // Every exit runs through here, so the boot trial goes here too: a clean exit of any kind
    // (quit dialog, settings restart, the game's own exit request) removes it, and a marker
    // left behind means the game died instead of quitting.
    private void leaveForLauncher(boolean restart) {
        removeBootTrial();
        Intent i = new Intent(this, QuickStartActivity.class).putExtra(EXTRA_FROM_GAME, true);
        if (restart) i.putExtra(EXTRA_RESTART_GAME, true);
        startActivity(i);
        finish();
        overridePendingTransition(0, 0);
        android.os.Process.killProcess(android.os.Process.myPid());
    }

    // The settings panel asked for a restart (its RESTART button). The player chose this, so the run
    // got going: the boot trial goes (a player restart is not a failed boot) and the black box says why it ended.
    private void restartToLauncher() {
        Log.i(TAG, "settings restart to the launcher");
        blackBoxNote("the player restarted from the settings panel");
        leaveForLauncher(true);
    }

    private void pollExitRequest() {
        if (panelRestartRequested()) {  // the settings panel's RESTART button (polled with the exit request)
            Log.i(TAG, "the settings panel asked for a restart");
            restartToLauncher();
            return;
        }
        if (new File(new File(filesDir(), "logs"), "exit_request.txt").isFile()) {
            Log.i(TAG, "the game asked for the launcher");
            leaveForLauncher();
            return;
        }
        exitHandler.postDelayed(this::pollExitRequest, EXIT_POLL_MS);
    }

    private File filesDir() {
        return UserFolder.homeDir(this);
    }

    // SDL lives inside librexruntime.so (no libSDL3.so); libmain.so (last) holds SDL_main.
    // TODO: confirm these library names when the Android CMake wiring is written (unconfirmed for 2K17).
    @Override
    protected String[] getLibraries() {
        return new String[] {"c++_shared", "rexruntime", "main"};
    }

    // A test run's arguments: <files>/args.txt, one argument per line. Read once and
    // deleted, so a normal start afterwards does not reuse test arguments. Empty lines and lines starting with # skip.
    // Otherwise the launcher's (EXTRA_ARGS), with its game-file placeholder replaced by the file this process opens.
    @Override
    protected String[] getArguments() {
        File args = new File(filesDir(), "args.txt");
        List<String> list = new ArrayList<>();
        if (args.isFile()) {
            try (BufferedReader r = new BufferedReader(
                    new InputStreamReader(new FileInputStream(args), StandardCharsets.UTF_8))) {
                String line;
                while ((line = r.readLine()) != null) {
                    line = line.trim();
                    if (!line.isEmpty() && !line.startsWith("#")) list.add(line);
                }
            } catch (Exception e) {
                Log.e(TAG, "reading " + args + " failed", e);
            }
            if (!args.delete()) Log.w(TAG, "could not delete " + args);
            scanBootTrial(list);
            addDriverDirs(list);
            addLogFile(list);
            Log.i(TAG, "arguments from args.txt: " + list);
            return list.toArray(new String[0]);
        }
        String[] given = getIntent().getStringArrayExtra(EXTRA_ARGS);
        if (given == null) return new String[0];
        String fd = null;
        for (String a : given) {
            if (a.contains(GAME_FD_TOKEN)) {
                if (fd == null) fd = openGameFile(getIntent().getStringExtra(EXTRA_GAME_URI));
                if (fd == null) continue;  // the game then says it has no game files
                a = a.replace(GAME_FD_TOKEN, fd);
            }
            list.add(a);
        }
        scanBootTrial(list);
        addDriverDirs(list);
        addLogFile(list);
        Log.i(TAG, "arguments from the launcher: " + list);
        return list.toArray(new String[0]);
    }

    // The boot trial marker: whichever argument source the run came from, remember the marker path so a clean exit
    // can remove it (the launcher writes it at PLAY; the args.txt path used to skip this scan, so a test run's
    // marker was never removed and the next start blamed the last run).
    private void scanBootTrial(List<String> args) {
        for (String a : args) {
            if (a.startsWith(BOOT_TRIAL_ARG)) bootTrial = a.substring(BOOT_TRIAL_ARG.length());
        }
    }

    // Android's warnings while the game runs go to the game's log and black box, so a report shows them and the launcher
    // can say why Android closed the game.
    private static native void nativeTrimMemory(int level);

    // The battery's temperature in tenths of a degree C (performance overlay).
    private static native void nativeBatteryTemperature(int tenths);

    // The overlay's RAM % (0-100) and power (mW) from the official APIs (src/perf_overlay.h).
    private static native void nativeDeviceRam(int pct);
    private static native void nativeDevicePower(int mw);

    // True once when the settings panel's RESTART button was pressed (launcher_mobile/ingame_panel.h).
    private static native boolean nativePanelRestartRequested();

    private static boolean panelRestartRequested() {
        try {
            return nativePanelRestartRequested();
        } catch (UnsatisfiedLinkError e) {
            return false;  // the game library is not loaded yet (or has no panel): no restart asked for
        }
    }

    // Native-side lifecycle hook (launcher_mobile / android_lifecycle): whether the app is in front.
    private static native void nativeAppInFront(boolean front);

    @Override
    public void onTrimMemory(int level) {
        super.onTrimMemory(level);
        Log.w(TAG, "onTrimMemory " + level);
        try {
            nativeTrimMemory(level);
        } catch (UnsatisfiedLinkError e) {
            blackBoxNote("memory low (Android trim level " + level + ")");
        }
    }

    private void removeBootTrial() {
        if (bootTrial != null && new File(bootTrial).delete()) Log.i(TAG, "boot trial file removed (the player quit)");
    }

    private void blackBoxNote(String text) {
        File box = new File(new File(filesDir(), "logs"), "startup.txt");
        long before = box.lastModified();
        try (FileOutputStream out = new FileOutputStream(box, true)) {
            double secs = (android.os.SystemClock.elapsedRealtime() - android.os.Process.getStartElapsedRealtime()) / 1000.0;
            out.write((String.format(java.util.Locale.US, "%8.3f  java: ", secs) + text + "\n").getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            Log.w(TAG, "black box note failed", e);
        }
        if (before > 0) box.setLastModified(before);
    }

    // Where libadrenotools' hooks and the bundled custom drivers are
    // (the app's native library folder) and a writable folder it needs on Android 9. Unused unless a driver is chosen.
    // TODO: the --wwe2k17_android_lib_dir / --wwe2k17_android_tmp_dir argument names are this skeleton's intended
    // contract; the native side (android_driver.h) does not read them yet.
    private void addDriverDirs(List<String> list) {
        list.add("--wwe2k17_android_lib_dir=" + getApplicationInfo().nativeLibraryDir + "/");
        list.add("--wwe2k17_android_tmp_dir=" + getCacheDir().getAbsolutePath() + "/");
        UserFolder.addGameArgs(this, list);
    }

    // Round 90: the game log file, the way the PC launcher does it (MainWindow.xaml.cs:775-791).
    // The PC launcher always passes --log_file with a timestamped name and creates logs/ first;
    // our launch path never passed one, so the game fell back to auto-naming the log under
    // exe_dir/logs — which on Android is /system/bin (read-only), so the log could not be created
    // and the game aborted before writing a line (study H1). This argument closes that hole
    // without touching the SDK: ApplyLogCvarOverrides uses the given file. It runs on both
    // argument paths (args.txt and the launcher intent), like scanBootTrial and addDriverDirs.
    // A --log_file already present in the arguments is left alone.
    private void addLogFile(List<String> args) {
        for (String a : args) {
            if (a.startsWith("--log_file=")) return;
        }
        try {
            File logs = new File(filesDir(), "logs");
            if (!logs.isDirectory() && !logs.mkdirs()) return;
            String stamp = new SimpleDateFormat("yyyyMMdd-HHmmss", Locale.US).format(new Date());
            args.add("--log_file=" + new File(logs, "wwe2k17-run-" + stamp + ".log").getAbsolutePath());
        } catch (Exception e) {
            Log.w(TAG, "could not name the game log file", e);
        }
    }

    // The picked game file, opened by this process (the launcher keeps lasting read access to it): /proc/self/fd/N.
    private String openGameFile(String uri) {
        if (uri == null) return null;
        try {
            ParcelFileDescriptor pfd = getContentResolver().openFileDescriptor(Uri.parse(uri), "r");
            if (pfd == null) return null;
            return "/proc/self/fd/" + pfd.detachFd();
        } catch (Exception e) {
            Log.e(TAG, "cannot open the game file " + uri, e);
            return null;
        }
    }
}
