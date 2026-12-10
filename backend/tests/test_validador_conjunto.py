"""Validador sobre a base real e o conjunto de teste (RN-402, RN-502, RN-804, RN-805, RN-808)."""

import json
from pathlib import Path

import pytest

from avaliacao.modelo import Caso, ler_casos
from avaliacao.rodar import CASOS, avaliar, main, montar_validador, resumo
from ipsis.base.ids import canonical_id
from ipsis.citations.extraction import extract_by_rule
from ipsis.citations.normalization import normalize_citation
from ipsis.citations.writing import write_id
from ipsis.config import Config
from ipsis.domain import CitationState, ErrorType
from ipsis.validator.explanations import Motivo, explicar
from ipsis.validator.index import IndiceBase
from ipsis.validator.validation import Validador


@pytest.fixture(scope="module")
def validador(indice_base: IndiceBase) -> Validador:
    return montar_validador(config=Config(), indice=indice_base)


@pytest.fixture(scope="module")
def casos() -> list[Caso]:
    return ler_casos(CASOS)


def test_rn502_novo_da_correcao_volta_ao_mesmo_id(validador: Validador) -> None:
    """O `novo` das correções T3, T4 e T7, extraído de volta, aponta o dispositivo corrigido."""
    for id_ in validador.indice.dispositivos:
        escrito = write_id(id_)
        (c,) = extract_by_rule(escrito)
        n = normalize_citation(c, today=validador.indice.data_base)
        assert n.provision_id is not None, escrito
        assert canonical_id(n.provision_id) == id_, escrito


def test_rn503_correcao_em_item_de_lista_vira_divergente(validador: Validador) -> None:
    """Os itens expandidos dividem o trecho: corrigir um apagaria o outro (RN-403, RN-505)."""
    resultados = validador.validar_texto("Ver art. 5º, §§ LXXVIII e LXXIX, da CF.")
    assert len(resultados) == 2
    for r, alvo in zip(resultados, ("CF:art5.inc78", "CF:art5.inc79"), strict=True):
        assert (r.state, r.errors, r.correction) == (
            CitationState.DIVERGENTE,
            (ErrorType.T7,),
            None,
        )
        assert r.candidates == (alvo,)
        prefixo = explicar(Motivo.CORRECAO_EM_LISTA, novo="\0").split("\0")[0]
        assert r.explanation.startswith(prefixo)


def test_rn804_conjunto_injetado_igual_ao_ouro(validador: Validador, casos: list[Caso]) -> None:
    r = resumo(avaliar(casos, validador), Config())
    assert r["casos_errados"] == []
    assert r["recall_extracao"] == 1.0
    assert r["correcoes"]["corretas"] == r["correcoes"]["esperadas"] > 0


def test_rn805_sem_correcao_indevida(validador: Validador, casos: list[Caso]) -> None:
    r = resumo(avaliar(casos, validador), Config())
    assert r["correcoes_indevidas"]["contagem"] == 0
    assert r["correcoes_indevidas"]["taxa"] <= Config().limite_correcao_indevida
    assert r["corrigida_onde_ouro_e_divergente"] == 0


def test_rn808_falha_se_correcoes_indevidas_subirem(tmp_path: Path) -> None:
    ref = tmp_path / "ref.json"
    ref.write_text(json.dumps({"correcoes_indevidas": {"contagem": -1}}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 1
    ref.write_text(json.dumps({"portao_rn808": -1}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 1
    ref.write_text(json.dumps({"correcoes_indevidas": {"contagem": 0}}), encoding="utf-8")
    assert main(["--sem-gravar", "--comparar-com", str(ref)]) == 0
    assert main(["--sem-gravar", "--comparar-com", str(tmp_path / "nao_existe.json")]) == 0


def test_rn804_relatorio_e_resumo_gravados(tmp_path: Path) -> None:
    assert main(["--saida", str(tmp_path)]) == 0
    resumo_json = json.loads((tmp_path / "resumo.json").read_text(encoding="utf-8"))
    assert "latencia" not in json.dumps(resumo_json)  # resumo determinístico
    (md,) = tmp_path.glob("*.md")
    texto = md.read_text(encoding="utf-8")
    assert "Correções indevidas" in texto and "p50" in texto
