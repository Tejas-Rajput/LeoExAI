import re

from app.ai.text import normalize

OPEN, CLOSE = "[[", "]]"
MAX_QUOTE = 600
MIN_QUOTE = 8
_HELD = re.compile(r" *\[?$")
_LINK = re.compile(r"\s?\[\d+\]\(#cite-\d+\)")


def strip_citations(text: str) -> str:
    return _LINK.sub("", text)


class CitationFilter:
    def __init__(self, page_text: str) -> None:
        self._page = normalize(page_text)
        self._buffer = ""
        self._numbers: dict[str, int] = {}
        self.citations: list[dict] = []
        self.dropped = 0

    def feed(self, text: str) -> str:
        self._buffer += text
        out: list[str] = []
        while True:
            start = self._buffer.find(OPEN)
            if start < 0:
                held = _HELD.search(self._buffer)
                cut = held.start() if held else len(self._buffer)
                out.append(self._buffer[:cut])
                self._buffer = self._buffer[cut:]
                break
            before = self._buffer[:start]
            shown = before.rstrip(" ")
            gap = before[len(shown) :]
            out.append(shown)
            marker = self._buffer[start:]
            end = marker.find(CLOSE, len(OPEN))
            if end < 0:
                if len(marker) > MAX_QUOTE:
                    self._buffer = gap + marker[len(OPEN) :]
                    self.dropped += 1
                    continue
                self._buffer = gap + marker
                break
            if marker.count("[", len(OPEN), end) > marker.count("]", len(OPEN), end):
                # The quote itself ends in a bracket, as in [[pip install httpx[http2]]].
                if end + len(CLOSE) == len(marker):
                    self._buffer = gap + marker
                    break
                if marker[end + len(CLOSE)] == "]":
                    end += 1
            self._buffer = marker[end + len(CLOSE) :]
            link = self._cite(marker[len(OPEN) : end])
            out.append(gap + link if link else "")
        return "".join(out)

    def finish(self) -> str:
        rest, self._buffer = self._buffer, ""
        start = rest.find(OPEN)
        if start < 0:
            return rest
        end = rest.find(CLOSE, start + len(OPEN))
        link = self._cite(rest[start + len(OPEN) : end]) if end > 0 else ""
        return rest[:start] + link if link else ""

    def _cite(self, quote: str) -> str:
        quote = quote.strip().strip("\"'\u201c\u201d\u2018\u2019").strip()
        key = normalize(quote)
        if len(key) < MIN_QUOTE or key not in self._page:
            self.dropped += 1
            return ""
        number = self._numbers.get(key)
        if number is None:
            number = len(self.citations) + 1
            self._numbers[key] = number
            self.citations.append({"number": number, "quote": quote})
        return f"[{number}](#cite-{number})"
