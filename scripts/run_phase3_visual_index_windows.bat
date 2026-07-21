@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.indexing.index_visual ^
  --pages "data\processed\rapport_activite_2024\normalized\pages.jsonl" ^
  --manifest "data\processed\rapport_activite_2024\embeddings\colsmol\manifest.jsonl" ^
  --embeddings-dir "data\processed\rapport_activite_2024\embeddings\colsmol" ^
  --report "data\processed\rapport_activite_2024\indexes\visual_index_report.json" ^
  --report-year 2024 ^
  --batch-size 1
