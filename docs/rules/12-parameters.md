## 12. Parameters

The initial values below must be calibrated on the test set and, when they change, updated here.

| Parameter | Initial value | Rule |
| --- | --- | --- |
| `INTERVALO_ATUALIZACAO_DIAS` | 7 | RN-109 |
| `MAX_INTERVALO` | 20 | RN-203 |
| `MIN_PALAVRAS_TEXTO_CITADO` | 5 | RN-404 |
| `LIMIAR_SIMILARIDADE_T5` | 0.6 (similarity from 0 to 1; metric below) | RN-402 |
| `MAX_CANDIDATOS` | 3 | RN-405 |
| `DIAS_ALTERACAO_RECENTE` | 365 | RN-402 |
| `T8_EXPERIMENTAL` | false | RN-408 |
| `MAX_REGENERACOES` | 1 | RN-504 |
| `LIMITE_REQUISICOES_POR_IP_DIA` | 20 | RN-704 |
| `LIMITE_CARACTERES_ENTRADA` | 10,000 | RN-704 |
| `TETO_CUSTO_MENSAL_USD` | to be defined | RN-706 |
| `MIN_CASOS_POR_TIPO` | 20 | RN-802 |
| `LIMITE_CORRECAO_INDEVIDA` | 0 | RN-805 |

**T5 similarity metric (RN-402, step 5c).** After the normalization of RN-404, the quoted text and the full text of the cited provision are split into words. The quoted text is aligned, word by word and in order (Ratcliff/Obershelp), to the passage of the official text that best aligns with it; the passage runs from the first to the last matched word. The similarity is M ÷ max(words of the quoted text, words of the passage), where M is the number of words in common. This way, both words made up in the quoted text and words left out of the official text lower the score. The official text that replaces the quoted text in the correction is that passage, and it has to lie entirely within the text of a single provision; otherwise there is no correction (RN-503). Calibration on 02/12/2026 on the injected set: light alterations scored between 0.90 and 0.94, and heavy ones between 0.40 and 0.47.
