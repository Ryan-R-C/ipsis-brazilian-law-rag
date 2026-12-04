"""Leitura da parte "dispositivo" de uma citação (RN-202, RN-203, RN-302 a RN-305).

Lê sobre o texto dobrado (minúsculas, sem acentos, mesmas posições do original) e consulta o
original só onde a caixa importa (romano sem a palavra "inciso"). Usado pela extração, para achar
as citações, e pela normalização, para ler o `dispositivo_escrito`.
"""

import itertools
import re
from collections.abc import Callable
from dataclasses import dataclass, field
from enum import IntEnum

from ipsis.citations.numeros import de_romano, numero_legal, para_romano


class Nivel(IntEnum):
    """Profundidade de cada nível (RN-303). O caput ocupa o lugar do parágrafo."""

    ARTIGO = 0
    PARAGRAFO = 1
    CAPUT = 2  # mesmo lugar do parágrafo; não coexiste com ele
    INCISO = 3
    ALINEA = 4
    ITEM = 5


_PROFUNDIDADE = {
    Nivel.ARTIGO: 0,
    Nivel.PARAGRAFO: 1,
    Nivel.CAPUT: 1,
    Nivel.INCISO: 2,
    Nivel.ALINEA: 3,
    Nivel.ITEM: 4,
}


@dataclass(frozen=True, slots=True)
class Valor:
    """Um número (ou letra) escrito de um nível."""

    bruto: str
    numero: int | None = None  # arábico
    romano: str | None = None  # letras romanas, como escritas (podem ser inválidas, RN-304)
    letra: str | None = None  # alínea
    sufixo: str = ""  # artigo/parágrafo/inciso acrescido ("-A"; encadeado: "M-A"), RN-302
    unico: bool = False  # parágrafo único


@dataclass(slots=True)
class Unidade:
    """Um nível escrito, com um ou mais valores (lista) ou duas pontas (intervalo)."""

    nivel: Nivel
    valores: list[Valor]
    inicio: int
    fim: int
    intervalo: bool = False


@dataclass(slots=True)
class Cadeia:
    """Dispositivo(s) escrito(s): unidades de níveis distintos, com um artigo."""

    unidades: list[Unidade]
    inicio: int
    fim: int

    @property
    def multipla(self) -> bool:
        return any(len(u.valores) > 1 or u.intervalo for u in self.unidades)

    def caminhos(self, max_intervalo: int) -> list[list[tuple[Nivel, Valor]]]:
        """RN-203: um caminho por dispositivo (produto das listas e intervalos expandidos)."""
        ordenadas = sorted(self.unidades, key=lambda u: _PROFUNDIDADE[u.nivel])
        opcoes = [[(u.nivel, v) for v in _expandir(u, max_intervalo)] for u in ordenadas]
        return [list(c) for c in itertools.product(*opcoes)]


# --- Expressões sobre o texto dobrado ---------------------------------------------------------

_NUM = r"(?P<num>\d{1,3}(?:\.\d{3})+(?!\d)|\d+)(?P<ord>\s?[º°ª]|o(?![a-z0-9]))?"
# RN-302 v1.6: o sufixo encadeado ("-M-A") é lido inteiro, para não ser cortado.
_SUF = r"(?:[-–](?P<suf>[a-z](?:[-–][a-z])*)(?![a-z0-9]))?"
# Resto de um sufixo encadeado que o `_SUF` não alcança, lido no texto original (RN-302 v1.6):
# "-AB", "-1", "–A", ou com espaço ("-M - A") quando a parte seguinte é maiúscula ou número.
_RESTO_DE_SUFIXO = re.compile(r"(?:[-–][A-Za-z0-9]+|\s?[-–]\s?(?:[A-Z]+|\d+)(?![^\W\d_]))+")


def fim_do_sufixo(m: re.Match[str], original: str, limite: int) -> int:
    """RN-302 v1.6: onde termina o valor, contando o resto de um sufixo encadeado."""
    if not m.groupdict().get("suf"):
        return m.end()
    r = _RESTO_DE_SUFIXO.match(original, m.end(), limite)
    return r.end() if r else m.end()


def sufixo_lido(m: re.Match[str], original: str, fim: int) -> str:
    """Sufixo como na RN-303 ("A"); encadeado, com hífen ("M-A")."""
    if not m.groupdict().get("suf"):
        return ""
    bruto = original[m.start("suf") : fim]
    return re.sub(r"\s+", "", bruto).replace("–", "-").upper()


