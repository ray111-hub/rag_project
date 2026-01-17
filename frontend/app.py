import os
import json
import time

import requests
import streamlit as st


BACKEND_URL = os.getenv("BACKEND_URL", "http://localhost:8006")
SUPABASE_URL = os.getenv("SUPABASE_URL")
SUPABASE_ANON_KEY = os.getenv("SUPABASE_ANON_KEY")


def get_sessions(user_id: str) -> list[dict]:
    resp = requests.get(f"{BACKEND_URL}/sessions", params={"user_id": user_id}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def create_session(user_id: str, title: str) -> dict:
    resp = requests.post(
        f"{BACKEND_URL}/sessions",
        json={"user_id": user_id, "title": title},
        timeout=30,
    )
    resp.raise_for_status()
    return resp.json()


def delete_session(session_id: str) -> None:
    resp = requests.delete(f"{BACKEND_URL}/sessions/{session_id}", timeout=30)
    resp.raise_for_status()


def ask_question(
    user_id: str, session_id: str | None, document_id: str | None, question: str
) -> dict:
    payload = {
        "user_id": user_id,
        "session_id": session_id,
        "document_id": document_id,
        "question": question,
    }
    resp = requests.post(f"{BACKEND_URL}/chat", json=payload, timeout=120)
    resp.raise_for_status()
    return resp.json()


def get_messages(session_id: str) -> list[dict]:
    resp = requests.get(
        f"{BACKEND_URL}/sessions/{session_id}/messages", timeout=30
    )
    resp.raise_for_status()
    data = resp.json()
    # #region agent log
    with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
        log_file.write(
            json.dumps(
                {
                    "sessionId": "debug-session",
                    "runId": "run1",
                    "hypothesisId": "H5",
                    "location": "frontend/app.py:get_messages",
                    "message": "Messages loaded",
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


def ensure_state() -> None:
    st.session_state.setdefault("messages", [])
    st.session_state.setdefault("sessions", [])
    st.session_state.setdefault("active_session_id", None)
    st.session_state.setdefault("documents", [])
    st.session_state.setdefault("active_document_id", None)
    st.session_state.setdefault("user", None)
    st.session_state.setdefault("access_token", None)
    st.session_state.setdefault("auth_mode", "login")
    st.session_state.setdefault("last_session_id", None)


def supabase_login(email: str, password: str, is_signup: bool) -> dict:
    if not SUPABASE_URL or not SUPABASE_ANON_KEY:
        raise RuntimeError("Missing SUPABASE_URL or SUPABASE_ANON_KEY")
    endpoint = f"{SUPABASE_URL.rstrip('/')}/auth/v1"
    headers = {"apikey": SUPABASE_ANON_KEY, "Content-Type": "application/json"}
    payload = {"email": email, "password": password}
    if is_signup:
        resp = requests.post(f"{endpoint}/signup", json=payload, headers=headers, timeout=30)
    else:
        resp = requests.post(
            f"{endpoint}/token?grant_type=password", json=payload, headers=headers, timeout=30
        )
    resp.raise_for_status()
    return resp.json()


def list_documents(user_id: str) -> list[dict]:
    resp = requests.get(f"{BACKEND_URL}/documents", params={"user_id": user_id}, timeout=30)
    resp.raise_for_status()
    return resp.json()


def upload_document(user_id: str, file) -> dict:
    data = {"user_id": user_id}
    files = {"file": (file.name, file.getvalue(), "application/pdf")}
    resp = requests.post(f"{BACKEND_URL}/documents/upload", data=data, files=files, timeout=600)
    resp.raise_for_status()
    return resp.json()


def main() -> None:
    st.set_page_config(page_title="RAG Chat", layout="wide")
    ensure_state()

    st.title("RAG Q&A")

    if not st.session_state["user"]:
        mode = st.session_state["auth_mode"]
        if mode == "login":
            st.subheader("Login")
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Login") and email and password:
                    try:
                        data = supabase_login(email, password, is_signup=False)
                        user = data.get("user") or {}
                        st.session_state["user"] = user
                        st.session_state["access_token"] = data.get("access_token")
                        st.success("Logged in")
                    except requests.RequestException as exc:
                        st.error(f"Login failed: {exc}")
            with col2:
                if st.button("Go to Sign Up"):
                    st.session_state["auth_mode"] = "signup"
                    st.rerun()
        else:
            st.subheader("Sign Up")
            email = st.text_input("Email")
            password = st.text_input("Password", type="password")
            col1, col2 = st.columns(2)
            with col1:
                if st.button("Create Account") and email and password:
                    try:
                        data = supabase_login(email, password, is_signup=True)
                        user = data.get("user") or {}
                        st.session_state["user"] = user
                        st.session_state["access_token"] = data.get("access_token")
                        st.success("Account created")
                    except requests.RequestException as exc:
                        st.error(f"Sign up failed: {exc}")
            with col2:
                if st.button("Back to Login"):
                    st.session_state["auth_mode"] = "login"
                    st.rerun()
        st.stop()

    user_id = st.session_state["user"]["id"]
    user_email = st.session_state["user"].get("email", "")

    with st.sidebar:
        st.header("User")
        if user_email:
            st.caption(user_email)
        else:
            st.caption(user_id)
        refresh = st.button("Refresh sessions")

        if refresh or not st.session_state["sessions"]:
            try:
                st.session_state["sessions"] = get_sessions(user_id)
                if refresh:
                    st.session_state["messages"] = []
                    st.session_state["active_session_id"] = None
                    st.session_state["last_session_id"] = None
            except requests.RequestException as exc:
                st.error(f"Failed to load sessions: {exc}")

        st.subheader("Sessions")
        session_options = [
            f"{item['title']} ({item['id'][:8]})" for item in st.session_state["sessions"]
        ]
        session_map = {
            f"{item['title']} ({item['id'][:8]})": item["id"]
            for item in st.session_state["sessions"]
        }
        selected_label = st.selectbox("Select session", session_options) if session_options else None
        if selected_label:
            st.session_state["active_session_id"] = session_map[selected_label]

        if st.button("New session"):
            try:
                session = create_session(user_id, "New session")
                st.session_state["sessions"] = [session] + st.session_state["sessions"]
                st.session_state["active_session_id"] = session["id"]
            except requests.RequestException as exc:
                st.error(f"Failed to create session: {exc}")

        if st.button("Delete session") and st.session_state["active_session_id"]:
            try:
                delete_session(st.session_state["active_session_id"])
                st.session_state["sessions"] = [
                    item for item in st.session_state["sessions"]
                    if item["id"] != st.session_state["active_session_id"]
                ]
                st.session_state["active_session_id"] = None
                st.session_state["messages"] = []
                st.session_state["last_session_id"] = None
            except requests.RequestException as exc:
                st.error(f"Failed to delete session: {exc}")

    st.subheader("Documents")
    if st.button("Refresh documents"):
        try:
            st.session_state["documents"] = list_documents(user_id)
        except requests.RequestException as exc:
            st.error(f"Failed to load documents: {exc}")

    if not st.session_state["documents"]:
        try:
            st.session_state["documents"] = list_documents(user_id)
        except requests.RequestException as exc:
            st.error(f"Failed to load documents: {exc}")

    doc_options = [
        f"{item['title']} ({item['id'][:8]})" for item in st.session_state["documents"]
    ]
    doc_map = {
        f"{item['title']} ({item['id'][:8]})": item["id"]
        for item in st.session_state["documents"]
    }
    selected_doc = st.selectbox("Select document", doc_options) if doc_options else None
    if selected_doc:
        st.session_state["active_document_id"] = doc_map[selected_doc]

    upload_file = st.file_uploader("Upload PDF", type=["pdf"])
    if upload_file is not None and st.button("Upload and ingest"):
        try:
            with st.spinner("Uploading and ingesting..."):
                doc = upload_document(user_id, upload_file)
            st.session_state["documents"] = [doc] + st.session_state["documents"]
            st.session_state["active_document_id"] = doc["id"]
            st.success("Uploaded and ingested")
        except requests.RequestException as exc:
            st.error(f"Upload failed: {exc}")

    st.subheader("Ask")
    if st.session_state["active_session_id"]:
        try:
            if st.session_state["last_session_id"] != st.session_state["active_session_id"]:
                st.session_state["messages"] = get_messages(
                    st.session_state["active_session_id"]
                )
                st.session_state["last_session_id"] = st.session_state["active_session_id"]
        except requests.RequestException as exc:
            st.error(f"Failed to load messages: {exc}")

    for message in st.session_state["messages"]:
        with st.chat_message(message["role"]):
            st.markdown(message["content"])
            # Sources hidden from UI per request

    question = st.chat_input("Ask about the PDF content")
    if question:
        st.session_state["messages"].append({"role": "user", "content": question})
        with st.chat_message("user"):
            st.markdown(question)
        try:
            with st.spinner("Waiting for answer..."):
                response = ask_question(
                    user_id,
                    st.session_state["active_session_id"],
                    st.session_state["active_document_id"],
                    question,
                )
            # #region agent log
            with open("/teamspace/studios/this_studio/.cursor/debug.log", "a", encoding="utf-8") as log_file:
                log_file.write(
                    json.dumps(
                        {
                            "sessionId": "debug-session",
                            "runId": "run2",
                            "hypothesisId": "H9",
                            "location": "frontend/app.py:ask_question",
                            "message": "Chat response",
                            "data": {
                                "response_session_id": response.get("session_id"),
                                "sources_count": len(response.get("sources", [])),
                                "sample_source": response.get("sources", [None])[0],
                            },
                            "timestamp": int(time.time() * 1000),
                        }
                    )
                    + "\n"
                )
            # #endregion
            st.session_state["active_session_id"] = response["session_id"]
            st.session_state["last_session_id"] = response["session_id"]
            st.session_state["messages"].append(
                {
                    "role": "assistant",
                    "content": response["answer"],
                    "sources": response["sources"],
                }
            )
            st.rerun()
        except requests.RequestException as exc:
            st.error(f"Request failed: {exc}")

    st.divider()


if __name__ == "__main__":
    main()
