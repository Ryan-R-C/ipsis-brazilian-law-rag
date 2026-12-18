# Regras (índice para a Trama)

As regras do Ipsis já existiam antes da Trama e continuam onde estão. Este arquivo é o que o dono aprova no portão da spec (`/trama-agent:approve spec docs/spec/02-rules.md`).

| Fonte | O que tem | sha256 na aprovação |
| --- | --- | --- |
| `docs/regras-de-negocio.md` | regras de negócio (RN-xxx) | `4789012ba169f97fb57bf71bd7c1ffd3a5eb73b91f3cb3a4b5b1bf20d8e2a073` |
| `docs/questoes-de-produto.md` | decisões de produto | `f114eec7fc4725c0430d5f7a16d4db02cae3a9df6cc69b9494d64028e13989f5` |

Mudou uma fonte? Atualize o hash dela aqui no mesmo commit (`sha256sum <arquivo>`). A aprovação da spec deixa de valer até o dono aprovar de novo, que é o objetivo: regra nova não entra sem portão.