_ROM = r"(?P<rom>[ivxlcdm]+)(?![a-z0-9])"
_VAL_ARTIGO = re.compile(_NUM + _SUF)
_VAL_PARAGRAFO = re.compile(rf"(?:{_NUM}|{_ROM}){_SUF}")
_VAL_INCISO = re.compile(rf"(?:{_ROM}|{_NUM}){_SUF}")
_VAL_ALINEA = re.compile(r"[\"“'‘]?(?P<letra>[a-z])[\"”'’]?(?![a-z0-9])")
_VAL_ITEM = re.compile(r"(?P<num>\d+)(?![\d.])")

_ART = r"(?P<pl>arts\.?|artigos)(?![a-z])\s*|(?:art\.?|artigo)(?![a-z])\s*"
_PAR = r"(?P<pl>§§|paragrafos(?![a-z]))\s*|(?:§|paragrafo(?![a-z])|par\.)\s*"
_INC = r"(?P<pl>incisos|incs\.)(?![a-z])\s*|(?:inciso(?![a-z])|inc\.)\s*"
_ALI = r"(?P<pl>alineas)(?![a-z])\s*|(?:alinea(?![a-z])|al\.)\s*"
_ITEM = r"(?P<pl>itens)(?![a-z])\s*|item(?![a-z])\s*"
_ROTULOS: tuple[tuple[Nivel, re.Pattern[str]], ...] = (
    (Nivel.ARTIGO, re.compile(_ART)),
    (Nivel.PARAGRAFO, re.compile(_PAR)),
    (Nivel.INCISO, re.compile(_INC)),
    (Nivel.ALINEA, re.compile(_ALI)),
    (Nivel.ITEM, re.compile(_ITEM)),
)
_UNICO = re.compile(r"(?:paragrafo|par\.|§)\s*unico(?![a-z])")
_CAPUT = re.compile(r"caput(?![a-z])")
_VALOR_POR_NIVEL = {
    Nivel.ARTIGO: _VAL_ARTIGO,
    Nivel.PARAGRAFO: _VAL_PARAGRAFO,
    Nivel.INCISO: _VAL_INCISO,
    Nivel.ALINEA: _VAL_ALINEA,
    Nivel.ITEM: _VAL_ITEM,
}
_LISTA = re.compile(r"\s*,\s*(?:(?:e|ou)\s+)?|\s+(?:e|ou)\s+")
_INTERVALO = re.compile(r"\s+(?:a|ate)\s+")
_DESCE = re.compile(r"\s+d[oa]s?\s+")  # "inciso II do art. 1º"
_SEPARADOR_SUFIXO = re.compile(r"\s*,\s*|\s+")
_ROM_SOLTO = re.compile(_ROM + _SUF)
_ALINEA_SOLTA = re.compile(r"(?P<letra>[a-z])(?=\s*[,;:)]|\s*\.(?:\s|$)|\s*$)")

# Início possível de uma cadeia (o primeiro rótulo).
INICIO_DE_CADEIA = re.compile(
    r"(?<![a-z0-9])(?:arts?(?![a-z])|artigos?(?![a-z])|§|paragrafos?(?![a-z])|par\.|incisos?(?![a-z])"
    r"|incs?\.|alineas?(?![a-z])|al\.|itens(?![a-z])|item(?![a-z])|caput(?![a-z]))"
)


def _valor(m: re.Match[str], nivel: Nivel, original: str, fim: int) -> Valor:
    g = m.groupdict()
    bruto = original[m.start() : fim]
    sufixo = sufixo_lido(m, original, fim)
    if nivel is Nivel.ALINEA:
        return Valor(bruto, letra=g["letra"])
    if g.get("rom"):
        return Valor(bruto, romano=g["rom"].upper(), sufixo=sufixo)
    return Valor(bruto, numero=numero_legal(g["num"]), sufixo=sufixo)


def _expandir(u: Unidade, max_intervalo: int) -> list[Valor]:
    """RN-203: intervalo com até `max_intervalo` dispositivos vira todos; acima, só as pontas."""
    if not u.intervalo:
        return u.valores
    a, b = u.valores
    if a.sufixo or b.sufixo:
        return [a, b]
    if u.nivel is Nivel.ALINEA and a.letra and b.letra:
        ini, fim = ord(a.letra), ord(b.letra)
        fazer: Callable[[int], Valor] = lambda n: Valor(chr(n), letra=chr(n))  # noqa: E731
    elif a.romano and b.romano:
        ra, rb = de_romano(a.romano), de_romano(b.romano)
        if ra is None or rb is None:
            return [a, b]
        ini, fim = ra, rb
        fazer = lambda n: Valor(para_romano(n), romano=para_romano(n))  # noqa: E731
    elif a.numero is not None and b.numero is not None:
        ini, fim = a.numero, b.numero
        fazer = lambda n: Valor(str(n), numero=n)  # noqa: E731
    else:
        return [a, b]
    if fim <= ini or fim - ini + 1 > max_intervalo:
        return [a, b]
    return [a, *(fazer(n) for n in range(ini + 1, fim)), b]


