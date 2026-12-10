"""RN-502, RN-503 e RN-505: as correções aplicadas ao texto do usuário.

Base sintética de `test_validador` (frases inventadas, sem texto de lei, RN-806).
"""

from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import (
    Citation,
    CitationState,
    CitationType,
    Correction,
    ErrorType,
    ExtractionMethod,
    ValidationResult,
)
from ipsis.validator.corrections import aplicar_correcoes
from ipsis.validator.explanations import Motivo, explicar
from ipsis.validator.index import IndiceBase
from ipsis.validator.validation import Validador
from tests.conftest import ConsultaFalsa
from tests.test_validador import F_ART1, F_ART2, _repo

C = CitationState


def _validador() -> Validador:
    return Validador(IndiceBase(_repo()), ConsultaFalsa(None), Config())


def test_rn505_texto_so_muda_nas_correcoes() -> None:
    inicio = "Primeiro,  o art. 1º do CC vale.\n"
    errada = "art. 1º do CC"
    texto = inicio + f"Depois, o {errada} diz “{F_ART2}”.  Fim."
    v = _validador().verificar_texto(texto)
    estados = [r.state for r in v.resultados]
    assert estados == [C.CONFERIDA, C.CORRIGIDA]
    correcao = v.resultados[1].correction
    assert correcao is not None and correcao.reason is ErrorType.T3
    esperado = inicio + f"Depois, o {correcao.new} diz “{F_ART2}”.  Fim."
    assert v.texto_corrigido == esperado


def test_rn505_sem_correcao_o_texto_nao_muda() -> None:
    texto = "Veja o art. 1º do CC e o art. 99 do CC.\n\n  Nada mais."
    v = _validador().verificar_texto(texto)
    assert C.CORRIGIDA not in [r.state for r in v.resultados]
    assert v.texto_corrigido == texto


def test_rn505_t5_troca_so_o_texto_entre_aspas() -> None:
    palavras = F_ART1.split()
    alterado = " ".join(palavras[:5] + palavras[6:])  # uma palavra interna removida
    texto = f"O art. 1º do CC diz “{alterado}”, e segue."
    v = _validador().verificar_texto(texto)
    (r,) = v.resultados
    assert r.state is C.CORRIGIDA and r.correction is not None
    assert r.correction.reason is ErrorType.T5
    assert r.correction.original == alterado
    assert v.texto_corrigido == f"O art. 1º do CC diz “{r.correction.new}”, e segue."


def _corrigida(inicio: int, fim: int, texto: str, novo: str) -> ValidationResult:
    c = Citation(
        inicio,
        fim,
        texto[inicio:fim],
        CitationType.SPECIFIC,
        "CC",
        "art. 1",
        None,
        ExtractionMethod.RULE,
    )
    return ValidationResult(
        c,
        C.CORRIGIDA,
        (ErrorType.T3,),
        provision_id="CC:art2",
        correction=Correction(c.span, novo, ErrorType.T3, "CC:art2"),
    )


def test_rn503_correcoes_sobrepostas_viram_divergente() -> None:
    texto = "abc art. 1 do CC def"
    a = _corrigida(4, 16, texto, "art. 2 do CC")
    b = _corrigida(9, 16, texto, "art. 2 do CC")
    resultados, corrigido = aplicar_correcoes(texto, [a, b], max_candidatos=3)
    assert [r.state for r in resultados] == [C.DIVERGENTE, C.DIVERGENTE]
    assert all(r.correction is None and r.candidates == ("CC:art2",) for r in resultados)
    novo = write_id("CC:art2")
    assert all(
        r.explanation == explicar(Motivo.CORRECAO_NAO_APLICAVEL, novo=novo) for r in resultados
    )
    assert corrigido == texto


def test_rn503_original_que_nao_bate_com_o_texto_vira_divergente() -> None:
    texto = "abc art. 1 do CC def"
    r = _corrigida(4, 16, texto, "art. 2 do CC")
    r = r.__class__(
        r.citation,
        r.state,
        r.errors,
        provision_id=r.provision_id,
        correction=Correction("outra coisa", "art. 2 do CC", ErrorType.T3, "CC:art2"),
    )
    (saida,), corrigido = aplicar_correcoes(texto, [r], max_candidatos=3)
    assert saida.state is C.DIVERGENTE and corrigido == texto


def test_rn503_t5_sem_posicao_do_texto_citado_vira_divergente() -> None:
    texto = "abc art. 1 do CC “frase” def"
    c = Citation(
        4, 16, "art. 1 do CC", CitationType.SPECIFIC, "CC", "art. 1", "frase", ExtractionMethod.RULE
    )
    r = ValidationResult(
        c,
        C.CORRIGIDA,
        (ErrorType.T5,),
        provision_id="CC:art1",
        correction=Correction("frase", "frase oficial", ErrorType.T5, "CC:art1"),
    )
    (saida,), corrigido = aplicar_correcoes(texto, [r], max_candidatos=3)
    assert saida.state is C.DIVERGENTE and corrigido == texto
