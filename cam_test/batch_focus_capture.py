#!/usr/bin/env python3
"""Timed batch capture with manual focus sweep for Arducam 64MP.

Every INTERVAL_SECONDS, captures one image at each LensPosition in LENS_POSITIONS.
Uses rpicam-still for full 64MP resolution.

Output: ~/Desktop/images/manual_focus/
Log:    ~/Desktop/images/batch_log.txt
"""

import os
import time
import logging
import subprocess
import shutil
from datetime import datetime

# ========== Configuration ==========
LENS_POSITIONS = [1.0, 2.0, 3.0, 4.0, 5.0, 6.0, 7.0, 8.0, 9.0, 10.0]
INTERVAL_SECONDS = 1800  # 30 minutes

BASE_DIR = os.path.expanduser("~/Desktop/images")
MANUAL_DIR = os.path.join(BASE_DIR, "manual_focus")
LOG_FILE = os.path.join(BASE_DIR, "batch_log.txt")

os.makedirs(MANUAL_DIR, exist_ok=True)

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
        return f"{round(usage.free / (1024**3), 2)} GB free"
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
        return f"{used}/{total} MB ({round(used / total * 100, 1)}%)"
    except Exception:
        return "N/A"


def log_system_status():
    log(f"[Sys] Disk: {get_disk_usage()}, Temp: {get_cpu_temp()}, Mem: {get_memory_usage()}")


# ========== Capture ==========
def capture_focus_sweep():
    log("[Sweep] Starting focus sweep...")
    for lp in LENS_POSITIONS:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_file = os.path.join(MANUAL_DIR, f"{timestamp}_lp{lp:.1f}.jpg")
        cmd = (
            f"rpicam-still -n --immediate --mode 9248:6944:12:P "
            f"--lens-position {lp} -o {output_file}"
        )
        log(f"[Capture] LensPosition={lp:.1f} -> {os.path.basename(output_file)}")
        ret = os.system(cmd)
        if ret != 0:
            log(f"[Error] rpicam-still failed for LensPosition={lp:.1f} (exit code {ret})")
        time.sleep(2)
    log(f"[Sweep] Done. {len(LENS_POSITIONS)} images captured.")


# ========== Main Loop ==========
def main_loop():
    log("[Start] Batch focus capture started")
    log(f"[Config] Positions: {LENS_POSITIONS}")
    log(f"[Config] Interval: {INTERVAL_SECONDS}s, Output: {MANUAL_DIR}")
    while True:
        try:
            log("=== New capture cycle ===")
            log_system_status()
            capture_focus_sweep()
            log(f"[Done] Sleeping {INTERVAL_SECONDS}s...\n")
            time.sleep(INTERVAL_SECONDS)
        except Exception as e:
            log(f"[Error] {e}")
            time.sleep(120)


if __name__ == "__main__":
    main_loop()
