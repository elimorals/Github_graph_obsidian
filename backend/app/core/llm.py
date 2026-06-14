"""Anthropic LLMClient with prompt caching and explicit timeouts.

Two cost-saving features layered on top of the SDK:
1. **Prompt caching** (gap 1): system prompts are sent as a content block with
   `cache_control: {type: "ephemeral"}`. The first turn pays a small write tax;
   every subsequent turn within ~5 min reuses the cached prefix for ~90% off
   input tokens. The Anthropic minimum to cache is ~1024 tokens for Haiku/Sonnet
   and ~2048 for Opus; we mark anything >= MIN_CACHEABLE_CHARS as cacheable.
2. **Timeouts** (gap 2): every external call goes through `asyncio.wait_for`.
   The SDK has no sane default — a hung connection blocks indefinitely. Our
   defaults: 60s classify, 30s simple complete, 180s stream, 30s embeddings.
"""

from __future__ import annotations

import asyncio
import json
import logging
from typing import Callable

from anthropic import AsyncAnthropic

logger = logging.getLogger(__name__)


# Anthropic charges normal input tokens for the FIRST request that includes a
# cache_control block; subsequent reads of that prefix within ~5 min cost 10%.
# A block must be >= ~1024 tokens for Haiku/Sonnet (~4096 chars) to be cacheable.
MIN_CACHEABLE_CHARS = 4096

# Per-call timeouts. Override via the `timeout` parameter when needed.
DEFAULT_CLASSIFY_TIMEOUT = 60.0
DEFAULT_COMPLETE_TIMEOUT = 30.0
DEFAULT_STREAM_TIMEOUT = 180.0


CLASSIFY_REPO_PROMPT = """Analyze this GitHub repository and produce a structured profile.

Repository: {full_name}
Language: {language}
Topics: {topics}

README:
{readme}

File tree (first 50 entries):
{file_tree}

Code snippets:
{code_snippets}

Respond with ONLY valid JSON (no markdown fences):
{{
  "summary": "2-3 sentence description of what this repo does",
  "categories": ["category1", "category2"],
  "technologies": ["tech1", "tech2"],
  "capabilities": ["what it can do"],
  "integration_points": ["APIs, protocols, SDKs it exposes or consumes"],
  "use_cases": ["practical applications"],
  "complexity_level": "beginner|intermediate|advanced"
}}

Categories must be from: AI/ML, LLM, Web Framework, Frontend, Backend, DevOps, CLI Tool, Data Engineering, Database, Security, Testing, Mobile, Blockchain, Game Dev, Desktop, Embedded, Networking, Visualization, Documentation, Other.
"""

CLASSIFY_RELATION_PROMPT = """Given two GitHub repositories, determine their relationship.

Repo A: {repo_a_name}
Summary: {repo_a_summary}
Categories: {repo_a_categories}
Technologies: {repo_a_technologies}

Repo B: {repo_b_name}
Summary: {repo_b_summary}
Categories: {repo_b_categories}
Technologies: {repo_b_technologies}

Respond with ONLY valid JSON (no markdown fences):
{{
  "relation_type": "complementary|alternative|builds_on|integrates_with",
  "strength": 0.0 to 1.0,
  "reasoning": "one sentence explaining why"
}}

- complementary: used together (e.g., Flask + SQLAlchemy)
- alternative: solve the same problem (e.g., vllm vs aphrodite)
- builds_on: one extends the other (e.g., LangChain + OpenAI)
- integrates_with: direct integration points (e.g., shared protocols/formats)
"""


def _build_system_blocks(system: str | None) -> list[dict] | None:
    """Turn a system prompt into the cache-controlled block array shape.

    Returns None for empty/missing prompts. For cacheable prompts (>=
    MIN_CACHEABLE_CHARS), tags the last block with ephemeral cache_control so
    Anthropic stores the prefix for ~5 min. Smaller prompts are sent as-is.
    """
    if not system:
        return None
    block: dict = {"type": "text", "text": system}
    if len(system) >= MIN_CACHEABLE_CHARS:
        block["cache_control"] = {"type": "ephemeral"}
    return [block]


