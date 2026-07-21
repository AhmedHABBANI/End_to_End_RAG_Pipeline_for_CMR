@echo off
setlocal
cd /d "%~dp0\.."

docker compose up -d qdrant
docker rm -f cmr-llama-chat >nul 2>nul
docker run --rm -d --name cmr-llama-chat ^
  -p 127.0.0.1:8080:8080 ^
  -v cmr-llama-models:/models:ro ^
  ghcr.io/ggml-org/llama.cpp:server ^
  -m /models/Qwen3-1.7B-Q8_0.gguf ^
  --host 0.0.0.0 --port 8080 -c 4096 -t 8 -tb 8 --jinja
if errorlevel 1 exit /b 1

powershell -NoProfile -Command "$limit=(Get-Date).AddSeconds(45); do { try { Invoke-RestMethod http://127.0.0.1:8080/health | Out-Null; exit 0 } catch { Start-Sleep -Seconds 1 } } while ((Get-Date) -lt $limit); exit 1"
if errorlevel 1 (
  docker stop cmr-llama-chat >nul
  exit /b 1
)

call ".venv-embeddings\Scripts\activate.bat"
python -m apps.user_api.server --host 127.0.0.1 --port 8091
set chat_exit=%errorlevel%
docker stop cmr-llama-chat >nul
exit /b %chat_exit%
