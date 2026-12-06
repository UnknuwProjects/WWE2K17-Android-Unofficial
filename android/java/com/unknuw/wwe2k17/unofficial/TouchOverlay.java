// Copyright (c) 2026 UnknuwProjects
// SPDX-License-Identifier: GPL-3.0-or-later
// WWE 2K17 Android port: the touch controls drawn over the game.
// TouchPad does the layout, drawing and touch logic; this view hands
// it a Canvas and the touches, and sends the pad state to the game
// library (src/android_touch.h: an SDL virtual pad). Shown always,
// never, or (automatic) only while no controller is connected - the
// launcher's choice; size, opacity and vibrate-on-press come from
// there too.
//
// The controls' places come from touch_layout.txt in the WWE 2K17
// folder (TouchPad.layoutText), and startEdit() lets the player drag
// them (from the launcher: TouchEditActivity, where the view is
// standalone: always shown, no game to send the pad to). DONE writes
// the file, CANCEL leaves it.
//
// The settings gear (top right, GearButton below) opens the in-game
// settings panel (src/launcher_mobile/ingame_panel.h): while the
// panel is open the controls hide, so the touches reach the game
// surface and the panel instead of the pad; the gear stays, it is
// the close control. What is NOT here yet: a menu-touch corner icon
// (this game has no menu-touch system yet), and a music picker (this
// game has none). The performance overlay's draggable bar is guarded
// the same way (nativeHudHit): a touch on the bar while it is
// draggable falls through to the game surface.
package com.unknuw.wwe2k17.unofficial;

import android.content.Context;
import android.graphics.Canvas;
import android.graphics.Paint;
import android.graphics.RectF;
import android.graphics.Typeface;
import android.hardware.input.InputManager;
import android.os.Handler;
import android.os.Looper;
import android.os.VibrationEffect;
import android.os.Vibrator;
import android.util.Log;
import android.view.InputDevice;
import android.view.MotionEvent;
import android.view.View;

import java.io.File;
import java.io.FileOutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;

public class TouchOverlay extends View implements InputManager.InputDeviceListener {
    private static final String TAG = "wwe2k17";
    public static final int MODE_AUTO = 0, MODE_ALWAYS = 1, MODE_OFF = 2;

    // libmain.so (src/android_touch.h). nativeSetActive is false until the game's input system has started SDL's
    // joysticks; the view tries again until it takes.
    static native boolean nativeSetActive(boolean on);
    // Real pads the game's input driver opened (-1 = not known yet: the driver has no such function, or has not
    // seen a pad event). Looked up with dlsym on the native side, so a library without the function still loads.
    static native int nativeRealPads();
    static native void nativeUpdate(int buttons, float lx, float ly, float rx, float ry, float lt, float rt);
    // The performance overlay (FPS HUD stage, later): true when this touch starts on the bar while it is
    // draggable (unpinned), so the pad lets it fall through to the game surface and the bar can be dragged.
    static native boolean nativeHudHit(float x, float y);

    static boolean hudHit(float x, float y) {
        try {
            return nativeHudHit(x, y);
        } catch (UnsatisfiedLinkError e) {
            return false;  // a library without the overlay: never lets a touch through
        }
    }

    // The in-game settings panel (src/launcher_mobile/ingame_panel.h):
    // true while it is open, and the toggle the gear button calls.
    // Guarded the same way as nativeHudHit: a library without the
    // panel never opens it.
    static native boolean nativePanelOpen();
    static native void nativePanelToggle();

    static boolean panelOpen() {
        try {
            return nativePanelOpen();
        } catch (UnsatisfiedLinkError e) {
            return false;
        }
    }

    static void panelToggle() {
        try {
            nativePanelToggle();
        } catch (UnsatisfiedLinkError ignored) {
        }
    }

    /** Told when the edit mode ends (saved = DONE, else CANCEL / Back). */
    public interface EditListener { void onEditEnded(boolean saved); }

