import json
import urllib.parse
import urllib.request
import time

from backend.settings import get_supabase_config


def _request(method: str, path: str, payload: dict | None = None) -> list[dict]:
    cfg = get_supabase_config()
    api_key = cfg["service_role_key"] or cfg["anon_key"]
    url = f"{cfg['url'].rstrip('/')}/rest/v1/{path.lstrip('/')}"
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
        "Prefer": "return=representation",
    }
    data = json.dumps(payload).encode("utf-8") if payload else None
    req = urllib.request.Request(url, data=data, headers=headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=30) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw or "[]")
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8")
        raise RuntimeError(f"Supabase HTTP {exc.code}: {body}") from exc


def list_sessions(user_id: str) -> list[dict]:
    query = urllib.parse.urlencode({"user_id": f"eq.{user_id}", "order": "updated_at.desc"})
    return _request("GET", f"sessions?{query}")


def create_session(user_id: str, title: str) -> dict:
    items = _request("POST", "sessions", {"user_id": user_id, "title": title})
    if not items:
        raise ValueError("Failed to create session")
    return items[0]


def rename_session(session_id: str, title: str) -> dict:
    query = urllib.parse.urlencode({"id": f"eq.{session_id}"})
    items = _request("PATCH", f"sessions?{query}", {"title": title})
    if not items:
        raise ValueError("Session not found")
    return items[0]


def delete_session(session_id: str) -> None:
    query = urllib.parse.urlencode({"id": f"eq.{session_id}"})
    items = _request("DELETE", f"sessions?{query}")
    if not items:
        raise ValueError("Session not found")


def insert_message(session_id: str, role: str, content: str, sources: list[dict]) -> None:
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run2",
                    "hypothesisId": "H7",
                    "location": "supabase.py:insert_message",
                    "message": "Insert message",
                    "data": {
                        "session_id": session_id,
                        "role": role,
                        "sources_count": len(sources),
                        "sample_source": sources[0] if sources else None,
                        "sample_similarity_type": type(sources[0].get("similarity")).__name__
                        if sources
                        else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    _request(
        "POST",
        "messages",
        {
            "session_id": session_id,
            "role": role,
            "content": content,
            "sources": sources,
        },
    )


def list_messages(session_id: str) -> list[dict]:
    query = urllib.parse.urlencode(
        {"session_id": f"eq.{session_id}", "order": "created_at.asc"}
    )
    data = _request("GET", f"messages?{query}")
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H6",
                    "location": "supabase.py:list_messages",
                    "message": "Messages fetched",
                    "data": {
                        "session_id": session_id,
                        "message_count": len(data),
                        "sample_sources_type": type(data[0].get("sources")).__name__ if data else None,
                        "sample_sources_value": data[0].get("sources") if data else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    return data


def match_chunks_hybrid(
    query_text: str,
    query_embedding: list[float],
    top_k: int,
    document_id: str | None = None,
) -> list[dict]:
    cfg = get_supabase_config()
    api_key = cfg["service_role_key"] or cfg["anon_key"]
    rpc_url = f"{cfg['url'].rstrip('/')}/rest/v1/rpc/match_chunks_hybrid"
    headers = {
        "apikey": api_key,
        "Authorization": f"Bearer {api_key}",
        "Content-Type": "application/json",
    }
    payload = {
        "query_text": query_text,
        "query_embedding": query_embedding,
        "match_count": top_k,
        "p_document_id": document_id,
    }
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(rpc_url, data=data, headers=headers, method="POST")
    with urllib.request.urlopen(req, timeout=30) as resp:
        raw = resp.read().decode("utf-8")
    data = json.loads(raw or "[]")
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H1",
                    "location": "supabase.py:match_chunks_hybrid",
                    "message": "RPC result",
                    "data": {
                        "count": len(data),
                        "has_similarity": any("similarity" in item for item in data),
                        "sample": data[0] if data else None,
                    },
                    "timestamp": int(time.time() * 1000),
                }
            )
            + "\n"
        )
    # #endregion
    return data


def fetch_parents(parent_ids: list[str]) -> list[dict]:
    if not parent_ids:
        return []
    query = urllib.parse.urlencode({"id": f"in.({','.join(parent_ids)})"})
    return _request("GET", f"chunks?{query}")


def list_documents(user_id: str) -> list[dict]:
    query = urllib.parse.urlencode(
        {"or": f"(user_id.eq.{user_id},user_id.is.null)", "order": "created_at.desc"}
    )
    return _request("GET", f"documents?{query}")
