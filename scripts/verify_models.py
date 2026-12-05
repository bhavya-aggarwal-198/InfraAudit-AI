"""Run real Ollama text smoke checks for registered V5 models."""

import json
import sys

import httpx

BASE = "http://127.0.0.1:11434"
MODELS = [
    "qwen2.5:3b",
    "qwen2.5:7b",
    "qwen3.5:9b",
    "gemma3:4b",
    "qwen2.5vl:3b",
    "granite3.2-vision:2b",
]

results = []
for model in MODELS:
    try:
        response = httpx.post(
            f"{BASE}/api/chat",
            json={
                "model": model,
                "stream": False,
                "format": "json",
                "keep_alive": 300,
                "options": {"num_ctx": 2048, "num_predict": 64, "temperature": 0},
                "messages": [
                    {"role": "system", "content": "Return only valid JSON."},
                    {"role": "user", "content": '{"answer":"ok"}'},
                ],
            },
            timeout=90,
        )
        results.append({"model": model, "http": response.status_code, "ok": response.status_code == 200})
    except Exception as exc:
        results.append({"model": model, "ok": False, "error": type(exc).__name__})

print(json.dumps(results, indent=2))
sys.exit(0 if all(result["ok"] for result in results) else 1)
