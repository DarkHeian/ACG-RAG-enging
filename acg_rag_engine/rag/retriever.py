"""Retrieval extension point; no vector database is implemented in this phase."""


def retrieve(query: str, top_k: int = 5) -> list:
    """TODO: combine full-text search, vector search, and local knowledge sources."""
    _ = (query, top_k)
    return []
