"""Provedores de LLM além da Anthropic: OpenAI e Kimi (Moonshot AI), pela API compatível com a da
OpenAI. Só `llm/` fala com o provedor; o estado da citação nunca vem do LLM (RN-401). O custo
de cada chamada vai ao medidor (RN-706)."""

from collections.abc import Iterator
from types import SimpleNamespace as NS
from typing import Any

import pytest

from ipsis.environment import InvalidConfiguration, load_environment
from ipsis.llm import IncompleteResponse, ModelRefusal, Usage
from ipsis.llm.openai_compatible import OpenAICompatibleClient
from ipsis.llm.providers import PROVIDERS, create_client, provider

SCHEMA = {
    "type": "object",
    "properties": {"x": {"type": "string"}},
    "required": ["x"],
    "additionalProperties": False,
}


def _uso(entrada: int, saida: int) -> NS:
    return NS(prompt_tokens=entrada, completion_tokens=saida)


def _pedaco(texto: str | None = None, *, fim: str | None = None, recusa: str | None = None) -> NS:
    delta = NS(content=texto, refusal=recusa)
    return NS(choices=[NS(delta=delta, finish_reason=fim)], usage=None)


class _SdkFalso:
    def __init__(self, resposta: Any) -> None:
        self.pedidos: list[dict[str, Any]] = []
        self.resposta = resposta
        self.chat = NS(completions=NS(create=self._criar))

    def _criar(self, **kw: Any) -> Any:
        self.pedidos.append(kw)
        return self.resposta


def _cliente(
    resposta: Any, id_provedor: str = "openai", esforco: str = ""
) -> tuple[OpenAICompatibleClient, _SdkFalso, list[tuple[str, Usage]]]:
    sdk = _SdkFalso(resposta)
    medidas: list[tuple[str, Usage]] = []
    c = OpenAICompatibleClient(
        PROVIDERS[id_provedor],
        model="modelo-x",
        effort=esforco,
        meter=lambda m, u: medidas.append((m, u)),
        sdk=sdk,
    )
    return c, sdk, medidas


def _fluxo(*pedacos: NS, uso: NS | None = None) -> Iterator[NS]:
    yield from pedacos
    if uso is not None:
        yield NS(choices=[], usage=uso)


def test_rn706_openai_streaming_devolve_o_texto_e_mede_o_uso() -> None:
    c, sdk, medidas = _cliente(
        _fluxo(_pedaco("Olá"), _pedaco(", mundo"), _pedaco(fim="stop"), uso=_uso(10, 4))
    )
    assert "".join(c.generate("sistema", [("user", "pergunta")])) == "Olá, mundo"
    assert medidas == [("modelo-x", Usage(10, 4))]
    pedido = sdk.pedidos[0]
    assert pedido["stream"] is True and pedido["stream_options"] == {"include_usage": True}
    assert pedido["messages"][0] == {"role": "system", "content": "sistema"}
    assert "max_completion_tokens" in pedido and "reasoning_effort" not in pedido


def test_openai_esforco_vai_so_quando_configurado() -> None:
    c, sdk, _ = _cliente(_fluxo(_pedaco("a", fim="stop"), uso=_uso(1, 1)), esforco="low")
    list(c.generate("s", [("user", "p")]))
    assert sdk.pedidos[0]["reasoning_effort"] == "low"


def test_kimi_usa_o_endereco_e_o_limite_da_moonshot() -> None:
    kimi = PROVIDERS["kimi"]
    assert kimi.base_url and "moonshot" in kimi.base_url
    c, sdk, _ = _cliente(_fluxo(_pedaco("a", fim="stop"), uso=_uso(1, 1)), "kimi", esforco="low")
    list(c.generate("s", [("user", "p")]))
    assert "max_tokens" in sdk.pedidos[0] and "reasoning_effort" not in sdk.pedidos[0]


