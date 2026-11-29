# Experiment protocol

## Discovery (R008)

Each world supplies 54 calibration panels, integer channel readings and terminal outcomes for repeated task/context pairs. Every profile uses the same ordered columns. The positive orientation is the lexicographically larger outcome profile. Each world supplies 384 separate held-out panels.

The portable learner enumerates half-spaces with one to three distinct inputs and integer weights in `{-2,-1,1,2}`. It ranks separators by the number of inputs and then the sum of absolute weights. For each feasible interval of cut points, both endpoints suffice to reproduce consensus on any integer input. A collision between opposite profiles at identical readings, or the absence of a separating family, produces abstention.

The negative control zeroes the generator's signal contribution while keeping the crossed terminal outcomes. No world admits a measurement in this condition. The held-out comparator is the archived native binary measurement. This slice evaluates recovery of the measurement itself.

## Task learning and transfer (R014)

1. Load a frozen class router and the two ordered measurement models learned upstream. Compute the scope and both binary values from raw channels.
2. Use the first healthy calibration batch to record observed signatures in each scope. A scope is the regime admitted by the router. In the target scope the batch contains all four binary signatures. Some other scopes exhibit a single signature. A restricted scope rejects inputs outside its commissioned domain.
3. Collect labeled examples for each (scope, task). A newly learned binding requires coverage of its commissioned domain and a consistent label for each observed signature. Try a constant, then a single axis in either orientation, then an existing two-axis rule in either orientation. Store a new table only if all four signatures are present and the existing rules do not fit. Composition IDs hash the ordered upstream model pins and the four table entries.
4. Transfer admits the new task while retaining the earlier rule and bindings. A labeled contradiction during the fault suspends the conflicting binding. Other bindings continue to decide where their own inputs suffice.
5. A suspended binding resumes when one labeled batch for the same scope and task covers every complete sensor pair recorded when commissioning that scope, and all supplied labels agree with the stored rule. The requirement applies to constant, single-axis and composite rules. A scope commissioned with a single pair can resume after that pair is confirmed. An omitted scope or task retains its suspension. Each experiment branches from the same post-fault state.

Inputs for calibration and prediction are separate from the evaluator's labels and archived answers. The evaluator alone knows which signal was removed and which task/case combinations it affects. Positive and negative decisions count as ordinary binary outputs. Abstentions are recorded separately. Each set of 1,024 affected and 1,568 other decisions pools four worlds. The six probes reuse the same two held-out phase splits, so adding their denominators would overstate the independent evidence.

## Recovery ablation

Counts below refer to the 1,024 affected held-out decisions per condition. In every row both implementations correctly decide all 1,568 other cases.

| Physical signal in simulator | Calibration of affected scope | Historical correct / wrong / abstain | Revised correct / wrong / abstain |
| --- | --- | ---: | ---: |
| Fault persists | Full | 0 / 0 / 1,024 | 0 / 0 / 1,024 |
| Fault persists | Scope omitted | 512 / 512 / 0 | 0 / 0 / 1,024 |
| Fault persists | One side only | 512 / 512 / 0 | 0 / 0 / 1,024 |
| Restored | Full | 1,024 / 0 / 0 | 1,024 / 0 / 0 |
| Restored | Scope omitted | 1,024 / 0 / 0 | 0 / 0 / 1,024 |
| Restored | One side only | 1,024 / 0 / 0 | 0 / 0 / 1,024 |

The historical policy rebuilt its list of suspended bindings from the current batch. Unseen bindings could lose their suspension, and one-sided matching observations could also cause early reactivation. The revised policy copies suspension state and checks the evidence needed by each binding before clearing it. Full coverage in this binary calibration domain does not establish fault tolerance for new signatures, noise, or faults that leave calibration labels consistent.

## Persistent fault at one commissioned pair

For each of the 16 Boolean functions of two inputs, flip the correct label at one of the four pairs and present the contradiction. Then evaluate the suspended rule at that pair after calibrating on any subset of the other three pairs, including the empty subset. This gives 16 × 4 × 8 = 512 deterministic cases. Version 0.1.0 checked only the inputs used by the original rule. A constant or single-axis rule could therefore resume even though the observed fault persisted.

| Next calibration batch | v0.1.0 | Current recovery policy |
| --- | --- | --- |
| Changed pair omitted, fault persists | 52 false approvals, 52 false denials, 408 abstentions | 512 abstentions |
| Same incomplete data, actual repair | 104 correct, 408 abstentions | 512 abstentions |
| All four pairs, fault persists | 64 suspensions | 64 suspensions |
| All four pairs, actual repair | 64 recoveries | 64 recoveries |

The first two rows have identical observed calibration data. Waiting for the omitted pair trades earlier decisions after repair for protection against the persistent fault. The full-batch rows count each function and fault location once. The test is included in the standard suite as `test_persistent_fault_at_one_pair_in_all_sixteen_rules`.

## Historical comparators

The original native backend used the project's P1 synthesis machinery. Its classical equivalent shared the controller and graph and used an alternate classical synthesis routine. Their nominal decision records agree row by row. The portable implementation uses bounded half-space enumeration for R008 and explicit Boolean tables for R014. Matching the archived predictions is a reproducibility result on this dataset.

A separate scikit-learn comparison, EX001, was completed on the researcher's Intel Mac. Stage A's best external configuration (RBF SVC) gave 5,088 correct decisions on the 8,480 unaffected decisions. On all 9,504 decisions it gave 5,600 correct and 3,904 wrong, with forced predictions. Stage B finished all 60 fits and its best configuration (PCA with a random forest) scored 2,473/2,592. Stage B2's best configuration (PCA with a decision tree) scored 2,479/2,592. These are historical runs on the EX001 projection. The estimators and archived controller received different training histories, information and decision options. This checkout reruns R008 and R014. It makes no performance ranking across general learning systems.

## Related work

Predictive state representations construct representations from predictions about observable outcomes. [Littman, Sutton and Singh, NIPS 2001](https://proceedings.neurips.cc/paper/2001/hash/1e4d36177d71bbb3558e43af9577d70e-Abstract.html)

Program synthesis with learned, reusable abstractions is illustrated by DreamCoder. [Ellis and colleagues, PLDI 2021](https://people.csail.mit.edu/asolar/papers/EllisWNSMHCST21.pdf)

Caterpillar's virtual sensor network describes marking dependent virtual sensors unfit while keeping others in operation. [US20090118841A1, published 2009](https://patents.google.com/patent/US20090118841A1/en)