    private final TouchPad pad = new TouchPad();
    // The settings gear (top right, same layer as the corner icon);
    // null in the standalone editor. GameActivity adds it above this view.
    private final GearButton gear;
    private final int mode, size, opacity;
    private final boolean vibrate, standalone;
    private final Handler handler = new Handler(Looper.getMainLooper());
    private final CanvasPainter painter = new CanvasPainter();
    private boolean shown, active;
    private EditListener editListener;

    public TouchOverlay(Context context, int mode, int size, int opacity, boolean vibrate) {
        this(context, mode, size, opacity, vibrate, false);
    }

    /** standalone: the launcher's editor (always shown, never talks to the game library). */
    public TouchOverlay(Context context, int mode, int size, int opacity, boolean vibrate, boolean standalone) {
        super(context);
        this.mode = mode;
        this.size = size;
        this.opacity = opacity;
        this.vibrate = vibrate;
        this.standalone = standalone;
        pad.setLayoutText(readLayout(context));
        gear = standalone ? null : new GearButton(context);
        setFocusable(false);
        setVisibility(GONE);  // updateShown shows it when wanted
        if (!standalone) {
            InputManager im = (InputManager) context.getSystemService(Context.INPUT_SERVICE);
            if (im != null) im.registerInputDeviceListener(this, handler);
        }
        updateShown();
    }

    public void release() {
        if (!standalone) {
            InputManager im = (InputManager) getContext().getSystemService(Context.INPUT_SERVICE);
            if (im != null) im.unregisterInputDeviceListener(this);
        }
        handler.removeCallbacksAndMessages(null);
    }

    // ------------------------------------------------------------------ the saved layout and the edit mode

    /** The saved places (the launcher checks the same file: mobile_main.cpp DrawTouch). */
    static File layoutFile(Context c) {
        return new File(UserFolder.homeDir(c), "touch_layout.txt");
    }
    private static String readLayout(Context c) {
        File f = layoutFile(c);
        if (!f.isFile()) return null;
        try {
            return new String(Files.readAllBytes(f.toPath()), StandardCharsets.UTF_8);
        } catch (Exception e) {
            Log.w(TAG, "touch controls: cannot read " + f, e);
            return null;
        }
    }
    // The file replaced whole (a .part then a rename); no file when every control is at its default place.
    private void writeLayout() {
        File f = layoutFile(getContext());
        if (!pad.moved()) {
            if (f.isFile() && !f.delete()) Log.w(TAG, "touch controls: cannot delete " + f);
            Log.i(TAG, "touch controls: default places");
            return;
        }
        File part = new File(f.getPath() + ".part");
        try (FileOutputStream out = new FileOutputStream(part)) {
            out.write(pad.layoutText().getBytes(StandardCharsets.UTF_8));
        } catch (Exception e) {
            Log.w(TAG, "touch controls: cannot write " + part, e);
            return;
        }
        if (!part.renameTo(f)) Log.w(TAG, "touch controls: cannot rename " + part);
        else Log.i(TAG, "touch controls: layout saved\n" + pad.layoutText());
    }

    /** The settings gear's view (GameActivity adds it over this one); null in the standalone editor. */
    public View gear() { return gear; }

    /** True while the controls are on the screen. */
    public boolean controlsShown() { return shown && !portrait; }

    public boolean editing() { return pad.editing(); }

    /** The edit mode: drags move the controls; nothing reaches the game until it ends. */
    public void startEdit(EditListener listener) {
        if (pad.editing()) return;
        editListener = listener;
        pad.startEdit();
        sendPad();
        Log.i(TAG, "touch controls: edit mode");
        invalidate();
    }
    /** Ends the edit mode without keeping the changes (Back while editing). */
    public void cancelEdit() { endEdit(false); }

