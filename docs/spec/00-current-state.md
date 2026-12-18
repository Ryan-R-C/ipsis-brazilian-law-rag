# Estado atual (adoção)

Mapa do Ipsis na adoção da Trama (18/12/2026), sem mudar código do app (RN-802 e RN-804). O estado do dia a dia continua em `docs/ESTADO.md`.

## Stack

Python 3.12 com uv, FastAPI, SQLite, busca BM25 com índice vetorial local; frontend React + Vite + TypeScript.

## Checagem

`cd backend && uv run pytest && uv run ruff check . && uv run ruff format --check . && uv run mypy`

## Testes

pytest, ruff e mypy em `backend/`. Os testes de "base idêntica" dependem de dados e cache locais e não rodam no CI (auditoria de 18/12).

## Fontes da verdade

- `docs/regras-de-negocio.md`: regras de negócio (RN-xxx)
- `docs/questoes-de-produto.md`: decisões de produto
- Plano: a seção "Ordem de implementação" do `CLAUDE.md`, com o estado em `docs/ESTADO.md`.

## Skills e hooks do projeto

`proxima-etapa`, `implementar-rn`; subagente `revisor-rn`; hooks de início e de formatação em `.claude/hooks/`.

## Lacunas conhecidas

O PR de contexto #42 conflita com o #39 no estado atual.
