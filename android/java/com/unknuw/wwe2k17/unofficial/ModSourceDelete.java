// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: removing a picked file after its mod install (the move system).
// A mod install copies the picked file into the game first and only deletes the picked
// original once the installed copy is verified in place, so a failed or cancelled install
// never costs the player their file. The delete runs on a worker thread: a provider can
// stall, and the install must never wait for it.
//
// The original is usually a content:// URI from the system picker, so there is no single
// delete call: try them in order and take the first that works.
//   1. DocumentsContract.deleteDocument - the Storage Access Framework's own delete.
//   2. ContentResolver.delete - MediaStore URIs (music, pictures, video, downloads).
//   3. A real file path - file:// URIs, and external-storage documents resolved the same
//      way UserFolder does (primary:..., an SD card's volume id, ...), which works because
//      the app holds All Files Access.
// Nothing throws out of here: false (with the reason in the log) means the install keeps
// going and the original stays as a copy.
package com.unknuw.wwe2k17.unofficial;

import android.content.Context;
import android.net.Uri;
import android.os.Build;
import android.os.Environment;
import android.os.storage.StorageManager;
import android.os.storage.StorageVolume;
import android.provider.DocumentsContract;
import android.util.Log;

import java.io.File;

final class ModSourceDelete {
    private static final String TAG = "wwe2k17";

    private ModSourceDelete() {}

    /** Deletes the picked original. True = it is gone (or was already gone). False = it stays. */
    static boolean deleteSource(Context ctx, Uri uri) {
        if (uri == null) return false;
        try {
            if (DocumentsContract.deleteDocument(ctx.getContentResolver(), uri)) return true;
        } catch (Throwable ignored) {
            // Not a document URI, or this provider does not let the app delete: try the next way.
        }
        try {
            if (ctx.getContentResolver().delete(uri, null, null) > 0) return true;
        } catch (Throwable ignored) {
            // Not a MediaStore URI, or the delete needs the player's consent: try the file path.
        }
        File f = resolveFile(ctx, uri);
        if (f != null) {
            if (!f.exists()) return true;
            try {
                if (f.delete()) return true;
            } catch (Throwable ignored) {
            }
        }
        Log.w(TAG, "mod move: could not remove the picked original " + uri);
        return false;
    }

    /** A content:// or file:// URI as a file on the phone's storage, or null when it has no path. */
    private static File resolveFile(Context ctx, Uri uri) {
        if ("file".equals(uri.getScheme())) return new File(uri.getPath());
        if (!"com.android.externalstorage.documents".equals(uri.getAuthority())) return null;
        String id;
        try {
            id = DocumentsContract.getDocumentId(uri);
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
                StorageManager sm = ctx.getSystemService(StorageManager.class);
                if (sm != null)
                    for (StorageVolume v : sm.getStorageVolumes())
                        if (vol.equalsIgnoreCase(v.getUuid()) && v.getDirectory() != null) base = v.getDirectory();
            }
            if (base == null) base = new File("/storage/" + vol);
        }
        return rel.isEmpty() ? base : new File(base, rel);
    }
}
