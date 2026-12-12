"""Approximate token counting.

PROPOSED default: regex word/punctuation count. It is an approximation and is
NOT identical to any OpenAI tokenizer. Chunkers accept any ``Callable[[str], int]``
so Account 1 / the embedding provider can inject an exact tokenizer.
"""
import re
from typing import Callable

TokenCounter = Callable[[str], int]
_TOKEN_RE = re.compile(r"\w+|[^\w\s]", re.UNICODE)


def count_tokens(text: str) -> int:
    return len(_TOKEN_RE.findall(text))
