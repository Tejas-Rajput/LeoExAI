import pytest

from app.ai.citations import CitationFilter, strip_citations
from app.ai.text import estimate_tokens, select_passages, split_passages, truncate_to_tokens

PAGE = "The tower\nwas opened to the “public” in May 1889 — it is tall."


def run(text: str, size: int) -> tuple[str, CitationFilter]:
    found = CitationFilter(PAGE)
    pieces = [text[i : i + size] for i in range(0, len(text), size)]
    return "".join(found.feed(p) for p in pieces) + found.finish(), found


@pytest.mark.parametrize("size", [1, 2, 3, 7, 1000])
def test_quotes_are_checked_however_the_text_arrives(size):
    text = (
        'A [[the TOWER was opened to the "public"]] b [[made up words]] c [x] [[in May 1889 - it]].'
    )
    shown, found = run(text, size)
    assert shown == "A [1](#cite-1) b c [x] [2](#cite-2)."
    assert [c["number"] for c in found.citations] == [1, 2] and found.dropped == 1


@pytest.mark.parametrize("size", [1, 2, 3, 1000])
@pytest.mark.parametrize("end", [".", "", "\nNext"])
def test_quote_may_end_in_a_bracket(size, end):
    found = CitationFilter("Use: pip install httpx[http2] now")
    text = f"Run it [[pip install httpx[http2]]]{end}"
    pieces = [text[i : i + size] for i in range(0, len(text), size)]
    shown = "".join(found.feed(p) for p in pieces) + found.finish()
    assert shown == f"Run it [1](#cite-1){end}"
    assert found.citations == [{"number": 1, "quote": "pip install httpx[http2]"}]


def test_same_quote_keeps_its_number_and_unfinished_marker_is_dropped():
    quote = "[[was opened to the]]"
    shown, found = run(f"a {quote} b {quote} c [[was ope", 4)
    assert shown == "a [1](#cite-1) b [1](#cite-1) c" and len(found.citations) == 1


def test_marker_that_never_closes_does_not_swallow_the_answer():
    shown, _ = run("a [[" + "word " * 300, 9)
    assert shown.count("word") == 300


def test_strip_citations():
    assert strip_citations("Tall [1](#cite-1). See [2](https://x.y).") == (
        "Tall. See [2](https://x.y)."
    )


def test_passages_cover_the_text_and_respect_the_budget():
    text = "\n".join(f"Line {i} " + "word " * 40 for i in range(300))
    assert "".join(split_passages(text)).replace("\n", "") == text.replace("\n", "")
    for query in (None, "Line 250", "नमस्ते", "東京"):
        chosen = select_passages(text, query, 3_000)
        assert 1_500 < estimate_tokens(chosen) <= 3_200 and chosen.startswith("Line 0 ")


def test_relevant_passage_is_found_without_spaces_between_words():
    text = "\n".join(["天気の話です。" * 100] * 30 + ["東京タワーの高さは333メートル。"])
    assert "333" in select_passages(text, "東京タワーの高さは？", 2_000)


def test_truncate():
    assert estimate_tokens(truncate_to_tokens("1234 abc " * 1000, 500)) <= 500