    private void endEdit(boolean save) {
        if (!pad.editing()) return;
        pad.endEdit(save);
        if (save) writeLayout();
        Log.i(TAG, "touch controls: edit mode " + (save ? "done" : "cancelled"));
        invalidate();
        updateShown();
        EditListener l = editListener;
        editListener = null;
        if (l != null) l.onEditEnded(save);
    }

    private void sendPad() {
        if (standalone) return;
        try {
            nativeUpdate(pad.buttons(), pad.lx(), pad.ly(), pad.rx(), pad.ry(), pad.lt(), pad.rt());
        } catch (UnsatisfiedLinkError ignored) {
        }
    }

    /**
     * Hide the touch controls only when the game's input driver really opened a pad. Android lists devices the
     * game cannot use (an unmapped pad, a keyboard with gamepad buttons); the old check hid the touch controls for them and left no
     * controls at all. Before the game's input is up (-1), or without the native library (the standalone editor), Android's list decides
     * only for the editor; in the game the controls stay shown until the driver says a pad opened.
     */
    private boolean padOpened() {
        try {
            return nativeRealPads() > 0;
        } catch (UnsatisfiedLinkError e) {
            return controllerConnected();
        }
    }

    /** A real controller (not the phone's own buttons, not a virtual device). */
    static boolean controllerConnected() {
        for (int id : InputDevice.getDeviceIds()) {
            InputDevice d = InputDevice.getDevice(id);
            if (d == null || d.isVirtual()) continue;
            int s = d.getSources();
            if ((s & InputDevice.SOURCE_GAMEPAD) == InputDevice.SOURCE_GAMEPAD
                    || (s & InputDevice.SOURCE_JOYSTICK) == InputDevice.SOURCE_JOYSTICK) return true;
        }
        return false;
    }

    private final Runnable recheck = this::updateShown;  // 1 Hz in automatic mode, 200 ms while shown

    private void updateShown() {
        // While the settings panel is open the controls hide: the touches
        // must reach the game surface and the panel, not the pad. The
        // gear stays (it is the close control) and turns red. The 200 ms
        // recheck below keeps polling, so the controls come back when the
        // panel closes.
        boolean panelUp = panelOpen();
        boolean want = !panelUp && (standalone || pad.editing() || mode == MODE_ALWAYS || (mode == MODE_AUTO && !(controllerConnected() && padOpened())));
        if (gear != null) gear.update(shown && !portrait ? pad.boxes() : null, panelUp);
        if (!standalone && mode != MODE_OFF) {
            // Automatic mode: the native pad count changes without any Android event. Look again every 200 ms.
            handler.removeCallbacks(recheck);
            handler.postDelayed(recheck, 200);
        }
        if (want != shown) {
            shown = want;
            setVisibility(shown ? VISIBLE : GONE);
            Log.i(TAG, "touch controls " + (shown ? "shown" : "hidden") + " (mode " + mode + ")");
            if (!shown) pad.cancel();
            updateExclusion();  // Back from the edges whenever the controls are not on the screen
        }
        syncActive();
    }

    // Attach / remove the game's virtual pad to match; retried every second until the game's input is up.
    private final Runnable retry = this::syncActive;
    private void syncActive() {
        handler.removeCallbacks(retry);
        final boolean target = shown;
        if (standalone || target == active) return;
        try {
            if (nativeSetActive(target) || !target) active = target;
        } catch (UnsatisfiedLinkError e) {
            Log.w(TAG, "touch controls: the game library is not loaded yet");
        }
        if (target != active) handler.postDelayed(retry, 1000);
    }

    @Override public void onInputDeviceAdded(int id) { updateShown(); }
    @Override public void onInputDeviceRemoved(int id) { updateShown(); }
    @Override public void onInputDeviceChanged(int id) { updateShown(); }

    // The layout is for a landscape screen only; while the view is taller than wide (a moment during rotation) it draws
    // nothing and lets touches through.
    private boolean portrait;

