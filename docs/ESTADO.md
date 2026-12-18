# Estado do Ipsis

Atualizado em 18/12/2026. Até 30 linhas; o histórico fica em `docs/memoria/`.

## Na main (`99c9269`)

- As 9 etapas da "Ordem de implementação" estão concluídas, uma por PR (#3 a #13).
- A refatoração está concluída (fases 1 a 8i, até 13/12/2026): o código todo está em inglês.
- Testes: 857 no backend (32 pulados sem `dados/cache/`) e 24 no frontend. Avaliação: 440/440, 75 correções e 0 indevidas.

## PRs abertos

- #39 (`claude/handoff-docs`): `docs/handoff.md` para trabalhar no Claude Code local e ajustes no CLAUDE.md. Conflita com a troca do "Estado atual" por este arquivo; quem fizer o merge por último leva a entrada de 17/12 para cá.
- #40: atualiza as duas capturas desatualizadas do README.
- #41: testes das linhas de continuação do CC/1916 e do CPC/1973 (issue #1).

## Próximo passo

A ordem de implementação acabou. O que falta depende de outros:

- rodada real das linhas de base e do T8 (chave do provedor e rotulagem da amostra);
- RN-802 (respostas reais rotuladas) e a decisão RN-701 × RN-802 nas RN;
- conferência humana da base por amostragem e casos em aberto da revisão da v1.7.

Sem dependência: issue #1, já em andamento no PR #41.

## Trama

- Adotada em 18/12 (PR do plugin `trama-agent`). Depois do merge dos PRs #29 e #30 do trama, o dono aprova a spec com `/trama-agent:approve spec docs/spec/02-rules.md`.
