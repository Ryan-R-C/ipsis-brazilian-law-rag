# Memória — Etapa 3: gerador de erros injetados e primeiro conjunto de teste

Data: 01/12/2026. RN vigentes: v1.4 (sem mudança nesta etapa).

## Resultado

- `backend/avaliacao/`:
  - `modelo.py`: `Caso` e `CitacaoOuro` (RN-801), com leitura e escrita em JSONL.
  - `composicao.py`: conferência da RN-802 e coerência de cada rótulo.
  - `gerador/`:
    - `escrita.py`: do ID canônico à forma escrita (RN-202);
    - `trechos.py`: índice da base e escolha do trecho citado;
    - `lexml.py`: consulta ao LexML, com as respostas guardadas;
    - `transformacoes.py`: o gerador;
    - `__main__.py`: o comando.
- `backend/avaliacao/dados/injetados.jsonl`: 440 casos, 220 corretos (180 CONFERIDA comuns, 20 CONFERIDA com trecho repetido e 20 FORA_DA_BASE) e 220 errados: 20 por tipo de T1 a T7 e T9 (no T5, 15 leves e 5 pesados; 3 dos leves também levam T6) e 60 armadilhas.
- `backend/avaliacao/dados/consultas_lexml.json`: as 39 respostas do LexML usadas.
- Comandos:
  - `uv run python -m avaliacao.gerador` consulta o LexML só para o que falta;
  - `--sem-rede` usa só as respostas guardadas;
  - `--por-tipo N` muda a quantidade, que por padrão é `MIN_CASOS_POR_TIPO`.
- O mypy agora cobre `src` e `avaliacao` (`files` no `pyproject.toml`). Rode `uv run mypy`, sem argumento.
- `base/apelidos.py` ganhou `expressoes_do_diploma()`, que dá as expressões da RN-110 por diploma.

## Decisões do usuário (plano da etapa 3)

- **T5 rotulado por construção, sem depender da métrica de similaridade.** A métrica ainda não existe, e o limiar vai ser calibrado neste conjunto; rotular com ela seria circular.
  - Alteração leve (uma palavra interna removida ou duas vizinhas trocadas, num trecho de pelo menos 10 palavras): CORRIGIDA com T5. Entra também o T6 se o dispositivo tem `alterado_por` (passo 5c).
  - Alteração pesada (mais da metade das palavras trocadas por palavras de outro dispositivo da base): DIVERGENTE com T5.
  - **A métrica da etapa 5 tem de reproduzir esses rótulos.**
- O conjunto gerado fica em `avaliacao/dados/`, apesar de essa pasta ser a dos rótulos-ouro. Ele é reproduzível e conferido por teste.
- Casos FORA_DA_BASE entram entre as corretas (RN-407). Usam leis reais tiradas do `alterado_por` e do `revogado_por` da base, sem os números dos 12 diplomas das RN-101 e RN-102, e confirmadas no LexML.
- Decisões de construção:
  - T2, T6, T7 e T9 vão sem trecho citado.
  - T3 e T4 descartam alvo que existe e não está vigente.
  - No T9, o `dispositivo_correto` é o original, só como informação.
- Lacuna registrada, sem bloquear: uma citação a um diploma da RN-101 que ainda não está na base ("art. N do CP") não tem caminho na RN-402 até a 2b. O gerador não produz esses casos.

## Como o gerador garante o rótulo (regras fora das RN)

- **Unicidade do trecho citado** (`IndiceBase.unico_em`):
  - A normalização "forte" tira acentos e toda pontuação, e a busca é por caracteres, não por palavras.
  - O trecho é procurado no corpus da base inteira: os textos próprios em pré-ordem (o texto integral da RN-404), todos os status, mais os blocos de alteração (RN-402 v1.4).
  - O trecho tem de aparecer uma só vez, dentro do texto próprio do dispositivo de origem.
  - Como apagar caracteres preserva a relação "é trecho contínuo de", o que é único na forma forte também é único pela RN-404.
- **Trecho aceitável:** de 10 a 20 palavras, sem aspas, sem parênteses e sem dígitos, que deixariam números soltos, como "8º," de um "§ 8º". Também não pode ter indício de citação (RN-201: art, inciso, lei, código, § ou apelido), senão viraria uma segunda citação no parágrafo.
- **Origem das citações corretas e dos T3, T4, T5, T7 e T9:** o dispositivo e todos os ascendentes estão vigentes (`vigente_na_linha`).
- **T7:** só para inciso ou parágrafo numerado, filho direto do artigo, sem letra. A leitura errada (o § com o número do inciso, ou o inciso com o número do §) não pode existir na base; se existisse, a citação cairia no passo 5 ou 6.
- **T1:**
  - Metade dos casos usa um número real com o ano errado; a outra metade, um número entre 15.600 e 19.999.
  - Só entra o que o LexML responde com "urn não encontrada".
  - Uma resposta sem conclusão (por exemplo, a página anti-robô) descarta o caso.
  - A prova da consulta vai em `evidencia`.
- **Molduras:** são neutras, sem nenhum indício de citação, e põem o trecho junto da citação (RN-206). Cada caso tem uma citação.
- **Sorteio:** `random.Random(f"{semente}:{transformacao}")`, com um gerador por tipo. Mudar um tipo não altera os outros.

## Ajustes da revisão (`revisor-rn`)

A revisão não achou nenhum rótulo-ouro errado. Os ajustes deixaram o conjunto mais conferível:

