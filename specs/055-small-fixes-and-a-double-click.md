---
id: "055-small-fixes-and-a-double-click"
title: "Three small fixes, and a file that starts the Java app with a double click"
version: 1
status: draft
depends_on:
  - "016-java-tests"
  - "037-new-game-in-java"
  - "041-games-with-a-commander"
  - "043-models-in-the-java-app"
produces:
  - "magic-table-java.command"
  - "tests/test_launch.py"
touches:
  - "viewer.html"
  - "tools/speccheck.py"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "tests/test_viewer.py"
  - "tests/test_speccheck.py"
  - "runtime.zip"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 055: Three small fixes, and a file that starts the Java app with a double click

## 1. Purpose

Backlog items 43, 44 and 46, and a start file for the Java app. They have little to do with each other, but each is too small for a spec of its own.

- **A. The error menu comes back after Cancel** (item 43). When a set ends with an error, the menu opens again about 1.5 seconds after every Cancel.
- **B. A missing test shows only after the merge** (item 44). `make verify` looks for the tests of a spec only when it is `implemented`.
- **C. A misspelled card in a Constructed deck is accepted** (item 46). Forge makes an empty card of that name, and the game goes on with it.
- **D. The Java app starts only from the command line**, with `JAVA_HOME` set by hand and the card data unpacked before.

A and D serve "start a game from the browser in under a minute" in `INTENT.md`. C keeps a result from being about another deck than the one in the file.

It is built after spec 043, because both change `viewer.html`.

## 2. Non-goals

- Any change to `magic-table.command`, `tools/mac-launch.sh` or `runtime.py`.
- Starting LM Studio's server, or loading a model, from the new file.
- A finished app to download, and unpacking inside the app. Those are steps L and D2 of `docs/java-move.md`.
- Windows.
- Checking a Constructed deck in any other way: its size, how many copies, which sets are legal, or a sideboard.
- Any change to how a Brawl or Commander deck is checked.
- Changing the order of the steps in `make verify`, or the workflow file.

## 3. Interfaces

**The start file**

    ./magic-table-java.command [OPTIONS OF THE APP]

It is executable in git (mode 100755). Its options go to the app unchanged, for example `--no-browser`. They may not contain spaces.

**`tools/speccheck.py`**

    def building(root: str, env: dict) -> str:
        """The ID in the branch name spec/ID that is being checked, or ''."""

    def check(root, building=''):
        """Every problem found, as text. The tests of the spec with the ID `building` must exist."""

`check(root)` does what it does today. The command line calls `check(root, building(root, os.environ))`.

**`Duel.load(String)`** throws `Refused` for a name that Forge does not know. No signature changes. The process then ends as spec 041 says: its last line on stderr is this, it exits with 1, and it never prints `ready`.

    Refused: my.txt: there is no card "Lightnig Strike"

## 4. Behavior

### A. The error menu

The page keeps the error that was closed on the object `O`, and the next answer of `/options` replaces that object. It is kept in a variable of its own instead.

- An error opens the menu once. After the menu is closed, by Cancel or by Escape, the same text does not open it again.
- As soon as `/options` says that a set is running, or Start was accepted on this page, the closed error is forgotten. So the next set opens the menu again, also when it fails with the same words, and also when it fails before the page has seen it run.
- After a reload of the page, an error that the server still has opens the menu once more.

`app.py` and the Java app serve the same page, so both are fixed.

### B. The tests of a spec on its branch

`building` takes the branch name from `GITHUB_HEAD_REF`, if that is set and not empty. GitHub sets it by itself for a pull request, where no branch is checked out. Otherwise it asks `git symbolic-ref` in `root`. Without git, without a branch, or on a branch that is not `spec/ID`, it is `''`.

If a spec has that ID and is a draft, approved or implemented:

- every test that its `Check:` lines name must exist, with today's message: `055-...: AC-1: no such test: ...`
- every file in `produces` must exist, also with today's message

A branch whose ID no spec has checks nothing more. If something was checked this way and nothing is wrong, one more line is printed:

    specs: 055-small-fixes-and-a-double-click is being built here, and its 13 tests exist

**What this means for a builder.** `make verify` checks the specs before it runs the tests. So it fails on a `spec/` branch until every test is written. Until then, `make test` runs the Python tests and `make java-test` the Java tests.

**Java tests with parameters.** `has_test` finds a method with parameters too, annotated ones included, and one with `@ParameterizedTest` in the place of `@Test`. A method without either is still no test, and `@Disabled` still switches the file off.

### C. A misspelled card

`Duel.load(String)` asks `StaticData.instance().getCommonCards().contains(name)` for each line, as the loader for the other two formats does. The first unknown name is reported, for the first seat's deck before the second's.

