"""Adaptador da árvore estruturada do normas.leg.br (API pública, `tipo_documento=maior-detalhe`).

Converte a árvore JSON-LD da fonte nos dispositivos da base: RN-103 (metadados), RN-105
(granularidade), RN-106 (status), RN-107 (última alteração), RN-108 (só texto vigente) e
RN-303 (ID canônico).

Decisões de ingestão (30/11/2026, com o usuário):
- Versões geradas por decisão judicial são ignoradas (RN-106); um nó que só tenha esse tipo de
  versão vira erro no relatório.
- Nós de medida provisória caducada ou convertida em lei (identificador com ",mpv-" e versão
  efetiva de supressão) são excluídos e contados no relatório; cada descendente excluído também
  precisa ser nó de MP suprimido.
- O ID canônico sai do rótulo vigente (a fonte mantém o identificador antigo após renumeração).
- O texto fica sem anotações; as notas da fonte (`publisherNote`) vão em `anotacoes`.

Decisões da etapa 2 (01/12/2026, RN v1.3):
- Tipo de versão que o adaptador não conhece é recusado.
- Deslocamento (ex.: EC 80 na CF): o nó antigo ("suprimido por movimento") sai da base e é
  contado; o nó novo herda o histórico do antigo, e o deslocamento não conta como alteração.
- Nó de MP ainda vigente repetido, com o mesmo texto, por nó da lei de conversão: fica o da lei,
  e o caso é contado; com texto diferente, erro.
- Veto rejeitado vale como redação dada pela lei vetada; retificação, pela norma retificada.
- Bloco de alteração (texto de outra norma que o dispositivo altera) fica fora da base, é
  contado e guardado à parte (RN-105 v1.4); o dispositivo que faz a alteração fica, com o
  próprio texto.

Princípio (RN-503 aplicada à ingestão): o adaptador não resolve sozinho o que as RN não definem.
Esses casos viram erro no relatório, e o pipeline não grava a base enquanto houver erro.
"""

import html
import re
from collections import Counter
from collections.abc import Iterator, Mapping
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ipsis.dominio import (
    BlocoAlteracao,
    Dispositivo,
    NivelDispositivo,
    StatusDispositivo,
    TipoDiploma,
)
from ipsis.ingestao.catalogo import EntradaCatalogo

Json = Mapping[str, Any]

NIVEIS: dict[str, NivelDispositivo] = {
    "artigo": NivelDispositivo.ARTIGO,
    "paragrafo": NivelDispositivo.PARAGRAFO,
    "inciso": NivelDispositivo.INCISO,
    "alinea": NivelDispositivo.ALINEA,
    "item": NivelDispositivo.ITEM,
}
CAPUT = "caput"
# Bloco com o texto de outra norma que o dispositivo altera ("passa a vigorar com...").
BLOCO_DE_ALTERACAO = "bloco.de.alteracao"
ARTICULADO = "componente.autonomo.articulado"
OMISSIS = "omissis"

TIPOS_NORMA: dict[str, TipoDiploma] = {
    "constituicao": TipoDiploma.CONSTITUICAO,
    "lei": TipoDiploma.LEI,
    "lei.complementar": TipoDiploma.LEI_COMPLEMENTAR,
    "decreto.lei": TipoDiploma.DECRETO_LEI,
}

# Tipos de versão da fonte.
JUDICIAL = "Court_Decision_Version"
REVOGACAO = "Repeal_Version"
SUPRESSAO = "Suppression_Version"
VETO_DE_INCLUSAO = "Vetoed_Insertion_Version"
ORIGINAL = "Original_Version"
RENUMERACAO = "Renumbering_Version"
RESTAURACAO = "Text_Restoration_Version"
RETIFICACAO = "Text_Rectification_Version"
VETO_REJEITADO = "Rejected_Veto_Version"
SUPRESSAO_POR_DESLOCAMENTO = "Suppression_By_Moviment_Version"
INCLUSAO_POR_DESLOCAMENTO = "Insertion_By_Moviment_Version"
# RN-107: redação dada ou inclusão por outra norma.
ALTERACOES = {
    "Insertion_Version",
    "Text_Change_Version",
    "Reinsertion_Version",
    "Text_Indirect_Change_Version",
}
# Versões que não dão nem tiram redação: no histórico, são puladas (RN-107).
SEM_REDACAO = {
    RENUMERACAO,
    "Vetoed_Text_Change_Version",
    "Applicability_Suppression_Version",
    INCLUSAO_POR_DESLOCAMENTO,
}
TIPOS_CONHECIDOS = (
    ALTERACOES
    | SEM_REDACAO
    | {
        ORIGINAL,
        JUDICIAL,
        REVOGACAO,
        SUPRESSAO,
        VETO_DE_INCLUSAO,
        RESTAURACAO,
        RETIFICACAO,
        VETO_REJEITADO,
        SUPRESSAO_POR_DESLOCAMENTO,
    }
)

