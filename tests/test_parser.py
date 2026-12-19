from dataclasses import FrozenInstanceError

import unittest

import parse_xml1
from parse_xml1 import (
    Attribute,
    CDATA,
    Comment,
    Doctype,
    Element,
    ParseError,
    ParseLimitError,
    ParseOptions,
    ProcessingInstruction,
    Text,
    XmlDeclaration,
    parse,
)


class ParserTests(unittest.TestCase):
    def test_document_nodes_and_exact_round_trip(self) -> None:
        source = '<?xml version="1.0" encoding="UTF-8"?>\n<!DOCTYPE note><!--before--><note id="a&amp;b">Hi &lt;XML&gt;<![CDATA[<raw>]]><?mark yes?></note>\n'
        document = parse(source)

        assert document.to_xml() == source
        assert isinstance(document.children[0], XmlDeclaration)
        assert isinstance(document.children[2], Doctype)
        assert isinstance(document.children[3], Comment)
        note = document.root
        assert note.name == "note"
        assert note.attributes[0].value == "a&b"
        assert isinstance(note.children[0], Text)
        assert note.children[0].value == "Hi <XML>"
        assert isinstance(note.children[1], CDATA)
        assert isinstance(note.children[2], ProcessingInstruction)
        assert note.children[2].data == "yes"

    def test_internal_entities_and_attribute_normalization(self) -> None:
        source = '<!DOCTYPE root [<!ENTITY word "world">]><root title="hello&#10;there" normalized="a\r\nb">Hello &word;!</root>'
        document = parse(source)

        assert document.root.attributes[0].value == "hello\nthere"
        assert document.root.attributes[1].value == "a b"
        assert document.root.children[0].value == "Hello world!"
        assert document.to_xml() == source

    def test_doctype_comments_do_not_declare_entities(self) -> None:
        source = '<!DOCTYPE root [<!-- <!ENTITY fake "no"> --><!ENTITY actual "yes">]><root>&actual;</root>'
        assert parse(source).root.children[0].value == "yes"

        with self.assertRaises(ParseError) as error:
            parse(source.replace("&actual;", "&fake;"))
        assert error.exception.diagnostic.code == "undefined-entity"

    def test_deep_entity_chains_raise_parse_error_before_python_recursion(self) -> None:
        depth = 2_000
        declarations = []
        for index in range(depth - 1, -1, -1):
            value = f"&e{index + 1};" if index + 1 < depth else "done"
            declarations.append(f'<!ENTITY e{index} "{value}">')
        source = f'<!DOCTYPE root [{"".join(declarations)}]><root>&e0;</root>'

        with self.assertRaises(ParseError) as error:
            parse(source)

        assert error.exception.diagnostic.code == "entity-depth-limit"

    def test_unicode_names_self_closing_and_source_spans(self) -> None:
        source = "<根><子-1 value='é'/></根>"
        document = parse(source)
        root = document.root
        child = root.children[0]

        assert root.name == "根"
        assert isinstance(child, Element)
        assert child.self_closing
        assert child.span is not None
        assert source[child.span.start:child.span.end] == "<子-1 value='é'/>"

    def test_cr_line_endings_and_attribute_separation(self) -> None:
        source = "<root>\r<child/>\r\n</root>"
        child = next(node for node in parse(source).root.children if isinstance(node, Element))
        assert child.span is not None
        assert (child.span.line, child.span.column) == (2, 1)

        with self.assertRaises(ParseError) as error:
            parse('<root a="1"b="2"/>')
        assert error.exception.diagnostic.code == "invalid-attribute"

    def test_malformed_documents_raise_diagnostic(self) -> None:
        for source, code in [
            ('<root>', 'unclosed-element'),
            ('<root></other>', 'mismatched-end-tag'),
            ("<root a='1' a='2'/>", 'duplicate-attribute'),
            ('<root>&missing;</root>', 'undefined-entity'),
            ('<root>]]></root>', 'invalid-text'),
            ('<root/> <other/>', 'multiple-roots'),
            ('<!DOCTYPE other><root/>', 'doctype-root-mismatch'),
            ('<root><?target?data?></root>', 'invalid-processing-instruction'),
            ('<root>\x00</root>', 'invalid-character'),
        ]:
            with self.subTest(source=source, code=code):
                with self.assertRaises(ParseError) as error:
                    parse(source)

                assert error.exception.diagnostic.code == code
                assert error.exception.diagnostic.span is not None

    def test_limits_fail_with_specific_diagnostics(self) -> None:
        for source, options, code in [
            ('<root/>', ParseOptions(max_characters=4), 'character-limit'),
            ('<root><child/></root>', ParseOptions(max_nesting=1), 'nesting-limit'),
            ('<root><child/></root>', ParseOptions(max_nodes=1), 'node-limit'),
            ('<!DOCTYPE r [<!ENTITY x "12345">]><r>&x;</r>', ParseOptions(max_entity_expansion=4), 'entity-expansion-limit'),
        ]:
            with self.subTest(source=source, options=options, code=code):
                with self.assertRaises(ParseLimitError) as error:
                    parse(source, options=options)

                assert error.exception.diagnostic.code == code

    def test_nodes_are_immutable_and_constructed_values_escape(self) -> None:
        node = Element("root", (Attribute("title", 'a"b'),), (Text("<&"),))

        assert node.to_xml() == '<root title="a&quot;b">&lt;&amp;</root>'
        with self.assertRaises(FrozenInstanceError):
            node.name = "changed"

    def test_api_is_typed_and_requires_string_input(self) -> None:
        assert parse_xml1.__version__ == "0.1.1"
        with self.assertRaisesRegex(TypeError, "XML source"):
            parse(12)
        with self.assertRaisesRegex(ValueError, "positive integer"):
            ParseOptions(max_nodes=0)
