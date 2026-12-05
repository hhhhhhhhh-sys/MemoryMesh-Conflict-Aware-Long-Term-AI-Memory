# MemoryMesh-Conflict-Aware-Long-Term-AI-Memory

MemoryMesh AI is a full-stack, AI-powered, conflict-aware long-term memory system built with React, FastAPI, SQLAlchemy, and MySQL 8. It helps AI assistants store, update, organize, and retrieve information across conversations, detecting duplicate, outdated, and conflicting memories while preserving historical records for more consistent, context-aware responses.

## Quick start

### Database

```powershell
Get-Content -Raw .\database\schema.sql | mysql -uroot -p
Get-Content -Raw .\database\migrate_001_fact_values.sql | mysql -uroot -p
Get-Content -Raw .\database\migrate_002_fact_context.sql | mysql -uroot -p
Get-Content -Raw .\database\sample_data.sql | mysql -uroot -p
```

Enter the MySQL root password when prompted.

### Backend

```powershell
if (-not (Test-Path .\backend\.env)) { Copy-Item .\backend\.env.example .\backend\.env }
# Set MySQL credentials and a unique JWT_SECRET in backend\.env before starting
cd backend
python -m pip install -r requirements.txt
python -m uvicorn app.main:app --reload --host 127.0.0.1 --port 8000
```

The backend reads MySQL and JWT settings from `backend/.env` or environment variables. Set a unique random `JWT_SECRET` with at least 32 characters. Keep real credentials out of source control.

### Frontend

```powershell
cd frontend
npm install
npm run dev
```

Open the Vite URL shown in the terminal. Register a local account, then use Dashboard, AI Chat, Memory Explorer, Conflict Manager, Timeline, Knowledge Graph, and Settings.
The SQL demo user is `demo-sample@example.com` with password `DemoUser123!`.

## AI configuration

Add your own `OPENAI_API_KEY` to `backend\.env` (do not put it in frontend files or commit it), then restart the backend. The Settings page reports whether the backend sees the key; it does not validate the key until an AI request is made. Without a key, the app uses deterministic rule-based extraction and database retrieval and labels this as demo mode. OpenAI calls receive user-submitted text and retrieved memory context, so configure this only when that data-sharing behavior is acceptable.

When OpenAI is configured, each authenticated user is limited to 99 AI-triggering requests per rolling hour. This app-side limit is kept in memory and resets when the backend restarts; it does not change the OpenAI account's own quota or rate limits.

For local Windows development, add a line like `OPENAI_API_KEY=your-own-key-here` to `backend\.env`, save it, and restart the backend process. In Settings, use **Validate OpenAI connection** to send a short test prompt without memory data and check the configured key/model; this may incur minimal API usage. Do not paste the key into chat or replace the placeholder in `backend\.env.example` with a real credential.

## What is implemented

- Per-user registration, login, password hashing, bearer tokens, logout revocation, audit records, and data isolation.
- Normalized MySQL tables, source provenance, confidence, valid-time history, conflict resolutions, and user preferences.
- Memory search/filtering, manual edits, archive, source and version details, connected memories, and relationship graph.
- Chat fact ingestion, duplicate checks, pending conflict review, historical date lookup, and answers limited to retrieved memory records.
- Live OpenAI extraction/answer generation when configured; deterministic mode otherwise.

## Validation

```powershell
cd backend
python -m pytest
cd ..\frontend
npm run build
```

The backend tests use isolated SQLite fixtures and cover auth/token revocation, per-user access, fact extraction, duplicate/conflict handling, historical versions, grounded chat, graph relations, and settings. Live OpenAI behavior requires a valid key and is not exercised by the offline test suite.

## Screenshots

Add current dashboard and workflow screenshots here when available.
