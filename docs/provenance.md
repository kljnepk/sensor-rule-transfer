# Data provenance and verification

All bundled panels are synthetic. The portable code was prepared from Piotr Wyszyński's PROBAUWOLNIENIA research with Codex assistance. The two pinned source runs are from 28 November 2026.

| Source archive | SHA-256 of original ZIP |
| --- | --- |
| `PROBAUWOLNIENIA_R008_20261128T014717Z_cd6a4b7d_WYNIK.zip` | `1a80ed05d2fc81a46f50ea2b9557d875c2378f22166a4dcccef9dcc892d2bd6e` |
| `PROBAUWOLNIENIA_R014_20261128T195654Z_e33e546d_WYNIK.zip` | `66f5990405832f1bb941c45ca926bbbb0cd9b46fa445c4ef6a0e2b9fddc5e532` |

## Bundled data

- `fixtures/calibration.json.gz` contains readings, terminal training labels, ordered profile columns and frozen upstream model parameters. Its uncompressed SHA-256 is `68c2b4d5ead1e6590ef56b9756a1a3688c6dec5a484195fa29f3e65a3e347d16`.
- `fixtures/evaluation.json.gz` contains held-out sensor panels, terminal truth, reference readouts and archived predictions. It also records evaluator-selected calibration sample IDs for the six probes and native decisions for those probes. Its uncompressed SHA-256 is `d1985e9af5edcf72ccf0d299d4c837f5cdc8aebf45502217e66f44014572f8d4`.

The JSON is keyed by the four source case identifiers. Sensor vectors use the per-case channel order. Binary values are encoded as 0 and 1, and abstention as JSON null. Group membership and axis values are computed from raw readings in the learner. Historical outputs appear only in the evaluator. The SHA-256 checks guard against unintentional fixture drift.

## Rebuild the projection

The repository contains everything needed for the replay and tests. Researchers with the two original research ZIPs can additionally rebuild the inputs and reference answers into a separate directory:

```sh
python3 tools/export_fixtures.py /path/to/R008.zip /path/to/R014.zip /tmp/rebuilt-sensor-rules
```

The exporter verifies both source ZIP hashes before loading their archived simulator and native evaluator. It recomputes the raw channels, runs the historical router and axis models, checks nominal predictions against the classical-equivalent backend and evaluates the historical policy on all recovery probes. Only the projected numeric data and models are bundled. The private P1 kernel and historical research archives are unnecessary for the public-facing replay.

The native sensor readout triple (scope and both binary measurements) is checked on all 1,296 calibration panels and all 3,456 R014 held-out panels. Each classification decision is checked by sample and task during projection and replay. On R008, the reference measurement is checked for each of 1,536 held-out panels. Calibration and held-out sample IDs are disjoint within each experiment and world.

The separate EX001 comparison is summarized from the completed macOS run `EX001_REPLAY_20261129T000828Z_69fbb95e`. The original `STATUS.json` has SHA-256 `27b69104f0699885868570467a00a98e60954c2f4c9f65ea408be4d26f04bd73`.
