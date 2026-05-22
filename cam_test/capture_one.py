#!/usr/bin/env python3
# Single photo capture for Arducam 64MP (OV64A40).
#
# Sensor modes (OV64A40 spec):
#   full   9248x6944  ~2fps    64MP, max quality
#   half   4624x3472  ~7.6fps  16MP, recommended default
#   4k     3840x2160  ~14.8fps 16:9 crop
#   mid    2312x1736  ~26.7fps  4MP, fast
#   1080p  1920x1080  ~45fps   16:9 crop, fastest
#
# LensPosition: 0.0 = infinity, 10.0 = ~12cm (closest)
#
# Usage:
#   python3 capture_one.py
#   python3 capture_one.py --mode full --lens-position 3.5 -o ~/Desktop/lp3.5.jpg
#   python3 capture_one.py --mode half --ev 1.0
#   python3 capture_one.py --af --mode 4k -o ~/Desktop/af_4k.jpg

import argparse
import os
import time
from datetime import datetime
from picamera2 import Picamera2

SENSOR_MODES = {
    "full":  (9248, 6944),
    "half":  (4624, 3472),
    "4k":    (3840, 2160),
    "mid":   (2312, 1736),
    "1080p": (1920, 1080),
}

AUTOFOCUS_WAIT = {
    "full":  7,
    "half":  5,
    "4k":    5,
    "mid":   4,
    "1080p": 3,
}


def main():
    parser = argparse.ArgumentParser(
        description="Capture a single photo - Arducam 64MP OV64A40",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Sensor modes:  full(64MP ~2fps)  half(16MP ~7.6fps)  "
            "4k(~14.8fps)  mid(4MP ~26.7fps)  1080p(~45fps)\n"
            "LensPosition:  0.0=infinity  10.0=~12cm closest"
        )
    )
    parser.add_argument("--mode", choices=list(SENSOR_MODES.keys()), default="half",
                        help="Sensor resolution mode (default: half = 4624x3472)")
    parser.add_argument("--lens-position", type=float, default=None,
                        help="Manual focus: LensPosition 0.0 (inf) to 10.0 (~12cm)")
    parser.add_argument("--af", action="store_true",
                        help="Force autofocus (overrides --lens-position)")
    parser.add_argument("--ev", type=float, default=0.0,
                        help="Exposure compensation in EV (-4.0 to +4.0, default: 0.0)")
    parser.add_argument("--sharpness", type=float, default=1.0,
                        help="Sharpness 0.0-2.0 (default: 1.0)")
    parser.add_argument("--saturation", type=float, default=1.0,
                        help="Saturation 0.0-2.0 (default: 1.0)")
    parser.add_argument("-o", "--output", type=str, default=None,
                        help="Output file path (default: auto-named .jpg)")
    args = parser.parse_args()

    width, height = SENSOR_MODES[args.mode]

    picam2 = Picamera2()
    preview_config = picam2.create_preview_configuration(main={"size": (1920, 1080)})
    picam2.configure(preview_config)
    picam2.start()
    time.sleep(1)

    # Image controls
    controls = {
        "ExposureValue": args.ev,
        "Sharpness":     args.sharpness,
        "Saturation":    args.saturation,
    }
    picam2.set_controls(controls)
    print("Mode=%s  EV=%.1f  Sharpness=%.1f  Saturation=%.1f" % (
        args.mode, args.ev, args.sharpness, args.saturation))

    # Focus
    af_wait = AUTOFOCUS_WAIT[args.mode]
    if args.af or args.lens_position is None:
        picam2.set_controls({"AfMode": 2})
        print("Autofocus, waiting %ds..." % af_wait)
        time.sleep(af_wait)
        meta = picam2.capture_metadata()
        lp = meta.get("LensPosition")
        lp_str = ("%.2f" % lp) if lp is not None else "N/A"
        print("Autofocus settled: LensPosition=%s" % lp_str)
        lp_tag = "_af"
    else:
        picam2.set_controls({"AfMode": 0, "LensPosition": args.lens_position})
        print("Manual focus: LensPosition=%.2f" % args.lens_position)
        time.sleep(1)
        lp_tag = "_lp%.2f" % args.lens_position

    # Output filename
    if args.output is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        ev_tag = ("_ev%.1f" % args.ev) if args.ev != 0.0 else ""
        args.output = "%s_%s%s%s.jpg" % (timestamp, args.mode, lp_tag, ev_tag)

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)

    # Capture
    capture_config = picam2.create_still_configuration(main={"size": (width, height)})
    print("Capturing %dx%d ..." % (width, height))
    picam2.switch_mode_and_capture_file(capture_config, args.output)
    print("Saved: %s" % args.output)

    picam2.stop()
    picam2.close()


if __name__ == "__main__":
    main()
