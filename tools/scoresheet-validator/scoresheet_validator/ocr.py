"""Vision OCR extraction for handwritten chess scoresheets.

Supports:
  - Google Gemini REST API (`GEMINI_API_KEY`)
  - OpenRouter (`OPENROUTER_API_KEY`)
  - Local `agy` CLI (`--provider agy`) if installed
  - Pre-extracted JSON file (`--ocr-json`) for zero-cost / custom OCR workflows
"""

from __future__ import annotations

import base64
import json
import mimetypes
import os
import pathlib
import re
import shutil
import subprocess
import urllib.request


OCR_PROMPT = """You are reading a handwritten chess scoresheet photo.
Transcribe EVERY handwritten move EXACTLY as written — do NOT invent or force legal moves if a move looks strange; instead provide alternative visual readings in `alts` when a letter/digit is ambiguous (e.g. N vs K, b vs d, c vs e, 1 vs 7, 4 vs 9).

Return ONLY valid JSON matching this exact schema (no markdown fences):
{
  "headers": {
    "event": "",
    "date": "",
    "round": "",
    "white": "",
    "black": "",
    "result": ""
  },
  "rows": [
    {
      "move_number": 1,
      "white": "e4",
      "white_alts": [],
      "black": "c5",
      "black_alts": []
    }
  ]
}

Rules:
- Preserve exact row numbers as printed on the sheet.
- If a cell is blank (game ended), use "" for that side.
- If a move has a smudge or cross-out, put your best reading in white/black and 1-3 visual alternatives in *_alts.
- Include castling as O-O or O-O-O (or 0-0 / 0-0-0 if written that way).
- Do not skip any filled rows."""

DEFAULT_GEMINI_MODEL = os.environ.get("SCORESHEET_GEMINI_MODEL", "gemini-2.5-flash")
DEFAULT_OPENROUTER_MODEL = os.environ.get("SCORESHEET_OPENROUTER_MODEL", "google/gemini-2.5-flash")


def _load_env_key(key_name: str) -> str | None:
    if os.environ.get(key_name):
        return os.environ[key_name].strip()
    cfg = pathlib.Path(
        os.environ.get("CHESS_WORKBENCH_CONFIG", "~/.config/chess-workbench/config.env")
    ).expanduser()
    if cfg.exists():
        m = re.search(rf"^{re.escape(key_name)}=(.+)$", cfg.read_text(encoding="utf-8"), re.M)
        if m:
            return m.group(1).strip().strip('"').strip("'")
    return None


def _extract_json_block(text: str) -> dict:
    text = text.strip()
    m = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, re.S)
    if m:
        text = m.group(1)
    else:
        start = text.find("{")
        end = text.rfind("}")
        if start != -1 and end != -1:
            text = text[start : end + 1]
    return json.loads(text)


def ocr_via_openrouter(image_path: pathlib.Path, model: str = DEFAULT_OPENROUTER_MODEL) -> dict:
    api_key = _load_env_key("OPENROUTER_API_KEY")
    if not api_key:
        raise RuntimeError(
            "OPENROUTER_API_KEY not found in environment or ~/.config/chess-workbench/config.env"
        )

    mime, _ = mimetypes.guess_type(str(image_path))
    mime = mime or "image/jpeg"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")

    payload = {
        "model": model,
        "temperature": 0.0,
        "messages": [
            {
                "role": "user",
                "content": [
                    {"type": "text", "text": OCR_PROMPT},
                    {"type": "image_url", "image_url": {"url": f"data:{mime};base64,{b64}"}},
                ],
            }
        ],
    }
    req = urllib.request.Request(
        "https://openrouter.ai/api/v1/chat/completions",
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
            "HTTP-Referer": "https://github.com/aacero/chess-workbench",
            "X-Title": "scoresheet-validator",
        },
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    content = data["choices"][0]["message"]["content"]
    return _extract_json_block(content)


