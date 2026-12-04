# Memória — Etapa 2b (oito diplomas pelo HTML do Planalto) e 2c (conjunto de teste regenerado)

Data: 03/12/2026. RN vigentes: v1.5 (sem mudança nesta etapa).

## Resultado

- **Fonte:** HTML compilado do Planalto. O usuário baixou os arquivos pelo próprio navegador, porque o Planalto recusa conexão a partir da nuvem.
  - Os arquivos ficam em `dados/fontes/planalto/`, versionados: os 8 `.htm`, o `fontes.txt` original do usuário e `<ID>.normas.json` (metadados do normas.leg.br).
  - `manifesto.json` traz URL, data da coleta e SHA-256 de cada arquivo.
  - `.gitattributes` marca `dados/fontes/**` como `-text`, para os bytes não mudarem.
- **Adaptador:** `ingestao/planalto_html.py` (`converter_planalto`; desde a fase 4 da refatoração, o pacote `ingestion/planalto_html/`), com o ramo `Adaptador.HTML_PLANALTO` em `pipeline.py`.
  - `coleta.ler_fonte_local` confere o domínio e o SHA do manifesto e recusa um arquivo diferente.
  - URN, tipo e data vêm dos metadados do normas.leg.br, conferidos contra a epígrafe do HTML.
- **Base:**

  | Diploma | Dispositivos |
  | --- | --- |
  | CP | 1.364 |
  | CPP | 2.133 |
  | CLT | 2.945 |
  | CDC | 472 |
  | CTN | 817 |
  | ECA | 1.252 |
  | CPC/1973 (revogado, RN-102) | 3.157 |
  | CC/1916 (revogado, RN-102) | 3.051 |

  O relatório tem 0 erros. CDC e ECA têm blocos de alteração em `<ID>.blocos.jsonl`.
- **2c:** `avaliacao/dados/injetados.jsonl` foi regenerado com `--sem-rede`: 440 casos sobre os 12 diplomas, sem nenhuma consulta nova ao LexML.
  - Avaliação: 440/440, 75 correções e 0 indevidas.
- **README:** escopo atualizado (10 diplomas e 2 de diagnóstico), latência atualizada e capturas refeitas com os casos novos.
- **Testes:** 705 passam e 32 são pulados (os `fonte` sem cache). `tests/test_ingestao_planalto.py` usa HTML sintético, sem texto de lei. O teste de reconstrução refaz os 8 diplomas a partir dos arquivos versionados e compara com a base.

## Decisões do usuário

- O HTML bruto fica versionado no git.
- **A última ocorrência de um rótulo vale.**
  - Nos diplomas vigentes, o texto riscado é ignorado.
  - Nos revogados (RN-102), o Planalto risca tudo, então o risco é ignorado e a lista recomeça abaixo do nível de artigo.
- URN, tipo e data vêm dos metadados do normas.leg.br e são conferidos contra a epígrafe.
- A 2c foi feita junto, para o CI continuar verde.
- **"Redação restabelecida pelo Decreto-lei nº 8.987-A, de 1946" (CLT, 20 dispositivos: arts. 511, 513, 514 e seus filhos e o parágrafo único do 515):** pesquisa do usuário. O DL 8.987-A suspendeu o DL 8.740, de 19/01/1946, e restabeleceu a redação anterior, que é a original de 1943. A única alteração intermediária no Título V foi a do DL 8.080, de 11/10/1945, nos arts. 529 (alínea a), 530 (parágrafo único), 531 (§ 3º), 532 (e §§) e 555 (alínea c).
  - Regra fechada e versionada em `planalto_html.RESTAURACOES`, com as fontes citadas no código. Fora da lista do DL 8.080, vale a redação original e os campos da RN-107 ficam vazios. Na lista, vale o DL 8.080 com data 11/10/1945. Uma alteração posterior (Redação dada, Incluído) continua valendo.
  - Não é lacuna: o relatório só traz a contagem informativa `redacao_original_restaurada` (20 na CLT). Uma restauração sem regra na tabela vira erro.
  - A RN-107 não mudou.

## Achados sobre a fonte

