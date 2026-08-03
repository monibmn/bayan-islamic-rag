#!/usr/bin/env python3
from __future__ import annotations

import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BLOCKED_NAMES = {".env", "id_rsa", "id_ed25519"}
BLOCKED_SUFFIXES = {".backup", ".dump", ".sql", ".pem", ".p12", ".pyc", ".safetensors"}
PATTERNS = {
    "Google API key": re.compile(r"AIza[0-9A-Za-z_-]{30,}"),
    "GitHub token": re.compile(r"gh[pousr]_[0-9A-Za-z]{30,}"),
    "private key": re.compile(r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----"),
}
SKIP_DIRS = {".git", "node_modules", "dist", ".venv", "__pycache__"}
errors: list[str] = []
for path in ROOT.rglob("*"):
    if any(part in SKIP_DIRS for part in path.parts) or not path.is_file():
        continue
    if path.name in BLOCKED_NAMES or path.suffix.lower() in BLOCKED_SUFFIXES:
        errors.append(f"blocked file: {path.relative_to(ROOT)}")
        continue
    if path.stat().st_size > 20 * 1024 * 1024:
        errors.append(f"file over 20 MiB: {path.relative_to(ROOT)}")
        continue
    try:
        text = path.read_text("utf-8")
    except (UnicodeDecodeError, OSError):
        continue
    for label, pattern in PATTERNS.items():
        if pattern.search(text):
            errors.append(f"possible {label}: {path.relative_to(ROOT)}")
if errors:
    print("Public repository check FAILED:")
    print("\n".join(f"- {item}" for item in errors))
    sys.exit(1)
print("Public repository check passed: no blocked files or obvious secrets found.")
