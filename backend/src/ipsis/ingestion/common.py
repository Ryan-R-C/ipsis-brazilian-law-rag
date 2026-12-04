"""Types shared by the two ingestion adapters (normas.leg.br tree and Planalto HTML).

Names stay in Portuguese until the ingestion phase of the refactoring translates them; the
fields of `RelatorioIngestao` are the keys of `dados/base/relatorio_ingestao.json`.
"""

import re
from dataclasses import dataclass, field
from datetime import date

from ipsis.domain import BlocoAlteracao, Dispositivo, TipoDiploma

_ROMANO = re.compile(r"^M{0,3}(CM|CD|D?C{0,3})(XC|XL|L?X{0,3})(IX|IV|V?I{0,3})$")
_VALORES_ROMANOS = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}


class MetadadosDivergentes(ValueError):
    """RN-103: metadados da fonte não conferem com o catálogo; a ingestão é interrompida."""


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
    # Anotação com ano digitado errado, corrigida pela tabela
    # `planalto_html.tables.CORRECOES_DE_ANOTACAO`.
    anotacoes_corrigidas: list[str] = field(default_factory=list)
    artigos_ausentes: list[int] = field(default_factory=list)
    # Dispositivos que faltam na sequência dos irmãos (inciso, parágrafo, alínea, item).
    lacunas_de_sequencia: list[str] = field(default_factory=list)
    # Rótulo sem ID na RN-303 (ex.: sufixo duplo "359-M-A"): fica fora com os filhos.
    rotulos_fora_da_rn303: list[str] = field(default_factory=list)
    # Dispositivos seguidos de tabela (ver `planalto_html.tables.SEM_ROTULO`): a tabela fica fora.
    tabelas_fora: list[str] = field(default_factory=list)
    # RN-106: "Parágrafo único" logo antes do "§ 1º" que o renumerou; fica só o § 1º.
    paragrafos_unicos_renumerados: list[str] = field(default_factory=list)
    # RN-105 v1.7: dispositivos postos pela fonte numa hierarquia fora da RN-303 (ex.: incisos
    # dentro de uma alínea), guardados no nível mais próximo: ID na base → posição na fonte.
    estrutura_fora_do_padrao: dict[str, str] = field(default_factory=dict)
    # Informativo, não é lacuna: dispositivos cuja anotação de restauração leva à redação
    # original (RN-107: campos vazios). Ver `planalto_html.tables.RESTAURACOES`.
    redacao_original_restaurada: int = 0
    erros: list[str] = field(default_factory=list)


@dataclass(frozen=True, slots=True)
class ResultadoConversao:
    metadados: MetadadosFonte
    dispositivos: list[Dispositivo]
    relatorio: RelatorioIngestao
    blocos: list[BlocoAlteracao] = field(default_factory=list)


def romano_para_int(romano: str) -> int | None:
    """RN-304: converte romano válido; inválido devolve None."""
    if not romano or not _ROMANO.match(romano):
        return None
    total = 0
    for atual, seguinte in zip(romano, [*romano[1:], ""], strict=True):
        valor = _VALORES_ROMANOS[atual]
        total += -valor if seguinte and _VALORES_ROMANOS[seguinte] > valor else valor
    return total
