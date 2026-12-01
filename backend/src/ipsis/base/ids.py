"""ID canônico de dispositivo (RN-303)."""

import re

_CPT = re.compile(r"\.cpt(?=\.|$)")


def canonizar_id(id_dispositivo: str) -> str:
    """RN-303: o caput não tem nó próprio; `CF:art5.cpt` é sinônimo de `CF:art5`."""
    return _CPT.sub("", id_dispositivo)
