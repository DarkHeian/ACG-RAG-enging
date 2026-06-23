from acg_rag_engine.config.settings import Settings


def test_planner_web_search_defaults(monkeypatch) -> None:
    monkeypatch.delenv("MIMO_WEB_MAX_KEYWORD", raising=False)
    monkeypatch.delenv("MIMO_WEB_RESULT_LIMIT", raising=False)

    settings = Settings()

    assert settings.mimo_web_max_keyword == 4
    assert settings.mimo_web_result_limit == 3