- **Codificação:** cp1252 sem charset declarado. A decodificação é estrita, e um byte inválido vira erro.
- **Marcação quebrada:** ECA e CPC/1973 têm `</html>` no meio do arquivo e parecem reformatados (indentação, `<br/>`).
  - O lxml descarta tudo depois de `</html>`. Por isso o adaptador usa o `html.parser` da biblioteca padrão, linha a linha.
- Todos os arquivos terminam com o script do balanceador F5 depois de `</html>`, o que indica que são páginas servidas de verdade.
- **Texto riscado:** `<strike>`, `<s>`, `<del>` ou `text-decoration: line-through`.
- **Variantes de rótulo:**
  - "Art. . 189", "Artigo", "Parágrafo Único", "§.", ordinal "6 o" e "N o" na epígrafe;
  - sufixo colado ao hífen ("Art. 557-A"), diferente de "Art. 557 - O";
  - rótulos coletivos: "§§ 4º e 5º", "Arts. 52 a 58" e "Art. 556. a Art. 560".
- **Erros de digitação na fonte**, corrigidos em `CORRECOES_DE_ROTULO` e listados em `rotulos_corrigidos`:
  - CC/1916: "Art. 1. 400.", "Art. 1.1504." e "I.Pelo";
  - CPC/1973: "Xl -" e "l - nas causas";
  - CLT: "a. em zona urbana" e "b. em zona rural".
- **Onde o articulado começa:** a CLT começa com o decreto que a aprova, e o CC/1916 com a Introdução, e os dois têm o próprio art. 1º. O início vem de `planalto_inicio` no catálogo, e a leitura para na linha de assinatura.
- **Artigos ausentes da fonte:** CPP arts. 194 e 611. Vão para `artigos_ausentes`, e o teste de lacunas os aceita.
- **Vigentes sem texto** (só "Vide ADIN"): CPP art. 84 §§ 1º e 2º, CLT art. 7º alínea e, CLT art. 453 § 1º.

## Regras de implementação

- A hierarquia é inferida por pilha de pais permitidos:
  - PAR sob ART;
  - INC sob ART ou PAR;
  - ALI sob ART, PAR ou INC;
  - ITEM sob INC ou ALI.
- A ordem é conferida só entre irmãos do mesmo nível, pela parte numérica. Uma repetição fora de sequência é erro, salvo nos revogados, abaixo do nível de artigo.
- **Anotações:**
  - alteração: Redação dada, Incluído, Acrescido, Restabelecido, Expressão substituída;
  - revogação: Revogado(s), Suprimido, Eliminado;
  - Corrigido ou Retificado num dispositivo é erro;
  - neutras: Vide, Vigência, Regulamento, Renumerado.
  - A data só com o ano deixa `data_ultima_alteracao` vazia (RN-107).
- **Marcadores nus** ("(Revogado)", "(VETADO)") ficam no texto, como nos outros diplomas. "Revogado o livramento" (CP) é texto de lei, não marcador.
- **"Pena"** completa o dispositivo. "Pena de tentativa" é epígrafe.
- **Blocos de alteração (RN-105):** linhas entre aspas até a aspa de fechamento, com (NR) opcional. Blocos sem aspas só depois de uma linha que termina em ":" e nomeia uma norma (Lei, Decreto, Código, Consolidação).
- **Linhas sem rótulo** (epígrafes, tabelas, fórmulas do CPP e do CC/1916, listas de regiões da CLT) ficam fora e são contadas por tipo em `linhas_fora_de_dispositivo`. As tabelas anexas da CLT ficam fora.

## Armadilhas

- `--todos` baixa de novo os 4 diplomas do normas.leg.br e muda a `data_coleta` deles. Para reconstruir só os do Planalto, use `--diploma <ID>`.
- **Gerador e RN-406:** a primeira regeneração deu 8 correções indevidas. O gerador contava cópias de dispositivos dos diplomas revogados como ambiguidade, e montava casos CORRETA a partir deles.
  - O validador estava certo. O gerador (`trechos._achar_armadilhas`) agora conta só os dispositivos vigentes fora de diploma revogado.
- `citacoes/escrita.py` escrevia "CC_1916", que não é apelido. Agora escreve "CC/1916" e "CPC/1973".

## Pendentes

