@echo off
title Build ZENO Android APK
cd /d "%~dp0"
echo ========================================================
echo             Building Standalone ZENO Android APK
echo ========================================================
echo.
echo Building a standalone installable .apk file using EAS Build...
echo.
npx eas-cli build --platform android --profile preview
if %errorlevel% neq 0 (
    echo.
    echo If EAS is not logged in, run: npx eas login
    echo Then run: npx eas build -p android --profile preview
    echo.
    pause
)
