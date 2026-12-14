# Verification

Run `python scripts/verify.py` from a clean checkout with CPython 3.14.
It verifies the locked evok environment, checks and tests with peaches,
and builds and independently installs both distributions.

Dispatch **CI 🍑** manually on GitHub. On GitLab, start a branch pipeline in
the UI and play **CI 🍑**. Pushes and pull requests do not start jobs.
PyPI publication is a separate GitHub dispatch with upload off by default.
