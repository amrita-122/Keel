"""Load a spec from YAML (ADR 0009): `safe_load` semantics only, duplicate keys rejected, then Pydantic validation."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import yaml
from pydantic import ValidationError

from keel_spec.models import Spec


class SpecLoadError(Exception):
    """The file is not valid YAML, not a mapping, or fails spec validation. The message says where."""


class _StrictSafeLoader(yaml.SafeLoader):
    """SafeLoader (no Python object tags) that also refuses duplicate mapping keys.

    Plain `yaml.safe_load` keeps the last of two duplicate keys silently, which in a hand-written spec would drop a
    requirement without any error.
    """


def _no_duplicates(loader: _StrictSafeLoader, node: yaml.MappingNode, deep: bool = False) -> dict[Any, Any]:
    seen: set[Any] = set()
    for key_node, _ in node.value:
        key = loader.construct_object(key_node, deep=deep)  # pyright: ignore[reportUnknownMemberType]
        if key in seen:
            raise yaml.constructor.ConstructorError(None, None, f"duplicate key {key!r}", key_node.start_mark)
        seen.add(key)
    return loader.construct_mapping(node, deep=deep)


_StrictSafeLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, _no_duplicates)


def parse_yaml(text: str, source: str = "<string>") -> Spec:
    try:
        data: object = yaml.load(text, Loader=_StrictSafeLoader)  # noqa: S506 - a SafeLoader subclass
    except yaml.YAMLError as e:
        raise SpecLoadError(f"{source}: not valid spec YAML: {e}") from e
    if not isinstance(data, dict):
        raise SpecLoadError(f"{source}: top level must be a mapping, got {type(data).__name__}")
    try:
        return Spec.model_validate(data)
    except ValidationError as e:
        raise SpecLoadError(f"{source}: {e}") from e


def load_spec(path: Path) -> Spec:
    return parse_yaml(path.read_text(encoding="utf-8"), source=str(path))
