# Regras de negócio — Ipsis (RAG jurídico com autovalidação de citações)

Versão 1.7 · 03/12/2026 · Origem: [documento de questões de produto](questoes-de-produto.md) (nove decisões fechadas em 30/11/2026).

Este arquivo é a especificação do comportamento do sistema. Cada regra tem um ID estável (`RN-xxx`), e o código e os testes que a implementam citam esse ID. Mudar uma regra é uma decisão de produto: primeiro se atualiza este arquivo, depois o código.

- **DEVE** = obrigatório · **NÃO DEVE** = proibido · **PODE** = opcional.
- Valores em `MAIUSCULAS` são parâmetros configuráveis (seção 12) e nunca ficam fixos no código.
- Os exemplos mostram só a **forma** das citações. Texto de lei usado em teste vem sempre da base (RN-806).

---

## 1. Glossário

| Termo | Definição |
| --- | --- |
| Diploma | Norma inteira: Constituição, lei ou decreto-lei. Ex.: Código Civil (Lei 10.406/2002). |
| Dispositivo | Unidade do texto de um diploma: artigo, caput, parágrafo, inciso, alínea ou item. |
| Base | Cópia dos diplomas cobertos, coletada de fontes oficiais, com data de coleta. |
| Citação | Trecho do texto analisado que menciona um diploma, um dispositivo ou ambos. |
| Citação específica | Citação que aponta um dispositivo. Ex.: "art. 186 do CC". |
| Referência genérica | Citação só ao diploma, sem dispositivo. Ex.: "conforme o Código Civil". |
| Texto citado | Trecho entre aspas atribuído a uma citação. |
| Candidato | Dispositivo da base que pode ser o que a citação quis indicar. |
| Correção indevida | Citação marcada como CORRIGIDA que estava correta, ou que foi corrigida para o dispositivo errado. É o pior erro do sistema. |
| Modo Perguntar | O usuário faz uma pergunta; o RAG gera a resposta e o validador a confere. |
| Modo Verificar texto | O usuário cola um texto (de qualquer LLM ou dele mesmo); só o validador roda. |

## 2. Tipos de erro

| Código | Nome | Quando ocorre | Estados possíveis |
| --- | --- | --- | --- |
| T1 | Diploma inexistente | O diploma citado não existe. | DIVERGENTE |
| T2 | Dispositivo inexistente | O diploma existe, mas o dispositivo não. | DIVERGENTE |
| T3 | Número trocado | O texto citado pertence a outro dispositivo do mesmo diploma. | CORRIGIDA, DIVERGENTE |
| T4 | Diploma trocado | O texto citado pertence a um dispositivo de outro diploma. | CORRIGIDA, DIVERGENTE |
| T5 | Texto citado divergente | O texto entre aspas não confere com a redação oficial do dispositivo citado. | CORRIGIDA, DIVERGENTE |
| T6 | Revogado ou alterado | O dispositivo ou o diploma está revogado ou vetado, ou o texto citado é uma redação anterior. | DIVERGENTE, ou aviso junto de CORRIGIDA |
| T7 | Hierarquia errada | O nível está trocado, como parágrafo escrito como inciso ou o contrário. | CORRIGIDA, DIVERGENTE |
| T8 | Afirmação sem suporte | O dispositivo existe, mas não diz o que a resposta afirma. | Só experimental (RN-408) |
| T9 | Referência ambígua | Não dá para saber a qual diploma a citação se refere. | DIVERGENTE |

---

## 3. Escopo da base

**RN-101 — Diplomas cobertos.** A base DEVE conter exatamente estes diplomas vigentes:

| ID | Diploma | Tipo e número | Data |
| --- | --- | --- | --- |
| CF | Constituição da República Federativa do Brasil | Constituição | 05/10/1988 |
| CC | Código Civil | Lei 10.406 | 10/01/2002 |
| CPC | Código de Processo Civil | Lei 13.105 | 16/03/2015 |
| CP | Código Penal | Decreto-Lei 2.848 | 07/12/1940 |
| CPP | Código de Processo Penal | Decreto-Lei 3.689 | 03/10/1941 |
| CLT | Consolidação das Leis do Trabalho | Decreto-Lei 5.452 | 01/05/1943 |
| CDC | Código de Defesa do Consumidor | Lei 8.078 | 11/09/1990 |
| CTN | Código Tributário Nacional | Lei 5.172 | 25/10/1966 |
| ECA | Estatuto da Criança e do Adolescente | Lei 8.069 | 13/07/1990 |
| LGPD | Lei Geral de Proteção de Dados Pessoais | Lei 13.709 | 14/08/2018 |

