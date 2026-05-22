#!/usr/bin/env python3
# Arducam 64MP (OV64A40) Live Preview & Focus Control
# Modelled after 16MP cam_calibration.py. Press H to toggle on-screen help.
#
# LensPosition: 0.0 = infinity,  higher = closer (actual max read from camera at startup)

import sys
import os
import time
import datetime
import subprocess
import cv2
import numpy as np
from picamera2 import Picamera2

# -- CONFIG-
CAPTURE_WIDTH  = 4624   # preview capture resolution (half mode ~7.6 fps)
CAPTURE_HEIGHT = 3472
SAVE_WIDTH     = 9248   # single-save resolution (full mode: 9248x6944, 64MP)
SAVE_HEIGHT    = 6944
INIT_LP        = 5.0    # starting LensPosition
FULLSCREEN     = False
SCALE          = None   # None = auto-fit to screen; e.g. 0.5 to override
OUTPUT_DIR     = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")
#-

WIN         = "Arducam 64MP Preview"
LP_MIN      = 0.0
LP_MAX      = 10.0   # updated at startup from camera_controls (may be higher)
ZOOM_MIN    = 1
ZOOM_MAX    = 20
HISTORY_MAX = 80
FONT        = cv2.FONT_HERSHEY_SIMPLEX

KEY_UP    = 65362
KEY_DOWN  = 65364
KEY_LEFT  = 65361
KEY_RIGHT = 65363
KEY_PGUP  = 65365
KEY_PGDN  = 65366
KEY_DEL   = 65535


# -- Screen detection-

def get_screen_size():
    try:
        import re
        out = subprocess.check_output(['xrandr'], text=True, stderr=subprocess.DEVNULL)
        for line in out.splitlines():
            if ' connected' in line:
                m = re.search(r'(\d+)x(\d+)\+', line)
                if m:
                    return int(m.group(1)), int(m.group(2))
    except Exception:
        pass
    return None


def auto_scale(cam_w, cam_h, margin=60):
    screen = get_screen_size()
    if screen is None:
        return 0.4
    sw, sh = screen
    return min(sw / cam_w, (sh - margin) / cam_h)


# -- Utility functions-

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def compute_sharpness(frame, roi=None):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    if roi and roi[2] > 4 and roi[3] > 4:
        x, y, w, h = roi
        gray = gray[y:y + h, x:x + w]
    return cv2.Laplacian(gray, cv2.CV_64F).var()


def apply_peaking(frame, thr=50):
    gray  = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, thr, thr * 2)
    overlay = frame.copy()
    overlay[edges > 0] = (0, 0, 255)
    return cv2.addWeighted(frame, 0.72, overlay, 0.28, 0)


def build_histogram(frame, w=256, h=80):
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    hist = cv2.calcHist([gray], [0], None, [256], [0, 256])
    cv2.normalize(hist, hist, 0, h, cv2.NORM_MINMAX)
    img = np.zeros((h + 4, w, 3), np.uint8)
    for i, val in enumerate(hist):
        v = int(val[0])
        cv2.line(img, (i, h), (i, h - v), (170, 170, 170))
    cv2.rectangle(img, (0, 0), (w - 1, h + 3), (70, 70, 70), 1)
    return img


