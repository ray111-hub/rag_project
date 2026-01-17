from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from backend.routes import chat, documents, sessions


def create_app() -> FastAPI:
    app = FastAPI(title="RAG Backend")

    app.add_middleware(
        CORSMiddleware,
        allow_origins=["*"],
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    app.include_router(chat.router, prefix="/chat", tags=["chat"])
    app.include_router(sessions.router, prefix="/sessions", tags=["sessions"])
    app.include_router(documents.router, prefix="/documents", tags=["documents"])

    return app


app = create_app()
