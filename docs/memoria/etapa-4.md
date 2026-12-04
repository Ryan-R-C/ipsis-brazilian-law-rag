# Memória — Etapa 4: extração e normalização (RN-2xx e RN-3xx)

Data: 01/12/2026. RN vigentes: v1.4 (sem mudança nesta etapa).

## Resultado

- `backend/src/ipsis/citacoes/`:
  - `numeros.py`: ordinal e milhar (RN-302), romanos (RN-304) e ano com dois dígitos (RN-205).
  - `texto.py`: texto "dobrado" (minúsculas e sem acentos, caractere a caractere, com as mesmas posições do original), parágrafos, trechos entre aspas e frases.
  - `dispositivos.py`: leitor da parte "dispositivo" (`LeitorDeDispositivo.cadeia`), expansão de listas e intervalos (RN-203), caminho canônico com a leitura alternativa (RN-303 a RN-305).
  - `diplomas.py`: menções a diploma (apelido, norma por número, nome fora do dicionário) e `resolver_diploma` (RN-301).
  - `extracao.py`:
    - `extrair_por_regra(texto)` devolve `list[Citacao]`;
    - `extrair(texto, extrator_llm=...)` devolve `ResultadoExtracao`, que junta as regras e o LLM (RN-201 e RN-208).
  - `normalizacao.py`: `normalizar(citacao, hoje=...)` devolve `CitacaoNormalizada`, um tipo extra com:
    - `diploma_id`, `norma` (tipo, número e ano), `apelido_desconhecido` e `diplomas_possiveis`;
    - `caminho`, `dispositivo_id`, `hierarquia_impossivel` e `leitura_alternativa_id` (RN-305);
    - `romano_invalido` (RN-304, T2) e `dispositivo_ilegivel` (só vem do LLM: na dúvida, DIVERGENTE).
- `backend/src/ipsis/base/diplomas_rn.py`: tipo, número e ano dos 12 diplomas das RN-101 e RN-102. Os quatro da base são conferidos com `diplomas.json` por teste.
- **Testes:**
  - `tests/test_citacoes_numeros.py`, `tests/test_citacoes_extracao.py` e `tests/test_citacoes_normalizacao.py`;
  - `tests/test_citacoes_conjunto.py`, que cobre três idas e voltas:
    - todo dispositivo da base, escrito pelo `gerador/escrita.py` nas três formas, volta ao mesmo ID;
    - todo T7 possível volta à leitura certa;
    - os 440 casos do conjunto dão exatamente a citação do ouro (posição, trecho e texto citado) e o `dispositivo_citado`. É o recall da extração no conjunto injetado: 100%.

## Decisões do usuário (plano da etapa 4)

1. **Texto citado (RN-206):**
   - itens de lista ou intervalo não recebem texto citado;
   - aspas vizinhas de duas citações na mesma frase ficam sem dono;
   - "imediatamente" quer dizer que não há outra citação nem outras aspas no meio;
   - uma citação com dois trechos entre aspas fica sem nenhum.

   O motivo é que o texto de um dispositivo atribuído a outro vira CORRIGIDA no passo 5b, ou seja, correção indevida.
2. **Lei sem ano (RN-301):** resolve só quando tipo e número casam com exatamente um diploma das RN-101 e RN-102. Senão, fica a `norma` com `ano=None` e o validador vai ao passo 1e.
   - Com ano, o tipo, o número e o ano precisam casar. Um ano errado fica como norma fora da base, que o LexML decide (1a ou 1b, como o T1 do gerador).
3. **Parágrafo (RN-204):** é o trecho entre quebras de linha, qualquer quebra.
4. **Caixa das menções soltas:** "constituição" minúscula solta não é menção e não conta para a herança. Junto de um dispositivo, vale qualquer caixa. A resolução ignora a caixa (RN-110).
   - Na implementação, a exigência de alguma maiúscula vale para qualquer apelido solto. "código civil" minúsculo solto também não conta.

## Regras de implementação (fora das RN)

- **Diploma fora do dicionário:** vira `apelido_desconhecido` (passo 1d) e é herdado. Isso inclui:
  - nome de norma com maiúscula e complemento ("Decreto nº 9.580/2018", "Lei Maria da Penha", "Constituição do Estado de São Paulo");
  - apelido com ano que o dicionário não tem ("CF/1988", "CPC de 1939");
  - sigla junto de dispositivo ("art. 20 da LINDB").

  Sem isso, o artigo herdaria o diploma anterior. O mais longo vence: "Código Civil Português" não é CC.
- **Anáforas:** "desta Lei", "do mesmo diploma", "do Código" ou "da lei" sozinhos contam como sem diploma e herdam.
- **Aspas:** citações e menções dentro de aspas não são extraídas, porque são remissões do texto citado. As aspas reconhecidas são “ ”, « » e "; as simples não, por causa do apóstrofo.
- **Lista:**
  - Com rótulo no plural ("arts. 186 e 187", "§§ 1º e 2º", "incisos I a III"), ou romanos soltos depois de vírgula ("art. 5º, I e II").
  - Também vale "art. 186 e art. 187 do CC", ou seja, cadeias ligadas só por vírgula, "e" ou "ou", em que a última tem diploma.
  - Com artigo no meio ("o art. 186 e o art. 187 do CC"), não é lista: a primeira herda ou fica sem diploma.
