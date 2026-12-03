"""Índice da base para o validador: árvore, status na linha e busca do texto citado (RN-404).

O texto de cada diploma é concatenado em ordem da base (pré-ordem), já normalizado pela RN-404.
O texto integral de um dispositivo (o próprio seguido dos descendentes) é então um intervalo
contínuo dessa concatenação, e cada ocorrência do texto citado leva ao dispositivo mais profundo
cujo texto integral a contém.
"""

import re
from bisect import bisect_right
from dataclasses import dataclass, field
from datetime import date

from ipsis.base.repositorio import RepositorioBase, data_da_base
from ipsis.dominio import BlocoAlteracao, Diploma, Dispositivo, NivelDispositivo, StatusDispositivo
from ipsis.validador.comparacao import normalizar_peca, similaridade

_ARTIGO = re.compile(r"art(\d+)([A-Z]?)$")
_PALAVRA = re.compile(r"\w{4,}")
_PRE_SELECAO = 20


def _letra(c: str) -> bool:
    return c.isalnum() or c == "_"


@dataclass(slots=True)
class _Corpus:
    texto: str = ""
    inicios: list[int] = field(default_factory=list)  # início do texto próprio, em pré-ordem
    fins: list[int] = field(default_factory=list)  # fim do texto integral
    ids: list[str] = field(default_factory=list)
    pais: list[int] = field(default_factory=list)  # índice do pai, ou -1


