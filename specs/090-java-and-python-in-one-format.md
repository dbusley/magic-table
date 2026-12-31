---
id: "090-java-and-python-in-one-format"
title: "The format of Java and Python is checked"
version: 1
status: draft
depends_on:
  - "016-java-tests"
  - "089-the-page-in-readable-files"
produces:
  - "tools/code_format.py"
  - "tests/test_code_format.py"
  - "tools/ruff/requirements.txt"
touches:
  - "build.gradle.kts"
  - "Makefile"
  - "AGENT_PROTOCOL.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - "src/"
  - "app/src/"
  - "stubs/"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "app.py"
  - "bench.py"
  - "play.py"
  - "tools/"
  - "training/"
  - "tests/"
---

# Spec 090: The format of Java and Python is checked

## 1. Purpose

`CLAUDE.md` says how Java and Python are formatted, but nothing checks it. On 2026-12-30, 33 of 56 Java files and 26 of 66 Python files were not in that format. The Java files would change in about 1,300 lines, more than half of them in one test. So builders fix the format of old code by accident, and changes are harder to review. This spec formats everything once and lets `make verify` check it from then on, as spec 089 does for the page.

## 2. Non-goals

- Any change in what the code does. Not even a mistake that is found on the way: it is noted in the pull request.
- Rules about names, unused code or style beyond line breaks and spaces. `ruff check` and Error Prone are not used.
- Other files, such as shell scripts, Gradle files, JSON and Markdown.
- Formatting by itself on each commit.

## 3. Interfaces

**The tools**, each at one fixed version:

| For | Tool | Where it comes from |
| --- | --- | --- |
| Java | google-java-format 2.0.0, without options | Maven Central, in a configuration `javaFormat` of its own in `build.gradle.kts`. It is on no classpath of the program or the tests. |
| Python | ruff 0.17.8, `ruff format` with the options that `CLAUDE.md` names today | PyPI. `tools/ruff/requirements.txt` has the version and the checksums of all its files. |

**`tools/code_format.py`**, standard library only:

    python3 tools/code_format.py          # formats all Java and Python files in the repository
    python3 tools/code_format.py --check  # exits 1 and names each file that is not formatted

    def files(root, ending):
        """The files with this ending that git knows, sorted, with those that are new and not ignored."""

**`make format`** (spec 089) runs the first too, and `make verify` the second.

## 4. Behavior

- All `.java` files are checked, with `src/`, `app/src/` and `stubs/`, and all `.py` files. Nothing under `runtime/`, `games/` and `build/` is read or changed.
- **Java** runs through Gradle with the JDK 21 that the build uses already. If there is none, or Gradle cannot get the tool, `make verify` fails, as it does today for the tests of Java.
- **Python:** the first time, ruff goes into an environment of its own in `build/ruff/`, with `pip install --require-hashes --only-binary :all:`. pip refuses a file with another checksum. After that no network is needed. If `requirements.txt` has changed, it is made again.
- **On GitHub**, known by the variable `CI`, both checks always run, and a check that cannot run fails.
- **On a computer** where ruff cannot be fetched, `make verify` goes on and says: `The format of Python was not checked: could not get ruff.`
- A file that is not formatted fails `make verify` everywhere: `Not formatted: play.py. Run make format.` All files are named, one on each line, at most 20 and then how many more.
- `make format` writes a file only if it changes. A file that cannot be read as Java or Python is named and left as it is, and the command fails at the end.
- Playing needs neither tool, and the download has neither.
- Newer versions come only with an approved spec.

**Formatting once.** It is a commit of its own, made by `make format` alone, with nothing changed by hand. Its number goes into `.git-blame-ignore-revs` only if the owner asks for it later.

**The patch and the archive.** `ClaudeController.java` gets another format, so `src/forge-changes.patch` is made again with `make java`, and `runtime.zip` with `make runtime`, as for any change of Java.

**The rules.** The words change as follows:

- `CLAUDE.md`, "Style": the two sentences on Java and Python become `Java is formatted with google-java-format and Python with ruff: run make format. IntelliJ's google-java-format plugin has to be at the version in build.gradle.kts, or the check may fail.`
- `AGENT_PROTOCOL.md`, rule 6, after the sentence that spec 089 adds: `google-java-format and ruff check the format of Java and Python, at the versions in build.gradle.kts and tools/ruff, and nothing that plays needs them.`

**While this is built** no other spec that changes Java or Python code is being built.

## 5. Acceptance criteria

- **AC-1** The Python code has the same meaning: the syntax trees of every file before and after are the same.
  Check: manual: the builder compares `ast.dump` of every file from both commits, the reviewer does it again, and both put the command and its result into the pull request
- **AC-2** The Java code has the same meaning: compiled without line numbers (`-g:none`), every class file before and after is the same, byte for byte.
  Check: manual: the same two compare all class files of the table, the app and the tests, and put the command and its result into the pull request
- **AC-3** Every Java and Python file is formatted.
  Check: manual: make verify on GitHub, in both jobs, seen in the log
- **AC-4** `--check` names a file that is not formatted, for Java and for Python, also a new one that is not committed yet, and changes nothing. A file in `games/`, `runtime/` and `build/` is not looked at.
  Check: tests/test_code_format.py::Check.test_it_names_the_files
- **AC-5** `make format` repairs both, leaves formatted files untouched with their time, and names a broken file.
  Check: tests/test_code_format.py::Format.test_it_repairs
- **AC-6** Without a network the check of Python says so and passes, and with `CI` set it fails. ruff is fetched once, and again after `requirements.txt` has changed. A file with another checksum is refused.
  Check: tests/test_code_format.py::Check.test_getting_ruff
- **AC-7** `requirements.txt` has one package with one exact version, and a checksum in every line that names a file.
  Check: tests/test_code_format.py::Check.test_one_fixed_version
- **AC-8** The patch belongs to the formatted source, and a game runs with the new archive.
  Check: manual: make verify compares patch and source. The builder runs make smoke and reads its output

The tests use stand-ins for ruff and Gradle, so that they need no network.

## 6. Context files

- `build.gradle.kts`: configurations and tasks. google-java-format needs `--add-exports=jdk.compiler/com.sun.tools.javac.PACKAGE=ALL-UNNAMED` for `api`, `code`, `file`, `parser`, `tree` and `util`.
- `tools/java_tests.py`: how the build finds a JDK 21.
- `tools/page.py` and the target `format` of spec 089. The two work in the same way.
- `docs/ARCHITECTURE.md`: what `make verify` does.

**Tried on 2026-12-30** in a copy, with the JDK 21: google-java-format 2.0.0 formatted all 56 files, 33 of them changed, 1,302 lines added and 1,248 removed. A check of all files took under 2 seconds.

About 130 lines of code are expected.

## 7. Open questions

1. **Is Python checked too?** The owner asked about the backend, which is Java. Python has the same rule in `CLAUDE.md` and the same drift. Suggestion: yes, both, so that `make format` does everything.
2. **Which version of google-java-format?** The one in the owner's newest IntelliJ is 2.0.0, so the editor and the check agree. When IntelliJ updates its plugin, they may differ until a spec raises the version. Suggestion: 2.0.0.
