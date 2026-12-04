"""API dos modos Verificar texto (RN-505, RN-602 a RN-607) e Perguntar (RN-504, RN-606), com os
limites de uso (RN-701 a RN-704) e o teto de custo (RN-706).

Rodar: `uv run uvicorn --factory ipsis.api.main:criar_app_padrao --reload`.

RN-701: nenhum texto do usuário vai para log. Os handlers de erro respondem com mensagens fixas
e registram só o tipo da exceção; os erros de validação da entrada não devolvem o texto.
"""

import ipaddress
import json
import logging
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from datetime import date

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse, Response, StreamingResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from ipsis.api import esquemas as e
from ipsis.api.ambiente import AmbienteApi, carregar_ambiente, precos_por_modelo
from ipsis.api.custo import ControleDeCusto
from ipsis.api.limites import LimitePorIP
from ipsis.api.reportes import Reporte, Reportes
from ipsis.api.textos import (
    AVISO_PRIVACIDADE,
    AVISO_RESULTADOS,
    ENTRADA_INVALIDA,
    ENTRADA_LONGA,
    ERRO_INTERNO,
    ERRO_PERGUNTAR,
    LIMITE_DIARIO,
    PERGUNTAR_DESLIGADO,
    ROTULOS_DE_ESTADO,
)
from ipsis.base.lexml import ConsultaNormasLexml, ResolverLexml
from ipsis.base.repositorio import SqliteRepositorio
from ipsis.citacoes.escrita import escrever_id
from ipsis.citacoes.extracao import ExtratorLLM
from ipsis.config import carregar_config
from ipsis.dominio import EstadoCitacao, ResultadoValidacao, TipoDiploma, TipoErro
from ipsis.ingestao.coleta import hoje_no_brasil
from ipsis.llm import ClienteAnthropic, ExtratorPorLLM
from ipsis.rag.assistente import (
    Assistente,
    Conferindo,
    Evento,
    Final,
    Regenerando,
    Resultado,
    Texto,
)
from ipsis.rag.busca import BuscaHibrida, Embutidor, EmbutidorFastembed
from ipsis.validador.aplicacao import TextoVerificado
from ipsis.validador.explicacoes import NOMES_DE_AVISO, NOMES_DE_ERRO
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import ConsultaNormas, Validador

log = logging.getLogger(__name__)

# Reportes por IP e por dia, à parte das verificações (não é parâmetro das RN: só evita que
# a tabela da RN-703 cresça sem limite).
REPORTES_POR_VERIFICACAO = 10
MAX_LINHAS_DETALHE = 300  # RN-602: texto oficial no detalhe (artigos longos são cortados)
BYTES_POR_CARACTERE = 12  # pior caso em JSON ("😀" para um caractere)


@dataclass(slots=True)
class Contexto:
    validador: Validador
    ambiente: AmbienteApi
    limite: LimitePorIP
    reportes: Reportes
    hoje: Callable[[], date] = hoje_no_brasil
    limite_reportes: LimitePorIP | None = None
    assistente: Assistente | None = None  # modo Perguntar
    custo: ControleDeCusto | None = None  # RN-706
    extrator: ExtratorLLM | None = None  # RN-201, no Verificar texto

    def llm_disponivel(self) -> bool:
        """RN-706: sem teto definido ou com o teto atingido, nada de LLM."""
        return self.custo is not None and self.custo.disponivel()


class _LimiteDeCorpo:
    """RN-704: recusa corpo muito maior que o limite de caracteres antes de ler o JSON. Conta os
    bytes recebidos, para valer também sem Content-Length (corpo chunked)."""

    def __init__(self, app: ASGIApp, maximo: int) -> None:
        self.app, self.maximo = app, maximo

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or scope["method"] not in {"POST", "PUT", "PATCH"}:
            await self.app(scope, receive, send)
            return
        partes: list[bytes] = []
        total = 0
        while True:
            msg = await receive()
            if msg["type"] == "http.disconnect":
                return
            corpo = msg.get("body", b"")
            total += len(corpo)
            if total > self.maximo:
                resposta = JSONResponse({"detalhe": "Texto grande demais."}, status_code=413)
                await resposta(scope, receive, send)
                return
            partes.append(corpo)
            if not msg.get("more_body", False):
                break
        entregue = False

        async def reler() -> Message:
            nonlocal entregue
            if not entregue:
                entregue = True
                return {"type": "http.request", "body": b"".join(partes), "more_body": False}
            return await receive()

        await self.app(scope, reler, send)


