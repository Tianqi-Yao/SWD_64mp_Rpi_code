rpicam-still 能拍 64MP，Picamera2 会 OOM？

test_run_rpicam-still.py — 不占 Python 内存

sensor (9248×6944) → ISP → JPEG压缩 → 直接写磁盘

rpicam-still 是独立进程，整个流水线在内核/GPU 空间完成，压缩好的 JPEG（约 15-30MB）直接写文件。Python 进程本身分配几乎为 0 内存。

---
test_run_picamera2.py — 必须在 Python RAM 里存放原始帧

capture_config = picam2.create_still_configuration(main={"size": (4624, 3472)})
picam2.switch_mode_and_capture_file(capture_config, filename)

switch_mode_and_capture_file 的内部流程：

sensor → ISP → 解码为 RGB/YUV 原始帧 → 存入 Python DMA buffer → 编码 JPEG → 写磁盘

关键：原始帧必须先在 Python 可访问的内存里存着。

┌──────────────────┬─────────┬───────────────────┐
│      分辨率      │ 像素数  │ RGB888 原始帧大小 │
├──────────────────┼─────────┼───────────────────┤
│ 4624×3472 (16MP) │ ~16M px │ ~47 MB            │
├──────────────────┼─────────┼───────────────────┤
│ 9248×6944 (64MP) │ ~64M px │ ~193 MB           │
└──────────────────┴─────────┴───────────────────┘

RPI 5 一般只有 4GB 或 8GB RAM，但 Picamera2 配置的 DMA buffer 池有数量限制（默认 4 个），64MP 时需要一次分配 4×193MB ≈ 772MB 的连续物理内存，再加上
Python 运行时、OS、ISP 固件，就会 OOM。

---
你代码里的限制

test_run_picamera2.py 第 44 行已经被降到 (4624, 3472) 了（16MP），如果改成 9248×6944 就会炸：

# line 44 -- 这是 16MP，改成 64MP 就 OOM
capture_config = picam2.create_still_configuration(main={"size": (4624, 3472)})

---
结论

- 需要 64MP 全分辨率 → 必须用 rpicam-still（subprocess），数据绕过 Python heap
- Picamera2 的职责 → 只做预览/控制（小分辨率），拿 LensPosition/FocusFoM 等元数据

这就是为什么 capture_one.py 也改成了 os.system("rpicam-still ...") 的原因。



---

# rpicam-still

官方说 `rpicam-still` 支持很多 legacy `raspistill` 选项，并且 `rpicam-apps` 参数需要用 `--参数名 值` 的形式传入。([Raspberry Pi][1])

## 1. 查看与基础

```bash
rpicam-still --help
rpicam-still --version
rpicam-still --list-cameras
```

`--list-cameras` 会列出相机编号和 sensor modes。([Raspberry Pi][2])

| 参数                        | 作用                       |
| ------------------------- | ------------------------ |
| `-h`, `--help`            | 显示所有参数                   |
| `--version`               | 显示 rpicam 和 libcamera 版本 |
| `--list-cameras`          | 列出相机和模式                  |
| `--camera 0`              | 选择第几个相机                  |
| `-c`, `--config file.txt` | 从配置文件读参数                 |

---

## 2. 输出文件

| 参数                  | 作用                    | 示例                          |
| ------------------- | --------------------- | --------------------------- |
| `-o`, `--output`    | 输出文件                  | `-o test.jpg`               |
| `--encoding`        | 输出格式                  | `--encoding png`            |
| `-q`, `--quality`   | JPEG 质量，1 到 100，默认 93 | `-q 95`                     |
| `--raw`, `-r`       | 同时保存 DNG RAW          | `-r`                        |
| `--exif`            | 写入 JPEG EXIF          | `--exif IFD0.Artist=Tianqi` |
| `--metadata`        | 保存拍摄 metadata         | `--metadata meta.json`      |
| `--metadata-format` | `txt` 或 `json`        | `--metadata-format json`    |

RAW 会保存成 DNG，metadata 可以保存为 text 或 JSON。([Raspberry Pi][2])

---

## 3. 时间和预览

