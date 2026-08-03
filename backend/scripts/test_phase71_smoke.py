from __future__ import annotations

import json
import urllib.request


def request(path: str, payload: dict | None = None) -> dict:
    data = None
    headers = {}
    if payload is not None:
        data = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        headers["Content-Type"] = "application/json; charset=utf-8"
    req = urllib.request.Request(f"http://127.0.0.1:8000{path}", data=data, headers=headers)
    with urllib.request.urlopen(req, timeout=120) as response:
        return json.loads(response.read().decode("utf-8"))


health = request("/health/ready")
assert health["status"] == "ready", health
assert health["version"] == "7.1.1", health

translation = request(
    "/tools/translate",
    {
        "text": "نماز با یاد خدا پیوند دارد [1].",
        "target_language": "en",
        "source_language": "fa",
    },
)
assert translation["translated_text"], translation
assert "[1]" in translation["translated_text"], translation
assert translation["model"] == "ollama/qwen3:4b-instruct", translation

exact = request(
    "/chat",
    {
        "message": "متن حدیث شماره ۱ صحیح بخاری را دقیق بیان کن.",
        "language": "fa",
        "use_cache": False,
        "answer_mode": "concise",
    },
)
assert exact["confidence"] == "high", exact
assert exact["sources"], exact
assert str(exact["sources"][0].get("hadith_number")) == "1", exact

print("BAYAN_7_1_1_SMOKE_OK")
print("translation_model=" + translation["model"])
