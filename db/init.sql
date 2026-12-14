CREATE EXTENSION IF NOT EXISTS vector;

-- One row per news article, from any source (wikinews | globalvoices).
CREATE TABLE IF NOT EXISTS news_articles (
    id             BIGSERIAL PRIMARY KEY,
    source         TEXT NOT NULL,                  -- wikinews | globalvoices
    source_id      TEXT NOT NULL,                  -- page id / post id at the source
    url            TEXT NOT NULL,
    title          TEXT NOT NULL,
    author         TEXT,
    published_at   TIMESTAMPTZ,
    language       TEXT NOT NULL DEFAULT 'en',
    categories     TEXT[] NOT NULL DEFAULT '{}',   -- source categories, dropped ones excluded
    body_html      TEXT NOT NULL,                  -- cleaned HTML, <img> and captions kept
    body_text      TEXT NOT NULL,                  -- plain text for search and ranking
    word_count     INTEGER NOT NULL,
    license        TEXT NOT NULL,                  -- text licence, e.g. CC BY 3.0
    repost_note    TEXT,                           -- "originally published by ..." sentence, if any
    fetched_at     TIMESTAMPTZ NOT NULL DEFAULT now(),
    UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS news_articles_source_idx     ON news_articles (source);
CREATE INDEX IF NOT EXISTS news_articles_categories_idx ON news_articles USING gin (categories);
CREATE INDEX IF NOT EXISTS news_articles_published_idx  ON news_articles (published_at);

-- Raw Jev answers, one row per article and question. The ranking is computed from these in code
-- (ranking/questions.py), so changing weights never needs a new API call.
CREATE TABLE IF NOT EXISTS article_scores (
    article_id     BIGINT NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    question       TEXT NOT NULL,        -- funny | surprising | ... | engaging
    model          TEXT NOT NULL,        -- exact model version that answered, e.g. jev-1.14.0
    value          REAL NOT NULL,        -- Noul: probability true; Score: position on the levels (0-based)
    probabilities  JSONB,                -- Score only: probability of each level
    scored_at      TIMESTAMPTZ NOT NULL DEFAULT now(),
    PRIMARY KEY (article_id, question, model)
);

-- Photos are referenced by URL only (no downloaded copies); credit and licence kept next to each.
CREATE TABLE IF NOT EXISTS article_images (
    article_id    BIGINT NOT NULL REFERENCES news_articles(id) ON DELETE CASCADE,
    position      INTEGER NOT NULL,
    url           TEXT NOT NULL,
    caption       TEXT,
    credit        TEXT,
    license_note  TEXT,
    PRIMARY KEY (article_id, position)
);
