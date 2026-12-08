// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the bypass launcher's copy of the native
// launcher's settings.
//
// QuickStartActivity loads no native library — that is the point of the
// bypass — so it reads launcher_settings.txt itself and builds the same
// game arguments the native launcher's Play() builds. Every default, key,
// clamp and argument below mirrors src/launcher_mobile/mobile_settings.h
// (LoadSettings, SaveSettings, GameArgs, DriverLibrary, DriverArgs); if
// that header changes, this file must change with it. The game itself
// reads nothing from here: GameActivity appends --user_data_root,
// --cache_root, --wwe2k17_photo_dir and the driver folders, exactly as it
// does for the native launcher.
package com.unknuw.wwe2k17.unofficial;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The launcher's settings, read from launcher_settings.txt (key=value). */
final class QuickStartSettings {
    int renderHeight = 720;
    int superSampling = 1;
    int msaa = 4;
    int anisotropy = 16;
    int shadowDimension = 4096;
    double shadowDistance = 2.0;
    int postQuality = 1;
    boolean shadows = true;
    double dofStrength = 1.0;
    boolean dof = true;
    boolean crowd = true;
    int crowdDensity = 100;
    int aspect = 5;
    boolean vsync = true;
    boolean fps60 = true;
    boolean fps60Auto = true;
    int fps60AutoMs = 2000;
    int fpsLock = 60;
    String driver = "";
    String language = "auto";
    int touchMode = 0;
    int touchSize = 100;
    int touchOpacity = 70;
    boolean touchVibrate = false;
    int perfOverlay = 0;
    int perfMeters = 511;
    boolean perfPinned = true;
    int perfX = -1;
    int perfY = -1;
    boolean checkUpdates = true;
    boolean cheatInfFinisher = false;
    boolean cheatInfSignature = false;

    private QuickStartSettings() {}

