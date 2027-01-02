## 10. Privacidade e operação

**RN-701 — Nada de texto do usuário guardado.** Textos enviados e respostas geradas NÃO DEVEM ser persistidos, nem em log. Os logs guardam só métricas, IDs de dispositivos, estados e tipos de erro.

**RN-702 — Aviso de privacidade.** Junto à entrada, a interface mostra: "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM {provedor}."

**RN-703 — Reportes.** Quando o usuário aceita ou reporta uma correção, o sistema guarda só `dispositivo_id`, estado, tipos de erro, ação e data, sem nenhum texto.

**RN-704 — Limites da demo.** Cada IP pode fazer até `LIMITE_REQUISICOES_POR_IP_DIA` requisições por dia, e cada entrada tem até `LIMITE_CARACTERES_ENTRADA` caracteres.

**RN-705 — Sem login.** O histórico fica só no navegador, e o usuário pode apagá-lo.

**RN-706 — Teto de custo.** Ao atingir `TETO_CUSTO_MENSAL_USD`, o modo Perguntar é desligado com uma mensagem, e o modo Verificar texto continua apenas com extração por regras.
