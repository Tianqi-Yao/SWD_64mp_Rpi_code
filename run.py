import os
import time
import logging
import subprocess
from datetime import datetime
from picamera2 import Picamera2
import shutil

# ========== Paths ==========
BASE_DIR = os.path.expanduser("~/Desktop/images")
AUTOFOCUS_PICAM2_DIR = os.path.join(BASE_DIR, "autofocus_picamera2")
AUTOFOCUS_RPICAM_DIR = os.path.join(BASE_DIR, "autofocus_rpicam_still")
MANUAL_RPICAM_DIR = os.path.join(BASE_DIR, "manualfocus_rpicam_still")
LOG_FILE = os.path.join(BASE_DIR, "autofocus_log.txt")

os.makedirs(AUTOFOCUS_PICAM2_DIR, exist_ok=True)
os.makedirs(AUTOFOCUS_RPICAM_DIR, exist_ok=True)
os.makedirs(MANUAL_RPICAM_DIR, exist_ok=True)

# ========== Logging Setup ==========
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(message)s",
)

def log(msg):
    print(msg)
    logging.info(msg)

# ========== System Status Monitoring ==========
def get_disk_usage():
    usage = shutil.disk_usage(BASE_DIR)
    return f"{round(usage.free / (1024**3), 2)} GB free"

def get_cpu_temp():
    try:
        temp = subprocess.check_output(["vcgencmd", "measure_temp"]).decode()
        return temp.strip().split('=')[1]
    except:
        return "N/A"

def get_memory_usage():
    try:
        mem = subprocess.check_output("free -m", shell=True).decode().splitlines()[1].split()
        used = int(mem[2])
        total = int(mem[1])
        return f"{used}/{total} MB ({round(used/total*100,1)}%)"
    except:
        return "N/A"

def log_system_status():
    """
    Log disk, CPU temperature, and memory usage.
    """
    log(f"[Sys] Disk: {get_disk_usage()}, CPU Temp: {get_cpu_temp()}, Mem: {get_memory_usage()}")

# ========== Picamera2 Autofocus + Sweep ==========
def run_picamera2_sweep():
    """
    Run autofocus using Picamera2, then sweep focus around best position.
    """
    picam2 = Picamera2()
    preview_config = picam2.create_preview_configuration(main={"size": (1920, 1080)})
    picam2.configure(preview_config)
    picam2.start()
    time.sleep(1)

    picam2.set_controls({"AfMode": 2})
    time.sleep(6)
    metadata = picam2.capture_metadata()
    best_pos = metadata.get("LensPosition", None)
    if best_pos is None:
        log("[Picamera2] Autofocus failed.")
        return None

    log(f"[Picamera2] Best Focus: {best_pos:.2f}")
    capture_config = picam2.create_still_configuration(main={"size": (4624, 3472)})

    for i in range(-5, 6):
        lp = round(best_pos + 0.1 * i, 2)
        picam2.set_controls({"AfMode": 0, "LensPosition": lp})
        time.sleep(0.4)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(AUTOFOCUS_PICAM2_DIR, f"{timestamp}_lp{lp:.2f}.jpg")
        picam2.switch_mode_and_capture_file(capture_config, filename)
        log(f"[Picamera2] Captured: {filename}")

    picam2.stop()
    picam2.close()
    return best_pos

# ========== rpicam-still Autofocus ==========
def run_rpicamstill_autofocus():
    """
    Run autofocus using different ROI windows with rpicam-still.
    """
    windows = [
        ("Center", [0.5, 0.5, 0.1, 0.1]),
        ("LeftTop", [0.3, 0.3, 0.1, 0.1]),
        ("RightBottom", [0.7, 0.7, 0.1, 0.1]),
        ("LeftBottom", [0.3, 0.7, 0.1, 0.1]),
        ("RightTop", [0.7, 0.3, 0.1, 0.1]),
    ]

    for label, (x, y, w, h) in windows:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(AUTOFOCUS_RPICAM_DIR, f"{timestamp}_{label}.jpg")
        cmd = (
            f"rpicam-still -n -t 15000 --mode 9248:6944:12:P "
            f"--autofocus-mode auto --autofocus-range macro "
            f"--autofocus-window {x},{y},{w},{h} -o {filename}"
        )
        os.system(cmd)
        log(f"[rpicam-still AF] Captured: {filename}")
        time.sleep(2)

# ========== rpicam-still Manual Sweep ==========
def run_rpicamstill_manual_sweep(center_pos):
    """
    Sweep focus manually around best position using rpicam-still.
    """
    if center_pos is None:
        log("[rpicam-still MF] Skipped (no autofocus result)")
        return
    for i in range(-2, 3):
        lp = round(center_pos + 0.2 * i, 2)
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = os.path.join(MANUAL_RPICAM_DIR, f"{timestamp}_lp{lp:.2f}.jpg")
        cmd = (
            f"rpicam-still -n --immediate --mode 9248:6944:12:P "
            f"--lens-position {lp} -o {filename}"
        )
        os.system(cmd)
        log(f"[rpicam-still MF] Captured: {filename}")
        time.sleep(2)

# ========== Main Loop ==========
def main_loop(interval_minutes=30):
    """
    Main loop: every interval, log system, run Picamera2 sweep, rpicam-still autofocus, and manual sweep.
    """
    while True:
        try:
            log("[Start] New capture cycle")
            log_system_status()
            best_focus = run_picamera2_sweep()
            run_rpicamstill_autofocus()
            run_rpicamstill_manual_sweep(best_focus)
            log("[Done] Sleeping...\n")
            time.sleep(interval_minutes * 60)
        except Exception as e:
            log(f"[Error] {e}")
            time.sleep(120)

if __name__ == "__main__":
    main_loop()
