## 10. Privacy and operation

**RN-701 — No user text stored.** Submitted texts and generated answers MUST NOT be persisted, not even in logs. Logs keep only metrics, provision IDs, states and error types.

**RN-702 — Privacy notice.** Next to the input, the interface shows: "Não cole dados pessoais de clientes. O texto pode ser enviado ao provedor de LLM {provedor}." *(In English, for reference only: "Do not paste clients' personal data. The text may be sent to the LLM provider {provedor}.")*

**RN-703 — Reports.** When the user accepts or reports a correction, the system stores only `dispositivo_id`, state, error types, action and date, with no text at all.

**RN-704 — Demo limits.** Each IP can make up to `LIMITE_REQUISICOES_POR_IP_DIA` requests per day, and each input has up to `LIMITE_CARACTERES_ENTRADA` characters.

**RN-705 — No login.** The history stays only in the browser, and the user can delete it.

**RN-706 — Cost ceiling.** When `TETO_CUSTO_MENSAL_USD` is reached, Ask mode is turned off with a message, and Verify text mode goes on with rule-based extraction only.
