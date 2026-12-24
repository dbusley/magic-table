# ADR 0003: Ship the engine as one archive

Date: 2026-12-24
Status: accepted

## Context

The compiled engine and card data are about 38,000 files. Building them needs a Forge checkout and a JDK.

## Decision

Commit one `runtime.zip` and unpack it on first run. `tools/build_runtime.py` rebuilds it from a pinned Forge commit, the patch and the stubs, and gives the same bytes each time.

## Consequences

Cloning is quick and the first game needs only Java and Python. Each rebuild adds about 30 MB to the git history, so batch Java changes. The archive holds card text that belongs to Wizards of the Coast. If that becomes a problem, download it from Forge at setup instead.