class _ErroSemTexto:
    """RN-701: captura a exceção antes do Starlette, que a relançaria para o servidor (o
    uvicorn registra o traceback com a mensagem, que pode conter texto do usuário). Aqui só o
    tipo vai para o log."""

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        iniciada = False

        async def enviar(msg: Message) -> None:
            nonlocal iniciada
            if msg["type"] == "http.response.start":
                iniciada = True
            await send(msg)

        try:
            await self.app(scope, receive, enviar)
        except Exception as exc:
            log.error("erro na API: %s", type(exc).__name__)  # sem texto (RN-701)
            if scope["type"] == "http" and not iniciada:
                await JSONResponse({"detalhe": ERRO_INTERNO}, status_code=500)(scope, receive, send)


class _ConsultaComMemoria:
    """Guarda em memória as respostas do LexML (só tipo, número e ano; nenhum texto)."""

    def __init__(self, consulta: ConsultaNormas) -> None:
        self._consulta = consulta
        self._memoria: dict[tuple[TipoDiploma, int, int], bool | None] = {}

    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        chave = (tipo, numero, ano)
        if chave not in self._memoria:
            r = self._consulta.existe(tipo, numero, ano)
            if r is None:
                return None  # inconclusivo: tenta de novo na próxima
            self._memoria[chave] = r
        return self._memoria[chave]


class _SemConsulta:
    def existe(self, tipo: TipoDiploma, numero: int, ano: int) -> bool | None:
        return None


def criar_app_padrao() -> FastAPI:
    """Monta a API com a base de `dados/base/` e as variáveis de ambiente."""
    ambiente = carregar_ambiente()
    config = carregar_config()
    consulta: ConsultaNormas = (
        _ConsultaComMemoria(
            ConsultaNormasLexml(ResolverLexml(httpx.Client(timeout=5.0, follow_redirects=True)))
        )
        if ambiente.consultar_lexml
        else _SemConsulta()
    )
    indice = IndiceBase(SqliteRepositorio.construir(ambiente.dir_base))
    busca = BuscaHibrida(indice, _embutidor(ambiente), dir_cache=ambiente.dir_cache / "rag")
    validador = Validador(indice, consulta, config, busca=busca)
    custo = ControleDeCusto(
        config.teto_custo_mensal_usd,
        ambiente.caminho_custo,
        precos_por_modelo(ambiente),
        hoje_no_brasil,
        modelos=(ambiente.llm_modelo, ambiente.llm_modelo_extracao),
    )
    gerador = ClienteAnthropic(
        modelo=ambiente.llm_modelo, esforco=ambiente.llm_esforco, medidor=custo.registrar
    )
    extrator = ExtratorPorLLM(
        ClienteAnthropic(
            modelo=ambiente.llm_modelo_extracao,
            esforco=ambiente.llm_esforco_extracao,
            medidor=custo.registrar,
        )
    )
    contexto = Contexto(
        validador,
        ambiente,
        LimitePorIP(config.limite_requisicoes_por_ip_dia, hoje_no_brasil),
        Reportes(ambiente.caminho_reportes),
        assistente=Assistente(validador, busca, gerador, extrator, llm_disponivel=custo.disponivel),
        custo=custo,
        extrator=extrator,
    )
    return criar_app(contexto)


def _embutidor(ambiente: AmbienteApi) -> Embutidor | None:
    """Sem o modelo de embeddings (desligado ou sem rede para baixá-lo), a busca é só lexical."""
    if not ambiente.usar_embeddings:
        return None
    try:
        return EmbutidorFastembed(ambiente.modelo_embeddings, ambiente.dir_cache / "modelos")
    except Exception as exc:
        log.warning("embeddings indisponíveis, busca só lexical: %s", type(exc).__name__)
        return None


def _sse(tipo: str, dados: object) -> str:
    return f"event: {tipo}\ndata: {json.dumps(dados, ensure_ascii=False)}\n\n"


def _ip(request: Request, confiar_proxy: bool) -> str:
    """RN-704. Atrás de proxy confiável, o último endereço do X-Forwarded-For é o que o proxy
    viu; os anteriores podem ter sido escritos pelo cliente."""
    ip = request.client.host if request.client else "desconhecido"
    if confiar_proxy:
        encaminhado = request.headers.get("x-forwarded-for")
        if encaminhado:
            ip = encaminhado.split(",")[-1].strip()
    try:
        endereco = ipaddress.ip_address(ip)
    except ValueError:
        return ip
    if endereco.version == 6:  # um /64 costuma ser de um só cliente
        return str(ipaddress.ip_network(f"{endereco}/64", strict=False))
    return str(endereco)


