"""Immutable XML values with source locations."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass(frozen=True)
class SourceSpan:
    start: int
    end: int
    line: int
    column: int
    end_line: int
    end_column: int

    def __post_init__(self) -> None:
        if self.start < 0 or self.end < self.start:
            raise ValueError("Invalid source span.")
        if min(self.line, self.column, self.end_line, self.end_column) < 0:
            raise ValueError("Invalid source location.")


@dataclass(frozen=True, kw_only=True)
class Node:
    span: SourceSpan | None = field(default=None, compare=False, repr=False)
    source: str | None = field(default=None, compare=False, repr=False)

    def to_xml(self) -> str:
        if self.source is not None:
            return self.source
        return _serialize(self)


@dataclass(frozen=True)
class Attribute:
    name: str
    value: str
    quote: str = '"'
    span: SourceSpan | None = field(default=None, compare=False, repr=False)
    source: str | None = field(default=None, compare=False, repr=False)

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise TypeError("Attribute name must be a non-empty string.")
        if not isinstance(self.value, str):
            raise TypeError("Attribute value must be a string.")
        if self.quote not in {'"', "'"}:
            raise ValueError("Attribute quote must be a single or double quote.")

    def to_xml(self) -> str:
        if self.source is not None:
            return self.source
        escaped = _escape_attribute(self.value, self.quote)
        return f"{self.name}={self.quote}{escaped}{self.quote}"


@dataclass(frozen=True)
class Text(Node):
    value: str

    def __post_init__(self) -> None:
        if not isinstance(self.value, str):
            raise TypeError("Text value must be a string.")


@dataclass(frozen=True)
class Comment(Node):
    value: str


@dataclass(frozen=True)
class ProcessingInstruction(Node):
    target: str
    data: str = ""


@dataclass(frozen=True)
class XmlDeclaration(Node):
    version: str = "1.0"
    encoding: str | None = None
    standalone: bool | None = None


@dataclass(frozen=True)
class Doctype(Node):
    name: str
    value: str


@dataclass(frozen=True)
class CDATA(Node):
    value: str


@dataclass(frozen=True)
class Element(Node):
    name: str
    attributes: tuple[Attribute, ...] = ()
    children: tuple[Node, ...] = ()
    self_closing: bool = False

    def __post_init__(self) -> None:
        if not isinstance(self.name, str) or not self.name:
            raise TypeError("Element name must be a non-empty string.")
        if not all(isinstance(attribute, Attribute) for attribute in self.attributes):
            raise TypeError("Element attributes must be Attribute values.")
        if not all(isinstance(child, Node) for child in self.children):
            raise TypeError("Element children must be XML nodes.")


@dataclass(frozen=True)
class Document(Node):
    children: tuple[Node, ...] = ()

    def __post_init__(self) -> None:
        if not all(isinstance(child, Node) for child in self.children):
            raise TypeError("Document children must be XML nodes.")

    @property
    def root(self) -> Element:
        for child in self.children:
            if isinstance(child, Element):
                return child
        raise ValueError("Document has no document element.")


def _escape_text(value: str) -> str:
    return value.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _escape_attribute(value: str, quote: str) -> str:
    escaped = _escape_text(value).replace("\r", "&#13;").replace("\n", "&#10;").replace("\t", "&#9;")
    return escaped.replace(quote, "&quot;" if quote == '"' else "&apos;")


def _serialize(node: Node) -> str:
    if isinstance(node, Document):
        return "".join(child.to_xml() for child in node.children)
    if isinstance(node, Element):
        attrs = "".join(f" {attribute.to_xml()}" for attribute in node.attributes)
        if node.self_closing and not node.children:
            return f"<{node.name}{attrs}/>"
        return f"<{node.name}{attrs}>" + "".join(child.to_xml() for child in node.children) + f"</{node.name}>"
    if isinstance(node, Text):
        return _escape_text(node.value)
    if isinstance(node, Comment):
        if "--" in node.value or node.value.endswith("-"):
            raise ValueError("XML comments cannot contain '--' or end with '-'.")
        return f"<!--{node.value}-->"
    if isinstance(node, ProcessingInstruction):
        data = f" {node.data}" if node.data else ""
        return f"<?{node.target}{data}?>"
    if isinstance(node, XmlDeclaration):
        parts = [f'version="{node.version}"']
        if node.encoding is not None:
            parts.append(f'encoding="{node.encoding}"')
        if node.standalone is not None:
            parts.append(f'standalone="{"yes" if node.standalone else "no"}"')
        return "<?xml " + " ".join(parts) + "?>"
    if isinstance(node, Doctype):
        return node.value
    if isinstance(node, CDATA):
        return "<![CDATA[" + node.value.replace("]]>", "]]]]><![CDATA[>") + "]]>"
    raise TypeError(f"Unsupported XML node type: {type(node).__name__}.")
