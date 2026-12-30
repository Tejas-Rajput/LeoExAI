import json
import re
from decimal import Decimal, InvalidOperation
from typing import Annotated, Literal

from pydantic import BaseModel, BeforeValidator, Field, ValidationError, model_validator

FENCE = "```"
OPEN = "```chart"
MAX_CHART = 8_000

_NUMBER = re.compile(
    r"(?P<sign>(?<![\w.,)])[-\u2212\u2013]\s?[$€£₹¥]?|\([$€£₹¥]?)?"
    r"(?P<digits>\d+(?:[.,\u00a0\u202f'\u2019 ]\d+)*)"
    r"(?:\s?(?P<scale>k|thousand|lakhs?|lacs?|m|mn|million|crores?|cr|b|bn|billion|trillion)\b)?",
    re.IGNORECASE,
)
_SCALES = {
    "k": 3, "thousand": 3, "lakh": 5, "lac": 5, "m": 6, "mn": 6, "million": 6,
    "cr": 7, "crore": 7, "b": 9, "bn": 9, "billion": 9, "trillion": 12,
}  # fmt: skip

_BLOCK = re.compile(r"```chart\n.*?\n```", re.DOTALL)
_TEXT_DRAWING = re.compile(
    r"```(?!chart)[^`]*[\u2580-\u259f\u25a0]{2}[^`]*```|^.*[\u2580-\u259f\u25a0]{2}.*$",
    re.MULTILINE,
)


def chart_blocks(text: str) -> list[str]:
    return _BLOCK.findall(text)


def strip_text_drawings(text: str) -> str:
    """Remove charts made of block characters. Left in the history, they get copied."""
    return re.sub(r"\n{3,}", "\n\n", _TEXT_DRAWING.sub("", text)).strip()


def _plain(value: object) -> object:
    if isinstance(value, str):
        return value.replace(",", "").strip().rstrip("%")
    return None if isinstance(value, bool) else value


Text = Annotated[str, Field(min_length=1, max_length=120), BeforeValidator(str)]
Number = Annotated[Decimal, Field(allow_inf_nan=False), BeforeValidator(_plain)]


class Series(BaseModel):
    name: Text
    values: list[Number | None]


class Chart(BaseModel):
    type: Literal["bar", "line", "pie"]
    title: Text
    unit: str = Field("", max_length=20)
    labels: list[Text] = Field(min_length=2, max_length=40)
    series: list[Series] = Field(min_length=1, max_length=3)

    @model_validator(mode="after")
    def values_fit_labels(self) -> "Chart":
        for series in self.series:
            if len(series.values) != len(self.labels) or not any(
                value is not None for value in series.values
            ):
                raise ValueError("each series needs one value for each label")
        values = [value for series in self.series for value in series.values if value is not None]
        if self.type == "pie" and (len(self.series) > 1 or min(values) < 0 or not any(values)):
            # These can't be parts of one whole, but they can still be compared.
            self.type = "bar"
        return self


def _readings(digits: str) -> set[Decimal]:
    """The ways a number can be read, because 1,234 can be a thousand or a decimal comma."""
    groups = re.split(r"[^\d]", digits)
    marks = re.findall(r"[^\d]", digits)
    texts = set() if marks else {digits}
    if marks:
        thousands = all(len(g) in (2, 3) for g in groups[1:]) and len(groups[-1]) == 3
        if thousands:
            texts.add("".join(groups))
        if marks[-1] in ".,":
            texts.add("".join(groups[:-1]) + "." + groups[-1])
        if not thousands and set(marks) == {","}:
            # Values written side by side, as in "10,20,30".
            texts.update(groups)
        if " " in marks:
            texts.update(part.replace(",", "") for part in digits.split(" "))
    readings = set()
    for text in texts:
        try:
            readings.add(Decimal(text))
        except InvalidOperation:
            continue
    return readings


def page_numbers(text: str) -> set[Decimal]:
    numbers: set[Decimal] = set()
    for match in _NUMBER.finditer(text):
        # A long match is a row of numbers with only spaces between them.
        row = match["digits"].split(" ") if len(match["digits"]) > 40 else [match["digits"]]
        found = set().union(*(_readings(digits) for digits in row if len(digits) <= 40))
        if match["scale"]:
            scale = _SCALES[re.sub(r"(lakh|lac|crore)s$", r"\1", match["scale"].lower())]
            found |= {number.scaleb(scale) for number in found}
        sign = match["sign"]
        if sign:
            # A bracket or a loose dash may be a minus or only punctuation, so both are kept.
            loose = sign.startswith("(") or " " in sign
            found = {-number for number in found} | (found if loose else set())
        numbers |= found
    return numbers


def _json_number(value: Decimal | None) -> int | float | None:
    if value is None:
        return None
    return int(value) if value == value.to_integral_value() else float(value)


class ChartFilter:
    """Keeps a chart only when every number in it is on the page. A chart is held back until it
    is complete, so the panel never gets half of one."""

    def __init__(self, page_text: str) -> None:
        self._page = page_text
        self._numbers: set[Decimal] | None = None
        self._buffer = ""
        self._inside = False
        self.kept = 0
        self.dropped = 0

    def feed(self, text: str) -> str:
        self._buffer += text
        out: list[str] = []
        while True:
            if not self._inside:
                start = self._buffer.find(OPEN)
                if start < 0:
                    cut = len(self._buffer) - self._held()
                    out.append(self._buffer[:cut])
                    self._buffer = self._buffer[cut:]
                    break
                out.append(self._buffer[:start])
                self._buffer = self._buffer[start + len(OPEN) :]
                self._inside = True
            end = self._buffer.find(FENCE)
            if end < 0:
                if len(self._buffer) > MAX_CHART:
                    # Too long to be a chart: forget the text, but keep looking for its end.
                    self._buffer = "x" * MAX_CHART + self._buffer[-2:]
                break
            out.append(self._draw(self._buffer[:end]))
            self._buffer = self._buffer[end + len(FENCE) :]
            self._inside = False
        return "".join(out)

    def finish(self) -> str:
        rest = self._draw(self._buffer) if self._inside else self._buffer
        self._buffer, self._inside = "", False
        return rest

    def _held(self) -> int:
        longest = min(len(OPEN) - 1, len(self._buffer))
        return next((n for n in range(longest, 0, -1) if self._buffer.endswith(OPEN[:n])), 0)

    def _draw(self, text: str) -> str:
        try:
            chart = Chart.model_validate(json.loads(text, parse_float=Decimal))
        except (ValueError, ValidationError, RecursionError):
            self.dropped += 1
            return ""
        if self._numbers is None:
            self._numbers = page_numbers(self._page)
        values = [value for series in chart.series for value in series.values if value is not None]
        if not self._numbers.issuperset(values):
            self.dropped += 1
            return ""
        self.kept += 1
        data = chart.model_dump()
        for series in data["series"]:
            series["values"] = [_json_number(v) for v in series["values"]]
        # Escaped, so a name can't end the block or look like a quote marker.
        block = json.dumps(data, ensure_ascii=False).replace("`", "\\u0060")
        block = re.sub(r"\[(?=\[)|(?<=\[)\[", r"\\u005b", block).replace("]]", "]\\u005d")
        return f"\n\n{OPEN}\n{block}\n{FENCE}\n\n"
