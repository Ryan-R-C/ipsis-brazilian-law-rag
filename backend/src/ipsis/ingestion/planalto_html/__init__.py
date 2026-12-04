"""Adapter for the compiled HTML of the Planalto (stage 2b).

Converts the compiled page of a statute into the provisions of the base: RN-102, RN-103
(heading check), RN-105 (granularity and amendment blocks), RN-106 (status), RN-107 (last
amendment) and RN-303 (canonical ID).

Decisions of stage 2b (03/12/2026, with the user):
- Source of the text: the Planalto HTML, downloaded by the user and versioned in `dados/fontes/`
  (Planalto refuses connections from the cloud). URN, type, number and date come from the
  normas.leg.br metadata (RN-103) and are also checked against the HTML heading.
- The file declares no charset: decoding is strict cp1252.
- The same label appears more than once (old wording struck through, new one right after): the
  last occurrence prevails. In statutes in force, struck-through text is ignored. In the
  repealed ones (RN-102), the whole statute is struck through: the strike is ignored and the
  last occurrence of each label prevails.

Modules, by responsibility:
- `page`: strict cp1252 decoding and the page split into lines (`html.parser`, line by line);
- `labels`: labels of the provisions (RN-303), including the collective ones;
- `annotations`: source annotations, their kind and date (RN-106, RN-107);
- `metadata`: normas.leg.br metadata and the heading check (RN-103);
- `tables`: the closed, named tables (`SEM_ROTULO`, `CORRECOES_DE_ROTULO`,
  `CORRECOES_DE_ANOTACAO`, `RESTAURACOES`);
- `converter`: the line-by-line conversion into nodes;
- `provisions`: from nodes to `Dispositivo`, and the report checks at the end.
"""

from ipsis.ingestion.planalto_html.annotations import (
    Anotacao,
    DatasLexml,
    ler_anotacoes,
    norma_para_lexml,
)
from ipsis.ingestion.planalto_html.converter import converter_planalto
from ipsis.ingestion.planalto_html.labels import Rotulo, ler_rotulo
from ipsis.ingestion.planalto_html.metadata import conferir_epigrafe, metadados_normas
from ipsis.ingestion.planalto_html.page import (
    CODIFICACAO,
    Linha,
    decodificar,
    limpar,
    linhas_da_pagina,
)
from ipsis.ingestion.planalto_html.tables import (
    CORRECOES_DE_ANOTACAO,
    CORRECOES_DE_ROTULO,
    RESTAURACOES,
    SEM_ROTULO,
    Restauracao,
)

__all__ = [
    "CODIFICACAO",
    "CORRECOES_DE_ANOTACAO",
    "CORRECOES_DE_ROTULO",
    "RESTAURACOES",
    "SEM_ROTULO",
    "Anotacao",
    "DatasLexml",
    "Linha",
    "Restauracao",
    "Rotulo",
    "conferir_epigrafe",
    "converter_planalto",
    "decodificar",
    "ler_anotacoes",
    "ler_rotulo",
    "limpar",
    "linhas_da_pagina",
    "metadados_normas",
    "norma_para_lexml",
]