- It holds for everyone who plays Constructed: `play.py`, `app.py`, `table.py` and the Java app. The Java app shows the text after `Refused: `. The Python programs show the end of `err.txt`, as they do for every table that does not start.
- **Tried on 2026-12-28 with today's `runtime.zip`:** every name in `decks/*.txt` is known. Upper and lower case do not matter, and one half of a split card is enough. `Lightnig Strike` is not known, and Forge makes a card without a type of it.
- **No longer accepted:** a name with a `+` behind it, which Forge reads as a foil. No deck here has one.

`Duel.java` changes, so `runtime.zip` is rebuilt with `make runtime`. `Duel.java` is not in the patch.

### D. The start file

It goes to its own folder first, so it works from anywhere. Then:

**1. Find a JDK 21.** It looks in the places of `places` in `tools/java_tests.py`, in that order: `JAVA_HOME`, the `java` on the `PATH`, Homebrew's `openjdk@21`, `/Library/Java/JavaVirtualMachines`, the same in the home folder, and `/usr/lib/jvm`. A place counts if its file `release` says version 21 and `bin/javac` is there.

- It must be 21 and it must have the compiler, because the app is built when it starts. `need_java` in `tools/mac-launch.sh` also takes newer versions and a Java without a compiler, so it is not used.
- It reads files only and starts no Java to ask for its version. On a Mac without Java, `/usr/bin/java` opens a window.
- It sets `JAVA_HOME` to the one it found, and `JAVA` to the `java` in it, for the app only. So an old Java in either does no harm.

**2. Unpack if needed.** It needs no unpacking if `runtime/.stamp` holds the SHA-256 of `runtime.zip`, or if there is no `runtime.zip` and `runtime/app` is there. That is the rule of `Engine.ready`.

- Otherwise it says `Unpacking the card data (first run only, up to a minute)...`, unpacks into a new `runtime.tmp-*` folder with the `jar` program of the JDK, writes `.stamp`, and only then puts it in the place of `runtime`. The temporary folder is always removed, also after Ctrl+C.
- If another program has finished the same unpacking meanwhile, that one stays.
- The sum comes from `shasum -a 256`, or `sha256sum` where that is missing.
- It needs no Python. **Tried on Linux on 2026-12-28:** `jar xf` and `runtime.py` give the same files.

**3. Start.** It says `Starting Magic Table. The first time, this can take a few minutes.` and runs `./gradlew -q --console=plain :app:run`, with `--args` only if there are options.

**When it cannot start.** It says one of these, waits for Return if it runs in a terminal, and exits with 1:

| What is missing | What it says |
| --- | --- |
| A JDK 21 | `Magic Table needs a JDK 21, and none was found.` If it found others, a line for each: `Found 17.0.2 in FOLDER`, with ` without a compiler` for a Java 21 that has none. Then, with Homebrew, the question of `need_java`: `Install it now with "brew install openjdk@21"? [y/N]`. Without it: `Install one from https://adoptium.net and open this file again.` |
| `runtime.zip` and `runtime/` | `runtime.zip is missing. Download the whole repository again.` |
| Unpacking fails | `The card data could not be unpacked. Is the disk full?` An old `runtime/` stays as it was. |
| `gradlew` ends with an error | `Magic Table could not be built. The lines above say why. The first start needs a network.` |

If the app itself does not start, it says why and Gradle ends without an error, as today. Ctrl+C ends the app without another message.

**bash 3.2.** The file uses nothing newer: no `declare -A`, `mapfile`, `readarray`, `${x,,}`, `|&`, `&>>` or `readlink -f`, and no empty array under `set -u`.

### Other files

- `README.md`: the start file, under the Java app and beside `magic-table.command`. What it says about unpacking first and about `JAVA_HOME` holds only for `./gradlew`.
- `docs/ARCHITECTURE.md`: rows for the start file and `tools/speccheck.py`, and that a Constructed deck with an unknown card is refused.
- `docs/java-move.md`: the start file in "What happens to each file". Step D2 is still open, for the app itself.
- `specs/README.md`: items 43, 44 and 46 are done, and "What `make spec` checks" names the branch.

About 120 lines of code in four files: 70 in the start file, 35 in `tools/speccheck.py`, and a few each in `viewer.html` and `Duel.java`.

## 5. Acceptance criteria

**A. The error menu**

- **AC-1** An error opens the menu once. After Cancel, and after Escape, it stays closed for ten more answers with the same error.
  Check: tests/test_viewer.py::Seat.test_error_opens_the_menu_once
- **AC-2** After another set, the same error opens the menu again: when the page saw the set run, and when it failed before the page asked.
  Check: tests/test_viewer.py::Seat.test_same_error_of_another_set

**B. Specs on their branch**

- **AC-3** On `spec/ID`, a missing test and a missing file in `produces` are problems for a draft, an approved and an implemented spec. They are not on `main`, on another spec's branch, on a `docs/` branch, or for a branch that names no spec.
  Check: tests/test_speccheck.py::Checker.test_branch_of_a_spec
