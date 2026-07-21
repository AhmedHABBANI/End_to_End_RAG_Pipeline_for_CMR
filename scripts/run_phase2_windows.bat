@echo off
setlocal
cd /d "%~dp0\.."

if not exist ".venv\Scripts\python.exe" python -m venv .venv
call ".venv\Scripts\activate.bat"
python -m pip install -r requirements.txt
python -m services.ingestion.normalize_document ^
  "data\raw\Rapport_activite_2024.pdf" ^
  --classification "data\processed\rapport_activite_2024\classification\Rapport_activite_2024_page_classification.json" ^
  --output-dir "data\processed\rapport_activite_2024\normalized" ^
  --title "Rapport d'activite 2024" ^
  --institution "CMR" ^
  --report-year 2024 ^
  --render-dpi 144
pause
