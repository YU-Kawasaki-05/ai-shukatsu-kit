"""Deterministic YAML I/O (SPEC §2.1 / §3).

Rules: field order fixed to the schema definition order, ``allow_unicode`` on,
no line wrapping, flow style for compact maps (axes / deadline / document
items), literal block style for multiline strings. Given identical data the
byte output is identical.
"""

import yaml

# Effectively disables PyYAML line wrapping.
_NO_WRAP = 1 << 20


class FlowMap(dict):
    """Mapping rendered in flow style: ``{a: 1, b: 2}``."""


class _Dumper(yaml.SafeDumper):
    pass


def _represent_flowmap(dumper, data):
    return dumper.represent_mapping("tag:yaml.org,2002:map", data, flow_style=True)


def _represent_str(dumper, data):
    style = "|" if "\n" in data else None
    return dumper.represent_scalar("tag:yaml.org,2002:str", data, style=style)


_Dumper.add_representer(FlowMap, _represent_flowmap)
_Dumper.add_representer(str, _represent_str)


def dump(data):
    """Serialize ``data`` to a deterministic YAML string."""
    return yaml.dump(
        data,
        Dumper=_Dumper,
        allow_unicode=True,
        sort_keys=False,
        default_flow_style=False,
        width=_NO_WRAP,
    )


def load(path):
    """Load a YAML file. Returns ``None`` if the file is missing.

    Raises :class:`tools.jh.errors.JhError` (exit code 1) on malformed YAML so
    callers surface a clean message instead of a traceback.
    """
    from pathlib import Path

    from .errors import JhError

    p = Path(path)
    if not p.exists():
        return None
    with p.open("r", encoding="utf-8") as f:
        try:
            return yaml.safe_load(f)
        except yaml.YAMLError as exc:
            raise JhError(f"malformed YAML in {p.name}: {exc}")


def loads(text):
    return yaml.safe_load(text)


def write(path, data):
    """Write ``data`` as deterministic YAML to ``path`` (utf-8, LF)."""
    from pathlib import Path

    p = Path(path)
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_text(dump(data), encoding="utf-8")