# RN-106: marcações do texto oficial.
MARCA_REVOGADO = re.compile(r"^\(\s*revogad[oa]\b", re.IGNORECASE)
MARCA_SUPRIMIDO = re.compile(r"^\(\s*suprimid[oa]\b", re.IGNORECASE)
MARCA_VETADO = re.compile(r"^\(\s*vetad[oa]\s*\)", re.IGNORECASE)

_URN = re.compile(r"(urn:lex:[^@!&\s]+)")
_DATA_URN = re.compile(r"urn:lex:br:[^;@]*?:(\d{4}-\d{2}-\d{2});")
_DATA_NOME = re.compile(r"\b(\d{2})/(\d{2})/(\d{4})\b")
# RN-107 v1.3: norma retificada e lei vetada, lidas do nome que a fonte dá à versão.
_RETIFICADA = re.compile(r"^Retifica[çc][ãa]o (?:à|ao|a|da|do) (.+? de \d{2}/\d{2}/\d{4})")
_VETADA = re.compile(r"\bVeto(?: \w+)* Rejeitado d[ao] (.+? de \d{2}/\d{2}/\d{4})")
_ROMANO = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALORES_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


class MetadadosDivergentes(ValueError):
    """RN-103: metadados da fonte não conferem com o catálogo; a ingestão é interrompida."""


class _Recusa(Exception):
    """Caso que o adaptador não resolve sozinho; vira erro no relatório."""

    def __init__(self, motivo: str, id_fonte: str | None = None) -> None:
        super().__init__(motivo)
        self.motivo = motivo
        self.id_fonte = id_fonte


@dataclass(frozen=True, slots=True)
class MetadadosFonte:
    """Metadados do diploma como vieram da fonte (RN-103)."""

    urn: str
    tipo: TipoDiploma | None
    numero: int | None
    data: date
    revogado: bool
    nome: str


@dataclass(slots=True)
class RelatorioIngestao:
    """Contagens e problemas de uma ingestão; vai para `dados/base/relatorio_ingestao.json`."""

    diploma_id: str
    total_dispositivos: int = 0
    por_nivel: dict[str, int] = field(default_factory=dict)
    por_status: dict[str, int] = field(default_factory=dict)
    versoes_judiciais_ignoradas: int = 0
    excluidos_mp: list[str] = field(default_factory=list)
    supressoes_fora_de_mp: list[str] = field(default_factory=list)
    sem_data_alteracao: list[str] = field(default_factory=list)
    # RN-107: norma alteradora (como na fonte) → data lida no LexML, quando a fonte só traz o ano.
    datas_pelo_lexml: dict[str, str] = field(default_factory=dict)
    rotulos_ausentes: list[str] = field(default_factory=list)
    revogados_com_filhos_vigentes: list[str] = field(default_factory=list)
    conflitos_artigo_caput: list[str] = field(default_factory=list)
    deslocados: list[str] = field(default_factory=list)
    mp_repetidas_pela_lei: list[str] = field(default_factory=list)
    em_blocos_de_alteracao: list[str] = field(default_factory=list)
    # Só no adaptador do Planalto (etapa 2b): rótulo repetido (vale a última ocorrência) e
    # linhas da página que não são dispositivo, por categoria.
    rotulos_repetidos: list[str] = field(default_factory=list)
    linhas_fora_de_dispositivo: dict[str, int] = field(default_factory=dict)
    vigentes_sem_texto: list[str] = field(default_factory=list)
    rotulos_corrigidos: list[str] = field(default_factory=list)
    # Anotação com ano digitado errado, corrigida pela tabela `planalto_html.CORRECOES_DE_ANOTACAO`.
    anotacoes_corrigidas: list[str] = field(default_factory=list)
    artigos_ausentes: list[int] = field(default_factory=list)
    # Dispositivos que faltam na sequência dos irmãos (inciso, parágrafo, alínea, item).
    lacunas_de_sequencia: list[str] = field(default_factory=list)
    # Rótulo sem ID na RN-303 (ex.: sufixo duplo "359-M-A"): fica fora com os filhos.
    rotulos_fora_da_rn303: list[str] = field(default_factory=list)
    # Dispositivos seguidos de tabela (ver `planalto_html.SEM_ROTULO`): a tabela fica fora.
    tabelas_fora: list[str] = field(default_factory=list)
    # RN-106: "Parágrafo único" logo antes do "§ 1º" que o renumerou; fica só o § 1º.
    paragrafos_unicos_renumerados: list[str] = field(default_factory=list)
    # RN-105 v1.7: dispositivos postos pela fonte numa hierarquia fora da RN-303 (ex.: incisos
    # dentro de uma alínea), guardados no nível mais próximo: ID na base → posição na fonte.
    estrutura_fora_do_padrao: dict[str, str] = field(default_factory=dict)
    # Informativo, não é lacuna: dispositivos cuja anotação de restauração leva à redação
    # original (RN-107: campos vazios). Ver `planalto_html.RESTAURACOES`.
    redacao_original_restaurada: int = 0
    erros: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ResultadoConversao:
    metadados: MetadadosFonte
    dispositivos: list[Dispositivo]
    relatorio: RelatorioIngestao
    blocos: list[BlocoAlteracao] = field(default_factory=list)


