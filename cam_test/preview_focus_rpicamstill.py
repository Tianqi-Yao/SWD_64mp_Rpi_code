#!/usr/bin/env python3
# Live focus preview + control using rpicam-still subprocess.
# Native preview window -- correct colors, no Picamera2 frame buffer.
# Focus/EV/ROI changes restart the preview process with updated parameters.
# Zoom uses --roi (true sensor crop, not software zoom).
# LP and focus metric shown in preview window title bar via --info-text.
#
# LensPosition: 0.0 = infinity, higher = closer (~9-10cm at max)
#
# Usage: python3 preview_focus_rpicamstill.py

import os
import sys
import time
import select
import termios
import tty
import subprocess
import shutil
import cv2
from datetime import datetime

# -- Config --
PREVIEW_X  = 100          # preview window X position on screen
PREVIEW_Y  = 50           # preview window Y position on screen
PREVIEW_W  = 1280         # preview window width  (pixels on screen)
PREVIEW_H  = 720          # preview window height (pixels on screen)
INIT_LP    = 5.0          # starting LensPosition
SCAN_STEP  = 0.5          # LP step for auto-scan
OUTPUT_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "captures")

LP_MIN   = 0.0
LP_USER_MAX = 16.0        # hard cap regardless of what camera reports
LP_MAX   = LP_USER_MAX    # updated at startup by reading camera controls
EV_MIN   = -4.0
EV_MAX   =  4.0
ZOOM_MIN = 1
ZOOM_MAX = 20

DEBOUNCE_S    = 0.25      # restart preview this many seconds after last key
RESTART_DELAY = 0.15      # wait between terminate and start

# Info shown in rpicam-still window title bar
INFO_FMT = (
    "LP=%lp  Focus=%focus  FPS=%fps  "
    "Exp=%exp us  AG=%ag  DG=%dg  AF=%afstate"
)

# ROI zoom presets: (cx, cy, w, h) all in 0-1 sensor fractions
# Selecting a preset moves zoom center and sets approximate zoom level.
ROI_PRESETS = {
    '`': (0.50, 0.50, 1.00, 1.00),   # full frame
    '1': (0.50, 0.50, 0.50, 0.50),   # center  2x
    '2': (0.25, 0.25, 0.50, 0.50),   # top-left 2x
    '3': (0.75, 0.25, 0.50, 0.50),   # top-right 2x
    '4': (0.25, 0.75, 0.50, 0.50),   # bottom-left 2x
    '5': (0.75, 0.75, 0.50, 0.50),   # bottom-right 2x
    '6': (0.50, 0.50, 0.25, 0.25),   # center  4x
    '7': (0.25, 0.25, 0.25, 0.25),   # top-left 4x
    '8': (0.75, 0.25, 0.25, 0.25),   # top-right 4x
    '9': (0.25, 0.75, 0.25, 0.25),   # bottom-left 4x
    '0': (0.75, 0.75, 0.25, 0.25),   # bottom-right 4x
}


# -- Helpers --

def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def ts():
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def get_lp_max():
    """Briefly open Picamera2 to read LensPosition upper bound, then close."""
    try:
        from picamera2 import Picamera2
        p = Picamera2()
        ctrl = p.camera_controls.get("LensPosition")
        p.close()
        if ctrl and len(ctrl) >= 2 and ctrl[1] > 0:
            return min(float(ctrl[1]), LP_USER_MAX)
    except Exception:
        pass
    return LP_USER_MAX


def read_key():
    """Non-blocking: return one key char or ''."""
    if select.select([sys.stdin], [], [], 0)[0]:
        return sys.stdin.read(1)
    return ''


def image_sharpness(path):
    img = cv2.imread(path)
    if img is None:
        return 0.0
    gray = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var()


# -- Camera process --

