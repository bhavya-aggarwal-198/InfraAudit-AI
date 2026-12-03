"""Run local benchmark and lightweight Ollama model smoke tests."""

import json
from pathlib import Path
import sys

BACKEND_DIR = Path(__file__).resolve().parents[1] / "backend"
sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import get_settings
from app.evaluation.benchmark import run_benchmark_suite
from app.services.llm.ollama_client import generate_structured_json_sync


def run_model_smoke_tests(base_url: str) -> list[dict]:
    models = ["qwen2.5:3b", "gemma3:4b", "qwen2.5:7b"]
    results = []
    for model in models:
        parsed, latency, err = generate_structured_json_sync(
            base_url=base_url,
            model=model,
            system_prompt="Return a short JSON object with key 'status' set to 'ok'.",
            user_prompt='Confirm readiness with {"status": "ok"}.',
            timeout=60.0,
            num_ctx=1024,
        )
        results.append(
            {
                "model": model,
                "success": parsed is not None and err is None,
                "latency_seconds": round(latency, 3),
                "parsed": parsed,
                "error": err,
            }
        )
    return results


if __name__ == "__main__":
    settings = get_settings()
    bench = run_benchmark_suite()
    smoke = run_model_smoke_tests(settings.OLLAMA_BASE_URL)
    payload = {"benchmark": bench, "model_smoke_tests": smoke}
    print(json.dumps(payload, indent=2))