    // The edge swipe that means Back (gesture navigation) must not fire from a thumb on the left or
    // right controls. Only while the controls are on the screen, and only the lower part of each edge where the stick and the
    // buttons sit: the upper part of either edge is Back again.
    @Override
    protected void onLayout(boolean changed, int l, int t, int r, int b) {
        super.onLayout(changed, l, t, r, b);
        if (changed) updateExclusion();
    }

    private void updateExclusion() {
        if (android.os.Build.VERSION.SDK_INT < 29) return;
        java.util.ArrayList<android.graphics.Rect> rects = new java.util.ArrayList<>();
        int w = getWidth(), h = getHeight();
        if (shown && !portrait && w > 0 && h > 0) {
            int edge = Math.round(48 * getResources().getDisplayMetrics().density);
            int top = h - Math.round(h * 0.4f);
            rects.add(new android.graphics.Rect(0, top, edge, h));
            rects.add(new android.graphics.Rect(w - edge, top, w, h));
        }
        setSystemGestureExclusionRects(rects);
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        portrait = h > w;
        if (portrait) pad.cancel();
        else pad.layout(w, h, size, opacity);
        updateExclusion();
    }

    @Override
    protected void onDraw(Canvas canvas) {
        if (portrait) return;
        painter.canvas = canvas;
        pad.draw(painter);
    }

