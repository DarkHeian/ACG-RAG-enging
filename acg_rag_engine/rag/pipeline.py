"""RAG answer-pipeline extension point."""

from .retriever import retrieve


def answer(query: str):
    """TODO: retrieve context from local knowledge and generate a grounded answer."""
    _ = retrieve(query)
    return None
