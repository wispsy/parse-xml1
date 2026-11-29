# API

## Parsing

`parse(source, *, options=None)` accepts a Python string containing one
well-formed XML 1.0 document and returns an immutable `Document`.
`ParseOptions` configures maximum source characters, tree nodes, element
nesting, and expanded entity characters. A `ParseError` reports a diagnostic
code, message, and source span; limit failures are `ParseLimitError` values.

The parser recognizes XML declarations, one document element, document type
declarations, elements, attributes, text, comments, processing instructions,
CDATA sections, and XML character/entity references. It does not validate
against a DTD, load external subsets, or resolve external entities. Internal
general entities declared in the document's internal subset are expanded under
the configured entity-expansion limit and a fixed 64-level nesting limit.
Exceeding either limit raises `ParseLimitError`.

## Values and source

All tree values are frozen dataclasses. `Document.root` returns its document
element. `Element` contains an immutable tuple of `Attribute` values and an
immutable tuple of child nodes. `Text.value` and `Attribute.value` contain
parsed values; `Node.source` retains the exact lexical slice when parsed.
`SourceSpan` contains zero-based, end-exclusive Python string offsets and
one-based line and column locations.

`Node.to_xml()` returns the original source for parsed values. Nodes created
directly serialize their typed values with XML escaping.

## Limits

The default `ParseOptions` limits are 1,000,000 input characters, 100,000
nodes, 128 nested elements, and 1,000,000 expanded entity characters. Set
explicit positive integer values to tune these bounds for trusted workloads.
