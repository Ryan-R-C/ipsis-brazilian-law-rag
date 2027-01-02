## 8. Correção e regeneração

**RN-501 — Origem única de CORRIGIDA.** Só os passos da RN-402 marcados como CORRIGIDA podem produzir esse estado.

**RN-502 — O original é preservado.** Toda correção guarda `original`, `novo`, `motivo` e `dispositivo_id`, e a interface mostra o original riscado.

**RN-503 — Na dúvida, DIVERGENTE.** Qualquer exceção, empate ou dado faltante durante a validação de uma citação resulta em DIVERGENTE, nunca em CORRIGIDA ou CONFERIDA.

**RN-504 — Regeneração (só no modo Perguntar).** Se a resposta tiver ao menos uma citação DIVERGENTE, o sistema regenera até `MAX_REGENERACOES` vez(es). O LLM recebe a lista de citações divergentes, com explicações e os textos oficiais recuperados, e a nova resposta é validada. Fica a versão com menos citações DIVERGENTE; em caso de empate, a regenerada.

**RN-505 — Modo Verificar texto.** Nesse modo não há regeneração, e o texto do usuário só muda nas correções marcadas.

**RN-506 — Aviso quando o número muda.** Em uma correção T3 ou T4, a explicação DEVE dizer que o dispositivo foi identificado pelo texto citado e que o argumento precisa ser conferido.
