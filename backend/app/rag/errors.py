"""COGNEXA RAG typed errors. Parsers never swallow failures silently."""


class RagError(Exception):
    """Base class for all COGNEXA RAG errors."""


class UnsupportedFormatError(RagError):
    pass


class ParsingError(RagError):
    pass


class ValidationError_(RagError):
    """File / input validation failure (size, empty, bad content)."""


class EmbeddingError(RagError):
    pass


class EmbeddingDimensionError(EmbeddingError):
    pass


class IndexConfigError(RagError):
    """Qdrant collection missing/incompatible (wrong dimension, missing sparse vector, ...)."""
