"""Compare two connector netlists against an independent mating specification."""

import argparse
import json
from pathlib import Path


def unique_keys(items):
    result = {}
    for key, value in items:
        if key in result:
            raise ValueError(f"duplicate key: {key}")
        result[key] = value
    return result


def check_label(value):
    if not isinstance(value, str) or not value.strip() or value != value.strip():
        raise ValueError(f"invalid pin or net label: {value!r}")
    if value.upper() in {"?", "-", "UNKNOWN", "TBD"}:
        raise ValueError(f"unresolved pin or net label: {value!r}")
    return value


def compare(data):
    if not isinstance(data, dict) or set(data) != {"main", "flex", "mating"}:
        raise ValueError("expected main, flex and mating")
    if not isinstance(data["mating"], list) or not data["mating"]:
        raise ValueError("mating must be a non-empty list")
    seen = {"main": set(), "flex": set()}
    for side in seen:
        if not isinstance(data[side], dict):
            raise ValueError(f"{side} must map pins to nets")
        for pin, net in data[side].items():
            check_label(pin)
            check_label(net)

    errors = []
    for row in data["mating"]:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError("each mating row needs [main pin, flex pin, expected net]")
        main_pin, flex_pin, expected = map(check_label, row)
        for side, pin in (("main", main_pin), ("flex", flex_pin)):
            if pin in seen[side]:
                raise ValueError(f"duplicate mating contact: {side}.{pin}")
            seen[side].add(pin)
            actual = data[side].get(pin)
            if actual != expected:
                errors.append(f"{side}.{pin}: expected {expected}, got {actual or '<missing>'}")

    for side, contacts in seen.items():
        for pin in sorted(data[side].keys() - contacts):
            errors.append(f"{side}.{pin}: absent from mating specification")
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    args = parser.parse_args()
    try:
        data = json.loads(args.file.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_keys)
        errors = compare(data)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    if errors:
        print("\n".join(errors))
        return 1
    print(f"Matched {len(data['mating'])} contact pairs.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
