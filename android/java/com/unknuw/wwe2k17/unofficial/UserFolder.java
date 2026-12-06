// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the player's files folder (0/WWE2K17).
//
// THE one place that decides where the player's own files live. One root, on the phone's own storage:
//   - Environment.getExternalStorageDirectory()/WWE 2K17 (0/WWE2K17) by default, or a folder the player picked (rootFor),
//     which is still honored as an override. The working folder and the player-data folder are the same resolved root
//     (UserFolder.homeDir).
//   - under that root: .launcher/ (the choice, the move journal and marker), logs/, update/, saves/
//     (the game saves; --user_data_root) with saves/cache/ (the shader and pipeline caches; --cache_root; never moved),
//     mods/, dlc/, game/ (default.xex, pac/, movies/, sound/), screenshots/, logos/,
//     touch_layout.txt, launcher_settings.json, args.txt, precompile_return.txt,
//     driver_trial, driver_ask, save_snapshots/, cases/.
// The drivers folder is NOT here: player-imported drivers stay in getFilesDir()/drivers/ (internal storage), because external
// storage is mounted noexec and a .so there cannot load. Nothing in this file puts a driver pack under the new root.
// The native code opens files by path, so a folder on shared storage needs "All files access" (MANAGE_EXTERNAL_STORAGE,
// Android 11+; WRITE_EXTERNAL_STORAGE on Android 9 / 10).
//
// This is a fresh app, so there is no migration from an old layout: a first start writes the marker and the choice stays
// unset ("unasked") until the player picks a folder or PLAYs with the default. The move machinery (journal, commit point,
// rollback) never merges: an item held in both places stops the
// move before anything changes, and no original is deleted until its destination copy is verified.
//
// TODO (launcher_mobile stage): the native side must honor --user_data_root, --cache_root and --wwe2k17_photo_dir
// (addGameArgs). Those argument names are this skeleton's intended contract; the host does not read them yet.
package com.unknuw.wwe2k17.unofficial;

import android.Manifest;
import android.content.Context;
import android.content.pm.PackageManager;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;
import android.provider.DocumentsContract;
import android.util.Log;

import java.io.BufferedReader;
import java.io.File;
import java.io.FileInputStream;
import java.io.FileOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.InputStreamReader;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Collections;
import java.util.HashSet;
import java.util.List;
import java.util.Set;

final class UserFolder {
    private static final String TAG = "wwe2k17";
    static final String DEFAULT = "default";
    private static final String CHOICE_FILE = "user_folder.txt", MOVE_FILE = "user_folder_move.txt",
            MIGRATED = "migrated";
    private static final String ROOT_NAME = "WWE 2K17", MARKER = ".wwe2k17-root";
    private static final String STATE_DIR = ".launcher";
    private static final String ITEM = "item ", DELETE = "delete ";
    private static final String STAGING = ".moving";
    private static final String[][] ITEMS = {
        {"saves", "saves"},
        {"mods", "mods"},
        {"dlc", "dlc"},
        {"game", "game"},
        {"screenshots", "screenshots"},
        {"logos", "logos"},
    };
    private static final int SAVES = 0, PHOTOS = 4;
    private static final String CACHE = "cache";
    private static final int MERGE_OK = 0, MERGE_DEFER = 1, MERGE_NOSPACE = 2;

    interface Progress { void at(long done, long total); }

    static final class Result {
        final boolean ok;
        final String message;
        Result(boolean ok, String message) { this.ok = ok; this.message = message; }
    }

    private UserFolder() {}

    /** The folder offered first: WWE 2K17 on the phone's own storage (0/WWE2K17). */
    static File defaultDir() {
        return new File(Environment.getExternalStorageDirectory(), ROOT_NAME);
    }

    /** The state folder: .launcher/ inside the default root, so the choice is always findable however the home moved. */
    static File stateDir() {
        return new File(defaultDir(), STATE_DIR);
    }

