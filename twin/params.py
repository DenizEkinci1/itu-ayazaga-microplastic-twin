"""params.yaml loader — the single source of the model constants."""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parent.parent
PARAMS_PATH = ROOT / "params.yaml"


class ParamError(ValueError):
    pass


def _is_param(node) -> bool:
    return isinstance(node, dict) and "value" in node


def iter_params(tree: dict, prefix: str = ""):
    """Yields (path, parameter) pairs."""
    for key, node in tree.items():
        path = f"{prefix}.{key}" if prefix else str(key)
        if _is_param(node):
            yield path, node
        elif isinstance(node, dict):
            yield from iter_params(node, path)
        else:
            raise ParamError(f"{path}: a parameter must have the form {{value, unit, source|assumption}}")


def validate(tree: dict) -> list[str]:
    """Returns the parameters that lack a source or an ASSUMPTION label."""
    problems = []
    for path, p in iter_params(tree):
        if "unit" not in p:
            problems.append(f"{path}: unit missing")
        if not p.get("source") and p.get("assumption") is not True:
            problems.append(f"{path}: source or assumption: true required")
        if p.get("assumption") is True and not p.get("note"):
            problems.append(f"{path}: note (justification) required for an ASSUMPTION")
    return problems


STABILITY_CLASSES = set("ABCDEF")
SLIDER_FIELDS = 3                                   # [min, max, step]


def validate_field(tree: dict) -> list[str]:
    """Structural check of the field-model section: slider ranges and stability tables."""
    field = tree.get("field")
    if field is None:
        return ["field: section missing"]
    problems = []
    for name, rng in field["sliders"]["value"].items():
        if len(rng) != SLIDER_FIELDS or not rng[0] < rng[1] or rng[2] <= 0:
            problems.append(f"field.sliders.{name}: must be [min < max, step > 0]")
    st = field["stability"]
    day = st["day_table"]["value"]
    if len(day) != len(st["wind_bins_ms"]["value"]) + 1 or any(len(r) != len(st["solar_bins_w_m2"]["value"]) + 1 for r in day):
        problems.append("field.stability.day_table: size does not match the wind/radiation bins")
    night = st["night_table"]["value"].values()
    if any(len(r) != len(st["wind_bins_ms"]["value"]) + 1 for r in night):
        problems.append("field.stability.night_table: size does not match the wind bins")
    rows = [*day, *night]
    if any(c not in STABILITY_CLASSES for r in rows for c in r):
        problems.append("field.stability: classes must be A–F")
    return problems


@lru_cache(maxsize=1)
def load(path: Path = PARAMS_PATH) -> dict:
    tree = yaml.safe_load(path.read_text(encoding="utf-8"))
    problems = validate(tree) + validate_field(tree)
    if problems:
        raise ParamError("params.yaml is invalid:\n" + "\n".join(problems))
    return tree


def get(dotted: str):
    """'meteo.lapse_rate' → value."""
    node = load()
    for part in dotted.split("."):
        node = node[part]
    if not _is_param(node):
        raise ParamError(f"{dotted} is not a parameter")
    return node["value"]


def assumptions() -> list[str]:
    """Paths of ASSUMPTION-labelled parameters (table fields included)."""
    out = []
    for path, p in iter_params(load()):
        if p.get("assumption") is True:
            out.append(path)
        for field in p.get("assumption_fields", []):
            out.append(f"{path}[{field}]")
    return out
