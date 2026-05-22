#!/usr/bin/env python3
# Timed batch capture with manual focus sweep for Arducam 64MP (OV64A40).
#
# Every INTERVAL_SECONDS: captures one image at each LensPosition in LENS_POSITIONS.
# Uses rpicam-still for maximum quality.
#
# LensPosition: 0.0 = infinity, 16.0 = ~9-10cm closest
#
# Output: ~/Desktop/images/manual_focus/
# Log:    ~/Desktop/images/batch_log.txt

import os
import time
import logging
import subprocess
import shutil
from datetime import datetime

# ========== Configuration ==========

# Sensor modes -> rpicam-still --mode string
# Spec: full(64MP ~2fps) half(16MP ~7.6fps) 4k(~14.8fps) mid(4MP ~26.7fps) 1080p(~45fps)
CAPTURE_MODES = {
    "full":  "9248:6944:12:P",
    "half":  "4624:3472:12:P",
    "4k":    "3840:2160:12:P",
    "mid":   "2312:1736:12:P",
    "1080p": "1920:1080:12:P",
}

CAPTURE_MODE  = "full"         # change to "half" for faster captures
INTERVAL_SECONDS = 1800        # 30 minutes between cycles

# LensPosition sweep: 0.0=infinity, 16.0=~9-10cm
# Finer step = more positions per cycle, longer each cycle
LENS_START    = 1.0
LENS_END      = 16.0
LENS_STEP     = 0.5            # 0.5 gives 19 positions; use 1.0 for 10 positions

# Exposure compensation applied to every capture
EV_LIST = [0]                  # add e.g. [-1, 0, 1] to bracket exposures

SETTLE_TIME   = 3              # seconds to wait after rpicam-still call before next shot

BASE_DIR   = os.path.expanduser("~/Desktop/images")
MANUAL_DIR = os.path.join(BASE_DIR, "manual_focus")
LOG_FILE   = os.path.join(BASE_DIR, "batch_log.txt")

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


# ========== Capture ==========
def build_lens_positions():
    n = round((LENS_END - LENS_START) / LENS_STEP)
    return [round(LENS_START + i * LENS_STEP, 2) for i in range(n + 1)]


def capture_focus_sweep():
    mode_str  = CAPTURE_MODES[CAPTURE_MODE]
    positions = build_lens_positions()
    log("[Sweep] Mode=%s  Positions=%d (%.1f to %.1f, step %.1f)" % (
        CAPTURE_MODE, len(positions), positions[0], positions[-1], LENS_STEP))

    for lp in positions:
        for ev in EV_LIST:
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            ev_tag = ("_ev%+.0f" % ev) if ev != 0 else ""
            fname = "%s_%s_lp%.2f%s.jpg" % (timestamp, CAPTURE_MODE, lp, ev_tag)
            output_file = os.path.join(MANUAL_DIR, fname)

            cmd = (
                "rpicam-still -n --immediate --mode %s "
                "--lens-position %.2f --ev %d -o %s"
                % (mode_str, lp, ev, output_file)
            )
            log("[Capture] LP=%.2f EV=%+d -> %s" % (lp, ev, fname))
            ret = os.system(cmd)
            if ret != 0:
                log("[Error] rpicam-still failed (exit %d)" % ret)
            time.sleep(SETTLE_TIME)

    log("[Sweep] Done. Captured %d images." % (len(positions) * len(EV_LIST)))


# ========== Main Loop ==========
def main_loop():
    positions = build_lens_positions()
    log("[Start] Batch focus capture")
    log("[Config] Mode=%s  LP=%.1f-%.1f step=%.2f  EV=%s  Interval=%ds" % (
        CAPTURE_MODE, LENS_START, LENS_END, LENS_STEP, EV_LIST, INTERVAL_SECONDS))
    log("[Config] Output: %s" % MANUAL_DIR)

    while True:
        try:
            log("=== New capture cycle ===")
            log_system_status()
            capture_focus_sweep()
            log("[Done] Sleeping %ds...\n" % INTERVAL_SECONDS)
            time.sleep(INTERVAL_SECONDS)
        except Exception as e:
            log("[Error] %s" % e)
            time.sleep(120)


if __name__ == "__main__":
    main_loop()
