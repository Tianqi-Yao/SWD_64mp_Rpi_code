#!/usr/bin/env python3
"""Focus calibration tool for Arducam 64MP.

Scans LensPosition from SCAN_START to SCAN_END in steps of SCAN_STEP.
Measures Laplacian sharpness at each position, saves images,
plots the sharpness curve, and reports the best focus position.

Output folder: ~/Desktop/calibration_YYYYMMDD_HHMMSS/
  - lp{X.X}_sharpness{N}.jpg   (one image per position)
  - sharpness_curve.png
  - report.txt

Usage:
  python3 calibration.py
"""

import os
import time
import cv2
import numpy as np
import matplotlib.pyplot as plt
from datetime import datetime
from picamera2 import Picamera2

# ========== Configuration ==========
SCAN_START = 0.0
SCAN_END = 10.0
SCAN_STEP = 0.5
CAPTURE_SIZE = (1920, 1440)   # lower res for fast scan; increase for accuracy
SETTLE_TIME = 1.5              # seconds to wait after setting LensPosition

OUTPUT_DIR = os.path.expanduser(
    f"~/Desktop/calibration_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
)
os.makedirs(OUTPUT_DIR, exist_ok=True)


# ========== Sharpness Metric ==========
def laplacian_sharpness(image_bgr):
    gray = cv2.cvtColor(image_bgr, cv2.COLOR_BGR2GRAY)
    return cv2.Laplacian(gray, cv2.CV_64F).var()


# ========== Main Calibration ==========
def run_calibration():
    n_steps = round((SCAN_END - SCAN_START) / SCAN_STEP)
    positions = [round(SCAN_START + i * SCAN_STEP, 1) for i in range(n_steps + 1)]

    picam2 = Picamera2()
    config = picam2.create_preview_configuration(
        main={"size": CAPTURE_SIZE, "format": "BGR888"}
    )
    picam2.configure(config)
    picam2.start()
    time.sleep(2)

    picam2.set_controls({"AfMode": 0, "LensPosition": positions[0]})
    time.sleep(SETTLE_TIME)

    sharpness_scores = []
    print(f"Scanning {len(positions)} positions: {positions[0]:.1f} → {positions[-1]:.1f}")
    print(f"Output: {OUTPUT_DIR}\n")

    for lp in positions:
        picam2.set_controls({"LensPosition": lp})
        time.sleep(SETTLE_TIME)

        frame = picam2.capture_array()
        score = laplacian_sharpness(frame)
        sharpness_scores.append(score)

        img_name = f"lp{lp:.1f}_sharpness{score:.0f}.jpg"
        cv2.imwrite(os.path.join(OUTPUT_DIR, img_name), frame)
        print(f"  LP={lp:.1f}  sharpness={score:.1f}")

    picam2.stop()
    picam2.close()

    # Best position
    best_idx = int(np.argmax(sharpness_scores))
    best_lp = positions[best_idx]
    best_score = sharpness_scores[best_idx]

    # Text report
    report_path = os.path.join(OUTPUT_DIR, "report.txt")
    with open(report_path, "w") as f:
        f.write(f"Best LensPosition: {best_lp:.1f}  (sharpness={best_score:.1f})\n\n")
        for lp, score in zip(positions, sharpness_scores):
            marker = " <-- best" if lp == best_lp else ""
            f.write(f"  LP={lp:.1f}  sharpness={score:.1f}{marker}\n")

    # Sharpness curve plot
    plt.figure(figsize=(10, 5))
    plt.plot(positions, sharpness_scores, "b-o", markersize=5, linewidth=1.5)
    plt.axvline(best_lp, color="r", linestyle="--", label=f"Best LP={best_lp:.1f}  score={best_score:.0f}")
    plt.xlabel("LensPosition")
    plt.ylabel("Sharpness (Laplacian variance)")
    plt.title("64MP Focus Calibration — Sharpness Curve")
    plt.legend()
    plt.grid(True, alpha=0.4)
    plt.tight_layout()
    curve_path = os.path.join(OUTPUT_DIR, "sharpness_curve.png")
    plt.savefig(curve_path, dpi=150)
    plt.close()

    print(f"\n[Result] Best LensPosition: {best_lp:.1f}  (sharpness={best_score:.1f})")
    print(f"[Output] {OUTPUT_DIR}")
    print(f"  {len(positions)} images saved")
    print(f"  sharpness_curve.png")
    print(f"  report.txt")


if __name__ == "__main__":
    run_calibration()
