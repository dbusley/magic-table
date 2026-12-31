---
id: "089-the-page-in-readable-files"
title: "The page is written in files that people can read"
version: 1
status: approved
depends_on:
  - "072-win-probability-on-the-page"
  - "088-say-what-happened"
produces:
  - "tools/page.py"
  - "tests/test_page.py"
  - "tools/prettier/package.json"
  - "tools/prettier/package-lock.json"
  - "tools/prettier/prettierrc.json"
touches:
  - "page/"
  - "viewer.html"
  - "Makefile"
  - "training/export.py"
  - "tests/test_chance.py"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "tests/test_safety.py"
  - ".gitattributes"
  - ".github/workflows/verify.yml"
  - "AGENT_PROTOCOL.md"
  - "CLAUDE.md"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 089: The page is written in files that people can read

## 1. Purpose

`viewer.html` holds the whole page: 152,000 characters in 1,147 lines on 2026-12-30, 169 of them longer than 200 characters. Nearly every spec changes it. Builders and reviewers have to read lines with ten statements, and two specs for the page can never be built side by side. `docs/ARCHITECTURE.md` lists it as known debt 6. This spec splits the source into files of one subject each, with one statement per line, and Prettier checks from then on that they stay that way. What the browser gets does the same as before.

## 2. Non-goals

- Any change in what the page does, says or looks like. Not even a mistake that is found on the way: it is noted in the pull request.
- Renaming functions, moving logic between them, or shorter functions.
- A framework, modules in the browser, TypeScript, a bundler, or any other package from npm than Prettier.
- Prettier for Markdown, Python, Java or JSON. It is for the page only.
- More than one file for the browser. The table goes on serving one page with one script, and its hash.
- `ClaudeController.java` and `play.py`.

## 3. Interfaces

**The source** is in the folder `page/`:

| File | What is in it |
| --- | --- |
| `page/page.html` | The document without style and script. The lines `<style></style>` and `<script></script>` mark their places. |
| `page/css/*.css` | The style, one file for each part of the page |
| `page/js/*.js` | The script, one file for each subject |
| `page/order.txt` | The names of all these files, one on each line, in the order in which they are put together |

No file in `page/js` has more than 600 lines. `page/js/chance.js` has the model's line `const CHANCE=`, on one line as today.

**`tools/page.py`**, standard library only:

    python3 tools/page.py            # writes viewer.html from page/
    python3 tools/page.py --check    # exits 1 if viewer.html is not what page/ gives

    def build(root):
        """The text of viewer.html, from the files in root/page."""

**Prettier**, at exactly version 3.10.3, which needs no other package. `tools/prettier/package.json` names it, and `package-lock.json` has its checksum. `tools/prettier/prettierrc.json` has the two settings `singleQuote: true` and `printWidth: 120`.

    python3 tools/page.py --format        # formats page/ and then writes viewer.html
    python3 tools/page.py --check-format  # exits 1 and names the files that are not formatted

**`make format`** runs the first of these two, and `make verify` the second.

**`make page`** writes `viewer.html`. `make verify` also runs `--check` and says: `viewer.html is not up to date. Run make page.`

**`viewer.html` stays in the repository**, at its place and complete, so that the app, `viewer.py`, the download and a plain copy of the repository work without a build. Its first line after the doctype says `<!-- Made by make page from the files in page/. Do not edit. -->`

## 4. Behavior

- The files are joined as they are, in the order of `order.txt`, each ending with one line break. Nothing is made smaller or changed. All of it is one script, so a function can be used from any file, as today.
- `build` refuses, with one line that names the file: a file in `page/css` or `page/js` that is not in `order.txt`, one that is named there and missing or named twice, a name that leads out of `page/`, and a script that contains `</script`.
- `viewer.html` is written to a new file beside it that then takes its place, so that a break leaves the old one.
- Line ends are `\n` on every system. `.gitattributes` says so for `page/` and `viewer.html`, because the hash of the script depends on it.
- `training/export.py` writes the model into `page/js/chance.js` and then makes `viewer.html`. Its messages name the new file.

**Formatting.** All files in `page/` are formatted with Prettier, apart from `page/js/chance.js`, which the export writes. Prettier compares the meaning before and after by itself. Every later change of the page has to pass the check.

- The first time, the tool gets Prettier with `npm ci --ignore-scripts` into `build/prettier/`, which is not committed. npm refuses a package with another checksum. After that no network is needed. If the lock file has changed, it is fetched again.
- **On GitHub** the check always runs. Without Node, without npm, or if the download fails, `make verify` fails there. Node is there already for the tests of the page. GitHub is known by the variable `CI`.
- **On a computer without Node or npm,** or without a network the first time, `make verify` goes on and says in one line: `The format of page/ was not checked: no Node.` or `... could not get Prettier.` So nobody needs Node to work on the Java or the Python side, and GitHub finds what was missed.
- With Prettier there and a file that is not formatted, `make verify` fails everywhere and says: `Not formatted: page/js/board.js. Run make format.`
- Playing needs neither Node nor Prettier, and the download has neither.
- A newer Prettier comes only with an approved spec, because it may format everything a little differently.

