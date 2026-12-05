"""Canonical provision ID (RN-303)."""

import re

_CPT = re.compile(r"\.cpt(?=\.|$)")


def canonical_id(provision_id: str) -> str:
    """RN-303: the caput has no node of its own; `CF:art5.cpt` is a synonym of `CF:art5`."""
    return _CPT.sub("", provision_id)
