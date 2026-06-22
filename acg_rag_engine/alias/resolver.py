"""Alias resolution extension point."""

from .normalizer import normalize_alias


def resolve_alias(query: str) -> list:
    """TODO: resolve names, abbreviations, and community slang against a local alias index."""
    _ = normalize_alias(query)
    return []
