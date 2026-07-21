@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.retrieval.validate_evaluation_dataset ^
  "benchmarks\phase4\evaluation_queries.jsonl"
if errorlevel 1 exit /b 1

python -m services.retrieval.evaluate_hybrid ^
  --queries "benchmarks\phase4\evaluation_queries.jsonl" ^
  --text-model-path ".model-cache\BAAI--bge-m3" ^
  --visual-model-path ".model-cache\colsmol-500m\adapter" ^
  --output-dir "data\processed\rapport_activite_2024\retrieval\extended_baseline" ^
  --candidate-limit 10 ^
  --top-k 5 ^
  --rrf-k 60 ^
  --adaptive-routing