class IndiceBase:
    """Visão da base em memória, montada a partir de um `RepositorioBase` (sem I/O próprio)."""

    def __init__(self, repo: RepositorioBase) -> None:
        self.diplomas: dict[str, Diploma] = {d.id: d for d in repo.listar_diplomas()}
        self.dispositivos: dict[str, Dispositivo] = {}
        self.filhos: dict[str, list[str]] = {}
        self.artigos: dict[str, list[str]] = {}
        self._corpus: dict[str, _Corpus] = {}
        self._posicao: dict[str, tuple[str, int]] = {}
        for diploma_id in sorted(self.diplomas):
            self._indexar(diploma_id, repo.listar_dispositivos(diploma_id))
        self.blocos: list[BlocoAlteracao] = repo.blocos_alteracao()
        # RN-105 v1.7: ID na base → posição na fonte (RN-402: citação fora da base e bloqueios).
        self.estrutura_fora_do_padrao: dict[str, str] = repo.estrutura_fora_do_padrao()
        # A extração ordena os níveis pela RN-303 ("alínea a, inciso I" vira `inc1.alia`), então a
        # posição na fonte é comparada pelos segmentos, sem a ordem.
        self.posicoes_na_fonte: frozenset[tuple[str, ...]] = frozenset(
            segmentos_sem_ordem(f) for f in self.estrutura_fora_do_padrao.values()
        )
        self.ancestrais_de_estrutura: frozenset[str] = frozenset(
            id_.rsplit(".", k)[0]
            for id_ in self.estrutura_fora_do_padrao
            for k in range(1, id_.count(".") + 1)
        )
        self._blocos_norm = [normalizar_peca(b.texto) for b in self.blocos]
        self.data_base: date | None = data_da_base(self.diplomas.values())
        self._integral: dict[str, str] = {}
        self._por_palavra: dict[str, list[str]] | None = None

    def _indexar(self, diploma_id: str, dispositivos: list[Dispositivo]) -> None:
        corpus = _Corpus()
        partes: list[str] = []
        pos = 0
        for d in sorted(dispositivos, key=lambda d: d.ordem):
            self.dispositivos[d.id] = d
            self.filhos.setdefault(d.id, [])
            if d.pai_id is not None:
                self.filhos.setdefault(d.pai_id, []).append(d.id)
            if d.nivel is NivelDispositivo.ARTIGO:
                self.artigos.setdefault(diploma_id, []).append(d.id)
            peca = normalizar_peca(d.texto)
            if partes:
                pos += 1  # separador
            self._posicao[d.id] = (diploma_id, len(corpus.ids))
            corpus.inicios.append(pos)
            corpus.fins.append(pos + len(peca))
            corpus.ids.append(d.id)
            corpus.pais.append(self._posicao[d.pai_id][1] if d.pai_id in self._posicao else -1)
            partes.append(peca)
            pos += len(peca)
        for k in range(len(corpus.ids) - 1, -1, -1):  # fim do integral = fim do último descendente
            p = corpus.pais[k]
            if p >= 0:
                corpus.fins[p] = max(corpus.fins[p], corpus.fins[k])
        corpus.texto = " ".join(partes)
        self._corpus[diploma_id] = corpus

    # --- Árvore e status -------------------------------------------------------------------------

    def ascendentes(self, dispositivo_id: str) -> list[str]:
        """Do pai até a raiz."""
        saida = []
        pai = self.dispositivos[dispositivo_id].pai_id
        while pai is not None:
            saida.append(pai)
            pai = self.dispositivos[pai].pai_id
        return saida

    def primeiro_nao_vigente(self, dispositivo_id: str) -> Dispositivo | None:
        """O próprio dispositivo ou o ascendente mais próximo que não está VIGENTE."""
        for i in [dispositivo_id, *self.ascendentes(dispositivo_id)]:
            if self.dispositivos[i].status is not StatusDispositivo.VIGENTE:
                return self.dispositivos[i]
        return None

    def vigente_na_linha(self, dispositivo_id: str) -> bool:
        return self.primeiro_nao_vigente(dispositivo_id) is None

    def descende_de(self, dispositivo_id: str, ascendente_id: str) -> bool:
        return ascendente_id in self.ascendentes(dispositivo_id)

    def diploma_revogado(self, dispositivo_id: str) -> bool:
        return self.diplomas[self.dispositivos[dispositivo_id].diploma_id].revogado

    # --- Texto ---------------------------------------------------------------------------------

    def texto_integral(self, dispositivo_id: str) -> str:
        """RN-404: texto próprio seguido do texto dos descendentes, na ordem da base (sem
        normalizar)."""
        if dispositivo_id not in self._integral:
            partes = [self.dispositivos[dispositivo_id].texto]
            partes += [self.texto_integral(f) for f in self.filhos.get(dispositivo_id, [])]
            self._integral[dispositivo_id] = " ".join(p for p in partes if p)
        return self._integral[dispositivo_id]

    def em_um_texto(self, dispositivo_id: str, trecho: str) -> bool:
        """O trecho está inteiro no texto próprio de um só dispositivo da subárvore."""
        pilha = [dispositivo_id]
        while pilha:
            i = pilha.pop()
            if trecho in self.dispositivos[i].texto:
                return True
            pilha.extend(self.filhos.get(i, []))
        return False

    def _mais_profundo(self, corpus: _Corpus, inicio: int, fim: int) -> str | None:
        k = bisect_right(corpus.inicios, inicio) - 1
        while k >= 0 and fim > corpus.fins[k]:
            k = corpus.pais[k]
        return corpus.ids[k] if k >= 0 else None

    def _ocorrencias(
        self, corpus: _Corpus, citado: str, ini: int = 0, fim: int | None = None
    ) -> list[str]:
        """Ocorrências em fronteira de palavra: "dez" não bate dentro de "dezoito" (RN-404)."""
        texto = corpus.texto
        limite = len(texto) if fim is None else fim
        achados: list[str] = []
        p = texto.find(citado, ini, limite)
        while p >= 0:
            q = p + len(citado)
            inteira = not (p > 0 and _letra(texto[p - 1]) and _letra(citado[0])) and not (
                q < len(texto) and _letra(texto[q]) and _letra(citado[-1])
            )
            d = self._mais_profundo(corpus, p, q) if inteira else None
            if d is not None and d not in achados:
                achados.append(d)
            p = texto.find(citado, p + 1, limite)
        return achados

    def achar(self, citado: str) -> list[str]:
        """RN-404: para cada ocorrência do texto citado (já normalizado), o dispositivo mais
        profundo cujo texto integral a contém. Sem repetição, em ordem de diploma e da base."""
        if not citado:
            return []
        saida: list[str] = []
        for diploma_id in sorted(self._corpus):
            saida += self._ocorrencias(self._corpus[diploma_id], citado)
        return saida

    def achar_em(self, dispositivo_id: str, citado: str) -> str | None:
        """RN-402, passo 5a: o dispositivo mais profundo, dentro do texto integral de
        `dispositivo_id`, onde o texto citado aparece (a primeira ocorrência), ou None."""
        if not citado:
            return None
        diploma_id, k = self._posicao[dispositivo_id]
        corpus = self._corpus[diploma_id]
        achados = self._ocorrencias(corpus, citado, corpus.inicios[k], corpus.fins[k])
        return achados[0] if achados else None

    def blocos_com(self, citado: str) -> list[BlocoAlteracao]:
        """RN-402 v1.4: blocos de alteração em que o texto citado também bate."""
        if not citado:
            return []
        return [
            b
            for b, t in zip(self.blocos, self._blocos_norm, strict=True)
            if self._ocorrencias(_Corpus(t, [0], [len(t)], ["bloco"], [-1]), citado)
        ]

    # --- Artigos -------------------------------------------------------------------------------

    def vizinhos(self, diploma_id: str, caminho: str, quantos: int = 2) -> list[str]:
        """RN-405: artigos vizinhos (`quantos` antes e depois) do artigo citado, do mais próximo
        ao mais distante, alternando antes e depois. O próprio artigo não entra."""
        m = _ARTIGO.match(caminho.split(".", 1)[0])
        artigos = self.artigos.get(diploma_id, [])
        if m is None or not artigos:
            return []
        chave = (int(m[1]), m[2])

        def chave_de(id_: str) -> tuple[int, str]:
            a = _ARTIGO.match(id_.split(":", 1)[1])
            assert a is not None
            return int(a[1]), a[2]

        chaves = [chave_de(a) for a in artigos]
        antes = [a for a, c in zip(artigos, chaves, strict=True) if c < chave][-quantos:][::-1]
        depois = [a for a, c in zip(artigos, chaves, strict=True) if c > chave][:quantos]
        saida: list[str] = []
        for i in range(quantos):
            saida += [lista[i] for lista in (antes, depois) if i < len(lista)]
        return saida

    # --- Semelhança (RN-405) -------------------------------------------------------------------

    def parecidos(self, citado: str, minimo: float) -> list[str]:
        """RN-405: dispositivos vigentes cujo texto próprio tem similaridade (seção 12) ≥ `minimo`
        com o texto citado, da maior para a menor. Pré-seleção pelas palavras em comum."""
        if self._por_palavra is None:
            self._por_palavra = {}
            for id_, d in self.dispositivos.items():
                if not self.vigente_na_linha(id_):
                    continue
                for palavra in set(_PALAVRA.findall(normalizar_peca(d.texto))):
                    self._por_palavra.setdefault(palavra, []).append(id_)
        contagem: dict[str, int] = {}
        for palavra in set(_PALAVRA.findall(citado)):
            for id_ in self._por_palavra.get(palavra, ()):
                contagem[id_] = contagem.get(id_, 0) + 1
        ordem = {id_: i for i, id_ in enumerate(self.dispositivos)}
        pre = sorted(contagem, key=lambda i: (-contagem[i], ordem[i]))[:_PRE_SELECAO]
        notas = [(similaridade(citado, self.dispositivos[i].texto).razao, i) for i in pre]
        return [i for r, i in sorted(notas, key=lambda x: (-x[0], ordem[x[1]])) if r >= minimo]


def segmentos_sem_ordem(dispositivo_id: str) -> tuple[str, ...]:
    """RN-402 v1.7: chave da posição na fonte (o artigo e os demais segmentos, em ordem fixa)."""
    artigo, *resto = dispositivo_id.split(".")
    return (artigo, *sorted(resto))
