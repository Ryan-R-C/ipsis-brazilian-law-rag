"""Versioned snapshot of the base in `dados/base/` (written by the ingestion; not edited by hand).

- `diplomas.json`: one object per statute, sorted by ID, with source, URL, fetch date and hash.
- `<ID>.jsonl`: one provision per line, in the base's order, with sorted keys.
- `<ID>.blocos.jsonl`: amendment blocks (text of another norm, RN-105 v1.4), when there are any.
- `relatorio_ingestao.json`: the last ingestion report of each statute.

The serialization is stable (same input, same bytes) so the diff stays readable.
"""

import json
from dataclasses import asdict
from datetime import date
from pathlib import Path
from typing import Any

from ipsis.domain import (
    AmendmentBlock,
    Provision,
    ProvisionLevel,
    ProvisionStatus,
    Statute,
    StatuteType,
)

STATUTES_FILE = "diplomas.json"
REPORT_FILE = "relatorio_ingestao.json"


def to_json(value: Any) -> Any:
    if isinstance(value, date):
        return value.isoformat()
    if isinstance(value, tuple | list):
        return [to_json(v) for v in value]
    if isinstance(value, dict):
        return {k: to_json(v) for k, v in value.items()}
    return value


def _dumps(obj: Any, *, indent: int | None) -> str:
    return json.dumps(to_json(obj), ensure_ascii=False, sort_keys=True, indent=indent)


def _date(value: str | None) -> date | None:
    return date.fromisoformat(value) if value else None


def statute_from_dict(d: dict[str, Any]) -> Statute:
    return Statute(
        id=d["id"],
        nome=d["nome"],
        tipo=StatuteType(d["tipo"]),
        numero=d["numero"],
        data=date.fromisoformat(d["data"]),
        urn=d["urn"],
        revogado=d["revogado"],
        fonte=d["fonte"],
        url=d["url"],
        data_coleta=date.fromisoformat(d["data_coleta"]),
        hash_fonte=d.get("hash_fonte", ""),
    )


def provision_from_dict(d: dict[str, Any]) -> Provision:
    return Provision(
        id=d["id"],
        diploma_id=d["diploma_id"],
        pai_id=d["pai_id"],
        ordem=d["ordem"],
        rotulo=d["rotulo"],
        texto=d["texto"],
        status=ProvisionStatus(d["status"]),
        revogado_por=d["revogado_por"],
        alterado_por=d["alterado_por"],
        data_ultima_alteracao=_date(d["data_ultima_alteracao"]),
        nivel=ProvisionLevel(d["nivel"]),
        id_fonte=d["id_fonte"],
        anotacoes=tuple(d.get("anotacoes", ())),
    )


def _read_json(path: Path) -> dict[str, Any]:
    if not path.exists():
        return {}
    data: dict[str, Any] = json.loads(path.read_text(encoding="utf-8"))
    return data


def _write_json(path: Path, data: dict[str, Any]) -> None:
    path.write_text(_dumps(data, indent=2) + "\n", encoding="utf-8")


def write_statute(
    base_dir: Path,
    statute: Statute,
    provisions: list[Provision],
    report: dict[str, Any],
    blocks: list[AmendmentBlock] | None = None,
) -> None:
    """Writes (or replaces) one statute in the snapshot, keeping the others."""
    base_dir.mkdir(parents=True, exist_ok=True)
    lines = [_dumps(asdict(d), indent=None) for d in sorted(provisions, key=lambda d: d.ordem)]
    (base_dir / f"{statute.id}.jsonl").write_text(
        "".join(line + "\n" for line in lines), encoding="utf-8"
    )
    blocks_file = base_dir / f"{statute.id}.blocos.jsonl"
    if blocks:
        blocks_file.write_text(
            "".join(_dumps(asdict(b), indent=None) + "\n" for b in blocks), encoding="utf-8"
        )
    else:
        blocks_file.unlink(missing_ok=True)

    statutes = {d["id"]: d for d in _read_json(base_dir / STATUTES_FILE).get("diplomas", [])}
    statutes[statute.id] = to_json(asdict(statute))
    _write_json(base_dir / STATUTES_FILE, {"diplomas": [statutes[k] for k in sorted(statutes)]})

    write_report(base_dir, statute.id, report)


def write_report(base_dir: Path, statute_id: str, report: dict[str, Any]) -> None:
    """Writes (or replaces) one statute's ingestion report, keeping the others."""
    base_dir.mkdir(parents=True, exist_ok=True)
    reports = _read_json(base_dir / REPORT_FILE)
    reports[statute_id] = report
    _write_json(base_dir / REPORT_FILE, reports)


def read_statutes(base_dir: Path) -> list[Statute]:
    data = _read_json(base_dir / STATUTES_FILE)
    return [statute_from_dict(d) for d in data.get("diplomas", [])]


def read_provisions(base_dir: Path, statute_id: str) -> list[Provision]:
    path = base_dir / f"{statute_id}.jsonl"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [provision_from_dict(json.loads(line)) for line in f if line.strip()]


def read_amendment_blocks(base_dir: Path, statute_id: str) -> list[AmendmentBlock]:
    """RN-105 v1.4: one statute's amendment blocks (empty if there are none)."""
    path = base_dir / f"{statute_id}.blocos.jsonl"
    if not path.exists():
        return []
    with path.open(encoding="utf-8") as f:
        return [AmendmentBlock(**json.loads(line)) for line in f if line.strip()]


def read_nonstandard_structure(base_dir: Path) -> dict[str, str]:
    """RN-105 v1.7: provisions with a nonstandard structure (ID in the base → position in the
    source), listed in the ingestion report of each statute in the base."""
    reports = _read_json(base_dir / REPORT_FILE)
    ids: dict[str, str] = {}
    for statute in read_statutes(base_dir):
        ids.update(reports.get(statute.id, {}).get("estrutura_fora_do_padrao", {}))
    return ids
