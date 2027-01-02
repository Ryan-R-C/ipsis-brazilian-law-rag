## 7. Validação

**RN-401 — Determinismo.** Com a mesma base e a mesma citação, o validador produz sempre o mesmo resultado. Nenhuma chamada a LLM decide o `estado`.

**RN-402 — Ordem de verificação.** Para cada citação específica, a primeira condição atendida decide o resultado.

1. **O diploma não foi resolvido.**
   - a. É uma norma identificada por tipo + número + ano, fora da base, que existe nos metadados do LexML → FORA_DA_BASE.
   - b. É uma norma identificada por tipo + número + ano que não existe nos metadados do LexML → T1, DIVERGENTE.
   - c. O LexML está indisponível → FORA_DA_BASE com aviso VERIFICACAO_INCOMPLETA.
   - d. É um apelido fora do dicionário → FORA_DA_BASE.
   - e. Não há diploma (RN-204), ou o apelido casa com mais de um diploma → T9, DIVERGENTE, com os diplomas possíveis como candidatos.
2. **A citação aponta explicitamente um diploma revogado** (CPC_1973, CC_1916) → T6, DIVERGENTE, com explicação de que o diploma está revogado.
3. **O dispositivo não existe no diploma.**
   - a. Há hierarquia impossível (RN-305), a leitura no nível correto existe e é única e, se houver texto citado, ele bate (RN-404, mesmo curto) com essa leitura. Se essa leitura está vigente → T7, CORRIGIDA; se está REVOGADA ou VETADA → T7 + T6, DIVERGENTE, com ela como candidata. Se o texto citado não bate com ela, segue para o passo 3b.
   - b. O texto citado bate (RN-404) com exatamente um dispositivo vigente da base → CORRIGIDA para ele: T3 se for do mesmo diploma, T4 se for de outro.
   - c. O texto citado bate só com dispositivo de diploma revogado → T4 + T6, DIVERGENTE (ex.: "esse texto é do CPC/1973").
   - d. Nenhum dos casos acima → T2, DIVERGENTE, com candidatos (RN-405).
4. **O dispositivo existe, mas está REVOGADO ou VETADO** → T6, DIVERGENTE. A explicação inclui `revogado_por`, quando houver.
5. **O dispositivo existe, está vigente e há texto citado.**
   - a. O texto citado bate com o dispositivo citado, inclusive quando o trecho pertence a um descendente dele (ex.: trecho de um inciso citado só como "art. 5º") → CONFERIDA. O `dispositivo_id` é o do dispositivo citado, e `dispositivo_trecho_id` aponta o descendente mais profundo onde o trecho foi achado (ou o próprio dispositivo citado). Esse caso nunca produz CORRIGIDA.
   - b. O texto citado bate com exatamente um outro dispositivo vigente, que não seja descendente do citado → CORRIGIDA: T3 se for do mesmo diploma, T4 se for de outro.
   - c. O texto citado tem pelo menos `MIN_PALAVRAS_TEXTO_CITADO` palavras, a similaridade com o dispositivo citado é ≥ `LIMIAR_SIMILARIDADE_T5` e nenhum outro dispositivo bate → T5, CORRIGIDA: o texto citado é trocado pelo oficial. Se o dispositivo tiver `alterado_por`, entram também T6 e o aviso REDACAO_ALTERADA.
   - d. Nenhum dos casos acima → T5, DIVERGENTE.
6. **O dispositivo existe, está vigente e não há texto citado** → CONFERIDA. Aqui se confere só existência e vigência; um número trocado sem texto citado só aparece no experimento T8 (RN-408).
7. **Aviso posterior:** uma citação CONFERIDA ou CORRIGIDA cujo dispositivo tem `data_ultima_alteracao` nos últimos `DIAS_ALTERACAO_RECENTE` dias recebe o aviso ALTERACAO_RECENTE.

**Hierarquia impossível com as duas leituras.** Antes do passo 4, se há hierarquia impossível (RN-305) e tanto o dispositivo escrito quanto a leitura no nível correto existem na base:

- sem texto citado → T7, DIVERGENTE, com as duas leituras como candidatas;
- com texto citado que bate (RN-404, mesmo curto) só com a leitura no nível correto → como no passo 3a;
- com texto citado que bate só com o dispositivo escrito → seguem os passos 4 a 6 com ele;
- nos demais casos → T7, DIVERGENTE, com as duas leituras como candidatas.

