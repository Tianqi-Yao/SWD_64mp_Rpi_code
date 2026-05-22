import os
import time
import logging
from datetime import datetime
from picamera2 import Picamera2

# ========== Paths ==========
BASE_DIR = os.path.expanduser("~/Desktop/images")
OUTPUT_DIR = os.path.join(BASE_DIR, "autofocus_picamera2")
LOG_FILE = os.path.join(BASE_DIR, "picamera2_capture_log.txt")
os.makedirs(OUTPUT_DIR, exist_ok=True)

# ========== Logging ==========
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(message)s",
)

def log(msg):
    # print(msg)
    logging.info(msg)

# ========== Initialize Camera (for AF only) ==========
picam2 = Picamera2()
preview_config = picam2.create_preview_configuration(main={"size": (1920, 1080)})
picam2.configure(preview_config)
picam2.start()
time.sleep(1)

# ========== Autofocus ==========
def autofocus_and_get_position():
    picam2.set_controls({"AfMode": 2})  # Continuous AF
    time.sleep(6)
    metadata = picam2.capture_metadata()
    return metadata.get("LensPosition", None)

# ========== Capture ==========
def capture_image(lens_pos):
    picam2.set_controls({"AfMode": 0, "LensPosition": lens_pos})
    time.sleep(0.4)
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    filename = os.path.join(OUTPUT_DIR, f"{timestamp}_lp{lens_pos:.2f}.jpg")
    capture_config = picam2.create_still_configuration(main={"size": (4624, 3472)})
    picam2.switch_mode_and_capture_file(capture_config, filename)
    log(f"[Captured] {filename}")

def capture_focus_sweep(center, step=0.1, count=5):
    for i in range(-count, count + 1):
        lp = round(center + i * step, 4)
        capture_image(lp)

# ========== Main Loop ==========
def main_loop(interval_minutes=30):
    while True:
        try:
            log("[Start] Autofocus sequence")
            best_pos = autofocus_and_get_position()
            if best_pos is None:
                log("[Error] Autofocus failed")
                time.sleep(60)
                continue
            log(f"[Focus] Best Lens Position: {best_pos:.2f}")
            capture_focus_sweep(best_pos, step=0.1, count=5)
            log("[Done] Capture complete. Sleeping...\n")
            time.sleep(interval_minutes * 60)
        except Exception as e:
            log(f"[Crash] {e}")
            time.sleep(120)

if __name__ == "__main__":
    main_loop()
