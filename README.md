<table>
  <tr>
    <td valign="middle">
      <img src="https://raw.githubusercontent.com/wispsy/parse-xml1/main/docs/assets/parse-xml1-avatar.png" width="75" alt="parse-xml1 mark" />
    </td>
    <td valign="middle">
      <h1>parse-xml1</h1>
      <a href="https://github.com/wispsy/parse-xml1/actions/workflows/checks.yaml"><img src="https://img.shields.io/badge/CI%20%F0%9F%8D%91-private-blue" alt="CI 🍑 | private" /></a>
      <a href="https://pypi.org/project/parse-xml1/"><img src="https://img.shields.io/pypi/v/parse-xml1" alt="pypi | version" /></a>
      <a href="#quickstart"><img src="https://img.shields.io/badge/python-3.14%2B-blue" alt="python | 3.14+" /></a>
    </td>
  </tr>
</table>

A source-preserving XML 1.0 parser for Python 3.14+, with no runtime
dependencies.

## Quickstart

```sh
python -m pip install parse-xml1
```

Or in a compatible [Evok](https://github.com/wispsy/evok) project:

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
