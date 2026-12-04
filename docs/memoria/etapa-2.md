# Memória — Etapa 2a: CPC, CF e LGPD

Data: 01/12/2026. RN vigentes ao fim: v1.4. A etapa 2 foi dividida: a **2a** (os três diplomas com árvore no normas.leg.br) está pronta; a **2b** (os oito sem árvore: CP, CPP, CLT, CDC, CTN, ECA, CPC/1973 e CC/1916) foi **adiada** por decisão do usuário, até haver fonte confiável.

## Resultado

- `dados/base/`: CC 3.922, CF 2.705, CPC 3.914 e LGPD 457 dispositivos, 0 erros. Data da base (RN-109): 30/11/2026, a do CC.
- Catálogo com CF, CPC e LGPD (`ingestao/catalogo.py`). URN de consulta da CF: `urn:lex:br:federal:constituicao:1988-10-05;1988`.
- Recortes de fixture: `recorte_{CPC,CF,LGPD}.json`, com os artigos de cada caso listados em `gerar_recortes.py`.
- `tests/test_base_diplomas.py`, antes `test_base_cc.py`, roda para todos os diplomas do catálogo.

## Fontes (achados de 01/12/2026)

- O **LexML voltou a responder** a partir da nuvem, com a página real e sem a verificação anti-robô. Isso abre caminho para o fallback de data da RN-107 e para a `ConsultaNormas` da RN-402 (etapa 5).
- O **Planalto** continua fechando a conexão ("Empty reply").
- **Compilação da Câmara** (o HTML que o normas.leg.br serve para os oito sem árvore): onde há árvore para comparar, ela está atrás. CC: 12/2024 contra 09/2025. CPC: 03/2025 contra 11/2025. LGPD: 10/2022 contra 02/2026. Nos oito, já cita normas de 2026, então o atraso varia por diploma e não é verificável sem o Planalto. Há ruído no texto ("Medi d a Provisória"), e o formato das anotações é outro ("Artigo acrescido pela…", "Vide…"). O CC/1916 só tem a publicação original.
- A árvore da CF não inclui o ADCT, que saiu do escopo na RN v1.3, seção 13.

## Tipos de versão novos (decisões da RN v1.3)

- `Suppression_By_Moviment` / `Insertion_By_Moviment` (CF, arts. 134 e 135, EC 80):
  - O nó antigo tem o texto "(Reposicionado)" e sai da base, contado em `deslocados`. O nó novo, com sufixo `,emc-80-…`, herda as versões do antigo.
  - Os dois são casados pela chave do id sem sufixos (`_chave`), e o texto anterior ao deslocamento precisa ser igual ao primeiro texto do nó novo.
  - O deslocamento não conta como alteração.
- `Rejected_Veto` (LGPD, art. 52): vale a lei vetada, tirada do nome da versão ("Publicação de Veto … Rejeitado da Lei nº … de dd/mm/aaaa"), com a data dela.
- `Text_Rectification` (CF, art. 7º, XXIX): vale a norma retificada, tirada do nome ("Retificação à … de dd/mm/aaaa").
- MP vigente repetida pela lei de conversão (LGPD, art. 55-C, V-B, MP 1.317/2025 e Lei 15.352/2026): fica o nó da lei, e a MP vai para `mp_repetidas_pela_lei`. Com texto diferente, é erro.
- Supressão fora de MP: REVOGADO, com a norma em `revogado_por` (37 na CF, todas por EC). A supressão de aplicabilidade mantém VIGENTE. A alteração indireta conta como alteração. As duas perguntas abertas da etapa 1 foram respondidas assim pelo usuário.

## Regras de implementação (fora das RN)

