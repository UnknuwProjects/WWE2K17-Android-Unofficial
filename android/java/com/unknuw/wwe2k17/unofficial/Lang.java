// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the Java side's language.
//
// Every user-visible Java string goes through t(): the Java side follows
// the LANGUAGE setting like the native launcher and the in-game panel.
// The language comes from the same launcher_settings.txt the native
// launcher reads (0/WWE2K17/launcher_settings.txt, key "language").
//
// refresh() is cheap (one tiny file) and runs whenever a message may
// show, so a language change in the launcher takes effect without
// restarting the app. init() keeps the application context (never an
// activity: the launcher process outlives any one activity).
package com.unknuw.wwe2k17.unofficial;

import android.content.Context;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;

final class Lang {
    private static volatile Context app;
    private static volatile boolean indonesian;

    private Lang() {}

    /** The application context, kept so refresh() needs no activity. */
    static void init(Context c) {
        if (c != null) app = c.getApplicationContext();
    }

    /** Re-reads the language from the settings file (missing file = English). */
    static void refresh() {
        boolean id = false;
        Context c = app;
        if (c != null) {
            try {
                File f = new File(UserFolder.homeDir(c), "launcher_settings.txt");
                try (BufferedReader r = new BufferedReader(new InputStreamReader(
                        new FileInputStream(f), StandardCharsets.UTF_8))) {
                    for (String line; (line = r.readLine()) != null; ) {
                        if (line.startsWith("language=")) {
                            id = "id".equals(line.substring("language=".length()).trim());
                            break;
                        }
                    }
                }
            } catch (Exception ignored) {
            }
        }
        indonesian = id;
    }

    static boolean isIndonesian() { return indonesian; }

    /** The Indonesian text when the launcher runs in Indonesian, else the English one. */
    static String t(String en, String id) { return indonesian ? id : en; }
}
