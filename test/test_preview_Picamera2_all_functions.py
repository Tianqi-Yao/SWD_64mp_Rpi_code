#!/usr/bin/python3

import time
import sys
import termios
import tty
import json
from collections import deque
from picamera2 import Picamera2, Preview

# ==============================
# Configurable Parameters
# ==============================

ZOOM_MIN, ZOOM_MAX, ZOOM_STEP = 1.0, 15.0, 0.1
FOCUS_MIN, FOCUS_MAX, FOCUS_STEP = 0.0, 10.0, 0.1
ISO_MIN, ISO_MAX, ISO_STEP = 100, 1000, 100
EXPOSURE_MIN, EXPOSURE_MAX, EXPOSURE_STEP = 1000, 100000, 1000
SATURATION_MIN, SATURATION_MAX, SATURATION_STEP = -2.0, 2.0, 0.1
SHARPNESS_MIN, SHARPNESS_MAX, SHARPNESS_STEP = 0.0, 2.0, 0.1
CROP_MOVE_STEP = 50
PREVIEW_WIDTH = 1280
SHOW_FULL_FRAME = True

# ==============================
# State Variables
# ==============================

zoom_factor = 1.0
zoom_offset = [0, 0]
manual_focus = 0.0
iso_val = 100
exposure_val = 1000
saturation_val = 0.0
sharpness_val = 1.0
awb_enabled = True
af_mode = "continuous"

# ==============================
# Log buffer and display
# ==============================

LOG_BUFFER_SIZE = 6
log_buffer = deque(maxlen=LOG_BUFFER_SIZE)

def log(msg):
    log_buffer.append(msg)
    print("\033c", end="")  # ANSI clear screen
    print("==== Camera Control Test ====")
    print(" 1/2 : Zoom - / +")
    print(" 3/4 : Focus - / +")
    print(" 5/6 : ISO - / +")
    print(" 7/8 : Exposure - / +")
    print(" 0/9 : Sharpness - / +")
    print(" -/= : Saturation - / +")
    print(" W/S/A/D : Move crop Up Down Left Right")
    print(" Z   : Toggle Auto/Manual Focus")
    print(" X   : Toggle AWB")
    print(" P   : Save image")
    print(" M   : Export metadata JSON")
    print(" N   : Print metadata")
    print(" L   : List available controls")
    print(" Q   : Quit")
    print("==========================================")
    for line in log_buffer:
        print(line)

# ==============================
# Utilities
# ==============================

def get_key():
    fd = sys.stdin.fileno()
    old = termios.tcgetattr(fd)
    try:
        tty.setcbreak(fd)
        return sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old)

def clamp(value, min_val, max_val):
    return max(min_val, min(value, max_val))

# ==============================
# Camera Setup
# ==============================

picam2 = Picamera2()
full_res = picam2.camera_properties["PixelArraySize"]
aspect_ratio = full_res[1] / full_res[0]
preview_height = int(PREVIEW_WIDTH * aspect_ratio)
preview_size = (PREVIEW_WIDTH, preview_height)

config = picam2.create_preview_configuration(
    main={"size": (int(full_res[0]/4),int(full_res[1]/4))},
    lores={"size": preview_size},
    display="lores"
)
picam2.configure(config)
picam2.start_preview(Preview.QTGL)
picam2.start()
time.sleep(2)

# ==============================
# Camera Control Functions
# ==============================

def apply_zoom_with_offset():
    crop_size = [int(s / zoom_factor) for s in full_res]
    max_offset = [r - c for r, c in zip(full_res, crop_size)]
    offset = [clamp(o, 0, m) for o, m in zip(zoom_offset, max_offset)]
    picam2.set_controls({"ScalerCrop": offset + crop_size})
    log(f"[Zoom] factor={zoom_factor:.2f}, offset={offset}")

def apply_zoom(factor):
    global zoom_factor
    zoom_factor = clamp(factor, ZOOM_MIN, ZOOM_MAX)
    apply_zoom_with_offset()

def move_crop(dx, dy):
    zoom_offset[0] += dx
    zoom_offset[1] += dy
    apply_zoom_with_offset()

def apply_focus(position):
    global manual_focus
    manual_focus = clamp(position, FOCUS_MIN, FOCUS_MAX)
    picam2.set_controls({"AfMode": 0, "LensPosition": manual_focus})
    log(f"[Focus] LensPosition={manual_focus:.2f}")

