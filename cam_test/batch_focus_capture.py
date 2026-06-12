#!/usr/bin/env python3
# Timed batch capture for Arducam 64MP (OV64A40).
#
# Every INTERVAL_SECONDS, captures two groups of 5 photos each:
#   - auto group:  one-shot autofocus (Picamera2) finds best LensPosition,
#                  then captures best_lp + [-2,-1,0,1,2]*STEP
#   - fixed group: FIXED_LP + [-2,-1,0,1,2]*STEP
#
# All captures use rpicam-still subprocess (avoids OOM on full 64MP).
#
# LensPosition: 0.0 = infinity, 16.0 = ~9-10cm closest
#
# Output: ~/Desktop/images/auto_focus/, ~/Desktop/images/fixed_focus/
# Log:    ~/Desktop/images/batch_log.txt

import os
import time
import logging
import subprocess
import shutil
from datetime import datetime
from picamera2 import Picamera2

# ========== Configuration ==========

INTERVAL_SECONDS = 1800   # 30 minutes between cycles
FIXED_LP         = 5.0    # fixed-focus target LensPosition (edit as needed)
STEP             = 0.2    # LensPosition spacing between neighboring shots
OFFSETS          = [-2, -1, 0, 1, 2]  # 5 shots per group: center +/- 2*STEP

LP_MIN, LP_MAX = 0.0, 16.0

CAPTURE_MODE = "9248:6944:12:P"  # full 64MP

AF_POLL_INTERVAL = 0.1
AF_MAX_POLLS     = 80   # ~8s max wait for autofocus to settle

BASE_DIR  = os.path.expanduser("~/Desktop/images")
AUTO_DIR  = os.path.join(BASE_DIR, "auto_focus")
FIXED_DIR = os.path.join(BASE_DIR, "fixed_focus")
LOG_FILE  = os.path.join(BASE_DIR, "batch_log.txt")

os.makedirs(AUTO_DIR, exist_ok=True)
os.makedirs(FIXED_DIR, exist_ok=True)

# ========== Logging ==========
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(message)s"
)


def log(msg):
    print(msg)
    logging.info(msg)


# ========== System Status ==========
def get_disk_usage():
    try:
        usage = shutil.disk_usage(BASE_DIR)
        return "%.2fGB free" % (usage.free / (1024 ** 3))
    except Exception:
        return "N/A"


def get_cpu_temp():
    try:
        return subprocess.check_output(["vcgencmd", "measure_temp"]).decode().strip().split("=")[1]
    except Exception:
        return "N/A"


def get_memory_usage():
    try:
        mem = subprocess.check_output("free -m", shell=True).decode().splitlines()[1].split()
        used, total = int(mem[2]), int(mem[1])
        return "%d/%dMB (%.1f%%)" % (used, total, used / total * 100)
    except Exception:
        return "N/A"


def log_system_status():
    log("[Sys] Disk=%s  Temp=%s  Mem=%s" % (get_disk_usage(), get_cpu_temp(), get_memory_usage()))


# ========== Autofocus (Picamera2, one-shot) ==========
def clamp(v, lo, hi):
    return max(lo, min(hi, v))


def autofocus_once():
    """Run one-shot autofocus via Picamera2 and return the resulting LensPosition (or None)."""
    picam2 = Picamera2()
    try:
        picam2.configure(picam2.create_preview_configuration())
        picam2.start()
        time.sleep(1)

        picam2.set_controls({"AfMode": 1, "AfRange": 2, "AfTrigger": 0})
        af_state = 0
        for _ in range(AF_MAX_POLLS):
            time.sleep(AF_POLL_INTERVAL)
            md = picam2.capture_metadata()
            af_state = md.get("AfState", 0)
            if af_state in (2, 3):
                break

        md = picam2.capture_metadata()
        lp = md.get("LensPosition")
        if lp is None:
            log("[AF] Failed: no LensPosition in metadata")
            return None
        log("[AF] %s  LP=%.2f" % ("OK" if af_state == 2 else "Timeout", lp))
        return round(clamp(float(lp), LP_MIN, LP_MAX), 2)
    finally:
        picam2.stop()
        picam2.close()


# ========== Capture ==========
def capture_group(center_lp, label, out_dir):
    if center_lp is None:
        log("[%s] Skipped (no center LensPosition)" % label)
        return

    for off in OFFSETS:
        lp = round(clamp(center_lp + off * STEP, LP_MIN, LP_MAX), 2)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        fname = "%s_%s_lp%.2f.jpg" % (timestamp, label, lp)
        output_file = os.path.join(out_dir, fname)

        cmd = (
            "rpicam-still -n --immediate --mode %s "
            "--autofocus-mode manual --lens-position %.2f -o %s"
            % (CAPTURE_MODE, lp, output_file)
        )
        log("[%s] LP=%.2f -> %s" % (label, lp, fname))
        ret = os.system(cmd)
        if ret != 0:
            log("[Error] rpicam-still failed (exit %d)" % ret)
        time.sleep(1)


# ========== Main Loop ==========
def main_loop():
    log("[Start] Batch focus capture")
    log("[Config] FIXED_LP=%.2f  STEP=%.2f  Interval=%ds" % (FIXED_LP, STEP, INTERVAL_SECONDS))
    log("[Config] Output: %s, %s" % (AUTO_DIR, FIXED_DIR))

    while True:
        try:
            log("=== New capture cycle ===")
            log_system_status()

            best_lp = autofocus_once()
            capture_group(best_lp, "auto", AUTO_DIR)
            capture_group(FIXED_LP, "fixed", FIXED_DIR)

            log("[Done] Sleeping %ds...\n" % INTERVAL_SECONDS)
            time.sleep(INTERVAL_SECONDS)
        except Exception as e:
            log("[Error] %s" % e)
            time.sleep(120)


if __name__ == "__main__":
    main_loop()