def criar_app(ctx: Contexto) -> FastAPI:
    config = ctx.validador.config
    indice = ctx.validador.indice
    limite_reportes = ctx.limite_reportes or LimitePorIP(
        ctx.limite.limite * REPORTES_POR_VERIFICACAO, ctx.hoje
    )
    app = FastAPI(title="Ipsis", docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.exception_handler(RequestValidationError)
    async def _entrada_invalida(_: Request, exc: RequestValidationError) -> JSONResponse:
        # RN-701: a resposta padrão do FastAPI repete a entrada; aqui, nada dela volta.
        return JSONResponse({"detalhe": ENTRADA_INVALIDA}, status_code=422)

    def detalhe(dispositivo_id: str) -> e.DispositivoDetalhe | None:
        d = indice.dispositivos.get(dispositivo_id)
        if d is None:
            return None
        diploma = indice.diplomas[d.diploma_id]
        linhas: list[e.Linha] = []
        pilha = [(dispositivo_id, 0)]
        total = 0
        while pilha:
            atual, nivel = pilha.pop()
            total += 1
            if len(linhas) < MAX_LINHAS_DETALHE:
                x = indice.dispositivos[atual]
                linhas.append(e.Linha(id=atual, rotulo=x.rotulo, texto=x.texto, nivel=nivel))
            pilha.extend((f, nivel + 1) for f in reversed(indice.filhos.get(atual, [])))
        return e.DispositivoDetalhe(
            id=dispositivo_id,
            escrito=escrever_id(dispositivo_id),
            diploma=diploma.nome,
            status=d.status,
            url_fonte=diploma.url,
            linhas=linhas,
            linhas_omitidas=total - len(linhas),
        )

    def saida(r: ResultadoValidacao) -> e.CitacaoSaida:
        c = r.citacao
        correcao = None
        if r.correcao is not None:
            inicio, fim = c.inicio, c.fim
            if r.correcao.motivo is TipoErro.T5:
                assert c.inicio_texto_citado is not None and c.fim_texto_citado is not None
                inicio, fim = c.inicio_texto_citado, c.fim_texto_citado
            correcao = e.CorrecaoSaida(
                original=r.correcao.original,
                novo=r.correcao.novo,
                motivo=r.correcao.motivo,
                dispositivo_id=r.correcao.dispositivo_id,
                inicio=inicio,
                fim=fim,
            )
        return e.CitacaoSaida(
            inicio=c.inicio,
            fim=c.fim,
            trecho=c.trecho,
            metodo_extracao=c.metodo_extracao,
            estado=r.estado,
            rotulo=ROTULOS_DE_ESTADO[r.estado],
            erros=[e.Nomeado(codigo=t, nome=NOMES_DE_ERRO[t]) for t in r.erros],
            avisos=[e.Nomeado(codigo=a, nome=NOMES_DE_AVISO[a]) for a in r.avisos],
            explicacao=r.explicacao,
            dispositivo=detalhe(r.dispositivo_id) if r.dispositivo_id else None,
            correcao=correcao,
            candidatos=[x for x in map(detalhe, r.candidatos) if x is not None],
        )

    def resposta(v: TextoVerificado) -> e.RespostaVerificar:
        resumo = dict.fromkeys(EstadoCitacao, 0)
        for r in v.resultados:
            resumo[r.estado] += 1
        return e.RespostaVerificar(
            data_base=indice.data_base,
            resumo=resumo,
            citacoes=[saida(r) for r in v.resultados],
            texto_corrigido=v.texto_corrigido,
        )

    def recusar(request: Request, tamanho: int) -> JSONResponse | None:
        """RN-704: o limite diário por IP vale para as duas abas, e o de caracteres também. Uma
        entrada longa demais é recusada antes de contar no limite diário."""
        if tamanho > config.limite_caracteres_entrada:
            mensagem = ENTRADA_LONGA.format(limite=config.limite_caracteres_entrada)
            return JSONResponse({"detalhe": mensagem}, status_code=413)
        if not ctx.limite.registrar(_ip(request, ctx.ambiente.confiar_proxy)):
            mensagem = LIMITE_DIARIO.format(limite=ctx.limite.limite)
            return JSONResponse({"detalhe": mensagem}, status_code=429)
        return None

    def perguntar_disponivel() -> bool:
        return ctx.assistente is not None and ctx.llm_disponivel()

    @app.get("/api/base")
    def base() -> e.RespostaBase:
        """RN-109, RN-601, RN-603, RN-604, RN-702."""
        return e.RespostaBase(
            data_base=indice.data_base,
            diplomas=[
                e.Diploma(id=d.id, nome=d.nome, url=d.url, data_coleta=d.data_coleta)
                for d in indice.diplomas.values()
            ],
            estados=[e.EstadoRotulado(estado=k, rotulo=v) for k, v in ROTULOS_DE_ESTADO.items()],
            aviso_resultados=AVISO_RESULTADOS,
            aviso_privacidade=AVISO_PRIVACIDADE.format(provedor=ctx.ambiente.provedor_llm),
            limite_caracteres=config.limite_caracteres_entrada,
            perguntar_disponivel=perguntar_disponivel(),
            extracao_llm=ctx.extrator is not None and ctx.llm_disponivel(),
            aviso_llm=None if perguntar_disponivel() else PERGUNTAR_DESLIGADO,
        )

    @app.post("/api/verificar", response_model=e.RespostaVerificar)
    def verificar(
        pedido: e.PedidoVerificar, request: Request
    ) -> e.RespostaVerificar | JSONResponse:
        """RN-505 (sem regeneração) e RN-704. RN-706: com o teto atingido, só regras."""
        recusa = recusar(request, len(pedido.texto))
        if recusa is not None:
            return recusa
        extrator = ctx.extrator if ctx.llm_disponivel() else None
        return resposta(ctx.validador.verificar_texto(pedido.texto, extrator_llm=extrator))

    def evento_sse(ev: Evento) -> str:
        if isinstance(ev, Texto):
            return _sse("texto", {"versao": ev.versao, "delta": ev.delta})
        if isinstance(ev, Conferindo):
            return _sse("conferindo", {"versao": ev.versao, "trechos": ev.trechos})
        if isinstance(ev, Resultado):
            dados = {
                "versao": ev.versao,
                "texto": ev.texto,
                "resposta": resposta(ev.verificado).model_dump(mode="json"),
            }
            return _sse("resultado", dados)
        if isinstance(ev, Regenerando):
            return _sse("regenerando", {"versao": ev.versao})
        assert isinstance(ev, Final)
        return _sse("final", {"versao": ev.versao})

    @app.post("/api/perguntar", response_model=None)
    def perguntar(pedido: e.PedidoPerguntar, request: Request) -> Response:
        """RN-606: resposta em SSE (texto, conferindo, resultado, regenerando, final). RN-704 e
        RN-706. RN-701: a pergunta e a resposta não vão para log."""
        if not perguntar_disponivel():
            return JSONResponse({"detalhe": PERGUNTAR_DESLIGADO}, status_code=503)
        recusa = recusar(request, len(pedido.pergunta))
        if recusa is not None:
            return recusa
        assistente = ctx.assistente
        assert assistente is not None

        def fluxo() -> Iterator[str]:
            try:
                for ev in assistente.responder(pedido.pergunta):
                    yield evento_sse(ev)
            except Exception as exc:
                log.error("erro no Perguntar: %s", type(exc).__name__)  # sem texto (RN-701)
                yield _sse("erro", {"detalhe": ERRO_PERGUNTAR})

        return StreamingResponse(
            fluxo(),
            media_type="text/event-stream",
            headers={"Cache-Control": "no-store", "X-Accel-Buffering": "no"},
        )

    @app.post("/api/reportes", status_code=204, response_class=Response)
    def reportar(pedido: e.PedidoReporte, request: Request) -> Response:
        """RN-703."""
        if not limite_reportes.registrar(_ip(request, ctx.ambiente.confiar_proxy)):
            mensagem = LIMITE_DIARIO.format(limite=limite_reportes.limite)
            return JSONResponse({"detalhe": mensagem}, status_code=429)
        if pedido.dispositivo_id not in indice.dispositivos:
            raise RequestValidationError([])
        ctx.reportes.guardar(
            Reporte(
                pedido.dispositivo_id,
                pedido.estado,
                tuple(pedido.erros),
                pedido.acao,
                ctx.hoje(),
            )
        )
        return Response(status_code=204)

    if ctx.ambiente.dir_frontend.is_dir():
        app.mount("/", StaticFiles(directory=ctx.ambiente.dir_frontend, html=True), name="web")

    maximo = config.limite_caracteres_entrada * BYTES_POR_CARACTERE + 1024
    app.add_middleware(_LimiteDeCorpo, maximo=maximo)
    app.add_middleware(_ErroSemTexto)  # o mais externo dos nossos
    return app
