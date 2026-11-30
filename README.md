# Ipsis

**Toda citação, ipsis litteris.** · *Every citation, ipsis litteris.*

> Em construção. Ainda não há código: o repositório começa pela especificação.

## Português

O Ipsis é um assistente de pesquisa jurídica com RAG para 10 diplomas federais brasileiros (CF, CC, CPC, CP, CPP, CLT, CDC, CTN, ECA e LGPD). Antes de mostrar uma resposta, ele extrai cada citação de lei, confere o dispositivo na base oficial e marca a citação como **Conferida**, **Corrigida**, **Divergente** ou **Fora da base**. O mesmo validador confere textos colados de qualquer LLM.

A métrica principal é quantas citações erradas o validador detecta e corrige **sem introduzir nenhum erro novo**. O validador é determinístico: nenhum LLM decide se uma citação está certa.

- [Regras de negócio](docs/regras-de-negocio.md): a especificação, com regras numeradas (`RN-xxx`) que o código e os testes citam.
- [Questões de produto](docs/questoes-de-produto.md): as decisões de produto e os motivos por trás delas.
- [CLAUDE.md](CLAUDE.md): stack, estrutura, convenções e ordem de implementação.

## English

Ipsis is a legal RAG assistant for Brazilian federal law that checks every statute citation against official sources and corrects it only when certain. Before showing an answer, it extracts each citation, looks the provision up in an official snapshot of 10 federal codes and statutes, and labels it as verified, corrected, divergent or out of scope. The same deterministic validator also checks text pasted from any LLM.

The headline metric is how many wrong citations the validator catches and fixes **without introducing a single new error**.

The specification ([business rules](docs/regras-de-negocio.md)) and the [product decisions](docs/questoes-de-produto.md) are written in Portuguese.

## Licença · License

[MIT](LICENSE)