- **AC-4** `building` prefers a `GITHUB_HEAD_REF` that is not empty, and reads the branch from git otherwise. It is `''` with no branch checked out, without git, and for names such as `spec/` and `docs/spec-055`.
  Check: tests/test_speccheck.py::Checker.test_building
- **AC-5** `has_test` finds a Java test with parameters, with annotated parameters, and with `@ParameterizedTest`. It does not find a method with parameters and no such annotation, nor one in a file with `@Disabled`.
  Check: tests/test_speccheck.py::Checker.test_java_parameters

**C. A misspelled card**

- **AC-6** A Constructed deck with an unknown name is refused with the text of section 3. Of two, the first is named. A name in other letters and one half of a split card are accepted.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::unknownCardIsRefused
- **AC-7** Every deck in `decks/*.txt` loads.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::everyDeckLoads
- **AC-8** A process that is given such a deck in Constructed exits with 1, never prints `ready`, and its last line on stderr is the refusal.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::refusedBeforeTheGame
- **AC-9** The rebuilt `runtime.zip` has the change.
  Check: manual: in a fresh clone, copy `decks/red.txt` to `decks/zz.txt`, misspell a card in it and run `python3 play.py decks/zz.txt decks/red.txt --ada ai --ben ai --no-view`. It names the card and plays nothing. Then delete `decks/zz.txt`.

**D. The start file**

The tests run a copy in a temporary folder whose name has a space, with stand-ins for `gradlew`, `jar`, `brew` and the JDKs. In the copy, the fixed folders where it looks for Java are replaced by folders of the test.

- **AC-10** It takes the first JDK 21 in the order of section 4. It passes over other versions and a 21 without `javac`, and starts no `java` while it looks. `gradlew` gets `JAVA_HOME` and `JAVA` of that JDK.
  Check: tests/test_launch.py::Launch.test_finds_java
- **AC-11** It unpacks when `runtime/` is missing or has another stamp, and not when the stamp fits. `runtime.py` accepts the result without unpacking again. When unpacking fails or is interrupted, the old `runtime/` is unchanged and no temporary folder is left.
  Check: tests/test_launch.py::Launch.test_unpacks
- **AC-12** Each row of the table gives its text and exit code 1, and nothing is started after it. Homebrew installs only after `y`.
  Check: tests/test_launch.py::Launch.test_says_what_is_missing
- **AC-13** It works from another folder, and its options reach `gradlew` in one `--args`. Without options there is no `--args`.
  Check: tests/test_launch.py::Launch.test_options
- **AC-14** It is executable in git, holds none of the forms that section 4 excludes, and does not name Python. `magic-table.command` is the same as before this spec.
  Check: tests/test_launch.py::Launch.test_file
- **AC-15** It works on a Mac.
  Check: manual: on a Mac, run `/bin/bash --version`, which says 3.2. In a fresh clone, double-click `magic-table-java.command`. It unpacks, the browser opens with the menu, and a game between two of Forge's AIs starts. Close it, open it again, and it does not unpack. Then hide the JDK by renaming its folder, open the file, and read what it says.

## 6. Context files

- `viewer.html`: `options`, the listener for `close`, and `#go`. `tests/test_viewer.py`: `PAGE_HARNESS` and its `serve`.
- `tools/speccheck.py`, and `tests/test_finish.py`, which runs it in repositories of its own.
- `.github/workflows/verify.yml`: it runs on pull requests, where `actions/checkout` leaves no branch.
- `Duel.java`: both `load`, `Refused` and `refuse`. `specs/041-games-with-a-commander.md`, "Refusing a game".
- `magic-table.command`, `tools/mac-launch.sh`, `tools/java_tests.py`, `runtime.py` and `Engine.ready`: what the start file has to match.

**Not tried:** the start file was not written, and nothing here was tried on a Mac or with bash 3.2.

## 7. Open questions

1. **Is `magic-table-java.command` the right name?** Step L makes `magic-table.command` start the Java app, and then this file is not needed any more. Suggestion: yes, and step L removes it.
2. **May the start file unpack without `runtime.py`?** Then there are two programs that unpack. `runtime.py` also refuses an archive with unsafe names, which `jar` is not asked to do here. But using it would mean that playing without a model needs Python. Suggestion: yes, with the JDK's `jar`. `make verify` already checks that the archive in the repository is safe.
3. **Should the start file offer to install Java with Homebrew?** `magic-table.command` does. Suggestion: yes, with the same question, and nothing is installed without `y`.
4. **Should the branch check also look for the files in `produces`?** Item 44 names only the tests, but `make finish` refuses for both. Suggestion: yes.
5. **Should a Constructed deck also be refused in plain words for a line without a number, such as `Deck` or `Sideboard`?** Today it ends in Java's own error text. Suggestion: not here. Item 21, the deck builder, needs a reader for Arena's format anyway.
