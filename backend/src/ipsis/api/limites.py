"""RN-704: limite de requisições por IP e por dia.

O contador fica só em memória (zera ao reiniciar) e guarda o IP, não o texto (RN-701).
"""

import threading
from collections.abc import Callable
from datetime import date


class LimitePorIP:
    """Até `limite` requisições por IP em cada dia de `hoje()`."""

    def __init__(self, limite: int, hoje: Callable[[], date]) -> None:
        self.limite = limite
        self._hoje = hoje
        self._dia: date | None = None
        self._contagem: dict[str, int] = {}
        self._trava = threading.Lock()

    def registrar(self, ip: str) -> bool:
        """Conta a requisição; devolve False se o IP já passou do limite do dia."""
        with self._trava:
            dia = self._hoje()
            if dia != self._dia:
                self._dia, self._contagem = dia, {}
            n = self._contagem.get(ip, 0) + 1
            self._contagem[ip] = n
            return n <= self.limite
