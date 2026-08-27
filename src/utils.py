from __future__ import annotations

import html
import logging
import re
import unicodedata
from pathlib import Path


LOG_DIR = Path(__file__).resolve().parent.parent / "logs"
LOG_DIR.mkdir(exist_ok=True)


def get_logger(name: str) -> logging.Logger:
    logger = logging.getLogger(name)
    if not logger.handlers:
        handler = logging.FileHandler(LOG_DIR / "aqarflow.log", encoding="utf-8")
        handler.setFormatter(
            logging.Formatter("%(asctime)s | %(levelname)s | %(name)s | %(message)s")
        )
        logger.addHandler(handler)
        logger.setLevel(logging.INFO)
    return logger


def normalize_text(value: str) -> str:
    text = unicodedata.normalize("NFKD", str(value)).lower().strip()
    text = re.sub(r"[ًٌٍَُِّْـ]", "", text)
    text = text.translate(str.maketrans("أإآةى", "اااهى"))
    text = re.sub(r"[^\w\u0600-\u06ff]+", " ", text)
    return " ".join(text.split())


def format_egp(value: float | int | None) -> str:
    if value is None:
        return "—"
    return f"{value:,.0f} EGP"


def safe_html(value: object) -> str:
    return html.escape(str(value), quote=True)


def compact_phone(value: str) -> str:
    return re.sub(r"[^\d+]", "", value)