**RN-102 — Diplomas só para diagnóstico.** A base DEVE conter também, marcados como revogados, o CPC/1973 (ID `CPC_1973`, Lei 5.869, 11/01/1973) e o CC/1916 (ID `CC_1916`, Lei 3.071, 01/01/1916). Eles servem só para diagnosticar T4 e T6 e nunca produzem CONFERIDA.

**RN-103 — Conferência dos identificadores.** Na ingestão, o tipo, o número e a data de cada diploma DEVEM ser conferidos contra os metadados da fonte oficial; se houver divergência, a ingestão daquele diploma é interrompida. A URN LexML do diploma DEVE vir da fonte, nunca montada à mão. *(As tabelas das RN-101 e RN-102 também foram escritas por um LLM: a ingestão é quem as confirma.)*

**RN-104 — Fonte oficial.** Cada diploma DEVE ter uma única fonte canônica registrada (`fonte`, `url`, `data_coleta`). Só valem fontes oficiais: Planalto, Senado (normas.leg.br e dados abertos), LexML e Câmara. NÃO DEVE usar sites privados.

**RN-105 — Granularidade.** Cada dispositivo DEVE ser armazenado separadamente, até o nível de item, com sua posição na hierarquia (pai e filhos) e sua ordem. Texto de outra norma reproduzido dentro do dispositivo que a altera (ex.: "… passa a vigorar com a seguinte redação: …") não vira dispositivo do diploma nem entra no texto dele. Ele fica guardado à parte, ligado ao dispositivo que contém a alteração, e é contado no relatório da ingestão. Quando a fonte põe um dispositivo numa hierarquia que a RN-303 não representa (ex.: incisos dentro de uma alínea), ele fica no nível mais próximo que a RN-303 aceita, e o relatório da ingestão lista esse dispositivo como de **estrutura fora do padrão**, com a posição que ele tem na fonte (ex.: inciso da alínea a). Ver os bloqueios na RN-402.

**RN-106 — Status do dispositivo.** Cada dispositivo DEVE ter `status` ∈ {`VIGENTE`, `REVOGADO`, `VETADO`}. A ingestão DEVE reconhecer as marcações do texto oficial, como "(Revogado)", "(Revogada pela Lei …)" e "(VETADO)". Quando a fonte indicar a norma revogadora, ela vai em `revogado_por`. Decisões judiciais não alteram texto nem status na base: versões da fonte geradas por decisão judicial são ignoradas (jurisprudência está fora de escopo, seção 13). Quando a fonte marcar o artigo e o seu caput com status diferentes (ex.: artigo revogado e caput reincluído), vale o status do caput vigente, com o texto, a norma e as anotações dele; o caso é listado no relatório da ingestão. Supressão de dispositivo por norma posterior equivale a revogação, e essa norma vai em `revogado_por`. A supressão só da aplicabilidade (ex.: suspensão temporária da eficácia) não muda o status. Um dispositivo deslocado para outra posição (ex.: por emenda constitucional que reorganiza seções) fica só na posição nova, com o histórico da anterior. Um dispositivo incluído por medida provisória e depois incluído com o mesmo texto pela lei de conversão fica uma só vez, como incluído pela lei; se os textos diferirem, a ingestão registra erro no relatório. Os dois casos são contados no relatório da ingestão.

