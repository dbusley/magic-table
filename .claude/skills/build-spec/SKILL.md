---
name: build-spec
description: Implement one approved spec from specs/ in Magic Table, following AGENT_PROTOCOL.md. Use when the owner asks to build or implement a spec by number or name.
disable-model-invocation: true
---

Build the spec named in: $ARGUMENTS

1. Open `specs/` and find it. If `status` is not `approved`, stop and say so. Do not approve it yourself. If a spec in its `depends_on` is not `implemented`, stop and name it: the spec has to wait.
2. Read the spec, its Context files, and `AGENT_PROTOCOL.md`. If anything is unclear or does not match the code, follow rule 8 now, before writing code.
3. Start from a clean `main` and make the branch `spec/ID`.
4. Write the tests from the `Check:` lines first and see them fail. Then write the code.
5. Run `make verify` until it passes, five attempts at most. If you changed Java, run `make java` and `make smoke`, and tell the owner that `runtime.zip` needs rebuilding.
6. Update `README.md` and `docs/ARCHITECTURE.md` if they are now wrong.
7. Commit on the branch. Leave `status` as it is. Report each criterion with how it was checked, the manual checks still to do, and anything tested only with a stand-in model.
