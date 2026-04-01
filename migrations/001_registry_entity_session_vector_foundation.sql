begin;

create extension if not exists pgcrypto;
create extension if not exists vector;

-- ---------------------------------------------------------
-- Existing / retained legacy foundation
-- ---------------------------------------------------------

create table if not exists tasks (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'open',
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists conversations (
    id uuid primary key default gen_random_uuid(),
    session_name text,
    session_type text,
    source text,
    started_at timestamptz not null default now(),
    ended_at timestamptz,
    metadata jsonb not null default '{}'::jsonb,
    updated_at timestamptz not null default now()
);

create table if not exists conversation_segments (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid not null references conversations(id) on delete cascade,
    segment_index integer not null,
    topic text,
    summary text,
    raw_user_text text,
    raw_assistant_text text,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create unique index if not exists conversation_segments_conversation_segment_uidx
    on conversation_segments (conversation_id, segment_index);

create table if not exists memory_facts (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid references conversations(id) on delete set null,
    segment_id uuid references conversation_segments(id) on delete set null,
    fact_text text not null,
    fact_type text,
    confidence numeric,
    subject text,
    predicate text,
    object text,
    metadata jsonb not null default '{}'::jsonb,
    importance numeric,
    embedding vector(1536),
    created_at timestamptz not null default now()
);

create table if not exists memories (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid references conversations(id) on delete set null,
    segment_id uuid references conversation_segments(id) on delete set null,
    fact_id uuid references memory_facts(id) on delete set null,
    memory_kind text not null,
    content text not null,
    summary text,
    status text not null default 'active',
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now()
);

-- ---------------------------------------------------------
-- New operational collections from transition doc
-- ---------------------------------------------------------

create table if not exists projects (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'active',
    description text,
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists inbox_items (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'open',
    source text,
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists master_board_items (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    item_type text,
    status text not null default 'open',
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists reading_list_items (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'unread',
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists shopping_list_items (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'needed',
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists idea_items (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'active',
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists reminders (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'draft',
    due_at timestamptz,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists calendar_events (
    id uuid primary key default gen_random_uuid(),
    title text not null,
    status text not null default 'draft',
    starts_at timestamptz,
    ends_at timestamptz,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- ---------------------------------------------------------
-- Entity intelligence
-- ---------------------------------------------------------

create table if not exists entities (
    id uuid primary key default gen_random_uuid(),
    entity_type text not null,
    canonical_name text not null,
    display_name text,
    status text not null default 'active',
    description text,
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create unique index if not exists entities_entity_type_canonical_name_uidx
    on entities (entity_type, canonical_name);

create table if not exists entity_aliases (
    id uuid primary key default gen_random_uuid(),
    entity_id uuid not null references entities(id) on delete cascade,
    alias_text text not null,
    alias_type text,
    context_label text,
    is_primary boolean not null default false,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create table if not exists entity_relationships (
    id uuid primary key default gen_random_uuid(),
    from_entity_id uuid not null references entities(id) on delete cascade,
    relationship_type text not null,
    to_entity_id uuid not null references entities(id) on delete cascade,
    strength numeric,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    constraint entity_relationships_not_self_chk check (from_entity_id <> to_entity_id)
);

create unique index if not exists entity_relationships_unique_edge_uidx
    on entity_relationships (from_entity_id, relationship_type, to_entity_id);

create table if not exists entity_resolution_logs (
    id uuid primary key default gen_random_uuid(),
    session_log_id uuid,
    source_kind text not null,
    source_id uuid,
    raw_reference text not null,
    normalized_reference text not null,
    candidate_entities jsonb not null default '[]'::jsonb,
    chosen_entity_id uuid references entities(id) on delete set null,
    resolution_status text not null,
    confidence numeric,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

-- ---------------------------------------------------------
-- Registry + control
-- ---------------------------------------------------------

create table if not exists collection_registry (
    id uuid primary key default gen_random_uuid(),
    collection_name text not null unique,
    display_name text not null,
    description text,
    entity_type text,
    table_name text not null,
    primary_key_field text not null default 'id',
    default_fields jsonb not null default '[]'::jsonb,
    default_limit integer not null default 10,
    load_mode text not null default 'standard',
    load_priority integer not null default 100,
    snapshot_included boolean not null default false,
    voice_safe boolean not null default false,
    searchable boolean not null default true,
    vector_enabled boolean not null default false,
    editable_by_gpt_types jsonb not null default '[]'::jsonb,
    relationship_targets jsonb not null default '[]'::jsonb,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

create table if not exists session_logs (
    id uuid primary key default gen_random_uuid(),
    conversation_id uuid references conversations(id) on delete set null,
    gpt_type text not null,
    session_type text not null,
    closure_command text,
    snapshot_type text,
    snapshot_context jsonb not null default '{}'::jsonb,
    status text not null default 'open',
    started_at timestamptz not null default now(),
    ended_at timestamptz,
    metadata jsonb not null default '{}'::jsonb
);

create table if not exists session_memory_items (
    id uuid primary key default gen_random_uuid(),
    session_log_id uuid not null references session_logs(id) on delete cascade,
    memory_category text not null,
    content text not null,
    summary text,
    resolved_entity_ids jsonb not null default '[]'::jsonb,
    source_segment_ids jsonb not null default '[]'::jsonb,
    promoted_to_memory_id uuid references memories(id) on delete set null,
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(1536),
    created_at timestamptz not null default now()
);

create table if not exists action_batches (
    id uuid primary key default gen_random_uuid(),
    session_log_id uuid references session_logs(id) on delete set null,
    gpt_type text not null,
    status text not null default 'draft',
    proposed_at timestamptz not null default now(),
    confirmed_at timestamptz,
    applied_at timestamptz,
    undone_at timestamptz,
    summary text,
    metadata jsonb not null default '{}'::jsonb
);

create table if not exists action_operations (
    id uuid primary key default gen_random_uuid(),
    batch_id uuid not null references action_batches(id) on delete cascade,
    operation_index integer not null,
    collection_name text not null,
    record_id uuid,
    operation_type text not null,
    before_state jsonb,
    after_state jsonb,
    resolution_payload jsonb not null default '{}'::jsonb,
    status text not null default 'pending',
    error_message text,
    created_at timestamptz not null default now()
);

create unique index if not exists action_operations_batch_index_uidx
    on action_operations (batch_id, operation_index);

-- ---------------------------------------------------------
-- Link helpers
-- ---------------------------------------------------------

create table if not exists memory_fact_entities (
    id uuid primary key default gen_random_uuid(),
    fact_id uuid not null references memory_facts(id) on delete cascade,
    entity_id uuid not null references entities(id) on delete cascade,
    role text,
    created_at timestamptz not null default now(),
    constraint memory_fact_entities_fact_entity_uidx unique (fact_id, entity_id)
);

create table if not exists memory_entities (
    id uuid primary key default gen_random_uuid(),
    memory_id uuid not null references memories(id) on delete cascade,
    entity_id uuid not null references entities(id) on delete cascade,
    role text,
    created_at timestamptz not null default now(),
    constraint memory_entities_memory_entity_uidx unique (memory_id, entity_id)
);

create table if not exists segment_entities (
    id uuid primary key default gen_random_uuid(),
    segment_id uuid not null references conversation_segments(id) on delete cascade,
    entity_id uuid not null references entities(id) on delete cascade,
    role text,
    created_at timestamptz not null default now(),
    constraint segment_entities_segment_entity_uidx unique (segment_id, entity_id)
);

-- ---------------------------------------------------------
-- Updated_at trigger
-- ---------------------------------------------------------

create or replace function set_updated_at()
returns trigger
language plpgsql
as $$
begin
    new.updated_at = now();
    return new;
end;
$$;

drop trigger if exists set_updated_at_on_tasks on tasks;
create trigger set_updated_at_on_tasks before update on tasks for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_conversations on conversations;
create trigger set_updated_at_on_conversations before update on conversations for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_projects on projects;
create trigger set_updated_at_on_projects before update on projects for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_inbox_items on inbox_items;
create trigger set_updated_at_on_inbox_items before update on inbox_items for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_master_board_items on master_board_items;
create trigger set_updated_at_on_master_board_items before update on master_board_items for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_reading_list_items on reading_list_items;
create trigger set_updated_at_on_reading_list_items before update on reading_list_items for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_shopping_list_items on shopping_list_items;
create trigger set_updated_at_on_shopping_list_items before update on shopping_list_items for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_idea_items on idea_items;
create trigger set_updated_at_on_idea_items before update on idea_items for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_reminders on reminders;
create trigger set_updated_at_on_reminders before update on reminders for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_calendar_events on calendar_events;
create trigger set_updated_at_on_calendar_events before update on calendar_events for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_entities on entities;
create trigger set_updated_at_on_entities before update on entities for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_entity_relationships on entity_relationships;
create trigger set_updated_at_on_entity_relationships before update on entity_relationships for each row execute function set_updated_at();

drop trigger if exists set_updated_at_on_collection_registry on collection_registry;
create trigger set_updated_at_on_collection_registry before update on collection_registry for each row execute function set_updated_at();

-- ---------------------------------------------------------
-- Vector search functions
-- ---------------------------------------------------------

create or replace function match_memories(query_embedding vector(1536), match_count int default 5)
returns table (
    id uuid,
    content text,
    summary text,
    similarity float
)
language sql
stable
as $$
    select
        memories.id,
        memories.content,
        memories.summary,
        1 - (memories.embedding <=> query_embedding) as similarity
    from memories
    where memories.embedding is not null
    order by memories.embedding <=> query_embedding
    limit match_count;
$$;

create or replace function match_session_memory_items(query_embedding vector(1536), match_count int default 5)
returns table (
    id uuid,
    content text,
    summary text,
    similarity float
)
language sql
stable
as $$
    select
        session_memory_items.id,
        session_memory_items.content,
        session_memory_items.summary,
        1 - (session_memory_items.embedding <=> query_embedding) as similarity
    from session_memory_items
    where session_memory_items.embedding is not null
    order by session_memory_items.embedding <=> query_embedding
    limit match_count;
$$;

-- ---------------------------------------------------------
-- Registry seed
-- ---------------------------------------------------------

insert into collection_registry (
    collection_name, display_name, description, entity_type, table_name, primary_key_field,
    default_fields, default_limit, load_mode, load_priority, snapshot_included, voice_safe,
    searchable, vector_enabled, editable_by_gpt_types, relationship_targets, metadata
) values
('tasks','Tasks','Operational tasks.',null,'tasks','id','["id","title","status","metadata","created_at"]',25,'standard',20,true,true,true,false,'["action_gpt"]','[]','{"source":"seed"}'),
('projects','Projects','Project records.','project','projects','id','["id","title","status","description","metadata","created_at"]',10,'standard',30,true,true,true,true,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}'),
('inbox_items','Inbox Items','Quick capture inbox.',null,'inbox_items','id','["id","title","status","source","metadata","created_at"]',15,'standard',25,true,true,true,true,'["action_gpt"]','[]','{"source":"seed"}'),
('conversations','Conversations','Conversation roots.',null,'conversations','id','["id","session_name","session_type","started_at","ended_at","metadata"]',10,'standard',90,false,false,true,false,'["action_gpt"]','[]','{"source":"seed"}'),
('conversation_segments','Conversation Segments','Conversation topic blocks.',null,'conversation_segments','id','["id","conversation_id","segment_index","topic","summary","metadata","created_at"]',20,'standard',85,false,false,true,false,'["action_gpt"]','["conversations"]','{"source":"seed"}'),
('memory_facts','Memory Facts','Structured extracted facts.',null,'memory_facts','id','["id","conversation_id","segment_id","fact_text","fact_type","confidence","metadata","created_at"]',25,'standard',80,false,false,true,true,'["action_gpt"]','["conversations","conversation_segments"]','{"source":"seed"}'),
('memories','Memories','Durable memory items.',null,'memories','id','["id","conversation_id","segment_id","fact_id","memory_kind","content","summary","status","metadata","created_at"]',25,'standard',75,false,false,true,true,'["action_gpt"]','["conversations","conversation_segments","memory_facts"]','{"source":"seed"}'),
('reading_list_items','Reading List','Reading items.',null,'reading_list_items','id','["id","title","status","metadata","created_at"]',10,'standard',40,false,true,true,true,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}'),
('shopping_list_items','Shopping List','Shopping items.',null,'shopping_list_items','id','["id","title","status","metadata","created_at"]',10,'standard',40,false,true,true,false,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}'),
('idea_items','Idea Items','Ideas and deep dives.',null,'idea_items','id','["id","title","status","metadata","created_at"]',10,'standard',45,false,true,true,true,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}'),
('reminders','Reminders','Reminder objects.',null,'reminders','id','["id","title","status","due_at","metadata","created_at"]',10,'standard',35,true,true,true,false,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}'),
('calendar_events','Calendar Events','Calendar event objects.',null,'calendar_events','id','["id","title","status","starts_at","ends_at","metadata","created_at"]',10,'standard',35,true,true,true,false,'["action_gpt","schema_gpt"]','[]','{"source":"seed"}')
on conflict (collection_name) do update
set
    display_name = excluded.display_name,
    description = excluded.description,
    entity_type = excluded.entity_type,
    table_name = excluded.table_name,
    primary_key_field = excluded.primary_key_field,
    default_fields = excluded.default_fields,
    default_limit = excluded.default_limit,
    load_mode = excluded.load_mode,
    load_priority = excluded.load_priority,
    snapshot_included = excluded.snapshot_included,
    voice_safe = excluded.voice_safe,
    searchable = excluded.searchable,
    vector_enabled = excluded.vector_enabled,
    editable_by_gpt_types = excluded.editable_by_gpt_types,
    relationship_targets = excluded.relationship_targets,
    metadata = excluded.metadata,
    updated_at = now();

commit;
