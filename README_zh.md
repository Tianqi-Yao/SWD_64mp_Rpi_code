# 64MP Arducam 自动图像采集系统

基于 Arducam 64MP（OV64A40）摄像头的自动化多焦距图像采集系统，通过 Picamera2 / rpicam-still 在 Raspberry Pi 上运行。每 30 分钟自动拍摄两组照片：一组围绕自动对焦结果，一组围绕固定焦距值。

---

## 硬件要求

| 硬件 | 说明 |
|---|---|
| Arducam 64MP（OV64A40）摄像头 | 全分辨率 9248x6944，通过 Picamera2 / `rpicam-still` 驱动 |
| Raspberry Pi | CSI 摄像头接口，需安装 libcamera/rpicam-apps |
| （可选）Sixfab 蜂窝模块 | ECM USB 模块，见 `setup_sixfab/` |

---

## 目录结构

```
64mp/
├── cam_test/
│   ├── calibration.py                  # 对焦校准：扫描 LensPosition，绘制清晰度曲线
│   ├── preview_focus_hybrid.py         # 实时预览 + 完整键盘对焦/缩放/拍照控制
│   ├── batch_focus_capture.py          # 主程序：定时自动+固定双焦距采集
│   ├── 1_install_start_auto_services.sh# 安装并启动 camera64.service（systemd）
│   └── 2_stop_auto_run.sh              # 停止 camera64.service
│
└── setup_sixfab/                       # （可选）Sixfab 蜂窝模块 ECM 配置脚本
    ├── 1_init_start_sixfab_ecm.sh
    ├── 2_open_once_ecm_bootstrap.sh
    └── 3_install_ecm_service.sh
```

---

## 功能模块说明

### `calibration.py` —— 对焦校准

两阶段 LensPosition 扫描，寻找最清晰的对焦位置：
- **粗扫描**：按 `--step`（默认 0.5）扫描配置范围内的 LensPosition
- **精扫描**：在粗扫描最佳值 ±`FINE_RANGE` 范围内，按步长 0.1 精细扫描

对每张照片计算 Laplacian 清晰度，保存所有图像，绘制清晰度曲线，并在 `report.txt` 中给出推荐的 `FIXED_LP` 值。

```bash
python3 calibration.py
python3 calibration.py --step 1.0 --mode quick
python3 calibration.py --step 0.5 --mode normal --no-fine
```

输出目录：`~/Desktop/calibration_YYYYMMDD_HHMMSS/`（`coarse/`、`fine/`、`sharpness_curve.png`、`report.txt`）

### `preview_focus_hybrid.py` —— 实时预览与手动对焦

默认使用 Picamera2 QTGL 预览（LensPosition/EV 通过 `set_controls` 即时生效）；按 `v` 键切换为 rpicam-still 子进程预览。所有保存的照片都通过 `rpicam-still` 子进程拍摄，避免全 64MP 帧导致的内存溢出（OOM）。

按键说明（在预览窗口按 `h` 查看完整列表）：

| 按键 | 功能 |
|---|---|
| `=` / `-` | LensPosition +0.1 / -0.1（精细） |
| `]` / `[` | LensPosition +0.5 / -0.5（中等） |
| `.` / `,` | LensPosition +1.0 / -1.0（粗调） |
| `t` | 单次自动对焦，完成后锁定 LensPosition |
| `e` / `w` | EV +0.5 / -0.5 |
| `z` / `x` | 放大 / 缩小 |
| `s` | 以当前设置拍摄一张照片 |
| `b` | 连拍：LensPosition ±0.5 共5张 |
| `n` | 曝光包围拍摄：EV -2 到 +2 共5张 |
| `m` | 切换保存分辨率 FULL（9248x6944）<-> HALF（4624x3472） |
| `v` | 切换预览后端（QTGL <-> rpicam-still） |
| `q` | 退出 |

```bash
python3 preview_focus_hybrid.py
```

### `batch_focus_capture.py` —— 定时自动+固定焦距采集

每 `INTERVAL_SECONDS`（默认 1800 秒 / 30 分钟）：

1. 记录磁盘/CPU/内存状态
2. 用 Picamera2 进行一次性自动对焦，得到 `best_lp`
3. **auto 组**（5张）：通过 `rpicam-still` 拍摄 `best_lp + [-2,-1,0,1,2] * STEP`
4. **fixed 组**（5张）：通过 `rpicam-still` 拍摄 `FIXED_LP + [-2,-1,0,1,2] * STEP`

输出目录：`~/Desktop/images/auto_focus/`、`~/Desktop/images/fixed_focus/`
日志文件：`~/Desktop/images/batch_log.txt`

---

## 配置参数速查

修改 `cam_test/batch_focus_capture.py` 顶部的常量：

| 参数 | 默认值 | 说明 |
|---|---|---|
| `INTERVAL_SECONDS` | `1800` | 两轮采集之间的等待时间（秒） |
| `FIXED_LP` | `5.0` | 固定对焦的目标 LensPosition（建议根据 `calibration.py` 的报告设置） |
| `STEP` | `0.2` | 每组5张照片之间的 LensPosition 间隔 |
| `OFFSETS` | `[-2,-1,0,1,2]` | 围绕组中心值的 `STEP` 倍数 |
| `LP_MIN` / `LP_MAX` | `0.0` / `16.0` | LensPosition 的有效范围（自动裁剪） |
| `CAPTURE_MODE` | `"9248:6944:12:P"` | rpicam-still 传感器模式（全 64MP） |

LensPosition 参考：`0.0` = 无限远，数值越大越近（`~16.0` 约为最近 9-10cm）。

---

## 自动化部署（systemd）

`cam_test/1_install_start_auto_services.sh` 会创建并启动 `camera64.service`，运行 `batch_focus_capture.py`，失败后 5 秒自动重启。

```bash
sudo systemctl status camera64.service     # 查看状态
sudo journalctl -u camera64.service -f     # 实时查看日志
bash 2_stop_auto_run.sh                    # 停止服务
```

---

## 常见问题

**摄像头无法识别**
- 检查 CSI 排线连接是否正常
- 使用 `rpicam-hello --list-cameras` 确认设备已被识别

**全分辨率拍摄时内存溢出（OOM）**
- 确保拍照走的是 `rpicam-still` 子进程，而不是 Picamera2 在全 64MP 下的 `switch_mode_and_capture_file` —— 这正是 `batch_focus_capture.py` 和 `preview_focus_hybrid.py` 在保存照片时都使用 rpicam-still 子进程的原因。

**图像模糊**
- 先运行 `calibration.py` 找到最佳 LensPosition，再相应设置 `batch_focus_capture.py` 中的 `FIXED_LP`。

**找不到 `rpicam-still` 命令**
- 安装/更新 `rpicam-apps`：`sudo apt install rpicam-apps`
