import os
import tempfile

from fastapi import APIRouter, File, Form, UploadFile
from pydantic import BaseModel

from backend.services.supabase import list_documents
from scripts.ingest import ingest_pdf

router = APIRouter()


class DocumentItem(BaseModel):
    id: str
    title: str
    source: str | None
    created_at: str


@router.get("", response_model=list[DocumentItem])
def get_documents(user_id: str) -> list[DocumentItem]:
    return list_documents(user_id)


@router.post("/upload", response_model=DocumentItem)
def upload_document(user_id: str = Form(...), file: UploadFile = File(...)) -> DocumentItem:
    temp_dir = tempfile.mkdtemp(prefix="doc_upload_")
    temp_path = os.path.join(temp_dir, file.filename)
    try:
        contents = file.file.read()
        with open(temp_path, "wb") as temp_file:
            temp_file.write(contents)
        ingest_pdf(temp_path, user_id=user_id)
        documents = list_documents(user_id)
        for item in documents:
            if item["title"] == file.filename:
                return item
        return documents[0]
    finally:
        try:
            if os.path.exists(temp_path):
                os.remove(temp_path)
            os.rmdir(temp_dir)
        except OSError:
            pass
