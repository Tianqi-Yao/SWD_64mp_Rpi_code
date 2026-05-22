#!/usr/bin/env python3
# Single photo capture for Arducam 64MP (OV64A40).
# Uses rpicam-still (not Picamera2) to avoid OOM on full-res captures.
#
# Sensor modes (OV64A40 spec):
#   full   9248x6944  ~2fps    64MP, max quality
#   half   4624x3472  ~7.6fps  16MP
#   4k     3840x2160  ~14.8fps 16:9 crop
#   mid    2312x1736  ~26.7fps  4MP
#   1080p  1920x1080  ~45fps   16:9 crop
#
# LensPosition: 0.0 = infinity, higher = closer (~10-15 max depending on hardware)
#
# Usage:
#   python3 capture_one.py
#   python3 capture_one.py --mode full --lens-position 3.5
#   python3 capture_one.py --mode full --lens-position 3.5 -o ~/Desktop/lp3.5.jpg
#   python3 capture_one.py --af --mode half --ev 1.0

import argparse
import os
from datetime import datetime

RPICAM_MODES = {
    "full":  "9248:6944:12:P",
    "half":  "4624:3472:12:P",
    "4k":    "3840:2160:12:P",
    "mid":   "2312:1736:12:P",
    "1080p": "1920:1080:12:P",
}


def main():
    parser = argparse.ArgumentParser(
        description="Capture a single photo - Arducam 64MP OV64A40",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Modes: full(64MP ~2fps)  half(16MP ~7.6fps)  "
            "4k(~14.8fps)  mid(4MP ~26.7fps)  1080p(~45fps)\n"
            "LensPosition: 0.0=infinity  higher=closer"
        )
    )
    parser.add_argument("--mode", choices=list(RPICAM_MODES.keys()), default="half",
                        help="Sensor mode (default: half = 4624x3472)")
    parser.add_argument("--lens-position", type=float, default=None,
                        help="Manual focus: LensPosition 0.0 (inf) to ~16.0 (closest)")
    parser.add_argument("--af", action="store_true",
                        help="Autofocus (overrides --lens-position)")
    parser.add_argument("--af-time", type=int, default=5000,
                        help="Autofocus wait time in ms (default: 5000)")
    parser.add_argument("--ev", type=float, default=0.0,
                        help="Exposure compensation EV (-4.0 to +4.0, default: 0.0)")
    parser.add_argument("--sharpness", type=float, default=1.0,
                        help="Sharpness 0.0-2.0 (default: 1.0)")
    parser.add_argument("-o", "--output", type=str, default=None,
                        help="Output file path (default: auto-named .jpg)")
    args = parser.parse_args()

    mode_str = RPICAM_MODES[args.mode]
    use_af   = args.af or args.lens_position is None

    # Auto output filename
    if args.output is None:
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        lp_tag    = "_af" if use_af else ("_lp%.2f" % args.lens_position)
        ev_tag    = ("_ev%.1f" % args.ev) if args.ev != 0.0 else ""
        args.output = "%s_%s%s%s.jpg" % (timestamp, args.mode, lp_tag, ev_tag)

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)

    # Build rpicam-still command
    base = "rpicam-still -n --mode %s --ev %.1f --sharpness %.1f -o %s" % (
        mode_str, args.ev, args.sharpness, args.output)

    if use_af:
        cmd = "%s -t %d --autofocus-mode auto --autofocus-range macro" % (base, args.af_time)
        print("Autofocus, waiting %dms..." % args.af_time)
    else:
        cmd = "%s --immediate --lens-position %.2f" % (base, args.lens_position)
        print("Manual focus: LensPosition=%.2f" % args.lens_position)

    print("Mode=%s  EV=%.1f  Sharpness=%.1f" % (args.mode, args.ev, args.sharpness))

    ret = os.system(cmd)
    if ret == 0:
        print("Saved: %s" % args.output)
    else:
        print("Error: rpicam-still failed (exit code %d)" % ret)


if __name__ == "__main__":
    main()