**Diploma ainda não ingerido.** Depois do passo 2, se o diploma foi resolvido (RN-301) mas não está na base, o resultado é FORA_DA_BASE com aviso VERIFICACAO_INCOMPLETA. *(Caso dos diplomas da RN-101 cuja ingestão ainda não foi feita; não é erro de quem cita.)*

**Dispositivo sem ID canônico.** Depois do passo 2, se o dispositivo escrito tem sufixo encadeado (RN-302), o resultado é FORA_DA_BASE com aviso VERIFICACAO_INCOMPLETA. Esse caso nunca produz CONFERIDA nem CORRIGIDA.

**Citação de estrutura fora do padrão.** Depois do passo 2, se o dispositivo citado é um dos listados como de estrutura fora do padrão (RN-105), ou é a posição que um deles tem na fonte (ex.: inciso da alínea a), o resultado é FORA_DA_BASE com aviso VERIFICACAO_INCOMPLETA, com ou sem texto citado.

**Bloqueio por estrutura fora do padrão.** Nos passos 3b e 5b, se o dispositivo achado está listado como de estrutura fora do padrão (RN-105), ou tem um descendente listado, não há correção. O resultado é DIVERGENTE, com o tipo de erro que a correção teria (T3 ou T4), e o dispositivo achado como candidato. No passo 3a e na hierarquia impossível com as duas leituras, se a leitura no nível correto está listada, não há correção: o resultado é T7, DIVERGENTE, com ela como candidata.

**Bloqueio por bloco de alteração.** Nos passos 3b e 5b, se o texto citado também bater (RN-404) com um texto de outra norma reproduzido em dispositivo da base (RN-105), não há correção. O resultado é DIVERGENTE, com o tipo de erro que a correção teria (T3 ou T4), e os candidatos incluem o dispositivo achado e o dispositivo que reproduz o texto.

**RN-403 — Listas e intervalos.** Cada citação expandida (RN-203) é validada separadamente.

**RN-404 — Quando o texto citado "bate".** Primeiro, os dois textos são normalizados: Unicode NFC, minúsculas, espaços colapsados, aspas e travessões unificados, pontuação final removida, anotações como "(Redação dada…)" retiradas e rótulos de dispositivo ("Art. 5º", "§ 1º", "Parágrafo único", "I –", "a)") retirados. O texto citado bate quando, depois disso, é um trecho contínuo do texto oficial e tem pelo menos `MIN_PALAVRAS_TEXTO_CITADO` palavras. Um texto citado mais curto pode confirmar o próprio dispositivo citado (passo 5a), mas NÃO DEVE ser usado para procurar outro dispositivo (passos 3b e 5b).

O texto citado é comparado com o texto integral do dispositivo: o seu próprio texto seguido do texto dos seus descendentes, na ordem da base. Ao procurar outro dispositivo (passos 3b e 5b), conta só o dispositivo mais profundo cujo texto integral contém o texto citado; os ascendentes dele não contam como outro dispositivo para a RN-406.

**RN-405 — Candidatos.** Quando o resultado for DIVERGENTE, o sistema mostra até `MAX_CANDIDATOS` candidatos, nesta ordem de prioridade: maior similaridade com o texto citado; busca lexical e semântica da frase da afirmação no mesmo diploma; dispositivos vizinhos (dois artigos antes e dois depois). Um candidato nunca vira correção automática.

**RN-406 — Unicidade.** "Exatamente um" quer dizer que um único dispositivo vigente da base atende ao critério. Se dois ou mais atenderem, o resultado é DIVERGENTE, com esses dispositivos como candidatos.

**RN-407 — FORA_DA_BASE não é erro.** Esse estado não conta como divergência na interface nem como falha de detecção na avaliação.

**RN-408 — T8 experimental.** Com `T8_EXPERIMENTAL` ativo, um juiz (LLM) avalia se o dispositivo conferido sustenta a afirmação. O resultado vai só para `experimental_t8` e para a avaliação. Ele NÃO DEVE mudar o `estado` e NÃO DEVE ser exibido no MVP.
