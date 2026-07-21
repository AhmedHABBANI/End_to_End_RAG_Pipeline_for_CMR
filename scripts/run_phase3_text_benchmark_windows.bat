@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.embeddings.benchmark_text ^
  --chunks "data\processed\rapport_activite_2024\normalized\chunks.jsonl" ^
  --queries "benchmarks\phase3\text_queries.jsonl" ^
  --config "benchmarks\phase3\config.json" ^
  --model-path ".model-cache\BAAI--bge-m3" ^
  --output-dir "data\processed\rapport_activite_2024\benchmarks\bge_m3"
pause
