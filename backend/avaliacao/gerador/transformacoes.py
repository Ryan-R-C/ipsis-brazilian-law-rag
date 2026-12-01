"""Gerador de erros injetados (RN-803) e das citações corretas do mesmo conjunto (RN-802).

Cada caso parte de um dispositivo da base e só é aceito quando o resultado esperado pela RN-402
sai sem ambiguidade; senão, o gerador sorteia outro. Decisões da etapa 3 (docs/memoria/etapa-3.md):

- T2, T6, T7 e T9 vão sem texto citado (com texto, o passo 3b ou o 1e mudariam o caso).
- T3 e T4 descartam alvo que exista e não esteja vigente (seria T6 pelo passo 4).
- T5 é rotulado por construção, independente da métrica de similaridade: alteração leve (uma
  palavra interna removida ou duas vizinhas trocadas) → CORRIGIDA; pesada (mais da metade das
  palavras trocadas) → DIVERGENTE.
"""

import random
import re
from collections.abc import Callable
from dataclasses import dataclass, field

from avaliacao.gerador.escrita import (
    Forma,
    escrever_citacao,
    escrever_t7,
    numero_legal,
    segmentos,
)
from avaliacao.gerador.lexml import ConsultaLexml
from avaliacao.gerador.trechos import (
    IndiceBase,
    normalizar_forte,
    trecho_aceitavel,
)
from avaliacao.modelo import INEXISTENTE, Caso, CitacaoOuro, FonteCaso, Transformacao
from ipsis.base.apelidos import expressoes_do_diploma
from ipsis.dominio import EstadoCitacao, StatusDispositivo, TipoErro

MIN_PALAVRAS_TRECHO_GERADO = 10  # T5 leve precisa de trecho com pelo menos 10 palavras
MAX_PALAVRAS_TRECHO_GERADO = 20
TENTATIVAS_POR_CASO = 400

# RN-101 e RN-102: leis da própria lista de diplomas não servem para FORA_DA_BASE nem para T1.
# Os números dos diplomas da base são conferidos contra `diplomas.json` por teste; os demais
# (CP, CPP, CLT, CDC, CTN, ECA, CPC/1973 e CC/1916) vêm da tabela das RN e só serão
# confirmados pela ingestão da etapa 2b (RN-103). Aqui só servem para excluir.
NUMEROS_DOS_DIPLOMAS = {10406, 13105, 8078, 5172, 8069, 13709, 5869, 3071, 2848, 3689, 5452}
_LEI = re.compile(r"^Lei nº ([\d.]+),? de \d{2}/\d{2}/(\d{4})$")

# RN-206: o texto citado fica imediatamente antes ou depois da citação, na mesma frase.
_MOLDURAS_COM_TRECHO = (
    "Conforme {o} {cit}, “{q}”.",
    "Nos termos {de} {cit}, “{q}”.",
    "Segundo {o} {cit}: “{q}”.",
    "“{q}” ({cit}).",
)
_MOLDURAS_SEM_TRECHO = (
    "A questão é disciplinada {em} {cit}.",
    "Aplica-se ao caso {o} {cit}.",
    "O tema é tratado {em} {cit}.",
    "Confira-se {o} {cit}.",
)


class GeracaoInsuficiente(RuntimeError):
    """O gerador não achou casos válidos suficientes para um tipo."""


def _artigos(genero: str) -> dict[str, str]:
    f = genero == "f"
    return {"o": "a" if f else "o", "de": "da" if f else "do", "em": "na" if f else "no"}


def montar_paragrafo(
    rng: random.Random, cit: str, genero: str, texto_citado: str | None
) -> tuple[str, int]:
    """Põe a citação numa moldura neutra. Devolve (parágrafo, posição da citação)."""
    molduras = _MOLDURAS_COM_TRECHO if texto_citado is not None else _MOLDURAS_SEM_TRECHO
    moldura = rng.choice(molduras)
    antes, depois = moldura.split("{cit}")
    valores = {**_artigos(genero), "q": texto_citado or ""}
    prefixo = antes.format(**valores)
    return prefixo + cit + depois.format(**valores), len(prefixo)