# --- Metadados (RN-103) ---------------------------------------------------------------------


def _ultimo_segmento(tipo: Any) -> str:
    id_tipo = tipo.get("@id", "") if isinstance(tipo, Mapping) else str(tipo or "")
    return str(id_tipo).rsplit(":", 1)[-1]


def extrair_metadados(bruto: Json) -> MetadadosFonte:
    """RN-103: URN, tipo, número e data vêm da fonte, nunca do catálogo.

    A fonte marca `legislationLegalForce = NotInForce` no topo dos diplomas revogados e omite o
    campo nos vigentes; a conferência de `revogado` depende dessa convenção.
    """
    urn = str(bruto["legislationIdentifier"])
    tipo = TIPOS_NORMA.get(_ultimo_segmento(bruto.get("legislationType")))
    m = re.search(r";(\d+)$", urn.split("@")[0].split("!")[0])
    numero = int(m.group(1)) if m and tipo is not TipoDiploma.CONSTITUICAO else None
    return MetadadosFonte(
        urn=urn,
        tipo=tipo,
        numero=numero,
        data=date.fromisoformat(str(bruto["legislationDate"])),
        revogado=bruto.get("legislationLegalForce") == "NotInForce",
        nome=str(bruto.get("headline") or bruto.get("name") or ""),
    )


def conferir_metadados(meta: MetadadosFonte, entrada: EntradaCatalogo) -> None:
    """RN-103: tipo, número, data e situação devem bater com o catálogo (RN-101/RN-102)."""
    diferencas = [
        f"{campo}: catálogo={esperado!r}, fonte={obtido!r}"
        for campo, esperado, obtido in (
            ("tipo", entrada.tipo, meta.tipo),
            ("numero", entrada.numero, meta.numero),
            ("data", entrada.data, meta.data),
            ("revogado", entrada.revogado, meta.revogado),
        )
        if esperado != obtido
    ]
    if diferencas:
        raise MetadadosDivergentes(f"{entrada.id}: " + "; ".join(diferencas))


# --- Versões ------------------------------------------------------------------------------


def _lista(x: Any) -> list[Any]:
    return x if isinstance(x, list) else ([] if x is None else [x])


def _tokens(versao: Json) -> set[str]:
    return {t.strip() for t in str(versao.get("legislationType", "")).split(",")}


def _id_fonte(no: Json) -> str:
    return str(no.get("legislationIdentifier", "")).split("!")[-1]


@dataclass(frozen=True, slots=True)
class _Versoes:
    """Versões legislativas de um nó e o índice da efetiva (RN-106, RN-108)."""

    legislativas: list[Json]
    indice: int

    @property
    def efetiva(self) -> Json:
        return self.legislativas[self.indice]


def _versoes(no: Json) -> _Versoes:
    """Ignora versões por decisão judicial (RN-106) e escolhe a vigente.

    Se a vigente na fonte for judicial, vale a última legislativa. Qualquer outra situação
    (nenhuma legislativa, mais de uma vigente, nenhuma vigente sem decisão judicial) é recusada.
    """
    todas = _lista(no.get("workExample"))
    desconhecidos = sorted({t for v in todas for t in _tokens(v)} - TIPOS_CONHECIDOS)
    if desconhecidos:
        raise _Recusa(f"tipo de versão desconhecido: {desconhecidos}")
    legislativas = [v for v in todas if JUDICIAL not in _tokens(v)]
    if not legislativas:
        raise _Recusa("só há versões por decisão judicial")
    vigentes = [
        i for i, v in enumerate(legislativas) if v.get("legislationLegalForce") != "NotInForce"
    ]
    if len(vigentes) > 1:
        raise _Recusa("mais de uma versão vigente na fonte")
    if vigentes:
        return _Versoes(legislativas, vigentes[0])
    if len(legislativas) == len(todas):
        raise _Recusa("nenhuma versão vigente na fonte")
    return _Versoes(legislativas, len(legislativas) - 1)


def _norma(versao: Json) -> str | None:
    """Norma que produziu a versão: nome dado pela fonte ou, sem nome, a URN que ela traz."""
    consolida = versao.get("legislationConsolidates")
    if not isinstance(consolida, Mapping):
        return None
    if consolida.get("name"):
        return str(consolida["name"]).strip()
    m = _URN.search(str(consolida.get("@id", "")))
    return m.group(1) if m else None


