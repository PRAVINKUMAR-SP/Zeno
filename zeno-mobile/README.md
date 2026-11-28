# 📱 ZENO AI — React Native Android Mobile App

The official mobile client for **ZENO AI**. Connects to your laptop over local Wi-Fi to give you full remote control of your PC from your smartphone.

---

## ⚡ Features

1. **Same Futuristic Cyber HUD**:
   * Obsidian black & electric cobalt neon styling.
   * Animated pulsing neural voice reactor.
   * Real-time communications feed with `ZENO`, `YOU`, and `SYS` tags.

2. **Cross-Device Laptop Control**:
   * 💬 **Open WhatsApp**: Tap a button or speak to open WhatsApp on your laptop.
   * 🎵 **Play Music**: Play YouTube songs directly on your PC.
   * 🔒 **Lock Laptop**: Instantly lock your Windows workstation remotely.
   * 📊 **PC Telemetry**: Real-time readout of laptop CPU, RAM, and Battery.

3. **Nearby Device Wi-Fi Sync ("CONNECT SECTION")**:
   * Scans and connects to your laptop on the same local Wi-Fi (`192.168.29.178:8765`).
   * One-tap Connect / Disconnect button with live latency indicator.

---

## 🚀 How to Run on Your Phone (Immediate - 1 Minute)

1. Make sure your phone and laptop are on the **same Wi-Fi network**.
2. Install **"Expo Go"** on your Android phone from the **Google Play Store**.
3. On your laptop, open `C:\Users\pravi\OneDrive\Desktop\Zera\zeno-mobile\` and double-click:
   ```cmd
   run_mobile.bat
   ```
4. A QR code will appear in your terminal.
5. Open **Expo Go** on your Android phone and scan the QR code.
6. The ZENO mobile interface will instantly open on your phone!

---

## 📦 How to Build the Standalone `.apk` File

To compile into a standalone `.apk` that you can directly install and keep on your phone storage:

1. Open a terminal in `zeno-mobile`:
   ```bash
   npx eas-cli build --platform android --profile preview
   ```
2. When the build finishes, it provides a download link for `zeno.apk`.
3. Download and install `zeno.apk` directly on your Android phone!
