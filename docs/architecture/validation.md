# How Ipsis validates a citation

Three diagrams, drawn from the code and the rules. The rules are the source of truth: `docs/regras-de-negocio.md` (RN-xxx, in Portuguese). When a diagram and a rule disagree, the rule wins; fix the diagram in the same PR. Values such as `CONFERIDA` are the names used in the code and in the API, kept as they are.

## Components

Source: `backend/src/ipsis/` (`ingestion`, `base`, `citations`, `validator`, `rag`, `llm`, `api`) and `frontend/src/`.

```mermaid
flowchart LR
    subgraph Offline
        SRC[normas.leg.br API<br/>and Planalto text] --> ING[ingestion]
        ING --> BASE[(dados/base/*.jsonl<br/>versioned snapshot)]
    end
    subgraph Backend [FastAPI backend]
        API[api] --> CIT[citations<br/>rule extraction and normalization]
        CIT -.->|sentences the rules did not read| LLMX[llm extractor]
        CIT --> VAL[validator<br/>RN-402, deterministic]
        VAL --> REPO[base repository]
        REPO --> BASE
        API --> RAG[rag<br/>BM25 + local embeddings]
        RAG --> REPO
        RAG --> LLMA[llm assistant]
        API --> DB[(SQLite<br/>reports and cost cap)]
    end
    UI[React frontend<br/>Verificar texto · Perguntar] --> API
```

Only `ipsis.llm` talks to a model provider. No model output decides a validation state (RN-401), and a citation found by the LLM never becomes CORRIGIDA.

## Validation order (RN-402)

Source: `backend/src/ipsis/validator/validation.py`, `corrections.py`, `outcomes.py`. The first condition that holds decides the result. This is the main path; the special cases at the end of RN-402 (impossible hierarchy with both readings, statute not ingested yet, provision without a canonical ID, non-standard structure, amendment blocks) are in the rule text.

```mermaid
flowchart TD
    C[Specific citation] --> S1{1. Statute resolved?}
    S1 -- "no: known to LexML, outside the base<br/>or LexML down or unknown alias" --> FB[FORA_DA_BASE]
    S1 -- "no: norm does not exist" --> D1[T1 · DIVERGENTE]
    S1 -- "no: no statute or ambiguous alias" --> D9[T9 · DIVERGENTE]
    S1 -- yes --> S2{2. Explicitly a repealed<br/>statute? CPC/1973, CC/1916}
    S2 -- yes --> D6a[T6 · DIVERGENTE]
    S2 -- no --> S3{3. Provision exists<br/>in the statute?}
    S3 -- "no: right level found, quote agrees (3a)" --> C7[T7 · CORRIGIDA]
    S3 -- "no: quote matches exactly one provision in force (3b)" --> C34[T3 / T4 · CORRIGIDA]
    S3 -- "no: quote only in a repealed statute (3c)" --> D46[T4 + T6 · DIVERGENTE]
    S3 -- "no: none of these (3d)" --> D2[T2 · DIVERGENTE<br/>with candidates]
    S3 -- yes --> S4{4. Repealed or vetoed?}
    S4 -- yes --> D6b[T6 · DIVERGENTE]
    S4 -- "no, in force" --> S5{5. Quoted text?}
    S5 -- no --> OK6[6. CONFERIDA<br/>existence and force only]
    S5 -- "matches the cited provision or a descendant (5a)" --> OK5[CONFERIDA]
    S5 -- "matches exactly one other provision (5b)" --> C34b[T3 / T4 · CORRIGIDA]
    S5 -- "long enough and similar enough (5c)" --> C5[T5 · CORRIGIDA<br/>quote replaced by the official text]
    S5 -- "none of these (5d)" --> D5[T5 · DIVERGENTE]
```

Step 7 adds the `ALTERACAO_RECENTE` warning to a CONFERIDA or CORRIGIDA citation whose provision changed in the last `DIAS_ALTERACAO_RECENTE` days. A correction only comes out when the path is unique; candidates shown with a DIVERGENTE result never become a correction (RN-405).

## Result states

Source: section 4 of the rules (`ResultadoValidacao.estado`) and `validator/outcomes.py`.

```mermaid
stateDiagram-v2
    direction LR
    [*] --> Extracted
    Extracted --> REFERENCIA_GENERICA: statute without a provision (RN-207), counted, not validated
    Extracted --> Validated: specific citation (RN-402)
    state Validated {
        CONFERIDA
        CORRIGIDA
        DIVERGENTE
        FORA_DA_BASE
    }
    Validated --> Regenerated: Perguntar mode, a DIVERGENTE citation (RN-504)
    Regenerated --> [*]: keep the version with fewer divergences
    Validated --> [*]
    REFERENCIA_GENERICA --> [*]
```

| State | Meaning | Error types (section 2) |
| --- | --- | --- |
| CONFERIDA | The provision exists, is in force and, when there is a quote, the quote matches. | — |
| CORRIGIDA | One unique correction was applied; the original stays visible. | T3, T4, T5, T7 |
| DIVERGENTE | Something is wrong and there is no unique fix; candidates are shown. | T1, T2, T3 to T7, T9 |
| FORA_DA_BASE | The norm is outside the snapshot, or could not be fully checked (`VERIFICACAO_INCOMPLETA`). | — |
| REFERENCIA_GENERICA | A statute named without a provision; counted only. | — |
