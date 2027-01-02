## 11. Avaliação

**RN-801 — Conjunto de teste.** O conjunto de teste é versionado e traz, para cada citação, o rótulo-ouro: dispositivo correto (ou "inexistente"), estado esperado e tipos de erro.

**RN-802 — Composição.** Cada tipo de T1 a T7 e T9 tem pelo menos `MIN_CASOS_POR_TIPO` casos, e há pelo menos tantas citações corretas quanto erradas (para medir correção indevida). As fontes são três: respostas reais de LLMs rotuladas à mão, erros injetados (RN-803) e casos públicos de peças sancionadas. T8 é rotulado só à mão.

**RN-803 — Gerador de erros injetados.** O gerador parte de uma citação correta extraída da base e aplica uma transformação por tipo:

| Tipo | Transformação |
| --- | --- |
| T1 | Trocar o diploma por um número de lei que a consulta ao LexML confirma não existir |
| T2 | Trocar o número do artigo por um maior que o último do diploma |
| T3 | Trocar o número do artigo por outro do mesmo diploma, mantendo o texto citado |
| T4 | Trocar o diploma, mantendo número e texto citado |
| T5 | Alterar o texto citado (trocar ou remover palavras) |
| T6 | Citar um dispositivo com status REVOGADO ou VETADO |
| T7 | Trocar parágrafo por inciso ou o contrário |
| T9 | Remover o diploma, sem outro diploma no parágrafo |

**RN-804 — Métricas.** Toda rodada registra:

- recall da extração;
- precisão e recall da detecção, por tipo de erro;
- taxa de acerto das correções;
- taxa e contagem absoluta de correções indevidas;
- latência p50 e p95;
- custo por resposta.

Taxa de correção indevida = (CORRIGIDA em citações corretas + CORRIGIDA para um alvo diferente do rótulo-ouro) ÷ total de CORRIGIDA.

**RN-805 — Portão para a v1.1.** A taxa de correção indevida no conjunto completo precisa ficar ≤ `LIMITE_CORRECAO_INDEVIDA`.

**RN-806 — Texto legal em testes.** Texto de lei em testes e fixtures é gerado por script a partir da base. NÃO DEVE ser digitado.

**RN-807 — Linhas de base.** Toda rodada completa compara, no mesmo conjunto de teste, três versões: LLM sozinho, RAG sem validador e RAG com validador.

**RN-808 — CI.** Testes e avaliação rodam em todo PR que mexa na extração, na normalização, no validador ou na base. O PR falha se aumentar a contagem de correções indevidas.
