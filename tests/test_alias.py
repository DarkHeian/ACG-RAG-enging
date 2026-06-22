from acg_rag_engine.alias import normalize_alias, resolve_alias


def test_alias_placeholders_are_safe() -> None:
    assert normalize_alias("  千恋万花  ") == "千恋万花"
    assert resolve_alias("千恋") == []
