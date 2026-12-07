
begin;

-- создание схемы
create schema if not exists linguaflow;


-- пользователи
create table if not exists linguaflow.users (
    id integer generated always as identity primary key,
    username varchar(50) not null unique,
    email varchar(255) not null unique,
    password_hash text not null,
    role varchar(20) not null default 'user',
    created_at timestamp with time zone not null default now(),

    check (role in ('user', 'admin'))
);


-- справочник языков
create table if not exists linguaflow.languages (
    id integer generated always as identity primary key,
    name varchar(100) not null unique,
    code varchar(10) not null unique
);


-- коллекции слов
create table if not exists linguaflow.collections (
    id integer generated always as identity primary key,

    user_id integer not null
        references linguaflow.users(id) on delete cascade,

    language_id integer not null
        references linguaflow.languages(id) on delete restrict,

    name varchar(100) not null,
    description text,
    created_at timestamp with time zone not null default now(),

    unique (user_id, language_id, name)
);


-- иностранные слова
create table if not exists linguaflow.words (
    id integer generated always as identity primary key,

    collection_id integer not null
        references linguaflow.collections(id) on delete cascade,

    original varchar(255) not null,
    translation varchar(255) not null,
    example text,
    created_at timestamp with time zone not null default now(),

    unique (collection_id, original, translation)
);


-- прогресс изучения слов
create table if not exists linguaflow.word_progress (
    id integer generated always as identity primary key,

    word_id integer not null unique
        references linguaflow.words(id) on delete cascade,

    repetition_count integer not null default 0,
    interval_days integer not null default 0,
    next_review timestamp with time zone not null default now(),
    last_review timestamp with time zone,

    check (repetition_count >= 0),
    check (interval_days >= 0)
);


-- история повторений
create table if not exists linguaflow.review_history (
    id integer generated always as identity primary key,

    word_id integer not null
        references linguaflow.words(id) on delete cascade,

    is_correct boolean not null,
    reviewed_at timestamp with time zone not null default now()
);


-- сессии пользователей
create table if not exists linguaflow.sessions (
    id integer generated always as identity primary key,

    user_id integer not null
        references linguaflow.users(id) on delete cascade,

    token_hash text not null unique,
    created_at timestamp with time zone not null default now(),
    expires_at timestamp with time zone not null,

    check (expires_at > created_at)
);


-- индексы для ускорения запросов
create index if not exists idx_collections_language_id
    on linguaflow.collections(language_id);

create index if not exists idx_progress_next_review
    on linguaflow.word_progress(next_review);

create index if not exists idx_history_word_id
    on linguaflow.review_history(word_id);

create index if not exists idx_sessions_user_id
    on linguaflow.sessions(user_id);

commit;

