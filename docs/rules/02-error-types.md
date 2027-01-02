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
