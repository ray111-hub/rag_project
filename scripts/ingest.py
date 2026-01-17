import argparse
import collections
import json
import os
import shutil
import tempfile
import time
import urllib.parse
import urllib.request

from backend.settings import get_openai_config, get_supabase_config


def read_pdf_text(file_path: str) -> list[dict]:
    unstructured_key = os.getenv("UNSTRUCTURED_API_KEY")
    if unstructured_key:
        try:
            from unstructured_client import UnstructuredClient
            from unstructured_client.models.operations import (
                CreateJobRequest,
                DownloadJobOutputRequest,
            )
            from unstructured_client.models.shared import BodyCreateJob, InputFiles
        except Exception as exc:  # pragma: no cover - dependency fallback
            raise RuntimeError(
                "Missing dependency: unstructured-client. "
                "Install it with: pip install unstructured-client"
            ) from exc

        job_template_id = os.getenv("UNSTRUCTURED_JOB_TEMPLATE", "hi_res_and_enrichment")
        poll_interval = int(os.getenv("UNSTRUCTURED_POLL_INTERVAL", "10"))
        with tempfile.TemporaryDirectory() as temp_dir:
            input_dir = os.path.join(temp_dir, "input")
            output_dir = os.path.join(temp_dir, "output")
            os.makedirs(input_dir, exist_ok=True)
            os.makedirs(output_dir, exist_ok=True)
            input_path = os.path.join(input_dir, os.path.basename(file_path))
            shutil.copyfile(file_path, input_path)

            with UnstructuredClient(api_key_auth=unstructured_key) as client:
                files = [
                    InputFiles(
                        content=open(input_path, "rb"),
                        file_name=os.path.basename(input_path),
                        content_type="application/pdf",
                    )
                ]
                response = client.jobs.create_job(
                    request=CreateJobRequest(
                        body_create_job=BodyCreateJob(
                            request_data=json.dumps({"template_id": job_template_id}),
                            input_files=files,
                        )
                    )
                )
                job_id = response.job_information.id
                file_ids = response.job_information.input_file_ids

                while True:
                    job = client.jobs.get_job(request={"job_id": job_id}).job_information
                    if job.status in ("SCHEDULED", "IN_PROGRESS"):
                        time.sleep(poll_interval)
                        continue
                    if job.status != "COMPLETED":
                        raise RuntimeError(f"Unstructured job failed: {job.status}")
                    break

                elements = []
                for file_id in file_ids:
                    result = client.jobs.download_job_output(
                        request=DownloadJobOutputRequest(job_id=job_id, file_id=file_id)
                    )
                    output_path = os.path.join(output_dir, f"{file_id}.json")
                    with open(output_path, "w") as handle:
                        json.dump(result.any, handle, ensure_ascii=False)
                    elements.extend(result.any or [])

        by_page: dict[int, list[str]] = collections.defaultdict(list)
        for element in elements:
            text = (element.get("text") or "").strip()
            if not text:
                continue
            page_number = element.get("metadata", {}).get("page_number", 1)
            try:
                page_index = int(page_number) - 1
            except (TypeError, ValueError):
                page_index = 0
            by_page[page_index].append(text)
        pages = []
        for page_index in sorted(by_page.keys()):
            pages.append(
                {
                    "page": page_index,
                    "text": "\n\n".join(by_page[page_index]),
                }
            )
        return pages

    try:
        from pypdf import PdfReader
    except Exception as exc:  # pragma: no cover - dependency fallback
        raise RuntimeError(
            "Missing dependency: pypdf. Install it with: pip install pypdf"
        ) from exc

    reader = PdfReader(file_path)
    pages = []
    for page_index, page in enumerate(reader.pages):
        text = page.extract_text() or ""
        pages.append({"page": page_index, "text": text})
    return pages


def chunk_text(text: str, chunk_size: int, overlap: int) -> list[str]:
    if chunk_size <= 0:
        return [text]
    chunks = []
    start = 0
    length = len(text)
    while start < length:
        end = min(start + chunk_size, length)
        chunk = text[start:end]
        if chunk.strip():
            chunks.append(chunk)
        if end == length:
            break
        start = max(end - overlap, 0)
    return chunks


def make_parents(pages: list[dict], parent_size: int, parent_overlap: int) -> list[dict]:
    parents = []
    buffer = ""
    buffer_pages = []
    for page in pages:
        text = page["text"].strip()
        if not text:
            continue
        if buffer:
            buffer += "\n\n" + text
        else:
            buffer = text
        buffer_pages.append(page["page"])
        if len(buffer) >= parent_size:
            parents.append(
                {
                    "content": buffer,
                    "pages": buffer_pages[:],
                }
            )
            overlap_text = buffer[-parent_overlap:] if parent_overlap else ""
            buffer = overlap_text
            buffer_pages = buffer_pages[-1:] if buffer_pages else []
    if buffer.strip():
        parents.append({"content": buffer, "pages": buffer_pages})
    return parents


