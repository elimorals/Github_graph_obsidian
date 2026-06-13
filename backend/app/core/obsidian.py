"""Obsidian integration client.

Two transports are supported, used in this order:
1. The Obsidian "Local REST API" plugin (HTTPS bearer-token, port 27124 default).
   Use this when Obsidian is open — writes show up live in the running vault.
2. Direct filesystem under `vault_path`. Use this for batch exports when
   Obsidian isn't running, or as a fallback when the plugin call fails.

`enabled` is True if either transport is configured.
"""

from __future__ import annotations

import logging
import re
import unicodedata
from pathlib import Path
from typing import Any
from urllib.parse import quote

import httpx

logger = logging.getLogger(__name__)


class ObsidianClient:
    def __init__(
        self,
        vault_path: str,
        api_url: str,
        api_token: str,
        http_client: httpx.AsyncClient,
        root_folder: str = "Stargraph",
    ):
        self.vault_path: Path | None = Path(vault_path) if vault_path else None
        self.api_url = api_url.rstrip("/")
        self.api_token = api_token
        self.http = http_client
        self.root_folder = root_folder.strip("/")

    @property
    def enabled(self) -> bool:
        return bool(self.api_token) or bool(self.vault_path)

    @property
    def transport(self) -> str:
        if self.api_token and self.vault_path:
            return "api+fs"
        if self.api_token:
            return "api"
        if self.vault_path:
            return "fs"
        return "none"

    def in_root(self, path: str) -> str:
        """Prefix `path` with the configured root folder so we never pollute the vault root."""
        p = path.strip("/")
        if not self.root_folder:
            return p
        if p.startswith(f"{self.root_folder}/"):
            return p
        return f"{self.root_folder}/{p}"

    # ---------- I/O ----------

    async def ping(self) -> dict:
        if not self.api_token:
            return {"status": "disabled", "transport": self.transport}
        try:
            resp = await self.http.get(
                f"{self.api_url}/",
                headers=self._headers(),
                timeout=3.0,
            )
            if resp.status_code == 200:
                return {
                    "status": "ok",
                    "transport": self.transport,
                    "version": resp.json().get("versions", {}).get("self"),
                }
            return {"status": "error", "transport": self.transport, "http": resp.status_code}
        except Exception as e:
            logger.debug("Obsidian ping failed: %s", e)
            return {"status": "error", "transport": self.transport, "error": str(e)[:200]}

    async def get_note(self, path: str) -> str | None:
        path = self.in_root(path)
        if self.api_token:
            try:
                resp = await self.http.get(
                    f"{self.api_url}/vault/{self._encode_path(path)}",
                    headers={"Authorization": f"Bearer {self.api_token}"},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    return resp.text
                if resp.status_code == 404:
                    return None
            except Exception as e:
                logger.warning("Obsidian API get failed for %s: %s", path, e)

        if self.vault_path:
            note_path = self.vault_path / path
            if note_path.exists():
                return note_path.read_text(encoding="utf-8")
        return None

    async def put_note(self, path: str, content: str) -> bool:
        path = self.in_root(path)
        if self.api_token:
            try:
                resp = await self.http.put(
                    f"{self.api_url}/vault/{self._encode_path(path)}",
                    content=content.encode("utf-8"),
                    headers=self._headers(),
                    timeout=10.0,
                )
                if resp.status_code in (200, 201, 204):
                    return True
                logger.warning(
                    "Obsidian API put returned %s for %s", resp.status_code, path
                )
            except Exception as e:
                logger.warning("Obsidian API put failed for %s: %s", path, e)

        if self.vault_path:
            note_path = self.vault_path / path
            note_path.parent.mkdir(parents=True, exist_ok=True)
            note_path.write_text(content, encoding="utf-8")
            return True

        return False

    async def list_folder(self, folder: str = "") -> list[str]:
        folder = self.in_root(folder) if folder else self.root_folder
        if self.api_token:
            try:
                resp = await self.http.get(
                    f"{self.api_url}/vault/{self._encode_path(folder)}/",
                    headers={"Authorization": f"Bearer {self.api_token}"},
                    timeout=5.0,
                )
                if resp.status_code == 200:
                    data = resp.json()
                    files = data.get("files", []) if isinstance(data, dict) else []
                    return [str(f) for f in files]
            except Exception as e:
                logger.warning("Obsidian API list failed: %s", e)

        if self.vault_path:
            target = self.vault_path / folder
            if target.exists():
                return [
                    str(p.relative_to(self.vault_path))
                    for p in target.rglob("*.md")
                ]
        return []

    # ---------- Pure helpers ----------

    @staticmethod
    def slugify(text: str) -> str:
        """Make a filename-safe slug — owner/name → owner__name."""
        text = unicodedata.normalize("NFKD", text)
        text = text.encode("ascii", "ignore").decode("ascii")
        text = text.replace("/", "__")
        text = re.sub(r"[^a-zA-Z0-9_\- .]", "", text)
        text = re.sub(r"\s+", " ", text).strip()
        return text or "untitled"

    @staticmethod
    def yaml_value(v: Any) -> str:
        """Format a value as a YAML scalar/list for frontmatter."""
        if v is None:
            return '""'
        if isinstance(v, bool):
            return "true" if v else "false"
        if isinstance(v, (int, float)):
            return str(v)
        if isinstance(v, list):
            if not v:
                return "[]"
            return "[" + ", ".join(ObsidianClient.yaml_value(x) for x in v) + "]"
        s = str(v).replace("\\", "\\\\").replace('"', '\\"')
        if "\n" in s or ":" in s or "#" in s or s.startswith(" ") or s.endswith(" "):
            return f'"{s}"'
        return s

    @classmethod
    def build_frontmatter(cls, data: dict) -> str:
        lines = ["---"]
        for k, v in data.items():
            if v is None or v == "":
                continue
            lines.append(f"{k}: {cls.yaml_value(v)}")
        lines.append("---")
        return "\n".join(lines)

    @staticmethod
    def wikilink(target: str, alias: str | None = None) -> str:
        if alias and alias != target:
            return f"[[{target}|{alias}]]"
        return f"[[{target}]]"

    # ---------- Internal ----------

    def _headers(self) -> dict:
        return {
            "Authorization": f"Bearer {self.api_token}",
            "Content-Type": "text/markdown",
            "Accept": "application/vnd.olrapi.note+json, text/plain, */*",
        }

    @staticmethod
    def _encode_path(path: str) -> str:
        return quote(path, safe="/")