    @Override
    public boolean onTouchEvent(MotionEvent e) {
        if (!shown || portrait) return false;
        // The performance overlay's bar (FPS HUD stage, later): a touch that starts on it while it is draggable
        // is not the pad's — let it fall through to the game surface, where the bar drags it. The first
        // finger only: a second finger's DOWN cannot un-consume a gesture the pad already owns.
        if (e.getActionMasked() == MotionEvent.ACTION_DOWN && hudHit(e.getX(), e.getY())) return false;
        if (pad.editing()) return onEditTouch(e);
        int before = pad.buttons();
        boolean changed = false;
        int action = e.getActionMasked();
        switch (action) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_POINTER_DOWN: {
                int i = e.getActionIndex();
                changed = pad.down(e.getPointerId(i), e.getX(i), e.getY(i));
                break;
            }
            case MotionEvent.ACTION_MOVE:
                for (int i = 0; i < e.getPointerCount(); i++) changed |= pad.move(e.getPointerId(i), e.getX(i), e.getY(i));
                break;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_POINTER_UP:
                changed = pad.up(e.getPointerId(e.getActionIndex()));
                break;
            case MotionEvent.ACTION_CANCEL:
                changed = pad.cancel();
                break;
            default:
                break;
        }
        if (changed) {
            if (!active) syncActive();
            sendPad();
            if (vibrate && (pad.buttons() & ~before) != 0) buzz();
            invalidate();
        }
        return true;
    }

    private boolean onEditTouch(MotionEvent e) {
        boolean redraw = false;
        int done = TouchPad.EDIT_NONE;
        switch (e.getActionMasked()) {
            case MotionEvent.ACTION_DOWN:
            case MotionEvent.ACTION_POINTER_DOWN: {
                int i = e.getActionIndex();
                redraw = pad.editDown(e.getPointerId(i), e.getX(i), e.getY(i));
                break;
            }
            case MotionEvent.ACTION_MOVE:
                for (int i = 0; i < e.getPointerCount(); i++) redraw |= pad.editMove(e.getPointerId(i), e.getX(i), e.getY(i));
                break;
            case MotionEvent.ACTION_UP:
            case MotionEvent.ACTION_POINTER_UP: {
                int i = e.getActionIndex();
                done = pad.editUp(e.getPointerId(i), e.getX(i), e.getY(i));
                redraw = true;
                break;
            }
            case MotionEvent.ACTION_CANCEL:
                for (int i = 0; i < e.getPointerCount(); i++) pad.editUp(e.getPointerId(i), -1, -1);
                redraw = true;
                break;
            default:
                break;
        }
        if (done == TouchPad.EDIT_DONE) endEdit(true);
        else if (done == TouchPad.EDIT_CANCEL) endEdit(false);
        else if (redraw) invalidate();
        return true;
    }

    private void buzz() {
        Vibrator v = (Vibrator) getContext().getSystemService(Context.VIBRATOR_SERVICE);
        if (v != null && v.hasVibrator()) v.vibrate(VibrationEffect.createOneShot(12, VibrationEffect.DEFAULT_AMPLITUDE));
    }

    /** TouchPad's drawing on an Android Canvas. */
    private static final class CanvasPainter implements TouchPad.Painter {
        Canvas canvas;
        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        CanvasPainter() {
            paint.setTypeface(Typeface.create(Typeface.DEFAULT, Typeface.BOLD));
            paint.setTextAlign(Paint.Align.CENTER);
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
        }
        private void set(int argb, boolean fill, float stroke) {
            paint.setColor(argb);
            paint.setStyle(fill ? Paint.Style.FILL : Paint.Style.STROKE);
            paint.setStrokeWidth(stroke);
        }
        @Override public void circle(float cx, float cy, float r, int argb, boolean fill, float stroke) {
            set(argb, fill, stroke);
            canvas.drawCircle(cx, cy, r, paint);
        }
        @Override public void roundRect(float l, float t, float r, float b, float radius, int argb, boolean fill, float stroke) {
            set(argb, fill, stroke);
            rect.set(l, t, r, b);
            canvas.drawRoundRect(rect, radius, radius, paint);
        }
        @Override public void line(float x0, float y0, float x1, float y1, int argb, float stroke) {
            set(argb, false, stroke);
            canvas.drawLine(x0, y0, x1, y1, paint);
        }
        @Override public void text(String s, float cx, float cy, float size, int argb) {
            set(argb, true, 0);
            paint.setTextSize(size);
            Paint.FontMetrics m = paint.getFontMetrics();
            canvas.drawText(s, cx, cy - (m.ascent + m.descent) / 2, paint);
        }
    }

    /**
     * The settings gear, top right, in the Java overlay layer (above the game and above the touch
     * controls). The game has no gear glyph in its own art, so this one is drawn in-style: a bold angular gear, white on a dark
     * disc, red (#CB0100) while the panel is open - not a thin-line Android settings icon, not a circle with a
     * cog outline. Placement copies the pad's rule (radius 0.042 of the height unit, margin 0.02, walk to the
     * nearest free spot clear of the controls): the top strip is free in the default layout (the face buttons
     * sit lower on the right), so it usually lands top right. A tap on it never reaches the game or the controls; every other touch goes
     * through. It stays visible while the panel is open: it is the close control.
     */
    public static final class GearButton extends View {
        // Sizes in units of the screen's height (TouchPad's unit on a phone).
        static final float R = 0.042f, MARGIN = 0.02f, CLEAR = 0.012f, STEP = 0.01f;

        private final Paint paint = new Paint(Paint.ANTI_ALIAS_FLAG);
        private final RectF rect = new RectF();
        private java.util.List<Object[]> boxes;  // the controls' boxes while they are drawn, else null
        private float cx = -1, cy = -1, r;
        private boolean down, open;

        public GearButton(Context context) {
            super(context);
            setFocusable(false);
            setVisibility(VISIBLE);  // always there in a game (GameActivity only adds it to a game run)
            paint.setStrokeCap(Paint.Cap.ROUND);
            paint.setStrokeJoin(Paint.Join.ROUND);
        }

        /** The overlay's pass: the drawn controls' boxes (null when they are not on the screen) and whether the panel is open. */
        public void update(java.util.List<Object[]> controls, boolean panelOpen) {
            boxes = controls;
            boolean changed = panelOpen != open;
            open = panelOpen;
            if (place() || changed) invalidate();
        }

        // The top-right spot, or the nearest one left along the top edge / down the right edge clear of every control. True when it moved.
        private boolean place() {
            int w = getWidth(), h = getHeight();
            if (w <= 0 || h <= 0 || h > w) return false;
            float unit = Math.min(h, w / TouchPad.kMinAspect);
            r = R * unit;
            float x0 = w - (MARGIN * unit + r), y0 = MARGIN * unit + r, step = STEP * unit, nx = x0, ny = y0;
            for (int k = 0; k * step < w / 2f; k++) {
                if (free(x0 - k * step, y0, unit)) { nx = x0 - k * step; break; }
                if (y0 + k * step < h / 2f && free(x0, y0 + k * step, unit)) { ny = y0 + k * step; break; }
            }
            boolean moved = nx != cx || ny != cy;
            cx = nx;
            cy = ny;
            return moved;
        }

        private boolean free(float x, float y, float unit) {
            if (boxes == null) return true;
            float e = r + CLEAR * unit;
            for (Object[] b : boxes) {
                float[] p = (float[]) b[1];
                if (x - e < p[2] && p[0] < x + e && y - e < p[3] && p[1] < y + e) return false;
            }
            return true;
        }

        @Override
        protected void onSizeChanged(int w, int h, int oldw, int oldh) {
            place();
        }

        private boolean inside(float x, float y) {
            float dx = x - cx, dy = y - cy, reach = r * 1.25f;
            return cx >= 0 && dx * dx + dy * dy <= reach * reach;
        }

        // A finger that goes down on the gear is the gear's until it lifts (a tap when it lifts on it); any other touch goes through.
        @Override
        public boolean onTouchEvent(MotionEvent e) {
            switch (e.getActionMasked()) {
                case MotionEvent.ACTION_DOWN:
                    down = inside(e.getX(), e.getY());
                    if (down) invalidate();
                    return down;
                case MotionEvent.ACTION_UP:
                    if (down) {
                        down = false;
                        if (inside(e.getX(), e.getY())) {
                            panelToggle();
                            open = panelOpen();
                            invalidate();
                        }
                        return true;
                    }
                    return false;
                case MotionEvent.ACTION_CANCEL:
                    if (down) invalidate();
                    down = false;
                    return true;
                default:
                    return down;
            }
        }

        @Override
        protected void onDraw(Canvas canvas) {
            if (cx < 0 || getHeight() > getWidth()) return;  // portrait: nothing (the game is landscape-only)
            // The disc: dark, low opacity, a light rim (brighter while pressed).
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(down ? 0x70000000 : 0x48000000);
            canvas.drawCircle(cx, cy, r, paint);
            paint.setStyle(Paint.Style.STROKE);
            paint.setStrokeWidth(r * 0.07f);
            paint.setColor(down ? 0xC0FFFFFF : 0x80FFFFFF);
            canvas.drawCircle(cx, cy, r, paint);
            // The gear: eight square teeth around a ring, bold and angular; white, red (#CB0100) while the
            // panel is open. The centre is the disc showing through, so it reads as a hole.
            int ink = open ? 0xFFCB0100 : (down ? 0xE0FFFFFF : 0xA0FFFFFF);
            paint.setStyle(Paint.Style.FILL);
            paint.setColor(ink);
            float toothW = r * 0.30f, toothOut = r * 0.92f, toothIn = r * 0.58f, ring = r * 0.62f, hole = r * 0.28f;
            canvas.save();
            canvas.translate(cx, cy);
            for (int k = 0; k < 8; k++) {
                canvas.save();
                canvas.rotate(k * 45f);
                rect.set(-toothW / 2, -toothOut, toothW / 2, -toothIn);
                canvas.drawRect(rect, paint);
                canvas.restore();
            }
            canvas.restore();
            canvas.drawCircle(cx, cy, ring, paint);
            paint.setColor(down ? 0x70000000 : 0x48000000);
            canvas.drawCircle(cx, cy, hole, paint);
        }
    }
}