**Long comments** that describe a part go to the top of its file. Every comment that is there today is still there.

**The rules.** Two sentences change, word for word:

- `AGENT_PROTOCOL.md`, rule 6, after the sentence about Java: `The page uses Prettier to check its format, at the version in tools/prettier, and nothing else from npm.`
- `CLAUDE.md`, "Style", after the sentence about Python: `The page, in page/, is formatted with Prettier: run make format.`

**The tests** read `viewer.html`, as today. Some of them look for a piece of code or style by its exact text and have to change how they find it. What they check does not change, no test goes away, and the pull request lists each one that was changed and why.

**While this is built** no other spec that changes `viewer.html` is being built. Afterwards specs name the files in `page/`, and an approved spec that names `viewer.html` in `touches` may change `page/` too.

## 5. Acceptance criteria

- **AC-1** The old and the new script have the same meaning: both are read into a syntax tree with a parser outside the repository, and the trees are the same without places and comments. The same for the style, rule by rule in the same order, and for the document.
  Check: manual: the builder compares the last viewer.html before the change with the new one, and the reviewer does it again with a tool of their own. Both put the command and its result into the pull request
- **AC-2** `build` gives `viewer.html`, byte for byte.
  Check: tests/test_page.py::Build.test_the_page_is_up_to_date
- **AC-3** Each of the refusals in section 4 comes with its line, and `viewer.html` stays as it was.
  Check: tests/test_page.py::Build.test_what_is_refused
- **AC-4** `--check` finds one changed letter in `page/` and in `viewer.html`, and `make verify` fails then.
  Check: tests/test_page.py::Build.test_a_page_that_is_old
- **AC-5** No file in `page/js` has more than 600 lines, and every file is in `order.txt`.
  Check: tests/test_page.py::Files.test_readable
- **AC-6** The export writes `chance.js` and makes the page. If one of the two cannot be written, both stay as they were.
  Check: tests/test_chance.py::Export.test_it_writes_the_source_and_the_page
- **AC-7** The page has the same pixels as before at 1440x813, 1280x720, 900x700 and 390x844, for the menu, a question of each kind, a list that is open, the end of a game and a replay.
  Check: manual: the builder and the reviewer compare the screenshots of both pages from the same data in the headless browser, and name each difference
- **AC-8** A file that is not formatted fails `make verify` with its name, and `make format` repairs it and makes `viewer.html`. `chance.js` is left alone.
  Check: tests/test_page.py::Format.test_what_is_not_formatted
- **AC-9** Without Node, without npm and without a network the check says so and passes. With `CI` set it fails. Tried with stand-ins for `node` and `npm`, so that the test needs no network.
  Check: tests/test_page.py::Format.test_without_prettier
- **AC-10** Prettier is fetched once, with the version and the checksum of the lock file and without running scripts, and again only after the lock file has changed.
  Check: tests/test_page.py::Format.test_it_is_fetched_once
- **AC-11** On GitHub the check runs in both jobs, seen in the log of the pull request. A commit with one line that is not formatted makes it fail.
  Check: manual: the builder reads the log of the pull request, and tries the second part in the copy of a reviewer with CI set
- **AC-12** The page works in a real game.
  Check: manual: play a short game as Me, and one with a friend

## 6. Context files

- `viewer.html`: `// pure:start` and `// pure:end` surround the part without side effects, which the tests run by itself. It becomes several files that stand together, and the two marks stay.
- `Web.java` (`SCRIPT`, the hash), `viewer.py` (the hash) and `app/build.gradle.kts` (what is shipped): none of them has to change.
- `training/export.py` and `tests/test_chance.py`.
- `tests/test_viewer.py`: `page_part` and the places with `re.search` on `<style>`.

A split that fits today's code: the style by board, cards, question strip, dialogs and small windows. The script by cards and text, log, view and questions, combat, chance, board, movement, pictures, sound, answers, coach, menu, deck builder, and start. The builder may divide it otherwise if a file would mix subjects.

About 160 lines of new code are expected. The lines that only move do not count.

**Settled by the owner on 2026-12-30:** Prettier is not run once but checked at every change of the page, and `viewer.html` stays in the repository although it is made from other files.

This changes `AGENT_PROTOCOL.md`, so the owner merges the pull request.

## 7. Open questions

None