class LeitorDeDispositivo:
    """Lê cadeias de dispositivos em `dobrado` (com `original` para a caixa), até `limite`."""

    def __init__(
        self,
        dobrado: str,
        original: str,
        e_diploma: Callable[[int, int], bool] | None = None,
    ) -> None:
        self.f = dobrado
        self.o = original
        # Diz se há menção a diploma na posição (para parar o sufixo antes dela).
        self._e_diploma = e_diploma or (lambda _p, _lim: False)

    def _unidade_rotulada(
        self, p: int, limite: int, *, artigo: bool, lista_no_singular: bool = False
    ) -> Unidade | None:
        m = _UNICO.match(self.f, p, limite)
        if m:
            return Unidade(Nivel.PARAGRAFO, [Valor(self.o[p : m.end()], unico=True)], p, m.end())
        m = _CAPUT.match(self.f, p, limite)
        if m:
            return Unidade(Nivel.CAPUT, [Valor("caput")], p, m.end())
        for nivel, rotulo in _ROTULOS:
            if nivel is Nivel.ARTIGO and not artigo:
                continue
            r = rotulo.match(self.f, p, limite)
            if r is None:
                continue
            plural = bool(r["pl"]) or (lista_no_singular and nivel is Nivel.ARTIGO)
            u = self._valores(nivel, r.end(), limite, plural=plural, inicio=p)
            if u is not None:
                return u
        return None

    def _valores(
        self, nivel: Nivel, p: int, limite: int, *, plural: bool, inicio: int, solto: bool = False
    ) -> Unidade | None:
        def ler(q: int) -> re.Match[str] | None:
            m = (_ROM_SOLTO if solto else _VALOR_POR_NIVEL[nivel]).match(self.f, q, limite)
            if m is None:
                return None
            if solto and not self.o[m.start("rom") : m.end("rom")].isupper():
                return None  # romano sem a palavra "inciso" só em maiúsculas
            rom = m.groupdict().get("rom")
            maiusculo = self.o[m.start("rom") : m.end("rom")].isupper() if rom else True
            if nivel is Nivel.PARAGRAFO and not maiusculo:
                return None
            return m

        def valor(m: re.Match[str]) -> Valor:
            return _valor(m, nivel, self.o, fim_do_sufixo(m, self.o, limite))

        def fim_de(m: re.Match[str]) -> int:
            return fim_do_sufixo(m, self.o, limite)

        m = ler(p)
        if m is None:
            return None
        valores = [valor(m)]
        fim = fim_de(m)
        if plural or solto:
            i = _INTERVALO.match(self.f, fim, limite)
            m2 = ler(i.end()) if i else None
            if m2 is not None:
                return Unidade(nivel, [valores[0], valor(m2)], inicio, fim_de(m2), intervalo=True)
            while True:
                s = _LISTA.match(self.f, fim, limite)
                m2 = ler(s.end()) if s else None
                if m2 is None or (solto and self._e_diploma(m2.start(), limite)):
                    break
                valores.append(valor(m2))
                fim = fim_de(m2)
        return Unidade(nivel, valores, inicio, fim)

    def cadeia(self, p: int, limite: int, *, lista_no_singular: bool = False) -> Cadeia | None:
        """RN-202: níveis inferiores antes do artigo ("inciso II do art. 1º"), o artigo e os
        níveis depois dele ("art. 5º, LXXVIII", "art. 927, parágrafo único")."""
        unidades: list[Unidade] = []
        while True:
            u = self._unidade_rotulada(p, limite, artigo=True, lista_no_singular=lista_no_singular)
            if u is None:
                return None
            unidades.append(u)
            p = u.fim
            if u.nivel is Nivel.ARTIGO:
                break
            d = _DESCE.match(self.f, p, limite)
            if d is None:
                return None
            p = d.end()
        fim = p
        while True:
            s = _SEPARADOR_SUFIXO.match(self.f, fim, limite)
            if s is None:
                break
            q = s.end()
            virgula = "," in s[0]
            if self._e_diploma(q, limite):
                break
            u = self._unidade_rotulada(q, limite, artigo=False)
            if u is None and virgula:
                u = self._valores(Nivel.INCISO, q, limite, plural=False, inicio=q, solto=True)
                if u is None and unidades[-1].nivel is Nivel.INCISO:
                    a = _ALINEA_SOLTA.match(self.f, q, limite)
                    if a and self.o[a.start()].islower():
                        u = Unidade(Nivel.ALINEA, [Valor(a["letra"], letra=a["letra"])], q, a.end())
            if u is None:
                break
            unidades.append(u)
            fim = u.fim
        profundidades = [_PROFUNDIDADE[u.nivel] for u in unidades]
        if len(set(profundidades)) != len(profundidades):
            return None
        return Cadeia(unidades, unidades[0].inicio, fim)


