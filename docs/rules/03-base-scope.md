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
