"""README de portfólio (etapa 9): os números vêm do `resumo.json` da avaliação (RN-804) e o
README não traz texto de lei (RN-806)."""

import json
import re
from pathlib import Path

from avaliacao.readme import README, RESUMO, atualizar, bloco_numeros
from ipsis.config import Config

RAIZ = Path(__file__).resolve().parents[2]


def _resumo() -> dict:
    return json.loads(RESUMO.read_text(encoding="utf-8"))


def test_rn804_bloco_numeros_vem_do_resumo() -> None:
    r = _resumo()
    r["citacoes_ouro"], r["estado_certo"] = 500, 497
    r["correcoes"]["total"], r["correcoes"]["corretas"] = 80, 79
    r["correcoes_indevidas"]["contagem"] = 0
    pt = bloco_numeros(r, "pt")
    assert "497/500" in pt and "| 79/80 |" in pt and "**0**" in pt
    en = bloco_numeros(r, "en")
    assert "497/500" in en and "Wrongful corrections" in en


def test_rn804_atualizar_troca_so_o_bloco() -> None:
    r = _resumo()
    antigo = "antes\n<!-- numeros:pt:inicio -->\nvelho\n<!-- numeros:pt:fim -->\ndepois\n"
    novo = atualizar(antigo, r)
    assert novo.startswith("antes\n") and novo.endswith("depois\n")
    assert "velho" not in novo and bloco_numeros(r, "pt") in novo
    assert atualizar(novo, r) == novo


def test_rn804_readme_numeros_batem_com_resumo() -> None:
    """Se falhar, rode `uv run python -m avaliacao.readme` depois de `avaliacao.rodar`."""
    texto = README.read_text(encoding="utf-8")
    for lingua in ("pt", "en"):
        assert f"<!-- numeros:{lingua}:inicio -->" in texto, lingua
    assert atualizar(texto, _resumo()) == texto


def _palavras(texto: str) -> list[str]:
    return re.findall(r"\w+", texto.lower())


def test_rn806_readme_sem_texto_de_lei() -> None:
    """Nenhuma sequência de MIN_PALAVRAS_TEXTO_CITADO + 1 palavras do README está na base."""
    n = Config().min_palavras_texto_citado + 1
    gramas: set[tuple[str, ...]] = set()
    for arquivo in (RAIZ / "dados" / "base").glob("*.jsonl"):
        if arquivo.name.endswith(".blocos.jsonl"):
            continue
        for linha in arquivo.read_text(encoding="utf-8").splitlines():
            ws = _palavras(json.loads(linha).get("texto") or "")
            gramas.update(tuple(ws[i : i + n]) for i in range(len(ws) - n + 1))
    ws = _palavras(README.read_text(encoding="utf-8"))
    copiados = [ws[i : i + n] for i in range(len(ws) - n + 1) if tuple(ws[i : i + n]) in gramas]
    assert not copiados, copiados