    /** A files folder of ours: never the picked folder itself (its own game / mods / saves / dlc / screenshots folders would be
     * merged into and carried away by a later move back to the default) but a WWE 2K17 folder made inside it, as the default is;
     * the picked folder itself only when it already is a files folder of ours (it holds the marker). */
    static File rootFor(File picked) {
        if (picked == null) return null;
        return new File(picked, MARKER).isFile() ? picked : new File(picked, ROOT_NAME);
    }

    /** null = never chosen; "default"; or a picked folder's path. */
    static String choice(Context c) { return readLine(new File(stateDir(), CHOICE_FILE)); }

    /** The target of a move that has not finished ("default" = back to the default folder), or null. */
    static String moving(Context c) { return readLine(new File(stateDir(), MOVE_FILE)); }

    /** May the app open files by path in shared storage? */
    static boolean allowed(Context c) {
        if (Build.VERSION.SDK_INT >= 30) return Environment.isExternalStorageManager();
        return c.checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == PackageManager.PERMISSION_GRANTED;
    }

    private static boolean isShared(String choice) { return choice != null && !choice.equals(DEFAULT); }

    /** The one root: the default folder, or the folder the player picked. */
    static File homeDir(Context c) {
        migrateIfNeeded(c);
        String ch = choice(c);
        return isShared(ch) ? new File(ch) : defaultDir();
    }

    /** The folder that holds mods/, dlc/ and game/. */
    static File root(Context c) { return homeDir(c); }

    private static File item(File root, boolean shared, int k) { return new File(root, ITEMS[k][shared ? 1 : 0]); }

    static File saves(Context c) { return new File(homeDir(c), ITEMS[SAVES][1]); }
    static File photos(Context c) { return new File(homeDir(c), ITEMS[PHOTOS][1]); }
    static File cache(Context c) { return new File(saves(c), CACHE); }

    /** "unasked", "default", "shared" (a picked folder), "moving" (a move has not finished) or "lost" (the picked folder or All files access is gone). */
    static String state(Context c) {
        migrateIfNeeded(c);
        if (moving(c) != null) return "moving";
        String ch = choice(c);
        if (ch == null) return "unasked";
        if (!isShared(ch)) return DEFAULT;
        File r = new File(ch);
        return allowed(c) && r.isDirectory() && r.canWrite() ? "shared" : "lost";
    }

    /** Every game run (GameActivity): the game's save folder, its caches and photo mode's folder. */
    static void addGameArgs(Context c, List<String> list) {
        if (has(list, "--user_data_root=")) return;
        list.add("--user_data_root=" + saves(c).getAbsolutePath());
        if (!has(list, "--cache_root=")) list.add("--cache_root=" + cache(c).getAbsolutePath());
        if (!has(list, "--wwe2k17_photo_dir=")) list.add("--wwe2k17_photo_dir=" + photos(c).getAbsolutePath());
    }

    private static boolean has(List<String> list, String prefix) {
        for (String a : list) if (a.startsWith(prefix)) return true;
        return false;
    }