    /** Reads the file; a missing or unreadable file leaves every default. */
    static QuickStartSettings load(File file) {
        QuickStartSettings s = new QuickStartSettings();
        Map<String, String> kv = new HashMap<>();
        try (BufferedReader r = new BufferedReader(new InputStreamReader(
                new FileInputStream(file), StandardCharsets.UTF_8))) {
            for (String line; (line = r.readLine()) != null; ) {
                int eq = line.indexOf('=');
                if (eq < 0) continue;
                // The native reader takes the first line for a key.
                kv.putIfAbsent(line.substring(0, eq), line.substring(eq + 1));
            }
        } catch (Exception ignored) {
            return s;
        }
        Integer i;
        Double d;
        Boolean b;
        if ((i = getInt(kv, "render_height")) != null) s.renderHeight = i;
        if ((i = getInt(kv, "super_sampling")) != null) s.superSampling = i;
        if ((i = getInt(kv, "msaa")) != null) s.msaa = i;
        if ((i = getInt(kv, "anisotropy")) != null) s.anisotropy = i;
        if ((i = getInt(kv, "shadow_dimension")) != null) s.shadowDimension = i;
        if ((d = getDouble(kv, "shadow_distance")) != null) s.shadowDistance = d;
        if ((i = getInt(kv, "post_quality")) != null) s.postQuality = i;
        if ((b = getBool(kv, "shadows")) != null) s.shadows = b;
        if ((d = getDouble(kv, "dof_strength")) != null) s.dofStrength = d;
        if (kv.containsKey("dof")) {
            if ((b = getBool(kv, "dof")) != null) s.dof = b;
        } else {
            s.dof = s.dofStrength > 0.0;  // a file from before the dof key
        }
        if ((b = getBool(kv, "crowd")) != null) s.crowd = b;
        if ((i = getInt(kv, "crowd_density")) != null) s.crowdDensity = i;
        if ((i = getInt(kv, "aspect")) != null) s.aspect = i;
        if ((b = getBool(kv, "vsync")) != null) s.vsync = b;
        if ((b = getBool(kv, "fps_60")) != null) s.fps60 = b;
        if ((b = getBool(kv, "fps_60_auto")) != null) s.fps60Auto = b;
        if ((i = getInt(kv, "fps_60_auto_ms")) != null) s.fps60AutoMs = i;
        if ((i = getInt(kv, "fps_lock")) != null) s.fpsLock = i;
        if (kv.containsKey("driver")) s.driver = kv.get("driver");
        String language = kv.get("language");
        if (language != null && !language.isEmpty()) s.language = language;
        if ((i = getInt(kv, "touch_mode")) != null) s.touchMode = i;
        if ((i = getInt(kv, "touch_size")) != null) s.touchSize = i;
        if ((i = getInt(kv, "touch_opacity")) != null) s.touchOpacity = i;
        if ((b = getBool(kv, "touch_vibrate")) != null) s.touchVibrate = b;
        if ((i = getInt(kv, "perf_overlay")) != null) s.perfOverlay = i;
        if ((i = getInt(kv, "perf_meters")) != null) s.perfMeters = i;
        if ((b = getBool(kv, "perf_pinned")) != null) s.perfPinned = b;
        if ((i = getInt(kv, "perf_x")) != null) s.perfX = i;
        if ((i = getInt(kv, "perf_y")) != null) s.perfY = i;
        if ((b = getBool(kv, "check_updates")) != null) s.checkUpdates = b;
        if ((b = getBool(kv, "cheat_inf_finisher")) != null) s.cheatInfFinisher = b;
        if ((b = getBool(kv, "cheat_inf_signature")) != null) s.cheatInfSignature = b;
        // Clamp what the UI can write out of range (a hand-edited file).
        s.renderHeight = clamp(s.renderHeight, 0, 2880);
        s.anisotropy = clamp(s.anisotropy, 0, 16);
        s.aspect = clamp(s.aspect, 0, 6);
        s.postQuality = clamp(s.postQuality, 0, 2);
        s.fps60AutoMs = clamp(s.fps60AutoMs, 100, 10000);
        // Steps of 10; a hand-edited value between steps rounds to the nearest one.
        s.crowdDensity = (clamp(s.crowdDensity, 0, 100) + 5) / 10 * 10;
        s.fpsLock = (s.fpsLock == 0 || s.fpsLock == 30 || s.fpsLock == 60) ? s.fpsLock : 0;
        s.touchMode = clamp(s.touchMode, 0, 2);
        s.touchSize = clamp(s.touchSize, 50, 150);
        s.touchOpacity = clamp(s.touchOpacity, 20, 100);
        s.perfOverlay = clamp(s.perfOverlay, 0, 2);
        s.perfMeters = clamp(s.perfMeters, 0, 511);
        s.perfX = clamp(s.perfX, -1, 10000);
        s.perfY = clamp(s.perfY, -1, 10000);
        return s;
    }

