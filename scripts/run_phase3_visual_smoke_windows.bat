@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.embeddings.benchmark_visual ^
  --pages "data\processed\rapport_activite_2024\normalized\pages.jsonl" ^
  --normalized-dir "data\processed\rapport_activite_2024\normalized" ^
  --queries "benchmarks\phase3\visual_queries.jsonl" ^
  --config "benchmarks\phase3\config.json" ^
  --model-path ".model-cache\colsmol-500m\adapter" ^
  --output-dir "data\processed\rapport_activite_2024\benchmarks\colsmol" ^
  --page-limit 1
pause
