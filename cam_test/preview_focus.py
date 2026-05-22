#!/usr/bin/env python3
"""Live Qt GL preview with keyboard focus control for Arducam 64MP.
Opens a hardware-accelerated preview window. Use keyboard in the terminal.

Keys:
  3 / 4   : LensPosition - / +  (step 0.1)
  [ / ]   : LensPosition - / +  (step 0.5)
  z       : Toggle Manual / Continuous AF
  p       : Save full-res photo to ~/Desktop
  q       : Quit
"""

import sys
import time
import os
import termios
import tty
from datetime import datetime
from picamera2 import Picamera2, Preview

FOCUS_MIN, FOCUS_MAX, FOCUS_STEP = 0.0, 10.0, 0.1
SAVE_DIR = os.path.expanduser("~/Desktop/images/preview_captures")
os.makedirs(SAVE_DIR, exist_ok=True)

focus_val = 5.0
af_mode = "manual"


def get_key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


def clamp(v, lo, hi):
    return max(lo, min(v, hi))


def print_status():
    print("\033c", end="")
    print("==== 64MP Preview — Focus Control ====")
    print("  3 / 4  : LensPosition  - / +  (step 0.1)")
    print("  [ / ]  : LensPosition  - / +  (step 0.5)")
    print("  z      : Toggle Manual / Continuous AF")
    print("  p      : Save photo to ~/Desktop/images/preview_captures/")
    print("  q      : Quit")
    print("========================================")
    print(f"  AF Mode     : {af_mode}")
    print(f"  LensPosition: {focus_val:.2f}")


picam2 = Picamera2()
full_res = picam2.camera_properties["PixelArraySize"]
aspect = full_res[1] / full_res[0]
preview_w = 1280
preview_h = int(preview_w * aspect)

config = picam2.create_preview_configuration(
    main={"size": (full_res[0] // 4, full_res[1] // 4)},
    lores={"size": (preview_w, preview_h)},
    display="lores"
)
picam2.configure(config)
picam2.start_preview(Preview.QTGL)
picam2.start()
time.sleep(2)

picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
print_status()

while True:
    key = get_key()

    if key == '3':
        focus_val = clamp(focus_val - FOCUS_STEP, FOCUS_MIN, FOCUS_MAX)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
        af_mode = "manual"
        print_status()

    elif key == '4':
        focus_val = clamp(focus_val + FOCUS_STEP, FOCUS_MIN, FOCUS_MAX)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
        af_mode = "manual"
        print_status()

    elif key == '[':
        focus_val = clamp(focus_val - 0.5, FOCUS_MIN, FOCUS_MAX)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
        af_mode = "manual"
        print_status()

    elif key == ']':
        focus_val = clamp(focus_val + 0.5, FOCUS_MIN, FOCUS_MAX)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
        af_mode = "manual"
        print_status()

    elif key.lower() == 'z':
        if af_mode == "manual":
            af_mode = "continuous"
            picam2.set_controls({"AfMode": 2})
            time.sleep(1.5)
            md = picam2.capture_metadata()
            lp = md.get("LensPosition")
            if lp is not None:
                focus_val = round(lp, 2)
        else:
            af_mode = "manual"
            picam2.set_controls({"AfMode": 0, "LensPosition": focus_val})
        print_status()

    elif key.lower() == 'p':
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(SAVE_DIR, f"{timestamp}_lp{focus_val:.2f}.jpg")
        still_config = picam2.create_still_configuration(
            main={"size": (full_res[0] // 2, full_res[1] // 2)}
        )
        picam2.switch_mode_and_capture_file(still_config, filename)
        print(f"\nSaved: {filename}")
        print_status()

    elif key.lower() == 'q':
        break

picam2.stop()
print("Exited.")
