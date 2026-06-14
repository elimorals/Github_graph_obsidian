import asyncio
from openai import AsyncOpenAI


DEFAULT_EMBED_TIMEOUT = 30.0


class EmbeddingsClient:
    def __init__(self, openai_client: AsyncOpenAI, model: str, dimensions: int):
        self.client = openai_client
        self.model = model
        self.dimensions = dimensions

    async def generate(
        self,
        texts: list[str],
        timeout: float = DEFAULT_EMBED_TIMEOUT,
    ) -> list[list[float]]:
        response = await asyncio.wait_for(
            self.client.embeddings.create(
                model=self.model,
                input=texts,
                dimensions=self.dimensions,
            ),
            timeout=timeout,
        )
        return [item.embedding for item in response.data]
