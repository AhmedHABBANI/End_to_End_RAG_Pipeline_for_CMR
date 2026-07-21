@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.indexing.index_text ^
  --chunks "data\processed\rapport_activite_2024\normalized\chunks.jsonl" ^
  --manifest "data\processed\rapport_activite_2024\benchmarks\bge_m3\manifest.jsonl" ^
  --vectors "data\processed\rapport_activite_2024\benchmarks\bge_m3\document_vectors.npy" ^
  --report "data\processed\rapport_activite_2024\indexes\text_index_report.json" ^
  --report-year 2024 ^
  --batch-size 16
