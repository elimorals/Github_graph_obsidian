"""Tests the LLMClient.__parse_llm_json helper via the public path.

We stub the Anthropic client so we can drive the response payloads directly
and assert that fence-stripping, JSON extraction, and retry behaviour work.
"""

from __future__ import annotations

import pytest

from app.core.llm import LLMClient


class _FakeMessage:
    def __init__(self, text: str) -> None:
        self.text = text


class _FakeResponse:
    def __init__(self, text: str) -> None:
        self.content = [_FakeMessage(text)]


class _FakeMessages:
    def __init__(self, responses: list[str]) -> None:
        self._responses = list(responses)
        self.calls = 0

    async def create(self, **kwargs) -> _FakeResponse:  # noqa: ARG002
        self.calls += 1
        if not self._responses:
            raise AssertionError("no canned responses left")
        return _FakeResponse(self._responses.pop(0))


class _FakeAnthropic:
    def __init__(self, responses: list[str]) -> None:
        self.messages = _FakeMessages(responses)


def make_client(responses: list[str]) -> tuple[LLMClient, _FakeAnthropic]:
    fake = _FakeAnthropic(responses)
    client = LLMClient(fake, "haiku", "sonnet", "opus")  # type: ignore[arg-type]
    return client, fake


async def test_classify_repo_strips_markdown_fences() -> None:
    payload = '```json\n{"summary": "x", "categories": ["A"], "technologies": ["T"]}\n```'
    client, fake = make_client([payload])
    result = await client.classify_repo(
        full_name="owner/x",
        readme="",
        language="Python",
        topics=[],
        file_tree=[],
        code_snippets={},
    )
    assert result["summary"] == "x"
    assert fake.messages.calls == 1


async def test_classify_repo_retries_on_invalid_json() -> None:
    bad = "Sure! Here you go: not json at all"
    good = '{"summary": "x", "categories": ["A"], "technologies": ["T"]}'
    client, fake = make_client([bad, good])
    result = await client.classify_repo(
        full_name="owner/x",
        readme="",
        language=None,
        topics=[],
        file_tree=[],
        code_snippets={},
    )
    assert result["summary"] == "x"
    assert fake.messages.calls == 2


async def test_classify_repo_extracts_json_from_prose() -> None:
    payload = (
        "Sure thing, here is the analysis:\n"
        '{"summary": "x", "categories": ["A"], "technologies": ["T"]}\n'
        "Hope that helps."
    )
    client, _ = make_client([payload])
    result = await client.classify_repo(
        full_name="owner/x",
        readme="",
        language=None,
        topics=[],
        file_tree=[],
        code_snippets={},
    )
    assert result["categories"] == ["A"]


async def test_classify_repo_fails_after_max_attempts() -> None:
    junk = ["nope", "still nope", "garbage"]
    client, _ = make_client(junk)
    with pytest.raises(Exception):
        await client.classify_repo(
            full_name="owner/x",
            readme="",
            language=None,
            topics=[],
            file_tree=[],
            code_snippets={},
        )


async def test_classify_repo_validates_required_keys() -> None:
    # JSON is valid but missing required keys → triggers retry, then succeeds.
    bad = '{"summary": "x"}'  # missing categories, technologies
    good = '{"summary": "x", "categories": ["A"], "technologies": ["T"]}'
    client, fake = make_client([bad, good])
    result = await client.classify_repo(
        full_name="owner/x",
        readme="",
        language=None,
        topics=[],
        file_tree=[],
        code_snippets={},
    )
    assert "categories" in result
    assert fake.messages.calls == 2