**RN-107 — Última alteração.** Quando a fonte indicar que a redação do dispositivo foi dada por outra norma ou que o dispositivo foi incluído por outra norma (ex.: "(Redação dada pela Lei nº …)", "(Incluído pela Lei nº …)"), essa norma vai em `alterado_por` e a data dela em `data_ultima_alteracao`. Havendo mais de uma, vale a mais recente. Se a fonte não trouxer a data completa da norma, ela é buscada nos metadados do LexML; se ainda assim faltar, o campo fica vazio e o caso é contado no relatório da ingestão. Quando a fonte indicar redação restaurada (ex.: pela perda de eficácia de medida provisória), vale a norma que deu a redação restaurada; se for a redação original, `alterado_por` e `data_ultima_alteracao` ficam vazios. Como a renumeração, o deslocamento não conta como alteração. Redação promulgada após a rejeição de veto vale como dada pela lei vetada, com a data dela. Redação corrigida por retificação vale como dada pela norma retificada, com a data dela. Ajuste de redação decorrente de outra alteração (ex.: pontuação mudada ao incluir um inciso) conta como alteração pela norma que o causou.

**RN-108 — Vigência.** A base representa só o texto vigente na `data_coleta`. Não há multivigência (texto na data dos fatos) no MVP.

**RN-109 — Atualização e data da base.** A base DEVE ser reconstruível por um único comando e atualizada a cada `INTERVALO_ATUALIZACAO_DIAS`. A "data da base" exibida ao usuário é a menor `data_coleta` entre os diplomas.

**RN-110 — Apelidos.** A resolução de nomes usa um dicionário fechado e versionado. A comparação ignora maiúsculas, acentos e espaços extras.

| Expressões | Resolve para |
| --- | --- |
| CF, CF/88, CRFB, CRFB/88, Constituição, Constituição Federal, Constituição Federal de 1988, Carta Magna, Constituição da República Federativa do Brasil | CF |
| CC, CC/02, CC/2002, Código Civil, NCC, Novo Código Civil, Código Civil de 2002 | CC |
| CC/16, CC/1916, Código Civil de 1916, antigo Código Civil, Código Civil dos Estados Unidos do Brasil | CC_1916 |
| CPC, CPC/15, CPC/2015, NCPC, Novo CPC, CPC de 2015, Código de Processo Civil, Novo Código de Processo Civil, Código de Processo Civil de 2015 | CPC |
| CPC/73, CPC/1973, CPC de 1973, antigo CPC, Código de Processo Civil de 1973 | CPC_1973 |
| CP, Código Penal | CP |
| CPP, Código de Processo Penal | CPP |
| CLT, Consolidação das Leis do Trabalho | CLT |
| CDC, Código de Defesa do Consumidor, Código de Proteção e Defesa do Consumidor | CDC |
| CTN, Código Tributário Nacional | CTN |
| ECA, Estatuto da Criança e do Adolescente | ECA |
| LGPD, Lei Geral de Proteção de Dados, Lei Geral de Proteção de Dados Pessoais | LGPD |

A tabela inclui o nome completo de cada diploma das RN-101 e RN-102. Quando o nome completo de um diploma revogado coincide com o de um vigente (o CPC/1973 também se chama "Código de Processo Civil"), vale a regra a seguir. "Código Civil" e "CPC" sem ano resolvem para o diploma vigente; com ano antigo ou com o qualificador "antigo", para o revogado. Diplomas também são resolvidos por tipo + número + ano (RN-301).

---

## 4. Modelo de dados (contrato mínimo)

```text
Diploma
  id: str                      # "CC", "CPC_1973"
  nome: str
  tipo: CONSTITUICAO | LEI | LEI_COMPLEMENTAR | DECRETO_LEI
  numero: int | None           # None para a CF
  data: date
  urn: str                     # URN LexML vinda da fonte (RN-103)
  revogado: bool
  fonte: str
  url: str
  data_coleta: date

Dispositivo
  id: str                      # "{diploma}:{caminho}" — ver RN-303
  diploma_id: str
  pai_id: str | None
  ordem: int
  rotulo: str                  # como aparece na fonte: "Art. 186", "Parágrafo único", "LXXVIII"
  texto: str                   # texto oficial do próprio dispositivo, sem os filhos
  status: VIGENTE | REVOGADO | VETADO
  revogado_por: str | None
  alterado_por: str | None
  data_ultima_alteracao: date | None

Citacao
  inicio: int                  # posição no texto analisado
  fim: int
  trecho: str                  # como foi escrito
  tipo: ESPECIFICA | GENERICA
  diploma_escrito: str | None
  dispositivo_escrito: str | None
  texto_citado: str | None
  metodo_extracao: REGRA | LLM

ResultadoValidacao
  citacao: Citacao
  estado: CONFERIDA | CORRIGIDA | DIVERGENTE | FORA_DA_BASE | REFERENCIA_GENERICA
  erros: list[T1..T9]
  dispositivo_id: str | None   # dispositivo efetivamente conferido
  dispositivo_trecho_id: str | None  # descendente onde o texto citado foi achado (RN-402, passo 5a)
  correcao: Correcao | None    # só quando CORRIGIDA (RN-502)
  candidatos: list[str]        # até MAX_CANDIDATOS, quando DIVERGENTE
  avisos: list[ALTERACAO_RECENTE | VERIFICACAO_INCOMPLETA | REDACAO_ALTERADA]
  explicacao: str              # gerada por template (RN-608)
  experimental_t8: dict | None # nunca exibido no MVP (RN-408)

Correcao
  original: str
  novo: str
  motivo: T3 | T4 | T5 | T7
  dispositivo_id: str
```