def _de_medida_provisoria(versao: Json) -> bool:
    """Versão produzida por medida provisória (pelo nome ou pela URN da norma)."""
    consolida = versao.get("legislationConsolidates")
    if not isinstance(consolida, Mapping):
        return False
    return str(consolida.get("name", "")).startswith("Medida Provisória") or (
        ":medida.provisoria:" in str(consolida.get("@id", ""))
    )


def _data_norma(versao: Json) -> date | None:
    """RN-107: data da norma alteradora, tirada da URN ou do nome que a fonte traz."""
    consolida = versao.get("legislationConsolidates")
    if not isinstance(consolida, Mapping):
        return None
    m = _DATA_URN.search(str(consolida.get("@id", "")))
    if m:
        return date.fromisoformat(m.group(1))
    m = _DATA_NOME.search(str(consolida.get("name", "")))
    if m:
        return date(int(m.group(3)), int(m.group(2)), int(m.group(1)))
    return None


@dataclass(frozen=True, slots=True)
class _Alteracao:
    norma: str | None
    data: date | None
    encontrada: bool  # houve redação dada/inclusão, mesmo sem norma ou data na fonte


_SEM_ALTERACAO = _Alteracao(None, None, encontrada=False)


def _alteracao(v: _Versoes, data_diploma: date) -> _Alteracao:
    """RN-107: norma que deu a redação vigente e a data dela.

    Só vale para dispositivo vigente. Anda para trás a partir da versão efetiva. Renumeração,
    veto de alteração, supressão de aplicabilidade e deslocamento não dão redação e são pulados;
    retificação vale pela norma retificada e veto rejeitado pela lei vetada (v1.3). Redação
    restaurada vale pela norma que deu a redação restaurada: a versão anterior às versões de MP
    que a restauração desfaz, que precisa ter o mesmo texto; se for a original, fica vazia.
    Qualquer outro caso é recusado.
    """
    if _status(v.efetiva).status is not StatusDispositivo.VIGENTE:
        return _SEM_ALTERACAO
    i = v.indice
    while i >= 0:
        versao = v.legislativas[i]
        tokens = _tokens(versao)
        if RESTAURACAO in tokens:
            # Desfaz as versões de MP imediatamente anteriores; vale a versão de antes delas.
            j = i
            while j > 0 and _de_medida_provisoria(v.legislativas[j - 1]):
                j -= 1
            if j == i or j == 0 or v.legislativas[j - 1].get("text") != versao.get("text"):
                raise _Recusa("redação restaurada sem MP desfeita ou sem a redação anterior")
            i = j - 1
            continue
        if RETIFICACAO in tokens:
            return _norma_citada(versao, _RETIFICADA, "norma retificada", data_diploma)
        if VETO_REJEITADO in tokens:
            return _norma_citada(versao, _VETADA, "lei vetada", data_diploma)
        if tokens & ALTERACOES:
            norma = _norma(versao)
            return _Alteracao(norma, _data_norma(versao) if norma else None, encontrada=True)
        if ORIGINAL in tokens:
            return _SEM_ALTERACAO
        if not tokens <= SEM_REDACAO:
            raise _Recusa(f"versão {sorted(tokens)} no histórico da redação vigente")
        i -= 1
    return _SEM_ALTERACAO


def _norma_citada(
    versao: Json, padrao: re.Pattern[str], o_que: str, data_diploma: date
) -> _Alteracao:
    """RN-107 v1.3: a norma vem do nome da versão (ex.: "Retificação à <norma> de dd/mm/aaaa").

    Se a norma for o próprio diploma (mesma data), a RN-107 não define o resultado: recusa.
    """
    nome = str((versao.get("legislationConsolidates") or {}).get("name") or "")
    m = padrao.search(nome)
    if not m:
        raise _Recusa(f"{o_que} não identificada na fonte ({nome!r})")
    norma = m.group(1).strip()
    d = _DATA_NOME.search(norma)
    assert d  # garantido pelo padrão
    data = date(int(d.group(3)), int(d.group(2)), int(d.group(1)))
    if data == data_diploma:
        raise _Recusa(f"{o_que} é o próprio diploma ({norma!r}): caso não definido na RN-107")
    return _Alteracao(norma, data, True)


def _mais_recente(alteracoes: list[_Alteracao]) -> _Alteracao:
    """RN-107: havendo mais de uma, vale a mais recente; se não dá para saber, recusa."""
    com_norma = {a.norma: a for a in alteracoes if a.norma}
    sem_norma = [a for a in alteracoes if a.encontrada and not a.norma]
    if sem_norma and len(com_norma) + len(sem_norma) > 1:
        raise _Recusa("alteração sem norma junto de outra: não dá para saber a mais recente")
    if len(com_norma) > 1:
        if any(a.data is None for a in com_norma.values()):
            raise _Recusa("alterações sem data: não dá para saber a mais recente (RN-107)")
        return max(com_norma.values(), key=lambda a: a.data or date.min)
    if com_norma:
        return next(iter(com_norma.values()))
    encontradas = [a for a in alteracoes if a.encontrada]
    return encontradas[0] if encontradas else _SEM_ALTERACAO


