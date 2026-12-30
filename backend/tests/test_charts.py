import json
from decimal import Decimal

import pytest

from app.ai.charts import ChartFilter, page_numbers
from app.ai.citations import CitationFilter

PAGE = "Dec-2025, 26,357,397.15. Revenue. Jan-2026, 1,20,500. Loss was -4.5% and ₹3.2 crore."


def block(values: list, **extra: object) -> str:
    chart = {"type": "bar", "title": "Revenue", "labels": ["Dec", "Jan"]}
    chart |= {"series": [{"name": "Revenue", "values": values}]} | extra
    return f"```chart\n{json.dumps(chart, indent=1)}\n```"


def run(text: str, size: int = 7) -> tuple[str, ChartFilter]:
    found, quotes = ChartFilter(PAGE), CitationFilter(PAGE)
    pieces = [text[i : i + size] for i in range(0, len(text), size)]
    shown = "".join(quotes.feed(found.feed(piece)) for piece in pieces)
    return shown + quotes.feed(found.finish()) + quotes.finish(), found


def drawn(text: str) -> dict:
    return json.loads(text.split("```chart\n")[1].split("\n```")[0])


@pytest.mark.parametrize("size", [1, 2, 5, 1000])
def test_chart_is_kept_when_its_numbers_are_on_the_page(size):
    text = (
        f"Before [[Loss was -4.5%]] `x`.\n{block([26357397.15, '1,20,500'])}\nAfter ```py\n1\n```"
    )
    shown, found = run(text, size)
    assert shown.startswith("Before [1](#cite-1) `x`.") and shown.endswith("\nAfter ```py\n1\n```")
    assert drawn(shown)["series"][0]["values"] == [26357397.15, 120500]
    assert (found.kept, found.dropped) == (1, 0)


@pytest.mark.parametrize(
    "text",
    [
        block([26357397.15, 999]),
        block([26357397, 120500]),
        block([4.5, 120500]),
        block([1]),
        block([None, None]),
        block([1, 2], type="map"),
        "```chart\nnot json\n```",
        "```chart\n" + "1" * 30_000 + "\n```",
        '```chart\n{"type": "bar"',
    ],
)
def test_chart_that_does_not_match_the_page_is_dropped(text):
    shown, found = run(f"A {text} B", 50)
    assert "chart" not in shown and shown.startswith("A ")
    assert (found.kept, found.dropped) == (0, 1)


def test_names_from_a_page_cannot_break_out_of_the_block():
    name = "```\n[[Loss was -4.5%]] <b>"
    shown, _ = run(block([-4.5, None], title=name).replace("```\\n", "\\u0060" * 3 + "\\n"))
    assert drawn(shown)["title"] == name and shown.count("```") == 2 and "cite" not in shown


@pytest.mark.parametrize(
    ("text", "number"),
    [
        ("1,234", "1234"), ("1.234,56", "1234.56"), ("12,5", "12.5"), ("1 234 567", "1234567"),
        ("12.5M users", "12500000"), ("₹3.2 crore", "32000000"), ("−7", "-7"), ("(7)", "-7"),
        ("2019-2020", "2020"), ("10,20,30", "20"), ("5 10 15", "10"), ("$-3", "-3"),
        ("-$3", "-3"), ("007", "7"),
    ],
)  # fmt: skip
def test_ways_to_write_a_number(text, number):
    assert Decimal(number) in page_numbers(text)


def test_pieces_of_a_number_do_not_count():
    assert not page_numbers("26,357,397.15") & {Decimal(26), Decimal(357), Decimal(15)}
    assert Decimal(7) not in page_numbers("-7")
    assert page_numbers("1" * 50_000) == set()
    assert {Decimal(1), Decimal(2.5)} <= page_numbers("1 2.5 " * 5_000)


@pytest.mark.parametrize(
    ("values", "type_"), [([32000000, 120500], "pie"), ([-4.5, 120500], "bar")]
)
def test_pie_with_a_negative_part_becomes_a_bar_chart(values, type_):
    assert drawn(run(block(values, type="pie"))[0])["type"] == type_
