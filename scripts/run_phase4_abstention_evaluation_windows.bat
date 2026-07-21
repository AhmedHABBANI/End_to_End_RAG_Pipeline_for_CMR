@echo off
setlocal
cd /d "%~dp0\.."

call ".venv-embeddings\Scripts\activate.bat"
python -m services.retrieval.evaluate_abstention ^
  --hybrid-rankings "data\processed\rapport_activite_2024\retrieval\extended_baseline\hybrid_rankings.jsonl" ^
  --text-rankings "data\processed\rapport_activite_2024\retrieval\extended_baseline\text_rankings.jsonl" ^
  --evidence "data\processed\rapport_activite_2024\normalized\chunks.jsonl" ^
  --evidence "data\processed\rapport_activite_2024\enrichment\enriched_chunks.jsonl" ^
  --output-dir "data\processed\rapport_activite_2024\retrieval\abstention"
