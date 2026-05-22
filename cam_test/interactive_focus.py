#!/usr/bin/env python3
"""Interactive terminal-based focus control for Arducam 64MP.
No GUI window required. Use alongside a separate preview if needed.

Keys:
  w / s  : Increase / Decrease LensPosition by step
  t      : Set new step size
  c      : Read current LensPosition from metadata
  p      : Save a photo to ~/Desktop/focus_thumbs/
  q      : Quit
"""

import sys
import termios
import tty
import time
import os
from datetime import datetime
from picamera2 import Picamera2

FOCUS_MIN, FOCUS_MAX = 0.0, 10.0
focus = 5.0
step = 0.5
THUMB_DIR = os.path.expanduser("~/Desktop/focus_thumbs")
os.makedirs(THUMB_DIR, exist_ok=True)

picam2 = Picamera2()
full_res = picam2.camera_properties["PixelArraySize"]
preview_config = picam2.create_preview_configuration(main={"size": (1920, 1080)})
picam2.configure(preview_config)
picam2.start()
time.sleep(1)
picam2.set_controls({"AfMode": 0, "LensPosition": focus})


def get_key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setraw(fd)
        ch = sys.stdin.read(1)
        if ch == '\x1b':
            ch += sys.stdin.read(2)
        return ch
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)


print("Manual Focus Control - 64MP Camera")
print("w: +step | s: -step | t: set step | c: read metadata | p: save photo | q: quit")

while True:
    print(f"\rLensPosition: {focus:5.2f}  Step: {step:.2f}   ", end='', flush=True)
    key = get_key()

    if key == 'w':
        focus = min(focus + step, FOCUS_MAX)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus})

    elif key == 's':
        focus = max(focus - step, FOCUS_MIN)
        picam2.set_controls({"AfMode": 0, "LensPosition": focus})

    elif key.lower() == 't':
        try:
            new_step = float(input("\nEnter new step size (0.0-10.0): "))
            if 0 < new_step <= 10.0:
                step = round(new_step, 2)
            else:
                print("Step must be between 0 and 10.")
        except ValueError:
            print("Invalid input.")

    elif key.lower() == 'c':
        meta = picam2.capture_metadata()
        lp = meta.get("LensPosition", "N/A")
        print(f"\nMetadata LensPosition: {lp}")
        if isinstance(lp, float):
            focus = round(lp, 2)

    elif key.lower() == 'p':
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(THUMB_DIR, f"{timestamp}_lp{focus:.2f}.jpg")
        still_config = picam2.create_still_configuration(
            main={"size": (full_res[0] // 2, full_res[1] // 2)}
        )
        picam2.switch_mode_and_capture_file(still_config, filename)
        print(f"\nSaved: {filename}")

    elif key.lower() == 'q':
        print("\nExiting.")
        break

    time.sleep(0.1)

picam2.stop()
picam2.close()
