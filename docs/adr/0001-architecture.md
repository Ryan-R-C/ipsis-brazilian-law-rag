# ADR 0001: existing architecture

Status: record of decisions made before Trama (2026-12-18).

## Context

Ipsis adopted Trama with its architecture already decided. Trama looks for an ADR in `docs/adr/` before planning; without one, it would send sessions to redesign the stack.

## Decision

The architecture is the one already written in:

- `CLAUDE.md`: sections "Stack (confirmada em 30/11/2026)", "Padrões de código" (layers, types, errors) and "Refatoração"

Adopting Trama changes none of it.

## Consequences

Changing the architecture means changing those sources, in a PR the owner reviews, and adding a new ADR here that says what changed and why.