def toggle_af_mode():
    global af_mode
    af_mode = "manual" if af_mode == "continuous" else "continuous"
    mode_val = 0 if af_mode == "manual" else 2
    picam2.set_controls({"AfMode": mode_val})
    time.sleep(1.5)
    md = picam2.capture_metadata()
    lens_pos = md.get("LensPosition")
    log(f"[AF Mode] {af_mode}, Lens Position={lens_pos:.2f}" if lens_pos else f"[AF Mode] {af_mode}")

def toggle_awb():
    global awb_enabled
    awb_enabled = not awb_enabled
    picam2.set_controls({"AwbEnable": int(awb_enabled)})
    log(f"[AWB] {'Enabled' if awb_enabled else 'Disabled'}")

def set_iso(value):
    global iso_val
    iso_val = clamp(value, ISO_MIN, ISO_MAX)
    picam2.set_controls({"AnalogueGain": iso_val / 100})
    log(f"[ISO] {iso_val}")

def set_exposure(value):
    global exposure_val
    exposure_val = clamp(value, EXPOSURE_MIN, EXPOSURE_MAX)
    picam2.set_controls({"ExposureTime": exposure_val})
    log(f"[Exposure] {exposure_val} us")

def adjust_saturation(delta):
    global saturation_val
    saturation_val = clamp(saturation_val + delta, SATURATION_MIN, SATURATION_MAX)
    picam2.set_controls({"Saturation": saturation_val})
    log(f"[Saturation] {saturation_val:.1f}")

def adjust_sharpness(delta):
    global sharpness_val
    sharpness_val = clamp(sharpness_val + delta, SHARPNESS_MIN, SHARPNESS_MAX)
    picam2.set_controls({"Sharpness": sharpness_val})
    log(f"[Sharpness] {sharpness_val:.1f}")

def save_current_frame():
    picam2.capture_file("/home/paalab/Desktop/capture.jpg")
    log("[Save] capture.jpg saved")

def export_current_config():
    metadata = picam2.capture_metadata()
    with open("camera_config.json", "w") as f:
        json.dump(metadata, f, indent=4)
    log("[Export] camera_config.json saved")

def print_metadata():
    md = picam2.capture_metadata()
    log("---- Metadata ----")
    for k, v in md.items():
        print(f"{k}: {v}")
    print("------------------")

def print_all_controls():
    md = picam2.capture_metadata()
    print("===== Available Controls =====")
    for name, ctrl in picam2.camera_controls.items():
        current = md.get(name, "N/A")
        if isinstance(ctrl, tuple):
            if len(ctrl) == 3:
                min_val, max_val, default = ctrl
                print(f"{name:<25} range=({min_val}, {max_val})  default={default}  current={current}")
            elif len(ctrl) == 4:
                min_val, max_val, default, ctrl_type = ctrl
                print(f"{name:<25} [{ctrl_type}]  range=({min_val}, {max_val})  default={default}  current={current}")
            else:
                print(f"{name:<25} values={ctrl}  current={current}")
        else:
            print(f"{name:<25} type={type(ctrl)} current={current}")
    print("==============================")

# ==============================
# Main Loop
# ==============================

def main_loop():
    log("[Init] Camera ready")
    while True:
        key = get_key().lower()
        if key == '1': apply_zoom(zoom_factor - ZOOM_STEP)
        elif key == '2': apply_zoom(zoom_factor + ZOOM_STEP)
        elif key == '3': apply_focus(manual_focus - FOCUS_STEP)
        elif key == '4': apply_focus(manual_focus + FOCUS_STEP)
        elif key == '5': set_iso(iso_val - ISO_STEP)
        elif key == '6': set_iso(iso_val + ISO_STEP)
        elif key == '7': set_exposure(exposure_val - EXPOSURE_STEP)
        elif key == '8': set_exposure(exposure_val + EXPOSURE_STEP)
        elif key == '0': adjust_sharpness(-SHARPNESS_STEP)
        elif key == '9': adjust_sharpness(SHARPNESS_STEP)
        elif key == '-': adjust_saturation(-SATURATION_STEP)
        elif key == '=': adjust_saturation(SATURATION_STEP)
        elif key == 'w': move_crop(0, -CROP_MOVE_STEP)
        elif key == 's': move_crop(0, CROP_MOVE_STEP)
        elif key == 'a': move_crop(-CROP_MOVE_STEP, 0)
        elif key == 'd': move_crop(CROP_MOVE_STEP, 0)
        elif key == 'z': toggle_af_mode()
        elif key == 'x': toggle_awb()
        elif key == 'p': save_current_frame()
        elif key == 'm': export_current_config()
        elif key == 'n': print_metadata()
        elif key == 'l': print_all_controls()
        elif key == 'q':
            log("[Exit] Camera stopped")
            break

    picam2.stop()

if __name__ == "__main__":
    main_loop()
