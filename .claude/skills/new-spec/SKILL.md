---
name: new-spec
description: Draft a new spec in specs/ for a change to Magic Table. Use when the owner wants a feature, a change in behaviour, or a backlog item turned into a spec.
---

Draft a spec. Do not write any product code.

1. Read `INTENT.md`, `specs/README.md`, `specs/TEMPLATE.md` and the parts of the code the idea touches. If the idea goes against `INTENT.md`, say so before writing.
2. Ask the owner only what you cannot find out and what would change the design. Three questions at most.
3. Take the next free number and write `specs/NNN-name.md` with `status: draft`. Interfaces are exact. Each acceptance criterion can be tested alone and has a `Check:` line. Say what happens when things go wrong.
4. Put anything undecided under Open questions, with your suggestion. Do not hide a guess in the text.
5. If it is over about 300 lines of code or five code files (docs and tests do not count), split it.
6. Add a row to the table in `specs/README.md`, run `make verify`, and show the owner the open questions. Only the owner approves.
