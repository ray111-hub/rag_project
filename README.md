# RAG PDF Q&A App

A small RAG + CRUD app for PDFs: email login, PDF upload/ingest, Q&A with citations, and session management.

## Deployed URL & Access Instructions
- URL: https://8501-01keztv5hfm4t4mw8ascn3b9sy.cloudspaces.litng.ai/
- Access:
  1) Open the URL in a browser.
  2) Click **Sign Up** to create an account with your email and password.
  3) Log in with the same credentials.
  4) Choose the default `stats.pdf` or upload your own PDF.
  5) Ask questions in the chat input.

## Features
- Email login/registration (Supabase Auth)
- Upload PDF and ingest into vector store
- RAG Q&A with sources
- Session CRUD (create/list/delete)

## Tech Stack
- Frontend: Streamlit
- Backend: FastAPI
- Auth/DB: Supabase (Postgres + pgvector)
- Embedding/LLM: OpenAI-compatible (Qwen)

## Project Structure
```
backend/            FastAPI service
frontend/           Streamlit UI
db/                 SQL schema
scripts/            Ingest utilities
```

## Local Run

### 1) Install dependencies
```
pip install fastapi uvicorn streamlit requests unstructured-client pypdf
```

### 2) Environment variables
```bash
export SUPABASE_URL=...
export SUPABASE_ANON_KEY=...
export SUPABASE_SERVICE_ROLE_KEY=...

export OPENAI_API_KEY=...
export OPENAI_BASE_URL=...
export OPENAI_CHAT_MODEL=qwen3-max
export OPENAI_EMBEDDING_MODEL=qwen3-embedding-0.6b
export OPENAI_EMBEDDING_DIM=1024

export BACKEND_URL=http://localhost:8006
export SUPABASE_URL=...
export SUPABASE_ANON_KEY=...
```

### 3) Initialize database
Run in Supabase SQL Editor:
```
db/schema.sql
```

### 4) Ingest data (optional)
```
PYTHONPATH=/teamspace/studios/this_studio \
python /teamspace/studios/this_studio/scripts/ingest.py --pdf /teamspace/studios/this_studio/stats.pdf
```

### 5) Start backend
```
PYTHONPATH=/teamspace/studios/this_studio \
uvicorn backend.app:app --host 0.0.0.0 --port 8006
```

### 6) Start frontend
```
streamlit run /teamspace/studios/this_studio/frontend/app.py \
  --server.port 8501 --server.address 0.0.0.0
```

## Deployment (Lightning)
- Configure secrets: `SUPABASE_URL` `SUPABASE_ANON_KEY` `SUPABASE_SERVICE_ROLE_KEY` `OPENAI_API_KEY` `OPENAI_BASE_URL`
- Frontend start command:
```
BACKEND_URL=http://localhost:8006 streamlit run /teamspace/studios/this_studio/frontend/app.py \
  --server.port 8501 --server.address 0.0.0.0
```
- Backend start command:
```
nohup env PYTHONPATH=/teamspace/studios/this_studio \
uvicorn backend.app:app --host 0.0.0.0 --port 8006 \
> /teamspace/studios/this_studio/uvicorn.log 2>&1 &
```

## Config & Secrets
- `SUPABASE_URL` / `SUPABASE_ANON_KEY` / `SUPABASE_SERVICE_ROLE_KEY`
- `OPENAI_API_KEY` / `OPENAI_BASE_URL`
- `OPENAI_CHAT_MODEL` / `OPENAI_EMBEDDING_MODEL` / `OPENAI_EMBEDDING_DIM`

## Limitations
- PDF parsing quality depends on the parser and document quality
- Retrieval quality depends on embedding model quality
- MVP does not include strict RLS policies

## Teardown
- Delete Supabase project
- Remove Lightning instances and Secrets
- Revoke API keys
