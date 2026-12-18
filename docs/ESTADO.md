# Estado do Ipsis

Atualizado em 18/12/2026. Até 30 linhas; o histórico fica em `docs/memoria/`.

## Na main

- As 9 etapas da "Ordem de implementação" estão concluídas, uma por PR (#3 a #13).
- A refatoração está concluída (fases 1 a 8i, até 13/12/2026): o código todo está em inglês.
- Avaliação: 440/440, 75 correções e 0 indevidas.

Os PRs abertos e o número de testes não ficam aqui, porque mudam a cada merge: veja no GitHub e rode os testes.

## Próximo passo

A ordem de implementação acabou. O que falta depende de outros:

- rodada real das linhas de base e do T8 (chave do provedor e rotulagem da amostra);
- RN-802 (respostas reais rotuladas) e a decisão RN-701 × RN-802 nas RN;
- conferência humana da base por amostragem e casos em aberto da revisão da v1.7.

Sem dependência:

- issue #1 (mais casos de continuação nos testes da base);
- metadados defasados da base versionada (data de coleta dos 4 diplomas do normas.leg.br e campos novos do relatório; os dispositivos estão iguais), achado na fase 1 da refatoração. Pede um PR próprio.

## Trama

- Adotada em 18/12 (PR do plugin `trama-agent`). Depois do merge dos PRs #29 e #30 do trama, o dono aprova a spec com `/trama-agent:approve spec docs/spec/02-rules.md`.
