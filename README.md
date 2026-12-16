# Sensor Rule Transfer

[![Tests](https://github.com/kljnepk/sensor-rule-transfer/actions/workflows/tests.yml/badge.svg?branch=main)](https://github.com/kljnepk/sensor-rule-transfer/actions/workflows/tests.yml)

A small Python research project that learns a reusable rule from sensor readings and terminal outcomes. In four synthetic worlds, two learned binary measurements jointly determine a decision in one operating regime. A second task can use the same rule with its output reversed. When a local fault erases one measurement, the two dependent tasks withhold their decisions while an independent task continues.

## Run it

Run these commands from the extracted repository with Python 3.12 or 3.13. All dependencies are in the standard library.

```sh
python3 -m sensor_rules
python3 -m unittest discover -s tests -v
```

For structured scores, rule identifiers, truth tables and task bindings, run `python3 -m sensor_rules --json`. The bundled fixtures make the replay fully offline.

## What the code learns

**R008 discovers a binary measurement.** For each calibration sample, the learner compares the terminal outcomes observed under the same set of tasks and contexts. It groups identical outcome profiles and searches for a small integer combination of sensor channels that separates the two groups. Equally simple separators must agree to produce a decision. On 1,536 held-out observations the recovered measurement agrees with the archived native result on every row. Erasing the signal while keeping the same terminal outcomes prevents a fit in all four worlds.

**R014 learns and transfers a scoped rule.** A frozen routing model and two frozen measurements run on raw channels. From calibration outcomes the learner selects a constant, a single measurement or a four-entry Boolean table. Another task can bind to the stored table directly or with reversed polarity. In world 1, the first task learns outputs `0,1,1,0` for inputs `00,01,10,11` (XOR). The second uses the same object with reversed polarity (XNOR). The other three worlds learn the opposite initial orientation. The program prints the rule identifiers.

| R014 phase | Correct | Wrong | Abstained |
| --- | ---: | ---: | ---: |
| Learn the composition | 1,728 | 0 | 0 |
| Transfer to a new task | 2,592 | 0 | 0 |
| Erase a local signal | 1,568 | 0 | 1,024 |
| Restore the signal with full calibration | 2,592 | 0 | 0 |
| **Total** | **8,480** | **0** | **1,024** |

The portable implementation agrees with all 9,504 archived decisions, including abstentions. The original project's hand-built classical equivalent produced identical decisions on these rows.

## A failure a nominal replay misses

Start with two tasks already suspended. Recalibrate while the fault continues and omit the affected regime entirely, or show just one side of its lost signal. In **each** condition the historical implementation issues 256 false approvals and 256 false denials on 1,024 affected decisions. The revised implementation retains both suspensions and makes 1,024 abstentions. All 1,568 other decisions are correct in each condition.

This has a measurable availability cost. After **genuine** recovery, the same incomplete calibration still withholds all 1,024 affected decisions. A complete, consistent calibration restores all 1,024. The decision to abstain applies to the affected regime and task.

After any observed contradiction, recovery requires one labeled batch covering every sensor pair recorded for that regime during initial calibration. A separate regression test changes the correct decision at just one of the four pairs. When the next batch omits that pair, v0.1.0 issued 52 false approvals and 52 false denials in 512 constructed cases. The current code withholds all 512 decisions. After a genuine repair, a complete batch restores the rule in all 64 combinations of rule and fault location.

## Scope and evidence

These are deterministic experiments with synthetic sensors. R008 and R014 are separate experiments. R014 starts with models learned in earlier research stages and fits the task rules again from observable outcomes. The replay recomputes the operating regime and both measurements from sensor readings. The experiment supplies labeled calibration outcomes, including when the signal fails. Detection between calibration batches, noisy measurements, and behavior on physical hardware remain unmeasured.

The [experiment protocol](docs/experiment.md) describes the holdout, historical baselines and the recovery test. [Data provenance](docs/provenance.md) lists trace origins, integrity checks and rebuild instructions.

## License and contact

The source code and included synthetic research fixtures are free for noncommercial use under the [software license](LICENSE). Commercial use requires a separate paid agreement negotiated and signed with [Piotr Wyszyński](https://github.com/kljnepk) in advance. The software license grants no patent rights. Earlier distributions retain their original terms. Attribution is recorded in [NOTICE](NOTICE).
