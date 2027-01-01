---
id: "106-one-place-for-the-promises"
title: "One place says what Magic Table does today"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "089-the-page-in-readable-files"
  - "090-java-and-python-in-one-format"
produces:
  - "docs/measured.md"
touches:
  - "specs/000-baseline.md"
  - "specs/README.md"
  - "tests/test_speccheck.py"
  - "CLAUDE.md"
  - "README.md"
  - "docs/ARCHITECTURE.md"
---

# Spec 106: One place says what Magic Table does today

## 1. Purpose

`specs/000-baseline.md` should say what the code promises. It was last changed for spec 029, and about ninety specs are implemented. Who wants to know what holds today has to read them all, and some change what an earlier one says. The Java app, playing in the browser, friends, pictures, the coach and Commander are not in the baseline at all. The backlog has more than eighty entries, and most of them are built. `INTENT.md` says that the owner decides when code and specs disagree. For that, somebody has to be able to see what the specs say. This serves the owner, and every agent that has to understand the project.

## 2. Non-goals

- No change to what the program does, and no new promise. A rule that the code does not keep is reported, not repaired here.
- The finished specs. They stay word for word, as the record of why something is so.
- `INTENT.md`, `AGENT_PROTOCOL.md`, the ADRs, and the way from a draft to a finished spec.
- New measurements, and new words for old ones.
- A tool that writes the baseline by itself.

## 3. Interfaces

**`specs/000-baseline.md`** keeps its name, its number and its frontmatter, with a higher `version`. Its section 4 has these parts, in this order, each a heading of the third level:

    ### The table and the rules
    ### Hidden information
    ### The page
    ### A person in a seat
    ### Friends
    ### Brawl and Commander
    ### Decks
    ### Models and help
    ### The coach
    ### Saved games and measuring
    ### Installing and starting
    ### Safety
    ### Working on the code

Section 4 begins with two lines that say how far it goes. The second one is left out if there is none:

    Up to spec NNN.
    Not finished then: 035, 036.

A rule is a list item of one to three sentences. It ends with the specs that it comes from, such as `(044, 087)`. `(000)` stands for what the baseline itself brought.

After section 4's parts stands a list with the heading `### Specs without a rule`, one line for each finished spec up to NNN that is named in no rule, with the reason:

    - 028: a measurement. Nothing went into games.

**`docs/measured.md`** gets the section "What has been measured" of `specs/README.md`, word for word.

**`specs/README.md`** keeps the way from a draft to a finished spec, and the backlog in two lists:

- `## Backlog`: what is not built yet, each with its number of today.
- `## Done or dropped`: one line for each other entry, with its number, its title, and the spec or the reason.

## 4. Behavior

### The rules

- The baseline says what holds **today**. Where a later spec changed an earlier rule, only the later rule stands there, with both numbers.
- It says what a player, a friend, a pilot or a developer can rely on. How it is done stays in `docs/ARCHITECTURE.md`. Exact words on the page, sizes and colors are left out, unless a rule depends on them.
- Every rule is compared with the code and the tests before it is written down, not only with the spec. If they disagree, the rule is left out, and the place goes into the pull request under "The code and the spec disagree", with the file and the line.
- All of section 4 is at most 400 lines. It uses short, plain sentences.
- The sections 1, 2 and 3 are brought up to date too: the Java app and its options, and what is no longer a non-goal.
- The acceptance criteria and their checks stay as they are. A new one is not needed for a rule, because its own spec has it.

### The backlog

- An entry keeps its number, so that links and old texts stay right. No number is used again.
- An entry of which a part is not built stays in the backlog, with only that part in it.
- No idea is lost: what an entry says beyond what was built stays.

### Afterwards

- `specs/README.md` says: after about 25 more finished specs, the baseline is brought up to date again, with a spec of its own.
- A spec that is finished in between does not change the baseline. A reader sees from the line `Up to spec NNN` how far it goes. If one of `Not finished then` is finished later, it waits for the next time as well.

### When things go wrong

If the code and a spec disagree in more than ten places, or a rule about hidden information or safety does not hold, the builder stops and follows rule 8 of `AGENT_PROTOCOL.md`.

## 5. Acceptance criteria

- **AC-1** Every spec with a number up to NNN is in exactly one of three places: in the rules, in "Specs without a rule", or in "Not finished then". A spec in the rules is implemented or superseded. A spec that is finished later makes no test fail.
  Check: tests/test_speccheck.py::Baseline.test_every_finished_spec_is_named
- **AC-2** Section 4 has the parts of section 3 in their order, every list item in them ends with its specs, and it is at most 400 lines long.
  Check: tests/test_speccheck.py::Baseline.test_the_parts_of_the_baseline
- **AC-3** Every number of the old backlog stands in exactly one of the two lists.
  Check: tests/test_speccheck.py::Baseline.test_no_entry_is_lost
- **AC-4** `docs/measured.md` has the moved section word for word, and no link in the repository points to its old place.
  Check: manual: compare the section on main before the change with the new file, and search for links to it
- **AC-5** No finished spec has changed, except the baseline.
  Check: manual: `git diff --stat main... -- specs` names only 000, 106 and README.md
- **AC-6** The rules are true.
  Check: manual: a reviewer takes at least forty rules, all of them about hidden information and safety, finds the place in the code or the test for each, and lists them in the pull request
- **AC-7** It reads well for somebody who does not know the project.
  Check: manual: the owner reads "Friends" and "A person in a seat" and looks for a rule that is missing or wrong

## 6. Context files

- `specs/`: all finished specs. Their sections 3 and 4 hold the rules.
- `docs/ARCHITECTURE.md`: what is explained there is not repeated.
- `tools/speccheck.py` reads frontmatter and checks. It does not change. `tests/test_speccheck.py` gets the new class `Baseline`, which reads the real files.
- `make verify-text` checks most of this in seconds.

About 40 lines of test code and no product code are expected.

## 7. Open questions

1. **One file, or one for each part?** One file can be searched and read at a stretch, but is long. Several are shorter, and each needs a place and a name. Suggestion: one file, at most 400 lines for the rules.
2. **Shall "What has been measured" leave `specs/README.md`?** It is about 380 of its 534 lines and has nothing to do with how specs work. Suggestion: yes, word for word to `docs/measured.md`.
3. **Shall the baseline be changed with every finished spec, instead of after about 25?** Then it would always be true, but every spec would touch the same file, and two specs in the works would often be in conflict. Suggestion: after about 25, as the owner asked on 2026-12-31.
4. **Shall built entries stay in the backlog's file?** They could also be deleted, since the specs have them. Suggestion: keep one line for each, so that a number in an old text can be looked up.
