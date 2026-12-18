"""Built-in Offline Image OCR & Visual Document Topic Extractor (Windows Native OCR + Fallback)."""

import base64
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
from typing import Any, Dict, List


_PS_OCR_SCRIPT = Path(__file__).resolve().with_name("win_ocr.ps1")

_MIME_TO_EXT = {
    "image/png": ".png",
    "image/jpeg": ".jpg",
    "image/jpg": ".jpg",
    "image/webp": ".webp",
    "image/bmp": ".bmp",
    "image/gif": ".gif",
    "image/tiff": ".tif",
}

_BOILERPLATE_TOKENS = {
    "srn", "university", "examination", "semester", "duration", "mins", "max",
    "marks", "co", "po", "pso", "bl", "section", "answer", "any", "two", "all",
    "questions", "question", "course", "code", "or", "page", "pg", "date", "time",
    "total", "no", "roll", "name", "dept", "school",
}

_GENERIC_IMAGE_PROMPT_RE = re.compile(
    r"^(analyze attached image.*|analyze this image.*|explain this.*|what is this.*|solve this.*|read this.*|describe this.*|answer this.*)$",
    flags=re.I,
)


def is_generic_image_prompt(query: str) -> bool:
    cleaned = (query or "").strip()
    if not cleaned:
        return True
    return bool(_GENERIC_IMAGE_PROMPT_RE.match(cleaned))


def extract_ocr_from_bytes(raw_bytes: bytes, ext: str = ".jpg") -> Dict[str, Any]:
    """Run local Windows OCR on raw image bytes without needing external cloud keys."""
    if not raw_bytes or sys.platform != "win32" or not _PS_OCR_SCRIPT.exists():
        return {"text": "", "lines": [], "engine": "none"}

    tmp_path = ""
    try:
        with tempfile.NamedTemporaryFile(delete=False, suffix=ext) as tmp:
            tmp.write(raw_bytes)
            tmp_path = tmp.name

        proc = subprocess.run(
            [
                "powershell",
                "-NoProfile",
                "-ExecutionPolicy",
                "Bypass",
                "-File",
                str(_PS_OCR_SCRIPT),
                "-ImagePath",
                tmp_path,
            ],
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=14,
        )
        if proc.returncode != 0:
            return {"text": "", "lines": [], "engine": "windows-ocr-error"}

        raw_lines = [line.strip() for line in proc.stdout.splitlines()]
        lines = [line for line in raw_lines if line and not re.fullmatch(r"[\d\W_]{1,4}", line)]
        return {
            "text": "\n".join(lines),
            "lines": lines,
            "engine": "windows-ocr",
        }
    except Exception:
        return {"text": "", "lines": [], "engine": "windows-ocr-error"}
    finally:
        if tmp_path and os.path.exists(tmp_path):
            try:
                os.remove(tmp_path)
            except OSError:
                pass


def extract_ocr_from_data_url(image_data_url: str) -> Dict[str, Any]:
    """Decode base64 data URL and run local OCR."""
    if not image_data_url:
        return {"text": "", "lines": [], "engine": "none"}

    mime = "image/jpeg"
    b64_payload = image_data_url
    if image_data_url.startswith("data:") and "," in image_data_url:
        header, b64_payload = image_data_url.split(",", 1)
        if ";" in header:
            mime = header[5:].split(";", 1)[0].lower()

    try:
        raw = base64.b64decode(b64_payload)
    except Exception:
        return {"text": "", "lines": [], "engine": "decode-error"}

    ext = _MIME_TO_EXT.get(mime, ".jpg")
    return extract_ocr_from_bytes(raw, ext=ext)


def _clean_ocr_line(line: str) -> str:
    s = re.sub(r"\s+", " ", line).strip()
    # Fix common minor OCR noise cleanly
    s = s.replace("\ufffd", " ")
    return s.strip()


def extract_image_analysis_plan(ocr_lines: List[str], user_query: str = "") -> Dict[str, Any]:
    """Extract main subject, questions/items, and focused web search queries from OCR lines."""
    cleaned_lines = [_clean_ocr_line(l) for l in ocr_lines if len(_clean_ocr_line(l)) >= 3]
    if not cleaned_lines:
        return {
            "title_hint": "",
            "questions": [],
            "search_queries": [],
            "combined_topic": "",
        }

    title_hint = ""
    questions: List[str] = []
    topic_candidates: List[str] = []

    question_starters = (
        "explain ", "compare ", "what is ", "define ", "write ", "list ",
        "elaborate ", "discuss ", "describe ", "state ", "calculate ", "find ",
        "a)", "b)", "c)", "d)", "i.", "ii.", "iii.",
    )

    # Merge wrapped lines cleanly when extracting question/topic items
    merged_items: List[str] = []
    for line in cleaned_lines:
        lower = line.lower()
        m_title = re.match(r"^(?:course title|subject|title|topic)\s*[:\-]\s*(.+)$", line, flags=re.I)
        if m_title and not title_hint:
            title_hint = m_title.group(1).strip()
            topic_candidates.append(title_hint)
            continue

        if any(lower.startswith(st) for st in question_starters) or "?" in line:
            merged_items.append(line)
        elif merged_items and len(merged_items[-1]) < 95 and not re.match(r"^(section|or|marks|co|po|pso|bl|answer\s+all|answer\s+any)\b", lower):
            # Append short continuation line like "diagram." or "student details"
            merged_items[-1] = f"{merged_items[-1]} {line}".strip()
        elif len(line.split()) >= 3 and not any(tok in _BOILERPLATE_TOKENS for tok in lower.split()[:1]):
            topic_candidates.append(line)

    # Deduplicate questions while preserving order
    seen_q = set()
    for item in merged_items:
        norm = re.sub(r"[^a-z0-9]+", " ", item.lower()).strip()
        if len(norm) >= 8 and norm not in seen_q:
            seen_q.add(norm)
            questions.append(item)

    # Build targeted search queries (max 3 crisp queries)
    search_queries: List[str] = []
    if not is_generic_image_prompt(user_query):
        search_queries.append(user_query.strip())

    if title_hint:
        search_queries.append(title_hint)

    for q in questions:
        # Strip leading question prefixes like "a) " or "Explain " to search the core topic cleanly
        core_q = re.sub(r"^(?:[a-d]\)|[ivx]+\.|explain|compare|what is|define|list the|elaborate the)\s+", "", q, flags=re.I).strip(" ?.:")
        words = [w for w in re.findall(r"[A-Za-z0-9']{2,}", core_q) if w.lower() not in _BOILERPLATE_TOKENS]
        if len(words) >= 2:
            candidate_q = " ".join(words[:6])
            if candidate_q.lower() not in {sq.lower() for sq in search_queries}:
                search_queries.append(candidate_q)
        if len(search_queries) >= 3:
            break

    if not search_queries:
        # Fallback to top meaningful tokens across all OCR lines
        all_words = [
            w
            for line in cleaned_lines[:15]
            for w in re.findall(r"[A-Za-z0-9]{2,}", line)
            if w.lower() not in _BOILERPLATE_TOKENS
        ]
        if all_words:
            search_queries.append(" ".join(dict.fromkeys(all_words))[:80])

    combined_topic = " ".join(search_queries[:2]).strip() or title_hint or " ".join(cleaned_lines[:4])
    return {
        "title_hint": title_hint,
        "questions": questions[:12],
        "search_queries": search_queries[:3],
        "combined_topic": combined_topic,
    }
