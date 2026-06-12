# Quickstart

Get the 64MP camera running with scheduled auto+fixed focus capture.

## 1. Prerequisites

```bash
# Confirm the camera is detected
rpicam-hello --list-cameras

# Make sure rpicam-apps and Picamera2 are installed
sudo apt install rpicam-apps python3-picamera2

# calibration.py needs matplotlib (sharpness curve) and opencv (Laplacian sharpness)
sudo apt install python3-matplotlib python3-opencv
```

## 2. Find the best focus distance

Open the live preview and adjust focus manually until your subject is sharp:

```bash
cd cam_test
python3 preview_focus_hybrid.py
```

- `=`/`-`, `]`/`[`, `.`/`,` adjust LensPosition (fine/medium/coarse)
- `t` runs one-shot autofocus
- `s` saves a test photo
- `q` quits

Note the LensPosition value shown in the preview title bar — you'll use it as `FIXED_LP`.

## 3. (Optional) Run calibration for a precise value

```bash
python3 calibration.py
```

This scans a range of LensPosition values, measures sharpness, and writes `report.txt` with a recommended value.

## 4. Set `FIXED_LP`

Edit `cam_test/batch_focus_capture.py` and set:

```python
FIXED_LP = 5.0   # <- replace with your measured value
```

Adjust `INTERVAL_SECONDS` (default 1800s = 30 min) and `STEP` (default 0.2) if needed.

## 5. Test run manually

```bash
python3 batch_focus_capture.py
```

Press `Ctrl+C` to stop. Check the output:

```bash
ls ~/Desktop/images/auto_focus/
ls ~/Desktop/images/fixed_focus/
cat ~/Desktop/images/batch_log.txt
```

Each cycle should produce 5 photos in each folder, with filenames like `20260611_120000_auto_lp4.80.jpg`.

## 6. Install as a systemd service (auto-start on boot)

```bash
bash 1_install_start_auto_services.sh
sudo systemctl status camera64.service
sudo journalctl -u camera64.service -f
```

To stop:

```bash
bash 2_stop_auto_run.sh
```
