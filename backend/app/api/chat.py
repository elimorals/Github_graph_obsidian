import json
import uuid
from typing import Optional

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from pydantic import BaseModel, Field
from sqlalchemy.ext.asyncio import AsyncSession
from sse_starlette.sse import EventSourceResponse

from app.core.rate_limit_api import api_limiter
from app.dependencies import get_db_session, get_app_state, AppState
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


# Bodies use Pydantic Field constraints (gap 7). The limits are deliberately
# generous for normal use but block obvious abuse (1MB prompts, 10k items).

class ChatRequest(BaseModel):
    message: str = Field(..., min_length=1, max_length=4000)
    conversation_id: Optional[str] = Field(None, max_length=64)
    filters: Optional[dict] = None
    use_rerank: bool = True


class QueryRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=1000)
    top_k: int = Field(20, ge=1, le=100)
    namespace: Optional[str] = Field(None, max_length=64)
    filters: Optional[dict] = None


class SuggestRequest(BaseModel):
    repo_ids: list[uuid.UUID] = Field(..., min_length=1, max_length=50)
    goal: Optional[str] = Field(None, max_length=500)


@router.post("")
@api_limiter.limit("30/minute")
async def chat_endpoint(
    request: Request,
    body: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)

    async def event_generator():
        async for chunk, conv_id in service.chat(
            message=body.message,
            conversation_id=body.conversation_id,
            filters=body.filters,
            use_rerank=body.use_rerank,
        ):
            yield {
                "event": "message",
                "data": json.dumps(
                    {"text": chunk, "conversation_id": conv_id}
                ),
            }

    return EventSourceResponse(event_generator())


@router.post("/query")
@api_limiter.limit("60/minute")
async def query_repos(
    request: Request,
    body: QueryRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    results = await service.query(
        query=body.query,
        top_k=body.top_k,
        namespace=body.namespace,
        filters=body.filters,
    )
    return {"results": results}


@router.get("/conversations")
@api_limiter.limit("60/minute")
async def list_conversations(
    request: Request,
    search: str | None = Query(None, max_length=200),
    limit: int = Query(50, ge=1, le=200),
    offset: int = Query(0, ge=0),
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    return await service.list_conversations(
        search=search, limit=limit, offset=offset
    )


@router.get("/conversations/{conversation_id}")
@api_limiter.limit("60/minute")
async def get_conversation(
    request: Request,
    conversation_id: str,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    return await service.get_conversation(conversation_id)


@router.delete("/conversations/{conversation_id}")
@api_limiter.limit("30/minute")
async def delete_conversation(
    request: Request,
    conversation_id: str,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    await service.delete_conversation(conversation_id)
    return {"status": "deleted", "id": conversation_id}


@router.post("/suggest")
@api_limiter.limit("10/minute")
async def suggest_ideas(
    request: Request,
    body: SuggestRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state),
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    ideas = await service.suggest(repo_ids=body.repo_ids, goal=body.goal)
    return {"ideas": ideas}
