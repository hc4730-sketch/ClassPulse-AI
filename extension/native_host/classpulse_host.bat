@echo off
rem Started by Chrome (Windows) through the native messaging host manifest; not meant to be run by hand.
rem Not yet tested on Windows. Errors go to launcher\logs\native_host.log.
setlocal
set "ROOT=%~dp0..\.."
if not exist "%ROOT%\launcher\logs" mkdir "%ROOT%\launcher\logs" >nul 2>&1
if not exist "%ROOT%\.venv\Scripts\python.exe" (
  >>"%ROOT%\launcher\logs\native_host.log" echo cannot start: .venv\Scripts\python.exe is missing
  exit /b 1
)
"%ROOT%\.venv\Scripts\python.exe" "%~dp0classpulse_host.py" %* 2>>"%ROOT%\launcher\logs\native_host.log"
