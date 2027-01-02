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
