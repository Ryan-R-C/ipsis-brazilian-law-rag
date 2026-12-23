# Memória — Etapa 5: validador, correção, avaliação e CI

Data: 02/12/2026. RN vigentes: v1.5 (mudou nesta etapa, por decisão do usuário).

## Resultado

- `backend/src/ipsis/validador/`:
  - `comparacao.py`:
    - a normalização da RN-404, com `normalizar_citado`, `normalizar_oficial` e `normalizar_peca`;
    - `contar_palavras`;
    - `similaridade`, a métrica do T5 da seção 12.
  - `indice.py`: `IndiceBase`, montado a partir de um `RepositorioBase`.
    - O texto de cada diploma é normalizado e concatenado em pré-ordem. Cada ocorrência leva ao dispositivo mais profundo cujo texto integral a contém.
    - Também guarda o status na linha, os vizinhos (RN-405), os parecidos e os blocos.
  - `validador.py`:
    - `Validador(indice, consulta, config)`, com `validar(normalizada)` e `validar_texto(texto)`, que só usa regras;
    - a interface `ConsultaNormas`.
  - `explicacoes.py`: os templates (RN-608), com no máximo 200 caracteres.
- `citacoes/escrita.py`: `escrever_id`, que dá o `novo` das correções T3, T4 e T7 na forma descendente ("§ 4º do art. 745 do CPC"). Um teste confere a ida e volta com todos os IDs da base.
- `base/lexml.py`: o código saiu de `avaliacao/gerador/lexml.py` e ganhou `ConsultaNormasLexml`.
  - Por enquanto consulta só leis.
  - Outro tipo de norma, falha ou resposta inconclusiva devolvem None, e o validador vai ao passo 1c.
- `RepositorioBase.listar_diplomas()` é novo.
- `base/diplomas_rn.DIPLOMAS_REVOGADOS` guarda os diplomas da RN-102.
- `avaliacao/rodar.py` (RN-804) grava dois arquivos:
  - `relatorios/<data>.md`;
  - `relatorios/resumo.json`, que é determinístico e sem latência.

  Com `--comparar-com`, termina com erro se o `portao_rn808` subir. Também aceita `--sem-gravar` e `--rede`.
- `.github/workflows/ci.yml`: roda ruff, mypy, pytest e a avaliação.
  - Num PR, compara com o `resumo.json` do branch de destino.
  - Num push, não compara.
- **Rodada de 02/12:**
  - 440/440 iguais ao ouro, com recall da extração de 100%;
  - 75 correções, todas para o alvo certo, e 0 indevidas;
  - p95 de cerca de 5 ms por caso.

  Isso mede a coerência com as RN, porque o conjunto vem do mesmo gerador. O aviso está no relatório.

## Decisões do usuário

1. **RN v1.5, plano:**
   - diploma resolvido e ainda não ingerido vira FORA_DA_BASE com VERIFICACAO_INCOMPLETA;
   - o 3a exige que o texto citado, quando houver, bata com a leitura alternativa, e a leitura revogada dá T7+T6 DIVERGENTE;
   - o 5c exige `MIN_PALAVRAS_TEXTO_CITADO`;
   - a métrica do T5 fica registrada na seção 12.
2. **RN v1.5, depois da revisão:**
   - **Métrica do T5:** M ÷ max(palavras do citado, palavras do trecho alinhado). A primeira versão, 2·M ÷ (citado + trecho), corrigia frases com 4 de 7 palavras inventadas.
   - **Hierarquia impossível com as duas leituras na base** ("§ II do art. 5º", quando há `par2` e `inc2`):
     - sem texto citado, T7 DIVERGENTE com as duas como candidatas;
     - se o texto citado bate só com uma das leituras, ela decide.

## Regras de implementação (fora das RN)

