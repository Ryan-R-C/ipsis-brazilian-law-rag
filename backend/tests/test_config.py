"""Parâmetros da RN seção 12."""

import pytest

from ipsis.config import Config, carregar_config


def test_rn12_valores_iniciais_da_especificacao() -> None:
    c = carregar_config({})
    assert c.intervalo_atualizacao_dias == 7
    assert c.max_intervalo == 20
    assert c.min_palavras_texto_citado == 5
    assert c.limiar_similaridade_t5 == 0.6
    assert c.max_candidatos == 3
    assert c.dias_alteracao_recente == 365
    assert c.t8_experimental is False
    assert c.max_regeneracoes == 1
    assert c.limite_requisicoes_por_ip_dia == 20
    assert c.limite_caracteres_entrada == 10_000
    assert c.teto_custo_mensal_usd is None  # "a definir"
    assert c.min_casos_por_tipo == 20
    assert c.limite_correcao_indevida == 0


def test_rn12_variavel_de_ambiente_sobrescreve() -> None:
    c = carregar_config(
        {
            "IPSIS_MAX_CANDIDATOS": "5",
            "IPSIS_T8_EXPERIMENTAL": "true",
            "IPSIS_TETO_CUSTO_MENSAL_USD": "10.5",
        }
    )
    assert c.max_candidatos == 5
    assert c.t8_experimental is True
    assert c.teto_custo_mensal_usd == 10.5


def test_rn12_valor_invalido_falha_alto() -> None:
    with pytest.raises(ValueError):
        carregar_config({"IPSIS_MAX_CANDIDATOS": "três"})


def test_rn12_config_imutavel() -> None:
    c = carregar_config({})
    assert isinstance(c, Config)
    with pytest.raises(AttributeError):
        c.max_candidatos = 9  # type: ignore[misc]


def test_rn805_limite_de_correcao_indevida_aceita_taxa() -> None:
    assert (
        carregar_config({"IPSIS_LIMITE_CORRECAO_INDEVIDA": "0.01"}).limite_correcao_indevida == 0.01
    )
