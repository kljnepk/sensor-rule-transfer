"""Binary measurements derived from repeated observable outcomes."""
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from itertools import combinations, product
from math import gcd


@dataclass(frozen=True)
class Threshold:
    terms: tuple[tuple[str, int], ...]
    op: str
    cut: int

    def __post_init__(self):
        if self.op not in (">=", "<=") or type(self.cut) is not int:
            raise ValueError("invalid integer threshold")
        names = [name for name, _ in self.terms]
        if not names or len(set(names)) != len(names):
            raise ValueError("expected distinct sensor channels")
        if any(not isinstance(name, str) or not name or type(w) is not int or w == 0
               for name, w in self.terms):
            raise ValueError("invalid channel or coefficient")

    def predict(self, readings: Mapping[str, int]) -> int | None:
        if any(type(readings.get(name)) is not int for name, _ in self.terms):
            return None
        score = sum(weight * readings[name] for name, weight in self.terms)
        return int(score >= self.cut if self.op == ">=" else score <= self.cut)


@dataclass(frozen=True)
class Axis:
    models: tuple[Threshold, ...]

    def predict(self, readings: Mapping[str, int]) -> int | None:
        votes = {model.predict(readings) for model in self.models}
        return votes.pop() if len(votes) == 1 else None


def learn_axis(readings: Sequence[Mapping[str, int]],
               profiles: Sequence[Sequence[str]]) -> Axis:
    """Fit a bounded family of half-spaces. No separating family means abstention.

    Profile columns must refer to the same ordered (task, context) pairs.
    The larger of the two lexical profiles defines the positive orientation.
    Minimum-rank separators vote by consensus. The ends of a feasible
    integer cut interval suffice because each threshold vote is monotonic.
    """
    if not readings or len(readings) != len(profiles):
        raise ValueError("expected one terminal profile per panel")
    signatures = [tuple(profile) for profile in profiles]
    width = len(signatures[0])
    if not width or any(len(row) != width or set(row) - {"ALLOW", "DENY"}
                        for row in signatures):
        raise ValueError("terminal profiles must be complete and binary")
    if any(not isinstance(name, str) or not name for name in readings[0]):
        raise ValueError("expected named sensor channels")
    names = sorted(readings[0])
    if not names or any(set(row) != set(names) or
                        any(type(v) is not int for v in row.values()) for row in readings):
        raise ValueError("expected identical, nonempty integer sensor schemas")
    classes = sorted(set(signatures))
    if len(classes) != 2:
        return Axis(())
    labels = [int(signature == classes[1]) for signature in signatures]
    samples = {tuple(row[name] for name in names): label for row, label in zip(readings, labels)}
    if any(samples[tuple(row[name] for name in names)] != label
           for row, label in zip(readings, labels)):
        return Axis(())
    for arity in range(1, min(3, len(names)) + 1):
        by_weight = {}
        for indices in combinations(range(len(names)), arity):
            for weights in product((-2, -1, 1, 2), repeat=arity):
                if weights[0] < 0 or gcd(*weights) > 1:
                    continue
                scores = [[], []]
                for values, label in samples.items():
                    score = sum(values[i] * w for i, w in zip(indices, weights))
                    scores[label].append(score)
                neg, pos = scores
                intervals = ((">=", max(neg) + 1, min(pos)), ("<=", max(pos), min(neg) - 1))
                for op, low, high in intervals:
                    if low <= high:
                        terms = tuple((names[i], w) for i, w in zip(indices, weights))
                        family = by_weight.setdefault(sum(map(abs, weights)), [])
                        for cut in sorted({low, high}):
                            family.append(Threshold(terms, op, cut))
        if by_weight:
            return Axis(tuple(by_weight[min(by_weight)]))
    return Axis(())
