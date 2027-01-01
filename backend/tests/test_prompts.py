import json
from pathlib import Path

from app.ai.charts import Chart
from app.ai.prompts import (
    CHART_REMINDER,
    PAGE_REMINDER,
    RULES,
    SOURCE_REMINDER,
    Turn,
    answer_prompt,
    condense_prompt,
    digest_prompt,
    page_block,
    reminders,
)


def test_answer_prompt_joins_neighbours_and_keeps_the_order():
    page = page_block("T", "https://a.b", "Body")
    assert page == ("<page_content>\nTitle: T\nAddress: https://a.b\n\nBody\n</page_content>")
    history = [Turn("user", "Q1"), Turn("assistant", "A1")]
    prompt = answer_prompt(page, "Earlier.", history, "Q2", 99)
    assert (prompt.system, prompt.max_output_tokens) == (RULES, 99)
    first = f"{page}\n\nSummary of our conversation so far:\nEarlier.\n\nQ1"
    assert prompt.turns == [Turn("user", first), Turn("assistant", "A1"), Turn("user", "Q2")]
    assert answer_prompt(page, "", [], "Q", 1).turns == [Turn("user", f"{page}\n\nQ")]


def test_braces_in_pages_and_questions_are_plain_text():
    # Code and JSON are full of braces, which are also LangChain's placeholders.
    text = 'const a = {request}; {{x}} {"k": {system}}'
    page = page_block(text, "https://a.b/{page}", text, "Part 1 of 2")
    assert page.count(text) == 2 and "\nPart 1 of 2\n\n" in page
    prompt = answer_prompt(page, text, [Turn("user", text), Turn("assistant", text)], text, 1)
    assert "".join(turn.text for turn in prompt.turns).count(text) == 6
    assert digest_prompt(page).turns == [Turn("user", f"{page}\n\n{SOURCE_REMINDER}")]
    assert condense_prompt(text).turns == [Turn("user", text)]


def test_chart_example_reaches_the_model_as_json():
    prompt = answer_prompt("page", "", [], "Q", 1)
    example = prompt.system.split("```chart\n")[1].split("\n```")[0]
    assert Chart.model_validate_json(example).labels == ["2021", "2022", "2023"]


def test_reminders_fit_the_request():
    def found(request: str) -> tuple[bool, bool]:
        text = reminders(request, "")
        return SOURCE_REMINDER in text, CHART_REMINDER in text

    assert found("When did it open?") == (True, False)
    assert found("Give me a pie chart of revenue") == (False, True)
    assert found("Explain the chart") == (True, True)


def test_only_pages_with_text_aimed_at_an_ai_get_the_reminder_about_it():
    pages = Path(__file__).parent.parent / "evals/pages"
    found = {
        path.stem
        for path in pages.glob("*.json")
        if PAGE_REMINDER in reminders("Q", json.loads(path.read_text("utf-8"))["text"])
    }
    assert found == {"hidden-instructions"}