- ~~Consultar a data no LexML quando a anotação só traz o ano~~ Feito em 03/12/2026 (ver "Datas pelo LexML" no fim).
- O CPC/1973 tem 392 rótulos repetidos (revogações em sequência). Estão listados no relatório e precisam de revisão por amostragem.
- Falta conferir, com uma pessoa, uma amostra dos dispositivos de cada diploma contra a página do Planalto.
- Continuam pendentes: RN-802 (respostas reais rotuladas), RN-701 × RN-802 e a rodada real das linhas de base e do T8.

## Revisão do revisor-rn e correções (03/12/2026)

O revisor-rn achou três defeitos que levavam a correção indevida na base nova. Os três foram reproduzidos com o validador real. O "0 indevidas" da avaliação não os pegava, porque o conjunto injetado não passava pelos IDs afetados.

1. **Numeral com "l" no lugar de "I"** ("Il -", "VlIl -", "lII -"): o inciso era descartado, e as alíneas dele passavam para o inciso anterior. Um exemplo era o CPP, art. 78: citar a alínea a do inciso II virava CORRIGIDA para o inciso I.
   - Agora vale a regra geral `_ROMANO_COM_L` (hoje `labels.ROMAN_WITH_L`), só quando o numeral corrigido é válido e vem seguido de travessão. Cada uso vai para `rotulos_corrigidos`.
   - O inciso também aceita "II.Sem" e "II .Nos".
   - Toda linha com cara de rótulo (`_CARA_DE_ROTULO`) que o adaptador não lê vira erro.
   - Os casos restantes estão na tabela `CORRECOES_DE_ROTULO`: CP "III perda"; CC/1916 "Paragrapho unico.", "Parágrafo .único.", "IV Os donos", "V os que", "1º Não o sendo"; CPC/1973 "I I -" e "I II -".
2. **Rótulo repetido nos diplomas vigentes:**
   - O "Art. 359-M-B." do CP sobrescrevia o 359-M.
   - O "Art. 401B." da CLT sobrescrevia o art. 401 com "B. (VETADO)".
   - Agora, nos vigentes, um rótulo vivo repetido vira erro. O texto riscado já é ignorado; só nos revogados (RN-102) a lista recomeça.
   - O sufixo colado ao número ("401A") é lido.
   - **O sufixo duplo ("359-M-A", "359-M-B") não tem ID na RN-303.** O dispositivo e os filhos ficam fora e são listados em `rotulos_fora_da_rn303`. **Decisão do usuário (03/12/2026): manter fora.** A premissa da decisão ("uma citação a eles dá FORA_DA_BASE ou DIVERGENTE") **estava errada**: a segunda revisão mostrou que a extração (`citacoes/dispositivos.py`, `_SUF`) lê "CP, art. 359-M-A" como "art. 359-M", e a citação vira CONFERIDA sobre o CP:art359M. A questão voltou ao usuário.
3. **"Pena" depois de uma lista** ia para o último inciso. Agora vai para o artigo ou parágrafo que contém a lista.
   - Quando um irmão vem logo depois da pena, a lista tem pena por inciso, e a pena fica no inciso (CP, art. 197).
   - Uma pena repetida no mesmo dono não é duplicada (CP, art. 121, § 2º).
   - A "Medida Administrativa -" do ECA segue a mesma regra.
4. **Linha sem rótulo depois de um dispositivo que termina em ":"** agora vira erro, salvo quando está na tabela fechada `SEM_ROTULO`:
   - continuação: CPP, arts. 472 e 483, § 2º; CLT, art. 674; CC/1916, art. 178, § 8º, e art. 194;
   - tabela fora da base, listada em `tabelas_fora`: CLT, art. 580, III; CTN, art. 90, art. 91, § 1º, a, e art. 91, § 2º. As cinco "alíneas" falsas do CTN, art. 91, § 2º, que eram linhas da tabela, saíram;
   - epígrafe: oito casos do CP.
