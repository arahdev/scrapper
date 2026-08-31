from __future__ import annotations

import re
import unicodedata
from collections import Counter
from typing import Iterable

COMMENT_WORD_CLOUD_LIMIT = 50
MIN_WORD_LENGTH = 3

COMMENT_WORD_STOPWORDS = frozenset(
    {
        "ada",
        "adalah",
        "aja",
        "akan",
        "aku",
        "amat",
        "apa",
        "atau",
        "bagi",
        "bagus",
        "banyak",
        "banget",
        "bgt",
        "bisa",
        "buat",
        "dalam",
        "dan",
        "dari",
        "deh",
        "dengan",
        "di",
        "dia",
        "dong",
        "dulu",
        "emang",
        "gak",
        "ga",
        "harus",
        "ini",
        "info",
        "itu",
        "jadi",
        "jangan",
        "juga",
        "kah",
        "kalian",
        "kalo",
        "kalau",
        "kami",
        "kan",
        "karena",
        "kata",
        "ke",
        "kita",
        "kok",
        "lagi",
        "lah",
        "lebih",
        "maka",
        "masih",
        "mau",
        "melalui",
        "memang",
        "mereka",
        "min",
        "ngga",
        "nih",
        "nggak",
        "nya",
        "oleh",
        "orang",
        "paling",
        "pada",
        "pun",
        "saja",
        "sama",
        "sangat",
        "saya",
        "sebagai",
        "sebuah",
        "sedang",
        "semua",
        "seperti",
        "sih",
        "sdh",
        "sudah",
        "supaya",
        "tapi",
        "telah",
        "tidak",
        "untuk",
        "ya",
        "yaa",
        "yang",
        "yg",
        "the",
        "to",
        "you",
    }
)


def build_comment_word_cloud(texts: Iterable[str | None], *, limit: int = COMMENT_WORD_CLOUD_LIMIT) -> list[dict[str, int]]:
    counts: Counter[str] = Counter()
    for text in texts:
        counts.update(_tokenize_comment_text(text or ""))

    return [
        {"word": word, "count": count}
        for word, count in sorted(counts.items(), key=lambda item: (-item[1], item[0]))[:limit]
    ]


def _tokenize_comment_text(text: str) -> list[str]:
    cleaned = re.sub(r"https?://\S+|www\.\S+", " ", text.lower())
    cleaned = re.sub(r"@[\w.-]+", " ", cleaned)
    cleaned = cleaned.replace("#", "")
    cleaned = "".join(_normalize_word_cloud_character(character) for character in cleaned)
    return [
        token
        for token in cleaned.split()
        if len(token) >= MIN_WORD_LENGTH
        and not token.isdigit()
        and token not in COMMENT_WORD_STOPWORDS
    ]


def _normalize_word_cloud_character(character: str) -> str:
    category = unicodedata.category(character)
    if category[0] in {"L", "N"}:
        return character
    return " "
