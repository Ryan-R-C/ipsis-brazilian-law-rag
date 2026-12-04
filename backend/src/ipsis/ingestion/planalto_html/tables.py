"""Closed, named tables for the cases specific to the Planalto pages.

Each entry was checked on the page and keeps a comment with its origin and the decision. What
the tables do not cover is refused by the converter and becomes an error in the report: never
guess.
"""

import re
from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True, slots=True)
class Restauracao:
    """Annotation "Redação restabelecida pela norma X": X suspended a norm Y and restored the
    wording prior to Y. `redacao_anterior` lists the provisions (ID prefix, which covers the
    children) whose wording prior to Y came from another norm; outside it, it is the original."""

    anotacao: re.Pattern[str]
    ano: int
    redacao_anterior: dict[str, tuple[str, date]]


# Closed, versioned rule, decided by the user on 03/12/2026 (RN-107 unchanged).
# CLT, "Redação restabelecida pelo Decreto-lei nº 8.987-A, de 1946": DL 8.987-A suspended the
# execution of DL 8.740, of 19/01/1946 (which amended arts. 511, 513 and 514 and repealed 512) and
# restored what it had amended or repealed. The wording prior to DL 8.740 is that of DL
# 5.452/1943, except in the provisions of Title V amended by DL 8.080, of 11/10/1945: art. 529,
# subclause a; art. 530, sole paragraph; art. 531, § 3; art. 532 (and §§); art. 555, subclause c.
# Sources: Planalto, Del8740.htm (header "Vigência suspensa pelo Decreto-Lei nº 8.987-A, de
# 1946" and arts. 1 and 2); original publications of DL 8.740 and DL 8.080 on the Câmara site;
# record of DL 8.740 at the Senado. The date of DL 8.987-A differs between sources (07/02 or
# 15/02/1946), which does not matter here: in the original wording, the fields stay empty.
_DL_8080 = ("Decreto-lei nº 8.080, de 11.10.1945", date(1945, 10, 11))
RESTAURACOES: dict[str, tuple[Restauracao, ...]] = {
    "CLT": (
        Restauracao(
            anotacao=re.compile(r"Decreto-?\s*lei\s+n[º°o.]*\s*8\.987-A\b", re.IGNORECASE),
            ano=1946,
            redacao_anterior={
                "CLT:art529.alia": _DL_8080,
                "CLT:art530.parunico": _DL_8080,
                "CLT:art531.par3": _DL_8080,
                "CLT:art532": _DL_8080,
                "CLT:art555.alic": _DL_8080,
            },
        ),
    ),
}


# Typos in the page labels, checked against the sequence of the neighbors. Only the label is
# corrected; the provision text stays as in the source. Each use goes to the report.
# The "l" in place of "I" ("Il -", "VlIl -") is corrected by the general rule
# `labels.ROMAN_WITH_L`.
CORRECOES_DE_ROTULO: dict[str, dict[str, str]] = {
    "CC_1916": {
        "Art. 1. 400.": "Art. 1.400.",
        "Art. 1.1504.": "Art. 1.504.",
        "Paragrapho unico.": "Parágrafo único.",
        "Parágrafo .único.": "Parágrafo único.",
        "IV Os donos": "IV - Os donos",
        "V os que gratuitamente": "V - os que gratuitamente",
        "1º Não o sendo": "§ 1º Não o sendo",
    },
    "CPC_1973": {"I I - ": "II - ", "I II - ": "III - "},
    "CP": {"III perda": "III - perda"},
    "CLT": {"a. em zona urbana": "a) em zona urbana", "b. em zona rural": "b) em zona rural"},
}

# Year mistyped in the page annotation, checked against the page's own link and LexML
# (RN-107). Only the annotation is corrected; the provision text stays as in the source.
CORRECOES_DE_ANOTACAO: dict[str, dict[str, str]] = {
    # Link to .../2009/Lei/L11965.htm; LexML: urn:lex:br:federal:lei:2009;11965.
    "CPC_1973": {"Lei nº 11.965, de 20090)": "Lei nº 11.965, de 2009)"},
}

# Unlabeled lines right after a provision, checked one by one on the page (reviews of
# 03/12/2026). "continuacao": the following lines, up to the next label, are text of the
# provision (in CC/1916 and CPC/1973, paragraphs of the caput or of the paragraph without their
# own label); "tabela": the table stays out (the provision goes to `tabelas_fora`); "epigrafe":
# the line is the heading of the next provision; "retificacao": erratum note of the page
# ("Diga-se … em vez de …"), out of the text; "sem_dono": text between clauses without a certain
# owner (previous clause or owner of the list), out of the base. Outside this table, the line
# after "…:" becomes an error, and the line after a period is a heading.
SEM_ROTULO: dict[str, dict[str, str]] = {
    "CP": {
        i: "epigrafe"
        for i in (
            "CP:art14",
            "CP:art18",
            "CP:art121.par2.inc8",
            "CP:art128",
            "CP:art161.par1",
            "CP:art169.parunico",
            "CP:art171.par2",
            "CP:art226.inc4",
        )
    },
    "CPP": {"CPP:art472": "continuacao", "CPP:art483.par2": "continuacao"},
    "CLT": {"CLT:art580.inc3": "tabela", "CLT:art674": "continuacao"},
    "CTN": {"CTN:art90": "tabela", "CTN:art91.par1.alia": "tabela", "CTN:art91.par2": "tabela"},
    "CC_1916": {
        **{
            f"CC_1916:{i}": "continuacao"
            for i in (
                "art20.par1",
                "art120",
                "art148",
                "art161",
                "art178.par8",
                "art194",
                "art195",
                "art233",
                "art306",
                "art412",
                "art416",
                "art683",
                "art736",
                "art737",
                "art811",
                "art815.par1",
                "art816.par3",
                "art818",
                "art825",
                "art848",
                "art865",
                "art887",
                "art927",
                "art960",
                "art964",
                "art991",
                "art994",
                "art1057",
                "art1092",
                "art1230",
                "art1262",
                "art1286",
                "art1288",
                "art1307",
                "art1407",
                "art1466",
                "art1468",
                "art1487",
                "art1510",
                "art1514",
                "art1586",
                "art1686",
                "art1720",
                "art1732",
                "art1779",
            )
        },
        "CC_1916:art10": "retificacao",
        "CC_1916:art137": "retificacao",
        "CC_1916:art642": "retificacao",
        "CC_1916:art178.par10.inc6": "sem_dono",
        "CC_1916:art1081.inc1": "sem_dono",
    },
    "CPC_1973": {
        i: "continuacao"
        for i in ("CPC_1973:art13", "CPC_1973:art99.parunico", "CPC_1973:art690.par1")
    },
}
# `SEM_ROTULO` treatments whose line stays out of the base → counter in the report.
CHECKED_OUT = {"retificacao": "nota_de_retificacao", "sem_dono": "continuacao_sem_dono"}