Estados de validação: CONFERIDA, CORRIGIDA, DIVERGENTE e FORA_DA_BASE. REFERENCIA_GENERICA marca o que não é validado. CONFERINDO existe só na interface (RN-606).

---

## 5. Extração de citações

**RN-201 — Ordem de extração.** As regras (padrões e parser) rodam primeiro. O LLM só entra nos trechos que têm indício de citação (palavras como "art", "§", "inciso", "alínea", "lei", "decreto" ou um nome de diploma) e que as regras não reconheceram. Toda citação registra seu `metodo_extracao`.

**RN-202 — Formas reconhecidas por regra.** No mínimo as formas abaixo. Cada linha vira ao menos um caso de teste.

| Forma | Exemplo de forma |
| --- | --- |
| artigo + diploma | "art. 186 do CC", "artigo 186 do Código Civil" |
| diploma + artigo | "CF/88, art. 5º" |
| inciso romano sem a palavra "inciso" | "art. 5º, LXXVIII, da CF" |
| nível inferior antes do artigo | "inciso II do art. 1º", "§ 1º do art. 5º", "alínea a do inciso I do art. N" |
| parágrafo único | "parágrafo único do art. N", "art. N, parágrafo único" |
| caput | "caput do art. N" |
| número com ponto de milhar | "art. 1.015 do CPC" |
| artigo acrescido | "art. N-A" |
| lista | "arts. 186 e 187 do CC" |
| intervalo | "arts. 186 a 188 do CC" |
| lei por número | "Lei 8.078/90", "Lei nº 8.078, de 11 de setembro de 1990", "DL 5.452/43" |

**RN-203 — Expansão de listas e intervalos.** Listas DEVEM virar uma citação por dispositivo. Intervalos com até `MAX_INTERVALO` dispositivos também; acima disso, só as duas pontas são validadas.

**RN-204 — Herança de diploma.** Um dispositivo sem diploma explícito herda o último diploma citado no mesmo parágrafo. Se não houver nenhum, a citação recebe T9.

**RN-205 — Ano com dois dígitos.** "aa" vira 20aa quando aa ≤ (ano atual mod 100); caso contrário, 19aa. Ex.: "/90" → 1990.

**RN-206 — Texto citado.** Um trecho entre aspas (retas ou curvas) na mesma frase da citação, imediatamente antes ou depois dela, vira `texto_citado`.

**RN-207 — Referência genérica.** Menção a diploma sem dispositivo recebe tipo GENERICA e estado REFERENCIA_GENERICA. Ela não é validada, só contada.

**RN-208 — Falha da extração por LLM.** Se o LLM falhar ou devolver formato inválido, o trecho é ignorado e a falha é registrada (sem o texto, RN-701). Isso NÃO DEVE bloquear a validação das citações extraídas por regra.

---

## 6. Normalização

**RN-301 — Resolução do diploma.** O diploma é resolvido pelo dicionário (RN-110) ou por tipo + número + ano. Um apelido que não está no dicionário não é resolvido (ver RN-402, passo 1).

**RN-302 — Números.** "1º" a "9º" equivalem a "1" a "9". O ponto de milhar é removido ("1.015" → 1015). Sufixos de artigo acrescido ("-A", "-B") são preservados em maiúscula. Isso segue a técnica legislativa da LC 95/1998: numeração ordinal até o nono e cardinal a partir do décimo, e acréscimos identificados pelo mesmo número seguido de letra maiúscula após hífen. Um sufixo encadeado (ex.: "-M-A") não tem ID na RN-303: a extração NÃO DEVE descartar parte dele, e a citação segue para a RN-402 como dispositivo sem ID canônico.