def ocr_via_gemini(image_path: pathlib.Path, model: str = DEFAULT_GEMINI_MODEL) -> dict:
    api_key = _load_env_key("GEMINI_API_KEY")
    if not api_key:
        raise RuntimeError(
            "GEMINI_API_KEY not found in environment or ~/.config/chess-workbench/config.env"
        )

    mime, _ = mimetypes.guess_type(str(image_path))
    mime = mime or "image/jpeg"
    b64 = base64.b64encode(image_path.read_bytes()).decode("ascii")

    payload = {
        "contents": [
            {
                "parts": [
                    {"text": OCR_PROMPT},
                    {"inline_data": {"mime_type": mime, "data": b64}},
                ]
            }
        ],
        "generationConfig": {"temperature": 0.0, "responseMimeType": "application/json"},
    }
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    req = urllib.request.Request(
        url,
        data=json.dumps(payload).encode("utf-8"),
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    with urllib.request.urlopen(req, timeout=90) as resp:
        data = json.loads(resp.read().decode("utf-8"))
    text = data["candidates"][0]["content"]["parts"][0]["text"]
    return _extract_json_block(text)


def ocr_via_agy(image_path: pathlib.Path, model: str | None = None) -> dict:
    agy_bin = shutil.which("agy") or os.path.expanduser("~/.local/bin/agy")
    if not agy_bin or not os.path.exists(agy_bin):
        raise RuntimeError("agy CLI not found on PATH or ~/.local/bin/agy")

    abs_img = str(image_path.resolve())
    prompt = (
        f"Read the scoresheet image file at {abs_img} using your file-reading tool.\n\n"
        f"{OCR_PROMPT}"
    )
    cmd = [
        agy_bin,
        "--dangerously-skip-permissions",
        "--disable-slash-commands",
        "--effort",
        "low",
    ]
    if model:
        cmd.extend(["--model", model])
    cmd.extend(["--print", prompt])
    res = subprocess.run(cmd, capture_output=True, text=True, timeout=180)
    if res.returncode != 0:
        raise RuntimeError(f"agy OCR failed (rc={res.returncode}): {res.stderr.strip()[:400]}")
    return _extract_json_block(res.stdout)


def extract_scoresheet(
    image_path: pathlib.Path | None = None,
    ocr_json_path: pathlib.Path | None = None,
    provider: str = "auto",
    model: str | None = None,
) -> dict:
    if ocr_json_path is not None:
        return json.loads(ocr_json_path.read_text(encoding="utf-8"))
    if image_path is None:
        raise ValueError("Provide either image_path or ocr_json_path")

    if provider == "auto":
        if shutil.which("agy") or os.path.exists(os.path.expanduser("~/.local/bin/agy")):
            provider = "agy"
        elif _load_env_key("GEMINI_API_KEY"):
            provider = "gemini"
        elif _load_env_key("OPENROUTER_API_KEY"):
            provider = "openrouter"
        else:
            raise RuntimeError(
                "No agy CLI, GEMINI_API_KEY, or OPENROUTER_API_KEY available; pass --ocr-json instead."
            )

    if provider == "agy":
        return ocr_via_agy(image_path, model=model)
    if provider == "gemini":
        return ocr_via_gemini(image_path, model=model or DEFAULT_GEMINI_MODEL)
    if provider == "openrouter":
        return ocr_via_openrouter(image_path, model=model or DEFAULT_OPENROUTER_MODEL)
    raise ValueError(f"Unknown OCR provider: {provider}")


def ocr_to_plies(ocr_data: dict) -> list[dict]:
    """Flatten structured scoresheet rows into an ordered ply list."""
    plies = []
    for row in ocr_data.get("rows", []):
        mnum = row.get("move_number")
        w = (row.get("white") or "").strip()
        b = (row.get("black") or "").strip()
        if w:
            plies.append(
                {
                    "move_number": mnum,
                    "color": "white",
                    "raw": w,
                    "alts": [a.strip() for a in (row.get("white_alts") or []) if str(a).strip()],
                }
            )
        if b:
            plies.append(
                {
                    "move_number": mnum,
                    "color": "black",
                    "raw": b,
                    "alts": [a.strip() for a in (row.get("black_alts") or []) if str(a).strip()],
                }
            )
    return plies
