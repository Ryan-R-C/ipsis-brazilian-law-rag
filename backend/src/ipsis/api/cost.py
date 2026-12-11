"""RN-706: teto de custo mensal do LLM.

Guarda num SQLite fora do git só o mês e o valor gasto, sem nenhum texto (RN-701). O mês segue
o fuso de Brasília. O teto é conferido antes de cada uso; uma requisição já iniciada termina,
então o gasto pode passar do teto pelo custo de uma resposta.
"""

import sqlite3
import threading
from collections.abc import Callable, Iterable, Mapping
from datetime import date
from pathlib import Path

from ipsis.llm import Prices, Usage


class ControleDeCusto:
    def __init__(
        self,
        teto_usd: float | None,
        caminho: Path | str,
        precos: Mapping[str, Prices],
        hoje: Callable[[], date],
        *,
        modelos: Iterable[str] = (),
    ) -> None:
        self.teto_usd = teto_usd
        self._precos = dict(precos)
        self._hoje = hoje
        # Um modelo que será usado e não tem preço desliga o LLM desde o início.
        self._sem_preco = any(m not in self._precos for m in modelos)
        if isinstance(caminho, Path):
            caminho.parent.mkdir(parents=True, exist_ok=True)
        self._con = sqlite3.connect(caminho, check_same_thread=False)
        self._trava = threading.Lock()
        with self._trava, self._con:
            self._con.execute(
                "CREATE TABLE IF NOT EXISTS custo (mes TEXT PRIMARY KEY, usd REAL NOT NULL)"
            )

    def _mes(self) -> str:
        return self._hoje().strftime("%Y-%m")

    def gasto_do_mes(self) -> float:
        with self._trava:
            linha = self._con.execute(
                "SELECT usd FROM custo WHERE mes = ?", (self._mes(),)
            ).fetchone()
        return float(linha[0]) if linha else 0.0

    def disponivel(self) -> bool:
        """RN-706. Sem teto definido (parâmetro "a definir"), o LLM fica desligado. Um uso de
        modelo sem preço conhecido também desliga: o gasto deixaria de ser medido."""
        if self.teto_usd is None or self._sem_preco:
            return False
        return self.gasto_do_mes() < self.teto_usd

    def registrar(self, modelo: str, uso: Usage) -> None:
        precos = self._precos.get(modelo)
        if precos is None:
            self._sem_preco = True
            return
        with self._trava, self._con:
            self._con.execute(
                "INSERT INTO custo (mes, usd) VALUES (?, ?)"
                " ON CONFLICT(mes) DO UPDATE SET usd = usd + excluded.usd",
                (self._mes(), precos.cost(uso)),
            )
