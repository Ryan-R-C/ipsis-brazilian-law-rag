"""Snapshot versionado da base em `dados/base/` (gerado pela ingestão; não editar à mão).

- `diplomas.json`: um objeto por diploma, ordenado por ID, com fonte, URL, data de coleta e hash.
- `<ID>.jsonl`: um dispositivo por linha, na ordem da base, com chaves ordenadas.
- `<ID>.blocos.jsonl`: blocos de alteração (texto de outra norma, RN-105 v1.4), quando houver.
- `relatorio_ingestao.json`: relatório da última ingestão de cada diploma.

A serialização é estável (mesma entrada, mesmos bytes) para o diff ser legível.
"""

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from ipsis.dominio import (
    BlocoAlteracao,
    Diploma,
    Dispositivo,
    NivelDispositivo,
    StatusDispositivo,
    TipoDiploma,
)

ARQ_DIPLOMAS = "diplomas.json"
ARQ_RELATORIO = "relatorio_ingestao.json"


def para_json(valor: Any) -> Any:
    if isinstance(valor, date):
        return valor.isoformat()
    if isinstance(valor, tuple | list):
        return [para_json(v) for v in valor]
    if isinstance(valor, dict):
        return {k: para_json(v) for k, v in valor.items()}
    return valor


def _dumps(obj: Any, *, indent: int | None) -> str:
    return json.dumps(para_json(obj), ensure_ascii=False, sort_keys=True, indent=indent)


def _data(valor: str | None) -> date | None:
    return date.fromisoformat(valor) if valor else None


def diploma_de_dict(d: dict[str, Any]) -> Diploma:
    return Diploma(
        id=d["id"],
        nome=d["nome"],
        tipo=TipoDiploma(d["tipo"]),
        numero=d["numero"],
        data=date.fromisoformat(d["data"]),
        urn=d["urn"],
        revogado=d["revogado"],
        fonte=d["fonte"],
        url=d["url"],
        data_coleta=date.fromisoformat(d["data_coleta"]),
        hash_fonte=d.get("hash_fonte", ""),
    )


def dispositivo_de_dict(d: dict[str, Any]) -> Dispositivo:
    return Dispositivo(
        id=d["id"],
        diploma_id=d["diploma_id"],
        pai_id=d["pai_id"],
        ordem=d["ordem"],
        rotulo=d["rotulo"],
        texto=d["texto"],
        status=StatusDispositivo(d["status"]),
        revogado_por=d["revogado_por"],
        alterado_por=d["alterado_por"],
        data_ultima_alteracao=_data(d["data_ultima_alteracao"]),
        nivel=NivelDispositivo(d["nivel"]),
        id_fonte=d["id_fonte"],
        anotacoes=tuple(d.get("anotacoes", ())),
    )


def _ler_json(caminho: Path) -> dict[str, Any]:
    if not caminho.exists():
        return {}
    dados: dict[str, Any] = json.loads(caminho.read_text(encoding="utf-8"))
    return dados


def _gravar_json(caminho: Path, dados: dict[str, Any]) -> None:
    caminho.write_text(_dumps(dados, indent=2) + "\n", encoding="utf-8")


def escrever_diploma(
    dir_base: Path,
    diploma: Diploma,
    dispositivos: list[Dispositivo],
    relatorio: dict[str, Any],
    blocos: list[BlocoAlteracao] | None = None,
) -> None:
    """Grava (ou substitui) um diploma no snapshot, preservando os demais."""
    dir_base.mkdir(parents=True, exist_ok=True)
    linhas = [_dumps(asdict(d), indent=None) for d in sorted(dispositivos, key=lambda d: d.ordem)]
    (dir_base / f"{diploma.id}.jsonl").write_text(
        "".join(linha + "\n" for linha in linhas), encoding="utf-8"
    )
    arq_blocos = dir_base / f"{diploma.id}.blocos.jsonl"
    if blocos:
        arq_blocos.write_text(
            "".join(_dumps(asdict(b), indent=None) + "\n" for b in blocos), encoding="utf-8"
        )
    else:
        arq_blocos.unlink(missing_ok=True)

    diplomas = {d["id"]: d for d in _ler_json(dir_base / ARQ_DIPLOMAS).get("diplomas", [])}
    diplomas[diploma.id] = para_json(asdict(diploma))
    _gravar_json(dir_base / ARQ_DIPLOMAS, {"diplomas": [diplomas[k] for k in sorted(diplomas)]})

    escrever_relatorio(dir_base, diploma.id, relatorio)


def escrever_relatorio(dir_base: Path, diploma_id: str, relatorio: dict[str, Any]) -> None:
    """Grava (ou substitui) o relatório de ingestão de um diploma, preservando os demais."""
    dir_base.mkdir(parents=True, exist_ok=True)
    relatorios = _ler_json(dir_base / ARQ_RELATORIO)
    relatorios[diploma_id] = relatorio
    _gravar_json(dir_base / ARQ_RELATORIO, relatorios)


def ler_diplomas(dir_base: Path) -> list[Diploma]:
    dados = _ler_json(dir_base / ARQ_DIPLOMAS)
    return [diploma_de_dict(d) for d in dados.get("diplomas", [])]


def ler_dispositivos(dir_base: Path, diploma_id: str) -> list[Dispositivo]:
    caminho = dir_base / f"{diploma_id}.jsonl"
    if not caminho.exists():
        return []
    with caminho.open(encoding="utf-8") as f:
        return [dispositivo_de_dict(json.loads(linha)) for linha in f if linha.strip()]


def ler_blocos(dir_base: Path, diploma_id: str) -> list[BlocoAlteracao]:
    """RN-105 v1.4: blocos de alteração de um diploma (lista vazia se não houver)."""
    caminho = dir_base / f"{diploma_id}.blocos.jsonl"
    if not caminho.exists():
        return []
    with caminho.open(encoding="utf-8") as f:
        return [BlocoAlteracao(**json.loads(linha)) for linha in f if linha.strip()]


def ler_estrutura_fora_do_padrao(dir_base: Path) -> list[str]:
    """RN-105 v1.6: dispositivos de estrutura fora do padrão, listados no relatório da
    ingestão de cada diploma da base (lista vazia se o relatório não os tiver)."""
    relatorios = _ler_json(dir_base / ARQ_RELATORIO)
    ids: list[str] = []
    for diploma in ler_diplomas(dir_base):
        ids.extend(relatorios.get(diploma.id, {}).get("estrutura_fora_do_padrao", []))
    return ids
