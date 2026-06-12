# CLAUDE.md

Claude Code 在本仓库中工作时的指引。

## 项目说明

基于 Arducam 64MP（OV64A40）摄像头、运行在 Raspberry Pi 上的自动化采集系统。完整说明见 `README.md` / `README_zh.md`，安装步骤见 `QUICKSTART.md` / `QUICKSTART_zh.md`。

## 驱动栈 —— 修改拍照相关代码前必读

- **驱动**：Picamera2 + `rpicam-still` 命令行工具。**不要**使用 V4L2/OpenCV（`cv2.VideoCapture`）——那是 16MP 项目的驱动栈，不适用于本项目。
- **对焦**：`LensPosition`，浮点数范围 `0.0`–`16.0`。`0.0` = 无限远，数值越大越近（`~16.0` 约为最近 9-10cm）。手动对焦用 `picam2.set_controls({"AfMode": 0, "LensPosition": lp})`，自动对焦用 `AfMode: 1/2`。
- **全分辨率**：9248x6944（64MP）。半分辨率/标准分辨率：4624x3472。
- **关键 OOM 规则**：**绝不**在全 64MP 分辨率下调用 `Picamera2.switch_mode_and_capture_file`（或任何进程内拍照方式）——会导致 Pi 内存溢出。所有全分辨率保存都必须通过 `rpicam-still` 子进程完成，例如：
  ```
  rpicam-still -n --immediate --mode 9248:6944:12:P --autofocus-mode manual --lens-position <lp> -o <file>
  ```
- Picamera2 适合用于轻量任务，在预览分辨率下进行：实时预览（QTGL）、单次自动对焦检测（`AfMode: 1, AfRange: 2, AfTrigger: 0`，轮询 `capture_metadata()` 直到 `AfState` 完成，再读取 `LensPosition`）。

## 目录结构（已精简至最小，详见 `cam_test/`）

- `calibration.py` —— 对焦清晰度扫描工具，独立、自包含。
- `preview_focus_hybrid.py` —— 实时预览 + 手动对焦/缩放/拍照，所有功能均保留原样。**不要**为新的预览功能再 fork 出新文件——如需新增预览功能，直接在此文件上扩展。
- `batch_focus_capture.py` —— 唯一的定时采集脚本。如需新的采集行为，请扩展此文件，**不要**再新建独立的拍照脚本（`capture_one.py`、`capture_64mp.py`、`interactive_focus.py`，以及旧的 `preview_focus.py`/`preview_focus_rpicamstill.py` 都已作为重复功能被特意删除）。
- `1_install_start_auto_services.sh` / `2_stop_auto_run.sh` —— 编号部署脚本（安装/停止 `camera64.service`）；调试预览和采集请直接运行 `python3 preview_focus_hybrid.py` / `python3 batch_focus_capture.py`，不需要额外的包装脚本。
- `setup_sixfab/` —— 与摄像头逻辑无关的蜂窝模块配置，不要与摄像头代码混在一起。

## 编码约定

- 超参数以全大写常量的形式写在每个脚本顶部（例如 `FIXED_LP`、`STEP`、`INTERVAL_SECONDS`、`LP_MIN`/`LP_MAX`）——新增可调参数也应放在这里，不要藏在函数内部。
- 日志模式：`log()` 辅助函数同时打印到终端并写入 `~/Desktop/images/` 下的日志文件，每个周期开始时调用 `log_system_status()` 记录磁盘/CPU温度/内存。
- systemd 服务名为 `camera64.service`（与 16MP 项目的 `camera.service` 区分）。
