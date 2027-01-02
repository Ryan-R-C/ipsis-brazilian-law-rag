# Rules (index for Trama)

Ipsis's rules existed before Trama and stay where they are: one file per area in `docs/rules/` (see its `README.md`), plus the product decisions. This file is what the owner approves at the spec gate (`/trama-agent:approve spec docs/spec/02-rules.md`).

| Source | Contents | sha256 at approval |
| --- | --- | --- |
| `docs/rules/README.md` | index of the rule areas | `3f910382fe1944b269545334d0b60f2de0dbb1bd0b9f23eafc88efc1bff93686` |
| `docs/rules/01-glossary.md` | rules: glossary | `a049bba43b4f684f2155ebae5ee5ae9079fc23b0f27420a497587da06cc05e2e` |
| `docs/rules/02-error-types.md` | rules: error types | `a8546dabdf4721b971b89be779c6e62b718cc6806382c21b56563fa4465fbd14` |
| `docs/rules/03-base-scope.md` | rules: base scope | `33a43cd61fbee0b50fb876f4354327d263fbab3e07ca49b0e495d9319ebe1727` |
| `docs/rules/04-data-model.md` | rules: data model | `425bf57535a0d91c74c091da4c1c57e96e38a9a4803ccdf4fb47be6f9975e106` |
| `docs/rules/05-citation-extraction.md` | rules: citation extraction | `452255d9d6cf900d9d8c259d985f1f4a0bc9f67c3a1a1fdded7f9a269248d47d` |
| `docs/rules/06-normalization.md` | rules: normalization | `c78d909c158555a732a9bf0163f135068d395a425a5aaa06678b1032579deda3` |
| `docs/rules/07-validation.md` | rules: validation | `f8f89181dd22b987d8cdc45ca79e806d03b09b666db6d579262fbc633960cbcd` |
| `docs/rules/08-correction-and-regeneration.md` | rules: correction and regeneration | `d76fee9fd38e9c66d0314f99bce9bb5b2594b1955978087010aceebdda6eb31f` |
| `docs/rules/09-output-and-interface.md` | rules: output and interface | `7a632bbbd9a0571d8b3eb4170b3dae0879eee371c6f50ca8d149cc6620dc2a4b` |
| `docs/rules/10-privacy-and-operation.md` | rules: privacy and operation | `47addcbdad812847fb290983702bc8cce6e7fd876a1ab309dab7e8edb85174e0` |
| `docs/rules/11-evaluation.md` | rules: evaluation | `18693dc36ee75c3af0be52020837cfc6e6ca2d7acf165ddabc4164154e14d67c` |
| `docs/rules/12-parameters.md` | rules: parameters | `1691e85c161b2162ec27fb9c73e8a041778ad7c7237739a1fd524bedee76625e` |
| `docs/rules/13-out-of-scope.md` | rules: out of scope | `3965f4fb85d176b2c991857b5380fe2b190ecf372180247aef73cadf5fe48945` |
| `docs/rules/14-history.md` | rules: history | `19c8c45dc5b3e14be8d7732aa36345c996a68883596b1440e5fd4c91a800fc4d` |
| `docs/questoes-de-produto.md` | product decisions | `9fd7613fd9d611de69d82e3f869c6a7fc200fa426696abe45ddd97cec70b8bca` |

Changed a source? Update its hash here in the same commit (`sha256sum <file>`). The spec approval stops being valid until the owner approves again, which is the point: no new rule gets in without the gate.