class CameraProcess:
    def __init__(self):
        self.proc = None

    def _cmd(self, lp, ev, roi):
        x, y, w, h = roi
        return [
            'rpicam-still',
            '-t', '0',
            '--mode', '4624:3472:12:P',    # half mode: 16MP ~7.6fps
            '--preview', '%d,%d,%d,%d' % (PREVIEW_X, PREVIEW_Y, PREVIEW_W, PREVIEW_H),
            '--info-text', INFO_FMT,
            '--autofocus-mode', 'manual',
            '--lens-position', '%.2f' % lp,
            '--ev', '%.1f' % ev,
            '--roi', '%.4f,%.4f,%.4f,%.4f' % (x, y, w, h),
            '--verbose', '0',
        ]

    def start(self, lp, ev, roi):
        self.proc = subprocess.Popen(
            self._cmd(lp, ev, roi),
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
        )

    def stop(self):
        if self.proc and self.proc.poll() is None:
            self.proc.terminate()
            try:
                self.proc.wait(timeout=3)
            except subprocess.TimeoutExpired:
                self.proc.kill()
                self.proc.wait()
        self.proc = None

    def restart(self, lp, ev, roi):
        self.stop()
        time.sleep(RESTART_DELAY)
        self.start(lp, ev, roi)

    def alive(self):
        return self.proc is not None and self.proc.poll() is None


# -- Application state --

class State:
    def __init__(self):
        self.lp      = INIT_LP
        self.ev      = 0.0
        self.zoom    = 1         # integer 1-ZOOM_MAX
        self.zoom_cx = 0.5       # center of zoom region (0-1)
        self.zoom_cy = 0.5
        self.history = []        # [(lp, sharpness), ...]

    def roi(self):
        """Compute --roi tuple from current zoom + center."""
        if self.zoom <= 1:
            return (0.0, 0.0, 1.0, 1.0)
        w = clamp(1.0 / self.zoom, 0.05, 1.0)
        h = clamp(1.0 / self.zoom, 0.05, 1.0)
        x = clamp(self.zoom_cx - w / 2, 0.0, 1.0 - w)
        y = clamp(self.zoom_cy - h / 2, 0.0, 1.0 - h)
        return (x, y, w, h)


# -- Save operations --

