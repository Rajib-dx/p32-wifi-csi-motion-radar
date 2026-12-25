Save this as `README.md` in the root directory of `D:\MySpace\esp32_csi_radar`. It matches your exact Station Mode (`WIFI_MODE_STA`) firmware, `src/secrets.h` setup, ESP-IDF 6.0.1 / PlatformIO configuration, `COM5` at `921600` baud, and the multithreaded auto-calibrating Python DSP visualizer.

```markdown
# ESP32 Wi-Fi CSI Human Presence & Motion Radar

A device-free RF sensing system that turns an **ESP32 DevKit V1** and a standard **2.4 GHz Wi-Fi router** into a real-time human presence and motion radar using physical-layer **Channel State Information (CSI)**—no cameras, PIR sensors, or wearables required.

---

## Overview

Instead of relying on averaged RSSI, this project hooks directly into the ESP32's **IEEE 802.11n Wi-Fi baseband** via **ESP-IDF 6.0.1** to extract raw complex subcarrier channel matrices ($H_k = I_k + jQ_k$). Because the human body strongly absorbs and reflects 2.4 GHz radio waves, movement across the room's multipath environment creates measurable amplitude ripples across individual OFDM subcarriers.

The firmware runs in **Station Mode (`WIFI_MODE_STA`)** with modem sleep disabled (`WIFI_PS_NONE`), streams subcarrier magnitudes over high-speed UART (`921,600` baud), and feeds a multithreaded Python DSP visualizer that performs AGC compensation, spatial smoothing, sliding-window variance analysis, and adaptive empty-room threshold calibration.

---

## System Architecture

```text
[2.4 GHz Wi-Fi Router] ──(802.11n OFDM Frames)──► [ESP32 DevKit V1 (Station Mode + CSI)]
                                                               │
                                                  (921,600 bps UART via COM5)
                                                               ▼
                                              [Python DSP Visualizer (Windows)]
                                    (52 Active Subcarriers -> L2 Norm -> Rolling Std Dev)

```

| Layer | Technology | Responsibility |
| --- | --- | --- |
| **RF Illumination** | 2.4 GHz Router + `ping -t` | Generates steady 802.11n frames over a fixed Tx–Rx geometry |
| **Embedded Firmware** | ESP32 (`espidf` 6.0.1 / PlatformIO) | Associates in STA mode, extracts `(I, Q)` CSI matrices, computes $\sqrt{I^2 + Q^2}$, streams CSV |
| **Host DSP & UI** | Python (`pyserial`, `numpy`, `matplotlib`) | Decoupled serial reader, L2 AGC normalization, temporal std dev, adaptive thresholding |

---

## Repository Structure

```text
esp32_csi_radar/
├── src/
│   ├── CMakeLists.txt
│   ├── main.c              # Station Mode Wi-Fi & CSI extraction firmware
│   ├── secrets.h.example   # Credential template (copy to secrets.h)
│   └── secrets.h           # Local Wi-Fi credentials (gitignored)
├── platformio.ini          # PlatformIO environment (COM5, 921600 baud)
├── sdkconfig.defaults      # Enables CONFIG_ESP_WIFI_CSI_ENABLED & 921600 UART
├── radar_visualizer.py     # Real-time multithreaded CSI heatmap & motion detector
└── .gitignore

```

---

## Hardware & Software Prerequisites

* **Hardware:** ESP32 DevKit V1 + USB data cable
* **Host OS:** Windows (tested on `COM5`)
* **IDE & Framework:** VS Code + PlatformIO + ESP-IDF (`6.0.1`)
* **Python Dependencies:**
```bash
pip install pyserial numpy matplotlib

```



---

## Quick Start

### 1. Configure Wi-Fi Credentials

Copy `src/secrets.h.example` to `src/secrets.h` and fill in your **2.4 GHz** Wi-Fi network details (ESP32 does not support 5 GHz):

```c
#pragma once

#define WIFI_SSID "YOUR_2.4G_WIFI_NAME"
#define WIFI_PASS "YOUR_WIFI_PASSWORD"

```

### 2. Flash the ESP32 Firmware

1. Open the project folder in **VS Code** with PlatformIO.
2. Verify `upload_port` and `monitor_port` in `platformio.ini` match your ESP32's serial port (default: `COM5`).
3. If building for the first time after editing `sdkconfig.defaults`, let PlatformIO regenerate `sdkconfig` cleanly.
4. Click **Upload (`→`)** or run:
```bash
pio run -t upload

```



### 3. Get the ESP32 IP & Start Traffic

1. Open the PlatformIO Serial Monitor briefly and note the assigned IP address:
```text
I (xxxx) CSI_STA_RADAR: Connected! ESP32 IP Address: 192.168.1.XX

```


2. Close the Serial Monitor so `COM5` is free.
3. Open Command Prompt and start a continuous ping to generate a steady CSI stream:
```cmd
ping -t 192.168.1.XX

```



### 4. Launch the Real-Time Radar Visualizer

```bash
python radar_visualizer.py

```

Stay still for the first **35 frames** while the system auto-calibrates the empty-room noise floor (`CALIBRATING 0/35...`). Once calibrated, the status switches to green (`CLEAR / EMPTY`), and moving between the router and the ESP32 will spike the **Motion Index** above the dashed threshold line and highlight perturbed subcarriers on the heatmap.

---

## Signal Processing Pipeline

1. **Active Subcarrier Extraction:** Keeps the 52 active OFDM data subcarriers (`indices 6–31` and `33–58`), discarding guard bands and the DC null subcarrier.
2. **L2 Energy Normalization:** Divides each frame vector by its Euclidean norm ($\|\mathbf{h}\|_2$) to remove discrete Automatic Gain Control (AGC) jumps while preserving relative frequency shape.
3. **Spatial Smoothing:** Applies a 3-point moving average across adjacent subcarriers to suppress single-frequency impulse noise.
4. **Temporal Rolling Volatility:** Computes the standard deviation $\sigma_k$ of each subcarrier over a 12-frame sliding window and averages the top 20 most volatile subcarriers to produce the scalar **Motion Index**.
5. **Adaptive Noise-Floor Thresholding:** Sets the detection threshold dynamically after calibration:

$$T_{\text{detect}} = \mu_{\text{noise}} + 4.5\,\sigma_{\text{noise}}$$



---

## Tuning Tips

* **Sensitivity:** Adjust `SENSITIVITY_SIGMA` in `radar_visualizer.py` (`3.2`–`3.8` for subtle movement, `4.5` default for walking, `6.0` for noisier environments).
* **Placement:** Position the ESP32 **1.5 to 3 meters** from the router with an open path across the primary Fresnel zone, away from metal enclosures.

---


```

```