    /** Writes the whole file back, in the native launcher's key order. */
    boolean save(File file) {
        StringBuilder out = new StringBuilder();
        out.append("render_height=").append(renderHeight).append('\n');
        out.append("super_sampling=").append(superSampling).append('\n');
        out.append("msaa=").append(msaa).append('\n');
        out.append("anisotropy=").append(anisotropy).append('\n');
        out.append("shadow_dimension=").append(shadowDimension).append('\n');
        out.append("shadow_distance=").append(fmtDouble(shadowDistance)).append('\n');
        out.append("post_quality=").append(postQuality).append('\n');
        out.append("shadows=").append(shadows ? 1 : 0).append('\n');
        out.append("dof_strength=").append(fmtDouble(dofStrength)).append('\n');
        out.append("dof=").append(dof ? 1 : 0).append('\n');
        out.append("crowd=").append(crowd ? 1 : 0).append('\n');
        out.append("crowd_density=").append(crowdDensity).append('\n');
        out.append("aspect=").append(aspect).append('\n');
        out.append("vsync=").append(vsync ? 1 : 0).append('\n');
        out.append("fps_60=").append(fps60 ? 1 : 0).append('\n');
        out.append("fps_60_auto=").append(fps60Auto ? 1 : 0).append('\n');
        out.append("fps_60_auto_ms=").append(fps60AutoMs).append('\n');
        out.append("fps_lock=").append(fpsLock).append('\n');
        out.append("driver=").append(driver).append('\n');
        out.append("language=").append(language).append('\n');
        out.append("touch_mode=").append(touchMode).append('\n');
        out.append("touch_size=").append(touchSize).append('\n');
        out.append("touch_opacity=").append(touchOpacity).append('\n');
        out.append("touch_vibrate=").append(touchVibrate ? 1 : 0).append('\n');
        out.append("perf_overlay=").append(perfOverlay).append('\n');
        out.append("perf_meters=").append(perfMeters).append('\n');
        out.append("perf_pinned=").append(perfPinned ? 1 : 0).append('\n');
        out.append("perf_x=").append(perfX).append('\n');
        out.append("perf_y=").append(perfY).append('\n');
        out.append("check_updates=").append(checkUpdates ? 1 : 0).append('\n');
        out.append("cheat_inf_finisher=").append(cheatInfFinisher ? 1 : 0).append('\n');
        out.append("cheat_inf_signature=").append(cheatInfSignature ? 1 : 0).append('\n');
        try (OutputStream o = new FileOutputStream(file)) {
            o.write(out.toString().getBytes(StandardCharsets.UTF_8));
            return true;
        } catch (Exception ignored) {
            return false;
        }
    }

    /** The game's command line for these settings (mobile_settings.h GameArgs). */
    List<String> gameArgs() {
        List<String> args = new ArrayList<>();
        args.add("--svr_render_scale=" + renderHeight);
        args.add("--bd_supersampling=" + superSampling);
        args.add("--bd_msaa=" + msaa);
        args.add("--bd_anisotropy=" + anisotropy);
        args.add("--bd_shadow_dimension=" + shadowDimension);
        args.add("--bd_shadow_distance=" + fmtDouble(shadowDistance));
        args.add("--bd_post_quality=" + postQuality);
        args.add(boolArg("wwe2k17_shadows", shadows));
        args.add("--bd_dof_strength=" + fmtDouble(dofStrength));
        // The depth-of-field switch the renderer actually reads (wwe12_dof,
        // per draw). bd_dof_strength above is stored but unread; it stays
        // passed on so an old file still loads the same way.
        args.add(boolArg("wwe12_dof", dof));
        args.add(boolArg("wwe12_crowd", crowd));
        args.add("--wwe12_crowd_density=" + crowdDensity);
        args.add("--bd_aspect_ratio=" + aspect);
        args.add(boolArg("bd_vsync", vsync));
        args.add(boolArg("wwe2k17_60fps", fps60));
        args.add(boolArg("wwe2k17_60fps_auto", fps60Auto));
        args.add("--wwe2k17_60fps_auto_ms=" + fps60AutoMs);
        args.add("--wwe2k17_android_fps_lock=" + fpsLock);
        args.add("--wwe2k17_perf_overlay=" + perfOverlay);
        args.add("--wwe2k17_perf_meters=" + perfMeters);
        args.add(boolArg("wwe2k17_perf_pinned", perfPinned));
        args.add("--wwe2k17_perf_x=" + perfX);
        args.add("--wwe2k17_perf_y=" + perfY);
        args.add(boolArg("wwe2k17_cheat_inf_finisher", cheatInfFinisher));
        args.add(boolArg("wwe2k17_cheat_inf_signature", cheatInfSignature));
        // Indonesian ("id") is not a game language: the game loads its
        // English table for it, and the host answers the payload's
        // Indonesian in place (src/indonesian_strings.h). Every other code
        // passes through as the game's language, and the hook stays off.
        if ("id".equals(language)) {
            args.add("--bd_language=en");
            args.add(boolArg("wwe2k17_indonesian", true));
        } else {
            args.add("--bd_language=" + language);
            args.add(boolArg("wwe2k17_indonesian", false));
        }
        return args;
    }

