import threading
import time
from collections import deque
import numpy as np
import serial
import matplotlib
matplotlib.use("TkAgg")
import matplotlib.pyplot as plt
from matplotlib.animation import FuncAnimation

SERIAL_PORT = "COM5"
BAUD_RATE = 921600
WINDOW_SIZE = 150
TEMPORAL_BUF_LEN = 12
CALIBRATION_FRAMES = 35
SENSITIVITY_SIGMA = 3

lock = threading.Lock()
motion_history = deque([0.0] * WINDOW_SIZE, maxlen=WINDOW_SIZE)
subcarrier_matrix = np.zeros((WINDOW_SIZE, 52), dtype=np.float32)
latest_score = 0.0
dynamic_threshold = 2.0
is_calibrated = False
calib_progress = 0
packet_counter = 0
last_packet_time = 0.0
running = True


def serial_worker():
    global latest_score, dynamic_threshold, is_calibrated, calib_progress
    global packet_counter, last_packet_time, subcarrier_matrix
    frame_buffer = deque(maxlen=TEMPORAL_BUF_LEN)
    calib_scores = []

    try:
        ser = serial.Serial(SERIAL_PORT, BAUD_RATE, timeout=0.2)
        ser.reset_input_buffer()
    except Exception as e:
        print(f"[SERIAL ERROR] Could not open {SERIAL_PORT}: {e}")
        return

    while running:
        try:
            raw_line = ser.readline().decode("utf-8", errors="ignore").strip()
            if not raw_line.startswith("CSI_DATA,"):
                continue

            parts = raw_line.split(",")
            if len(parts) < 55:
                continue

            amps = np.array([float(x) for x in parts[3:]], dtype=np.float32)

            # Extract 52 active subcarriers whether ESP32 sends 64 (HT20) or 128 (HT40/LTF)
            if len(amps) >= 128:
                active_amps = np.concatenate([amps[6:32], amps[33:59]])
            elif len(amps) >= 64:
                active_amps = np.concatenate([amps[6:32], amps[33:59]])
            elif len(amps) >= 52:
                active_amps = amps[:52]
            else:
                continue

            norm = np.linalg.norm(active_amps)
            if norm > 0:
                active_amps = (active_amps / norm) * 100.0

            smoothed_amps = np.convolve(active_amps, np.ones(3) / 3.0, mode="same")
            frame_buffer.append(smoothed_amps)

            with lock:
                packet_counter += 1
                last_packet_time = time.time()

            if len(frame_buffer) < TEMPORAL_BUF_LEN:
                continue

            mat = np.array(frame_buffer)
            subcarrier_std = np.std(mat, axis=0)
            top_subcarriers = np.sort(subcarrier_std)[-20:]
            score = float(np.mean(top_subcarriers))

            if not is_calibrated:
                calib_scores.append(score)
                with lock:
                    calib_progress = len(calib_scores)
                if len(calib_scores) >= CALIBRATION_FRAMES:
                    noise_mean = float(np.mean(calib_scores))
                    noise_std = max(float(np.std(calib_scores)), 0.08)
                    dynamic_threshold = noise_mean + (SENSITIVITY_SIGMA * noise_std)
                    is_calibrated = True
                continue

            with lock:
                latest_score = score
                motion_history.append(score)
                subcarrier_matrix = np.roll(subcarrier_matrix, -1, axis=0)
                subcarrier_matrix[-1, :] = subcarrier_std

        except ValueError:
            continue
        except Exception as e:
            print(f"[READ ERROR] {e}")
            time.sleep(0.1)

    ser.close()


reader_thread = threading.Thread(target=serial_worker, daemon=True)
reader_thread.start()

fig, (ax_heat, ax_motion) = plt.subplots(2, 1, figsize=(10, 7))
fig.suptitle("ESP32 Wi-Fi CSI Radar — BSSID-Locked & Auto-Calibrated (COM5)", fontsize=13, fontweight="bold")

heatmap = ax_heat.imshow(
    subcarrier_matrix.T, aspect="auto", cmap="inferno", vmin=0, vmax=5.0, origin="lower"
)
ax_heat.set_ylabel("Subcarrier Index")
ax_heat.set_title("Subcarrier Temporal Volatility (Rolling Std Dev)")
plt.colorbar(heatmap, ax=ax_heat, label="Volatility")

line_motion, = ax_motion.plot(range(WINDOW_SIZE), list(motion_history), color="#007acc", linewidth=2)
thresh_line = ax_motion.axhline(dynamic_threshold, color="red", linestyle="--", label="Auto-Calibrated Threshold")
ax_motion.set_ylim(0, 8)
ax_motion.set_ylabel("Motion Index")
ax_motion.set_xlabel("Captured Wi-Fi Frames")
ax_motion.legend(loc="upper right")

status_text = ax_motion.text(
    0.02, 0.85, "CALIBRATING 0/35...",
    transform=ax_motion.transAxes, fontsize=11, fontweight="bold", color="orange"
)

prev_count = 0
prev_time = time.time()


def update_plot(_frame):
    global prev_count, prev_time
    now = time.time()
    dt = max(now - prev_time, 1e-3)

    with lock:
        mat_copy = subcarrier_matrix.copy()
        hist_copy = list(motion_history)
        score = latest_score
        thresh = dynamic_threshold
        calibrated = is_calibrated
        prog = calib_progress
        count = packet_counter
        age = now - last_packet_time if last_packet_time > 0 else 999.0

    fps = (count - prev_count) / dt
    prev_count = count
    prev_time = now

    heatmap.set_data(mat_copy.T)
    line_motion.set_ydata(hist_copy)
    thresh_line.set_ydata([thresh, thresh])

    if not calibrated:
        status_text.set_text(f"CALIBRATING ({prog}/{CALIBRATION_FRAMES}) | {fps:.1f} pkt/s")
        status_text.set_color("orange")
    elif age > 2.0:
        status_text.set_text(f"STREAM PAUSED (Run ping -t) | {fps:.1f} pkt/s")
        status_text.set_color("orange")
    elif score > thresh:
        status_text.set_text(f"MOTION DETECTED ({score:.2f} > {thresh:.2f}) | {fps:.1f} pkt/s")
        status_text.set_color("red")
    else:
        status_text.set_text(f"CLEAR / EMPTY ({score:.2f} < {thresh:.2f}) | {fps:.1f} pkt/s")
        status_text.set_color("green")

    return heatmap, line_motion, thresh_line, status_text


ani = FuncAnimation(fig, update_plot, interval=60, blit=False, cache_frame_data=False)
plt.tight_layout()

try:
    plt.show()
finally:
    running = False