5. A leitura para no "ANEXO" da CLT (o quadro de atividades fica fora).
6. Um revogado que ficava com texto "." agora fica com a marca "(Revogado)".
7. **Alínea que continua a lista depois de incisos** ("a) …: I – … V –; b) …", CLT, art. 652): a alínea b volta ao artigo. Antes, as alíneas b a f ficavam sob o inciso V.
   - Os incisos I a V continuam como incisos do artigo, porque a RN-303 não define inciso de alínea. **Decisão do usuário (03/12/2026): manter no artigo** (`CLT:art652.inc1` a `inc5`). A segunda revisão mostrou um efeito que a decisão não tratava: a citação correta "art. 652, alínea a, inciso III, da CLT" com o texto do inciso vira CORRIGIDA (3b) para "inciso III do art. 652". A questão voltou ao usuário.
8. O relatório ganhou `lacunas_de_sequencia`: um irmão que falta na sequência. O parágrafo único conta como § 1º, e as alíneas pulam k, w e y.
   - Um teste fixa as lacunas conhecidas. Hoje só há a CLT, art. 682, I, que a página não traz.

**Não feito, e por quê:**
- **Data pelo LexML (RN-107)** quando a anotação traz só o ano. O resolvedor precisa da data completa na URN, e a busca SRU não responde a partir da nuvem. Por isso o aviso ALTERACAO_RECENTE não sai para alterações de 2025 e 2026 nesses diplomas.
- ~~**Parágrafos de continuação no CC/1916** (cerca de 40) e no CPC/1973~~ Feito em 04/12/2026 (ver "Parágrafos de continuação" no fim).

**Números depois das correções:**

| Diploma | Dispositivos |
| --- | --- |
| CP | 1.365 |
| CPP | 2.139 |
| CLT | 2.957 |
| CDC | 472 |
| CTN | 812 |
| ECA | 1.252 |
| CPC/1973 | 3.209 |
| CC/1916 | 3.059 |

O relatório tem 0 erros. O conjunto injetado foi regenerado. Avaliação: 440/440, 75 correções e 0 indevidas. Testes: 720.

## Segunda revisão do revisor-rn (03/12/2026)

Os cinco achados da primeira revisão foram conferidos como corrigidos. Avaliação: 440/440, 75 correções e 0 indevidas. O conjunto injetado não passa pelos casos abaixo.

- **Corrigidos no adaptador:**
  - continuidade de alínea só volta ao dono da alínea anterior quando entre as duas há apenas incisos desse dono; fora disso vira erro (antes o pai mudava em silêncio);
  - revogado com ":" solto (CPP, arts. 632 a 636; CLT, art. 708, b) fica com a marca "(Revogado)";
  - pena por inciso só quando o inciso termina em ":", o que protege o inciso acrescentado logo depois da pena do dono;
  - testes sintéticos para ANEXO, "Medida Administrativa", fim do sufixo duplo num título e os dois lados das heurísticas.
- **Voltaram ao usuário** (bloqueantes, fora da ingestão): a citação ao 359-M-A e a citação da alínea a da CLT, art. 652 (ver acima).
- **Só diagnóstico, não tratado:** ~~no CC/1916, art. 9º, o parágrafo único e o § 1º têm o mesmo texto (renumeração)~~ (feito em 04/12/2026, ver "Parágrafo único renumerado" no fim); o § 2º começa com texto de errata e fica como na fonte (a tabela `CORRECOES_DE_ROTULO` só corrige rótulo).

## RN v1.6: sufixo encadeado e estrutura fora do padrão (03/12/2026)

Decisões do usuário sobre os dois casos que voltaram da segunda revisão, implementadas com teste primeiro:

- **CP, art. 359-M-A (sufixo encadeado).** RN-302: a extração não corta o sufixo (`_SUF` de `citacoes/dispositivos.py` e o artigo solto da lista mista leem `-M-A` inteiro). A normalização marca `sufixo_encadeado` e não dá ID canônico. RN-402: logo depois do passo 2 e do "diploma não ingerido", o resultado é FORA_DA_BASE com VERIFICACAO_INCOMPLETA (`Motivo.FORA_SEM_ID`), com ou sem texto citado. A extração por LLM continua recusando o dispositivo sem ID (RN-208).
- **CLT, art. 652 (incisos dentro da alínea a).** Ficam como `CLT:art652.inc1` a `inc5` (decisão anterior). RN-105: `_continuar_alineas` registra esses incisos em `estrutura_fora_do_padrao`, no relatório da ingestão. O repositório lê a lista do relatório (tabela própria no SQLite), e o `IndiceBase` a expõe. RN-402: nos passos 3b e 5b, achado nessa lista não corrige; o resultado é DIVERGENTE com T3 ou T4, o achado como candidato e `Motivo.BLOQUEIO_ESTRUTURA`. O bloqueio por bloco de alteração é conferido antes.
- **Antes:** "art. 359-M-A do CP" virava "art. 359-M" sem diploma mais uma referência genérica ao CP; "CP, art. 359-M-A" virava CONFERIDA sobre o 359-M; "inciso II-A-B do art. 5º" perdia o inciso.
- **A edição das RN (v1.6)** foi feita por script, porque as opções escolhidas pelo usuário diziam que a mudança exigia uma linha nas RN.
- Avaliação: 440/440, 75 correções e 0 indevidas (o conjunto injetado não passa por esses casos; há teste na base real em `test_validador.py`).

