import math
import re
import unicodedata
from collections import Counter

_LETTERS = re.compile(r"[A-Za-z\s]")
_DIGITS = re.compile(r"[0-9]")
_OTHER_ASCII = re.compile(r"[!-/:-@\[-`{-~]")


def estimate_tokens(text: str) -> int:
    """Deliberately high, so a limit is never passed before the provider reports the real count."""
    letters = len(_LETTERS.findall(text))
    digits = len(_DIGITS.findall(text))
    symbols = len(_OTHER_ASCII.findall(text))
    other = len(text) - letters - digits - symbols
    return math.ceil(letters / 3.5 + digits + symbols * 0.7 + other)


def truncate_to_tokens(text: str, limit: int) -> str:
    total = estimate_tokens(text)
    if total <= limit:
        return text
    cut = text[: max(0, int(len(text) * limit / total))]
    while cut and estimate_tokens(cut) > limit:
        cut = cut[: int(len(cut) * 0.95)]
    return cut


def split_passages(text: str, size: int = 1200) -> list[str]:
    passages: list[str] = []
    current = ""
    for paragraph in re.split(r"\n+", text):
        pieces = [paragraph] if len(paragraph) <= size else re.split(r"(?<=[.!?।。])\s+", paragraph)
        for piece in pieces:
            while len(piece) > size:
                if current:
                    passages.append(current)
                    current = ""
                passages.append(piece[:size])
                piece = piece[size:]
            if current and len(current) + len(piece) + 1 > size:
                passages.append(current)
                current = ""
            current = f"{current}\n{piece}" if current else piece
    if current.strip():
        passages.append(current)
    return passages


_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u9fff\uac00-\ud7af]+")


def _terms(text: str) -> list[str]:
    text = text.lower()
    terms = [w for w in re.findall(r"\w+", _CJK.sub(" ", text)) if len(w) > 1]
    for run in _CJK.findall(text):
        terms += [run[i : i + 2] for i in range(max(1, len(run) - 1))]
    return terms


def _bm25(passages: list[str], query: str) -> list[float]:
    docs = [Counter(_terms(p)) for p in passages]
    lengths = [sum(d.values()) for d in docs]
    average = (sum(lengths) / len(docs)) or 1
    scores = [0.0] * len(docs)
    for term in set(_terms(query)):
        found = sum(term in d for d in docs)
        if not found:
            continue
        idf = math.log(1 + (len(docs) - found + 0.5) / (found + 0.5))
        for i, doc in enumerate(docs):
            tf = doc[term]
            scores[i] += idf * tf * 2.5 / (tf + 1.5 * (0.25 + 0.75 * lengths[i] / average))
    return scores


def select_passages(text: str, query: str | None, token_budget: int) -> str:
    passages = split_passages(text)
    if not passages:
        return ""
    count = len(passages)
    even = sorted(range(count), key=lambda i: int(f"{i:020b}"[::-1], 2))
    if query:
        scores = _bm25(passages, query)
        ranked = sorted((i for i in range(count) if scores[i] > 0), key=lambda i: -scores[i])
        order = [0, *ranked, *even]
    else:
        order = [0, *even]
    chosen: set[int] = set()
    left = token_budget
    for i in order:
        cost = estimate_tokens(passages[i]) + 4
        if i not in chosen and cost <= left:
            chosen.add(i)
            left -= cost
    if not chosen:
        return truncate_to_tokens(passages[0], token_budget)
    parts: list[str] = []
    previous = -1
    for i in sorted(chosen):
        if i != previous + 1:
            parts.append("[...]")
        parts.append(passages[i])
        previous = i
    return "\n".join(parts)


_SAME = str.maketrans({"\u2018": "'", "\u2019": "'", "\u201c": '"', "\u201d": '"',
                       "\u2013": "-", "\u2014": "-", "\u00ad": None, "\u200b": None})  # fmt: skip


def normalize(text: str) -> str:
    text = unicodedata.normalize("NFKC", text).translate(_SAME)
    return re.sub(r"\s+", " ", text).strip().casefold()
