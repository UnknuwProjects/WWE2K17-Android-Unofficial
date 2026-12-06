// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: read-only access to files in the WWE 2K17 folder for the share sheet ("Share the
// last game log"). A minimal stand-in for androidx's FileProvider (the APK is built without Gradle / androidx):
// content://com.unknuw.wwe2k17.unofficial.files/<path under 0/WWE2K17>. Not exported; the share intent
// grants the receiving app read access to the files it names, nothing else.
package com.unknuw.wwe2k17.unofficial;

import android.content.ContentProvider;
import android.content.ContentValues;
import android.database.Cursor;
import android.database.MatrixCursor;
import android.net.Uri;
import android.os.ParcelFileDescriptor;
import android.provider.OpenableColumns;

import java.io.File;
import java.io.FileNotFoundException;
import java.io.IOException;

public class FileShareProvider extends ContentProvider {
    public static final String AUTHORITY = "com.unknuw.wwe2k17.unofficial.files";

    public static Uri uriFor(File base, File f) throws IOException {
        String b = base.getCanonicalPath(), p = f.getCanonicalPath();
        if (!p.startsWith(b + File.separator)) throw new IOException("outside the WWE 2K17 folder: " + p);
        return new Uri.Builder().scheme("content").authority(AUTHORITY).encodedPath(Uri.encode(p.substring(b.length()), "/")).build();
    }

    private File fileFor(Uri uri) throws FileNotFoundException {
        File base = UserFolder.homeDir(getContext());
        if (base == null || uri.getPath() == null) throw new FileNotFoundException("no WWE 2K17 folder");
        try {
            File f = new File(base, uri.getPath()).getCanonicalFile();
            if (!f.getPath().startsWith(base.getCanonicalPath() + File.separator) || !f.isFile())
                throw new FileNotFoundException(uri.toString());
            return f;
        } catch (IOException e) {
            throw new FileNotFoundException(e.getMessage());
        }
    }

    @Override public boolean onCreate() { return true; }

    @Override
    public ParcelFileDescriptor openFile(Uri uri, String mode) throws FileNotFoundException {
        if (!"r".equals(mode)) throw new FileNotFoundException("read only");
        return ParcelFileDescriptor.open(fileFor(uri), ParcelFileDescriptor.MODE_READ_ONLY);
    }

    @Override
    public Cursor query(Uri uri, String[] projection, String selection, String[] args, String sort) {
        MatrixCursor c = new MatrixCursor(new String[] {OpenableColumns.DISPLAY_NAME, OpenableColumns.SIZE});
        try {
            File f = fileFor(uri);
            c.addRow(new Object[] {f.getName(), f.length()});
        } catch (FileNotFoundException ignored) {
        }
        return c;
    }

    @Override public String getType(Uri uri) { return "application/octet-stream"; }

    @Override public Uri insert(Uri uri, ContentValues values) { throw new UnsupportedOperationException("read only"); }

    @Override public int delete(Uri uri, String selection, String[] args) { throw new UnsupportedOperationException("read only"); }

    @Override public int update(Uri uri, ContentValues values, String selection, String[] args) {
        throw new UnsupportedOperationException("read only");
    }
}