| 参数                   | 作用                 | 示例                              |
| -------------------- | ------------------ | ------------------------------- |
| `-t`, `--timeout`    | 拍照前等待时间，默认 5000 ms | `-t 1000`                       |
| `-n`, `--nopreview`  | 不显示预览              | `-n`                            |
| `-p`, `--preview`    | 预览窗口位置和大小          | `--preview 100,100,500,500`     |
| `-f`, `--fullscreen` | 全屏预览               | `-f`                            |
| `--qt-preview`       | Qt 预览窗口            |                                 |
| `--info-text`        | 预览窗口标题显示参数         | `--info-text "%exp %ag %focus"` |
| `--immediate`        | 不等预览，马上拍           |                                 |

`timeout` 支持 `ms`, `s`, `min`, `us`, `ns` 等单位；拍 still 时它表示先预览/稳定一段时间再拍。([Raspberry Pi][2])

---

## 4. 分辨率、裁切、sensor mode

| 参数                    | 作用             | 示例                        |
| --------------------- | -------------- | ------------------------- |
| `--width`             | 输出宽度           | `--width 4656`            |
| `--height`            | 输出高度           | `--height 3496`           |
| `--viewfinder-width`  | 预览流宽度，不影响最终图像  | `--viewfinder-width 1024` |
| `--viewfinder-height` | 预览流高度          | `--viewfinder-height 768` |
| `--mode`              | 指定 sensor mode | `--mode 4656:3496:10:P`   |
| `--roi`               | 只取 sensor 的一部分 | `--roi 0.25,0.25,0.5,0.5` |

`--roi x,y,w,h` 都是 0 到 1 的比例。比如：

```bash
--roi 0.25,0.25,0.5,0.5
```

意思是从中心裁出 50% 宽、50% 高的区域。默认是：

```bash
--roi 0,0,1,1
```

也就是全画面。([Raspberry Pi][2])

---

## 5. 曝光、亮度、增益

| 参数             | 作用           | 示例                   |
| -------------- | ------------ | -------------------- |
| `--ev`         | 曝光补偿，单位 stop | `--ev -1`            |
| `--shutter`    | 快门时间，单位微秒    | `--shutter 8000`     |
| `--gain`       | 增益           | `--gain 1`           |
| `--analoggain` | `--gain` 的别名 | `--analoggain 2`     |
| `--metering`   | 测光模式         | `--metering average` |
| `--exposure`   | 曝光策略         | `--exposure sport`   |
| `--brightness` | 图像亮度偏移       | `--brightness 0.1`   |
| `--contrast`   | 对比度          | `--contrast 1.2`     |
| `--saturation` | 饱和度          | `--saturation 0.9`   |
| `--sharpness`  | 锐化           | `--sharpness 1.0`    |

`--ev` 是给自动曝光算法的目标补偿，范围大约是 `-10` 到 `10`，`0` 是标准值。`--shutter` 单位是微秒，而且即使设了 shutter，gain 仍可能自动变化，除非你也固定 gain。([Raspberry Pi][2])

常用：

```bash
--ev -0.7
```

黄色粘虫板容易过曝时可以用。

---

## 6. 测光 metering

```bash
--metering centre
--metering spot
--metering average
--metering custom
```

| 模式        | 含义              |
| --------- | --------------- |
| `centre`  | 中央重点测光，默认       |
| `spot`    | 点测光             |
| `average` | 全画面平均           |
| `custom`  | tuning file 自定义 |

([Raspberry Pi][2])

---

## 7. 白平衡

| 参数           | 作用      | 示例                   |
| ------------ | ------- | -------------------- |
| `--awb`      | 自动白平衡模式 | `--awb daylight`     |
| `--awbgains` | 固定红、蓝增益 | `--awbgains 1.5,1.3` |

AWB 模式包括：

```bash
auto
incandescent
tungsten
fluorescent
indoor
daylight
cloudy
custom
```

如果想真正固定白平衡，应该用 `--awbgains red,blue`，因为官方说明 `--awb` 模式本身并不完全关闭 AWB。([Raspberry Pi][2])

---

## 8. 对焦，Camera Module 3/自动对焦镜头重要

| 参数                       | 作用      | 示例                                   |
| ------------------------ | ------- | ------------------------------------ |
| `--autofocus-mode`       | 对焦模式    | `--autofocus-mode auto`              |
| `--autofocus-range`      | 对焦范围    | `--autofocus-range macro`            |
| `--autofocus-speed`      | 对焦速度    | `--autofocus-speed fast`             |
| `--autofocus-window`     | 对焦区域    | `--autofocus-window 0.3,0.3,0.4,0.4` |
| `--autofocus-on-capture` | 拍摄前重新对焦 |                                      |
| `--lens-position`        | 手动镜头位置  | `--lens-position 2.0`                |

