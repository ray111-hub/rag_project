from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from backend.services.rag import answer_question

router = APIRouter()


class ChatRequest(BaseModel):
    user_id: str = Field(..., description="Supabase user id")
    session_id: str | None = Field(None, description="Existing session id")
    document_id: str | None = Field(None, description="Selected document id")
    question: str = Field(..., min_length=1)


class SourceItem(BaseModel):
    chunk_id: str
    page: int | None
    content: str


class ChatResponse(BaseModel):
    session_id: str
    answer: str
    sources: list[SourceItem]


@router.post("", response_model=ChatResponse)
def chat(request: ChatRequest) -> ChatResponse:
    try:
        return answer_question(
            user_id=request.user_id,
            session_id=request.session_id,
            document_id=request.document_id,
            question=request.question,
        )
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
