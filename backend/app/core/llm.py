import json
from typing import Callable
from anthropic import AsyncAnthropic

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


class LLMClient:
    def __init__(self, anthropic_client: AsyncAnthropic, model_fast: str, model_default: str, model_heavy: str):
        self.client = anthropic_client
        self.model_fast = model_fast
        self.model_default = model_default
        self.model_heavy = model_heavy

    async def classify_repo(
        self,
        full_name: str,
        readme: str,
        language: str | None,
        topics: list[str],
        file_tree: list[str],
        code_snippets: dict[str, str],
    ) -> dict:
        snippets_text = "\n".join(f"--- {path} ---\n{content[:2000]}" for path, content in code_snippets.items())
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
        )

    async def classify_relation(self, repo_a: dict, repo_b: dict) -> dict:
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
        )

    async def _parse_llm_json(
        self,
        build_prompt: Callable[[str], str],
        *,
        model: str,
        max_tokens: int,
        required_keys: tuple[str, ...],
        max_attempts: int = 3,
    ) -> dict:
        """Call the LLM and parse JSON; retry with a stricter suffix on failure.

        Handles three common Claude foibles:
        1. Wrapping JSON in ```json fences despite the instruction.
        2. Adding a leading sentence ("Here's the JSON: ...").
        3. Returning fragments missing required fields.
        """
        last_exc: Exception | None = None
        suffix = ""

        for attempt in range(max_attempts):
            prompt = build_prompt(suffix)
            response = await self.client.messages.create(
                model=model,
                max_tokens=max_tokens,
                messages=[{"role": "user", "content": prompt}],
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

    # ---------- Generic chat helpers ----------

    async def complete(
        self,
        messages: list[dict],
        system: str | None = None,
        model: str | None = None,
        max_tokens: int = 2048,
    ) -> str:
        kwargs: dict = {
            "model": model or self.model_default,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        response = await self.client.messages.create(**kwargs)
        return response.content[0].text

    async def stream(
        self,
        messages: list[dict],
        system: str | None = None,
        model: str | None = None,
        max_tokens: int = 2048,
    ):
        """Async generator yielding text chunks from Claude streaming response."""
        kwargs: dict = {
            "model": model or self.model_default,
            "max_tokens": max_tokens,
            "messages": messages,
        }
        if system:
            kwargs["system"] = system
        async with self.client.messages.stream(**kwargs) as stream:
            async for text in stream.text_stream:
                yield text
