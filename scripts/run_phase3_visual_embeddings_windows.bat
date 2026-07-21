@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.embeddings.embed_visual_corpus ^
  --pages "data\processed\rapport_activite_2024\normalized\pages.jsonl" ^
  --normalized-dir "data\processed\rapport_activite_2024\normalized" ^
  --model-path ".model-cache\colsmol-500m\adapter" ^
  --output-dir "data\processed\rapport_activite_2024\embeddings\colsmol" ^
  --seed-dir "data\processed\rapport_activite_2024\benchmarks\colsmol_sample6\vectors"
