## 9. Saída e interface

**RN-601 — Estados visíveis.** Cada citação é marcada com cor, ícone e rótulo; a cor nunca aparece sozinha.

| Estado | Rótulo | Cor |
| --- | --- | --- |
| CONFERIDA | Conferida | verde |
| CORRIGIDA | Corrigida | azul |
| DIVERGENTE | Divergente | amarelo |
| FORA_DA_BASE | Fora da base | cinza |
| REFERENCIA_GENERICA | Referência genérica | sem destaque; entra só na contagem |
| CONFERINDO (transitório) | Conferindo… | neutro |

**RN-602 — Detalhe da citação.** Ao passar o mouse ou clicar, o usuário vê: texto oficial do dispositivo, link para a fonte, data da base, erros em linguagem simples, correção (se houver) e candidatos (se houver).

**RN-603 — Data da base.** A data da base (RN-109) fica sempre visível.

**RN-604 — Aviso fixo.** Este texto DEVE aparecer exatamente assim junto aos resultados: "Conferida significa que o dispositivo existe, está vigente na data da base e, quando há trecho entre aspas, que ele confere com o texto oficial. Não significa que o argumento esteja correto. A responsabilidade pela peça é de quem a assina."

**RN-605 — Vocabulário proibido.** A interface NÃO DEVE usar "garantido", "100%", "validado juridicamente" ou "sem erros".

**RN-606 — Streaming.** No modo Perguntar, o texto aparece em streaming e as citações ficam como CONFERINDO até ter resultado. A resposta só é dada como concluída depois da validação e da eventual regeneração.

**RN-607 — Resumo.** O topo do resultado mostra a contagem de citações por estado.

**RN-608 — Explicações por template.** As explicações ao usuário vêm de templates, não de LLM, e têm até 200 caracteres por citação.