- **Tipo de versão desconhecido é recusado.** Na etapa 1, era pulado em silêncio, apesar do que dizia a docstring. A lista está em `TIPOS_CONHECIDOS`.
- No histórico, só são puladas as versões de `SEM_REDACAO` (renumeração, veto de alteração, supressão de aplicabilidade e inclusão por deslocamento). Qualquer outra versão encontrada antes da redação vira erro.
- A RN-107 só é calculada para dispositivo vigente (`_alteracao` devolve vazio para os demais).
- **`bloco.de.alteracao`** (o texto de outra lei que o artigo altera, "passa a vigorar com…"): RN-105 v1.4, opção C escolhida pelo usuário.
  - O conteúdo fica fora da base de dispositivos e é contado em `em_blocos_de_alteracao` (36 no CPC, 4 na LGPD).
  - O texto vai para `dados/base/<ID>.blocos.jsonl` (`BlocoAlteracao`, ligado ao dispositivo que o contém). O repositório o expõe por `blocos_alteracao()`.
  - Na etapa 5, o validador usa esses blocos para bloquear as correções dos passos 3b e 5b da RN-402 (resultado DIVERGENTE).
  - Exemplo real, fixado em teste: o bloco do `CPC:art1068` reproduz `CC:art274` e `CC:art2027`.
  - Opções descartadas: (A) só excluir, o que permitiria corrigir para o CC uma citação certa do art. 1.068 do CPC; (B) pôr o bloco no texto do artigo, o que duplicaria texto entre diplomas.

## Ajustes da revisão (`revisor-rn`)

- O deslocamento passou a ser conferido dos dois lados. A posição antiga só sai da base se houver exatamente uma posição nova com a mesma chave; sem isso, o dispositivo sumiria sem erro.
- Retificação ou veto rejeitado em que a norma extraída é o próprio diploma (mesma data) vira erro, porque a RN-107 não define esse caso. Não ocorre hoje.
- Mais de um `componente.autonomo.articulado` na fonte vira erro. É uma proteção para o caso de o ADCT aparecer na árvore da CF.
- Dentro de um bloco de alteração, só `omissis` é ignorado. Qualquer outro tipo de nó fora dos níveis de dispositivo vira erro, e bloco sem texto também.
- Ganharam teste a alteração indireta (`CC:art44.inc3`) e o status VIGENTE do equivalente de deslocados e de MPs repetidas.

## Armadilhas

- O `@id` da norma pode faltar enquanto o `name` existe, ou o contrário. Não tire conclusão a partir de um só dos dois.
- Ao sondar a fonte, `"Suppression_Version" in tipo` também pega `Applicability_Suppression_Version`. Compare por token.
- Sem a regra dos blocos de alteração, apareciam IDs como `LGPD:art60.art7`. O teste de padrão de ID em `test_base_diplomas.py` pega esse tipo de erro.

## Pendências

- **Para a etapa 5 (validador), sobre os blocos de alteração (2ª revisão):**
  - Se `blocos_alteracao()` falhar (por exemplo, num SQLite antigo sem a tabela), o resultado tem de ser DIVERGENTE (RN-503), nunca "sem blocos".
  - O texto do bloco junta os artigos reproduzidos com um espaço. Um trecho que atravesse dois artigos pode bater com o bloco, mas o efeito é só um DIVERGENTE a mais. As fronteiras entre artigos não ficam guardadas; se a explicação da RN-608 precisar delas, guardar segmentos com `id_fonte`.
  - O bloqueio vale para qualquer bloco da base, não só o do dispositivo citado. Exemplo real: o texto do `CPC:art1024` aparece no bloco do `CPC:art1067`, então uma citação que seria corrigida para ele dá DIVERGENTE.
- **Para a 2b:** um adaptador sem árvore precisa detectar os blocos de alteração. Gravar `blocos=None` não é "nenhum bloco": deixaria o texto de outra norma dentro do artigo, contra a RN-105.

- **2b, os oito diplomas sem árvore:** adiada. Os caminhos possíveis são o Planalto coletado no computador do usuário (Remote Control) ou a compilação da Câmara aceitando o atraso. O usuário decide quando retomar.
- `alterado_por` continua em dois formatos (com nome ou só com URN); o template da RN-608 precisa tratar os dois.
- A RN-102 (CPC/1973 e CC/1916) depende da 2b. Até lá, T4 e T6 com diploma revogado não têm base para diagnóstico.
