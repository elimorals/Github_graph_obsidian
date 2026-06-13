import json
import uuid
from typing import Optional
from fastapi import APIRouter, Depends, HTTPException, Body
from pydantic import BaseModel
from sse_starlette.sse import EventSourceResponse
from sqlalchemy.ext.asyncio import AsyncSession

from app.dependencies import get_db_session, get_app_state, AppState
from app.services.chat_service import ChatService

router = APIRouter(prefix="/chat", tags=["chat"])


class ChatRequest(BaseModel):
    message: str
    conversation_id: Optional[str] = None
    filters: Optional[dict] = None


class QueryRequest(BaseModel):
    query: str
    top_k: int = 20
    namespace: Optional[str] = None
    filters: Optional[dict] = None


class SuggestRequest(BaseModel):
    repo_ids: list[uuid.UUID]
    goal: Optional[str] = None


@router.post("")
async def chat_endpoint(
    request: ChatRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)

    async def event_generator():
        async for chunk, conv_id in service.chat(
            message=request.message,
            conversation_id=request.conversation_id,
            filters=request.filters
        ):
            yield {
                "event": "message",
                "data": json.dumps({
                    "text": chunk,
                    "conversation_id": conv_id
                })
            }

    return EventSourceResponse(event_generator())


@router.post("/query")
async def query_repos(
    request: QueryRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    results = await service.query(
        query=request.query,
        top_k=request.top_k,
        namespace=request.namespace,
        filters=request.filters
    )
    return {"results": results}


@router.get("/conversations")
async def list_conversations(
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    return {"conversations": await service.list_conversations()}


@router.get("/conversations/{conversation_id}")
async def get_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    return await service.get_conversation(conversation_id)


@router.delete("/conversations/{conversation_id}")
async def delete_conversation(
    conversation_id: str,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    await service.delete_conversation(conversation_id)
    return {"status": "deleted", "id": conversation_id}


@router.post("/suggest")
async def suggest_ideas(
    request: SuggestRequest,
    db: AsyncSession = Depends(get_db_session),
    state: AppState = Depends(get_app_state)
):
    service = ChatService(db, state.rag, state.llm, state.cache)
    ideas = await service.suggest(
        repo_ids=request.repo_ids,
        goal=request.goal
    )
    return {"ideas": ideas}