**RN-303 — ID canônico do dispositivo.** Formato `{diploma}:{segmento}[.{segmento}…]`:

| Nível | Segmento | Exemplo |
| --- | --- | --- |
| artigo | `art{n}{LETRA?}` | `CC:art186`, `CPC:art1015`, `…:art{n}A` |
| caput | `cpt` (implícito quando há filho do caput) | `CF:art5.cpt` |
| parágrafo | `par{n}` ou `parunico` | `CF:art5.par1`, `CC:art927.parunico` |
| inciso | `inc{n}` (romano convertido para arábico) | `CF:art5.inc78` |
| alínea | `ali{letra}` | `…inc1.alia` |
| item | `item{n}` | `…alia.item2` |

Um inciso do caput omite o `cpt` (`CF:art5.inc78`); um inciso de parágrafo fica `art{n}.par{n}.inc{n}`. *Nota: o padrão LexML para identificar dispositivos dentro da URN não foi confirmado. Este ID é interno; se o padrão for adotado depois, ele será mapeado a partir daqui.*

**RN-304 — Algarismos romanos.** Incisos são escritos em romanos e convertidos para arábico. Um romano inválido torna a normalização impossível e a citação recebe T2.

**RN-305 — Hierarquia impossível.** Parágrafo com numeral romano (ex.: "§ LXXVIII") ou inciso com número arábico indica possível T7 (RN-402, passo 3a).

---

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

---

## 8. Correção e regeneração

**RN-501 — Origem única de CORRIGIDA.** Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado.

**RN-502 — O original é preservado.** Toda correção guarda `original`, `novo`, `motivo` e `dispositivo_id`, e a interface mostra o original riscado.

**RN-503 — Na dúvida, DIVERGENTE.** Qualquer exceção, empate ou dado faltante durante a validação de uma citação resulta em DIVERGENTE, nunca em CORRIGIDA ou CONFERIDA.

**RN-504 — Regeneração (só no modo Perguntar).** Se a resposta tiver ao menos uma citação DIVERGENTE, o sistema regenera até `MAX_REGENERACOES` vez(es). O LLM recebe a lista de citações divergentes, com explicações e os textos oficiais recuperados, e a nova resposta é validada. Fica a versão com menos citações DIVERGENTE; em caso de empate, a regenerada.

**RN-505 — Modo Verificar texto.** Nesse modo não há regeneração, e o texto do usuário só muda nas correções marcadas.

**RN-506 — Aviso quando o número muda.** Em uma correção T3 ou T4, a explicação DEVE dizer que o dispositivo foi identificado pelo texto citado e que o argumento precisa ser conferido.

---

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

---

## 10. Privacidade e operação

**RN-701 — Nada de texto do usuário guardado.** Textos enviados e respostas geradas NÃO DEVEM ser persistidos, nem em log. Os logs guardam só métricas, IDs de dispositivos, estados e tipos de erro.

**RN-702 — Aviso de privacidade.** Junto à entrada, a interface mostra: "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM {provedor}."

**RN-703 — Reportes.** Quando o usuário aceita ou reporta uma correção, o sistema guarda só `dispositivo_id`, estado, tipos de erro, ação e data, sem nenhum texto.

**RN-704 — Limites da demo.** Cada IP pode fazer até `LIMITE_REQUISICOES_POR_IP_DIA` requisições por dia, e cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres.

**RN-705 — Sem login.** O histórico fica só no navegador, e o usuário pode apagá-lo.

**RN-706 — Teto de custo.** Ao atingir `TETO_CUSTO_MENSAL_USD`, o modo Perguntar é desligado com uma mensagem, e o modo Verificar texto continua apenas com extração por regras.

---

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

---

## 12. Parâmetros

Os valores iniciais abaixo devem ser calibrados no conjunto de teste e, quando mudarem, atualizados aqui.

