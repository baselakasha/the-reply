# The Reply: architecture at a glance

Status: local app works with a random pick. Everything on Cloudflare is a **plan**.

## 1. What it does

```mermaid
flowchart LR
    R([Reader]) -->|writes a comment| W[Web page]
    W -->|asks for a match| A[API]
    A -->|finds a real article| W
    W -->|shows it as a newspaper page| R
```

Real articles only. No AI-written text. The comment is never saved.

## 2. Today: everything on the laptop

```mermaid
flowchart LR
    B[Browser] --> N[Vite + React :5173]
    N -->|/api| F[FastAPI :8010]
    F --> P[(Postgres + pgvector)]
    I[Ingest scripts] --> P
    J[Jev scoring] --> P
    E[Embed script] --> P
    E -.->|calls| WA[Workers AI]
```

## 3. Later: production on Cloudflare (free plan)

```mermaid
flowchart LR
    B[Browser] --> W[Worker]
    W -->|static files| S[React build]
    W -->|embed comment| AI[Workers AI]
    W -->|find nearest| V[(Vectorize)]
    W -->|read article| R2[(R2 bucket)]
```

## 4. How data gets from the laptop to Cloudflare

```mermaid
flowchart LR
    P[(Postgres on laptop)] -->|export JSON| R2[(R2)]
    P -->|upload vectors| V[(Vectorize)]
```

Postgres stays on the laptop as the source of truth. Cloudflare holds a read-only copy. Re-export when data changes.

## 5. What changes between local and production

| | Local now | Production |
|---|---|---|
| Web | Vite dev server + React | Worker serves React |
| API | FastAPI | Python Worker |
| Articles | Postgres | R2 |
| Search | pgvector | Vectorize |
| Embed comment | not yet | Workers AI |

## 6. Making local closer to production

```mermaid
flowchart LR
    B[Browser] --> L[Same Worker code, run with Wrangler]
    L --> R2[(Local R2 copy)]
    L -->|remote binding| RV[(Production Vectorize index + Workers AI)]
```

- R2 can be simulated locally. Vectorize and Workers AI cannot.
- **Decision (option A):** local development uses the **same production Vectorize index** and Workers AI. No separate dev index and no local fake.
- Local development must only **query** the index. Uploading or deleting vectors happens only in the explicit upload step.
- Local runs count against the same free limits as production.

## 7. Roadmap

```mermaid
flowchart TD
    A[Done: data, ranking, UI, embeddings] --> B[1. Real matching, locally]
    B --> C[2. Test Python Worker on Cloudflare]
    C --> D[3. Build Worker, export data]
    D --> E[4. Create resources, deploy]
```

Step 2 answers the open questions: do R2, Vectorize and Workers AI work from Python, and does it fit the free 10 ms CPU limit?

## 8. Numbers to remember

| Item | Value |
|---|---|
| Articles in database | 27,756 |
| Light (gentle) articles | 18,123 |
| Searchable on free plan | 12,500 |
| Embedding model | `bge-small-en-v1.5`, 384 dims, `cls` pooling |
| Monthly cost on free plan | $0 |
| Fallback if CPU limit fails | Workers Paid, about $5 a month |

## 9. Decisions still open

- Fame ranking fix, and weighting picks by rank.

Decided: local development uses the production Vectorize index (option A). The "why you got this" note and "The other side" are removed. "You might also wonder" shows the 3 nearest articles. Database backup is done: `code/scripts/db.sh backup`.
