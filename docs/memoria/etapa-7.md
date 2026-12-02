# Memória — Etapa 7: RAG, aba Perguntar e regeneração

Data: 02/12/2026. RN vigentes: v1.5 (sem mudança nesta etapa).

## Resultado

- **`llm/`** é o único ponto de acesso ao provedor.
  - `ClienteAnthropic` usa o SDK oficial `anthropic` (2.x), por streaming na geração e com saída estruturada (`output_config.format`) no JSON.
  - `fallbacks: "default"` (beta) só entra nos modelos que aceitam.
  - Recusa e corte por `max_tokens` viram exceção, e cada chamada informa o uso ao medidor do teto.
  - `ExtratorPorLLM` implementa o `ExtratorLLM` da etapa 4. A resposta fora do formato cai na RN-208.
- **`rag/busca.py`:** `BuscaHibrida`.
  - Combina BM25 e embeddings locais (fastembed, `paraphrase-multilingual-MiniLM-L12-v2`) por fusão de postos (RRF, k = 60), com empate desfeito pelo ID.
  - A unidade é o artigo inteiro (TEC-3), só de artigos vigentes de diplomas vigentes.
  - Os vetores ficam em `dados/cache/rag/` e são recalculados quando a base muda: o nome do arquivo é o hash dos textos.
  - Também é a `BuscaAfirmacao` da RN-405.
- **`rag/assistente.py`:** `Assistente.responder` emite os eventos `Texto`, `Conferindo`, `Resultado`, `Regenerando` e `Final`.
  - `Conferindo` traz as citações que as regras reconhecem no texto parcial, relidas a cada 40 caracteres novos.
  - `Final` só sai depois da validação e da regeneração.
- **Validador:**
  - `Validador(..., busca=...)` e `validar(n, frase=...)`.
  - Os candidatos da RN-405 seguem esta ordem: similaridade com o texto citado, busca da frase no mesmo diploma, vizinhos.
  - Se a busca falhar, saem só os candidatos dela. Como a busca só roda dentro de `_divergente`, nunca muda o estado.
  - `validar_texto` e `verificar_texto` aceitam `extrator_llm`.
- **API:**
  - `POST /api/perguntar` em SSE, com os eventos `texto`, `conferindo`, `resultado`, `regenerando`, `final` e `erro`.
  - `/api/base` informa `perguntar_disponivel`, `extracao_llm` e `aviso_llm`.
  - `api/custo.py` (`ControleDeCusto`) guarda o gasto num SQLite com uma linha por mês: só o mês e o valor.
- **Frontend:**
  - Aba Perguntar, com o texto em streaming e marcas "Conferindo…".
  - Aviso quando a resposta foi regenerada ou quando ficou a versão anterior.
  - Histórico em `localStorage` (`ipsis.historico.v1`, até 20 itens) com botão para apagar.
  - `PainelResultado` é compartilhado pelas duas abas.
- **Testes:** 585 no backend e 23 no frontend.
- **Avaliação:** 440/440, 75 correções e 0 indevidas. O conjunto não mudou, e a avaliação roda o validador sem a busca.

## Decisões do usuário

1. **Provedor:** SDK oficial da Anthropic. O modelo vem do ambiente (`IPSIS_LLM_MODELO`, padrão `claude-opus-5-5`), e a extração pode usar outro.
2. **Embeddings:** locais, com o fastembed. O modelo é baixado uma vez do Hugging Face para `dados/cache/modelos/`. Sem rede, a busca fica só lexical.
3. **RN-706:** sem `IPSIS_TETO_CUSTO_MENSAL_USD`, o Perguntar fica desligado e o Verificar texto roda só por regras. O custo é calculado pelo preço por milhão de tokens, dado no ambiente.
4. **RN-705:** o histórico guarda só o Perguntar. Um texto colado no Verificar texto pode ter dados de clientes (RN-702).
5. **RN-405:** entra nos dois modos. A "frase da afirmação" é a frase que contém a citação, sem o trecho da citação.
6. **Citação extraída por LLM (achado do revisor-rn), com duas travas:**
   - Os números do `dispositivo_escrito` devolvido pelo LLM têm de aparecer no trecho (algarismos, romanos ou por extenso), assim como "único", a letra da alínea e o sufixo "-A". Se não aparecerem, a citação é ignorada (RN-208): o LLM não pode inventar o dispositivo.
   - Uma citação extraída pelo LLM nunca vira CORRIGIDA. O que seria correção vira DIVERGENTE com o alvo como candidato (Motivo `CORRECAO_LLM`), coerente com a RN-503.

