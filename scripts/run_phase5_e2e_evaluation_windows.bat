@echo off
setlocal
cd /d "%~dp0\.."

docker rm -f cmr-llama-rag >nul 2>nul
docker run --rm -d --name cmr-llama-rag ^
  -p 127.0.0.1:8080:8080 ^
  -v cmr-llama-models:/models:ro ^
  ghcr.io/ggml-org/llama.cpp:server ^
  -m /models/Qwen3-1.7B-Q8_0.gguf ^
  --host 0.0.0.0 --port 8080 -c 4096 -t 8 -tb 8 --jinja
if errorlevel 1 exit /b 1

powershell -NoProfile -Command "Start-Sleep -Seconds 8"
call ".venv-embeddings\Scripts\activate.bat"
python -m services.generation.evaluate_rag_pipeline ^
  --cases "benchmarks\phase5\e2e_cases.jsonl" ^
  --output-dir "data\processed\rapport_activite_2024\generation\e2e"
set evaluation_exit=%errorlevel%

docker stop cmr-llama-rag >nul
exit /b %evaluation_exit%