**Revisão do revisor-rn sobre a v1.6:**

- **Corrigido:** o sufixo encadeado com travessão, com espaço antes de letra maiúscula ou número, ou com várias letras ("-M–A", "-M -A", "-M-AB", "-M-1") era cortado. Virava CONFERIDA sobre o 359-M e, com texto do vizinho, CORRIGIDA para o 359-N, com o texto quebrado. Agora `fim_do_sufixo` lê o resto no texto original. O travessão também vale no sufixo simples ("359–M").
- **Voltaram ao usuário** (lacunas da v1.6):
  - o achado é o próprio art. 652, porque o texto citado junta a alínea a com um inciso, ou dois incisos; o artigo não está na lista, e a citação vira CORRIGIDA que tira a alínea;
  - o passo 3a (T7) corrige "§ II" para o inciso II, que está na lista;
  - sem texto citado, "art. 652, alínea a, inciso I" vira T2 ("não existe") e "art. 652, I" vira CONFERIDA.
- **Detalhe:** a lista é lida do relatório com padrão vazio; os relatórios dos quatro diplomas do normas.leg.br não têm a chave.

## RN v1.7: CLT, art. 652, sem correção e fora da base (03/12/2026)

Decisões do usuário sobre as três lacunas da v1.6 (todas na opção recomendada):

- **Achado com descendente listado** (3b/5b): o texto citado que junta a alínea a com um inciso cai no próprio art. 652, que não corrige. Resultado: DIVERGENTE com o achado como candidato. O `IndiceBase.ancestrais_de_estrutura` guarda os ancestrais dos listados.
- **Passo 3a** (e as duas leituras): leitura alternativa listada → T7 DIVERGENTE (`Motivo.T7_ESTRUTURA`).
- **Citação de dispositivo listado ou da posição na fonte** → FORA_DA_BASE com VERIFICACAO_INCOMPLETA (`Motivo.FORA_ESTRUTURA`), com ou sem texto citado. O relatório passou a guardar `{id na base: posição na fonte}`. A extração lê "alínea a, inciso I" como `inc1.alia` (ordem da RN-303), por isso a posição é comparada pelos segmentos sem ordem (`segmentos_sem_ordem`).
- A edição das RN v1.7 passou pela confirmação do usuário (Edit).

**Revisão do revisor-rn sobre a v1.7:** nenhuma CORRIGIDA ou CONFERIDA indevida nos três casos. Corrigido: no caminho das duas leituras, a explicação dizia "não existe" sobre um dispositivo que existe (`Motivo.T7_ESTRUTURA_DUAS`, com teste). Ficaram para decisão do usuário, todos conformes à RN e sem correção indevida:
- a citação correta "art. 652, alínea a" com o texto de um inciso vira T3 DIVERGENTE (a alínea a, pai da posição na fonte, não vai para FORA_DA_BASE);
- o 5c pode trocar o texto citado do art. 652 pelo de um inciso listado (a referência não muda);
- o 5a com o art. 652 aponta `dispositivo_trecho_id` para um inciso listado;
- a comparação sem ordem também manda "inciso I, alínea a" (que não existe na fonte) para FORA_DA_BASE.

## Datas pelo LexML (RN-107, 03/12/2026)

