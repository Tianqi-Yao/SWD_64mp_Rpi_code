# 64MP Arducam Automated Capture System

Automated multi-focus image capture system for the Arducam 64MP (OV64A40) camera, running on a Raspberry Pi via Picamera2 / rpicam-still. Every 30 minutes it captures two groups of 5 photos: one centered on an autofocus result, one centered on a fixed focus value.

---

## Hardware

| Component | Notes |
|---|---|
| Arducam 64MP (OV64A40) camera module | Full resolution 9248x6944, driven via Picamera2 / `rpicam-still` |
| Raspberry Pi | CSI camera interface, libcamera/rpicam-apps installed |
| (Optional) Sixfab cellular modem | ECM USB modem, see `setup_sixfab/` |

---

## Directory Structure

```
64mp/
├── cam_test/
│   ├── calibration.py                  # Focus calibration: scans LensPosition, plots sharpness curve
│   ├── preview_focus_hybrid.py         # Live preview + full keyboard focus/zoom/capture control
│   ├── batch_focus_capture.py          # Main program: scheduled auto+fixed focus capture
│   ├── 1_install_start_auto_services.sh# Install & start camera64.service (systemd)
│   └── 2_stop_auto_run.sh              # Stop camera64.service
│
└── setup_sixfab/                       # (Optional) Sixfab cellular modem ECM setup scripts
    ├── 1_init_start_sixfab_ecm.sh
    ├── 2_open_once_ecm_bootstrap.sh
    └── 3_install_ecm_service.sh
```

---

## Module Overview

### `calibration.py` — Focus Calibration

Two-phase LensPosition scan to find the sharpest focus:
- **Coarse scan**: `--step` (default 0.5) across the configured LensPosition range
- **Fine scan**: +/-`FINE_RANGE` around the coarse best, step 0.1

Measures Laplacian sharpness for each shot, saves all images, plots a sharpness curve, and writes a `report.txt` with the recommended `FIXED_LP` value.

```bash
python3 calibration.py
python3 calibration.py --step 1.0 --mode quick
python3 calibration.py --step 0.5 --mode normal --no-fine
```

Output: `~/Desktop/calibration_YYYYMMDD_HHMMSS/` (`coarse/`, `fine/`, `sharpness_curve.png`, `report.txt`)

### `preview_focus_hybrid.py` — Live Preview & Manual Focus

Default Picamera2 QTGL preview (instant LensPosition/EV via `set_controls`); press `v` to switch to an rpicam-still subprocess preview. All saved captures go through `rpicam-still` to avoid OOM on full 64MP frames.

Key bindings (press `h` in the preview window for the full list):

| Key | Action |
|---|---|
| `=` / `-` | LensPosition +0.1 / -0.1 (fine) |
| `]` / `[` | LensPosition +0.5 / -0.5 (medium) |
| `.` / `,` | LensPosition +1.0 / -1.0 (coarse) |
| `t` | One-shot autofocus, locks LensPosition when done |
| `e` / `w` | EV +0.5 / -0.5 |
| `z` / `x` | Zoom in / out |
| `s` | Save a single photo at current settings |
| `b` | Burst: 5 shots at LensPosition +/-0.5 |
| `n` | EV bracket: 5 shots, EV -2 to +2 |
| `m` | Toggle save resolution FULL (9248x6944) <-> HALF (4624x3472) |
| `v` | Toggle preview backend (QTGL <-> rpicam-still) |
| `q` | Quit |

```bash
python3 preview_focus_hybrid.py
```

### `batch_focus_capture.py` — Scheduled Auto+Fixed Capture

Every `INTERVAL_SECONDS` (default 1800s / 30 min):

1. Logs disk/CPU/memory status
2. Runs a one-shot Picamera2 autofocus to find `best_lp`
3. **Auto group** (5 photos): `best_lp + [-2,-1,0,1,2] * STEP` via `rpicam-still`
4. **Fixed group** (5 photos): `FIXED_LP + [-2,-1,0,1,2] * STEP` via `rpicam-still`

Output: `~/Desktop/images/auto_focus/`, `~/Desktop/images/fixed_focus/`
Log: `~/Desktop/images/batch_log.txt`

---

## Configuration Reference

Edit the constants at the top of `cam_test/batch_focus_capture.py`:

| Parameter | Default | Description |
|---|---|---|
| `INTERVAL_SECONDS` | `1800` | Seconds between capture cycles |
| `FIXED_LP` | `5.0` | Fixed-focus target LensPosition (set this from `calibration.py`'s report) |
| `STEP` | `0.2` | LensPosition spacing between the 5 shots in each group |
| `OFFSETS` | `[-2,-1,0,1,2]` | Multipliers of `STEP` applied around the group center |
| `LP_MIN` / `LP_MAX` | `0.0` / `16.0` | Valid LensPosition range (clamped) |
| `CAPTURE_MODE` | `"9248:6944:12:P"` | rpicam-still sensor mode (full 64MP) |

LensPosition reference: `0.0` = infinity, higher = closer (`~16.0` = ~9-10cm closest).

---

## Automated Deployment (systemd)

`cam_test/1_install_start_auto_services.sh` creates and starts `camera64.service`, which runs `batch_focus_capture.py` and restarts it on failure (5s delay).

```bash
sudo systemctl status camera64.service     # check status
sudo journalctl -u camera64.service -f     # live logs
bash 2_stop_auto_run.sh                    # stop the service
```

---

## Troubleshooting

**Camera not detected**
- Check the CSI ribbon cable connection
- Verify with `rpicam-hello --list-cameras`

**Out of memory on full-resolution capture**
- Make sure captures go through `rpicam-still` (subprocess), not `Picamera2.switch_mode_and_capture_file` at full 64MP — this is why `batch_focus_capture.py` and `preview_focus_hybrid.py` use the rpicam-still subprocess for saves.

**Image is blurry**
- Run `calibration.py` to find the best LensPosition, then set `FIXED_LP` in `batch_focus_capture.py` accordingly.

**`rpicam-still` command not found**
- Install/update `rpicam-apps`: `sudo apt install rpicam-apps`