def save_single(cam, state):
    """Save one full 64MP image (9248x6944) at current LP."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    fname = "%s_64mp_lp%.2f_ev%.1f.jpg" % (ts(), state.lp, state.ev)
    path  = os.path.join(OUTPUT_DIR, fname)
    cam.stop()
    time.sleep(0.2)
    cmd = (
        "rpicam-still -n --immediate --mode 9248:6944:12:P "
        "--autofocus-mode manual --lens-position %.2f --ev %.1f -o %s"
        % (state.lp, state.ev, path)
    )
    print("\n[SAVE] 64MP capturing (LP=%.2f)..." % state.lp)
    ret = os.system(cmd)
    time.sleep(0.2)
    cam.restart(state.lp, state.ev, state.roi())
    if ret == 0:
        print("[SAVE] Done: %s" % path)
    else:
        print("[SAVE] Error (rpicam-still exit %d)" % ret)


def save_burst(cam, state, count=5):
    """Save count images at half-res sweeping LP +/-0.5 around current."""
    os.makedirs(OUTPUT_DIR, exist_ok=True)
    step    = 0.25
    half    = count // 2
    offsets = [round(-half * step + i * step, 2) for i in range(count)]
    lps     = [round(clamp(state.lp + d, LP_MIN, LP_MAX), 2) for d in offsets]
    print("\n[BURST] %d shots at half-res, LP values: %s" % (count, lps))
    cam.stop()
    time.sleep(0.2)
    for lp in lps:
        fname = "%s_half_lp%.2f_ev%.1f.jpg" % (ts(), lp, state.ev)
        path  = os.path.join(OUTPUT_DIR, fname)
        cmd = (
            "rpicam-still -n --immediate --mode 4624:3472:12:P "
            "--autofocus-mode manual --lens-position %.2f --ev %.1f -o %s"
            % (lp, state.ev, path)
        )
        ret = os.system(cmd)
        if ret == 0:
            print("  LP=%.2f -> %s" % (lp, fname))
        else:
            print("  LP=%.2f -> Error (exit %d)" % (lp, ret))
        time.sleep(0.3)
    cam.restart(state.lp, state.ev, state.roi())
    print("[BURST] Done. Output: %s" % OUTPUT_DIR)


def auto_scan(cam, state):
    """
    Sweep LP from LP_MIN to LP_MAX, capture mid-res frame at each position,
    compute Laplacian sharpness, then jump preview to the best LP found.
    """
    n   = int(round((LP_MAX - LP_MIN) / SCAN_STEP)) + 1
    pos = [round(LP_MIN + i * SCAN_STEP, 2)
           for i in range(n) if round(LP_MIN + i * SCAN_STEP, 2) <= LP_MAX]
    print("\n[SCAN] %d positions (%.1f to %.1f, step %.2f) ..." % (
        len(pos), LP_MIN, LP_MAX, SCAN_STEP))
    tmp_dir = "/tmp/focus_scan_%s" % ts()
    os.makedirs(tmp_dir, exist_ok=True)
    cam.stop()
    time.sleep(0.2)
    results = []
    for lp in pos:
        f   = os.path.join(tmp_dir, "lp%.2f.jpg" % lp)
        cmd = (
            "rpicam-still -n --immediate --mode 2312:1736:12:P "
            "--autofocus-mode manual --lens-position %.2f --ev %.1f -o %s"
            % (lp, state.ev, f)
        )
        ret = os.system(cmd)
        if ret == 0 and os.path.exists(f):
            s = image_sharpness(f)
            results.append((lp, s))
            print("  LP=%.2f  sharpness=%.0f" % (lp, s))
        else:
            print("  LP=%.2f  FAILED" % lp)
    if results:
        best_lp, best_s = max(results, key=lambda r: r[1])
        state.lp = best_lp
        state.history.extend(results)
        print("[SCAN] Best LP=%.2f  sharpness=%.0f" % (best_lp, best_s))
        print("[SCAN] Tip: python3 capture_64mp.py --lens-position %.2f" % best_lp)
    else:
        print("[SCAN] No results, keeping LP=%.2f" % state.lp)
    try:
        shutil.rmtree(tmp_dir)
    except Exception:
        pass
    cam.restart(state.lp, state.ev, state.roi())
    return results


# -- Controls help --

def print_controls(lp_max):
    print()
    print("=" * 60)
    print("  PREVIEW FOCUS CONTROL  (rpicam-still native window)")
    print("  LP: 0.0=infinity  %.2f=closest (~9-10cm)" % lp_max)
    print("=" * 60)
    print("  Focus")
    print("    = / -         LP +0.1 / -0.1    (fine)")
    print("    ] / [         LP +0.5 / -0.5    (medium)")
    print("    . / ,         LP +1.0 / -1.0    (coarse)")
    print()
    print("  Exposure")
    print("    e / w         EV +0.5 / -0.5")
    print()
    print("  Zoom  (true sensor ROI crop -- no software scaling)")
    print("    z / x         zoom in / out  (1x to %dx)" % ZOOM_MAX)
    print("    i / k         pan up / down")
    print("    j / l         pan left / right")
    print("    r             reset zoom to 1x, center")
    print()
    print("  ROI presets  (zoom to a fixed region)")
    print("    `             full frame  (1x)")
    print("    1-5           2x regions: center / TL / TR / BL / BR")
    print("    6-0           4x regions: center / TL / TR / BL / BR")
    print()
    print("  Capture")
    print("    s             save single 64MP  (9248x6944)")
    print("    b             burst: 5 shots at half-res  (LP +/-0.5)")
    print("    a             auto-scan LP 0.0->%.1f, jump to best" % lp_max)
    print()
    print("    f             print LP / EV / zoom info to terminal")
    print("    q             quit")
    print("=" * 60)
    print("  LP and focus metric are shown in the preview window title.")
    print("=" * 60)
    print()


# -- Main loop --

def main():
    global LP_MAX

    os.makedirs(OUTPUT_DIR, exist_ok=True)

    print("[INFO] Reading LP range from camera...")
    LP_MAX = get_lp_max()
    print("[INFO] LP range: %.2f - %.2f" % (LP_MIN, LP_MAX))

    print_controls(LP_MAX)

    state    = State()
    state.lp = min(INIT_LP, LP_MAX)

    cam = CameraProcess()
    cam.start(state.lp, state.ev, state.roi())
    print("[INFO] Preview started.  Output: %s" % OUTPUT_DIR)
    print("[INFO] LP=%.2f  EV=%.1f  Zoom=1x" % (state.lp, state.ev))
    print()

    fd  = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    tty.setcbreak(fd)

    pending = False     # whether a camera restart is queued
    last_t  = 0.0      # time of last state-changing keypress

    def mark_dirty():
        nonlocal pending, last_t
        pending = True
        last_t  = time.time()

    try:
        while True:
            # Watchdog: restart if process died unexpectedly
            if not cam.alive() and not pending:
                print("\n[WARN] Preview process died, restarting...")
                cam.restart(state.lp, state.ev, state.roi())

            # Debounced restart: apply after quiet period
            if pending and (time.time() - last_t > DEBOUNCE_S):
                cam.restart(state.lp, state.ev, state.roi())
                pending = False
                print("\rLP=%.2f  EV=%+.1f  Zoom=%dx" % (
                    state.lp, state.ev, state.zoom), end='', flush=True)

            key = read_key()
            if not key:
                time.sleep(0.02)
                continue

            # Quit
            if key in ('q', 'Q'):
                break

            # Focus -- fine
            elif key == '=':
                state.lp = round(clamp(state.lp + 0.1, LP_MIN, LP_MAX), 2)
                mark_dirty()
            elif key == '-':
                state.lp = round(clamp(state.lp - 0.1, LP_MIN, LP_MAX), 2)
                mark_dirty()

            # Focus -- medium
            elif key == ']':
                state.lp = round(clamp(state.lp + 0.5, LP_MIN, LP_MAX), 2)
                mark_dirty()
            elif key == '[':
                state.lp = round(clamp(state.lp - 0.5, LP_MIN, LP_MAX), 2)
                mark_dirty()

            # Focus -- coarse
            elif key == '.':
                state.lp = round(clamp(state.lp + 1.0, LP_MIN, LP_MAX), 2)
                mark_dirty()
            elif key == ',':
                state.lp = round(clamp(state.lp - 1.0, LP_MIN, LP_MAX), 2)
                mark_dirty()

            # EV
            elif key in ('e', 'E'):
                state.ev = round(clamp(state.ev + 0.5, EV_MIN, EV_MAX), 1)
                mark_dirty()
            elif key in ('w', 'W'):
                state.ev = round(clamp(state.ev - 0.5, EV_MIN, EV_MAX), 1)
                mark_dirty()

            # Zoom in/out
            elif key in ('z', 'Z'):
                state.zoom = clamp(state.zoom + 1, ZOOM_MIN, ZOOM_MAX)
                mark_dirty()
            elif key in ('x', 'X'):
                state.zoom = clamp(state.zoom - 1, ZOOM_MIN, ZOOM_MAX)
                mark_dirty()

            # Pan
            elif key == 'i':
                state.zoom_cy = clamp(state.zoom_cy - 0.05, 0.05, 0.95)
                mark_dirty()
            elif key == 'k':
                state.zoom_cy = clamp(state.zoom_cy + 0.05, 0.05, 0.95)
                mark_dirty()
            elif key == 'j':
                state.zoom_cx = clamp(state.zoom_cx - 0.05, 0.05, 0.95)
                mark_dirty()
            elif key == 'l':
                state.zoom_cx = clamp(state.zoom_cx + 0.05, 0.05, 0.95)
                mark_dirty()

            # Reset zoom
            elif key in ('r', 'R'):
                state.zoom    = 1
                state.zoom_cx = 0.5
                state.zoom_cy = 0.5
                mark_dirty()

            # ROI presets (jump to fixed zoom region)
            elif key in ROI_PRESETS:
                cx, cy, w, h = ROI_PRESETS[key]
                state.zoom_cx = cx
                state.zoom_cy = cy
                state.zoom    = clamp(int(round(1.0 / w)) if w < 1.0 else 1,
                                      ZOOM_MIN, ZOOM_MAX)
                mark_dirty()

            # Capture keys -- restore terminal for clean print output
            elif key in ('s', 'S'):
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                pending = False
                save_single(cam, state)
                tty.setcbreak(fd)

            elif key in ('b', 'B'):
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                pending = False
                save_burst(cam, state)
                tty.setcbreak(fd)

            elif key in ('a', 'A'):
                termios.tcsetattr(fd, termios.TCSADRAIN, old)
                pending = False
                auto_scan(cam, state)
                tty.setcbreak(fd)

            # Info dump to terminal
            elif key in ('f', 'F'):
                roi = state.roi()
                print("\n[INFO] LP=%.2f  EV=%+.1f  Zoom=%dx  "
                      "Center=(%.2f,%.2f)  ROI=(%.3f,%.3f,%.3f,%.3f)" % (
                    state.lp, state.ev, state.zoom,
                    state.zoom_cx, state.zoom_cy,
                    roi[0], roi[1], roi[2], roi[3]))
                if state.history:
                    best = max(state.history, key=lambda r: r[1])
                    print("[INFO] Scan best: LP=%.2f  sharpness=%.0f" % best)

    except KeyboardInterrupt:
        pass
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)
        cam.stop()
        print("\n[INFO] Exited.")


if __name__ == "__main__":
    main()
