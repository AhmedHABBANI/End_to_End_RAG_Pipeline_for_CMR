from __future__ import annotations

import argparse
import json
import time
from pathlib import Path

import requests
from huggingface_hub import get_token, hf_hub_url, snapshot_download


MEBIBYTE = 1024 * 1024


def download_range_file(
    repo_id: str,
    filename: str,
    destination: Path,
    chunk_size_mb: int = 256,
    retries: int = 4,
) -> dict[str, int | str]:
    token = get_token()
    if not token:
        raise RuntimeError("Aucun token Hugging Face actif.")
    url = hf_hub_url(repo_id, filename)
    headers = {"Authorization": f"Bearer {token}"}
    probe = requests.get(url, headers={**headers, "Range": "bytes=0-0"}, timeout=60)
    if probe.status_code != 206:
        raise RuntimeError(f"Le serveur ne supporte pas Range (HTTP {probe.status_code}).")
    content_range = probe.headers.get("Content-Range", "")
    total_size = int(content_range.rsplit("/", 1)[1])
    destination.parent.mkdir(parents=True, exist_ok=True)
    current_size = destination.stat().st_size if destination.exists() else 0
    if current_size > total_size:
        raise RuntimeError("Le fichier partiel est plus grand que le fichier distant.")

    chunk_size = chunk_size_mb * MEBIBYTE
    with destination.open("ab") as output:
        start = current_size
        while start < total_size:
            end = min(total_size - 1, start + chunk_size - 1)
            for attempt in range(1, retries + 1):
                try:
                    response = requests.get(
                        url,
                        headers={**headers, "Range": f"bytes={start}-{end}"},
                        stream=True,
                        timeout=(30, 120),
                    )
                    if response.status_code != 206:
                        raise RuntimeError(f"HTTP {response.status_code}")
                    received = 0
                    for block in response.iter_content(chunk_size=MEBIBYTE):
                        if block:
                            output.write(block)
                            received += len(block)
                    output.flush()
                    expected = end - start + 1
                    if received != expected:
                        raise RuntimeError(f"Tranche incomplète: {received}/{expected}")
                    start = end + 1
                    print(
                        json.dumps(
                            {
                                "file": filename,
                                "downloaded": start,
                                "total": total_size,
                                "progress": round(start / total_size, 4),
                            }
                        ),
                        flush=True,
                    )
                    break
                except Exception:
                    if attempt == retries:
                        raise
                    time.sleep(2**attempt)
    return {
        "repo_id": repo_id,
        "filename": filename,
        "destination": str(destination),
        "size_bytes": total_size,
    }


def prepare_bge_m3(output_dir: Path) -> dict[str, object]:
    repo_id = "BAAI/bge-m3"
    output_dir.mkdir(parents=True, exist_ok=True)
    snapshot_download(
        repo_id,
        local_dir=output_dir,
        allow_patterns=[
            "*.json",
            "*.model",
            "1_Pooling/*",
        ],
    )
    weight_result = download_range_file(
        repo_id,
        "pytorch_model.bin",
        output_dir / "pytorch_model.bin",
    )
    return {"model_dir": str(output_dir.resolve()), "weight": weight_result}


def download_small_snapshot(repo_id: str, output_dir: Path) -> None:
    snapshot_download(
        repo_id,
        local_dir=output_dir,
        ignore_patterns=["*.safetensors", "*.bin"],
    )


def prepare_colsmol(output_dir: Path) -> dict[str, object]:
    base_repo = "vidore/ColSmolVLM-Instruct-500M-base"
    adapter_repo = "vidore/colSmol-500M"
    base_dir = output_dir / "base"
    adapter_dir = output_dir / "adapter"
    download_small_snapshot(base_repo, base_dir)
    base_weight = download_range_file(
        base_repo, "model.safetensors", base_dir / "model.safetensors"
    )
    download_small_snapshot(adapter_repo, adapter_dir)
    adapter_weight = download_range_file(
        adapter_repo,
        "adapter_model.safetensors",
        adapter_dir / "adapter_model.safetensors",
    )
    adapter_config_path = adapter_dir / "adapter_config.json"
    adapter_config = json.loads(adapter_config_path.read_text(encoding="utf-8"))
    adapter_config["base_model_name_or_path"] = str(base_dir.resolve())
    adapter_config_path.write_text(
        json.dumps(adapter_config, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return {
        "model_dir": str(adapter_dir.resolve()),
        "base": base_weight,
        "adapter": adapter_weight,
    }


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Téléchargement segmenté de modèles HF.")
    parser.add_argument("--model", choices=["bge-m3", "colsmol"], required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    return parser.parse_args()


def main() -> None:
    args = parse_args()
    result = (
        prepare_bge_m3(args.output_dir)
        if args.model == "bge-m3"
        else prepare_colsmol(args.output_dir)
    )
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == "__main__":
    main()