| Parâmetro | Valor inicial | Regra |
| --- | --- | --- |
| `INTERVALO_ATUALIZACAO_DIAS` | 7 | RN-109 |
| `MAX_INTERVALO` | 20 | RN-203 |
| `MIN_PALAVRAS_TEXTO_CITADO` | 5 | RN-404 |
| `LIMIAR_SIMILARIDADE_T5` | 0,6 (similaridade de 0 a 1; métrica abaixo) | RN-402 |
| `MAX_CANDIDATOS` | 3 | RN-405 |
| `DIAS_ALTERACAO_RECENTE` | 365 | RN-402 |
| `T8_EXPERIMENTAL` | falso | RN-408 |
| `MAX_REGENERACOES` | 1 | RN-504 |
| `LIMITE_REQUISICOES_POR_IP_DIA` | 20 | RN-704 |
| `LIMITE_CARACTERES_ENTRADA` | 10.000 | RN-704 |
| `TETO_CUSTO_MENSAL_USD` | a definir | RN-706 |
| `MIN_CASOS_POR_TIPO` | 20 | RN-802 |
| `LIMITE_CORRECAO_INDEVIDA` | 0 | RN-805 |

**Métrica de similaridade do T5 (RN-402, passo 5c).** Depois da normalização da RN-404, o texto citado e o texto integral do dispositivo citado são divididos em palavras. O texto citado é alinhado, palavra a palavra e na ordem (Ratcliff/Obershelp), ao trecho do texto oficial que melhor se alinha a ele; o trecho vai da primeira à última palavra casada. A similaridade é M ÷ max(palavras do texto citado, palavras do trecho), em que M é o número de palavras em comum. Assim, tanto palavras inventadas no texto citado quanto palavras omitidas do oficial baixam a nota. O texto oficial que substitui o citado na correção é esse trecho, e ele tem de estar inteiro no texto de um só dispositivo; senão não há correção (RN-503). Calibração em 02/12/2026 no conjunto injetado: alterações leves ficaram entre 0,90 e 0,94, e as pesadas entre 0,40 e 0,47.

## 13. Fora de escopo no MVP

Ficam de fora: jurisprudência e súmulas; Ato das Disposições Constitucionais Transitórias (ADCT); legislação estadual e municipal; texto vigente na data dos fatos (multivigência); login e histórico no servidor; relatório exportável; T8 visível ao usuário.

## Histórico

- 1.0 — 30/11/2026 — Versão inicial, a partir das decisões do documento de produto.
- 1.1 — 30/11/2026 — RN-106 (versões por decisão judicial ignoradas), RN-107 (inclusão por outra norma, data da norma alteradora, mais recente), RN-110 (nomes completos e por extenso), RN-402/RN-404 (texto integral, descendentes, `dispositivo_trecho_id` e rótulos retirados na normalização).
- 1.2 — 01/12/2026 — RN-106 (status do caput vigente prevalece sobre o do artigo), RN-107 (redação restaurada).
- 1.3 — 01/12/2026 — RN-106 (supressão, deslocamento e MP repetida pela lei de conversão), RN-107 (deslocamento, veto rejeitado, retificação e alteração indireta), seção 13 (ADCT).
- 1.4 — 01/12/2026 — RN-105 (texto de outra norma em bloco de alteração fica fora da base e guardado à parte), RN-402 (bloqueio da correção quando o texto citado bate com bloco de alteração).
- 1.5 — 02/12/2026 — RN-402: o passo 3a exige que o texto citado bata com a leitura no nível correto e trata a leitura revogada; o passo 5c exige `MIN_PALAVRAS_TEXTO_CITADO`; diploma resolvido e ainda não ingerido vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA; hierarquia impossível com as duas leituras existentes. Seção 12: métrica de similaridade do T5 (M ÷ maior lado), com o trecho oficial num só dispositivo.
- 1.6 — 03/12/2026 — RN-105 (dispositivo de estrutura fora do padrão listado no relatório), RN-302 (sufixo encadeado não é cortado), RN-402 (dispositivo sem ID canônico vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA; bloqueio da correção para dispositivo de estrutura fora do padrão).
- 1.7 — 03/12/2026 — RN-105 (a lista guarda a posição na fonte), RN-402 (citação de estrutura fora do padrão vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA; o bloqueio vale também para o achado com descendente listado e para o passo 3a).