- **Dispositivo citado:** `CitacaoOuro.dispositivo_citado` (informativo) guarda o ID que a citação escrita aponta. Os testes do conjunto conferem:
  - T2: o citado não existe e tem número maior que o último artigo;
  - T3 e T4: o citado não existe, ou está vigente na linha;
  - T7: a leitura errada não existe.
- **Conferência independente da unicidade:** a normalização da RN-404 e o texto integral dispensam o código do gerador. O mais profundo que contém o trecho é só a origem, e nenhum bloco o contém.
- **Tamanho do trecho:** um teste garante `MIN_PALAVRAS_TEXTO_CITADO <= MIN_PALAVRAS_TRECHO_GERADO` (10). Se a calibração subir o parâmetro, os T3 e T4 deixariam de ser CORRIGIDA.
- **Citações FORA_DA_BASE:** usam só o "art. 1º". O número do artigo não é conferido, e a lei, sim.
- **LexML:** `existe=True` exige o número e o ano no título.
- **T7:** descarta o "§ I" quando o artigo tem parágrafo único, porque pode ser leitura do parágrafo único (RN-503).
- **`NUMEROS_DOS_DIPLOMAS`:** os da base são conferidos contra `diplomas.json`. Os da 2b ainda vêm da tabela das RN e só servem para excluir.

## Casos-armadilha (decisão do usuário, depois da revisão)

Sem eles, um validador que ignorasse a RN-406, o mínimo de palavras da RN-404 e o bloqueio por bloco teria zero correções indevidas no conjunto. Há 20 casos de cada tipo, rotulados pela letra da RN-402:

| Transformação | O que é | Rótulo |
| --- | --- | --- |
| `CORRETA_TRECHO_REPETIDO` | Trecho que está em 2 ou mais dispositivos, citado por um deles. | CONFERIDA (o passo 5a vem antes do 5b) |
| `ARMADILHA_AMBIGUO` | O mesmo tipo de trecho, citando outro dispositivo. | DIVERGENTE. Citado inexistente: T2, `inexistente` (3b → 3d). Citado existente e vigente: T5, o próprio citado (5b → 5d, porque o 5c exige que nenhum outro bata). |
| `ARMADILHA_BLOCO` | Trecho único entre os dispositivos, mas presente num bloco de alteração, com troca de artigo ou de diploma. | DIVERGENTE, T3 ou T4, com a origem como dispositivo correto |
| `ARMADILHA_CURTO` | Trecho único com `MIN_PALAVRAS_TEXTO_CITADO - 1` palavras, citando um artigo maior que o último. | DIVERGENTE, T2, `inexistente` |

- **Trecho repetido:** o achado usa a normalização leve (NFC, minúsculas, espaços colapsados), que é mais branda que a da RN-404. O que bate na leve também bate na RN-404. Os dispositivos são vigentes na linha e sem relação de ascendência, e o trecho não aparece em bloco pela forma forte.
- **Trecho em bloco:** é único entre os dispositivos pela forma forte e está num bloco pela leve.
- **Origem dos trechos em bloco:** há poucas, 5 ao todo, e a maioria dos casos vem do `CC:art274`.
- **Conferência independente:** `test_rn404_trecho_unico_pela_normalizacao_da_rn` confere cada tipo.
- **Contagem:** as corretas sobem para 220. O conjunto passa a ter 440 casos.
- **T6 no T5 leve de dispositivo só incluído:** fica pela letra do passo 5c, por decisão do usuário. São 3 casos.

## Fontes

- **LexML, 01/12/2026:**
  - O resolvedor `https://www.lexml.gov.br/urn/urn:lex:br:federal:lei:{ano};{numero}` responde a partir da nuvem. Para lei existente, o título é "Lei nº N, de …"; para inexistente, "Resolver de URN :: urn não encontrada".
  - A busca SRU (`/busca/SRU`) cai na verificação anti-robô.
  - O resolvedor serve para a `ConsultaNormas` da RN-402, passo 1, na etapa 5.

## Armadilhas

- Texto sintético nos testes não pode ter dígitos, porque o trecho com dígito é recusado. Os testes usam palavras com números escritos em letras.
- Com `--por-tipo` menor que 4, não sai nenhum T5 pesado.
- O teste de reprodução regenera o conjunto inteiro com `--sem-rede`, em cerca de 1 s. Se a base mudar (nova ingestão), o conjunto muda junto: regenere e revise o diff.

## Pendências

- **RN-802, outras fontes:** respostas reais de LLMs rotuladas à mão e casos públicos de peças sancionadas. As duas precisam de uma pessoa, e o T8 também é só à mão.
- **Quando a 2b for feita:** regenerar o conjunto, que passa a ter T4 entre todos os diplomas e T6 e T4 com diploma revogado (RN-402, passos 2 e 3c), e incluir CP, CPP, CLT, CDC, CTN e ECA.
- **Etapa 5:**
  - **RN-804 e as armadilhas de bloco:** a fórmula de correção indevida conta CORRIGIDA em citação correta ou para um alvo diferente do rótulo-ouro. No `ARMADILHA_BLOCO`, o rótulo-ouro é a origem, então um validador que corrigisse para ela não seria contado. O `avaliacao.rodar` deve relatar também "CORRIGIDA onde o ouro é DIVERGENTE", ou o produto decide outro alvo.
  - a métrica de similaridade tem de reproduzir os rótulos do T5;
  - `avaliacao.rodar` (RN-804) lê `injetados.jsonl` com `avaliacao.modelo.ler_casos`;
  - a `ConsultaNormas` pode usar o resolvedor do LexML.
- **Etapa 4:** `gerador/escrita.py` é o inverso da normalização. Os testes da extração podem usar as citações do conjunto como casos de ida e volta.