    /**
     * The system folder picker's answer (ACTION_OPEN_DOCUMENT_TREE) as a path: the phone's own storage ("primary:WWE2K17") or an
     * SD card ("1234-ABCD:Games"). null = a place with no path (a cloud or app provider). The files folder in it is rootFor's.
     */
    static File fromTree(Context c, Uri tree) {
        if (tree == null || !"com.android.externalstorage.documents".equals(tree.getAuthority())) return null;
        String id;
        try {
            id = DocumentsContract.getTreeDocumentId(tree);
        } catch (Exception e) {
            return null;
        }
        int colon = id == null ? -1 : id.indexOf(':');
        if (colon < 0) return null;
        String vol = id.substring(0, colon), rel = id.substring(colon + 1);
        File base = null;
        if (vol.equals("primary")) base = Environment.getExternalStorageDirectory();
        else if (vol.equals("home")) base = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOCUMENTS);
        else {
            if (Build.VERSION.SDK_INT >= 30) {
                StorageManager sm = c.getSystemService(StorageManager.class);
                if (sm != null)
                    for (StorageVolume v : sm.getStorageVolumes())
                        if (vol.equalsIgnoreCase(v.getUuid()) && v.getDirectory() != null) base = v.getDirectory();
            }
            if (base == null) base = new File("/storage/" + vol);
        }
        return rel.isEmpty() ? base : new File(base, rel);
    }

    /**
     * First-start setup for a fresh app: makes the default root and its state folder, writes the marker that makes the root a
     * files folder of ours, and the migration marker (there is no old layout to migrate from). Idempotent: every later start
     * finds the marker and does nothing. Returns true when the setup is done (or was already done).
     */
    static synchronized boolean migrateIfNeeded(Context c) {
        File state = stateDir();
        File marker = new File(state, MIGRATED);
        if (marker.isFile()) return true;
        if (!state.isDirectory() && !state.mkdirs()) {
            Log.w(TAG, "user folder: cannot make " + state + ": setup waits for the next start");
            return false;
        }
        File dest = defaultDir();
        if (!dest.isDirectory() && !dest.mkdirs()) {
            Log.w(TAG, "user folder: cannot make " + dest + ": setup waits for the next start");
            return false;
        }
        try (OutputStream o = new FileOutputStream(new File(dest, MARKER))) {
            o.write("WWE 2K17 files folder (the app's saves, mods, DLC, game folder, screenshots)\n"
                    .getBytes(StandardCharsets.UTF_8));
        } catch (IOException e) {
            Log.w(TAG, "user folder: cannot write the marker in " + dest, e);
        }
        if (!writeLine(marker, "1")) {
            Log.w(TAG, "user folder: cannot write the marker in " + state + ": setup waits for the next start");
            return false;
        }
        Log.i(TAG, "user folder: ready in " + dest);
        return true;
    }

    /**
     * Moves the player's items to `target` (null = back to the default folder) and makes it the choice. Never a merge: an item
     * with content in both places stops the move before anything changes, naming every such item; an item ours lacks is used as
     * the target has it; an item only ours has moves. Renames where the storage allows, else copies (free space checked first).
     * The journal holds the target, the items taken on, and (written just before the choice) the originals to delete; the choice
     * written is the move's one commit point: before it every way out puts back what was moved, after it the originals are
     * deleted, by this run or by the next start. resume = finishing a move an app kill interrupted (LauncherActivity.onCreate).
     */
    static synchronized Result move(Context c, File target, boolean resume, Progress progress) {
        migrateIfNeeded(c);
        File state = stateDir();
        File journal = new File(state, MOVE_FILE);
        String to = target == null ? DEFAULT : target.getAbsolutePath();
        List<String> lines = readLines(journal);
        if (resume) {
            if (lines.isEmpty()) return new Result(false, "");
            if (lines.get(0).equals(choice(c))) return cleanUp(journal, lines);
        } else if (!writeLines(journal, Collections.singletonList(to))) {
            return new Result(false, Lang.t("The WWE 2K17 folder is not writable: nothing was moved.", "Folder WWE 2K17 tidak bisa ditulis: tidak ada yang dipindahkan."));
        }
        Result r;
        try {
            r = moveImpl(c, state, journal, target, resume ? lines : null, progress);
        } catch (Throwable t) {  // (never an uncaught exception on the move thread)
            Log.w(TAG, "user folder: move failed", t);
            r = new Result(false, Lang.t("The move stopped (", "Pemindahan berhenti (") + t + Lang.t("). Nothing was changed.", "). Tidak ada yang berubah."));
        }
        if (!r.ok) journal.delete();
        return r;
    }

    private static Result cleanUp(File journal, List<String> lines) {
        int n = 0;
        for (String l : lines)
            if (l.startsWith(DELETE)) {
                deleteTree(new File(l.substring(DELETE.length())));
                n++;
            }
        journal.delete();
        Log.i(TAG, "user folder: the move's clean-up finished at this start (" + n + " original(s) deleted)");
        return new Result(true, n > 0 ? Lang.t("Finished cleaning up the old folder after the move of your files (", "Selesai membersihkan folder lama setelah pemindahan file kamu (") + n + Lang.t(" left-over item(s) removed).", " item tersisa dihapus.")
                                      : "");
    }

    private static Result moveImpl(Context c, File state, File journal, File target, List<String> resumed, Progress progress)
            throws IOException {
        String from = choice(c), to = target == null ? DEFAULT : target.getAbsolutePath();
        boolean fromShared = isShared(from), toShared = target != null;
        File fromRoot = fromShared ? new File(from) : defaultDir(), toRoot = toShared ? target : defaultDir();
        if (!allowed(c)) return new Result(false, Lang.t("All files access is off: your files stay where they are.", "Akses Semua file mati: file kamu tetap di tempatnya."));
        if (!toRoot.isDirectory() && !toRoot.mkdirs()) return new Result(false, Lang.t("Could not make the folder ", "Tidak bisa membuat folder ") + toRoot + ".");
        File probe = new File(toRoot, ".wwe2k17_probe");
        try (OutputStream o = new FileOutputStream(probe)) {
            o.write('1');
        } catch (IOException e) {
            return new Result(false, Lang.t("The app cannot write in ", "Aplikasi tidak bisa menulis di ") + toRoot + " (" + e.getMessage() + Lang.t("). Choose another folder.", "). Pilih folder lain."));
        }
        probe.delete();
        String a = fromRoot.getCanonicalPath(), b = toRoot.getCanonicalPath();
        if (a.equals(b)) {
            commit(target);
            journal.delete();
            return new Result(true, Lang.t("Your files are in ", "File kamu ada di ") + toRoot + ".");
        }
        if (b.startsWith(a + File.separator) || a.startsWith(b + File.separator))
            return new Result(false, Lang.t("Choose a folder outside the one your files are in now: nothing was changed.", "Pilih folder di luar folder file kamu sekarang: tidak ada yang berubah."));

        Set<Integer> ours = new HashSet<>();
        if (resumed != null)
            for (String l : resumed)
                if (l.startsWith(ITEM)) ours.add(Integer.parseInt(l.substring(ITEM.length()).trim()));

        List<File[]> ops = new ArrayList<>();
        List<File> arrived = new ArrayList<>();
        List<String> both = new ArrayList<>(), used = new ArrayList<>();
        List<Integer> items = new ArrayList<>();
        for (int k = 0; k < ITEMS.length; k++) {
            File src = item(fromRoot, fromShared, k), dst = item(toRoot, toShared, k);
            boolean keepCache = k == SAVES;  // the caches stay where they are, in the old root's saves/cache
            boolean srcHas = present(src, keepCache), dstHas = present(dst, k == SAVES);
            if (!srcHas) {
                if (dstHas && !ours.contains(k)) used.add(ITEMS[k][1]);
                continue;
            }
            boolean resuming = ours.contains(k);
            if (dstHas && !resuming) {
                both.add(ITEMS[k][1]);
                continue;
            }
            items.add(k);
            if (!dst.exists() && !keepCache) {
                ops.add(new File[] {src, dst});
                continue;
            }
            File[] kids = src.isDirectory() ? src.listFiles() : null;
            if (kids == null) {
                both.add(ITEMS[k][1]);
                continue;
            }
            for (File kid : kids) {
                String name = kid.getName();
                if ((keepCache && name.equals(CACHE)) || name.endsWith(STAGING)) continue;
                File d = new File(dst, name);
                if (!d.exists()) ops.add(new File[] {kid, d});
                else if (resuming) arrived.add(kid);
                else if (!both.contains(ITEMS[k][1])) both.add(ITEMS[k][1]);
            }
        }
        if (!both.isEmpty())
            return new Result(false, Lang.t("Both places hold ", "Kedua tempat menyimpan ") + String.join(", ", both) + " (" + fromRoot + Lang.t(" and ", " dan ") + toRoot + Lang.t("): move or rename ", "): pindahkan atau ganti nama ")
                    + (both.size() == 1 ? Lang.t("one of them", "salah satunya") : Lang.t("one of each", "masing-masing salah satunya")) + Lang.t(" first, or choose another folder. Nothing was changed.", " dulu, atau pilih folder lain. Tidak ada yang berubah."));
        List<String> plan = new ArrayList<>();
        plan.add(to);
        for (int k : items) plan.add(ITEM + k);
        if (!writeLines(journal, plan)) return new Result(false, Lang.t("The WWE 2K17 folder is not writable: nothing was moved.", "Folder WWE 2K17 tidak bisa ditulis: tidak ada yang dipindahkan."));

        List<File[]> renamed = new ArrayList<>(), copy = new ArrayList<>();
        List<File> copied = new ArrayList<>();
        File part = null;
        long need = 0;
        boolean committed = false;
        try {
            for (File[] op : ops) {
                File parent = op[1].getParentFile();
                if (parent != null && !parent.isDirectory()) parent.mkdirs();
                deleteTree(staging(op[1]));
                if (op[0].renameTo(op[1])) renamed.add(op);
                else copy.add(op);
            }
            for (File[] op : copy) need += sizeOf(op[0]);
            long free = toRoot.getUsableSpace();
            if (need > 0 && free < need + (64L << 20))
                return new Result(false, Lang.t("Not enough free storage to move your files: they need ", "Penyimpanan tidak cukup untuk memindahkan file kamu: perlu ") + (need >> 20) + " MB " + Lang.t("and ", "dan ") + toRoot
                        + Lang.t(" has ", " punya ") + (free >> 20) + Lang.t(" MB free. Nothing was changed.", " MB kosong. Tidak ada yang berubah."));
            long[] done = {0};
            byte[] buf = new byte[1 << 20];
            for (File[] op : copy) {
                part = staging(op[1]);
                copyTree(op[0], part, buf, done, need, progress);
                if (!part.renameTo(op[1])) throw new IOException("could not finish " + op[1]);
                part = null;
                copied.add(op[1]);
            }
            List<String> last = new ArrayList<>(plan);
            for (File[] op : copy) last.add(DELETE + op[0].getAbsolutePath());
            for (File f : arrived) last.add(DELETE + f.getAbsolutePath());
            if (!writeLines(journal, last)) throw new IOException("could not write the journal in " + state);
            commit(target);
            committed = true;
        } catch (IOException e) {
            Log.w(TAG, "user folder: move failed", e);
            return new Result(false, Lang.t("Your files could not be moved (", "File kamu tidak bisa dipindahkan (") + e.getMessage() + Lang.t("). Nothing was changed.", "). Tidak ada yang berubah."));
        } finally {
            if (!committed) {
                if (part != null) deleteTree(part);
                for (File f : copied) deleteTree(f);
                undo(renamed);
            }
        }
        for (File[] op : copy) deleteTree(op[0]);
        for (File f : arrived) deleteTree(f);
        for (int k = 0; k < ITEMS.length; k++) {
            File src = item(fromRoot, fromShared, k);
            if (k != SAVES) deleteEmptyDirs(src);
        }
        journal.delete();
        Log.i(TAG, "user folder: now " + toRoot + ": " + ops.size() + " moved (" + copy.size()
                + " copied, " + (need >> 20) + " MB), " + arrived.size() + " arrived before, " + used.size() + " used as found");
        StringBuilder msg = new StringBuilder(Lang.t("Your files are now in ", "File kamu sekarang ada di ") + toRoot + ".");
        if (!used.isEmpty()) msg.append(Lang.t(" Already there and used as they are: ", " Sudah ada di sana dan dipakai apa adanya: ")).append(String.join(", ", used)).append(".");
        return new Result(true, msg.toString());
    }

    private static void commit(File target) throws IOException {
        File root = target == null ? defaultDir() : target;
        try (OutputStream o = new FileOutputStream(new File(root, MARKER))) {
            o.write("WWE 2K17 files folder (the app's saves, mods, DLC, game folder, screenshots)\n".getBytes(StandardCharsets.UTF_8));
        }
        if (!writeLine(new File(stateDir(), CHOICE_FILE), target == null ? DEFAULT : target.getAbsolutePath()))
            throw new IOException("could not write the choice in " + stateDir());
    }

    private static boolean present(File f, boolean ignoreCache) {
        if (f.isFile()) return true;
        File[] kids = f.listFiles();
        if (kids == null) return false;
        for (File k : kids) if (!(ignoreCache && k.getName().equals(CACHE)) && !k.getName().endsWith(STAGING)) return true;
        return false;
    }

    private static File staging(File dst) { return new File(dst.getParentFile(), dst.getName() + STAGING); }

    private static void undo(List<File[]> renamed) {
        for (int i = renamed.size() - 1; i >= 0; --i) {
            File[] op = renamed.get(i);
            if (!op[1].renameTo(op[0])) Log.w(TAG, "user folder: could not put back " + op[1] + " -> " + op[0]);
        }
    }

    private static long sizeOf(File f) {
        if (!f.isDirectory()) return f.length();
        long n = 0;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) n += sizeOf(k);
        return n;
    }

    private static void copyTree(File src, File dst, byte[] buf, long[] done, long total, Progress progress) throws IOException {
        if (src.isDirectory()) {
            if (!dst.isDirectory() && !dst.mkdirs()) throw new IOException("cannot make " + dst);
            File[] kids = src.listFiles();
            if (kids == null) throw new IOException("cannot list " + src);
            for (File k : kids) copyTree(k, new File(dst, k.getName()), buf, done, total, progress);
            return;
        }
        try (InputStream in = new FileInputStream(src); OutputStream out = new FileOutputStream(dst)) {
            for (int n; (n = in.read(buf)) > 0; ) {
                out.write(buf, 0, n);
                done[0] += n;
                if (progress != null) progress.at(done[0], total);
            }
        }
        dst.setLastModified(src.lastModified());
    }

    private static void deleteTree(File f) {
        if (f.isDirectory()) {
            File[] kids = f.listFiles();
            if (kids != null) for (File k : kids) deleteTree(k);
        }
        f.delete();
    }

    private static void deleteEmptyDirs(File f) {
        if (!f.isDirectory()) return;
        File[] kids = f.listFiles();
        if (kids != null) for (File k : kids) deleteEmptyDirs(k);
        kids = f.listFiles();
        if (kids != null && kids.length == 0) f.delete();
    }

    private static String readLine(File f) {
        List<String> l = readLines(f);
        return l.isEmpty() ? null : l.get(0);
    }

    private static List<String> readLines(File f) {
        List<String> out = new ArrayList<>();
        if (!f.isFile()) return out;
        try (BufferedReader r = new BufferedReader(new InputStreamReader(new FileInputStream(f), StandardCharsets.UTF_8))) {
            for (String s; (s = r.readLine()) != null; )
                if (!s.trim().isEmpty()) out.add(s.trim());
        } catch (IOException e) {
            Log.w(TAG, "user folder: cannot read " + f, e);
            out.clear();
        }
        return out;
    }

    private static boolean writeLine(File f, String line) { return writeLines(f, Collections.singletonList(line)); }

    private static boolean writeLines(File f, List<String> lines) {
        File tmp = new File(f.getPath() + ".tmp");
        try {
            try (OutputStream o = new FileOutputStream(tmp)) {
                for (String line : lines) o.write((line + "\n").getBytes(StandardCharsets.UTF_8));
            }
            Files.move(tmp.toPath(), f.toPath(), StandardCopyOption.REPLACE_EXISTING, StandardCopyOption.ATOMIC_MOVE);
            return true;
        } catch (IOException | RuntimeException e) {
            Log.w(TAG, "user folder: cannot write " + f, e);
            if (tmp.isFile()) tmp.delete();
            return false;
        }
    }
}
