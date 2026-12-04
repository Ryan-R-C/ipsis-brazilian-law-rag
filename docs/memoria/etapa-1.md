# Memória — Etapa 1: domínio e ingestão do CC

Período: 30/11 a 01/12/2026. RN vigentes ao fim: v1.2.

## Resultado

- Domínio completo da seção 4 (`dominio/`), parâmetros da seção 12 (`config.py`, variáveis `IPSIS_<NOME>`), apelidos da RN-110 (`base/apelidos.py`).
- Ingestão do CC pela árvore do normas.leg.br (`ingestao/arvore_normas.py`), pipeline (`ingestao/pipeline.py`) e comando `python -m ipsis.ingestao`.
- Base em `dados/base/`: `CC.jsonl` (3.922 dispositivos), `diplomas.json`, `relatorio_ingestao.json`. SQLite gerado por `SqliteRepositorio.construir` (fora do git).
- 131 testes; os marcados `fonte` comparam a base com o bruto em `dados/cache/` e pulam sem cache.

## Fontes oficiais (o que se descobriu)

- **Planalto:** fecha a conexão a partir da nuvem ("Empty reply"). Não contornar (trocar user-agent foi barrado).
- **LexML:** responde com página de "Verificação de segurança" (anti-robô). Sem LexML, a RN-402 passo 1 (consulta de normas) e o fallback de data da RN-107 ficam sem implementação.
- **normas.leg.br:** API pública `GET /api/public/normas?urn=<URN>&tipo_documento=maior-detalhe` devolve JSON-LD.
  - Árvore completa, com versões por dispositivo, só para **CC, CPC, CF e LGPD**.
  - Os outros oito (CP, CPP, CLT, CDC, CTN, ECA, CPC/1973, CC/1916) trazem só metadados e um HTML de compilação da Câmara: `GET /api/public/binario/<uuid>/texto` (o `contentUrl` da fonte omite o `/public`, e sem ele dá 404).
  - Essa compilação HTML tem ruído ("art. 3 o") e atraso: o LGPD art. 5º, VIII, estava na redação de 2019 enquanto a árvore estava na de 2026. O CC/1916 só tem a versão original.
  - Os metadados dos 12 diplomas conferem com as tabelas das RN-101 e RN-102.
- **Dados abertos do Senado** (`legis.senado.leg.br/dadosabertos/legislacao/lista`): tipo, número e ano, mas sem URN.

## Estrutura da árvore do normas.leg.br

- Cada nó tem `legislationType` (artigo, caput, paragrafo, inciso, alinea, item, ou um nível estrutural) e `workExample` com versões.
- Cada versão traz um tipo (`Original`, `Text_Change`, `Insertion`, `Repeal`, `Suppression`, `Applicability_Suppression`, `Vetoed_*`, `Court_Decision`, `Renumbering`, `Reinsertion`, `Text_Restoration`, `Text_Indirect_Change`), `legislationLegalForce` (`NotInForce` nas não vigentes), `legislationConsolidates` (norma: `name` e/ou `@id` com URN), `text` e `publisherNote`.
- O identificador da fonte **não muda na renumeração**: o rótulo (`name`) muda, o id não. O ID canônico (RN-303) sai do rótulo vigente.
- Acréscimos usam `-1` = A, `-2` = B (ex.: `art206-1` = art. 206-A). Nós de MP e de leis acrescidas têm sufixo `,mpv-…` / `,lei-…`.
- `Applicability_Suppression` **não** suprime texto (ex.: art. 50 do CC está vigente). Só `Suppression_Version` suprime.
- O texto pode trazer `<span>` com remissões (visto na CF e no CPC); `limpar_texto` remove.

## Regras de ingestão (decisões com o usuário; as que viraram RN estão indicadas)

- Versões por decisão judicial são ignoradas (RN-106 v1.1); nó só com versão judicial vira erro.
- Artigo × caput com status diferentes: vale o caput vigente (RN-106 v1.2). Casos no CC: arts. 1.768, 1.769, 1.771 e 1.772, listados em `conflitos_artigo_caput`.
- Caput não tem nó próprio; `.cpt` é sinônimo do artigo (`base/ids.py`).
- `data_ultima_alteracao` é a data da norma alteradora, tirada da URN; sem nome na fonte, `alterado_por` recebe a URN. "Incluído" conta como alteração; vale a mais recente (RN-107 v1.1).
- Redação restaurada (RN-107 v1.2): desfaz as versões de MP imediatamente anteriores e vale a versão anterior a elas, que precisa ter o mesmo texto. Se for a original, os campos ficam vazios. Armadilha: a versão da MP pode ter texto idêntico (art. 1.142, § 1º).
- Renumeração não conta como alteração (letra da RN-107).
- Nós de MP caducada ou convertida são excluídos e contados (24 no CC); todo descendente precisa ser MP suprimida.
- Art. 227: caput revogado com parágrafo único vigente fica como está (artigo REVOGADO) e é reportado em `revogados_com_filhos_vigentes`.
- Princípio: o adaptador **recusa** o que as RN não definem (erro no relatório), e o pipeline não grava a base com erro.

## Convenções de implementação

- O texto legal dos testes vem de `tests/fixtures/recorte_CC.json`, gerado por `tests/fixtures/gerar_recortes.py` a partir do cache. Casos sintéticos usam "texto sintético".
- O cache tem um arquivo lateral `<ID>.json.coleta.json` (URL, data de coleta, hash). A data de coleta segue o fuso de São Paulo.
- O `diplomas.json` guarda URL e hash do bruto; o bruto não é versionado.
- `RepositorioBase` é um Protocol (para os testes do validador); a implementação é `SqliteRepositorio`.

## Pendências

- **Perguntas abertas ao usuário:**
  - `Text_Indirect_Change_Version` (mudança só de pontuação por causa de inciso acrescentado) conta hoje como "redação dada". Afeta 4 incisos do CC.
  - `Applicability_Suppression_Version` é pulada e o dispositivo fica VIGENTE (24 versões no CC; o texto não muda).
- **`alterado_por` em dois formatos:** com nome ("Lei nº … de dd/mm/aaaa") ou com URN (arts. 50 e 421). O template da RN-608 precisa formatar os dois.
- **`conflitos_artigo_caput`** só lista quando o nó do artigo traz uma marcação própria (revogado ou vetado). Artigo sem marcação com caput revogado é o padrão comum e não entra na lista.

- **Etapa 2:** fonte dos oito diplomas sem árvore. Antes de adotar a compilação da Câmara, medir o atraso e comparar com o Planalto (coleta fora da nuvem). O CPC, a CF e a LGPD usam o adaptador da árvore.
- Status de `Suppression_Version` fora de MP (CF e CPC): hoje vira REVOGADO e vai para `supressoes_fora_de_mp`; confirmar quando chegar a esses diplomas.
- Consulta de normas da RN-402, passo 1 (LexML bloqueado): achar alternativa na etapa 5.
- Agendamento da atualização (`INTERVALO_ATUALIZACAO_DIAS`, RN-109): etapa 5, com o CI.
- RN-110: "Código Civil antigo" e "CPC antigo" (com "antigo" depois do nome) não resolvem; o usuário não pediu mudança.
