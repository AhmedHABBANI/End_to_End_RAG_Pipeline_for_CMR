@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.embeddings.embed_enrichments ^
  --chunks "data\processed\rapport_activite_2024\enrichment\enriched_chunks.jsonl" ^
  --model-path ".model-cache\BAAI--bge-m3" ^
  --output-dir "data\processed\rapport_activite_2024\enrichment\embeddings"
if errorlevel 1 exit /b 1

python -m services.indexing.index_text ^
  --chunks "data\processed\rapport_activite_2024\enrichment\enriched_chunks.jsonl" ^
  --manifest "data\processed\rapport_activite_2024\enrichment\embeddings\manifest.jsonl" ^
  --vectors "data\processed\rapport_activite_2024\enrichment\embeddings\document_vectors.npy" ^
  --report "data\processed\rapport_activite_2024\enrichment\index_report.json" ^
  --collection "cmr_text_enriched_bge_m3" ^
  --report-year 2024
