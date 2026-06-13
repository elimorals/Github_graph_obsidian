import base64
from typing import AsyncIterator
import httpx

from app.core.rate_limiter import AsyncRateLimiter, with_retry

API_BASE = "https://api.github.com"

# GitHub authenticated REST limit is 5000/hr. Conservative budget = 75/min
# (≈4500/hr) leaves headroom for spurious retries and search/conditional calls.
DEFAULT_RATE_PER_MINUTE = 75

# HTTP status codes that warrant a retry. 429 = rate limit, 5xx = upstream.
RETRYABLE_STATUSES = {429, 502, 503, 504}

# Files to prioritize when extracting key files from a repo
PRIORITY_FILES = [
    "requirements.txt",
    "pyproject.toml",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "pom.xml",
    "build.gradle",
    "Gemfile",
]

ENTRY_POINTS = [
    "main.py",
    "app.py",
    "index.ts",
    "index.js",
    "src/main.py",
    "src/app.py",
    "src/index.ts",
    "src/index.js",
    "src/main.rs",
    "src/main.go",
    "cmd/main.go",
]

CONFIG_FILES = [
    "docker-compose.yml",
    "docker-compose.yaml",
    "Dockerfile",
    ".env.example",
    "config.yaml",
    "config.yml",
]

MAX_KEY_FILES = 5


class GitHubFetcher:
    def __init__(
        self,
        http_client: httpx.AsyncClient,
        token: str,
        username: str,
        per_page: int = 100,
        rate_per_minute: int = DEFAULT_RATE_PER_MINUTE,
    ):
        self.client = http_client
        self.token = token
        self.username = username
        self.per_page = per_page
        self.headers = {
            "Authorization": f"Bearer {token}",
            "Accept": "application/vnd.github.v3.star+json",
            "X-GitHub-Api-Version": "2022-11-28",
        }
        self.rate_limiter = AsyncRateLimiter(rate=rate_per_minute, period=60.0)

    async def _get(self, url: str, **kwargs) -> httpx.Response:
        """Rate-limited GET with retry on transient failures.

        Always merges self.headers; pass `headers=` in kwargs to override individual keys.
        """
        override = kwargs.pop("headers", None) or {}
        headers = {**self.headers, **override}

        async def _do() -> httpx.Response:
            await self.rate_limiter.acquire()
            resp = await self.client.get(url, headers=headers, **kwargs)
            if resp.status_code in RETRYABLE_STATUSES:
                # Convert to an exception so with_retry triggers.
                raise httpx.HTTPStatusError(
                    f"Retryable GitHub status {resp.status_code} for {url}",
                    request=resp.request,
                    response=resp,
                )
            return resp

        return await with_retry(
            _do,
            max_retries=3,
            base_delay=2.0,
            max_delay=20.0,
            retry_on=(
                httpx.HTTPError,
                httpx.TimeoutException,
                httpx.NetworkError,
            ),
        )

    async def fetch_starred_repos(self, since_starred_at: str | None = None) -> AsyncIterator[dict]:
        """Yield starred repos, newest first. If since_starred_at is set, stop when we reach it."""
        page = 1
        while True:
            url = f"{API_BASE}/users/{self.username}/starred"
            params = {"per_page": self.per_page, "page": page, "sort": "created", "direction": "desc"}
            try:
                resp = await self._get(url, params=params)
            except httpx.HTTPError:
                break

            if resp.status_code != 200:
                break

            items = resp.json()
            if not items:
                break

            for item in items:
                starred_at = item.get("starred_at")
                if since_starred_at and starred_at and starred_at <= since_starred_at:
                    return

                repo = item["repo"]
                yield {
                    "github_id": repo["id"],
                    "full_name": repo["full_name"],
                    "description": repo.get("description"),
                    "language": repo.get("language"),
                    "topics": repo.get("topics", []),
                    "stars_count": repo.get("stargazers_count", 0),
                    "forks_count": repo.get("forks_count", 0),
                    "license": repo.get("license", {}).get("spdx_id") if repo.get("license") else None,
                    "pushed_at": repo.get("pushed_at"),
                    "created_at": repo.get("created_at"),
                    "starred_at": starred_at,
                    "default_branch": repo.get("default_branch", "main"),
                }

            link_header = resp.headers.get("Link", "")
            if 'rel="next"' not in link_header:
                break
            page += 1

    async def fetch_readme(self, full_name: str) -> str:
        """Fetch decoded README content. Returns empty string if not found."""
        url = f"{API_BASE}/repos/{full_name}/readme"
        try:
            resp = await self._get(url, headers={"Accept": "application/vnd.github.v3+json"})
        except httpx.HTTPError:
            return ""

        if resp.status_code != 200:
            return ""

        data = resp.json()
        if data.get("encoding") == "base64" and data.get("content"):
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return ""

    async def fetch_file_tree(self, full_name: str, default_branch: str) -> list[str]:
        """Fetch recursive file tree. Returns list of file paths (no directories)."""
        url = f"{API_BASE}/repos/{full_name}/git/trees/{default_branch}"
        try:
            resp = await self._get(
                url,
                headers={"Accept": "application/vnd.github.v3+json"},
                params={"recursive": "1"},
            )
        except httpx.HTTPError:
            return []

        if resp.status_code != 200:
            return []

        tree = resp.json().get("tree", [])
        return [item["path"] for item in tree if item["type"] == "blob"]

    async def fetch_file(self, full_name: str, path: str) -> str:
        """Fetch a single file's decoded content."""
        url = f"{API_BASE}/repos/{full_name}/contents/{path}"
        try:
            resp = await self._get(url, headers={"Accept": "application/vnd.github.v3+json"})
        except httpx.HTTPError:
            return ""

        if resp.status_code != 200:
            return ""

        data = resp.json()
        if data.get("encoding") == "base64" and data.get("content"):
            return base64.b64decode(data["content"]).decode("utf-8", errors="replace")
        return ""

    async def fetch_key_files(self, full_name: str, file_tree: list[str]) -> dict[str, str]:
        """Fetch up to MAX_KEY_FILES key files from the repo."""
        tree_set = set(file_tree)
        selected: list[str] = []

        # Priority: dependency files
        for f in PRIORITY_FILES:
            if f in tree_set and len(selected) < MAX_KEY_FILES:
                selected.append(f)

        # Entry points
        for f in ENTRY_POINTS:
            if f in tree_set and f not in selected and len(selected) < MAX_KEY_FILES:
                selected.append(f)

        # Config files
        for f in CONFIG_FILES:
            if f in tree_set and f not in selected and len(selected) < MAX_KEY_FILES:
                selected.append(f)

        result = {}
        for path in selected:
            content = await self.fetch_file(full_name, path)
            if content:
                result[path] = content

        return result