`autofocus-mode` 可用值：

```bash
default
manual
auto
continuous
```

`autofocus-range` 可用：

```bash
normal
macro
full
```

这些只对支持 AF 的相机有效。([Raspberry Pi][2])

---

## 9. 翻转、旋转、HDR

| 参数                 | 作用         |
| ------------------ | ---------- |
| `--hflip`          | 水平翻转       |
| `--vflip`          | 垂直翻转       |
| `--rotation 0`     | 不旋转        |
| `--rotation 180`   | 旋转 180 度   |
| `--hdr off`        | 关闭 HDR     |
| `--hdr auto`       | 自动 HDR     |
| `--hdr single-exp` | 单曝光 HDR 处理 |

`--rotation` 只接受 `0` 或 `180`。`--hdr` 支持 `off`, `auto`, `single-exp`。([Raspberry Pi][2])

---

## 10. 降噪和 tuning

| 参数                        | 作用                |
| ------------------------- | ----------------- |
| `--denoise auto`          | 默认降噪              |
| `--denoise off`           | 关闭空间和颜色降噪         |
| `--denoise cdn_off`       | 关闭颜色降噪            |
| `--denoise cdn_fast`      | 快速颜色降噪            |
| `--denoise cdn_hq`        | 高质量颜色降噪           |
| `--tuning-file file.json` | 使用自定义 tuning file |

`tuning-file` 可以控制 AEC/AGC、AWB、颜色、降噪等更底层参数。([Raspberry Pi][2])

---

## 11. Timelapse 连拍

| 参数             | 作用                    |
| -------------- | --------------------- |
| `--timelapse`  | 每隔多少 ms 拍一张           |
| `--framestart` | 文件编号起始值               |
| `--datetime`   | 用日期时间做文件名             |
| `--timestamp`  | 用 Unix timestamp 做文件名 |
| `--restart`    | 长时间运行时重启相机            |

例子：

```bash
rpicam-still -t 100000 -o test%04d.jpg --timelapse 10000
```

意思是 100 秒内，每 10 秒拍一张。([Raspberry Pi][2])

---

## 12. Buffer 和后处理

| 参数                          | 作用                      |
| --------------------------- | ----------------------- |
| `--buffer-count`            | still capture buffer 数量 |
| `--viewfinder-buffer-count` | preview 阶段 buffer 数量    |
| `--post-process-file`       | 使用 JSON 后处理文件           |

`post-process-file` 可以接 OpenCV/TensorFlow Lite 等后处理流程。([Raspberry Pi][2])

---

## 13. 你这个 sticky card/SWD 采集推荐模板

### 自动曝光版本

```bash
rpicam-still \
-n \
-o img.jpg \
--width 4656 \
--height 3496 \
--quality 95 \
--ev -0.7 \
--metering average \
--awb daylight \
--autofocus-mode auto \
--autofocus-range macro \
--autofocus-on-capture \
-t 1500
```

### 更稳定的科研版本

```bash
rpicam-still \
-n \
-o img.jpg \
--width 4656 \
--height 3496 \
--quality 95 \
--shutter 8000 \
--gain 1 \
--awbgains 1.5,1.3 \
--autofocus-mode auto \
--autofocus-range macro \
--autofocus-on-capture \
--metadata meta.json \
--metadata-format json \
-t 1000
```

### 只拍中间 ROI

```bash
rpicam-still \
-n \
-o crop.jpg \
--roi 0.2,0.2,0.6,0.6 \
--width 3000 \
--height 2200
```

重点记这几个：`--ev` 调自动曝光目标，`--shutter` 固定曝光时间，`--gain` 固定增益，`--roi` 裁 sensor 区域，`--awbgains` 固定白平衡，`--autofocus-window` 指定对焦区域。

[1]: https://www.raspberrypi.com/documentation/computers/camera_software.html?utm_source=chatgpt.com "Camera software - Raspberry Pi Documentation"
[2]: https://www.raspberrypi.com/documentation/computers/camera_software.html "Camera software - Raspberry Pi Documentation"
