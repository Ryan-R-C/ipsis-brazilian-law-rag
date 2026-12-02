"""API do modo Verificar texto (RN-505, RN-602 a RN-607, RN-701 a RN-704).

Rodar: `uv run uvicorn --factory ipsis.api.main:criar_app_padrao --reload`.

RN-701: nenhum texto do usuário vai para log. Os handlers de erro respondem com mensagens fixas
e registram só o tipo da exceção; os erros de validação da entrada não devolvem o texto.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date

import httpx
from fastapi import FastAPI, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from starlette.types import ASGIApp, Receive, Scope, Send

from ipsis.api import esquemas as e
from ipsis.api.ambiente import AmbienteApi, carregar_ambiente
from ipsis.api.limites import LimitePorIP
from ipsis.api.reportes import Reporte, Reportes
from ipsis.api.textos import (
    AVISO_PRIVACIDADE,
    AVISO_RESULTADOS,
    ENTRADA_INVALIDA,
    ENTRADA_LONGA,
    ERRO_INTERNO,
    LIMITE_DIARIO,
    ROTULOS_DE_ESTADO,
)
from ipsis.base.lexml import ConsultaNormasLexml, ResolverLexml
from ipsis.base.repositorio import SqliteRepositorio
from ipsis.citacoes.escrita import escrever_id
from ipsis.config import carregar_config
from ipsis.dominio import EstadoCitacao, ResultadoValidacao, TipoDiploma, TipoErro
from ipsis.ingestao.coleta import hoje_no_brasil
from ipsis.validador.explicacoes import NOMES_DE_AVISO, NOMES_DE_ERRO
from ipsis.validador.indice import IndiceBase
from ipsis.validador.validador import ConsultaNormas, Validador

log = logging.getLogger(__name__)

MAX_LINHAS_DETALHE = 300  # RN-602: texto oficial no detalhe (artigos longos são cortados)
BYTES_POR_CARACTERE = 12  # pior caso em JSON ("😀" para um caractere)


@dataclass(slots=True)
class Contexto:
    validador: Validador
    ambiente: AmbienteApi
    limite: LimitePorIP
    reportes: Reportes
    hoje: Callable[[], date] = hoje_no_brasil


class _LimiteDeCorpo:
    """RN-704: recusa corpo muito maior que o limite de caracteres antes de ler o JSON."""

    def __init__(self, app: ASGIApp, maximo: int) -> None:
        self.app, self.maximo = app, maximo

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] == "http":
            cabecalhos = dict(scope.get("headers") or [])
            tamanho = cabecalhos.get(b"content-length")
            if tamanho is not None and tamanho.isdigit() and int(tamanho) > self.maximo:
                resposta = JSONResponse({"detalhe": "Texto grande demais."}, status_code=413)
                await resposta(scope, receive, send)
                return
        await self.app(scope, receive, send)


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
    contexto = Contexto(
        Validador(indice, consulta, config),
        ambiente,
        LimitePorIP(config.limite_requisicoes_por_ip_dia, hoje_no_brasil),
        Reportes(ambiente.caminho_reportes),
    )
    return criar_app(contexto)


def _ip(request: Request, confiar_proxy: bool) -> str:
    """RN-704. Atrás de proxy confiável, o último endereço do X-Forwarded-For é o que o proxy
    viu; os anteriores podem ter sido escritos pelo cliente."""
    if confiar_proxy:
        encaminhado = request.headers.get("x-forwarded-for")
        if encaminhado:
            return encaminhado.split(",")[-1].strip()
    return request.client.host if request.client else "desconhecido"


def criar_app(ctx: Contexto) -> FastAPI:
    config = ctx.validador.config
    indice = ctx.validador.indice
    app = FastAPI(title="Ipsis", docs_url="/api/docs", openapi_url="/api/openapi.json")

    @app.exception_handler(RequestValidationError)
    async def _entrada_invalida(_: Request, exc: RequestValidationError) -> JSONResponse:
        # RN-701: a resposta padrão do FastAPI repete a entrada; aqui, nada dela volta.
        return JSONResponse({"detalhe": ENTRADA_INVALIDA}, status_code=422)

    @app.exception_handler(Exception)
    async def _erro(_: Request, exc: Exception) -> JSONResponse:
        log.error("erro na API: %s", type(exc).__name__)  # sem texto (RN-701)
        return JSONResponse({"detalhe": ERRO_INTERNO}, status_code=500)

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
        )

    @app.post("/api/verificar", response_model=e.RespostaVerificar)
    def verificar(
        pedido: e.PedidoVerificar, request: Request
    ) -> e.RespostaVerificar | JSONResponse:
        """RN-505 (sem regeneração) e RN-704."""
        if not ctx.limite.registrar(_ip(request, ctx.ambiente.confiar_proxy)):
            mensagem = LIMITE_DIARIO.format(limite=ctx.limite.limite)
            return JSONResponse({"detalhe": mensagem}, status_code=429)
        if len(pedido.texto) > config.limite_caracteres_entrada:
            mensagem = ENTRADA_LONGA.format(limite=config.limite_caracteres_entrada)
            return JSONResponse({"detalhe": mensagem}, status_code=413)
        v = ctx.validador.verificar_texto(pedido.texto)
        resumo = dict.fromkeys(EstadoCitacao, 0)
        for r in v.resultados:
            resumo[r.estado] += 1
        return e.RespostaVerificar(
            data_base=indice.data_base,
            resumo=resumo,
            citacoes=[saida(r) for r in v.resultados],
            texto_corrigido=v.texto_corrigido,
        )

    @app.post("/api/reportes", status_code=204)
    def reportar(pedido: e.PedidoReporte) -> None:
        """RN-703."""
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

    if ctx.ambiente.dir_frontend.is_dir():
        app.mount("/", StaticFiles(directory=ctx.ambiente.dir_frontend, html=True), name="web")

    maximo = config.limite_caracteres_entrada * BYTES_POR_CARACTERE + 1024
    app.add_middleware(_LimiteDeCorpo, maximo=maximo)
    return app
