"""Bounded, source-preserving XML 1.0 parsing."""

from __future__ import annotations

import bisect
import re
from dataclasses import dataclass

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


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str
    span: SourceSpan | None = None


class ParseError(ValueError):
    def __init__(self, diagnostic: Diagnostic) -> None:
        self.diagnostic = diagnostic
        super().__init__(diagnostic.message)


class ParseLimitError(ParseError):
    pass


@dataclass(frozen=True)
class ParseOptions:
    max_characters: int = 1_000_000
    max_nodes: int = 100_000
    max_nesting: int = 128
    max_entity_expansion: int = 1_000_000

    def __post_init__(self) -> None:
        for name in ("max_characters", "max_nodes", "max_nesting", "max_entity_expansion"):
            value = getattr(self, name)
            if type(value) is not int or value < 1:
                raise ValueError(f"{name} must be a positive integer.")


_PREDEFINED_ENTITIES = {
    "amp": "&",
    "lt": "<",
    "gt": ">",
    "apos": "'",
    "quot": '"',
}
_MAX_ENTITY_DEPTH = 64


def _is_xml_char(char: str) -> bool:
    value = ord(char)
    return value in (0x9, 0xA, 0xD) or 0x20 <= value <= 0xD7FF or 0xE000 <= value <= 0xFFFD or 0x10000 <= value <= 0x10FFFF


def _is_name_start(char: str) -> bool:
    value = ord(char)
    return (
        char in ":_" or "A" <= char <= "Z" or "a" <= char <= "z"
        or 0xC0 <= value <= 0xD6 or 0xD8 <= value <= 0xF6
        or 0xF8 <= value <= 0x2FF or 0x370 <= value <= 0x37D
        or 0x37F <= value <= 0x1FFF or 0x200C <= value <= 0x200D
        or 0x2070 <= value <= 0x218F or 0x2C00 <= value <= 0x2FEF
        or 0x3001 <= value <= 0xD7FF or 0xF900 <= value <= 0xFDCF
        or 0xFDF0 <= value <= 0xFFFD or 0x10000 <= value <= 0xEFFFF
    )


def _is_name_char(char: str) -> bool:
    value = ord(char)
    return (
        _is_name_start(char) or char in "-." or "0" <= char <= "9"
        or value == 0xB7 or 0x0300 <= value <= 0x036F or 0x203F <= value <= 0x2040
    )


def _valid_xml_character(value: int) -> bool:
    if value > 0x10FFFF:
        return False
    return value in (0x9, 0xA, 0xD) or 0x20 <= value <= 0xD7FF or 0xE000 <= value <= 0xFFFD or 0x10000 <= value <= 0x10FFFF


