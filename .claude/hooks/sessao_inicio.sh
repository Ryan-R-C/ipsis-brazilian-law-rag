#!/usr/bin/env bash
# Session start: shows the project state, where the last session stopped and what changed.
# Kept short on purpose (a few KB) so it fits in any model's context.
cd "${CLAUDE_PROJECT_DIR:-.}" || exit 0
echo "== State (docs/STATUS.md) =="
head -n 40 docs/STATUS.md 2>/dev/null | sed '/^$/d; s/^/  /'
echo
echo "== Working memory (.claude/MEMORY.md) =="
head -n 60 .claude/MEMORY.md 2>/dev/null | sed '/^$/d; s/^/  /'
echo
echo "== Git =="
echo "  branch: $(git branch --show-current 2>/dev/null)"
git log --oneline -5 2>/dev/null | sed 's/^/  /'
git status --short 2>/dev/null | head -20 | sed 's/^/  /'
exit 0
