## Project
[KLE-Find] — [one sentence]. Serves [X] clients.

## Stack
Python 3.12, FastAPI, FastMCP, SQLAlchemy 2.0, PostgreSQL, Alembic for migrations,
Pydantic v2 for validation, pytest for tests, docker, docker-compose.

## Conventions
- Routes in app/routes/ grouped by domain
- Models in app/models/ (SQLAlchemy) and app/schemas/ (Pydantic)
- Business logic in app/services/ — routes should be thin
- Reference route: app/routes/users.py
- All SQL through SQLAlchemy ORM, no raw queries
- Async by default (async def, await)
- Type hints on all function signatures
- All variables must be in English

## Important
- app/core/security.py: auth middleware — careful
- alembic/: always generate migrations, never edit schema directly
- app/core/config.py: settings and env var loading

## Don'ts
- No sync database calls (always async)
- No raw SQL queries
- No new dependencies without asking
- No changes to migration history