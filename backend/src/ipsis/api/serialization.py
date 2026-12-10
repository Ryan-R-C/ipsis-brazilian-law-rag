"""Validation results → API schemas (RN-601, RN-602, RN-607).

A `VerificationSerializer` lives for one response: the detail of each provision (official text
and its children) is built once, however many citations point to it or list it as a candidate.
"""

from ipsis.api import esquemas as e
from ipsis.api.textos import ROTULOS_DE_ESTADO
from ipsis.citations.writing import write_id
from ipsis.domain import ErrorType, ValidationResult
from ipsis.validator.corrections import TextoVerificado, count_by_state
from ipsis.validator.explanations import NOMES_DE_AVISO, NOMES_DE_ERRO
from ipsis.validator.index import IndiceBase

MAX_DETAIL_LINES = 300  # RN-602: official text in the detail (long articles are cut)


class VerificationSerializer:
    def __init__(self, index: IndiceBase) -> None:
        self.index = index
        self._details: dict[str, e.DispositivoDetalhe | None] = {}

    def response(self, verified: TextoVerificado) -> e.RespostaVerificar:
        """RN-607: the summary counts the states of the citations shown."""
        return e.RespostaVerificar(
            data_base=self.index.data_base,
            resumo=count_by_state(verified.resultados),
            citacoes=[self.citation(r) for r in verified.resultados],
            texto_corrigido=verified.texto_corrigido,
        )

    def citation(self, result: ValidationResult) -> e.CitacaoSaida:
        c = result.citation
        return e.CitacaoSaida(
            inicio=c.start,
            fim=c.end,
            trecho=c.span,
            metodo_extracao=c.extraction_method,
            estado=result.state,
            rotulo=ROTULOS_DE_ESTADO[result.state],
            erros=[e.Nomeado(codigo=t, nome=NOMES_DE_ERRO[t]) for t in result.errors],
            avisos=[e.Nomeado(codigo=a, nome=NOMES_DE_AVISO[a]) for a in result.warnings],
            explicacao=result.explanation,
            dispositivo=self.detail(result.provision_id) if result.provision_id else None,
            correcao=self._correction(result),
            candidatos=[x for x in map(self.detail, result.candidates) if x is not None],
        )

    def detail(self, provision_id: str) -> e.DispositivoDetalhe | None:
        """RN-602: the provision's official text, built once per response."""
        if provision_id not in self._details:
            self._details[provision_id] = self._build_detail(provision_id)
        return self._details[provision_id]

    @staticmethod
    def _correction(result: ValidationResult) -> e.CorrecaoSaida | None:
        """RN-502: the span to replace; in T5, only the quoted text."""
        if result.correction is None:
            return None
        c = result.citation
        start, end = c.start, c.end
        if result.correction.reason is ErrorType.T5:
            assert c.quoted_text_start is not None and c.quoted_text_end is not None
            start, end = c.quoted_text_start, c.quoted_text_end
        return e.CorrecaoSaida(
            original=result.correction.original,
            novo=result.correction.new,
            motivo=result.correction.reason,
            dispositivo_id=result.correction.provision_id,
            inicio=start,
            fim=end,
        )

    def _build_detail(self, provision_id: str) -> e.DispositivoDetalhe | None:
        provision = self.index.dispositivos.get(provision_id)
        if provision is None:
            return None
        statute = self.index.diplomas[provision.statute_id]
        lines: list[e.Linha] = []
        stack = [(provision_id, 0)]
        total = 0
        while stack:
            current, level = stack.pop()
            total += 1
            if len(lines) < MAX_DETAIL_LINES:
                x = self.index.dispositivos[current]
                lines.append(e.Linha(id=current, rotulo=x.label, texto=x.text, nivel=level))
            stack.extend((f, level + 1) for f in reversed(self.index.filhos.get(current, [])))
        return e.DispositivoDetalhe(
            id=provision_id,
            escrito=write_id(provision_id),
            diploma=statute.name,
            status=provision.status,
            url_fonte=statute.url,
            linhas=lines,
            linhas_omitidas=total - len(lines),
        )