def build_history_chart(history, w=320, h=110):
    img = np.full((h, w, 3), 45, np.uint8)
    cv2.rectangle(img, (0, 0), (w - 1, h - 1), (80, 80, 80), 1)
    if len(history) < 2:
        cv2.putText(img, "Adjust focus to build chart", (8, h // 2),
                    FONT, 0.36, (140, 140, 140), 1)
        return img
    scores  = [s for _, s in history]
    max_s   = max(scores) if max(scores) > 0 else 1
    pad     = 12
    pts     = []
    for i, (f, s) in enumerate(history):
        x = int(pad + i / (len(history) - 1) * (w - 2 * pad))
        y = int(pad + (1 - s / max_s) * (h - 2 * pad))
        pts.append((x, y))
    for i in range(1, len(pts)):
        cv2.line(img, pts[i - 1], pts[i], (80, 200, 80), 1)
    best_i  = scores.index(max(scores))
    cv2.circle(img, pts[best_i], 4, (0, 255, 255), -1)
    cv2.putText(img, "Best LP=%.2f  s=%.0f" % (history[best_i][0], max_s),
                (6, 11), FONT, 0.36, (0, 255, 255), 1)
    cv2.putText(img, "Now  LP=%.2f  s=%.0f" % (history[-1][0], history[-1][1]),
                (6, h - 4), FONT, 0.36, (180, 180, 180), 1)
    return img


# -- Application state-

class AppState:
    def __init__(self):
        self.lp           = INIT_LP
        self.ev           = 0.0
        self.sharpness    = 0.0
        self.fps          = 0.0
        self._fc          = 0
        self._ft          = time.time()

        self.zoom         = 1
        self.zoom_cx      = 0.5
        self.zoom_cy      = 0.5

        self.roi          = None
        self.roi_mode     = False
        self.roi_anchor   = None
        self.mouse_pos    = (0, 0)

        self.peaking           = False
        self.peak_thr          = 50
        self.show_hist         = False
        self.show_grid         = False
        self.show_cross        = False
        self.show_chart        = False
        self.show_help         = True
        self.show_trackbar     = False
        self._focus_tb_created = False
        self._peak_tb_created  = False

        self.history      = []
        self.msg          = ""
        self.msg_until    = 0.0
        self.scanning     = False

    def tick_fps(self):
        self._fc += 1
        now = time.time()
        if now - self._ft >= 1.0:
            self.fps  = self._fc / (now - self._ft)
            self._fc  = 0
            self._ft  = now

    def set_msg(self, text, secs=2.5):
        self.msg       = text
        self.msg_until = time.time() + secs

    def push_history(self):
        self.history.append((self.lp, self.sharpness))
        if len(self.history) > HISTORY_MAX:
            self.history = self.history[-HISTORY_MAX:]


# -- Mouse callback-

def make_mouse_cb(state):
    def cb(event, x, y, flags, _param):
        state.mouse_pos = (x, y)
    return cb


# -- Help text-

HELP_LINES = [
    "Focus: = / -  (LP+-0.1)   [ / ]  (LP+-0.5)   PgUp/PgDn  (LP+-1.0)   EV: E/W (+-0.5)",
    "Save:  S=single(%dx%d)  B=burst+-0.5(preview res)  A=auto-scan 0-10  C=read meta" % (SAVE_WIDTH, SAVE_HEIGHT),
    "View:  P=peaking  N=hist  O=grid  U=cross  G=chart  F=LP trackbar",
    "Zoom:  Z=in  X=out  Arrows=pan  R=reset  I=set ROI  Del=clear ROI  H=help  Q=quit",
]


# -- HUD and overlays-

def draw_hud(disp, state, cam_w, cam_h):
    dh, dw = disp.shape[:2]

    # Top-left: FPS + resolution
    cv2.putText(disp, "FPS %.1f   %dx%d" % (state.fps, cam_w, cam_h),
                (10, 24), FONT, 0.52, (60, 220, 60), 1, cv2.LINE_AA)

    # Top-right: LP + sharpness + EV
    s_col = (0, 255, 200) if state.sharpness > 200 else (0, 180, 255)
    label = "LP: %.2f   Sharp: %.0f   EV: %+.1f" % (state.lp, state.sharpness, state.ev)
    (lw, _), _ = cv2.getTextSize(label, FONT, 0.52, 1)
    cv2.putText(disp, label, (dw - lw - 10, 24), FONT, 0.52, s_col, 1, cv2.LINE_AA)

    # Active-mode badges
    badges = []
    if state.zoom > 1:  badges.append("ZOOM %dx" % state.zoom)
    if state.peaking:   badges.append("PEAK")
    if state.show_grid: badges.append("GRID")
    if state.roi:       badges.append("ROI")
    if badges:
        badge_text = "  ".join(badges)
        (bw, _), _ = cv2.getTextSize(badge_text, FONT, 0.44, 1)
        cv2.putText(disp, badge_text, (dw - bw - 10, 46),
                    FONT, 0.44, (220, 180, 60), 1, cv2.LINE_AA)

    # Floating message
    if state.msg and time.time() < state.msg_until:
        (mw, mh), _ = cv2.getTextSize(state.msg, FONT, 0.7, 2)
        mx = (dw - mw) // 2
        my = dh // 2
        cv2.rectangle(disp, (mx - 8, my - mh - 6), (mx + mw + 8, my + 6), (20, 20, 20), -1)
        cv2.putText(disp, state.msg, (mx, my), FONT, 0.7, (0, 255, 220), 2, cv2.LINE_AA)

    # Help bar
    if state.show_help:
        for i, line in enumerate(reversed(HELP_LINES)):
            cv2.putText(disp, line, (8, dh - 8 - i * 15),
                        FONT, 0.36, (190, 190, 190), 1, cv2.LINE_AA)


def draw_overlays(disp, state, frame_full, dw, dh):
    # 3x3 grid
    if state.show_grid:
        for i in [1, 2]:
            cv2.line(disp, (dw * i // 3, 0), (dw * i // 3, dh), (90, 90, 90), 1)
            cv2.line(disp, (0, dh * i // 3), (dw, dh * i // 3), (90, 90, 90), 1)

    # Center crosshair
    if state.show_cross:
        cx, cy = dw // 2, dh // 2
        cv2.line(disp,   (cx - 22, cy), (cx + 22, cy), (0, 200, 255), 1)
        cv2.line(disp,   (cx, cy - 22), (cx, cy + 22), (0, 200, 255), 1)
        cv2.circle(disp, (cx, cy), 3, (0, 200, 255), 1)

    # ROI box
    if state.roi:
        x, y, w, h = state.roi
        cv2.rectangle(disp, (x, y), (x + w, y + h), (60, 240, 60), 1)

    # ROI drag preview
    if state.roi_mode and state.roi_anchor:
        x0, y0 = state.roi_anchor
        x1, y1 = state.mouse_pos
        cv2.rectangle(disp, (x0, y0), (x1, y1), (0, 220, 255), 1)
        cv2.putText(disp, "ROI: press I to confirm  Del to cancel",
                    (10, 50), FONT, 0.45, (0, 220, 255), 1, cv2.LINE_AA)

    # Zoom picture-in-picture (bottom-right)
    if state.zoom > 1 and frame_full is not None:
        fh, fw = frame_full.shape[:2]
        cx_f   = int(state.zoom_cx * fw)
        cy_f   = int(state.zoom_cy * fh)
        hw     = fw // (2 * state.zoom)
        hh     = fh // (2 * state.zoom)
        x1     = clamp(cx_f - hw, 0, fw)
        y1     = clamp(cy_f - hh, 0, fh)
        x2     = clamp(cx_f + hw, 0, fw)
        y2     = clamp(cy_f + hh, 0, fh)
        if x2 > x1 and y2 > y1:
            crop  = frame_full[y1:y2, x1:x2]
            iw, ih = dw // 3, dh // 3
            inset  = cv2.resize(crop, (iw, ih))
            ox, oy = dw - iw - 4, dh - ih - 4
            disp[oy:oy + ih, ox:ox + iw] = inset
            cv2.rectangle(disp, (ox, oy), (ox + iw - 1, oy + ih - 1), (200, 200, 200), 1)
            cv2.putText(disp, "%dx" % state.zoom, (ox + 4, oy + 14),
                        FONT, 0.45, (255, 255, 255), 1)
            # Mark zoom region on main view
            bx1 = int(x1 / fw * dw)
            by1 = int(y1 / fh * dh)
            bx2 = int(x2 / fw * dw)
            by2 = int(y2 / fh * dh)
            cv2.rectangle(disp, (bx1, by1), (bx2, by2), (200, 200, 200), 1)


def paste_panel(disp, panel, x, y):
    dh, dw   = disp.shape[:2]
    ph, pw   = panel.shape[:2]
    x2, y2   = min(x + pw, dw), min(y + ph, dh)
    pw2, ph2 = x2 - x, y2 - y
    if pw2 > 0 and ph2 > 0:
        disp[y:y2, x:x2] = panel[:ph2, :pw2]


# -- Focus control-

def set_focus(picam2, state, delta):
    state.lp = round(clamp(state.lp + delta, LP_MIN, LP_MAX), 2)
    picam2.set_controls({"AfMode": 0, "LensPosition": state.lp})
    state.push_history()


# -- Auto scan-

def run_auto_scan(picam2, state):
    print("\n[SCAN] Sweeping LP %.1f -> %.1f (step 0.5) ..." % (LP_MIN, LP_MAX))
    state.scanning = True
    state.set_msg("Scanning... please wait", secs=60)

    n_steps   = int(round(LP_MAX / 0.5)) + 1
    positions = [round(i * 0.5, 1) for i in range(n_steps) if round(i * 0.5, 1) <= LP_MAX]
    results   = []

    for lp in positions:
        picam2.set_controls({"AfMode": 0, "LensPosition": lp})
        time.sleep(0.7)
        frame = picam2.capture_array()
        score = compute_sharpness(frame)
        results.append((lp, score))
        print("  LP=%.1f   sharpness=%.1f" % (lp, score))

    if results:
        best_lp, best_s = max(results, key=lambda r: r[1])
        print("[SCAN] Best LP=%.2f  sharpness=%.1f\n" % (best_lp, best_s))
        picam2.set_controls({"AfMode": 0, "LensPosition": best_lp})
        state.lp = best_lp
        state.set_msg("Best LP=%.2f  sharp=%.0f" % (best_lp, best_s), secs=4)
        state.history.extend(results)
        state.history = state.history[-HISTORY_MAX:]
    else:
        state.set_msg("Scan failed: no frames", secs=3)

    state.scanning = False


# -- Image saving-

def _ts():
    return datetime.datetime.now().strftime("%Y%m%d_%H%M%S")


def save_single(picam2, state, out_dir):
    # Use rpicam-still to avoid OOM on full-res (SAVE_WIDTH x SAVE_HEIGHT).
    # Picamera2 must be stopped first since both share the camera hardware.
    fname    = "%s_lp%.2f_s%.0f.jpg" % (_ts(), state.lp, state.sharpness)
    path     = os.path.join(out_dir, fname)
    mode_str = "%d:%d:12:P" % (SAVE_WIDTH, SAVE_HEIGHT)
    picam2.stop()
    cmd = (
        "rpicam-still -n --immediate --mode %s "
        "--lens-position %.2f --ev %.1f -o %s"
        % (mode_str, state.lp, state.ev, path)
    )
    ret = os.system(cmd)
    picam2.start()
    time.sleep(1)
    picam2.set_controls({"AfMode": 0, "LensPosition": state.lp})
    if ret == 0:
        print("[SAVE] %s" % path)
        state.set_msg("Saved: %s" % fname)
    else:
        print("[SAVE] Error: rpicam-still failed (exit %d)" % ret)
        state.set_msg("Save failed (exit %d)" % ret)


def save_burst(picam2, state, out_dir):
    offsets  = [-0.5, -0.25, 0.0, 0.25, 0.5]
    vals     = [round(clamp(state.lp + d, LP_MIN, LP_MAX), 2) for d in offsets]
    orig_lp  = state.lp
    print("[BURST] LP values: %s" % vals)
    saved = 0
    for v in vals:
        picam2.set_controls({"AfMode": 0, "LensPosition": v})
        time.sleep(0.5)
        frame = picam2.capture_array()   # preview resolution for speed
        score = compute_sharpness(frame)
        fname = "%s_lp%.2f_s%.0f.jpg" % (_ts(), v, score)
        cv2.imwrite(os.path.join(out_dir, fname), frame)
        print("  saved: %s" % fname)
        saved += 1
    picam2.set_controls({"AfMode": 0, "LensPosition": orig_lp})
    state.lp = orig_lp
    state.set_msg("Burst: %d images (preview res)" % saved, secs=3)


# -- Main-

def main():
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    state = AppState()

    picam2 = Picamera2()
    config = picam2.create_preview_configuration(
        main={"size": (CAPTURE_WIDTH, CAPTURE_HEIGHT), "format": "RGB888"}
    )
    picam2.configure(config)
    picam2.start()
    time.sleep(2)

    # Read actual LP range from camera (overrides module-level LP_MAX)
    global LP_MAX
    lp_ctrl = picam2.camera_controls.get("LensPosition")
    if lp_ctrl and len(lp_ctrl) >= 2 and lp_ctrl[1] > 0:
        LP_MAX = float(lp_ctrl[1])
    print("[INFO] LensPosition range: %.2f - %.2f" % (LP_MIN, LP_MAX))

    picam2.set_controls({"AfMode": 0, "LensPosition": state.lp})

    scale = SCALE if SCALE is not None else auto_scale(CAPTURE_WIDTH, CAPTURE_HEIGHT)
    dw    = int(CAPTURE_WIDTH  * scale)
    dh    = int(CAPTURE_HEIGHT * scale)

    cv2.namedWindow(WIN, cv2.WINDOW_NORMAL)
    cv2.resizeWindow(WIN, dw, dh)
    if FULLSCREEN:
        cv2.setWindowProperty(WIN, cv2.WND_PROP_FULLSCREEN, cv2.WINDOW_FULLSCREEN)
    cv2.setMouseCallback(WIN, make_mouse_cb(state))

    screen     = get_screen_size()
    screen_str = ("%dx%d" % screen) if screen else "unknown"
    print("[INFO] Capture: %dx%d   Display: %dx%d   Scale=%.3f" % (
          CAPTURE_WIDTH, CAPTURE_HEIGHT, dw, dh, scale))
    print("[INFO] Screen: %s   Output: %s" % (screen_str, OUTPUT_DIR))
    print()
    print("=" * 58)
    print("  CONTROLS  (LP: 0.0=infinity  %.2f=closest)" % LP_MAX)
    print("=" * 58)
    print("  Focus")
    print("    = / -          LP +0.1 / -0.1  (fine)")
    print("    [ / ]          LP +0.5 / -0.5  (medium)")
    print("    PgUp / PgDn    LP +1.0 / -1.0  (coarse)")
    print("    F              toggle LP trackbar slider")
    print("    C              read LensPosition from metadata")
    print()
    print("  Exposure")
    print("    E / W          EV +0.5 / -0.5")
    print()
    print("  Capture")
    print("    S              save single full-res  (%dx%d)" % (SAVE_WIDTH, SAVE_HEIGHT))
    print("    B              burst: 5 images LP+-0.5 (preview res)")
    print("    A              auto-scan LP 0.0-%.1f, jump to best" % LP_MAX)
    print()
    print("  Zoom  (picture-in-picture inset, bottom-right)")
    print("    Z / X          zoom in / out  (1x - 8x)")
    print("    Arrow keys     pan inset center")
    print("    R              reset zoom to 1x center")
    print()
    print("  Overlays")
    print("    P              focus peaking (red edges)")
    print("    N              brightness histogram")
    print("    O              3x3 grid")
    print("    U              center crosshair")
    print("    G              LP/sharpness history chart")
    print("    H              toggle on-screen help bar")
    print()
    print("  ROI  (restrict sharpness measurement to a region)")
    print("    I              1st press: anchor corner")
    print("                   2nd press: confirm ROI")
    print("    Del            cancel / clear ROI")
    print()
    print("    Q              quit")
    print("=" * 58)
    print()

    while True:
        frame = picam2.capture_array()
        frame = cv2.cvtColor(frame, cv2.COLOR_RGB2BGR)
        state.tick_fps()

        # Sharpness on full capture frame (optionally inside ROI)
        full_roi = None
        if state.roi:
            rx, ry, rw, rh = state.roi
            sx = CAPTURE_WIDTH  / dw
            sy = CAPTURE_HEIGHT / dh
            full_roi = (int(rx * sx), int(ry * sy), int(rw * sx), int(rh * sy))
        state.sharpness = compute_sharpness(frame, full_roi)

        # Build display frame
        disp = cv2.resize(frame, (dw, dh))
        if state.peaking:
            disp = apply_peaking(disp, state.peak_thr)

        draw_overlays(disp, state, frame, dw, dh)

        if state.show_hist:
            hist_img = build_histogram(frame)
            paste_panel(disp, hist_img, dw - hist_img.shape[1] - 270, 60)

        if state.show_chart:
            chart = build_history_chart(state.history)
            paste_panel(disp, chart, 8, dh - chart.shape[0] - 55)

        draw_hud(disp, state, CAPTURE_WIDTH, CAPTURE_HEIGHT)
        cv2.imshow(WIN, disp)

        key = cv2.waitKey(1)
        if key == -1:
            continue
        k8 = key & 0xFF

        # Quit
        if k8 in (ord('q'), ord('Q')):
            break

        # Focus
        elif k8 in (ord('='), ord('+')):
            set_focus(picam2, state, +0.1)
        elif k8 in (ord('-'), ord('_')):
            set_focus(picam2, state, -0.1)
        elif k8 == ord(']'):
            set_focus(picam2, state, +0.5)
        elif k8 == ord('['):
            set_focus(picam2, state, -0.5)
        elif key == KEY_PGUP:
            set_focus(picam2, state, +1.0)
        elif key == KEY_PGDN:
            set_focus(picam2, state, -1.0)

        # Pan (moves zoom inset center)
        elif key == KEY_UP:
            state.zoom_cy = clamp(state.zoom_cy - 0.05, 0.05, 0.95)
        elif key == KEY_DOWN:
            state.zoom_cy = clamp(state.zoom_cy + 0.05, 0.05, 0.95)
        elif key == KEY_LEFT:
            state.zoom_cx = clamp(state.zoom_cx - 0.05, 0.05, 0.95)
        elif key == KEY_RIGHT:
            state.zoom_cx = clamp(state.zoom_cx + 0.05, 0.05, 0.95)

        # Zoom
        elif k8 in (ord('z'), ord('Z')):
            state.zoom = clamp(state.zoom + 1, ZOOM_MIN, ZOOM_MAX)
        elif k8 in (ord('x'), ord('X')):
            state.zoom = clamp(state.zoom - 1, ZOOM_MIN, ZOOM_MAX)
        elif k8 in (ord('r'), ord('R')):
            state.zoom = 1
            state.zoom_cx, state.zoom_cy = 0.5, 0.5

        # EV
        elif k8 in (ord('e'), ord('E')):
            state.ev = round(clamp(state.ev + 0.5, -4.0, 4.0), 1)
            picam2.set_controls({"ExposureValue": state.ev})
            state.set_msg("EV = %+.1f" % state.ev)
        elif k8 in (ord('w'), ord('W')):
            state.ev = round(clamp(state.ev - 0.5, -4.0, 4.0), 1)
            picam2.set_controls({"ExposureValue": state.ev})
            state.set_msg("EV = %+.1f" % state.ev)

        # Capture
        elif k8 in (ord('s'), ord('S')):
            if not state.scanning:
                save_single(picam2, state, OUTPUT_DIR)
        elif k8 in (ord('b'), ord('B')):
            if not state.scanning:
                save_burst(picam2, state, OUTPUT_DIR)
        elif k8 in (ord('a'), ord('A')):
            if not state.scanning:
                run_auto_scan(picam2, state)

        # Read metadata LP
        elif k8 in (ord('c'), ord('C')):
            meta = picam2.capture_metadata()
            lp   = meta.get("LensPosition")
            if lp is not None:
                state.lp = round(lp, 2)
                print("[META] LensPosition=%.2f" % state.lp)
                state.set_msg("LP from metadata: %.2f" % state.lp)

        # Focus peaking
        elif k8 in (ord('p'), ord('P')):
            state.peaking = not state.peaking
            if state.peaking and not state._peak_tb_created:
                cv2.createTrackbar('Peak thr', WIN, state.peak_thr, 150,
                                   lambda v: setattr(state, 'peak_thr', max(10, v)))
                state._peak_tb_created = True

        # ROI
        elif k8 in (ord('i'), ord('I')):
            if not state.roi_mode:
                state.roi_mode   = True
                state.roi_anchor = state.mouse_pos
                state.roi        = None
            else:
                x0, y0 = state.roi_anchor
                x1, y1 = state.mouse_pos
                rw, rh = abs(x1 - x0), abs(y1 - y0)
                if rw > 5 and rh > 5:
                    state.roi = (min(x0, x1), min(y0, y1), rw, rh)
                state.roi_mode   = False
                state.roi_anchor = None

        # Overlays
        elif k8 in (ord('n'), ord('N')):
            state.show_hist  = not state.show_hist
        elif k8 in (ord('o'), ord('O')):
            state.show_grid  = not state.show_grid
        elif k8 in (ord('u'), ord('U')):
            state.show_cross = not state.show_cross
        elif k8 in (ord('g'), ord('G')):
            state.show_chart = not state.show_chart
        elif k8 in (ord('h'), ord('H')):
            state.show_help  = not state.show_help

        # LP trackbar
        elif k8 in (ord('f'), ord('F')):
            state.show_trackbar = not state.show_trackbar
            if state.show_trackbar and not state._focus_tb_created:
                def on_focus_tb(v, _picam2=picam2, _state=state):
                    _state.lp = round(v / 10.0, 2)
                    _picam2.set_controls({"AfMode": 0, "LensPosition": _state.lp})
                    _state.push_history()
                cv2.createTrackbar('LP x10 (0=inf)', WIN, int(state.lp * 10), 100, on_focus_tb)
                state._focus_tb_created = True

        # Clear ROI
        elif key == KEY_DEL or k8 == 127:
            state.roi        = None
            state.roi_mode   = False
            state.roi_anchor = None

    picam2.stop()
    picam2.close()
    cv2.destroyAllWindows()
    print("[INFO] Exited")


if __name__ == "__main__":
    main()