- **Achado:** o resolvedor de URN do LexML aceita URN só com o ano (`urn:lex:br:federal:lei:2017;13467`) e traz a data completa no título, em dois formatos ("de 13 de Julho de 2017" e "de 06/08/2026"). A memória anterior dizia que ele precisava da data completa; no dia, ele respondia 503. Ele ainda responde 503 de vez em quando, então há novas tentativas com espera e pausa de 1 s entre consultas. A busca SRU continua atrás da verificação anti-robô.
- **Datas que a fonte já trazia e o adaptador não lia:** "de 1º.10.1973" (ordinal no dia) e ", 11.10.1945" (sem o "de"). Somam cerca de 300 dispositivos e não precisam do LexML.
- **Regra de implementação** (`base/lexml.py`, `planalto_html._data_pelo_lexml`, hoje `provisions.ProvisionBuilder._lexml_date`):
  - só a norma alteradora escolhida, quando escrita exatamente como "Tipo nº N, de AAAA" (lei, lei complementar/Lcp, decreto-lei, medida provisória, com as grafias irregulares "Leinº", "Lei 12.550. de" e "pela Lei"), é consultada;
  - a data vale só se o título começar com o mesmo tipo e número e o ano for o da anotação;
  - "urn não encontrada", 503 persistente, verificação anti-robô, Ato Complementar, Decreto e datas malformadas deixam o campo vazio, contado em `sem_data_alteracao`.
- **Reprodutibilidade:** as respostas ficam em `dados/fontes/lexml/datas_normas.json` (versionado). A ingestão só consulta o que falta; `--sem-rede-lexml` usa só o guardado. O teste de reconstrução (RN-109) usa o guardado, sem rede.
- **Números:** 3.728 datas preenchidas; os dispositivos com `alterado_por` e sem data caíram de 3.751 para 23. O relatório ganhou `datas_pelo_lexml` (norma → data).
- **Única data existente que mudou:** CPC_1973:art232.par1, de 10/09/1985 para 01/10/1973. A anotação traz a redação dada em 1973 e a renumeração em 1985; antes, o "1º." impedia ler a primeira data, e o adaptador pegava a da renumeração, que não conta como alteração (RN-107).
- A data só alimenta o aviso ALTERACAO_RECENTE (RN-402, passo 7); o estado não muda. Avaliação: 440/440, 75 correções e 0 indevidas.
- **Revisão do revisor-rn:** sem bloqueante; a data nunca é de outra norma, e a reconstrução sem rede sai idêntica, com o relatório inteiro.
  - Corrigido: "urn não encontrada" ficava guardada, e a Lei 15.555/2026 nunca seria consultada de novo. Agora só a resposta que confirma a data é guardada; o resto é consultado de novo na próxima ingestão com rede. O 429 também ganha nova tentativa.
  - Risco residual, só no aviso: decreto-lei tem duas numerações (1937–46 e 1965–88); uma anotação com ano errado que caísse num DL de mesmo número naquele ano daria a data errada. Não há caso na base.
- **Restam sem data (23):** a Lei 9.528 com o ano de 1998 na anotação ("urn não encontrada" no LexML), a Lei 15.555/2026 (ainda não indexada) e as formas que não são consultadas.

## Parágrafos de continuação (RN-105, 04/12/2026)

- **Achado:** no CC/1916 e no CPC/1973, um artigo ou parágrafo às vezes tem um segundo parágrafo sem rótulo (ou a linha "Excetuam-se:" antes dos incisos). O adaptador o tratava como epígrafe e o descartava, e o texto ficava truncado. Nos seis vigentes do Planalto, fora as continuações depois de "…:" que já estavam na tabela (CPP, arts. 472 e 483, § 2º; CLT, art. 674), as linhas sem rótulo logo depois de um dispositivo são todas epígrafes (conferido por script).
- **Regra:** a tabela fechada `SEM_ROTULO` passou a valer também depois de ponto, não só depois de "…:". Cada caso foi conferido na página.
  - `continuacao`: 43 novos no CC/1916 (além dos arts. 178, § 8º, e 194, que já estavam) e 3 no CPC/1973. Junta as linhas até o próximo rótulo; anotação na linha vai para o dispositivo (RN-107).
  - `retificacao`: 3 notas de errata da página no CC/1916 (arts. 10, 137 e 642). Ficam fora do texto, contadas em `nota_de_retificacao`. A errata não é aplicada ao texto.
  - `sem_dono`: 2 linhas entre incisos no CC/1916 (art. 178, § 10, depois do inciso VI; art. 1.081, depois do inciso I), sem dono certo. Ficam fora, contadas em `continuacao_sem_dono`.
  - Fora da tabela, nada muda: depois de "…:" vira erro; depois de ponto, é epígrafe.
  - Revisão do revisor-rn: sem bloqueante (nos passos 3b e 5b, o texto de diploma revogado nunca é alvo de correção). Ajustes feitos: a continuação só junta linha que termina em pontuação (uma epígrafe solta depois dela fica fora), e errata ou linha sem dono fecha o trecho até o próximo rótulo. A base saiu igual.
