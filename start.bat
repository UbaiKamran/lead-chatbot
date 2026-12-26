@echo off
cd /d "%~dp0"
if exist ".venv\Scripts\python.exe" (
  ".venv\Scripts\python.exe" start.py
  goto end
)
for %%v in (3.13 3.12 3.11) do (
  py -%%v --version >nul 2>&1 && (
    py -%%v start.py
    goto end
  )
)
python start.py
:end
if errorlevel 1 pause
