#!/bin/bash

libcamera-still -n -t 15000 --mode 9248:6944:12:P  --autofocus-mode auto --autofocus-range macro  --autofocus-window 0.5, 0.5, 0.1, 0.1   --verbose 1 --ev 0 -o ~/Desktop/demo.jpg