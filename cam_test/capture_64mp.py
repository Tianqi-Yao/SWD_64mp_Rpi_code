#!/usr/bin/env python3
# Capture a single 64MP photo (9248x6944) at a specified LensPosition.
# Uses rpicam-still subprocess -- avoids OOM (no Python frame buffer).
#
# LensPosition: 0.0 = infinity, higher = closer (~9-10cm at ~16.0)
#
# Usage:
#   python3 capture_64mp.py --lens-position 5.0
#   python3 capture_64mp.py --lens-position 3.5 -o ~/Desktop/shot.jpg
#   python3 capture_64mp.py --af
#   python3 capture_64mp.py --lens-position 6.0 --ev 0.5

import argparse
import os
from datetime import datetime


def main():
    parser = argparse.ArgumentParser(
        description="Capture 64MP photo with manual or auto focus",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog=(
            "Examples:\n"
            "  python3 capture_64mp.py --lens-position 5.0\n"
            "  python3 capture_64mp.py --lens-position 3.5 -o ~/Desktop/shot.jpg\n"
            "  python3 capture_64mp.py --af\n"
            "\n"
            "LensPosition guide (approximate):\n"
            "  0.0  = infinity\n"
            "  1.0  = ~2m\n"
            "  3.0  = ~0.5m\n"
            "  5.0  = ~0.3m\n"
            " 16.0  = ~9-10cm (closest)\n"
        )
    )
    parser.add_argument(
        "--lens-position", type=float, default=None,
        help="Manual focus: 0.0 (infinity) to ~16.0 (closest ~9-10cm)"
    )
    parser.add_argument(
        "--af", action="store_true",
        help="Autofocus (overrides --lens-position)"
    )
    parser.add_argument(
        "--af-time", type=int, default=5000,
        help="Autofocus settle time in ms (default: 5000)"
    )
    parser.add_argument(
        "--ev", type=float, default=0.0,
        help="Exposure compensation -4.0 to +4.0 (default: 0.0)"
    )
    parser.add_argument(
        "--sharpness", type=float, default=1.0,
        help="Sharpness 0.0-2.0 (default: 1.0)"
    )
    parser.add_argument(
        "-o", "--output", type=str, default=None,
        help="Output JPEG path (default: auto-named in current directory)"
    )
    args = parser.parse_args()

    use_af = args.af or (args.lens_position is None)

    # Auto output filename
    if args.output is None:
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        focus_tag = "_af" if use_af else ("_lp%.2f" % args.lens_position)
        ev_tag = ("_ev%.1f" % args.ev) if args.ev != 0.0 else ""
        args.output = "%s_64mp%s%s.jpg" % (ts, focus_tag, ev_tag)

    out_dir = os.path.dirname(os.path.abspath(args.output))
    os.makedirs(out_dir, exist_ok=True)

    # Base command: 64MP full sensor mode
    base = (
        "rpicam-still -n --mode 9248:6944:12:P "
        "--ev %.1f --sharpness %.1f -o %s"
        % (args.ev, args.sharpness, args.output)
    )

    if use_af:
        cmd = "%s -t %d --autofocus-mode auto --autofocus-range macro" % (base, args.af_time)
        print("Focus : autofocus (waiting %dms)" % args.af_time)
    else:
        cmd = "%s --immediate --lens-position %.2f" % (base, args.lens_position)
        print("Focus : LensPosition=%.2f" % args.lens_position)

    print("Mode  : 9248x6944 (64MP)")
    print("EV    : %.1f   Sharpness: %.1f" % (args.ev, args.sharpness))
    print("Output: %s" % args.output)
    print("Capturing...")

    ret = os.system(cmd)
    if ret == 0:
        print("Done: %s" % args.output)
    else:
        print("Error: rpicam-still failed (exit code %d)" % ret)


if __name__ == "__main__":
    main()
