# Memória — Etapa 6: API e aba Verificar texto

Data: 02/12/2026. RN vigentes: v1.5 (sem mudança nesta etapa).

## Resultado

- **Extração (`citacoes/extracao.py`):**
  - **Lista mista:** em "arts. 5º, § 2º e 6º da CF", números soltos depois de "arts." no plural (com um só artigo lido e um desdobramento) viram mais artigos da lista, desde que o diploma venha logo depois. O número aceita milhar e sufixo ("1.015", "6º-A"); um número de quatro dígitos sem ponto é ano e fica fora.
  - Os itens nascem num grupo próprio, para nenhum virar citação simples e levar aspas.
  - A `Citacao` ganhou `inicio_texto_citado` e `fim_texto_citado`, preenchidos pela regra e pelo LLM. O modelo da RN é "contrato mínimo", então acrescentar campos não muda regra.
- **`validador/aplicacao.py`:**
  - `aplicar_correcoes` troca só o intervalo de cada correção: o trecho no T3, T4 e T7; o miolo das aspas no T5.
  - Uma correção com o original fora do lugar, sobreposta a outra ou T5 sem posição vira DIVERGENTE, com o template CORRECAO_NAO_APLICAVEL.
  - `Validador.verificar_texto` devolve `TextoVerificado(resultados, texto_corrigido)`.
- **`ipsis.api`:**
  - `main.py`: `criar_app(Contexto)` e `criar_app_padrao()`, que é a fábrica do uvicorn.
  - `esquemas.py`, `textos.py` (RN-601, RN-604, RN-702 e as mensagens), `limites.py` (RN-704), `reportes.py` (RN-703) e `ambiente.py` (as variáveis `IPSIS_*` que não são da seção 12).
  - O detalhe de cada dispositivo traz o próprio texto e o dos descendentes, com no máximo 300 linhas.
- **`frontend/` (React 18, Vite 5, TypeScript, vitest):**
  - Abas Perguntar (desativada) e Verificar texto, com a data da base no cabeçalho.
  - Marcas no texto com cor, ícone e rótulo. Na correção, o original aparece riscado e o novo ao lado.
  - Resumo por estado, avisos fixos, detalhe ao clicar ou passar o mouse, botões para aceitar ou reportar a correção e cópia do texto corrigido.
  - A API serve o `frontend/dist` em `/` quando ele existe.
- **CI:** novo job `frontend`, com typecheck, testes e build.
- **Avaliação:** 440/440, 75 correções e 0 indevidas. Não mudou com a etapa.

## Decisões do usuário

1. **RN-702:** o provedor vem de `IPSIS_LLM_PROVEDOR`, e a API não sobe sem ele.
2. **Lista mista:** a extração entra nesta etapa. Num caso ambíguo como "arts. 5º, § 2º e 3º da CF", o plural decide e o número vira artigo, sem mudar as RN. Não gera CORRIGIDA, porque item de lista não leva texto citado.
3. **RN-703:** os reportes entram nesta etapa e ficam num SQLite local (`dados/reportes.sqlite`, fora do git).

## Regras de implementação (fora das RN)

- **RN-704:**
  - Só `POST /api/verificar` conta no limite de verificações.
  - Os reportes têm um contador próprio: 10 vezes o limite de verificações, por IP e por dia.
  - O dia segue o fuso de Brasília.
  - O `X-Forwarded-For` só vale com `IPSIS_CONFIAR_PROXY` ligado, e conta o último endereço da lista.
  - Endereços IPv6 contam por /64.
  - O corpo é limitado a 12 bytes por caractere permitido, contando os bytes recebidos (vale sem Content-Length).
- **RN-701:**
  - `_ErroSemTexto` captura as exceções antes do Starlette, que as relançaria para o uvicorn com traceback e mensagem. O log guarda só o tipo.
  - O 422 não repete a entrada.
  - Rode o uvicorn com `--no-access-log`, porque o log de acesso grava o IP.
- **Posições:** a API usa code points (Python). O frontend converte para UTF-16 (`paraUtf16`) antes de marcar o texto, e conta os caracteres em code points.
- **Marcas:** são `span role="button"`, porque um `<button>` vira bloco e quebra o parágrafo.
  - Itens que dividem o trecho ficam numa só marca, mostrando o estado mais grave.
  - Uma marca sobreposta a outra fica de fora do texto, mas continua na lista de citações.
  - A troca só aparece na marca cujo intervalo é o da correção.

## Ajustes da revisão (`revisor-rn`)

Cada ajuste tem teste, e cada teste falha com a mutação correspondente:

- lista mista com diploma antes, que recebia aspas e era corrigida;
- traceback com texto no log do servidor;
- posições com emoji;
- milhar, sufixo e ano no número solto;
- corpo chunked;
- IPv6;
- limite dos reportes.

## Armadilhas

- **Testes da API:** o `TestClient(raise_server_exceptions=False)` esconde exceções que o servidor registraria. Para a RN-701, use `True`.
- **Playwright:** o pacote Python não está instalado; use o Node (`NODE_PATH=$(npm root -g) node script.js`).
- **Relatório da avaliação:** `avaliacao.rodar` sem `--sem-gravar` muda a latência no relatório. Não faça commit só por isso.

## Pendências

- **Etapa 7:**
  - histórico no navegador (RN-705);
  - teto de custo (RN-706);
  - streaming e CONFERINDO no Perguntar (RN-606);
  - extração por LLM no Verificar texto, hoje só por regras.
- **RN-704 com mais de um worker:** o contador fica em memória por processo, então o limite real é o número de workers vezes o limite, e ele zera ao reiniciar.
- **Pendências que vêm de antes:** LexML para LC e DL; etapa 2b; RN-802.
