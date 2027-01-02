## 2. Error types

The Name column holds the plain-language name the interface shows (RN-602), in Portuguese, followed by its meaning in English.

| Code | Name | When it happens | Possible states |
| --- | --- | --- | --- |
| T1 | `Diploma inexistente` (nonexistent statute) | The cited statute does not exist. | DIVERGENTE |
| T2 | `Dispositivo inexistente` (nonexistent provision) | The statute exists, but the provision does not. | DIVERGENTE |
| T3 | `Número trocado` (wrong number) | The quoted text belongs to another provision of the same statute. | CORRIGIDA, DIVERGENTE |
| T4 | `Diploma trocado` (wrong statute) | The quoted text belongs to a provision of another statute. | CORRIGIDA, DIVERGENTE |
| T5 | `Texto citado divergente` (quoted text differs) | The text in quotation marks does not match the official wording of the cited provision. | CORRIGIDA, DIVERGENTE |
| T6 | `Revogado ou alterado` (repealed or amended) | The provision or the statute is repealed or vetoed, or the quoted text is an earlier wording. | DIVERGENTE, or a warning alongside CORRIGIDA |
| T7 | `Hierarquia errada` (wrong hierarchy) | The level is swapped, such as a paragraph written as an *inciso* or the reverse. | CORRIGIDA, DIVERGENTE |
| T8 | `Afirmação sem suporte` (unsupported claim) | The provision exists, but does not say what the answer claims. | Experimental only (RN-408) |
| T9 | `Referência ambígua` (ambiguous reference) | It is not possible to tell which statute the citation refers to. | DIVERGENTE |
