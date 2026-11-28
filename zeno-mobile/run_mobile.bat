@echo off
title ZENO AI Mobile App
cd /d "%~dp0"
echo ========================================================
echo               Starting ZENO Mobile App (Expo)
echo ========================================================
echo.
echo 1. Make sure your phone is connected to the SAME Wi-Fi as this PC.
echo 2. Install "Expo Go" on your Android phone from Google Play Store.
echo 3. Scan the QR code shown below with your phone camera or Expo Go.
echo.
echo PC Gateway IP: 192.168.29.178:8765
echo.
npx expo start
pause
