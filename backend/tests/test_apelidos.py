"""RN-110: dicionário fechado de apelidos."""

import pytest

from ipsis.base.apelidos import APELIDOS, normalizar_nome, resolver_apelido

# Tabela da RN-110 (v1.1), transcrita da especificação. São nomes de diplomas, não texto de lei.
TABELA_RN110 = {
    "CF": [
        "CF", "CF/88", "CRFB", "CRFB/88", "Constituição", "Constituição Federal",
        "Constituição Federal de 1988", "Carta Magna",
        "Constituição da República Federativa do Brasil",
    ],
    "CC": [
        "CC", "CC/02", "CC/2002", "Código Civil", "NCC",
        "Novo Código Civil", "Código Civil de 2002",
    ],
    "CC_1916": [
        "CC/16", "CC/1916", "Código Civil de 1916", "antigo Código Civil",
        "Código Civil dos Estados Unidos do Brasil",
    ],
    "CPC": [
        "CPC", "CPC/15", "CPC/2015", "NCPC", "Novo CPC", "CPC de 2015", "Código de Processo Civil",
        "Novo Código de Processo Civil", "Código de Processo Civil de 2015",
    ],
    "CPC_1973": [
        "CPC/73", "CPC/1973", "CPC de 1973", "antigo CPC", "Código de Processo Civil de 1973",
    ],
    "CP": ["CP", "Código Penal"],
    "CPP": ["CPP", "Código de Processo Penal"],
    "CLT": ["CLT", "Consolidação das Leis do Trabalho"],
    "CDC": ["CDC", "Código de Defesa do Consumidor", "Código de Proteção e Defesa do Consumidor"],
    "CTN": ["CTN", "Código Tributário Nacional"],
    "ECA": ["ECA", "Estatuto da Criança e do Adolescente"],
    "LGPD": ["LGPD", "Lei Geral de Proteção de Dados", "Lei Geral de Proteção de Dados Pessoais"],
}  # fmt: skip


@pytest.mark.parametrize(
    ("expressao", "esperado"),
    [(e, d) for d, exprs in TABELA_RN110.items() for e in exprs],
)
def test_rn110_toda_expressao_da_tabela_resolve(expressao: str, esperado: str) -> None:
    assert resolver_apelido(expressao) == esperado


def test_rn110_dicionario_e_exatamente_a_tabela() -> None:
    esperado = {normalizar_nome(e): d for d, exprs in TABELA_RN110.items() for e in exprs}
    assert esperado == APELIDOS


def test_rn110_resolve_apelido_ignorando_caixa_acento_espacos() -> None:
    assert resolver_apelido("codigo   de processo CIVIL") == "CPC"
    assert resolver_apelido("  constituicao federal ") == "CF"
    assert resolver_apelido("cf/88") == "CF"


def test_rn110_antigo_e_ano_antigo_resolvem_para_revogado() -> None:
    assert resolver_apelido("Código Civil") == "CC"
    assert resolver_apelido("antigo Código Civil") == "CC_1916"
    assert resolver_apelido("Código de Processo Civil") == "CPC"
    assert resolver_apelido("Código de Processo Civil de 1973") == "CPC_1973"


def test_rn110_apelido_fora_do_dicionario_nao_resolve() -> None:
    assert resolver_apelido("Lei de Licitações") is None
    assert resolver_apelido("Estatuto do Idoso") is None
    assert resolver_apelido("") is None
