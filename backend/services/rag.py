import json
import urllib.parse
import urllib.request
import time

from backend.settings import get_openai_config
from backend.services.supabase import (
    create_session,
    fetch_parents,
    insert_message,
    list_messages,
    match_chunks_hybrid,
)


def _embed_query(text: str) -> list[float]:
    cfg = get_openai_config()
    url = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
    url = f"{url}/embeddings"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    payload = {
        "model": cfg["embedding_model"] or "text-embedding-3-small",
        "input": text,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=60) as resp:
        raw = resp.read().decode("utf-8")
    body = json.loads(raw)
    return body["data"][0]["embedding"]


def _search_children(
    question: str,
    query_embedding: list[float],
    top_k: int = 3,
    document_id: str | None = None,
) -> list[dict]:
    return match_chunks_hybrid(question, query_embedding, top_k, document_id)


def _generate_answer(question: str, sources: list[dict], history: list[dict]) -> str:
    cfg = get_openai_config()
    url = (cfg["base_url"] or "https://api.openai.com/v1").rstrip("/")
    url = f"{url}/chat/completions"
    headers = {
        "Authorization": f"Bearer {cfg['api_key']}",
        "Content-Type": "application/json",
    }
    context_blocks = []
    for item in sources:
        page = item.get("page")
        label = f"page {page + 1}" if isinstance(page, int) else "page ?"
        context_blocks.append(f"[{label}] {item.get('content')}")
    history_lines = []
    for item in history:
        role = "用户" if item.get("role") == "user" else "助手"
        history_lines.append(f"{role}: {item.get('content')}")
    prompt = (
        "你是一个数学助教。请根据提供的教材内容，回答用户问题，"
        "要求：\n"
        "- 引用内容的实际页码，只要引用内容，一定要标出引用内容的页码。\n"
        "- 原文引用 必须来自提供的教材内容，请引用其中用于回答的关键的部分，不要长篇大论的引用。（可以引用1个或多个，看情况你自己把握）\n"
        "- 回答用户的问题。\n\n"
        "注意：如果用户的问题无法从提供的教材内容中找到答案，也请尽量回答。如果可以从教材内容中找到部分答案，请引用教材内容中的答案回答用户的问题。\n\n"
        "对话历史:\n"
        f"{'\n'.join(history_lines)}\n\n"
        "相关的教材内容:\n"
        f"{'\n\n'.join(context_blocks)}\n\n"
        f"用户的问题: {question}"
    )
    payload = {
        "model": cfg["chat_model"],
        "messages": [
            {"role": "system", "content": "你是一个严谨的数学助教。"},
            {"role": "user", "content": prompt},
        ],
        "temperature": 0.2,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=90) as resp:
        raw = resp.read().decode("utf-8")
    body = json.loads(raw)
    return body["choices"][0]["message"]["content"]


def answer_question(
    user_id: str,
    session_id: str | None,
    question: str,
    document_id: str | None = None,
) -> dict:
    if not question.strip():
        raise ValueError("Question is required")

    if not session_id:
        session = create_session(user_id, question[:30])
        session_id = session["id"]

    embedding = _embed_query(question)
    children = _search_children(question, embedding, top_k=3, document_id=document_id)
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H2",
                    "location": "rag.py:answer_question",
                    "message": "Children retrieved",
                    "data": {
                        "child_count": len(children),
                        "child_sample": children[0] if children else None,
                        "document_id": document_id,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion

    parent_ids = []
    similarity_by_parent = {}
    for item in children:
        parent_id = item.get("parent_id")
        if not parent_id:
            continue
        similarity = item.get("similarity")
        if similarity is not None:
            prev = similarity_by_parent.get(parent_id)
            if prev is None or similarity > prev:
                similarity_by_parent[parent_id] = similarity
        if parent_id not in parent_ids:
            parent_ids.append(parent_id)
    parents = fetch_parents(parent_ids)
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H3",
                    "location": "rag.py:answer_question",
                    "message": "Parents fetched",
                    "data": {
                        "parent_ids": parent_ids,
                        "parent_count": len(parents),
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    parent_sources = []
    for item in parents:
        similarity = similarity_by_parent.get(item.get("id"))
        if similarity is None or similarity < 0.2:
            continue
        parent_sources.append(
            {
                "chunk_id": item.get("id"),
                "page": item.get("page"),
                "content": item.get("content"),
                "similarity": similarity,
            }
        )
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H4",
                    "location": "rag.py:answer_question",
                    "message": "Parent sources filtered",
                    "data": {
                        "filtered_count": len(parent_sources),
                        "filtered_sample": parent_sources[0] if parent_sources else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    history = list_messages(session_id)
    history_tail = history[-6:] if len(history) > 6 else history
    answer = _generate_answer(question, parent_sources, history_tail)
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run2",
                    "hypothesisId": "H8",
                    "location": "rag.py:answer_question",
                    "message": "Answer ready",
                    "data": {
                        "session_id": session_id,
                        "parent_sources_count": len(parent_sources),
                        "parent_sources_sample": parent_sources[0] if parent_sources else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    insert_message(session_id, "user", question, [])
    insert_message(session_id, "assistant", answer, parent_sources)
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run3",
                    "hypothesisId": "H10",
                    "location": "rag.py:answer_question",
                    "message": "Return payload",
                    "data": {
                        "session_id": session_id,
                        "sources_count": len(parent_sources),
                        "similarity_type": type(parent_sources[0].get("similarity")).__name__ if parent_sources else None,
                        "similarity_value": parent_sources[0].get("similarity") if parent_sources else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion

    return {"session_id": session_id, "answer": answer, "sources": parent_sources}