@dataclass(frozen=True, slots=True)
class _Status:
    status: StatusDispositivo
    revogado_por: str | None = None
    supressao: bool = False


def _status(versao: Json) -> _Status:
    """RN-106: status pela versão efetiva e pelas marcações do texto oficial."""
    tokens = _tokens(versao)
    texto = str(versao.get("text") or "").strip()
    if REVOGACAO in tokens or MARCA_REVOGADO.match(texto):
        return _Status(StatusDispositivo.REVOGADO, _norma(versao))
    if SUPRESSAO in tokens or MARCA_SUPRIMIDO.match(texto):
        return _Status(StatusDispositivo.REVOGADO, _norma(versao), supressao=True)
    if VETO_DE_INCLUSAO in tokens or MARCA_VETADO.match(texto):
        return _Status(StatusDispositivo.VETADO)
    return _Status(StatusDispositivo.VIGENTE)


def _status_do_artigo(do_artigo: _Status, do_caput: _Status) -> tuple[_Status, bool]:
    """RN-106 com caput ≡ artigo: vale sempre o status do caput vigente.

    Decisão de 01/12/2026: quando o nó do artigo e o do caput divergem na fonte (ex.: artigo
    marcado como revogado e caput reincluído), prevalece o caput. Devolve também se houve
    divergência, para o relatório.
    """
    return do_caput, do_artigo.status is not StatusDispositivo.VIGENTE and (
        do_artigo.status is not do_caput.status
    )


# --- Texto e rótulos (RN-303) ---------------------------------------------------------------


def limpar_texto(texto: str) -> str:
    """Retira marcação embutida (ex.: <span> com remissão) e normaliza espaços."""
    sem_tags = re.sub(r"<[^>]+>", "", texto)
    return re.sub(r"\s+", " ", html.unescape(sem_tags)).strip()


def romano_para_int(romano: str) -> int | None:
    """RN-304: converte romano válido; inválido devolve None."""
    if not romano or not _ROMANO.match(romano):
        return None
    total = 0
    for atual, seguinte in zip(romano, [*romano[1:], ""], strict=True):
        valor = _VALORES_ROMANOS[atual]
        total += -valor if seguinte and _VALORES_ROMANOS[seguinte] > valor else valor
    return total


def _sufixo(letra: str | None) -> str:
    return letra.upper() if letra else ""


def segmento_do_rotulo(nivel: NivelDispositivo, rotulo: str) -> str | None:
    """RN-303 e RN-302: segmento do ID canônico a partir do rótulo da fonte."""
    r = rotulo.strip()
    if nivel is NivelDispositivo.ARTIGO:
        m = re.match(r"^Art\.?\s*(\d{1,3}(?:\.\d{3})*|\d+)\s*[ºo°]?\s*(?:-\s*([A-Z]{1,2}))?\b", r)
        return f"art{int(m.group(1).replace('.', ''))}{_sufixo(m.group(2))}" if m else None
    if nivel is NivelDispositivo.PARAGRAFO:
        if re.match(r"^Par[áa]grafo\s+[úu]nico", r, re.IGNORECASE):
            return "parunico"
        m = re.match(r"^§\s*(\d+)\s*[ºo°]?\s*(?:-\s*([A-Z]{1,2}))?", r)
        return f"par{int(m.group(1))}{_sufixo(m.group(2))}" if m else None
    if nivel is NivelDispositivo.INCISO:
        m = re.match(r"^([IVXLCDM]+)\s*(?:-\s*([A-Z]{1,2}))?\s*[–—-]?\s*$", r)
        n = romano_para_int(m.group(1)) if m else None
        return f"inc{n}{_sufixo(m.group(2))}" if m and n else None
    if nivel is NivelDispositivo.ALINEA:
        m = re.match(r"^([a-z])\s*(?:-\s*([A-Z]{1,2}))?\s*\)", r)
        return f"ali{m.group(1)}{_sufixo(m.group(2))}" if m else None
    m = re.match(r"^(\d+)\s*(?:-\s*([A-Z]{1,2}))?\s*[.)–—-]?\s*$", r)
    return f"item{int(m.group(1))}{_sufixo(m.group(2))}" if m else None


def segmento_do_id_fonte(nivel: NivelDispositivo, id_fonte: str) -> str | None:
    """Segmento equivalente lido do último trecho do identificador da fonte."""
    ultimo = id_fonte.split(",")[0].split("_")[-1]
    m = re.match(r"^(art|par|inc|ali|ite|item)(\d+)(u)?(?:-(\d+))?$", ultimo)
    if not m:
        return None
    prefixo, n, unico, acrescimo = m.groups()
    letra = chr(ord("A") + int(acrescimo) - 1) if acrescimo else ""
    if nivel is NivelDispositivo.ARTIGO and prefixo == "art":
        return f"art{n}{letra}"
    if nivel is NivelDispositivo.PARAGRAFO and prefixo == "par":
        return "parunico" if unico else f"par{n}{letra}"
    if nivel is NivelDispositivo.INCISO and prefixo == "inc":
        return f"inc{n}{letra}"
    if nivel is NivelDispositivo.ALINEA and prefixo == "ali":
        return f"ali{chr(ord('a') + int(n) - 1)}{letra}"
    if nivel is NivelDispositivo.ITEM and prefixo in {"ite", "item"}:
        return f"item{n}{letra}"
    return None


