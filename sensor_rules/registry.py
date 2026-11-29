"""Qualify a two-axis task rule for each operating scope; updates return a new state."""
from collections import defaultdict
from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from hashlib import sha256
from itertools import product
import json
from types import MappingProxyType

Bit = int | None
Signature = tuple[Bit, Bit]
Key = tuple[str, str]
BINARY_DOMAIN = tuple(product((0, 1), repeat=2))
FULL_DOMAIN = frozenset(BINARY_DOMAIN)


@dataclass(frozen=True)
class Observation:
    scope: str | None
    axes: Signature
    labels: Mapping[str, int]


@dataclass(frozen=True)
class Binding:
    # Composite identifiers refer to tables owned by a single registry.
    kind: str
    source: int | str
    invert: bool = False

    def evaluate(self, values, tables) -> Bit:
        if self.kind == "constant":
            return self.source
        if self.kind == "axis":
            value = values[self.source]
        else:
            a, b = values
            if a is None or b is None:
                return None
            value = tables[self.source][2 * a + b]
        return None if value is None else value ^ int(self.invert)

    def support(self, values):
        """Return the input values used by the active rule for prediction."""
        if self.kind == "constant":
            return ()
        if self.kind == "axis":
            return (values[self.source],)
        return values


def _check_axes(values):
    if len(values) != 2 or any(x is not None and
                               (type(x) is not int or x not in (0, 1)) for x in values):
        raise ValueError("two binary axes or missing values required")


def _fit(pins, examples, domain, tables):
    # Never infer a truth table from a partially sampled binary domain.
    outcomes = {}
    for point, label in examples:
        if None in point or (point in outcomes and outcomes[point] != label):
            return None
        outcomes[point] = label
    if set(outcomes) != domain:
        return None
    if len(set(outcomes.values())) == 1:
        return Binding("constant", next(iter(outcomes.values())))
    for i in range(2):
        for invert in (False, True):
            if all(point[i] ^ int(invert) == label for point, label in outcomes.items()):
                return Binding("axis", i, invert)
    if len(domain) != 4:
        return None
    table = tuple(outcomes[point] for point in BINARY_DOMAIN)
    for name, stored in tables.items():
        if table == stored:
            return Binding("composite", name)
        if all(a != b for a, b in zip(table, stored)):
            return Binding("composite", name, True)
    name = sha256(json.dumps([pins, table], separators=(",", ":")).encode()).hexdigest()
    tables[name] = table
    return Binding("composite", name)


@dataclass(frozen=True, init=False)
class Registry:
    axis_pins: tuple[str, str]
    domains: Mapping[str, frozenset] | None
    bindings: Mapping[Key, Binding]
    tables: Mapping[str, tuple[int, ...]]
    suspended: frozenset[Key]

    def __init__(self, axis_pins, *, domains=None):
        pins = tuple(axis_pins)
        if (len(pins) != 2 or any(not isinstance(p, str) or not p for p in pins)
                or pins[0] == pins[1]):
            raise ValueError("two distinct ordered axis identifiers required")
        object.__setattr__(self, "axis_pins", pins)
        if domains is not None:
            domains = {k: frozenset(v) for k, v in domains.items()}
            for scope, points in domains.items():
                if not isinstance(scope, str) or not scope or not points:
                    raise ValueError("invalid scope or empty commissioning domain")
                for point in points:
                    _check_axes(point)
                    if None in point:
                        raise ValueError("commissioning needs measured binary signatures")
            domains = MappingProxyType(domains)
        object.__setattr__(self, "domains", domains)
        object.__setattr__(self, "bindings", MappingProxyType({}))
        object.__setattr__(self, "tables", MappingProxyType({}))
        object.__setattr__(self, "suspended", frozenset())

    def _domain(self, scope):
        return FULL_DOMAIN if self.domains is None else self.domains.get(scope, frozenset())

    def qualify(self, rows: Iterable[Observation]):
        groups = defaultdict(list)
        for row in rows:
            _check_axes(row.axes)
            if row.scope is not None and (not isinstance(row.scope, str) or not row.scope):
                raise ValueError("expected a nonempty scope identifier or missing scope")
            for task, label in row.labels.items():
                if not isinstance(task, str) or not task or type(label) is not int or label not in (0, 1):
                    raise ValueError("expected a named task with a binary terminal outcome")
                if row.scope is not None:
                    groups[row.scope, task].append((tuple(row.axes), label))
        bindings, tables, suspended = dict(self.bindings), dict(self.tables), set(self.suspended)
        for key, examples in sorted(groups.items()):
            domain = self._domain(key[0])
            old = bindings.get(key)
            if old is None:
                binding = _fit(self.axis_pins, examples, domain, tables)
                if binding is not None:
                    bindings[key] = binding
                continue
            if any((len(domain) < 4 and values not in domain) or old.evaluate(values, tables) != label
                   for values, label in examples):
                suspended.add(key)
            elif key in suspended:
                # A fault may depend on an axis the healthy rule ignored.
                observed = {values for values, _ in examples}
                if domain.issubset(observed):
                    suspended.remove(key)
        result = Registry(self.axis_pins, domains=self.domains)
        object.__setattr__(result, "bindings", MappingProxyType(bindings))
        object.__setattr__(result, "tables", MappingProxyType(tables))
        object.__setattr__(result, "suspended", frozenset(suspended))
        return result

    def predict(self, scope: str | None, task: str, values: Signature) -> Bit:
        _check_axes(values)
        key = (scope, task)
        if key in self.suspended or key not in self.bindings:
            return None
        domain = self._domain(scope)
        if len(domain) < 4 and tuple(values) not in domain:
            return None
        return self.bindings[key].evaluate(values, self.tables)
