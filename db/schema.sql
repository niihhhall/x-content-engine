-- X Content Engine: Neon Postgres schema
-- Apply with: psql "$DATABASE_URL" -f db/schema.sql
-- Embeddings: 384 dims, matching fastembed BAAI/bge-small-en-v1.5. Change EMBED_DIM in every vector column if the model changes.

CREATE EXTENSION IF NOT EXISTS vector;
CREATE EXTENSION IF NOT EXISTS pgcrypto;

-- ---------- Accounts and tweets ----------

CREATE TABLE IF NOT EXISTS accounts (
  id              BIGSERIAL PRIMARY KEY,
  x_user_id       TEXT UNIQUE,
  handle          TEXT NOT NULL UNIQUE,          -- without @
  display_name    TEXT,
  bio             TEXT,
  followers       INTEGER,
  following       INTEGER,
  tweet_count     INTEGER,
  role            TEXT NOT NULL DEFAULT 'candidate'
                  CHECK (role IN ('me','candidate','competitor','ignored')),
  niche_tags      TEXT[] DEFAULT '{}',
  avg_engagement  NUMERIC,                        -- engagement relative to followers
  source          TEXT,                           -- e.g. 'following_list', 'manual'
  last_scraped_at TIMESTAMPTZ,
  raw             JSONB,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE OR REPLACE VIEW competitors AS
  SELECT * FROM accounts WHERE role IN ('candidate','competitor','ignored');

CREATE TABLE IF NOT EXISTS tweets (
  id              BIGSERIAL PRIMARY KEY,
  tweet_id        TEXT NOT NULL UNIQUE,
  account_id      BIGINT NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
  kind            TEXT NOT NULL CHECK (kind IN ('post','thread','reply','quote','retweet','article')),
  text            TEXT NOT NULL,
  conversation_id TEXT,
  in_reply_to_id  TEXT,
  url             TEXT,
  lang            TEXT,
  created_at      TIMESTAMPTZ NOT NULL,
  likes           INTEGER DEFAULT 0,
  reposts         INTEGER DEFAULT 0,
  replies         INTEGER DEFAULT 0,
  quotes          INTEGER DEFAULT 0,
  bookmarks       INTEGER DEFAULT 0,
  views           INTEGER,
  raw             JSONB,
  scraped_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS tweets_account_created_idx ON tweets (account_id, created_at DESC);
CREATE INDEX IF NOT EXISTS tweets_text_fts_idx ON tweets USING GIN (to_tsvector('english', text));

CREATE TABLE IF NOT EXISTS tweet_metrics (
  id          BIGSERIAL PRIMARY KEY,
  tweet_id    TEXT NOT NULL REFERENCES tweets(tweet_id) ON DELETE CASCADE,
  captured_at TIMESTAMPTZ NOT NULL DEFAULT now(),
  checkpoint  TEXT CHECK (checkpoint IN ('1h','24h','7d','adhoc')),
  likes INTEGER, reposts INTEGER, replies INTEGER, quotes INTEGER,
  bookmarks INTEGER, views INTEGER, profile_clicks INTEGER
);

-- ---------- Voice ----------

CREATE TABLE IF NOT EXISTS voice_corpus (
  id         BIGSERIAL PRIMARY KEY,
  tweet_id   TEXT REFERENCES tweets(tweet_id) ON DELETE CASCADE,
  draft_id   BIGINT,                              -- set when an approved draft joins the corpus
  text       TEXT NOT NULL,
  kind       TEXT NOT NULL,
  weight     REAL NOT NULL DEFAULT 1.0,           -- higher for better-performing tweets
  embedding  vector(384),
  added_at   TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS voice_corpus_embedding_idx
  ON voice_corpus USING hnsw (embedding vector_cosine_ops);
-- one corpus row per tweet (draft rows have tweet_id NULL, which never conflicts)
CREATE UNIQUE INDEX IF NOT EXISTS voice_corpus_tweet_id_key ON voice_corpus (tweet_id);

CREATE TABLE IF NOT EXISTS voice_profiles (
  id          BIGSERIAL PRIMARY KEY,
  version     INTEGER NOT NULL UNIQUE,
  content_md  TEXT NOT NULL,
  stats       JSONB,                              -- sentence length, emoji rate, etc.
  is_active   BOOLEAN NOT NULL DEFAULT false,
  approved_at TIMESTAMPTZ,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE UNIQUE INDEX IF NOT EXISTS voice_profiles_one_active
  ON voice_profiles (is_active) WHERE is_active;

CREATE TABLE IF NOT EXISTS voice_rules (
  id          BIGSERIAL PRIMARY KEY,
  rule_type   TEXT NOT NULL CHECK (rule_type IN ('use_word','avoid_word','style','learned')),
  value       TEXT NOT NULL,
  note        TEXT,
  status      TEXT NOT NULL DEFAULT 'active' CHECK (status IN ('proposed','active','retired')),
  evidence    JSONB,                              -- edit ids that produced a learned rule
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (rule_type, value)
);

-- ---------- Scraping ----------

CREATE TABLE IF NOT EXISTS scrape_runs (
  id          BIGSERIAL PRIMARY KEY,
  source      TEXT NOT NULL,                      -- youtube, reddit, digg, news, x_me, x_following, x_competitor
  backend     TEXT NOT NULL,                      -- apify, agent_reach, scrapling, firecrawl, jina
  target      TEXT,                               -- handle, query, url, subreddit
  status      TEXT NOT NULL DEFAULT 'running' CHECK (status IN ('running','ok','failed')),
  items       INTEGER DEFAULT 0,
  cost_usd    NUMERIC(10,4) DEFAULT 0,
  raw_path    TEXT,                               -- data/raw/... file
  error       TEXT,
  started_at  TIMESTAMPTZ NOT NULL DEFAULT now(),
  finished_at TIMESTAMPTZ
);

CREATE TABLE IF NOT EXISTS source_items (
  id           BIGSERIAL PRIMARY KEY,
  source       TEXT NOT NULL CHECK (source IN ('youtube','reddit','digg','news','x_competitor')),
  external_id  TEXT,                              -- video id, reddit id, tweet id
  url          TEXT NOT NULL,
  title        TEXT,
  author       TEXT,
  body         TEXT,                              -- transcript, post + comments, article text, tweet
  engagement   JSONB,                             -- views, upvotes, likes...
  published_at TIMESTAMPTZ,
  scrape_run_id BIGINT REFERENCES scrape_runs(id),
  score        REAL,
  status       TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','briefed','used','skipped')),
  embedding    vector(384),
  raw          JSONB,
  fetched_at   TIMESTAMPTZ NOT NULL DEFAULT now(),
  UNIQUE (source, url)
);

CREATE TABLE IF NOT EXISTS pain_points (
  id          BIGSERIAL PRIMARY KEY,
  label       TEXT NOT NULL,
  summary     TEXT,
  frequency   INTEGER DEFAULT 0,
  intensity   REAL,
  evidence    JSONB,                              -- [{source_item_id, quote, url}]
  status      TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','used','skipped')),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

-- ---------- Content ----------

CREATE TABLE IF NOT EXISTS briefs (
  id              BIGSERIAL PRIMARY KEY,
  source_item_ids BIGINT[] NOT NULL DEFAULT '{}',
  pain_point_id   BIGINT REFERENCES pain_points(id),
  key_points      JSONB NOT NULL,
  numbers         JSONB,
  quotes          JSONB,
  angle           TEXT,
  pillar          TEXT,
  suggested_format TEXT CHECK (suggested_format IN ('single','thread','article')),
  attribution     JSONB,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS drafts (
  id               BIGSERIAL PRIMARY KEY,
  brief_id         BIGINT NOT NULL REFERENCES briefs(id),
  format           TEXT NOT NULL CHECK (format IN ('single','thread','article')),
  title            TEXT,                          -- articles
  body             TEXT NOT NULL,                 -- threads split with ---
  hook_formula     TEXT,
  voice_score      REAL,
  similarity_score REAL,
  voice_report     JSONB,
  attempt          INTEGER NOT NULL DEFAULT 1,
  is_backup        BOOLEAN NOT NULL DEFAULT false,
  queue_date       DATE NOT NULL,
  slot_at          TIMESTAMPTZ,
  status           TEXT NOT NULL DEFAULT 'drafted'
                   CHECK (status IN ('drafted','failed_check','queued','approved','rejected','scheduled','published','expired')),
  slack_ts         TEXT,
  created_at       TIMESTAMPTZ NOT NULL DEFAULT now(),
  updated_at       TIMESTAMPTZ NOT NULL DEFAULT now()
);
CREATE INDEX IF NOT EXISTS drafts_queue_idx ON drafts (queue_date, status);

CREATE TABLE IF NOT EXISTS approvals (
  id            BIGSERIAL PRIMARY KEY,
  draft_id      BIGINT NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
  action        TEXT NOT NULL CHECK (action IN ('approve','edit','regenerate','reject','change_format')),
  content_hash  TEXT,                             -- sha256 of approved text; publish must match
  slack_user_id TEXT NOT NULL,
  created_at    TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS draft_edits (
  id          BIGSERIAL PRIMARY KEY,
  draft_id    BIGINT NOT NULL REFERENCES drafts(id) ON DELETE CASCADE,
  before_text TEXT NOT NULL,
  after_text  TEXT NOT NULL,
  edit_distance INTEGER,
  analyzed    BOOLEAN NOT NULL DEFAULT false,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS publications (
  id              BIGSERIAL PRIMARY KEY,
  draft_id        BIGINT NOT NULL UNIQUE REFERENCES drafts(id),   -- one publish per draft
  zernio_post_id  TEXT UNIQUE,
  tweet_id        TEXT,
  url             TEXT,
  content_hash    TEXT NOT NULL,
  scheduled_for   TIMESTAMPTZ,
  published_at    TIMESTAMPTZ,
  status          TEXT NOT NULL DEFAULT 'scheduled'
                  CHECK (status IN ('scheduled','published','failed','cancelled')),
  error           TEXT,
  created_at      TIMESTAMPTZ NOT NULL DEFAULT now()
);

CREATE TABLE IF NOT EXISTS website_exports (
  id             BIGSERIAL PRIMARY KEY,
  publication_id BIGINT NOT NULL REFERENCES publications(id) ON DELETE CASCADE,
  slug           TEXT NOT NULL UNIQUE,
  title          TEXT,
  body_md        TEXT NOT NULL,
  format         TEXT NOT NULL,
  target         TEXT,                            -- to be decided: cms, git, db
  status         TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','sent','failed')),
  error          TEXT,
  exported_at    TIMESTAMPTZ
);

-- ---------- Spend tracking ----------

CREATE TABLE IF NOT EXISTS spend_log (
  id         BIGSERIAL PRIMARY KEY,
  service    TEXT NOT NULL CHECK (service IN ('apify','zernio_x','llm','firecrawl')),
  amount_usd NUMERIC(10,4) NOT NULL,
  ref        TEXT,
  created_at TIMESTAMPTZ NOT NULL DEFAULT now()
);