    /** The game's command line for a chosen driver (mobile_settings.h DriverArgs). */
    List<String> driverArgs(File driversDir, File trial) {
        List<String> args = new ArrayList<>();
        if (driver.isEmpty()) return args;
        String library = driverLibrary(new File(driversDir, driver));
        if (library.isEmpty()) return args;  // no info, no guess: phone's driver
        args.add("--wwe2k17_android_driver=" + library);
        args.add("--wwe2k17_android_driver_dir=" + new File(driversDir, driver).getAbsolutePath() + "/");
        if (trial != null) args.add("--wwe2k17_android_driver_trial=" + trial.getAbsolutePath());
        return args;
    }

    /** The driver pack's library name, from its wwe2k17_driver.json ("" = the phone's driver). */
    static String driverLibrary(File folder) {
        File meta = new File(folder, "wwe2k17_driver.json");
        String json;
        try {
            byte[] bytes = java.nio.file.Files.readAllBytes(meta.toPath());
            json = new String(bytes, StandardCharsets.UTF_8);
        } catch (Exception ignored) {
            return "";
        }
        String name = DriverImport.field(json, "library");
        // A library name is a plain file name: no path, no funny characters.
        if (name.isEmpty() || name.indexOf('/') >= 0 || name.indexOf('\\') >= 0) return "";
        return name;
    }

    private static String boolArg(String name, boolean v) {
        return "--" + name + "=" + (v ? "true" : "false");
    }

    /** A double the way C++'s default ostream writes it (6 significant digits: 2, 1.5, 0.5). */
    static String fmtDouble(double v) {
        String s = String.format(Locale.ROOT, "%.6g", v);
        // Java's %g keeps trailing zeros to fill the precision; C's %g (what C++'s default ostream writes)
        // strips them, so strip the mantissa's trailing zeros (and a lone dot) by hand.
        int e = s.indexOf('e');
        String mantissa = e >= 0 ? s.substring(0, e) : s;
        String exp = e >= 0 ? s.substring(e) : "";
        if (mantissa.indexOf('.') >= 0) {
            int end = mantissa.length();
            while (end > 0 && mantissa.charAt(end - 1) == '0') end--;
            if (end > 0 && mantissa.charAt(end - 1) == '.') end--;
            mantissa = mantissa.substring(0, end);
        }
        return mantissa + exp;
    }

    private static int clamp(int v, int lo, int hi) {
        return Math.max(lo, Math.min(hi, v));
    }

    private static final Pattern INT_PREFIX =
            Pattern.compile("^[ \\t]*([+-]?[0-9]+)");
    private static final Pattern DOUBLE_PREFIX =
            Pattern.compile("^[ \\t]*([+-]?([0-9]+(\\.[0-9]*)?|\\.[0-9]+)([eE][+-]?[0-9]+)?)");

    private static Integer getInt(Map<String, String> kv, String key) {
        String v = kv.get(key);
        if (v == null) return null;
        Matcher m = INT_PREFIX.matcher(v);
        if (!m.find()) return null;  // std::stoi throws on no digits: keep the default
        try {
            long n = Long.parseLong(m.group(1));
            if (n > Integer.MAX_VALUE || n < Integer.MIN_VALUE) return null;
            return (int) n;
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static Double getDouble(Map<String, String> kv, String key) {
        String v = kv.get(key);
        if (v == null) return null;
        Matcher m = DOUBLE_PREFIX.matcher(v);
        if (!m.find()) return null;  // std::stod throws on no digits: keep the default
        try {
            return Double.parseDouble(m.group(1));
        } catch (NumberFormatException e) {
            return null;
        }
    }

    private static Boolean getBool(Map<String, String> kv, String key) {
        String v = kv.get(key);
        if (v == null) return null;
        return "1".equals(v) || "true".equals(v);
    }
}
