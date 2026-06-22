"""Alias normalization extension point."""


def normalize_alias(text: str) -> str:
    """TODO: normalize Chinese/Japanese/English names, abbreviations, and group slang."""
    return text.strip()
