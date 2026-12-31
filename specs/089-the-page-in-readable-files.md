---
id: "089-the-page-in-readable-files"
title: "The page is written in files that people can read"
version: 1
status: draft
depends_on:
  - "072-win-probability-on-the-page"
  - "088-say-what-happened"
produces:
  - "tools/page.py"
  - "tests/test_page.py"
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
  - "CLAUDE.md"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 089: The page is written in files that people can read

## 1. Purpose

`viewer.html` holds the whole page: 152,000 characters in 1,147 lines on 2026-12-30, 169 of them longer than 200 characters. Nearly every spec changes it. Builders and reviewers have to read lines with ten statements, and two specs for the page can never be built side by side. `docs/ARCHITECTURE.md` lists it as known debt 6. This spec splits the source into files of one subject each, with one statement per line. What the browser gets does the same as before.

## 2. Non-goals

- Any change in what the page does, says or looks like. Not even a mistake that is found on the way: it is noted in the pull request.
- Renaming functions, moving logic between them, or shorter functions.
- A framework, modules in the browser, TypeScript, a bundler, or npm in the repository.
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

**`make page`** runs the first. `make verify` runs the second and says: `viewer.html is not up to date. Run make page.`

**`viewer.html` stays in the repository**, at its place and complete, so that the app, `viewer.py`, the download and a plain copy of the repository work without a build. Its first line after the doctype says `<!-- Made by make page from the files in page/. Do not edit. -->`

## 4. Behavior

- The files are joined as they are, in the order of `order.txt`, each ending with one line break. Nothing is made smaller or changed. All of it is one script, so a function can be used from any file, as today.
- `build` refuses, with one line that names the file: a file in `page/css` or `page/js` that is not in `order.txt`, one that is named there and missing or named twice, a name that leads out of `page/`, and a script that contains `</script`.
- `viewer.html` is written to a new file beside it that then takes its place, so that a break leaves the old one.
- Line ends are `\n` on every system. `.gitattributes` says so for `page/` and `viewer.html`, because the hash of the script depends on it.
- `training/export.py` writes the model into `page/js/chance.js` and then makes `viewer.html`. Its messages name the new file.

**Formatting.** The files are formatted once with Prettier, with single quotes and lines of 120 characters. It runs outside the repository, in a temporary folder, and nothing of it is committed or needed later. `chance.js` is left out. Prettier compares the meaning before and after by itself. From then on the rule of `CLAUDE.md` holds: match the code around you.

**Long comments** that describe a part go to the top of its file. Every comment that is there today is still there.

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
- **AC-5** No line in `page/js` and `page/css` is longer than 160 characters, apart from `chance.js`, long texts and addresses, and no file has more than 600 lines.
  Check: tests/test_page.py::Files.test_readable
- **AC-6** The export writes `chance.js` and makes the page. If one of the two cannot be written, both stay as they were.
  Check: tests/test_chance.py::Export.test_it_writes_the_source_and_the_page
- **AC-7** The page has the same pixels as before at 1440x813, 1280x720, 900x700 and 390x844, for the menu, a question of each kind, a list that is open, the end of a game and a replay.
  Check: manual: the builder and the reviewer compare the screenshots of both pages from the same data in the headless browser, and name each difference
- **AC-8** The page works in a real game.
  Check: manual: play a short game as Me, and one with a friend

## 6. Context files

- `viewer.html`: `// pure:start` and `// pure:end` surround the part without side effects, which the tests run by itself. It becomes several files that stand together, and the two marks stay.
- `Web.java` (`SCRIPT`, the hash), `viewer.py` (the hash) and `app/build.gradle.kts` (what is shipped): none of them has to change.
- `training/export.py` and `tests/test_chance.py`.
- `tests/test_viewer.py`: `page_part` and the places with `re.search` on `<style>`.

A split that fits today's code: the style by board, cards, question strip, dialogs and small windows. The script by cards and text, log, view and questions, combat, chance, board, movement, pictures, sound, answers, coach, menu, deck builder, and start. The builder may divide it otherwise if a file would mix subjects.

About 90 lines of new code are expected. The lines that only move do not count.

## 7. Open questions

1. **May the builder run Prettier once?** It is the usual tool for this, and it checks that the meaning stays the same. By hand, 152,000 characters would be slow and risky. It would be fetched from npm into a temporary folder, and the repository would not depend on it. Suggestion: yes.
2. **Does `viewer.html` stay in the repository, although it is made from other files?** Then every change shows up twice in a pull request. Without it, nobody could start the app or the menu without a build first. Suggestion: yes, it stays, and `make verify` checks it.