## Regras de implementação (fora das RN)

- **RN-706:**
  - O teto é conferido antes de cada uso do LLM. Uma resposta já iniciada termina, então o gasto pode passar do teto pelo custo de uma resposta.
  - Também é conferido antes de cada regeneração e de cada extração por LLM.
  - O LLM desliga quando falta preço para um modelo usado, porque o gasto deixaria de ser medido.
  - O cache não tem preço próprio: a leitura conta como entrada e a escrita como 125% da entrada, o que erra para cima.
  - Com outro modelo de extração, é preciso dar os preços dele (`IPSIS_LLM_PRECO_EXTRACAO_*`).
- **RN-704:** o limite diário por IP é um só para as duas abas. O de caracteres vale para a pergunta.
- **RN-504:**
  - Regenera enquanto a última versão tiver DIVERGENTE, até `MAX_REGENERACOES` vezes.
  - Fica a versão com menos DIVERGENTE, contadas depois de aplicar as correções; no empate, a mais recente.
  - Se a regeneração falhar, fica a melhor versão até ali, e o `Final` sai normalmente.
  - O retorno ao LLM traz o trecho, a explicação (template) e o texto oficial do dispositivo citado e dos candidatos.
- **Contexto do RAG:**
  - 8 artigos por pergunta, cada um com no máximo 8.000 caracteres e o aviso de corte.
  - Cada artigo vem com o cabeçalho na forma escrita (`escrever_id`), para o LLM citar numa forma que a extração lê.
- **Correções no Perguntar:** são aplicadas como no Verificar texto (`verificar_texto`). A interface mostra o original riscado (RN-502).
- **SSE:** as posições vêm em code points. O frontend converte para UTF-16, como na etapa 6.

## Ajustes da revisão (revisor-rn)

- Achado 1: as duas travas da decisão 6.
- Achado 2: streaming interrompido (aba fechada ou erro) registra o uso. Sem o uso final, conta a entrada do snapshot e o limite de tokens de saída como pior caso (RN-706).
- Achado 3: falta de preço para o modelo de geração ou de extração desliga o LLM já na construção do `ControleDeCusto`, e não só depois da primeira chamada.
- Achado 4: se a regeneração falha, a tela diz que a regeneração não foi concluída, e não que a regenerada tinha mais divergentes.
- Achado 5: o pedido longo demais (413) não gasta a cota diária do IP (RN-704).
- Achado 6: fluxo SSE cortado sem `final` nem `erro` vira alerta, sem resultado nem histórico.
- Sugestões não aplicadas: mínimo de palavras da frase antes da busca, logar o modo da busca (só lexical ou híbrida) e marcar revogados no contexto do RAG.

## Armadilhas

- A primeira subida da API calcula os embeddings de cerca de 3.500 artigos, o que leva perto de 1,5 min. Rode antes `python -m ipsis.rag`.
- O SDK 2.x manda a versão de API `2026-10-21`, que recusa `temperature`, `top_p` e `top_k`. Não use esses parâmetros.
- O `claude-opus-5-5` não aceita `thinking: disabled` nem prefill. O esforço (`output_config.effort`) é o controle.
- Ler o `.env` é bloqueado nesta sessão. Sem `ANTHROPIC_API_KEY`, nenhuma chamada real ao provedor foi feita: todos os testes usam um LLM falso.
- Para a conferência visual, use um servidor com LLM falso cujo roteiro dependa das mensagens, e não de um contador: o contador persiste entre as páginas.

## Pendências

- **Chamada real ao provedor:** não foi testada, por falta de chave na sessão. O formato do esquema JSON (`type: ["string", "null"]`) e os `fallbacks` só serão confirmados numa chamada real.
- **Qualidade da busca:** não foi medida. A busca híbrida acerta mais em umas perguntas (LGPD) e menos em outras (capacidade civil no CC). Fica para as linhas de base (RN-807, etapa 8).
- **RN-704 e RN-706 com mais de um worker:** o limite por IP fica por processo. O teto fica num SQLite compartilhado, mas sem transação entre a conferência e o uso.
- **Pendências que vêm de antes:** LexML para LC e DL; etapa 2b; RN-802.
