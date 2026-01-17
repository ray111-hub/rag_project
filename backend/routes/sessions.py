from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.supabase import (
    create_session,
    delete_session,
    list_sessions,
    list_messages,
    rename_session,
)

router = APIRouter()


class SessionCreateRequest(BaseModel):
    user_id: str = Field(..., description="Supabase user id")
    title: str = Field(..., min_length=1)


class SessionUpdateRequest(BaseModel):
    title: str = Field(..., min_length=1)


class SessionItem(BaseModel):
    id: str
    title: str
    created_at: str
    updated_at: str


class MessageItem(BaseModel):
    id: str
    role: str
    content: str
    sources: list | None
    created_at: str


@router.get("", response_model=list[SessionItem])
def get_sessions(user_id: str) -> list[SessionItem]:
    return list_sessions(user_id)


@router.post("", response_model=SessionItem)
def post_session(payload: SessionCreateRequest) -> SessionItem:
    try:
        return create_session(payload.user_id, payload.title)
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc


@router.patch("/{session_id}", response_model=SessionItem)
def patch_session(session_id: str, payload: SessionUpdateRequest) -> SessionItem:
    return rename_session(session_id, payload.title)


@router.delete("/{session_id}")
def remove_session(session_id: str) -> dict:
    try:
        delete_session(session_id)
        return {"status": "ok"}
    except ValueError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc


@router.get("/{session_id}/messages", response_model=list[MessageItem])
def get_messages(session_id: str) -> list[MessageItem]:
    return list_messages(session_id)
