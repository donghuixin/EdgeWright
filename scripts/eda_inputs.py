"""Resolve budget inputs from the latest EDA snapshot. No sample defaults."""

from copy import deepcopy
import json
import re

from budgets import compute
from design_review import DOMAINS, unique_fields


# Only qualified fields with units are suitable for automatic binding.
ALIASES = {
    "tx_power_dbm": "radio.tx_dbm", "tx_dbm": "radio.tx_dbm",
    "radio_frequency_mhz": "link.frequency_mhz", "sensitivity_dbm": "link.sensitivity_dbm",
    "battery_tx_ma": "radio.tx_ma", "usable_mah": "power.usable_mah",
    "eol_v": "power.eol_v",
}


SCALE = {"": 1, "p": 1e-12, "n": 1e-9, "u": 1e-6, "µ": 1e-6, "μ": 1e-6,
         "m": 1e-3, "k": 1e3, "K": 1e3, "M": 1e6, "G": 1e9, "R": 1}


def passive(ref, value):
    """Recognize explicit SI values and embedded decimals such as 4K7 and 2n2."""
    if not isinstance(value, str) or not re.fullmatch(r"[RC]\d+", ref):
        return None
    text = value.strip().replace(" ", "")
    if ref.startswith("R"):
        text = re.sub(r"(?:[oO]hms?|Ω|Ω)$", "", text)
    else:
        text = text.removesuffix("F")
    match = re.fullmatch(r"(\d+(?:\.\d+)?|\.\d+)([pnuµμmkKMGR]?)(\d*)", text)
    if not match:
        return None
    base, suffix, tail = match.groups()
    if tail and ("." in base or not suffix):
        return None
    if ref.startswith("C") and (suffix == "R" or not suffix and not value.strip().endswith("F")):
        return None
    return float(base + ("." + tail if tail else "")) * SCALE[suffix]


def literal(value):
    if not isinstance(value, str):
        return value
    try:
        return json.loads(value, object_pairs_hook=unique_fields)
    except json.JSONDecodeError:
        return value


def extract(snapshot, rules):
    """Keep candidates separate from verified circuit roles."""
    candidates, automatic = {}, {}
    for ref, part in snapshot["parts"].items():
        if part.get("dnp"):
            continue
        value = passive(ref, part["value"])
        if value is not None:
            candidates[ref] = {"ohm" if ref.startswith("R") else "farad": value}
        for key, raw in part["fields"].items():
            if raw == "":
                continue
            path = key.removeprefix("EW.")
            if not path.startswith(tuple(d + "." for d in (*DOMAINS, "radio"))):
                path = ALIASES.get(key.lower().replace(" ", "_"))
            if path in rules and str(rules[path]).startswith('@field:'):
                continue
            if not path:
                continue
            if path in automatic:
                raise ValueError(f"ambiguous {path} on {ref} and {automatic[path][0]}")
            automatic[path] = (ref, key, literal(raw))
    return candidates, automatic


def resolve(expression, snapshot, candidates):
    if not isinstance(expression, str) or not expression.startswith("@"):
        return expression
    kind, *args = expression[1:].split(":")
    if kind == "ohm":
        ref, = args
        return candidates[ref]["ohm"]
    if kind == "rc":
        resistor, capacitor = args
        product = candidates[resistor]["ohm"] * candidates[capacitor]["farad"]
        if product <= 0:
            raise ValueError("RC must be positive")
        return 1 / (4 * product)
    if kind == "gain":
        feedback, ground = args
        return 1 + candidates[feedback]["ohm"] / candidates[ground]["ohm"]
    if kind == "offset":
        ref, axis, center = args
        if axis not in ("x", "y"):
            raise ValueError("offset axis must be x or y")
        return snapshot["parts"][ref][axis + "_mm"] - float(center)
    if kind == "stack":
        thickness = snapshot["info"]["thickness_mm"]
        if thickness <= 0:
            raise ValueError("missing PCB thickness")
        return [thickness] + [float(v) for v in args]
    if kind == "field":
        ref, name = args
        part = snapshot["parts"][ref]
        if part.get("dnp"):
            raise ValueError(f"{ref} is DNP")
        return literal(part["fields"][name])
    raise ValueError(f"unknown binding {expression}")


def assign(design, path, value):
    keys = path.split(".")
    if keys[0] not in (*DOMAINS, "radio", "sources") or len(keys) < 2 or not all(keys):
        raise ValueError(f"invalid engine field {path}")
    node = design
    for key in keys[:-1]:
        node = node.setdefault(key, {})
        if not isinstance(node, dict):
            raise ValueError(f"conflicting path {path}")
    node[keys[-1]] = value


def ready_inputs(snapshot, seed, rules, revision):
    candidates, automatic = extract(snapshot, rules)
    design = deepcopy(seed)
    design["revision"] = revision
    origins = {}
    for path, (ref, key, value) in automatic.items():
        assign(design, path, value)
        origins[path] = {"ref": ref, "field": key}
    for path, expression in rules.items():
        if path in automatic:
            raise ValueError(f"{path} already supplied by {origins[path]}")
        try:
            value = resolve(expression, snapshot, candidates)
        except (KeyError, ArithmeticError, ValueError, TypeError) as exc:
            raise ValueError(f"unresolved {path}={expression}: {exc}") from exc
        assign(design, path, value)
        origins[path] = expression

    # A board can lack operating data. Run each complete channel independently.
    ready = {"revision": revision}
    pending = {}
    for domain in DOMAINS:
        if domain not in design:
            continue
        block = design[domain]
        if not isinstance(block, dict) or not block:
            raise ValueError(f"invalid {domain} inputs")
        grouped = domain in ("mechanical", "analog")
        units = block.items() if grouped else [(domain, block)]
        for name, entry in units:
            path = f"{domain}.{name}" if grouped else domain
            trial = {"revision": revision, domain: {name: entry} if grouped else entry}
            if domain in ("power", "link") and "radio" in design:
                trial["radio"] = design["radio"]
            try:
                compute(trial)
            except (ValueError, ArithmeticError) as exc:
                pending[path] = str(exc)
                continue
            if grouped:
                ready.setdefault(domain, {})[name] = entry
            else:
                ready.update(trial)
    if "radio" in design and "radio" not in ready:
        pending["radio"] = "需要对应的发射工况或链路输入"
    if "sources" in design:
        ready["sources"] = design["sources"]
    return ready, pending, origins, candidates
