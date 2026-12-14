# parse-xml1

A source-preserving XML 1.0 parser for Python 3.14+, with no runtime
dependencies.

## Quickstart

```sh
python -m pip install parse-xml1
```

Or in a compatible [evok](https://github.com/wispsy/evok) project:

```sh
ev add parse-xml1
ev install
```

```python
from parse_xml1 import Element, Text, parse

document = parse('<?xml version="1.0"?><greeting lang="en">Hello, XML!</greeting>')
greeting = document.root
assert isinstance(greeting, Element)
assert greeting.name == "greeting"
assert greeting.attributes[0].value == "en"
assert isinstance(greeting.children[0], Text)
assert greeting.to_xml() == '<greeting lang="en">Hello, XML!</greeting>'
```

The immutable document tree retains the exact original source, including
declarations, comments, processing instructions, CDATA sections, whitespace,
and entity references. Parsed text and attribute values expose their expanded
XML 1.0 values. Internal general entities are supported; external entities and
external DTD subsets are never fetched. Parsing has configurable character,
node, nesting, and entity-expansion limits.

See the [API contract](https://github.com/wispsy/parse-xml1/blob/main/docs/api.md) for node types, source spans, limits, and
entity handling.

See [verification](https://github.com/wispsy/parse-xml1/blob/main/docs/native-toolchain.md) and [release setup](https://github.com/wispsy/parse-xml1/blob/main/docs/releasing.md).
