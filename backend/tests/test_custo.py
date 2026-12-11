"""RN-706: teto de custo mensal. Guarda só o mês e o valor gasto, sem nenhum texto."""

import sqlite3
from datetime import date
from pathlib import Path

from ipsis.api.cost import CostControl
from ipsis.llm import Prices, Usage

PRECOS = {"m": Prices(input_usd_mtok=4.0, output_usd_mtok=20.0)}


def _controle(tmp_path: Path, teto: float | None, dia: list[date]) -> CostControl:
    return CostControl(teto, tmp_path / "custo.sqlite", PRECOS, lambda: dia[0])


def test_rn706_sem_teto_o_perguntar_fica_desligado(tmp_path: Path) -> None:
    assert not _controle(tmp_path, None, [date(2026, 12, 2)]).available()


def test_rn706_teto_atingido_desliga_e_o_mes_seguinte_religa(tmp_path: Path) -> None:
    dia = [date(2026, 12, 2)]
    c = _controle(tmp_path, 10.0, dia)
    assert c.available()
    c.record("m", Usage(1_000_000, 250_000))  # 4 + 5 = 9 dólares
    assert c.available() and round(c.month_spending(), 6) == 9.0
    c.record("m", Usage(250_000, 0))  # +1
    assert not c.available()
    dia[0] = date(2027, 1, 1)
    assert c.available() and c.month_spending() == 0.0


def test_rn706_gasto_sobrevive_ao_reinicio(tmp_path: Path) -> None:
    dia = [date(2026, 12, 2)]
    _controle(tmp_path, 10.0, dia).record("m", Usage(2_500_000, 0))
    assert not _controle(tmp_path, 10.0, dia).available()


def test_rn706_modelo_sem_preco_desliga(tmp_path: Path) -> None:
    c = _controle(tmp_path, 10.0, [date(2026, 12, 2)])
    c.record("outro", Usage(1, 1))
    assert not c.available()


def test_rn706_modelo_usado_sem_preco_desliga_desde_o_inicio(tmp_path: Path) -> None:
    c = CostControl(
        10.0, tmp_path / "c.sqlite", PRECOS, lambda: date(2026, 12, 2), models=["m", "outro"]
    )
    assert not c.available()
    c = CostControl(10.0, tmp_path / "c.sqlite", PRECOS, lambda: date(2026, 12, 2), models=["m"])
    assert c.available()


def test_rn701_tabela_so_tem_mes_e_valor(tmp_path: Path) -> None:
    c = _controle(tmp_path, 10.0, [date(2026, 12, 2)])
    c.record("m", Usage(10, 10))
    con = sqlite3.connect(tmp_path / "custo.sqlite")
    colunas = [r[1] for r in con.execute("PRAGMA table_info(custo)")]
    assert colunas == ["mes", "usd"]
