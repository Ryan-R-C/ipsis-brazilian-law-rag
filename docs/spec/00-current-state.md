# Current state (adoption)

Map of Ipsis when it adopted Trama (2026-12-18), with no change to app code, as Trama's adoption mode requires. The day-to-day state stays in `docs/STATUS.md`.

## Stack

Python 3.12 with uv, FastAPI, SQLite, BM25 search with a local vector index; React + Vite + TypeScript frontend.

## Check

`cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy && cd ../frontend && npm run typecheck && npm test`

## Tests

pytest, ruff and mypy in `backend/`; `npm run typecheck` and `npm test` (vitest) in `frontend/`.

## Sources of truth

- `docs/rules/`: business rules (RN-xxx), one file per area
- `docs/questoes-de-produto.md`: product decisions
- Plan: the "Implementation order" section of `CLAUDE.md`, with the state in `docs/STATUS.md`.

## Project skills and hooks

`proxima-etapa`, `implementar-rn`; subagent `revisor-rn`; session-start and formatting hooks in `.claude/hooks/`.

## Known gaps

Updated on 2026-12-24: the rebuild and source-comparison tests (`source` marker) of CC, CF, CPC and LGPD skip in CI, because their raw sources live in `dados/cache/`, outside git; even locally, that rebuild compares only the provisions. CI still checks those 4 statutes through the base-consistency tests and the evaluation. The 8 Planalto statutes are rebuilt in CI from the versioned sources and compared byte for byte, `diplomas.json` and the ingestion report included.
