from __future__ import annotations

import os
import re
import unicodedata
from collections import Counter
from typing import Any, Iterable

COMMENT_WORD_CLOUD_LIMIT = 50
COMMENT_WORD_CLOUD_SVG_LIMIT = 36
MIN_WORD_LENGTH = 3
WORD_CLOUD_SVG_WIDTH = 760
WORD_CLOUD_SVG_HEIGHT = 280
WORD_CLOUD_COLOR_PALETTE = ("#1d3f91", "#3157d5", "#0f9f6e", "#e09a24", "#0d9488", "#7c5ce6", "#e25555")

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


def build_comment_word_cloud_svg(
    frequencies: Iterable[dict[str, int]],
    *,
    wordcloud_cls: type[Any] | None = None,
) -> str | None:
    frequency_map = {
        str(item["word"]): int(item["count"])
        for item in list(frequencies)[:COMMENT_WORD_CLOUD_SVG_LIMIT]
        if item.get("word") and int(item.get("count") or 0) > 0
    }
    if not frequency_map:
        return None

    if wordcloud_cls is None:
        try:
            os.environ.setdefault("MPLCONFIGDIR", "/tmp/matplotlib")
            from wordcloud import WordCloud
        except ImportError as exc:  # pragma: no cover - exercised only when deployment dependency is missing.
            raise RuntimeError("Python package 'wordcloud' belum terpasang.") from exc

        wordcloud_cls = WordCloud

    palette = WORD_CLOUD_COLOR_PALETTE

    def color_func(
        word: str,
        font_size: int,
        position: tuple[int, int],
        orientation: int | None,
        font_path: str,
        random_state,
    ) -> str:
        del font_size, position, orientation, font_path, random_state
        return palette[sum(ord(character) for character in word) % len(palette)]

    cloud = wordcloud_cls(
        width=WORD_CLOUD_SVG_WIDTH,
        height=WORD_CLOUD_SVG_HEIGHT,
        background_color=None,
        mode="RGBA",
        max_words=COMMENT_WORD_CLOUD_SVG_LIMIT,
        min_font_size=14,
        max_font_size=54,
        prefer_horizontal=0.96,
        relative_scaling=0.35,
        margin=4,
        collocations=False,
        normalize_plurals=False,
        random_state=42,
        color_func=color_func,
    ).generate_from_frequencies(frequency_map)

    return cloud.to_svg(embed_font=False)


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
