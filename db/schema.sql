create extension if not exists pgcrypto;
create extension if not exists vector;

create table if not exists documents (
    id uuid primary key default gen_random_uuid(),
    user_id uuid,
    title text not null,
    source text,
    created_at timestamptz not null default now()
);

create table if not exists chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references documents(id) on delete cascade,
    parent_id uuid references chunks(id) on delete cascade,
    page int,
    section_title text,
    content text not null,
    embedding vector(1536),
    token_count int,
    created_at timestamptz not null default now()
);

create or replace function match_chunks(
    query_embedding vector,
    match_count int default 5
)
returns table (
    id uuid,
    content text,
    page int,
    similarity float
)
language sql
as $$
    select
        id,
        content,
        page,
        1 - (embedding <=> query_embedding) as similarity
    from chunks
    where embedding is not null
    order by embedding <=> query_embedding
    limit match_count;
$$;

create or replace function match_chunks_hybrid(
    query_text text,
    query_embedding vector,
    match_count int default 5,
    p_document_id uuid default null
)
returns table (
    id uuid,
    parent_id uuid,
    content text,
    page int,
    similarity float,
    score float
)
language sql
as $$
    with ranked as (
        select
            id,
            parent_id,
            content,
            page,
            greatest(0, 1 - (embedding <=> query_embedding)) as similarity,
            0.3 * ts_rank_cd(to_tsvector('simple', content), plainto_tsquery('simple', query_text)) +
            0.7 * greatest(0, 1 - (embedding <=> query_embedding)) as score
        from chunks
        where embedding is not null
          and (p_document_id is null or chunks.document_id = p_document_id)
    )
    select id, parent_id, content, page, similarity, score
    from ranked
    order by score desc
    limit match_count;
$$;

create index if not exists idx_documents_user_id on documents (user_id);

create table if not exists sessions (
    id uuid primary key default gen_random_uuid(),
    user_id uuid not null,
    title text not null,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists messages (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references sessions(id) on delete cascade,
    role text not null check (role in ('user', 'assistant')),
    content text not null,
    sources jsonb,
    created_at timestamptz not null default now()
);

create index if not exists idx_chunks_document_id on chunks (document_id);
create index if not exists idx_chunks_parent_id on chunks (parent_id);
create index if not exists idx_sessions_user_id on sessions (user_id);
create index if not exists idx_messages_session_id on messages (session_id);

create index if not exists idx_chunks_embedding
    on chunks using ivfflat (embedding vector_cosine_ops) with (lists = 100);