- **"Vigente"** quer dizer vigente na linha: o próprio dispositivo e os ascendentes. O passo 4 também dispara quando um ascendente está revogado.
- **Busca do texto citado:** por caracteres, mas só em fronteira de palavra ("dez" não casa em "dezoito"). O texto citado é normalizado inteiro, e cada peça da base é normalizada sem tirar a pontuação final.
- **Rótulos** ("Art. 5º", "§ 1º", "II –", "a)") saem só do texto citado: no começo e depois de `;`, `:` ou `.`. A base guarda o rótulo fora do `texto`. Os romanos só contam em maiúsculas.
- **Data de referência** do ALTERACAO_RECENTE e do ano com dois dígitos: a data da base, não a de hoje (RN-401).
- **Candidatos (RN-405):** vêm nesta ordem:
  1. os empates (RN-406);
  2. os parecidos, com similaridade ≥ limiar contra o texto próprio, depois de uma pré-seleção dos 20 com mais palavras em comum;
  3. os artigos vizinhos, do mais próximo ao mais distante, alternando antes e depois.

  A busca lexical e semântica da frase fica para a etapa 7.
- **Candidatos do T9:** o caminho citado em cada diploma da base, na ordem da RN-101, ou nos `diplomas_possiveis`.
- **"§ I" num artigo com parágrafo único:** não é leitura única no 3a.
- **RN-503:**
  - Item de lista ou intervalo cuja correção trocaria o trecho compartilhado vira DIVERGENTE, com o alvo como candidato, porque a correção apagaria os outros itens.
  - O 5c só corrige quando o trecho oficial cabe no texto de um só dispositivo.
  - Exceções na normalização ou na validação viram DIVERGENTE, e o log guarda só o tipo da exceção.
- **3c:** só quando todos os achados são de diploma revogado.
- **Portão da RN-808:** `portao_rn808` = indevidas da RN-804 + CORRIGIDA onde o ouro é DIVERGENTE. A fórmula da RN-804 não vê o segundo caso quando o alvo coincide com o ouro, como nas armadilhas de bloco. Em `resumo.json`, as indevidas da RN-804 continuam separadas.

## Ajustes da revisão (`revisor-rn`)

Todos os ajustes têm teste, e os testes falham com o defeito de volta (conferido por mutação):

- fronteira de palavra;
- correção em lista;
- 5c atravessando dispositivos;
- texto citado vazio depois de normalizar, no 3a;
- 3c só para diploma revogado;
- exceções;
- portão do CI;
- push sem comparação;
- métrica do T5 e as duas leituras (v1.5).

## Armadilhas

- O texto da base já está em NFC, e `lower()` não muda o tamanho. A similaridade conta com isso para mapear as posições.
- Mudar a fixture `_repo()` de `test_validador.py` altera os vizinhos esperados.
- `avaliacao.rodar` sem `--sem-gravar` reescreve `relatorios/<data>.md` e `resumo.json`. Faça o commit do resumo quando ele mudar, porque é a referência do CI.

## Pendências

- **Extração (etapa 4):** em "arts. 5º, § LXXVIII e 6º da CF", o "6º da CF" vira REFERENCIA_GENERICA. Foi achado pela revisão e não está corrigido.
- **`ConsultaNormasLexml`:** lei complementar e decreto-lei ainda caem no 1c, porque a URN do LexML para esses tipos não foi confirmada. *(Resolvido em 23/12/2026: `LexmlNormLookup` consulta também `lei.complementar` e `decreto.lei`; as URNs foram confirmadas pelas respostas do resolvedor guardadas para a RN-107 em `dados/fontes/lexml/datas_normas.json`.)*
- **Etapa 6:** aplicar as correções ao texto (RN-505), usando a posição do texto citado para o T5. A `Citacao` só guarda a posição do trecho.
- **Etapa 7:** regeneração (RN-504) e busca lexical e semântica nos candidatos (RN-405).
- **Etapa 2b:** os diplomas da RN-101 que faltam hoje dão FORA_DA_BASE com VERIFICACAO_INCOMPLETA. Depois da 2b, regenerar o conjunto e rodar a avaliação.
- **RN-802:** o número da manchete depende das respostas reais de LLMs rotuladas à mão.