def _segmento(nivel: NivelDispositivo, id_fonte: str, v: _Versoes) -> tuple[str, str, bool]:
    """RN-303: (segmento, rótulo, rótulo ausente). O rótulo vigente manda; diferença em relação
    ao identificador da fonte só é aceita quando a fonte registra renumeração."""
    segmento_fonte = segmento_do_id_fonte(nivel, id_fonte)
    rotulo = str(v.efetiva.get("name") or "").strip()
    ausente = not rotulo
    if ausente:
        anteriores = [str(x["name"]).strip() for x in v.legislativas[: v.indice] if x.get("name")]
        rotulo = anteriores[-1] if anteriores else ""
    segmento = segmento_do_rotulo(nivel, rotulo) if rotulo else segmento_fonte
    if segmento is None:
        raise _Recusa(f"rótulo não reconhecido ({rotulo!r})")
    renumerado = any(RENUMERACAO in _tokens(x) for x in v.legislativas[: v.indice + 1])
    if segmento != segmento_fonte and (ausente or not renumerado):
        raise _Recusa(f"rótulo {rotulo!r} não corresponde ao identificador da fonte")
    return segmento, rotulo or segmento, ausente


# --- Percurso da árvore ---------------------------------------------------------------------


def _filhos(no: Json) -> list[Json]:
    return [f for f in _lista(no.get("hasPart")) if isinstance(f, Mapping)]


def _tipo_no(no: Json) -> str:
    return _ultimo_segmento(no.get("legislationType"))


def _descendentes(no: Json) -> Iterator[Json]:
    for filho in _filhos(no):
        yield filho
        yield from _descendentes(filho)


def _mp_suprimida(no: Json) -> bool:
    """Nó de MP caducada ou convertida: identificador de MP e versão efetiva de supressão."""
    if ",mpv-" not in _id_fonte(no):
        return False
    try:
        return SUPRESSAO in _tokens(_versoes(no).efetiva)
    except _Recusa:
        return False


def _deslocado(no: Json) -> bool:
    """RN-106 v1.3: posição antiga de dispositivo deslocado (versão efetiva de movimento)."""
    try:
        return SUPRESSAO_POR_DESLOCAMENTO in _tokens(_versoes(no).efetiva)
    except _Recusa:
        return False


def _chave(id_fonte: str) -> str:
    """Identificador sem os sufixos de norma (",mpv-…", ",lei-…", ",emc-…") de cada trecho."""
    return re.sub(r",[^_]*", "", id_fonte)


def _texto(versao: Json) -> str:
    return limpar_texto(str(versao.get("text") or ""))