def supabase_request(method: str, path: str, api_key: str, payload: dict | list | None):
    cfg = get_supabase_config()
    url = f"{cfg['url'].rstrip('/')}/rest/v1/{path.lstrip('/')}"
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return resp.status, json.loads(raw or "[]")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        raise RuntimeError(f"Supabase HTTP {exc.code}: {body}") from exc


def create_document(title: str, source: str | None, user_id: str | None = None) -> str:
    cfg = get_supabase_config()
    payload = {"title": title, "source": source}
    if user_id:
        payload["user_id"] = user_id
    status, data = supabase_request(
        "POST",
        "documents",
        cfg["service_role_key"],
        payload,
    )
    if status >= 300:
        raise RuntimeError(f"Create document failed: {status} {data}")
    return data[0]["id"]


def embed_texts(texts: list[str]) -> list[list[float]]:
    openai_cfg = get_openai_config()
    url = (openai_cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
    url = f"{url}/embeddings"
    headers = {
        "Authorization": f"Bearer {openai_cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": openai_cfg["embedding_model"] or "text-embedding-3-small",
        "input": texts,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
        body = json.loads(raw)
    return [item["embedding"] for item in body["data"]]


def insert_chunks(rows: list[dict]) -> None:
    cfg = get_supabase_config()
    status, data = supabase_request(
        "POST",
        "chunks",
        cfg["service_role_key"],
        rows,
    )
    if status >= 300:
        raise RuntimeError(f"Insert chunks failed: {status} {data}")


def ingest_pdf(file_path: str, user_id: str | None = None) -> None:
    openai_cfg = get_openai_config()
    parent_size = int(os.getenv("PARENT_CHUNK_SIZE", "5000"))
    parent_overlap = int(os.getenv("PARENT_CHUNK_OVERLAP", "300"))
    child_size = int(os.getenv("CHILD_CHUNK_SIZE", "1200"))
    child_overlap = int(os.getenv("CHILD_CHUNK_OVERLAP", "120"))
    batch_size = int(os.getenv("EMBED_BATCH_SIZE", "512"))
    rate_limit_sleep = float(os.getenv("RATE_LIMIT_SLEEP", "0"))

    pages = read_pdf_text(file_path)
    title = os.path.basename(file_path)
    document_id = create_document(title=title, source=file_path, user_id=user_id)

    parents = make_parents(pages, parent_size, parent_overlap)
    print(f"Parents: {len(parents)}")

    embedding_dim = None

    for parent_index, parent in enumerate(parents):
        parent_row = {
            "document_id": document_id,
            "parent_id": None,
            "page": parent["pages"][0] if parent["pages"] else None,
            "section_title": None,
            "content": parent["content"],
            "embedding": None,
            "token_count": len(parent["content"]),
        }
        cfg = get_supabase_config()
        status, parent_data = supabase_request(
            "POST",
            "chunks",
            cfg["service_role_key"],
            parent_row,
        )
        if status >= 300:
            raise RuntimeError(f"Insert parent failed: {status} {parent_data}")
        parent_id = parent_data[0]["id"]

        child_chunks = chunk_text(parent["content"], child_size, child_overlap)
        for start in range(0, len(child_chunks), batch_size):
            batch = child_chunks[start : start + batch_size]
            embeddings = embed_texts(batch)
            if embeddings and embedding_dim is None:
                embedding_dim = len(embeddings[0])
                expected_dim = openai_cfg["embedding_dim"]
                if embedding_dim != expected_dim:
                    raise RuntimeError(
                        "Embedding dimension mismatch: "
                        f"got {embedding_dim}, expected {expected_dim}. "
                        "Update OPENAI_EMBEDDING_DIM and the Supabase "
                        "chunks.embedding vector dimension."
                    )
            rows = []
            for idx, chunk_text_value in enumerate(batch):
                rows.append(
                    {
                        "document_id": document_id,
                        "parent_id": parent_id,
                        "page": parent["pages"][0] if parent["pages"] else None,
                        "section_title": None,
                        "content": chunk_text_value,
                        "embedding": embeddings[idx],
                        "token_count": len(chunk_text_value),
                    }
                )
            insert_chunks(rows)
        print(
            f"Ingested parent {parent_index + 1}/{len(parents)} with "
            f"{len(child_chunks)} children"
        )
        if rate_limit_sleep > 0:
            time.sleep(rate_limit_sleep)

    print("Done", {"document_id": document_id, "parents": len(parents)})
    print("Embedding dim used:", openai_cfg["embedding_dim"])


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--pdf", required=True)
    args = parser.parse_args()
    ingest_pdf(args.pdf)


if __name__ == "__main__":
    main()