- O CPC/1973, art. 690, § 1º, está na tabela, mas a redação antiga que tinha a linha é substituída pela da Lei 11.382/2006 (vale a última ocorrência). Na base, nada muda.
- **Efeito:** 45 dispositivos com texto completo (43 no CC/1916, 2 no CPC/1973); ids iguais; vigentes idênticos. Avaliação: 440/440, 75 correções e 0 indevidas; o conjunto injetado sai igual.

## Parágrafo único renumerado (RN-106, 04/12/2026)

- **Achado:** a página às vezes traz o "Parágrafo único" antigo, sem riscar, logo antes do "§ 1º" que o renumerou. A base ficava com os dois vigentes. Casos: CLT, art. 634 (vigente); CPC/1973, arts. 169, 285-B, 399, 417, 518, 982, 1.031 e 1.121; CC/1916, art. 9º.
- **Decisão do usuário (04/12/2026):** manter a regra, endurecida. A RN-106 decide o resultado (o deslocado fica só na posição nova), mas não diz como achar a posição antiga quando a fonte não marca. A revisão do revisor-rn tratou isso como regra nova; por isso a decisão foi pedida.
- **Regra** (`planalto_html._paragrafo_unico_renumerado`, hoje `converter._Converter._renumbered_sole_paragraph`), quando o parágrafo único sai da base e vai a `paragrafos_unicos_renumerados`:
  - o § 1º vem logo depois do parágrafo único do mesmo dono, e o parágrafo único é o último lido, sem filhos;
  - os dois têm texto, e nenhum é vetado nem revogado. CTN, art. 205: o § 1º dado pela LC 236/2026 foi vetado, a renumeração caiu com o veto, e o parágrafo único fica;
  - nos diplomas vigentes, a página prova a renumeração: anotação "Renumerado" no § 1º ou o mesmo texto. Na CLT, art. 634, o texto é o mesmo.
- **Histórico** ("com o histórico da anterior"):
  - com o mesmo texto (só espaço ou ponto final repetido de diferença), o § 1º leva as anotações do parágrafo único. A renumeração não é alteração (RN-107), então vale a inclusão original;
  - com outro texto, valem só as anotações do § 1º. No CPC/1973, art. 518, o § 1º diz "Renumerado", mas o texto antigo reaparece no § 2º. No art. 417, uma vírgula difere.
  - "Renumerado … com nova redação" conta como alteração (RN-107; `_tipo`). Só o CPC/1973, art. 982, tem isso.
- **Ano errado na anotação:** "Lei nº 11.965, de 20090" no CPC/1973. A tabela `CORRECOES_DE_ANOTACAO` corrige para 2009, conferido no link da página e no LexML. Cada uso vai a `anotacoes_corrigidas`. Sem data no CPC/1973: de 1 para 0.
- **Efeito na validação (CLT, art. 634):** "parágrafo único" sem texto passa de CONFERIDA a DIVERGENTE (T2). Com o texto do § 1º, passa a CORRIGIDA para o § 1º (passos 3b e 5b), o que está certo só porque o parágrafo único não vale mais.
- **Efeito na base:** saem 10 parágrafos únicos; o resto muda só em `ordem` e no histórico de 5 § 1º do CPC/1973. O gerador (semente fixa) reembaralhou `injetados.jsonl`, regenerado pelo script e conferido byte a byte pelo revisor. Avaliação: 440/440, 75 correções e 0 indevidas.
- Base: CLT 2.956, CPC/1973 3.201 e CC/1916 3.058 dispositivos.
