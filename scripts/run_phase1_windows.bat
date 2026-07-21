@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" python -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install --upgrade pip
python -m pip install -r requirements.txt
python -m services.ingestion.classify_pages "data\raw\Rapport_activite_2024.pdf" --output-dir "data\processed\rapport_activite_2024\classification"
pause
