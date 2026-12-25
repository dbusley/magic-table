---
id: "002-java-package"
title: "Move our Java into com.dnabusleyllc.magictable"
version: 3
status: implemented
depends_on:
  - "000-baseline"
  - "003-gradle-build"
  - "004-hand-leak"
produces: []
touches:
  - "src/Duel.java"
  - "src/forge/ai/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.py"
  - "tools/build_runtime.py"
  - "tools/sync_patch.py"
  - "build.gradle.kts"
  - "runtime.zip"
  - "THIRD-PARTY.md"
  - "docs/ARCHITECTURE.md"
  - "specs/000-baseline.md"
---

# Spec 002: Move our Java into com.dnabusleyllc.magictable

## 1. Purpose

`Duel` has no package, and `ClaudeController` sits inside Forge's `forge.ai`. The owner holds `dnabusleyllc.com`, so our classes take the usual reversed domain name. The files move once, straight to `src/main/java`. Nothing about play changes.

This spec is built last of three, after 004 and 003, and rebuilds `runtime.zip` once for all of them. It is over the five code file limit. It is one rename, and splitting it would leave a build that does not work.

## 2. Non-goals

- Any other change to the Gradle build. Spec 003 sets it up.
- Renaming or splitting classes, or reformatting code.
- Moving Forge's own classes, or anything in `stubs/`. The stubs stand in for other people's libraries and need their names.
- Any change in behaviour, including the hand leak, which spec 004 fixes.

## 3. Interfaces

| Class | Now | After |
| --- | --- | --- |
| `Duel` | `src/Duel.java`, no package | `src/main/java/com/dnabusleyllc/magictable/Duel.java` |
| `ClaudeController` | `src/forge/ai/ClaudeController.java`, `forge.ai` | `src/main/java/com/dnabusleyllc/magictable/ClaudeController.java` |

Both declare `package com.dnabusleyllc.magictable;`. The main class is `com.dnabusleyllc.magictable.Duel`.

`build.gradle.kts` loses its `sourceSets` line, because `src/main/java` is the default. `src/forge-changes.patch` and `stubs/` stay where they are.

In the patch, the controller is added at `forge-ai/src/main/java/com/dnabusleyllc/magictable/ClaudeController.java`.

## 4. Behavior

- `ClaudeController` imports `forge.ai.*`.
- `AiController`, `AiCostDecision` and `ComputerUtilCost` in the patch import `ClaudeController`. What they call from another package becomes public: `paying` and `chooseCounterCard`.
- `runtime.zip` is rebuilt once, with `make runtime`, after the Java is final. It then holds this rename, the leak fix from spec 004, and the jars from spec 003. The first time, this downloads Forge (see spec 003). If that fails and the owner has no checkout for `FORGE`, the builder stops.
- The new archive is committed on the same branch as the rename. `runtime.py` starts the new class name, which the old archive does not have, so no game starts until the archive is rebuilt. `make java` is not enough: the patched Forge classes also have to be compiled against the new name.
- The next run after the rebuild replaces `runtime/`. Do not rebuild during a game or a benchmark.
- `specs/000-baseline.md` lists the new paths, or `make verify` fails.

## 5. Acceptance criteria

- **AC-1** Each Java file under `src/main/java` declares the package that matches its folder.
  Check: tests/test_safety.py::Sources.test_packages_match_folders
- **AC-2** The table is started as `com.dnabusleyllc.magictable.Duel`.
  Check: tests/test_safety.py::Sources.test_main_class
- **AC-3** `runtime.zip` holds both classes under `app/com/dnabusleyllc/magictable/`, and no `app/Duel.class` or `app/forge/ai/ClaudeController.class`.
  Check: tests/test_safety.py::Unpacking.test_shipped_archive_is_safe
- **AC-4** `runtime.zip` holds the five jars from spec 003 and no `app/org/apache/commons/lang3/Strings.class`.
  Check: tests/test_safety.py::Unpacking.test_shipped_jars
- **AC-5** The patch holds the same controller as the source, at the new path.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-6** The archive builds from the pinned Forge commit.
  Check: manual: run `make runtime` with Java 21 on PATH and `JAVA_HOME` set to it. See it fetch Forge, or find it in `build/forge`, and write the archive.
- **AC-7** A game between two AI pilots finishes.
  Check: manual: run `make smoke` and see a winner, not void.
- **AC-8** The shipped archive has the leak fix.
  Check: manual: after the rebuild, without running `make java`, repeat the Blackmail check from spec 004.
- **AC-9** A game that uses `ClaudeController` for both seats finishes. `make smoke` does not load it.
  Check: manual: run `python3 table.py decks/red.txt decks/auras.txt --fuzz` and see `GAME OVER` in that game's `result.txt`.

## 6. Context files

- `src/forge-changes.patch`, `tools/build_runtime.py` and `tools/sync_patch.py`: how our Java gets into the archive.
- `specs/003-gradle-build.md` and `specs/004-hand-leak.md`: what else goes into this rebuild.
- `docs/adr/0003-ship-the-engine-as-one-archive.md`: each rebuild adds about 30 MB to history.

## 7. Open questions

None