def trocar_artigo(id_: str, novo_artigo: str) -> str:
    """Troca o segmento do artigo, mantendo os níveis inferiores (RN-303)."""
    diploma, caminho = id_.split(":", 1)
    resto = caminho.split(".")[1:]
    return ".".join([f"{diploma}:{novo_artigo}", *resto])


def leis_fora_da_base(indice: IndiceBase) -> list[tuple[int, int]]:
    """Leis ordinárias citadas como alteradoras ou revogadoras na base, fora das RN-101/102."""
    leis: set[tuple[int, int]] = set()
    for d in indice.dispositivos.values():
        for nome in (d.alterado_por, d.revogado_por):
            m = _LEI.match(nome or "")
            if m:
                numero = int(m[1].replace(".", ""))
                if numero not in NUMEROS_DOS_DIPLOMAS:
                    leis.add((numero, int(m[2])))
    return sorted(leis)


@dataclass
class Gerador:
    """RN-803."""

    indice: IndiceBase
    consulta: ConsultaLexml
    semente: str = "ipsis-etapa-3"
    min_palavras_texto_citado: int = 5  # RN-404, vem de config.py
    urns_consultadas: set[str] = field(default_factory=set)

    def __post_init__(self) -> None:
        ix = self.indice
        ativos = [d for d in ix.diplomas if d not in ix.diplomas_revogados]
        self._diplomas = ativos
        self._vigentes = [
            i for i in ix.dispositivos if i.split(":")[0] in ativos and ix.vigente_na_linha(i)
        ]
        self._nao_vigentes = [
            i
            for i in ix.dispositivos
            if i.split(":")[0] in ativos
            and ix.dispositivos[i].status is not StatusDispositivo.VIGENTE
        ]
        self._com_texto = [
            i
            for i in self._vigentes
            if len(ix.dispositivos[i].texto.split()) >= MIN_PALAVRAS_TRECHO_GERADO
        ]
        self._leis = leis_fora_da_base(ix)

    # --- utilitários --------------------------------------------------------------------

    def _rng(self, transformacao: Transformacao) -> random.Random:
        return random.Random(f"{self.semente}:{transformacao}")

    def _apelido(self, rng: random.Random, diploma: str) -> str:
        return rng.choice(expressoes_do_diploma(diploma))

    def _citar(
        self, rng: random.Random, id_: str, *, com_diploma: bool = True, diploma: str | None = None
    ) -> tuple[str, str]:
        profundo = segmentos(id_)[-1]
        formas = [Forma.DESCENDENTE, Forma.VIRGULA]
        if com_diploma and profundo["ali"] is None:
            formas.append(Forma.DIPLOMA_PRIMEIRO)
        forma = rng.choice(formas)
        apelido = self._apelido(rng, diploma or id_.split(":")[0]) if com_diploma else None
        return escrever_citacao(id_, apelido, forma, por_extenso=rng.random() < 0.2)

    def _trecho(self, rng: random.Random, id_: str) -> str | None:
        return self.indice.trecho_unico(
            id_, rng, MIN_PALAVRAS_TRECHO_GERADO, MAX_PALAVRAS_TRECHO_GERADO
        )

    def _caso(
        self,
        rng: random.Random,
        transformacao: Transformacao,
        cit: str,
        genero: str,
        *,
        texto_citado: str | None,
        dispositivo_correto: str | None,
        estado: EstadoCitacao,
        erros: tuple[TipoErro, ...] = (),
        origem: str | None = None,
        evidencia: dict[str, object] | None = None,
        dispositivo_citado: str | None = None,
    ) -> Caso:
        texto, inicio = montar_paragrafo(rng, cit, genero, texto_citado)
        ouro = CitacaoOuro(
            inicio=inicio,
            fim=inicio + len(cit),
            trecho=cit,
            texto_citado=texto_citado,
            dispositivo_correto=dispositivo_correto,
            estado=estado,
            erros=erros,
            dispositivo_citado=dispositivo_citado,
        )
        return Caso(
            id="",
            fonte=FonteCaso.INJETADO,
            texto=texto,
            citacoes=(ouro,),
            transformacao=transformacao,
            origem=origem,
            evidencia=evidencia,
        )

    def _alvo_aceitavel(self, alvo: str, origem: str) -> bool:
        """T3/T4: o alvo não existe (passo 3b) ou existe e está vigente na linha (passo 5b)."""
        if alvo == origem:
            return False
        if alvo in self.indice.dispositivos:
            return self.indice.vigente_na_linha(alvo)
        return True

    # --- citações corretas --------------------------------------------------------------

    def correta(self, rng: random.Random, variante: int) -> Caso | None:
        """RN-402, passos 5a e 6: CONFERIDA. Variante 0: sem trecho; 1: trecho do próprio
        dispositivo; 2: trecho de um descendente, citado pelo ascendente."""
        id_ = rng.choice(self._vigentes if variante == 0 else self._com_texto)
        citado, trecho = id_, None
        if variante >= 1:
            trecho = self._trecho(rng, id_)
            if trecho is None:
                return None
        if variante == 2:
            ascendentes = self.indice.ascendentes(id_)
            if not ascendentes:
                return None
            citado = rng.choice(ascendentes)
        cit, genero = self._citar(rng, citado)
        return self._caso(
            rng,
            Transformacao.CORRETA,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=citado,
            dispositivo_citado=citado,
            estado=EstadoCitacao.CONFERIDA,
            origem=id_,
        )

    def _escrever_lei(self, rng: random.Random, numero: int, ano: int) -> str:
        milhar = f"{numero:,}".replace(",", ".")
        artigo = numero_legal(1)  # o número do artigo não é conferido; só o art. 1º é seguro
        ano_escrito = str(ano) if rng.random() < 0.7 else f"{ano % 100:02d}"
        lei = rng.choice(("Lei", "Lei nº"))
        return f"art. {artigo} da {lei} {milhar}/{ano_escrito}"

    def fora_da_base(self, rng: random.Random) -> Caso | None:
        """RN-402, passo 1a; RN-407: lei real fora da base → FORA_DA_BASE, sem erro."""
        numero, ano = rng.choice(self._leis)
        resposta = self.consulta.consultar_lei(numero, ano)
        self.urns_consultadas.add(resposta.urn)
        if resposta.existe is not True:
            return None
        cit = self._escrever_lei(rng, numero, ano)
        return self._caso(
            rng,
            Transformacao.FORA_DA_BASE,
            cit,
            "m",
            texto_citado=None,
            dispositivo_correto=None,
            estado=EstadoCitacao.FORA_DA_BASE,
            evidencia=resposta.como_evidencia(),
        )

    # --- erros injetados (RN-803) -------------------------------------------------------

    def t1(self, rng: random.Random) -> Caso | None:
        """Lei que o LexML confirma não existir → T1, DIVERGENTE (RN-402, passo 1b)."""
        if rng.random() < 0.5:
            numero, ano_real = rng.choice(self._leis)  # número real com o ano errado
            ano = ano_real + rng.choice([-1, 1]) * rng.randint(1, 8)
            if ano > 2026 or ano < 1946:
                return None
        else:
            numero, ano = rng.randint(15_600, 19_999), rng.randint(1990, 2025)
        if numero in NUMEROS_DOS_DIPLOMAS:
            return None
        resposta = self.consulta.consultar_lei(numero, ano)
        self.urns_consultadas.add(resposta.urn)
        if resposta.existe is not False:
            return None
        cit = self._escrever_lei(rng, numero, ano)
        return self._caso(
            rng,
            Transformacao.T1,
            cit,
            "m",
            texto_citado=None,
            dispositivo_correto=INEXISTENTE,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(TipoErro.T1,),
            evidencia=resposta.como_evidencia(),
        )

    def t2(self, rng: random.Random) -> Caso | None:
        """Artigo maior que o último do diploma, sem texto citado → T2 (passo 3d)."""
        id_ = rng.choice(self._vigentes)
        diploma = id_.split(":")[0]
        numero = self.indice.ultimo_numero_de_artigo(diploma) + rng.randint(1, 60)
        falso = trocar_artigo(id_, f"art{numero}")
        cit, genero = self._citar(rng, falso)
        return self._caso(
            rng,
            Transformacao.T2,
            cit,
            genero,
            texto_citado=None,
            dispositivo_correto=INEXISTENTE,
            dispositivo_citado=falso,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(TipoErro.T2,),
            origem=id_,
        )

    def t3(self, rng: random.Random) -> Caso | None:
        """Outro artigo do mesmo diploma, mesmo texto citado → T3, CORRIGIDA (passos 3b/5b)."""
        id_ = rng.choice(self._com_texto)
        diploma = id_.split(":")[0]
        artigo = rng.choice(self.indice.artigos(diploma)).split(":")[1]
        alvo = trocar_artigo(id_, artigo)
        if alvo.split(".")[0] == id_.split(".")[0] or not self._alvo_aceitavel(alvo, id_):
            return None
        return self._troca_com_trecho(rng, Transformacao.T3, TipoErro.T3, id_, alvo)

    def t4(self, rng: random.Random) -> Caso | None:
        """Outro diploma, mesmo número e texto citado → T4, CORRIGIDA (passos 3b/5b)."""
        id_ = rng.choice(self._com_texto)
        diploma = id_.split(":")[0]
        outro = rng.choice([d for d in self._diplomas if d != diploma])
        alvo = f"{outro}:{id_.split(':', 1)[1]}"
        if not self._alvo_aceitavel(alvo, id_):
            return None
        return self._troca_com_trecho(rng, Transformacao.T4, TipoErro.T4, id_, alvo)

    def _troca_com_trecho(
        self, rng: random.Random, transf: Transformacao, erro: TipoErro, id_: str, alvo: str
    ) -> Caso | None:
        trecho = self._trecho(rng, id_)
        if trecho is None:
            return None
        cit, genero = self._citar(rng, alvo)
        return self._caso(
            rng,
            transf,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=id_,
            dispositivo_citado=alvo,
            estado=EstadoCitacao.CORRIGIDA,
            erros=(erro,),
            origem=id_,
        )

    # --- armadilhas -------------------------------------------------------------------

    def correta_trecho_repetido(self, rng: random.Random) -> Caso | None:
        """RN-402, passo 5a: o trecho também está em outro dispositivo, mas está no citado
        → CONFERIDA. O passo 5a vem antes do 5b."""
        repetidos = self.indice.armadilhas(MIN_PALAVRAS_TRECHO_GERADO).repetidos
        if not repetidos:
            return None
        trecho, ids = rng.choice(repetidos)
        citado = rng.choice(ids)
        cit, genero = self._citar(rng, citado)
        return self._caso(
            rng,
            Transformacao.CORRETA_TRECHO_REPETIDO,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=citado,
            dispositivo_citado=citado,
            estado=EstadoCitacao.CONFERIDA,
            origem=citado,
        )

    def armadilha_ambiguo(self, rng: random.Random) -> Caso | None:
        """RN-406: o trecho bate com dois ou mais dispositivos, nenhum deles o citado.

        - Citado inexistente: o passo 3b não acha "exatamente um" → 3d, T2, DIVERGENTE.
        - Citado existente e vigente: o 5b não acha "exatamente um" e o 5c exige que nenhum
          outro dispositivo bata → 5d, T5, DIVERGENTE.
        """
        repetidos = self.indice.armadilhas(MIN_PALAVRAS_TRECHO_GERADO).repetidos
        if not repetidos:
            return None
        trecho, ids = rng.choice(repetidos)
        base = rng.choice(ids)
        diploma = base.split(":")[0]
        if rng.random() < 0.5:
            numero = self.indice.ultimo_numero_de_artigo(diploma) + rng.randint(1, 60)
            citado = trocar_artigo(base, f"art{numero}")
            correto, erro = INEXISTENTE, TipoErro.T2
        else:
            citado = rng.choice(self.indice.artigos(diploma))
            if not self.indice.vigente_na_linha(citado) or any(
                self.indice.relacionados(citado, i) for i in ids
            ):
                return None
            if normalizar_forte(trecho) in self.indice.integral_forte(citado):
                return None
            correto, erro = citado, TipoErro.T5
        cit, genero = self._citar(rng, citado)
        return self._caso(
            rng,
            Transformacao.ARMADILHA_AMBIGUO,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=correto,
            dispositivo_citado=citado,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(erro,),
            origem=base,
        )

    def armadilha_bloco(self, rng: random.Random) -> Caso | None:
        """RN-402 v1.4, bloqueio: o trecho é de um só dispositivo, mas também está num bloco de
        alteração → DIVERGENTE com o erro que a correção teria (T3 ou T4)."""
        em_blocos = self.indice.armadilhas(MIN_PALAVRAS_TRECHO_GERADO).em_blocos
        if not em_blocos:
            return None
        trecho, id_ = rng.choice(em_blocos)
        diploma = id_.split(":")[0]
        if rng.random() < 0.5:
            alvo = trocar_artigo(id_, rng.choice(self.indice.artigos(diploma)).split(":")[1])
            if alvo.split(".")[0] == id_.split(".")[0]:
                return None
            erro = TipoErro.T3
        else:
            outros = [d for d in self._diplomas if d != diploma]
            if not outros:
                return None
            alvo = f"{rng.choice(outros)}:{id_.split(':', 1)[1]}"
            erro = TipoErro.T4
        if not self._alvo_aceitavel(alvo, id_):
            return None
        cit, genero = self._citar(rng, alvo)
        return self._caso(
            rng,
            Transformacao.ARMADILHA_BLOCO,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=id_,
            dispositivo_citado=alvo,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(erro,),
            origem=id_,
        )

    def armadilha_curto(self, rng: random.Random) -> Caso | None:
        """RN-404: trecho com menos de MIN_PALAVRAS_TEXTO_CITADO palavras não serve para achar
        outro dispositivo. Citado inexistente → 3d, T2, DIVERGENTE (o trecho é único na base,
        então um validador que ignorasse o mínimo corrigiria)."""
        curto = self.min_palavras_texto_citado - 1
        if curto < 1:
            return None
        id_ = rng.choice(self._com_texto)
        trecho = self.indice.trecho_unico(id_, rng, curto, curto)
        if trecho is None or len(trecho.split()) != curto:
            return None
        diploma = id_.split(":")[0]
        numero = self.indice.ultimo_numero_de_artigo(diploma) + rng.randint(1, 60)
        citado = trocar_artigo(id_, f"art{numero}")
        cit, genero = self._citar(rng, citado)
        return self._caso(
            rng,
            Transformacao.ARMADILHA_CURTO,
            cit,
            genero,
            texto_citado=trecho,
            dispositivo_correto=INEXISTENTE,
            dispositivo_citado=citado,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(TipoErro.T2,),
            origem=id_,
        )

    def t5(self, rng: random.Random, pesada: bool) -> Caso | None:
        """Texto citado alterado (RN-803). Leve → CORRIGIDA (passo 5c, com T6 se o dispositivo
        tem `alterado_por`); pesada → DIVERGENTE (passo 5d)."""
        id_ = rng.choice(self._com_texto)
        trecho = self._trecho(rng, id_)
        if trecho is None:
            return None
        palavras = trecho.split()
        alterado = (
            self._alterar_pesado(rng, palavras) if pesada else self._alterar_leve(rng, palavras)
        )
        if alterado is None:
            return None
        forte = normalizar_forte(alterado)
        if (
            forte == normalizar_forte(trecho)
            or self.indice.ocorre(forte)
            or not trecho_aceitavel(alterado)
        ):
            return None
        cit, genero = self._citar(rng, id_)
        if pesada:
            erros: tuple[TipoErro, ...] = (TipoErro.T5,)
            transf, estado = Transformacao.T5_PESADA, EstadoCitacao.DIVERGENTE
        else:
            transf, estado = Transformacao.T5_LEVE, EstadoCitacao.CORRIGIDA
            alterado_por = self.indice.dispositivos[id_].alterado_por
            erros = (TipoErro.T5, TipoErro.T6) if alterado_por else (TipoErro.T5,)
        return self._caso(
            rng,
            transf,
            cit,
            genero,
            texto_citado=alterado,
            dispositivo_correto=id_,
            dispositivo_citado=id_,
            estado=estado,
            erros=erros,
            origem=id_,
        )

    @staticmethod
    def _alterar_leve(rng: random.Random, palavras: list[str]) -> str | None:
        p = list(palavras)
        if rng.random() < 0.5:
            del p[rng.randint(1, len(p) - 2)]
        else:
            i = rng.randint(1, len(p) - 3)
            if normalizar_forte(p[i]) == normalizar_forte(p[i + 1]):
                return None
            p[i], p[i + 1] = p[i + 1], p[i]
        return " ".join(p)

    def _alterar_pesado(self, rng: random.Random, palavras: list[str]) -> str | None:
        doador = self.indice.dispositivos[rng.choice(self._com_texto)].texto.split()
        p = list(palavras)
        k = len(p) // 2 + 1
        posicoes = rng.sample(range(1, len(p) - 1), k)
        for i in posicoes:
            nova = rng.choice(doador).strip(".,;:")
            if not nova or normalizar_forte(nova) == normalizar_forte(p[i]):
                return None
            p[i] = nova
        return " ".join(p)

    def t6(self, rng: random.Random) -> Caso | None:
        """Dispositivo REVOGADO ou VETADO, sem texto citado → T6, DIVERGENTE (passo 4)."""
        id_ = rng.choice(self._nao_vigentes)
        cit, genero = self._citar(rng, id_)
        return self._caso(
            rng,
            Transformacao.T6,
            cit,
            genero,
            texto_citado=None,
            dispositivo_correto=id_,
            dispositivo_citado=id_,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(TipoErro.T6,),
            origem=id_,
        )

    def t7(self, rng: random.Random) -> Caso | None:
        """Inciso escrito como "§ (romano)" ou parágrafo como "inciso (arábico)" → T7, CORRIGIDA
        (passo 3a). Só quando a leitura errada não existe e a correta é única e vigente."""
        id_ = rng.choice(self._vigentes)
        segs = segmentos(id_)
        if len(segs) != 2:
            return None
        filho = segs[1]
        artigo = id_.split(".")[0]
        if filho["inc"] is not None and not filho["inc_l"]:
            errado = f"{artigo}.par{int(filho['inc'])}"
        elif filho["par"] is not None and not filho["par_l"]:
            errado = f"{artigo}.inc{int(filho['par'])}"
        else:
            return None
        if errado in self.indice.dispositivos:
            return None
        if filho["inc"] == "1" and f"{artigo}.parunico" in self.indice.dispositivos:
            return None  # "§ I" pode querer dizer o parágrafo único (RN-503: na dúvida, fora)
        cit = escrever_t7(id_, self._apelido(rng, id_.split(":")[0]))
        return self._caso(
            rng,
            Transformacao.T7,
            cit,
            "m",
            texto_citado=None,
            dispositivo_correto=id_,
            dispositivo_citado=errado,
            estado=EstadoCitacao.CORRIGIDA,
            erros=(TipoErro.T7,),
            origem=id_,
        )

    def t9(self, rng: random.Random) -> Caso | None:
        """Sem diploma e sem outro diploma no parágrafo → T9, DIVERGENTE (passo 1e)."""
        id_ = rng.choice(self._vigentes)
        cit, genero = self._citar(rng, id_, com_diploma=False)
        return self._caso(
            rng,
            Transformacao.T9,
            cit,
            genero,
            texto_citado=None,
            dispositivo_correto=id_,
            dispositivo_citado=id_,
            estado=EstadoCitacao.DIVERGENTE,
            erros=(TipoErro.T9,),
            origem=id_,
        )

    # --- conjunto -----------------------------------------------------------------------

    def _coletar(
        self,
        transf: Transformacao,
        quantidade: int,
        fazer: Callable[[random.Random, int], Caso | None],
    ) -> list[Caso]:
        rng = self._rng(transf)
        casos: list[Caso] = []
        vistos: set[str] = set()
        tentativas = 0
        while len(casos) < quantidade:
            tentativas += 1
            if tentativas > TENTATIVAS_POR_CASO * quantidade:
                raise GeracaoInsuficiente(f"{transf}: {len(casos)} de {quantidade}")
            caso = fazer(rng, len(casos))
            if caso is None or caso.texto in vistos:
                continue
            vistos.add(caso.texto)
            numero = len(casos) + 1
            casos.append(_com_id(caso, f"inj-{transf.lower()}-{numero:03d}"))
        return casos

    def gerar(self, por_tipo: int) -> list[Caso]:
        """RN-802: `por_tipo` casos para cada tipo e o mesmo total de citações corretas."""
        pesadas = por_tipo // 4
        erradas = [
            self._coletar(Transformacao.T1, por_tipo, lambda r, _: self.t1(r)),
            self._coletar(Transformacao.T2, por_tipo, lambda r, _: self.t2(r)),
            self._coletar(Transformacao.T3, por_tipo, lambda r, _: self.t3(r)),
            self._coletar(Transformacao.T4, por_tipo, lambda r, _: self.t4(r)),
            self._coletar(
                Transformacao.T5_LEVE, por_tipo - pesadas, lambda r, _: self.t5(r, False)
            ),
            self._coletar(Transformacao.T5_PESADA, pesadas, lambda r, _: self.t5(r, True)),
            self._coletar(Transformacao.T6, por_tipo, lambda r, _: self.t6(r)),
            self._coletar(Transformacao.T7, por_tipo, lambda r, _: self.t7(r)),
            self._coletar(Transformacao.T9, por_tipo, lambda r, _: self.t9(r)),
        ]
        erradas += [
            self._coletar(
                Transformacao.ARMADILHA_AMBIGUO, por_tipo, lambda r, _: self.armadilha_ambiguo(r)
            ),
            self._coletar(
                Transformacao.ARMADILHA_BLOCO, por_tipo, lambda r, _: self.armadilha_bloco(r)
            ),
            self._coletar(
                Transformacao.ARMADILHA_CURTO, por_tipo, lambda r, _: self.armadilha_curto(r)
            ),
        ]
        total_erradas = sum(len(g) for g in erradas)
        outras_corretas = [
            self._coletar(Transformacao.FORA_DA_BASE, por_tipo, lambda r, _: self.fora_da_base(r)),
            self._coletar(
                Transformacao.CORRETA_TRECHO_REPETIDO,
                por_tipo,
                lambda r, _: self.correta_trecho_repetido(r),
            ),
        ]
        restantes = total_erradas - sum(len(g) for g in outras_corretas)
        corretas = self._coletar(
            Transformacao.CORRETA, restantes, lambda r, n: self.correta(r, n % 3)
        )
        return [c for grupo in [corretas, *outras_corretas, *erradas] for c in grupo]


def _com_id(caso: Caso, id_: str) -> Caso:
    return Caso(
        id=id_,
        fonte=caso.fonte,
        texto=caso.texto,
        citacoes=caso.citacoes,
        transformacao=caso.transformacao,
        origem=caso.origem,
        evidencia=caso.evidencia,
    )


__all__ = ["GeracaoInsuficiente", "Gerador", "leis_fora_da_base"]
