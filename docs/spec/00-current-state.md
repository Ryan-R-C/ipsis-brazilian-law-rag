# Current state (adoption)

Map of Ipsis when it adopted Trama (2026-12-18), with no change to app code, as Trama's adoption mode requires. The day-to-day state stays in `docs/ESTADO.md`.

## Stack

Python 3.12 with uv, FastAPI, SQLite, BM25 search with a local vector index; React + Vite + TypeScript frontend.

## Check

`cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy && cd ../frontend && npm run typecheck && npm test`

## Tests

pytest, ruff and mypy in `backend/`; `npm run typecheck` and `npm test` (vitest) in `frontend/`.

## Sources of truth

- `docs/regras-de-negocio.md`: business rules (RN-xxx)
- `docs/questoes-de-produto.md`: product decisions
- Plan: the "Ordem de implementação" section of `CLAUDE.md`, with the state in `docs/ESTADO.md`.

## Project skills and hooks

`proxima-etapa`, `implementar-rn`; subagent `revisor-rn`; session-start and formatting hooks in `.claude/hooks/`.

## Known gaps

The "identical base" tests depend on local data and cache and do not run in CI (audit of Dec 18). The versioned base has stale metadata (collection date of 4 statutes from normas.leg.br and new report fields; the provisions are the same), tracked in `docs/ESTADO.md`.
