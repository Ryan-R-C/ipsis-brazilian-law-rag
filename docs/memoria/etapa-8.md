# Memória — Etapa 8: linhas de base (RN-807) e T8 experimental (RN-408)

Data: 03/12/2026. RN vigentes: v1.5 (sem mudança nesta etapa).

## Resultado

- **`validador/t8.py`:** `aplicar_t8(texto, verificado, indice, juiz, config)`.
  - Roda depois da validação, só com `T8_EXPERIMENTAL` e só em CONFERIDA com afirmação (pelo menos uma letra ou número).
  - O juiz recebe a frase da afirmação (`frase_da_afirmacao`, agora pública) e o texto integral do dispositivo na base.
  - Faz só `replace(r, experimental_t8=...)`: estado, erros, explicação e texto corrigido não mudam (RN-401). Falha do juiz vira `{"veredito": None, "falha": <tipo>}`.
  - Nem a API nem a avaliação chamam `aplicar_t8` hoje; é o passo para quando o T8 entrar no fluxo.
- **`llm/juiz.py`:** `JuizPorLLM`, com saída estruturada (`SUSTENTA`, `NAO_SUSTENTA`, `INCERTO` e justificativa) validada por pydantic.
- **`rag/assistente.py`:** `Assistente.rascunho` (mesma recuperação e mesmo pedido de `responder`, sem validação) é a versão "RAG sem validador".
- **`avaliacao/linhas_de_base.py`:** `Rodada` alterna as três versões em cada pergunta.
  - O texto exibido de cada versão é medido pelo validador (só regras): "não conferem" (DIVERGENTE ou CORRIGIDA) e "sem aviso" (no RAG com validador, as DIVERGENTE marcadas, pareadas pelo trecho, não contam).
  - Também mede latência p50/p95 e custo por resposta (`MedidorDeRodada`). Uma resposta que falha não para a rodada.
  - Grava `relatorios/linhas_de_base-<data>.md`, `linhas_de_base.json` (só números) e `relatorios/t8_amostra-<data>.jsonl` (sem rótulo, sem repetição).
- **`avaliacao/t8.py`:** mede o juiz em `avaliacao/dados/t8_rotulos.jsonl` e grava `relatorios/t8-<data>.md`.
- **`avaliacao/dados/perguntas.jsonl`:** 60 perguntas, 15 por diploma ingerido.
- **Testes:** 613 no backend. **Avaliação:** 440/440, 75 correções e 0 indevidas.

## Decisões do usuário

1. **Conjunto da RN-807:** perguntas novas. O conjunto injetado tem textos, não perguntas, então as três versões não rodam nele.
2. **Sem chave na sessão:** tudo testado com LLM falso; as rodadas reais ficam com o usuário.
3. **T8:** entrega o juiz, o passo e uma amostra sem rótulo; a métrica só usa linhas rotuladas à mão (RN-802).

## Regras de implementação (fora das RN)

- **Medida circular:** quem mede as três versões é o próprio validador, então o relatório diz o que ele reconhece. O "Como ler" avisa isso e aponta a RN-802.
- **Custo da rodada real:** `--teto-usd` é obrigatório. A rodada recusa começar sem preço para o modelo de geração e o de extração, e para assim que houver um uso sem preço. A rodada não passa pelo `ControleDeCusto` mensal da API.
- **Métrica do T8:** classe positiva NAO_SUSTENTA. INCERTO ou falha sobre uma linha NAO_SUSTENTA conta como falso negativo; sobre SUSTENTA, não conta como falso positivo. A cobertura é a fração de linhas com veredito. O texto oficial é relido da base pelo `dispositivo_id`.
- **Perguntas:** nenhuma sequência de 6 palavras (`MIN_PALAVRAS_TEXTO_CITADO` + 1) pode estar na base (`test_rn806_perguntas_sem_texto_de_lei`). Expressões comuns como "o regime de bens do casamento" também caem nessa trava; reescreva a pergunta.
- **LLM sozinho:** prompt próprio, sem contexto; as duas versões de RAG usam o mesmo pedido.

## Ajustes da revisão (revisor-rn)

- Achado 1: teto obrigatório, preços exigidos e falha de `carregar_ambiente` sem queda calada.
- Achado 2: recall do T8 conta INCERTO e falha sobre positivo como falso negativo; cobertura no relatório.
- Achado 3: o relatório do T8 traz latência e custo em USD.
- Achado 4: `t8_amostra-*.jsonl` e `t8_rotulos.jsonl` no `.gitignore` (RN-701).
- Achado 5: a pergunta `cf-02` transcrevia um inciso da CF; o teste novo achou mais 10 com 6 palavras seguidas da base, todas reescritas.
- Sugestões aplicadas: texto oficial relido da base, frase vazia não vai ao juiz, amostra sem repetição, "Como ler" explica prompt, percentil e custo médio.

## Pendências

- **Rodar as linhas de base** com chave e preços, e **rotular a amostra do T8** (pessoa com leitura jurídica, AVA-4).
- **RN-701 × RN-802:** a amostra e os rótulos guardam frases geradas pelo LLM. Por ora ficam fora do git; a exceção da avaliação (perguntas fixas do projeto, sem texto de usuário) precisa de decisão e de entrar nas RN antes de versionar os rótulos.
- ~~Perguntas só dos quatro diplomas ingeridos~~ Ampliadas em 03/12/2026, depois da 2b: 150 perguntas, 15 por diploma vigente (CC, CF, CPC, LGPD, CP, CPP, CLT, CDC, CTN, ECA); os revogados (CPC/1973, CC/1916) ficam de fora porque o RAG só busca nos vigentes. `test_rn807_perguntas_cobrem_os_diplomas_vigentes` exige o conjunto exato e pelo menos 10 por diploma. Uma rodada completa são 450 respostas: use `--limite` e o teto.
- Ao escrever perguntas, o `test_rn806_perguntas_sem_texto_de_lei` barra até nomes e termos técnicos com 6 palavras seguidas da base (ex.: o nome por extenso do ECA); reescreva com outras palavras.
- Pendências que vêm de antes: chamada real ao provedor, RN-802 (respostas reais rotuladas), etapa 2b, LexML para LC e DL.

## Armadilhas

- O LLM falso dos testes roteia pelo prompt de sistema (`SISTEMA_SOZINHO`) e pelo número de mensagens (regeneração), não por contador.
- `avaliacao.rodar` sem `--sem-gravar` grava o relatório do dia em `relatorios/`.