class _Conversor:
    def __init__(self, entrada: EntradaCatalogo, raiz: Json) -> None:
        diploma_id = entrada.id
        self.diploma_id = diploma_id
        self.data_diploma = entrada.data
        self.relatorio = RelatorioIngestao(diploma_id=diploma_id)
        self.dispositivos: list[Dispositivo] = []
        self.blocos: list[BlocoAlteracao] = []
        self._ids: set[str] = set()
        self._por_chave: dict[str, list[Json]] = {}
        for no in _descendentes(raiz):
            self._por_chave.setdefault(_chave(_id_fonte(no)), []).append(no)

    def _historico(self, no: Json) -> _Versoes:
        """Versões do nó; no deslocado, precedidas das versões da posição anterior (v1.3)."""
        v = _versoes(no)
        if INCLUSAO_POR_DESLOCAMENTO not in _tokens(v.legislativas[0]):
            return v
        origens = [
            n
            for n in self._por_chave.get(_chave(_id_fonte(no)), [])
            if n is not no and _deslocado(n)
        ]
        if len(origens) != 1:
            raise _Recusa(f"deslocamento sem posição anterior única ({len(origens)} candidatas)")
        vo = _versoes(origens[0])
        anteriores = vo.legislativas[: vo.indice]
        if vo.indice != len(vo.legislativas) - 1 or not anteriores:
            raise _Recusa("posição anterior do deslocamento sem histórico")
        if _texto(anteriores[-1]) != _texto(v.legislativas[0]):
            raise _Recusa("texto deslocado difere do texto na posição anterior")
        return _Versoes([*anteriores, *v.legislativas], v.indice + len(anteriores))

    def _excluir_deslocado(self, no: Json) -> None:
        """RN-106 v1.3: a posição antiga sai da base; os descendentes também têm de ter saído."""
        intrusos = [_id_fonte(d) for d in _descendentes(no) if not _deslocado(d)]
        if intrusos:
            raise _Recusa(f"posição deslocada com descendentes não deslocados: {intrusos}")
        for antigo in [no, *_descendentes(no)]:
            novos = [
                n
                for n in self._por_chave.get(_chave(_id_fonte(antigo)), [])
                if n is not antigo
                and any(
                    INCLUSAO_POR_DESLOCAMENTO in _tokens(x)
                    for x in _lista(n.get("workExample"))[:1]
                )
            ]
            if len(novos) != 1:
                raise _Recusa(
                    f"posição deslocada sem posição nova única ({_id_fonte(antigo)}: {len(novos)})"
                )
        self.relatorio.deslocados.append(_id_fonte(no))
        self.relatorio.deslocados.extend(
            _id_fonte(d) for d in _descendentes(no) if _tipo_no(d) in NIVEIS
        )

    def _mp_repetida(self, no: Json) -> bool:
        """RN-106 v1.3: nó de MP vigente repetido pela lei de conversão com o mesmo texto.

        Sem outro nó vigente na mesma posição, a MP fica (MP em vigor). Com outro nó de texto
        diferente, ou com descendentes, recusa.
        """
        outros = []
        for n in self._por_chave.get(_chave(_id_fonte(no)), []):
            if n is no or ",mpv-" in _id_fonte(n) or _tipo_no(n) != _tipo_no(no):
                continue
            try:
                vn = _versoes(n)
            except _Recusa:
                continue
            if _status(vn.efetiva).status is StatusDispositivo.VIGENTE:
                outros.append(vn)
        if not outros:
            return False
        texto_mp = _texto(_versoes(no).efetiva)
        iguais = [vn for vn in outros if _texto(vn.efetiva) == texto_mp]
        if not iguais:
            raise _Recusa("nó de MP vigente repetido por outro nó com texto diferente")
        if len(iguais) > 1:
            raise _Recusa("nó de MP vigente repetido por mais de um nó com o mesmo texto")
        if any(_tipo_no(d) in NIVEIS for d in _descendentes(no)):
            raise _Recusa("nó de MP vigente repetido pela lei, mas com descendentes")
        self.relatorio.mp_repetidas_pela_lei.append(_id_fonte(no))
        return True

    def percorrer(self, no: Json, pai_id: str | None) -> None:
        tipo = _tipo_no(no)
        if tipo == BLOCO_DE_ALTERACAO:
            try:
                self._guardar_bloco(no, pai_id)
            except _Recusa as e:
                self.relatorio.erros.append(f"{e.id_fonte or _id_fonte(no)}: {e.motivo}")
            return
        if tipo in NIVEIS:
            try:
                self._dispositivo(no, NIVEIS[tipo], pai_id)
            except _Recusa as e:
                self.relatorio.erros.append(f"{e.id_fonte or _id_fonte(no)}: {e.motivo}")
            return
        for filho in _filhos(no):
            self.percorrer(filho, pai_id)

    def _guardar_bloco(self, no: Json, pai_id: str | None) -> None:
        """RN-105 v1.4: o conteúdo é de outra norma; fica fora da base, guardado à parte."""
        if pai_id is None:
            raise _Recusa("bloco de alteração fora de dispositivo")
        textos = []
        for d in _descendentes(no):
            if _tipo_no(d) == OMISSIS:
                continue  # linha pontilhada: marca trecho não reproduzido, sem texto
            if _tipo_no(d) not in NIVEIS and _tipo_no(d) != CAPUT:
                raise _Recusa(
                    f"tipo de nó {_tipo_no(d)!r} dentro de bloco de alteração", _id_fonte(d)
                )
            try:
                texto = _texto(_versoes(d).efetiva)
            except _Recusa as e:
                raise _Recusa(e.motivo, _id_fonte(d)) from e
            if texto:
                textos.append(texto)
        if not textos:
            raise _Recusa("bloco de alteração sem texto")
        self.relatorio.em_blocos_de_alteracao.extend(
            _id_fonte(d) for d in _descendentes(no) if _tipo_no(d) in NIVEIS
        )
        self.blocos.append(BlocoAlteracao(self.diploma_id, pai_id, _id_fonte(no), " ".join(textos)))

    def _contar_judiciais(self, no: Json) -> None:
        self.relatorio.versoes_judiciais_ignoradas += sum(
            1 for v in _lista(no.get("workExample")) if JUDICIAL in _tokens(v)
        )

    def _excluir_mp(self, no: Json) -> None:
        """Exclui o nó de MP e a subárvore, desde que todo descendente também seja MP suprimida."""
        intrusos = [_id_fonte(d) for d in _descendentes(no) if not _mp_suprimida(d)]
        if intrusos:
            raise _Recusa(f"nó de MP suprimido com descendentes não suprimidos: {intrusos}")
        self.relatorio.excluidos_mp.append(_id_fonte(no))
        self.relatorio.excluidos_mp.extend(
            _id_fonte(d) for d in _descendentes(no) if _tipo_no(d) in NIVEIS
        )

    def _dispositivo(self, no: Json, nivel: NivelDispositivo, pai_id: str | None) -> None:
        id_fonte = _id_fonte(no)
        self._contar_judiciais(no)
        if _mp_suprimida(no):
            self._excluir_mp(no)
            return
        if _deslocado(no):
            self._excluir_deslocado(no)
            return
        if ",mpv-" in id_fonte and self._mp_repetida(no):
            return

        v = self._historico(no)
        filhos = _filhos(no)
        caput = next((f for f in filhos if _tipo_no(f) == CAPUT), None)
        status = _status(v.efetiva)
        conflito = False
        alteracoes = [_alteracao(v, self.data_diploma)]
        texto = str(v.efetiva.get("text") or "")
        notas = [v.efetiva.get("publisherNote")]
        if caput is not None:
            self._contar_judiciais(caput)
            try:
                vc = self._historico(caput)
                alteracoes.append(_alteracao(vc, self.data_diploma))
            except _Recusa as e:
                raise _Recusa(e.motivo, _id_fonte(caput)) from e
            status, conflito = _status_do_artigo(status, _status(vc.efetiva))
            texto = str(vc.efetiva.get("text") or "")
            notas.append(vc.efetiva.get("publisherNote"))
            if conflito:
                # RN-106 v1.2: no conflito, valem o texto, a norma e as anotações do caput.
                alteracoes, notas = alteracoes[1:], notas[1:]

        segmento, rotulo, ausente = _segmento(nivel, id_fonte, v)
        if ausente:
            self.relatorio.rotulos_ausentes.append(id_fonte)
        id_canonico = f"{pai_id}.{segmento}" if pai_id else f"{self.diploma_id}:{segmento}"
        if id_canonico in self._ids:
            raise _Recusa(f"ID canônico repetido ({id_canonico})")

        vigente = status.status is StatusDispositivo.VIGENTE
        alteracao = _mais_recente(alteracoes) if vigente else _SEM_ALTERACAO
        if status.supressao:
            self.relatorio.supressoes_fora_de_mp.append(id_fonte)
        if conflito:
            self.relatorio.conflitos_artigo_caput.append(id_canonico)
        if alteracao.encontrada and alteracao.data is None:
            self.relatorio.sem_data_alteracao.append(id_canonico)

        self._ids.add(id_canonico)
        self.dispositivos.append(
            Dispositivo(
                id=id_canonico,
                diploma_id=self.diploma_id,
                pai_id=pai_id,
                ordem=len(self.dispositivos) + 1,
                rotulo=rotulo,
                texto=limpar_texto(texto),
                status=status.status,
                revogado_por=status.revogado_por,
                alterado_por=alteracao.norma,
                data_ultima_alteracao=alteracao.data,
                nivel=nivel,
                id_fonte=id_fonte,
                anotacoes=tuple(dict.fromkeys(limpar_texto(str(n)) for n in notas if n)),
            )
        )
        netos = _filhos(caput) if caput is not None else []
        for filho in [*netos, *(f for f in filhos if f is not caput)]:
            self.percorrer(filho, id_canonico)

    def fechar(self) -> RelatorioIngestao:
        r = self.relatorio
        r.total_dispositivos = len(self.dispositivos)
        r.por_nivel = dict(sorted(Counter(d.nivel.value for d in self.dispositivos).items()))
        r.por_status = dict(sorted(Counter(d.status.value for d in self.dispositivos).items()))
        vigentes = [d.id for d in self.dispositivos if d.status is StatusDispositivo.VIGENTE]
        r.revogados_com_filhos_vigentes = [
            d.id
            for d in self.dispositivos
            if d.status is not StatusDispositivo.VIGENTE
            and any(i.startswith(d.id + ".") for i in vigentes)
        ]
        return r


def converter_arvore(bruto: Json, entrada: EntradaCatalogo) -> ResultadoConversao:
    """Converte a árvore da fonte em dispositivos da base (RN-105 a RN-108, RN-303)."""
    conversor = _Conversor(entrada, bruto)
    articulados = [n for n in _descendentes(bruto) if _tipo_no(n) == ARTICULADO]
    if len(articulados) > 1:
        # Ex.: ADCT como segundo articulado da CF (fora de escopo, seção 13).
        conversor.relatorio.erros.append(
            f"{_id_fonte(bruto)}: {len(articulados)} articulados na fonte; só um é previsto"
        )
    for no in _filhos(bruto):
        conversor.percorrer(no, None)
    return ResultadoConversao(
        extrair_metadados(bruto), conversor.dispositivos, conversor.fechar(), conversor.blocos
    )