- **Intervalo:** com sufixo nas pontas ("1.071-A a 1.071-C"), ou decrescente, só as pontas.
- **Romano sem a palavra "inciso":** só em maiúsculas e depois de vírgula. Antes, testa se é diploma: "art. 6º, CDC" é diploma, não romano inválido.
- **Alínea sem a palavra "alínea":** só depois de inciso e seguida de pontuação ("art. 5º, I, a, da CF").
- **`cpt`:** sai no ID só quando é o nível mais profundo ("caput do art. 5º" vira `art5.cpt`). Com filho, é omitido (RN-303).
- **Fim de frase:** é um ponto, "!" ou "?" seguido de espaço, fora de aspas. Pontos de abreviação ("art.", "n.", "p.") não contam. "CF." e "CC." no fim da frase terminam a frase.
- **LLM (RN-201 e RN-208):**
  - Só recebe frases com indício (art, §, inciso, alínea, lei, decreto) fora do que as regras cobriram.
  - A resposta precisa ser uma lista de `CitacaoLLM`, cada uma com:
    - trecho literal na frase;
    - dispositivo legível pelo mesmo leitor das regras.

    Qualquer erro ignora a frase e soma em `falhas_llm`. O log guarda só o tipo da exceção, sem texto (RN-701).
  - O que se sobrepõe a uma citação específica das regras é descartado.
  - A genérica das regras dentro de uma citação do LLM dá lugar a ela.
  - A citação do LLM sem diploma herda do parágrafo.
  - Sem extrator, conta `trechos_sem_llm`.

## Ajustes da revisão (`revisor-rn`)

Cada ajuste tem teste em `test_citacoes_extracao.py`.

- **Apelido em sigla** ("CF", "CPC/15", "NCPC") só em maiúsculas. Assim, "cf." (confira) não vira a CF.
- **Qualificador depois do apelido** deixa o diploma fora do dicionário (passo 1d). Exemplos: "Código Civil antigo", "CPC antigo", "Código Penal militar", "constituição estadual", "Constituição paulista", "Código Civil francês" e "brasileiro".
  - A lista de qualificadores e gentílicos está em `diplomas.py`.
  - Sem isso, o texto do CC/1916 ou de uma constituição estadual seria "corrigido" no 5c.
- **Depois de "do/da" junto de dispositivo,** dois casos viram diploma desconhecido, em vez de anáfora ou herança:
  - nome com maiúscula: "da Convenção Americana", "do Ato das Disposições…";
  - "lei"/"código" com complemento: "da lei municipal nº 1.234/2010", "da lei de licitações".
- **Aspas terminadas em ponto final** encerram a frase. A citação que vem depois delas não recebe o texto citado.
- **Diploma antes da cadeia:** o passo "diploma antes" roda antes da junção de lista. Assim, "CF, art. 5º, e art. 186 do CC" dá CF:art5.
- **"art. 186 e 187 do CC"** (artigo no singular) vira lista, mas só quando o diploma vem logo depois. Assim, "art. 5º da CF e 6 meses" não vira art. 6.
- **Números no nome de norma** não engolem o ponto final. "Lei 8.078." volta a ser CDC.
- **Sufixo do artigo:** só colado ao hífen. "art. 5º - a CF" não vira art5A.
- **LLM:**
  - `texto_citado` tem de ser exatamente um trecho entre aspas da mesma frase;
  - `diploma_escrito` tem de estar dentro do `trecho`;
  - senão, a frase é ignorada como formato inválido (RN-208).
- **Contrato para a etapa 5:**
  - `dispositivo_id` pode terminar em `.cpt`, no formato da RN-303. O validador canoniza com `base.ids.canonizar_id` antes de buscar na base. Sem isso, "caput do art. 5º" cairia no 3b.
  - `diplomas_rn.py` resolve por número também os 8 diplomas da 2b, pela tabela das RN, ainda não conferida (RN-103). Na base atual, isso não muda nada, porque eles também resolvem pelo apelido. Conferir quando a 2b for feita.

## Armadilhas

- O mypy reclama de nome reaproveitado em walrus (`a := ...`) dentro da mesma função.
- O isort do ruff trata `ipsis` como terceiro nos testes. Rode `ruff check --fix`.
- `escrita.py` (avaliação) e `citacoes/` têm cada um o seu conversor de romanos. O teste de ida e volta mantém os dois coerentes.

## Pendências

- **Etapa 5:** o validador consome `CitacaoNormalizada`:
  - passo 1: `norma`, `apelido_desconhecido` e `diplomas_possiveis`;
  - passo 3a: `hierarquia_impossivel` e `leitura_alternativa_id`;
  - T2: `romano_invalido`;
  - `dispositivo_ilegivel`: DIVERGENTE.
- **Etapa 5:** citar um diploma da RN-101 que ainda não está na base (CDC, CP etc.) resolve o `diploma_id`, mas não há passo na RN-402 para ele. É a lacuna registrada na etapa 3.
- **Etapa 7:** o cliente LLM real implementa `ExtratorLLM` em `llm/`.
- **Candidatos ao dicionário da RN-110,** só se o produto quiser, porque hoje vão para FORA_DA_BASE: "CF de 1988", "CF/1988", "CC de 2002" e "Código Civil Brasileiro".
- **Recall da extração em texto livre** só se mede com as respostas reais de LLMs rotuladas à mão (RN-802).
