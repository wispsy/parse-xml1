"""Source-preserving XML 1.0 parsing and immutable typed values."""

from .nodes import (
    Attribute,
    CDATA,
    Comment,
    Document,
    Doctype,
    Element,
    Node,
    ProcessingInstruction,
    SourceSpan,
    Text,
    XmlDeclaration,
)
from .parser import Diagnostic, ParseError, ParseLimitError, ParseOptions, parse

__version__ = "0.1.0"

__all__ = [
    "Attribute",
    "CDATA",
    "Comment",
    "Diagnostic",
    "Document",
    "Doctype",
    "Element",
    "Node",
    "ParseError",
    "ParseLimitError",
    "ParseOptions",
    "ProcessingInstruction",
    "SourceSpan",
    "Text",
    "XmlDeclaration",
    "__version__",
    "parse",
]