class _Parser:
    def __init__(self, source: str, options: ParseOptions) -> None:
        self.source = source
        self.options = options
        self.position = 1 if source.startswith("\ufeff") else 0
        self.node_count = 0
        self.expanded_characters = 0
        self.entities = dict(_PREDEFINED_ENTITIES)
        self.line_starts = [0]
        index = 0
        while index < len(source):
            if source[index] == "\r":
                index += 2 if index + 1 < len(source) and source[index + 1] == "\n" else 1
                self.line_starts.append(index)
            elif source[index] == "\n":
                index += 1
                self.line_starts.append(index)
            else:
                index += 1

    def span(self, start: int, end: int) -> SourceSpan:
        start_line_index = bisect.bisect_right(self.line_starts, start) - 1
        end_line_index = bisect.bisect_right(self.line_starts, end) - 1
        return SourceSpan(
            start,
            end,
            start_line_index + 1,
            start - self.line_starts[start_line_index] + 1,
            end_line_index + 1,
            end - self.line_starts[end_line_index] + 1,
        )

    def fail(self, code: str, message: str, start: int | None = None, end: int | None = None) -> None:
        offset = self.position if start is None else start
        diagnostic = Diagnostic(code, message, self.span(offset, offset if end is None else end))
        error = ParseLimitError if code.endswith("-limit") else ParseError
        raise error(diagnostic)

    def add_node(self, node: Node) -> Node:
        self.node_count += 1
        if self.node_count > self.options.max_nodes:
            self.fail("node-limit", "XML node limit exceeded.")
        return node

    def whitespace(self) -> None:
        while self.position < len(self.source) and self.source[self.position] in " \t\r\n":
            self.position += 1

    def read_name(self) -> str:
        start = self.position
        if start >= len(self.source) or not _is_name_start(self.source[start]):
            self.fail("invalid-name", "Expected an XML name.")
        self.position += 1
        while self.position < len(self.source) and _is_name_char(self.source[self.position]):
            self.position += 1
        return self.source[start:self.position]

    def read_name_from(self, text: str, index: int) -> tuple[str, int]:
        if index >= len(text) or not _is_name_start(text[index]):
            self.fail("invalid-doctype", "Document type must begin with a root element name.")
        end = index + 1
        while end < len(text) and _is_name_char(text[end]):
            end += 1
        return text[index:end], end

    def decode(self, raw: str, *, attribute: bool = False, stack: tuple[str, ...] = ()) -> str:
        output: list[str] = []
        index = 0
        while index < len(raw):
            char = raw[index]
            if char != "&":
                if char == "<" and attribute:
                    self.fail("invalid-attribute", "Attribute values cannot contain '<'.")
                if attribute and char == "\r":
                    if index + 1 < len(raw) and raw[index + 1] == "\n":
                        index += 1
                    output.append(" ")
                elif attribute and char in "\t\n":
                    output.append(" ")
                elif char == "\r":
                    if index + 1 < len(raw) and raw[index + 1] == "\n":
                        index += 1
                    output.append("\n")
                else:
                    output.append(char)
                index += 1
                continue
            semicolon = raw.find(";", index + 1)
            if semicolon < 0:
                self.fail("invalid-reference", "Entity references must end with ';'.")
            reference = raw[index + 1:semicolon]
            if reference.startswith("#x"):
                try:
                    codepoint = int(reference[2:], 16)
                except ValueError:
                    self.fail("invalid-character-reference", "Invalid hexadecimal character reference.")
                if not _valid_xml_character(codepoint):
                    self.fail("invalid-character-reference", "Character reference is not an XML 1.0 character.")
                value = chr(codepoint)
            elif reference.startswith("#"):
                try:
                    codepoint = int(reference[1:], 10)
                except ValueError:
                    self.fail("invalid-character-reference", "Invalid decimal character reference.")
                if not _valid_xml_character(codepoint):
                    self.fail("invalid-character-reference", "Character reference is not an XML 1.0 character.")
                value = chr(codepoint)
            else:
                if not reference or not _is_name_start(reference[0]) or not all(_is_name_char(item) for item in reference[1:]):
                    self.fail("invalid-reference", "Invalid general entity reference.")
                if reference not in self.entities:
                    self.fail("undefined-entity", f"Entity '&{reference};' is not declared.")
                if reference in stack:
                    self.fail("recursive-entity", f"Entity '&{reference};' references itself.")
                if reference in _PREDEFINED_ENTITIES:
                    value = self.entities[reference]
                else:
                    if len(stack) >= _MAX_ENTITY_DEPTH:
                        self.fail("entity-depth-limit", "XML entity nesting limit exceeded.")
                    value = self.decode(self.entities[reference], attribute=attribute, stack=stack + (reference,))
                self.expanded_characters += len(value)
                if self.expanded_characters > self.options.max_entity_expansion:
                    self.fail("entity-expansion-limit", "XML entity expansion limit exceeded.")
            output.append(value)
            index = semicolon + 1
        return "".join(output)

    def parse_xml_declaration(self) -> XmlDeclaration:
        start = self.position
        end = self.source.find("?>", start + 5)
        if end < 0:
            self.fail("unterminated-declaration", "XML declaration is not closed.")
        raw = self.source[start:end + 2]
        pattern = re.compile(
            r"""<\?xml\s+version\s*=\s*(["'])1\.0\1"""
            r"""(?:\s+encoding\s*=\s*(["'])([A-Za-z][A-Za-z0-9._-]*)\2)?"""
            r"""(?:\s+standalone\s*=\s*(["'])(yes|no)\4)?\s*\?>\Z"""
        )
        match = pattern.fullmatch(raw)
        if match is None:
            self.fail("invalid-declaration", "Only a valid XML 1.0 declaration is supported.", start, end + 2)
        self.position = end + 2
        return self.add_node(XmlDeclaration(
            version="1.0",
            encoding=match.group(3),
            standalone=None if match.group(5) is None else match.group(5) == "yes",
            span=self.span(start, self.position),
            source=raw,
        ))

    def parse_comment(self) -> Comment:
        start = self.position
        end = self.source.find("-->", start + 4)
        if end < 0:
            self.fail("unterminated-comment", "XML comment is not closed.")
        value = self.source[start + 4:end]
        if "--" in value:
            self.fail("invalid-comment", "XML comments cannot contain '--'.", start, end + 3)
        self.position = end + 3
        return self.add_node(Comment(value, span=self.span(start, self.position), source=self.source[start:self.position]))

    def parse_pi(self) -> ProcessingInstruction:
        start = self.position
        self.position += 2
        target = self.read_name()
        if target.casefold() == "xml":
            self.fail("reserved-pi-target", "The processing-instruction target 'xml' is reserved.", start, self.position)
        if self.source.startswith("?>", self.position):
            end = self.position
            data = ""
        elif self.position < len(self.source) and self.source[self.position] in " \t\r\n":
            end = self.source.find("?>", self.position)
            data = "" if end < 0 else self.source[self.position:end].lstrip(" \t\r\n")
        else:
            self.fail("invalid-processing-instruction", "Processing-instruction target must be followed by whitespace or '?>'.")
        if end < 0:
            self.fail("unterminated-processing-instruction", "Processing instruction is not closed.")
        self.position = end + 2
        return self.add_node(ProcessingInstruction(target, data, span=self.span(start, self.position), source=self.source[start:self.position]))

    def parse_doctype(self) -> Doctype:
        start = self.position
        self.position += len("<!DOCTYPE")
        quote: str | None = None
        subset_depth = 0
        while self.position < len(self.source):
            if subset_depth and self.source.startswith("<!--", self.position):
                comment_end = self.source.find("-->", self.position + 4)
                if comment_end < 0:
                    self.fail("unterminated-comment", "XML comment in document type is not closed.")
                self.position = comment_end + 3
                continue
            char = self.source[self.position]
            if quote is not None:
                if char == quote:
                    quote = None
            elif char in "\"'":
                quote = char
            elif char == "[":
                subset_depth += 1
            elif char == "]" and subset_depth:
                subset_depth -= 1
            elif char == ">" and subset_depth == 0:
                self.position += 1
                break
            self.position += 1
        else:
            self.fail("unterminated-doctype", "Document type declaration is not closed.")
        raw = self.source[start:self.position]
        content = raw[len("<!DOCTYPE"):-1].strip()
        name, name_end = self.read_name_from(content, 0)
        rest = content[name_end:].strip()
        if rest and not rest.startswith(("[", "SYSTEM", "PUBLIC")):
            self.fail("invalid-doctype", "Invalid document type declaration.", start, self.position)
        if "[" in rest:
            subset_start = content.find("[", name_end)
            subset_end = content.rfind("]")
            if subset_end < subset_start:
                self.fail("invalid-doctype", "Unclosed internal subset.", start, self.position)
            self.read_entity_declarations(content[subset_start + 1:subset_end])
        return self.add_node(Doctype(name, raw, span=self.span(start, self.position), source=raw))

    def read_entity_declarations(self, subset: str) -> None:
        position = 0
        while position < len(subset):
            if subset.startswith("<!--", position):
                end = subset.find("-->", position + 4)
                if end < 0:
                    self.fail("invalid-doctype", "Unclosed comment in internal subset.")
                position = end + 3
                continue
            if not subset.startswith("<!ENTITY", position):
                if subset.startswith("<!", position):
                    position = self._declaration_end(subset, position)
                else:
                    position += 1
                continue
            index = position + len("<!ENTITY")
            if index < len(subset) and subset[index] not in " \t\r\n":
                position = self._declaration_end(subset, position)
                continue
            while index < len(subset) and subset[index] in " \t\r\n":
                index += 1
            parameter = index < len(subset) and subset[index] == "%"
            if parameter:
                index += 1
                while index < len(subset) and subset[index] in " \t\r\n":
                    index += 1
            if index >= len(subset) or not _is_name_start(subset[index]):
                position = index + 1
                continue
            name_start = index
            index += 1
            while index < len(subset) and _is_name_char(subset[index]):
                index += 1
            name = subset[name_start:index]
            while index < len(subset) and subset[index] in " \t\r\n":
                index += 1
            if index >= len(subset) or subset[index] not in "\"'":
                position = self._declaration_end(subset, position)
                continue
            quote = subset[index]
            value_start = index + 1
            value_end = subset.find(quote, value_start)
            if value_end < 0:
                self.fail("invalid-doctype", "Unclosed entity declaration.")
            end = self._declaration_end(subset, position) - 1
            if not parameter:
                self.entities.setdefault(name, subset[value_start:value_end])
            position = end + 1

    def _declaration_end(self, text: str, start: int) -> int:
        quote: str | None = None
        position = start
        while position < len(text):
            char = text[position]
            if quote is not None:
                if char == quote:
                    quote = None
            elif char in "\"'":
                quote = char
            elif char == ">":
                return position + 1
            position += 1
        self.fail("invalid-doctype", "Unclosed declaration in internal subset.")
        return len(text)

    def parse_element(self, depth: int) -> Element:
        start = self.position
        self.position += 1
        name = self.read_name()
        if depth > self.options.max_nesting:
            self.fail("nesting-limit", "XML nesting limit exceeded.", start, self.position)
        attributes: list[Attribute] = []
        seen_attributes: set[str] = set()
        self_closing = False
        while True:
            whitespace_start = self.position
            self.whitespace()
            separated = self.position > whitespace_start
            if self.source.startswith("/>", self.position):
                self.position += 2
                self_closing = True
                break
            if self.position < len(self.source) and self.source[self.position] == ">":
                self.position += 1
                break
            if seen_attributes and not separated:
                self.fail("invalid-attribute", "Attributes must be separated by XML whitespace.")
            if self.position >= len(self.source):
                self.fail("unterminated-element", f"Start tag <{name}> is not closed.", start)
            attribute_start = self.position
            attribute_name = self.read_name()
            if attribute_name in seen_attributes:
                self.fail("duplicate-attribute", f"Attribute {attribute_name!r} is repeated.", attribute_start, self.position)
            seen_attributes.add(attribute_name)
            self.whitespace()
            if self.position >= len(self.source) or self.source[self.position] != "=":
                self.fail("invalid-attribute", "Expected '=' after attribute name.")
            self.position += 1
            self.whitespace()
            if self.position >= len(self.source) or self.source[self.position] not in "\"'":
                self.fail("invalid-attribute", "Attribute values must be quoted.")
            quote = self.source[self.position]
            self.position += 1
            value_start = self.position
            value_end = self.source.find(quote, value_start)
            if value_end < 0:
                self.fail("unterminated-attribute", f"Attribute {attribute_name!r} is not closed.", attribute_start)
            raw_value = self.source[value_start:value_end]
            value = self.decode(raw_value, attribute=True)
            self.position = value_end + 1
            attributes.append(Attribute(
                attribute_name,
                value,
                quote,
                span=self.span(attribute_start, self.position),
                source=self.source[attribute_start:self.position],
            ))
        children: list[Node] = []
        if not self_closing:
            while True:
                if self.position >= len(self.source):
                    self.fail("unclosed-element", f"Element <{name}> is not closed.", start)
                if self.source.startswith("</", self.position):
                    self.position += 2
                    close_start = self.position
                    close_name = self.read_name()
                    self.whitespace()
                    if self.position >= len(self.source) or self.source[self.position] != ">":
                        self.fail("invalid-end-tag", "End tag must end with '>'.", close_start)
                    self.position += 1
                    if close_name != name:
                        self.fail("mismatched-end-tag", f"Expected </{name}> but found </{close_name}>.", close_start, self.position)
                    break
                if self.source.startswith("<!--", self.position):
                    children.append(self.parse_comment())
                elif self.source.startswith("<![CDATA[", self.position):
                    children.append(self.parse_cdata())
                elif self.source.startswith("<?", self.position):
                    children.append(self.parse_pi())
                elif self.source.startswith("<!", self.position):
                    self.fail("unsupported-markup", "Unsupported markup declaration inside an element.")
                elif self.source.startswith("<", self.position):
                    children.append(self.parse_element(depth + 1))
                else:
                    children.append(self.parse_text())
        return self.add_node(Element(
            name,
            tuple(attributes),
            tuple(children),
            self_closing,
            span=self.span(start, self.position),
            source=self.source[start:self.position],
        ))

    def parse_cdata(self) -> CDATA:
        start = self.position
        end = self.source.find("]]>", start + 9)
        if end < 0:
            self.fail("unterminated-cdata", "CDATA section is not closed.")
        value = self.source[start + 9:end].replace("\r\n", "\n").replace("\r", "\n")
        self.position = end + 3
        return self.add_node(CDATA(value, span=self.span(start, self.position), source=self.source[start:self.position]))

    def parse_text(self) -> Text:
        start = self.position
        end = self.source.find("<", start)
        if end < 0:
            end = len(self.source)
        raw = self.source[start:end]
        if "]]>" in raw:
            self.fail("invalid-text", "The sequence ']]>' is not allowed in XML character data.", start, start + raw.index("]]>") + 3)
        value = self.decode(raw)
        self.position = end
        return self.add_node(Text(value, span=self.span(start, end), source=raw))

    def parse_misc(self, *, allow_doctype: bool) -> list[Node]:
        nodes: list[Node] = []
        while self.position < len(self.source):
            start = self.position
            self.whitespace()
            if self.position > start:
                whitespace = self.source[start:self.position]
                nodes.append(self.add_node(Text(whitespace, span=self.span(start, self.position), source=whitespace)))
            if self.source.startswith("<!--", self.position):
                nodes.append(self.parse_comment())
            elif self.source.startswith("<?", self.position):
                nodes.append(self.parse_pi())
            elif allow_doctype and self.source.startswith("<!DOCTYPE", self.position):
                if any(isinstance(node, Doctype) for node in nodes):
                    self.fail("duplicate-doctype", "An XML document can contain only one document type declaration.")
                nodes.append(self.parse_doctype())
            else:
                break
        return nodes

    def parse(self) -> Document:
        if len(self.source) > self.options.max_characters:
            self.fail("character-limit", "XML character limit exceeded.", 0, len(self.source))
        for index, char in enumerate(self.source):
            if not _is_xml_char(char):
                self.fail("invalid-character", "Input contains a character that is not allowed by XML 1.0.", index, index + 1)

        children: list[Node] = []
        if self.source.startswith("<?xml", self.position):
            boundary = self.position + 5
            if boundary < len(self.source) and self.source[boundary] in " \t\r\n":
                children.append(self.parse_xml_declaration())
        children.extend(self.parse_misc(allow_doctype=True))
        if self.position >= len(self.source) or self.source[self.position] != "<" or self.source.startswith(("</", "<!", "<?"), self.position):
            self.fail("missing-root", "XML document must contain exactly one document element.")
        root = self.parse_element(1)
        doctype = next((node for node in children if isinstance(node, Doctype)), None)
        if doctype is not None and doctype.name != root.name:
            self.fail("doctype-root-mismatch", "Document type name must match the document element name.", root.span.start if root.span else 0)
        children.append(root)
        children.extend(self.parse_misc(allow_doctype=False))
        if self.position != len(self.source):
            if self.source[self.position] == "<" and not self.source.startswith(("</", "<!", "<?"), self.position):
                self.fail("multiple-roots", "XML document may contain only one document element.")
            self.fail("invalid-trailing-content", "Unexpected content after the document element.")
        return Document(tuple(children), span=self.span(0, len(self.source)), source=self.source)


def parse(source: str, *, options: ParseOptions | None = None) -> Document:
    """Parse one well-formed XML 1.0 document into immutable values."""
    if not isinstance(source, str):
        raise TypeError("XML source must be a string.")
    if options is None:
        options = ParseOptions()
    elif not isinstance(options, ParseOptions):
        raise TypeError("options must be a ParseOptions value.")
    return _Parser(source, options).parse()
