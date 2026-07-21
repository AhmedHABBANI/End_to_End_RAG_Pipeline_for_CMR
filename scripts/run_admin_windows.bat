@echo off
setlocal
cd /d "%~dp0\.."

call ".venv\Scripts\activate.bat"
python -m apps.admin_api.server --host 127.0.0.1 --port 8090
