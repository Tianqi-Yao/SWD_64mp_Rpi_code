import os
import time
import logging
import subprocess
from datetime import datetime
import shutil
import smtplib
from email.mime.text import MIMEText
from email.header import Header

# ========== Paths ==========
OUTPUT_DIR = os.path.expanduser("~/Desktop/images")
AUTOFOCUS_DIR = os.path.join(OUTPUT_DIR, "autofocus_rpicam_still")
# LENS_DIR = os.path.join(OUTPUT_DIR, "lens_position")
LOG_FILE = os.path.join(OUTPUT_DIR, "rpicam_still_capture_log.txt")

os.makedirs(AUTOFOCUS_DIR, exist_ok=True)
# os.makedirs(LENS_DIR, exist_ok=True)

# ========== Logging ==========
logging.basicConfig(
    filename=LOG_FILE,
    level=logging.INFO,
    format="%(asctime)s - %(levelname)s - %(message)s",
)

# ========== Capture Parameters ==========
email_alert_sent_flag = False
ev_list = [0]  # Exposure compensation EV values
# lens_positions = [round(6.3 + 0.1 * i, 1) for i in range(10)]
autofocus_windows = [
    ("Center", [0.5, 0.5, 0.1, 0.1]),
    ("LeftTop", [0.3, 0.3, 0.1, 0.1]),
    ("RightBottom", [0.7, 0.7, 0.1, 0.1]),
    ("LeftBottom", [0.3, 0.7, 0.1, 0.1]),
    ("RightTop", [0.7, 0.3, 0.1, 0.1]),
]
sleep_time = 30  # Sleep time between captures, 30 minutes

# ========== Email Alert ==========
def send_alert(subject, message):
    """
    Send alert email via Gmail.
    """
    smtp_server = "smtp.gmail.com"
    smtp_port = 587
    sender_email = "yaotianqiwork@gmail.com"
    sender_password = "nrtv ozpf dwzj csrc"
    receiver_email = "yaotianqi6666@gmail.com"

    try:
        msg = MIMEText(message, "plain", "utf-8")
        msg["Subject"] = Header(subject, "utf-8")
        msg["From"] = sender_email
        msg["To"] = receiver_email

        with smtplib.SMTP(smtp_server, smtp_port) as server:
            server.starttls()
            server.login(sender_email, sender_password)
            server.sendmail(sender_email, [receiver_email], msg.as_string())

        logging.info("Alert email sent.")
    except Exception as e:
        logging.error(f"Failed to send alert email: {e}")

# ========== System Monitor ==========
def get_disk_usage():
    try:
        usage = shutil.disk_usage(OUTPUT_DIR)
        return {
            "total_GB": round(usage.total / (1024 ** 3)),
            "free_GB": round(usage.free / (1024 ** 3)),
            "used_percent": round(usage.used / usage.total * 100, 1),
        }
    except Exception as e:
        logging.error(f"Failed to check disk usage: {e}")
        return None

def get_cpu_temp():
    try:
        temp = subprocess.check_output(["vcgencmd", "measure_temp"]).decode()
        return temp.split("=")[1].strip()
    except Exception as e:
        logging.error(f"Failed to get CPU temp: {e}")
        return "N/A"

def get_memory_usage():
    try:
        mem_info = subprocess.check_output("free -m", shell=True).decode()
        lines = mem_info.splitlines()
        if len(lines) >= 2:
            parts = lines[1].split()
            total = int(parts[1])
            used = int(parts[2])
            return f"{used}/{total} MB ({round(used / total * 100, 1)}%)"
        return "N/A"
    except Exception as e:
        logging.error(f"Failed to get memory usage: {e}")
        return "N/A"

def log_system_status(prefix=""):
    """
    Log system disk usage, CPU temperature, and memory status.
    """
    global email_alert_sent_flag
    disk = get_disk_usage()
    if disk and disk["free_GB"] < 2 and not email_alert_sent_flag:
        send_alert(
            "URGENT: Low Disk Space",
            f"Only {disk['free_GB']}GB remaining. Usage: {disk['used_percent']}%."
        )
        email_alert_sent_flag = True

    logging.info(
        f"{prefix} System Status - Disk: {disk['free_GB']}GB free ({disk['used_percent']}% used), "
        f"CPU Temp: {get_cpu_temp()}, Memory: {get_memory_usage()}"
    )

# ========== Image Capture ==========
def capture_autofocus_by_rpicam_still(ev_value):
    """
    Capture images using autofocus with different windows.
    """
    for label, window in autofocus_windows:
        try:
            aw_x, aw_y, aw_w, aw_h = window
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_file = os.path.join(AUTOFOCUS_DIR, f"{timestamp}_{label}_ev{ev_value}.jpg")

            cmd = f"""
            rpicam-still -n -t 15000 --mode 9248:6944:12:P \
                --autofocus-mode auto --autofocus-range macro \
                --autofocus-window {aw_x},{aw_y},{aw_w},{aw_h} \
                --verbose 1 --ev {ev_value} -o {output_file}
            """
            logging.info(f"[AF] EV {ev_value} - {label} -> {output_file}")
            os.system(cmd.strip())
            time.sleep(5)
        except Exception as e:
            logging.error(f"[AF] Error at {label} EV {ev_value}: {e}")

# def capture_manualfocus_by_rpicam_still(ev_value):
#     """
#     Capture images using different lens positions.
#     """
#     for lp in lens_positions:
#         try:
#             timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
#             output_file = os.path.join(LENS_DIR, f"lens_{timestamp}_lp{lp}_ev{ev_value}.jpg")

#             cmd = f"""
#             rpicam-still -n --immediate --mode 9248:6944:12:P \
#                 --verbose 1 --ev {ev_value} --lens-position {lp} \
#                 -o {output_file}
#             """
#             logging.info(f"[Lens] EV {ev_value} - LP {lp} -> {output_file}")
#             os.system(cmd.strip())
#             time.sleep(5)
#         except Exception as e:
#             logging.error(f"[Lens] Error at LP {lp} EV {ev_value}: {e}")

# ========== Main Loop ==========
def main_loop():
    while True:
        try:
            logging.info("Starting capture cycle...")
            log_system_status("Start of cycle")
            for ev_value in ev_list:
                capture_autofocus_by_rpicam_still(ev_value)
                # capture_manualfocus_by_rpicam_still(ev_value)
            logging.info("Capture cycle complete. Sleeping for 30 minutes...")
            time.sleep(sleep_time * 60)  # Sleep for 30 minutes
        except Exception as e:
            logging.critical(f"Main loop crashed: {e}", exc_info=True)
            log_system_status("CRASH")
            time.sleep(120)

if __name__ == "__main__":
    main_loop()
