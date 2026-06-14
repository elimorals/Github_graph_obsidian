import json
from typing import Any
import redis.asyncio as redis


class RedisCache:
    """Thin async wrapper over Redis with domain helpers for sync status and chat history."""

    SYNC_STATUS_KEY = "sync:status"
    SYNC_CANCEL_KEY = "sync:cancel"
    CHAT_PREFIX = "chat:"
    DEFAULT_CHAT_TTL = 86400  # 24h
    DEFAULT_SYNC_TTL = 3600   # 1h
    MAX_CHAT_TURNS = 20

    def __init__(self, client: redis.Redis):
        self.client = client

    async def get(self, key: str) -> str | None:
        return await self.client.get(key)

    async def set(self, key: str, value: str, ttl: int | None = None) -> None:
        if ttl:
            await self.client.set(key, value, ex=ttl)
        else:
            await self.client.set(key, value)

    async def delete(self, key: str) -> None:
        await self.client.delete(key)

    async def get_json(self, key: str) -> Any | None:
        raw = await self.get(key)
        return json.loads(raw) if raw else None

    async def set_json(self, key: str, value: Any, ttl: int | None = None) -> None:
        await self.set(key, json.dumps(value, default=str), ttl=ttl)

    # ---------- Sync status helpers ----------

    async def get_sync_status(self) -> dict | None:
        return await self.get_json(self.SYNC_STATUS_KEY)

    async def set_sync_status(self, status: dict, ttl: int | None = None) -> None:
        await self.set_json(self.SYNC_STATUS_KEY, status, ttl=ttl or self.DEFAULT_SYNC_TTL)

    # ---------- Sync cancellation flag (gap 8) ----------

    async def request_sync_cancel(self, ttl: int = 600) -> None:
        await self.set(self.SYNC_CANCEL_KEY, "1", ttl=ttl)

    async def sync_cancel_requested(self) -> bool:
        return await self.get(self.SYNC_CANCEL_KEY) is not None

    async def clear_sync_cancel(self) -> None:
        await self.delete(self.SYNC_CANCEL_KEY)

    # ---------- Chat conversation helpers ----------

    def _chat_key(self, conversation_id: str) -> str:
        return f"{self.CHAT_PREFIX}{conversation_id}"

    async def get_conversation(self, conversation_id: str) -> list[dict]:
        history = await self.get_json(self._chat_key(conversation_id))
        return history if isinstance(history, list) else []

    async def append_to_conversation(
        self,
        conversation_id: str,
        message: dict,
        ttl: int | None = None,
    ) -> None:
        history = await self.get_conversation(conversation_id)
        history.append(message)
        # Keep at most MAX_CHAT_TURNS user/assistant pairs.
        limit = self.MAX_CHAT_TURNS * 2
        if len(history) > limit:
            history = history[-limit:]
        await self.set_json(self._chat_key(conversation_id), history, ttl=ttl or self.DEFAULT_CHAT_TTL)

    async def list_conversation_ids(self) -> list[str]:
        """Scan Redis for all chat:* keys and return their conversation IDs."""
        ids: list[str] = []
        async for raw in self.client.scan_iter(match=f"{self.CHAT_PREFIX}*", count=200):
            key = raw if isinstance(raw, str) else raw.decode("utf-8", errors="replace")
            if key.startswith(self.CHAT_PREFIX):
                ids.append(key[len(self.CHAT_PREFIX):])
        return ids

    async def delete_conversation(self, conversation_id: str) -> None:
        await self.delete(self._chat_key(conversation_id))

    # ---------- Health ----------

    async def ping(self) -> bool:
        try:
            return bool(await self.client.ping())
        except Exception:
            return False

    async def close(self) -> None:
        await self.client.aclose()
