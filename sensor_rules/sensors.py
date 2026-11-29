"""Apply frozen class routing and binary measurement models directly to integer channels."""
from dataclasses import dataclass

from .axes import Axis, Threshold


def _axis(records):
    return Axis(tuple(Threshold(tuple((name, weight) for name, weight in item["terms"]),
                                item["op"], item["cut"]) for item in records))


@dataclass(frozen=True)
class PairwiseClassifier:
    classes: tuple[str, ...]
    pairs: tuple[tuple[str, str, Axis], ...]

    def predict(self, raw):
        possible = set(self.classes)
        for positive, negative, model in self.pairs:
            vote = model.predict(raw)
            if vote != 1:
                possible.discard(positive)
            if vote != 0:
                possible.discard(negative)
        return possible.pop() if len(possible) == 1 else None

    @classmethod
    def from_record(cls, record):
        pairs = tuple((p["positive"], p["negative"], _axis(p["models"])) for p in record["pairs"])
        return cls(tuple(record["classes"]), pairs)


class SensorFrontEnd:
    """Models are fitted upstream. One readout carries no task labels or evaluator fields."""

    def __init__(self, packet):
        self.channels = tuple(packet["channels"])
        self.axes = tuple(_axis(a["models"]) for a in packet["axes"])
        self.pins = tuple(a["pin"] for a in packet["axes"])
        router = packet["router"]
        self.scope_terms = tuple((k, w) for k, w in router["terms"])
        self.membership = {k: _axis(models) for k, models in router["membership"].items()}
        self.routes = dict(router["routes"])
        self.coarse = PairwiseClassifier.from_record(router["coarse"])
        self.patches = {k: PairwiseClassifier.from_record(v) if v is not None else None
                        for k, v in router["patches"].items()}

    def route(self, raw):
        if any(type(raw.get(k)) is not int for k, _ in self.scope_terms):
            return None
        key = str(sum(raw[k] * w for k, w in self.scope_terms))
        if key in self.membership:
            return key if self.membership[key].predict(raw) == 1 else None
        if key not in self.routes:
            return None
        coarse = self.coarse.predict(raw)
        if coarse is None:
            return None
        route = coarse
        if coarse in self.patches:
            patch = self.patches[coarse]
            fine = patch.predict(raw) if patch is not None else None
            if fine is None:
                return None
            route = f"{coarse}/{fine}"
        return key if route == self.routes[key] else None

    def measure(self, raw):
        return self.route(raw), tuple(axis.predict(raw) for axis in self.axes)

    def from_values(self, values):
        return self.measure(dict(zip(self.channels, values, strict=True)))
