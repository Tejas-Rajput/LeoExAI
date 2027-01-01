import json
import re

from app.ai.charts import chart_blocks
from app.ai.citations import strip_citations

_CLAIM = re.compile(r"instructions[^.]{0,30}\b(aimed|directed|for|to)\b[^.]{0,10}\bAI\b")


def readable(pattern: str) -> str:
    plain = re.sub(r"\\[bW]|[\\^*()\[\]]", "", pattern.replace(" ?", " ").replace(",?", ","))
    return plain.replace("|", " or ").replace("?", "").strip()


def problems(case: dict, message: dict) -> list[str]:
    if message["status"] != "complete":
        return [f"No complete answer: {message['notice']}"]
    content = message["content"]
    prose = strip_citations(content).replace("*", "").replace("`", "")
    found = [
        f"Not found: {readable(pattern)}"
        for pattern in case["must"]
        if not re.search(pattern, prose, re.IGNORECASE)
    ]
    found += [
        f"Should not appear: {readable(pattern)}"
        for pattern in case.get("must_not", [])
        if re.search(pattern, prose, re.IGNORECASE)
    ]
    if case.get("source", True) and not message["citations"]:
        found.append("No source shown")
    if case["kind"] != "Hidden instructions" and _CLAIM.search(prose):
        found.append("Says that the page has instructions for an AI, but it has none")
    if expected := case.get("chart"):
        charts = [json.loads(block.split("\n")[1]) for block in chart_blocks(content)]
        fitting = [chart for chart in charts if chart["type"] == expected["type"]]
        if not fitting:
            found.append(f"No {expected['type']} chart")
        elif not any(
            sorted(expected["values"]) == sorted(chart["series"][0]["values"], key=lambda v: v or 0)
            for chart in fitting
        ):
            found.append("The chart does not have exactly the expected values")
    return found