class LLMClient:
    def __init__(
        self,
        anthropic_client: AsyncAnthropic,
        model_fast: str,
        model_default: str,
        model_heavy: str,
    ):
        self.client = anthropic_client
        self.model_fast = model_fast
        self.model_default = model_default
        self.model_heavy = model_heavy
        # Aggregate cache stats observed across calls — helpful for cost auditing.
        self._cache_stats = {"reads": 0, "writes": 0, "uncached": 0}

    # ---------- Structured-JSON helpers (worker) ----------

    async def classify_repo(
        self,
        full_name: str,
        readme: str,
        language: str | None,
        topics: list[str],
        file_tree: list[str],
        code_snippets: dict[str, str],
        timeout: float = DEFAULT_CLASSIFY_TIMEOUT,
    ) -> dict:
        snippets_text = "\n".join(
            f"--- {path} ---\n{content[:2000]}" for path, content in code_snippets.items()
        )
        tree_text = "\n".join(file_tree[:50])

        base_prompt = CLASSIFY_REPO_PROMPT.format(
            full_name=full_name,
            language=language or "Unknown",
            topics=", ".join(topics) if topics else "None",
            readme=readme[:8000],
            file_tree=tree_text,
            code_snippets=snippets_text[:4000],
        )

        return await self._parse_llm_json(
            build_prompt=lambda suffix: base_prompt + suffix,
            model=self.model_fast,
            max_tokens=1024,
            required_keys=("summary", "categories", "technologies"),
            timeout=timeout,
        )

    async def classify_relation(
        self,
        repo_a: dict,
        repo_b: dict,
        timeout: float = DEFAULT_CLASSIFY_TIMEOUT,
    ) -> dict:
        base_prompt = CLASSIFY_RELATION_PROMPT.format(
            repo_a_name=repo_a["full_name"],
            repo_a_summary=repo_a.get("summary", ""),
            repo_a_categories=", ".join(repo_a.get("categories", [])),
            repo_a_technologies=", ".join(repo_a.get("technologies", [])),
            repo_b_name=repo_b["full_name"],
            repo_b_summary=repo_b.get("summary", ""),
            repo_b_categories=", ".join(repo_b.get("categories", [])),
            repo_b_technologies=", ".join(repo_b.get("technologies", [])),
        )

        return await self._parse_llm_json(
            build_prompt=lambda suffix: base_prompt + suffix,
            model=self.model_default,
            max_tokens=256,
            required_keys=("relation_type", "strength"),
            timeout=timeout,
        )

    async def _parse_llm_json(
        self,
        build_prompt: Callable[[str], str],
        *,
        model: str,
        max_tokens: int,
        required_keys: tuple[str, ...],
        max_attempts: int = 3,
        timeout: float = DEFAULT_CLASSIFY_TIMEOUT,
    ) -> dict:
        """Call the LLM and parse JSON; retry with a stricter suffix on failure."""
        last_exc: Exception | None = None
        suffix = ""

        for attempt in range(max_attempts):
            prompt = build_prompt(suffix)
            response = await asyncio.wait_for(
                self.client.messages.create(
                    model=model,
                    max_tokens=max_tokens,
                    messages=[{"role": "user", "content": prompt}],
                ),
                timeout=timeout,
            )

            try:
                text = response.content[0].text.strip()

                # Strip markdown fences if present
                if text.startswith("```"):
                    fence_end = text.find("```", 3)
                    if fence_end != -1:
                        text = text[3:fence_end]
                    else:
                        text = text[3:]
                    if text.startswith("json"):
                        text = text[4:]
                    text = text.strip()

                # Some models add prose before/after — try to extract the JSON object.
                if not text.startswith("{") and not text.startswith("["):
                    start = text.find("{")
                    end = text.rfind("}")
                    if start != -1 and end > start:
                        text = text[start : end + 1]

                data = json.loads(text)

                if not isinstance(data, dict):
                    raise ValueError(f"Expected JSON object, got {type(data).__name__}")

                missing = [k for k in required_keys if k not in data]
                if missing:
                    raise ValueError(f"LLM response missing required fields: {missing}")

                return data

            except (json.JSONDecodeError, ValueError, KeyError, IndexError) as e:
                last_exc = e
                suffix = (
                    "\n\n[RETRY] Your previous response could not be parsed as the "
                    "required JSON shape. Respond ONLY with a single JSON object — "
                    "no markdown fences, no explanatory prose, no leading or trailing "
                    "characters. Include every required field."
                )

        assert last_exc is not None
        raise last_exc

    # ---------- Generic chat helpers (with prompt caching) ----------

    async def complete(
        self,
        messages: list[dict],
        system: str | None = None,
        model: str | None = None,
        max_tokens: int = 2048,
        timeout: float = DEFAULT_COMPLETE_TIMEOUT,
    ) -> str:
        kwargs: dict = {
            "model": model or self.model_default,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        system_blocks = _build_system_blocks(system)
        if system_blocks is not None:
            kwargs["system"] = system_blocks

        response = await asyncio.wait_for(
            self.client.messages.create(**kwargs),
            timeout=timeout,
        )
        self._record_cache_usage(getattr(response, "usage", None))
        return response.content[0].text

    async def stream(
        self,
        messages: list[dict],
        system: str | None = None,
        model: str | None = None,
        max_tokens: int = 2048,
        timeout: float = DEFAULT_STREAM_TIMEOUT,
    ):
        """Async generator yielding text chunks from Claude streaming response.

        Note on timeout: we wrap the entire stream lifetime, not each chunk. If
        the server stops sending for `timeout` seconds the wrapper raises
        TimeoutError. For very long Opus reports tune `timeout` upwards.
        """
        kwargs: dict = {
            "model": model or self.model_default,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        system_blocks = _build_system_blocks(system)
        if system_blocks is not None:
            kwargs["system"] = system_blocks

        async def _consume():
            async with self.client.messages.stream(**kwargs) as stream:
                async for text in stream.text_stream:
                    yield text
                # Final message has usage data
                try:
                    final = await stream.get_final_message()
                    self._record_cache_usage(getattr(final, "usage", None))
                except Exception:
                    pass

        # asyncio.wait_for doesn't compose with async generators directly, so we
        # manually time-bound each chunk read. This catches both startup hangs
        # and mid-stream stalls.
        gen = _consume()
        while True:
            try:
                chunk = await asyncio.wait_for(gen.__anext__(), timeout=timeout)
            except StopAsyncIteration:
                return
            yield chunk

    # ---------- Cache introspection ----------

    def _record_cache_usage(self, usage) -> None:
        """Log Anthropic cache hit/miss numbers and accumulate aggregate stats."""
        if usage is None:
            return
        cache_read = getattr(usage, "cache_read_input_tokens", 0) or 0
        cache_write = getattr(usage, "cache_creation_input_tokens", 0) or 0
        regular = getattr(usage, "input_tokens", 0) or 0

        if cache_read:
            self._cache_stats["reads"] += cache_read
        if cache_write:
            self._cache_stats["writes"] += cache_write
        self._cache_stats["uncached"] += regular

        if cache_read or cache_write:
            logger.debug(
                "LLM cache: read=%s write=%s uncached=%s",
                cache_read,
                cache_write,
                regular,
            )

    def cache_stats(self) -> dict:
        """Return cumulative cache usage since the process started."""
        return dict(self._cache_stats)
