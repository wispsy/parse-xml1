# Releasing

Releases are published to the `parse-xml1` project on PyPI when a `v*` tag is
pushed. The workflow verifies that the tag matches the package version, that
the tagged commit is on `main`, and that the wheel and source archive pass the
distribution checks before publishing through PyPI Trusted Publishing.

## Maintainer setup

Before the first release:

1. In GitHub, create or configure the `pypi` Actions environment. The workflow
   uses this environment for the publish job; no environment secrets or
   variables are required.
2. In the PyPI `parse-xml1` project settings, add a Trusted Publisher with
   owner `wispsy`, repository `parse-xml1`, workflow filename `release.yaml`,
   and GitHub environment `pypi`.

The publisher uses GitHub's OIDC identity and does not require a PyPI API token
or repository secret.
