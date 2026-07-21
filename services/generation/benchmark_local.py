from __future__ import annotations

import argparse
import http.client
import json
import re
import statistics
import time
import unicodedata
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

from services.embeddings.benchmark_common import read_jsonl, write_jsonl


SYSTEM_PROMPT = """Tu es l'assistant documentaire de la CMR.
Réponds uniquement à partir des preuves fournies.
N'invente aucun nom, chiffre, unité ou page.
Réponds brièvement en français.
Retourne exclusivement un objet JSON avec:
- answer: réponse factuelle;
- citation_pages: liste de numéros de pages.
Chaque page citée doit correspondre à une preuve fournie.
N'ajoute aucun autre champ."""


def normalize(text: str) -> str:
    decomposed = unicodedata.normalize("NFKD", text.casefold())
    normalized = "".join(
        character for character in decomposed
        if not unicodedata.combining(character)
    )
    normalized = re.sub(r"\s+", " ", normalized)
    return re.sub(r"\s+([%.,])", r"\1", normalized).strip()


def build_user_prompt(case: dict[str, Any]) -> str:
    evidence = "\n\n".join(
        f"[Preuve {index} — page {item['page']} — {item['section']}]\n{item['text']}"
        for index, item in enumerate(case["evidence"], start=1)
    )
    return f"/no_think\nQuestion: {case['question']}\n\nPreuves:\n{evidence}"


def stream_completion(
    host: str,
    port: int,
    payload: dict[str, Any],
    timeout: float,
) -> tuple[str, float, float]:
    connection = http.client.HTTPConnection(host, port, timeout=timeout)
    started = time.perf_counter()
    connection.request(
        "POST",
        "/v1/chat/completions",
        body=json.dumps(payload, ensure_ascii=False).encode("utf-8"),
        headers={"Content-Type": "application/json"},
    )
    response = connection.getresponse()
    if response.status != 200:
        raise RuntimeError(f"Serveur LLM HTTP {response.status}: {response.read()!r}")
    first_token_at = None
    fragments = []
    while True:
        line = response.readline()
        if not line:
            break
        decoded = line.decode("utf-8").strip()
        if not decoded.startswith("data: "):
            continue
        data = decoded[6:]
        if data == "[DONE]":
            break
        item = json.loads(data)
        if "error" in item:
            raise RuntimeError(f"Erreur SSE du serveur LLM: {item['error']}")
        content = item["choices"][0].get("delta", {}).get("content", "")
        if content:
            if first_token_at is None:
                first_token_at = time.perf_counter()
            fragments.append(content)
    finished = time.perf_counter()
    connection.close()
    return (
        "".join(fragments),
        (first_token_at or finished) - started,
        finished - started,
    )


def parse_json_object(text: str) -> dict[str, Any] | None:
    cleaned = re.sub(r"^```(?:json)?\s*|\s*```$", "", text.strip())
    try:
        value = json.loads(cleaned)
    except json.JSONDecodeError:
        return None
    return value if isinstance(value, dict) else None


def validate_output(case: dict[str, Any], output: dict[str, Any] | None) -> dict[str, bool]:
    if output is None:
        return {"valid_json": False, "facts_present": False, "citations_valid": False}
    answer = normalize(str(output.get("answer", "")))
    facts_present = all(normalize(fact) in answer for fact in case["required_facts"])
    citations = output.get("citation_pages", [])
    cited_pages = {
        int(page) for page in citations if str(page).isdigit()
    }
    citations_valid = cited_pages == set(case["expected_pages"])
    return {
        "valid_json": True,
        "facts_present": facts_present,
        "citations_valid": citations_valid,
    }


def run(args: argparse.Namespace) -> dict[str, Any]:
    cases = read_jsonl(args.cases)
    payload_base = {
        "model": args.model,
        "temperature": 0.0,
        "max_tokens": args.max_tokens,
        "stream": True,
        "chat_template_kwargs": {"enable_thinking": False},
        "messages": [{"role": "system", "content": SYSTEM_PROMPT}],
    }
    # Requête d'échauffement exclue des métriques.
    stream_completion(
        args.host,
        args.port,
        {**payload_base, "max_tokens": 8, "messages": [
            {"role": "system", "content": "Réponds uniquement OK."},
            {"role": "user", "content": "/no_think\nRéponds OK."},
        ]},
        args.timeout,
    )
    records = []
    for repetition in range(1, args.repetitions + 1):
        for case in cases:
            raw, first_token, total = stream_completion(
                args.host,
                args.port,
                {**payload_base, "messages": [
                    {"role": "system", "content": SYSTEM_PROMPT},
                    {"role": "user", "content": build_user_prompt(case)},
                ]},
                args.timeout,
            )
            parsed = parse_json_object(raw)
            validation = validate_output(case, parsed)
            records.append({
                "case_id": case["case_id"],
                "repetition": repetition,
                "first_token_seconds": round(first_token, 4),
                "total_seconds": round(total, 4),
                "raw_output": raw,
                "parsed_output": parsed,
                **validation,
            })
            print(
                f"{args.model}: {case['case_id']} répétition {repetition} "
                f"TTFT={first_token:.2f}s total={total:.2f}s",
                flush=True,
            )
    count = len(records)
    report = {
        "schema_version": "1.0.0",
        "created_at": datetime.now(timezone.utc).isoformat(),
        "model": args.model,
        "cases": len(cases),
        "repetitions": args.repetitions,
        "requests": count,
        "max_tokens": args.max_tokens,
        "latency_seconds": {
            "first_token_median": round(statistics.median(
                item["first_token_seconds"] for item in records
            ), 4),
            "first_token_p95": round(sorted(
                item["first_token_seconds"] for item in records
            )[max(0, int(count * 0.95) - 1)], 4),
            "total_median": round(statistics.median(
                item["total_seconds"] for item in records
            ), 4),
            "total_p95": round(sorted(
                item["total_seconds"] for item in records
            )[max(0, int(count * 0.95) - 1)], 4),
        },
        "quality": {
            field: round(sum(bool(item[field]) for item in records) / count, 4)
            for field in ("valid_json", "facts_present", "citations_valid")
        },
        "status": "validated",
    }
    args.output_dir.mkdir(parents=True, exist_ok=True)
    write_jsonl(records, args.output_dir / "generations.jsonl")
    (args.output_dir / "report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8"
    )
    return report


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Benchmark d'un serveur LLM local.")
    parser.add_argument("--cases", type=Path, required=True)
    parser.add_argument("--output-dir", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=8080)
    parser.add_argument("--repetitions", type=int, default=2)
    parser.add_argument("--max-tokens", type=int, default=180)
    parser.add_argument("--timeout", type=float, default=120.0)
    return parser.parse_args()


if __name__ == "__main__":
    print(json.dumps(run(parse_args()), ensure_ascii=False, indent=2))