@pytest.mark.parametrize(
    ("pedacos", "erro"),
    [
        ((_pedaco(recusa="não posso"),), ModelRefusal),
        ((_pedaco("a"), _pedaco(fim="content_filter")), ModelRefusal),
        ((_pedaco("a"), _pedaco(fim="length")), IncompleteResponse),
    ],
)
def test_recusa_e_corte_viram_os_erros_do_cliente(pedacos: tuple[NS, ...], erro: type) -> None:
    c, _, medidas = _cliente(_fluxo(*pedacos, uso=_uso(5, 5)))
    with pytest.raises(erro):
        list(c.generate("s", [("user", "p")]))
    assert medidas == [("modelo-x", Usage(5, 5))]  # o uso é medido mesmo com erro


def test_rn706_fluxo_interrompido_conta_o_pior_caso() -> None:
    """Sem o uso final (o usuário fechou a página), conta a entrada estimada para cima (um token
    por caractere) e a saída máxima."""
    c, _, medidas = _cliente(_fluxo(_pedaco("a"), _pedaco("b")))
    g = c.generate("sis", [("user", "pergunta")])
    next(g)
    g.close()
    ((modelo, uso),) = medidas
    assert modelo == "modelo-x" and uso.input >= len("sis") + len("pergunta")
    assert uso.output == c.max_generation_tokens


def _completo(texto: str | None, fim: str = "stop", recusa: str | None = None) -> NS:
    mensagem = NS(content=texto, refusal=recusa)
    return NS(choices=[NS(message=mensagem, finish_reason=fim)], usage=_uso(7, 3))


def test_openai_json_com_esquema_estrito() -> None:
    c, sdk, medidas = _cliente(_completo('{"x": "y"}'))
    assert c.generate_json("s", "t", SCHEMA) == {"x": "y"}
    formato = sdk.pedidos[0]["response_format"]
    assert formato["type"] == "json_schema" and formato["json_schema"]["strict"] is True
    assert formato["json_schema"]["schema"] == SCHEMA
    assert medidas == [("modelo-x", Usage(7, 3))]


def test_kimi_json_em_modo_objeto_com_o_esquema_no_sistema() -> None:
    """O modo JSON simples não garante o esquema: quem chama valida a resposta (extrator e juiz
    usam pydantic estrito; fora do formato, o trecho é ignorado, RN-208)."""
    c, sdk, _ = _cliente(_completo('{"x": "y"}'), "kimi")
    assert c.generate_json("s", "t", SCHEMA) == {"x": "y"}
    pedido = sdk.pedidos[0]
    assert pedido["response_format"] == {"type": "json_object"}
    assert '"required": ["x"]' in pedido["messages"][0]["content"]


def test_json_recusado_ou_cortado() -> None:
    with pytest.raises(ModelRefusal):
        _cliente(_completo(None, recusa="não"))[0].generate_json("s", "t", SCHEMA)
    with pytest.raises(IncompleteResponse):
        _cliente(_completo('{"x"', fim="length"))[0].generate_json("s", "t", SCHEMA)


@pytest.mark.parametrize(
    ("nome", "id_"),
    [("Anthropic", "anthropic"), ("OpenAI", "openai"), ("kimi", "kimi"), ("Moonshot AI", "kimi")],
)
def test_provedor_pelo_nome_do_ambiente(nome: str, id_: str) -> None:
    assert provider(nome).id == id_


def test_provedor_desconhecido_nao_sobe() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "Outro"})


def test_fora_da_anthropic_o_modelo_e_obrigatorio_e_o_esforco_opcional() -> None:
    with pytest.raises(InvalidConfiguration):
        load_environment({"IPSIS_LLM_PROVEDOR": "OpenAI"})
    a = load_environment({"IPSIS_LLM_PROVEDOR": "Kimi", "IPSIS_LLM_MODELO": "modelo-k"})
    assert a.llm_model == a.llm_extraction_model == "modelo-k"
    assert a.llm_effort == a.llm_extraction_effort == ""
    assert a.llm_provider == "Kimi (Moonshot AI)"  # RN-702: o nome mostrado no aviso


def test_criar_cliente_escolhe_a_classe_do_provedor() -> None:
    from ipsis.llm import AnthropicClient

    def medidor(m: str, u: Usage) -> None:
        return None

    assert isinstance(create_client("Anthropic", "m", "low", medidor), AnthropicClient)
    c = create_client("OpenAI", "m", "", medidor)
    assert isinstance(c, OpenAICompatibleClient) and c.provider.id == "openai"