@dataclass(slots=True)
class Segmentos:
    """Caminho do ID canônico (RN-303), com a leitura alternativa da RN-305."""

    caminho: str | None
    alternativo: str | None = None
    hierarquia_impossivel: bool = False
    romano_invalido: bool = False
    partes: list[str] = field(default_factory=list)
    sufixo_encadeado: bool = False  # RN-302 v1.6: sem ID canônico


def segmentos(caminho: list[tuple[Nivel, Valor]]) -> Segmentos:
    """RN-302 a RN-305: do caminho escrito ao ID canônico, sem o diploma."""
    partes: list[str] = []
    alternativas: list[str] = []
    impossivel = False
    invalido = False
    profundo = max(_PROFUNDIDADE[n] for n, _ in caminho)
    if any("-" in v.sufixo for _, v in caminho):
        return Segmentos(None, sufixo_encadeado=True)  # RN-302 v1.6
    for nivel, v in caminho:
        if nivel is Nivel.CAPUT:
            if _PROFUNDIDADE[nivel] == profundo:  # RN-303: cpt só quando é o mais profundo
                partes.append("cpt")
                alternativas.append("cpt")
            continue
        if nivel is Nivel.ARTIGO:
            seg = alt = f"art{v.numero}{v.sufixo}"
        elif nivel is Nivel.PARAGRAFO:
            if v.unico:
                seg = alt = "parunico"
            elif v.romano is not None:  # RN-305: parágrafo com numeral romano
                n = de_romano(v.romano)
                invalido |= n is None
                impossivel = True
                seg, alt = f"par{n}{v.sufixo}", f"inc{n}{v.sufixo}"
            else:
                seg = alt = f"par{v.numero}{v.sufixo}"
        elif nivel is Nivel.INCISO:
            if v.romano is not None:
                n = de_romano(v.romano)
                invalido |= n is None  # RN-304
                seg = alt = f"inc{n}{v.sufixo}"
            else:  # RN-305: inciso com número arábico
                impossivel = True
                seg, alt = f"inc{v.numero}{v.sufixo}", f"par{v.numero}{v.sufixo}"
        elif nivel is Nivel.ALINEA:
            seg = alt = f"ali{v.letra}"
        else:
            seg = alt = f"item{v.numero}"
        partes.append(seg)
        alternativas.append(alt)
    if invalido:
        return Segmentos(None, romano_invalido=True)
    return Segmentos(
        ".".join(partes),
        ".".join(alternativas) if impossivel else None,
        hierarquia_impossivel=impossivel,
        partes=partes,
    )


def escrever(caminho: list[tuple[Nivel, Valor]]) -> str:
    """Forma descendente de um item expandido de lista ou intervalo ("inciso II do art. 5º")."""
    nomes = {
        Nivel.ARTIGO: "art. {}",
        Nivel.PARAGRAFO: "§ {}",
        Nivel.INCISO: "inciso {}",
        Nivel.ALINEA: "alínea {}",
        Nivel.ITEM: "item {}",
    }
    partes = []
    for nivel, v in sorted(caminho, key=lambda x: -_PROFUNDIDADE[x[0]]):
        if nivel is Nivel.CAPUT:
            partes.append("caput")
        elif v.unico:
            partes.append("parágrafo único")
        else:
            bruto = v.letra or v.romano or str(v.numero)
            if nivel is not Nivel.ALINEA and v.numero is not None:
                bruto = f"{v.numero}"
            partes.append(nomes[nivel].format(bruto + (f"-{v.sufixo}" if v.sufixo else "")))
    return " do ".join(partes)
