from openai import AsyncOpenAI


class EmbeddingsClient:
    def __init__(self, openai_client: AsyncOpenAI, model: str, dimensions: int):
        self.client = openai_client
        self.model = model
        self.dimensions = dimensions

    async def generate(self, texts: list[str]) -> list[list[float]]:
        response = await self.client.embeddings.create(
            model=self.model,
            input=texts,
            dimensions=self.dimensions,
        )
        return [item.embedding for item in response.data]
