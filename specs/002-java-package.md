---
id: "002-java-package"
title: "Move our Java into com.dnabusleyllc.magictable"
version: 1
status: draft
depends_on:
  - "000-baseline"
produces: []
touches:
  - "src/Duel.java"
  - "src/forge/ai/ClaudeController.java"
  - "src/com/dnabusleyllc/magictable/Duel.java"
  - "src/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.py"
  - "tools/build_runtime.py"
  - "tools/sync_patch.py"
  - "Makefile"
  - "runtime.zip"
  - "THIRD-PARTY.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 002: Move our Java into com.dnabusleyllc.magictable

## 1. Purpose

`Duel` has no package, and `ClaudeController` sits inside Forge's `forge.ai`. The owner holds `dnabusleyllc.com`, so our classes take the usual reversed domain name. Nothing about play changes.

This is over the five code file limit. It is one rename, and splitting it would leave a build that does not work.

## 2. Non-goals

- Maven, Gradle, or a `src/main/java` layout.
- Renaming or splitting classes, or reformatting code.
- Moving Forge's own classes, or anything in `stubs/`. The stubs stand in for other people's libraries and need their names.
- Any change in behaviour, including the hand leak.

## 3. Interfaces

| Class | Now | After |
| --- | --- | --- |
| `Duel` | `src/Duel.java`, no package | `src/com/dnabusleyllc/magictable/Duel.java` |
| `ClaudeController` | `src/forge/ai/ClaudeController.java`, `forge.ai` | `src/com/dnabusleyllc/magictable/ClaudeController.java` |

Both declare `package com.dnabusleyllc.magictable;`. The main class is `com.dnabusleyllc.magictable.Duel`.

In the patch, the controller is added at `forge-ai/src/main/java/com/dnabusleyllc/magictable/ClaudeController.java`.

## 4. Behavior

- `ClaudeController` imports `forge.ai.*`.
- `AiController`, `AiCostDecision` and `ComputerUtilCost` in the patch import `ClaudeController`. What they call from another package becomes public: `paying` and `chooseCounterCard`.
- `runtime.zip` is rebuilt with `tools/build_runtime.py`, which needs a Forge checkout. Without one, the builder stops.
- `specs/000-baseline.md` lists the new paths, or `make verify` fails.

## 5. Acceptance criteria

- **AC-1** Each Java file under `src/` declares the package that matches its folder.
  Check: tests/test_safety.py::Sources.test_packages_match_folders
- **AC-2** The table is started as `com.dnabusleyllc.magictable.Duel`.
  Check: tests/test_safety.py::Sources.test_main_class
- **AC-3** `runtime.zip` holds both classes under `app/com/dnabusleyllc/magictable/`, and no `app/Duel.class` or `app/forge/ai/ClaudeController.class`.
  Check: tests/test_safety.py::Unpacking.test_shipped_archive_is_safe
- **AC-4** The patch holds the same controller as the source, at the new path.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-5** The archive builds from a clean Forge checkout.
  Check: manual: run `make runtime FORGE=/path/to/forge` with Java 21 on PATH, and see that it writes the archive.
- **AC-6** A game between two AI pilots finishes.
  Check: manual: run `make smoke` and see a winner, not void.
- **AC-7** A game that uses `ClaudeController` for both seats finishes. `make smoke` does not load it.
  Check: manual: run `python3 table.py decks/red.txt decks/auras.txt --fuzz` and see `GAME OVER` in that game's `result.txt`.

## 6. Context files

- `src/forge-changes.patch`, `tools/build_runtime.py` and `tools/sync_patch.py`: how our Java gets into the archive.
- `docs/adr/0003-ship-the-engine-as-one-archive.md`: each rebuild adds about 30 MB to history.

## 7. Open questions

1. Should the hand leak fix share this archive rebuild? Suggested: yes. Write it as its own spec, build both, and rebuild `runtime.zip` once.
