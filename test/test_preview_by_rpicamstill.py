import subprocess
import sys
import termios
import tty
import select

def getch():
    fd = sys.stdin.fileno()
    old_settings = termios.tcgetattr(fd)
    try:
        tty.setraw(sys.stdin.fileno())
        ch = sys.stdin.read(1)
    finally:
        termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    return ch

# ROI (x, y, width, height)
roi_presets = {
    '1': (0.4, 0.4, 0.2, 0.2),  # Central
    '2': (0.3, 0.2, 0.2, 0.2),  # Top Left (TL)
    '3': (0.5, 0.2, 0.2, 0.2),  # Top Right (TR)
    '4': (0.3, 0.6, 0.2, 0.2),  # Bottom Left (BL)
    '5': (0.5, 0.6, 0.2, 0.2),  # Bottom Right (BR)
    '6': (0.475, 0.475, 0.05, 0.05),  # Central
    '7': (0.375, 0.275, 0.05, 0.05),  # Top Left (TL)
    '8': (0.575, 0.275, 0.05, 0.05),  # Top Right (TR)
    '9': (0.375, 0.675, 0.05, 0.05),  # Bottom Left (BL)
    '0': (0.575, 0.675, 0.05, 0.05),  # Bottom Right (BR)
    '`': (0,0,1,1) # all
}

current_roi = roi_presets['`']

def start_camera(roi):
    cmd = [
        'rpicam-still',
        '-t', '0',
        '--preview', '100,100,800,600',
        '--info-text', '#%frame (%fps fps) exp %exp ag %ag dg %dg focus %focus lp %lp afstate %afstate',
        '--roi', f'{roi[0]},{roi[1]},{roi[2]},{roi[3]}',
        '--autofocus-mode', 'continuous',
        '--autofocus-on-capture',
        '--autofocus-range', 'macro',
        '--hflip', '--vflip',
        '--autofocus-window', f'{roi[0]},{roi[1]},{roi[2]},{roi[3]}',
        '--verbose', '1'
    ]
    return subprocess.Popen(cmd)

def print_menu():
    print("\nChoose ROI:")
    print("1: mid")
    print("2: (TL)")
    print("3: (TR)")
    print("4: (BL)")
    print("5: (BR)")
    print("q: quit")
    print(f"current ROI: {current_roi}")

def main():
    global current_roi
    
    print("press 1-5 choose ROI ,q quit")
    camera_process = start_camera(current_roi)
    
    try:
        while True:
            if select.select([sys.stdin], [], [], 0.1)[0]:
                key = getch()
                if key in roi_presets:
                    current_roi = roi_presets[key]
                    print(f"\nswitch ROI {key}: {current_roi}")
                    camera_process.terminate()
                    camera_process = start_camera(current_roi)
                elif key == 'q':
                    break
    except KeyboardInterrupt:
        pass
    finally:
        camera_process.terminate()
        print("\nquit")

if __name__ == "__main__":
    main()
