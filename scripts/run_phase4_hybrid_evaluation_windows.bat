@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.retrieval.evaluate_hybrid ^
  --text-queries "benchmarks\phase3\text_queries.jsonl" ^
  --visual-queries "benchmarks\phase3\visual_queries.jsonl" ^
  --text-model-path ".model-cache\BAAI--bge-m3" ^
  --visual-model-path ".model-cache\colsmol-500m\adapter" ^
  --output-dir "data\processed\rapport_activite_2024\retrieval\hybrid_baseline" ^
  --candidate-limit 10 ^
  --top-k 5 ^
  --rrf-k 60 ^
  --adaptive-routing
