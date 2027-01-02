# Rules (index for Trama)

Ipsis's rules existed before Trama and stay where they are: one file per area in `docs/rules/` (see its `README.md`), plus the product decisions. This file is what the owner approves at the spec gate (`/trama-agent:approve spec docs/spec/02-rules.md`).

| Source | Contents | sha256 at approval |
| --- | --- | --- |
| `docs/rules/README.md` | index of the rule areas | `3c1e853c72d24b01a69b8b786d0a7a2d4148a9e9b392ff6245c8b19ef918ba25` |
| `docs/rules/01-glossary.md` | rules: glossary | `474fccad770f4375bd3b5e7cf562f4259621a8fa1d9b7d165001fda878714f68` |
| `docs/rules/02-error-types.md` | rules: error types | `ef3a4601c7b3a703435dfd9e953e7d6fbf354d588d0a51359aa831092e76fa97` |
| `docs/rules/03-base-scope.md` | rules: base scope | `63cbb4b4fd15924bc69460faa002a106e2dbfd6717f3e3d78f2d1df8e063c827` |
| `docs/rules/04-data-model.md` | rules: data model | `b0fc9fb690f279d6bdd75bdbdbb3e6cdf1a570061047669f38bce2d5548b7f13` |
| `docs/rules/05-citation-extraction.md` | rules: citation extraction | `50f6585219262751381a03d65402fab3edbca9fd2c4c7fcc733d3be585760b7d` |
| `docs/rules/06-normalization.md` | rules: normalization | `572b25bcacfc82f4ee0a6834767ae5c814eab4fecc4eb8605d1818ab6ddbc0a2` |
| `docs/rules/07-validation.md` | rules: validation | `bf8989db28f833d615e3d04e9b325be67c69479700fd4390a9ff6f99ea5a2383` |
| `docs/rules/08-correction-and-regeneration.md` | rules: correction and regeneration | `6b4bf75fc1144e5b89c567d27da7301144ed4b5ea4cf84a8f0487c4d44693173` |
| `docs/rules/09-output-and-interface.md` | rules: output and interface | `a2e2be00731ef2cdedb9432184fbc20cd50a1e6907df203dc6d4f46288a5cf33` |
| `docs/rules/10-privacy-and-operation.md` | rules: privacy and operation | `ddbd95b4a015e600588ee0e22d083fe16c1c83daeff3f183140ad6979a3a34d0` |
| `docs/rules/11-evaluation.md` | rules: evaluation | `30fc4de2c2cd86162e95fd5a22d272a5f2012ce61029e864d97755badb97ad29` |
| `docs/rules/12-parameters.md` | rules: parameters | `fdab6e834ff26e1cd7b97044f5a0bf0c6cd912f4407a8e5bc4f2b34700e86e0f` |
| `docs/rules/13-out-of-scope.md` | rules: out of scope | `224eabc19310bf84aef0a1a85ad69c5166191fb615655b404ac619ff14e43ae1` |
| `docs/rules/14-history.md` | rules: history | `5020dcd4134a7a3d47b52c8fb96d98e61de3bdcaa031afce8be6cc38da62f4a5` |
| `docs/questoes-de-produto.md` | product decisions | `3d91a72f3810e443f08e37345bf0205d452d6a0add584180cc6b819f0531290b` |

Changed a source? Update its hash here in the same commit (`sha256sum <file>`). The spec approval stops being valid until the owner approves again, which is the point: no new rule gets in without the gate.
