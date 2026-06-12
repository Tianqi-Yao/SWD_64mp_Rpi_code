# 快速开始

按以下步骤启动64MP摄像头的定时自动+固定焦距采集。

## 1. 环境检查

```bash
# 确认摄像头被识别
rpicam-hello --list-cameras

# 确保已安装 rpicam-apps 和 Picamera2
sudo apt install rpicam-apps python3-picamera2

# calibration.py 需要 matplotlib 绘制清晰度曲线，opencv 计算清晰度
sudo apt install python3-matplotlib python3-opencv
```

## 2. 寻找最佳对焦距离

打开实时预览，手动调节对焦直到拍摄对象清晰：

```bash
cd cam_test
python3 preview_focus_hybrid.py
```

- `=`/`-`、`]`/`[`、`.`/`,` 调节 LensPosition（精细/中等/粗调）
- `t` 进行单次自动对焦
- `s` 保存一张测试照片
- `q` 退出

记下预览窗口标题栏显示的 LensPosition 值，后面会用作 `FIXED_LP`。

## 3. （可选）运行校准获得精确值

```bash
python3 calibration.py
```

会扫描一段 LensPosition 范围，测量清晰度，并在 `report.txt` 中给出推荐值。

## 4. 设置 `FIXED_LP`

编辑 `cam_test/batch_focus_capture.py`，设置：

```python
FIXED_LP = 5.0   # <- 替换为你测得的值
```

如有需要，可同时调整 `INTERVAL_SECONDS`（默认1800秒=30分钟）和 `STEP`（默认0.2）。

## 5. 手动测试运行

```bash
python3 batch_focus_capture.py
```

按 `Ctrl+C` 停止。检查输出：

```bash
ls ~/Desktop/images/auto_focus/
ls ~/Desktop/images/fixed_focus/
cat ~/Desktop/images/batch_log.txt
```

每个周期应在两个文件夹中各生成5张照片，文件名格式如 `20260611_120000_auto_lp4.80.jpg`。

## 6. 安装为 systemd 服务（开机自启）

```bash
bash 1_install_start_auto_services.sh
sudo systemctl status camera64.service
sudo journalctl -u camera64.service -f
```

停止服务：

```bash
bash 2_stop_auto_run.sh
```
