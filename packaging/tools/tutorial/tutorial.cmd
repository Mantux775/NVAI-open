@echo off
rem Starts tutorial.py with the Python that NVAI-open brings along (see README.md).
setlocal
set "APP=%~dp0..\..\.."
for /f "tokens=2,*" %%a in ('reg query "HKCU\Software\NV-AI" /v InstallDir 2^>nul ^| findstr /c:"InstallDir"') do set "APP=%%b"
"%APP%\external\comfyui\.venv\Scripts\python.exe" -X utf8 "%~dp0tutorial.py" %*
