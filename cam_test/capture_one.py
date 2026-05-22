#!/usr/bin/env python3
"""Single photo capture for Arducam 64MP.

Usage:
  python3 capture_one.py -o ~/Desktop/test.jpg
  python3 capture_one.py --lens-position 5.0 -o ~/Desktop/lp5.jpg
  python3 capture_one.py -W 9248 -H 6944 -o ~/Desktop/fullres.jpg
"""

import argparse
import os
import time
from datetime import datetime
from picamera2 import Picamera2


def main():
    parser = argparse.ArgumentParser(description="Capture a single photo (64MP Arducam)")
    parser.add_argument("--lens-position", type=float, default=None,
                        help="Manual LensPosition (0.0-10.0). Omit to use autofocus.")
    parser.add_argument("-W", "--width", type=int, default=4624,
                        help="Image width (default: 4624, full: 9248)")
    parser.add_argument("-H", "--height", type=int, default=3472,
                        help="Image height (default: 3472, full: 6944)")
    parser.add_argument("-o", "--output", type=str, default=None,
                        help="Output file path (default: auto-named in current dir)")
    args = parser.parse_args()

    picam2 = Picamera2()
    preview_config = picam2.create_preview_configuration(main={"size": (1920, 1080)})
    picam2.configure(preview_config)
    picam2.start()
    time.sleep(1)

    if args.lens_position is not None:
        picam2.set_controls({"AfMode": 0, "LensPosition": args.lens_position})
        print(f"Manual focus: LensPosition={args.lens_position:.2f}")
        time.sleep(1)
    else:
        picam2.set_controls({"AfMode": 2})
        print("Autofocus enabled, waiting 5s...")
        time.sleep(5)
        meta = picam2.capture_metadata()
        lp = meta.get("LensPosition")
        if lp is not None:
            print(f"Autofocus settled: LensPosition={lp:.2f}")

    capture_config = picam2.create_still_configuration(
        main={"size": (args.width, args.height)}
    )

    if args.output is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        suffix = f"_lp{args.lens_position:.2f}" if args.lens_position is not None else "_af"
        args.output = f"{timestamp}{suffix}.jpg"

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)

    picam2.switch_mode_and_capture_file(capture_config, args.output)
    print(f"Saved: {args.output}")

    picam2.stop()
    picam2.close()


if __name__ == "__main__":
    main()
