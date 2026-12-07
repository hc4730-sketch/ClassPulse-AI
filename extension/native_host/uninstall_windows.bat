@echo off
rem Removes the ClassPulse helper registration from Chrome for this Windows user. Not yet tested on Windows.
"%~dp0..\..\.venv\Scripts\python.exe" "%~dp0install_host.py" --uninstall
pause
