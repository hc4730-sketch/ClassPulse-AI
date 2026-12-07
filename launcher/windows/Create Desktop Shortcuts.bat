@echo off
rem ClassPulse (shortcuts) for Windows. Not yet tested on Windows; see launcher\windows\classpulse_launcher.ps1.
powershell -NoProfile -ExecutionPolicy Bypass -WindowStyle Hidden -File "%~dp0classpulse_launcher.ps1" shortcuts
