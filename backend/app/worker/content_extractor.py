from app.core.llm import LLMClient
from app.worker.github_fetcher import GitHubFetcher


class ContentExtractor:
    def __init__(self, llm_client: LLMClient, github_fetcher: GitHubFetcher):
        self.llm = llm_client
        self.fetcher = github_fetcher

    async def extract(self, repo_data: dict) -> dict:
        """Extract an enriched profile for a single repo."""
        full_name = repo_data["full_name"]
        default_branch = repo_data.get("default_branch", "main")

        # Fetch content from GitHub
        readme = await self.fetcher.fetch_readme(full_name)
        file_tree = await self.fetcher.fetch_file_tree(full_name, default_branch)
        key_files = await self.fetcher.fetch_key_files(full_name, file_tree)

        # Build raw content for embedding
        raw_content = self._build_raw_content(readme, key_files)

        # Classify with LLM
        profile = await self.llm.classify_repo(
            full_name=full_name,
            readme=readme,
            language=repo_data.get("language"),
            topics=repo_data.get("topics", []),
            file_tree=file_tree,
            code_snippets=key_files,
        )

        profile["raw_content"] = raw_content
        return profile

    def _build_raw_content(self, readme: str, key_files: dict[str, str]) -> str:
        """Concatenate readme and key files into a single text for embedding."""
        parts = []
        if readme:
            parts.append(f"=== README ===\n{readme}")
        for path, content in key_files.items():
            parts.append(f"=== {path} ===\n{content[:3000]}")
        return "\n\n".join(parts)
