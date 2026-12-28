---
id: "049-open-log-lines"
title: "Every seat is told only the log lines its player may see"
version: 1
status: draft
depends_on:
  - "004-hand-leak"
  - "008-saved-prompts"
  - "030-seat-view"
  - "038-a-persons-seat"
  - "044-a-persons-seat-in-the-app"
produces:
  - "src/main/java/com/dnabusleyllc/magictable/OpenLog.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "tools/build_runtime.py"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "tests/test_safety.py"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
  - "specs/044-a-persons-seat-in-the-app.md"
  - "specs/045-play-in-the-browser.md"
---

# Spec 049: Every seat is told only the log lines its player may see

## 1. Purpose

Forge writes its log for everyone at the table. A few lines name a card that is in a hand, for example when Forge's AI could not cast it. Spec 044 keeps those lines from a person in the app, but a model still gets them. Here the table itself leaves them out, for every seat, with the same rule in one place. It serves "Hidden information stays hidden" in `INTENT.md`.

### Do the old results still hold?

**Yes. No saved game told a model a hidden card through the log.** Counted on 2026-12-27, in every saved game that has a transcript of a model's seat:

| | |
| --- | --- |
| Games in which Gemma 3 4B had a seat, with a transcript | 973 |
| Log lines it was told | 94,794 |
| Lines that the rule would have left out | 35, in 13 games |
| Of these, about a card in the opponent's hand | **0** |

- All 35 are `Three Steps Ahead (55) - returned to Hand (could not be put on the stack)`. Each stands right next to `!! engine could not play Three Steps Ahead (55)`, which answers the model's own command. So it was always the model's own card.
- In all 13 games the model played `control_lantern`. None belongs to a run in `benchmarks/`: there it always played `red`.
- The full logs say the same. In 1,012 of them no line names a card that Forge's AI failed to cast. By Forge's code it can happen, so this closes a gap that has not been seen to do harm.
- 18 more games with a model have no transcript. All are void, so no result counts them.

This counts the log only. What a seat learns from reveals is spec 004 and backlog item 10, and from card ids item 39.

To count again:

    grep -hE '^  \| Add To Stack: ' games/*/seat?.txt | grep -vE 'Stack: (Ada|Ben) (cast|activated|triggered) ' | sort | uniq -c

**The saved prompts do not change.** No transcript in `tests/prompts/` has a line that the rule leaves out, nor do the events in `advice.json` and `several.json`.

**The baseline on list 1 does not have to be played again.** In its 200 games the rule would have left out nothing, so the model would have read the same text.

## 2. Non-goals

- A second rule, or a change to what spec 044 lets through.
- Any change to `play.py`, the prompts, the menus or the help.
- The referee's picture, `gamelog.txt` and replays. They keep the whole log.
- The page of `viewer.py` while a person plays with `play.py`. See the open questions.
- `Discard` lines that name a card put back into the library, what card ids give away, and reveals that come with a choice. They are in the backlog.
- Rebuilding `runtime.zip`. Spec 045 does it, see section 4. Approving this spec approves that, as `CLAUDE.md` asks.

## 3. Interfaces

A new class in `src/main/java/com/dnabusleyllc/magictable/OpenLog.java`. It imports nothing of Forge or Spring.

    /** Which lines of Forge's log every player may see. */
    public final class OpenLog {
        /** Whether this entry may be shown. `line` is the whole entry, such as "Land: Ada played Mountain (85)". */
        public static boolean open(String line)
    }

In the app, `Table.open(String line)` keeps its signature from spec 044 and only calls `OpenLog.open`.

**How the app gets it.** `app/build.gradle.kts` compiles this one file as well:

    tasks.compileJava {
        source(rootProject.file("src/main/java/com/dnabusleyllc/magictable/OpenLog.java"))
    }

The app does not depend on the other project, so it still has no Forge on its classpath and needs no Python to build.

`tools/build_runtime.py` gets the file in `OURS`.

## 4. Behavior

**The rule** is the one in spec 044, section 4, "Which log lines are open". The code moves from `Table` to `OpenLog` as it is. If it does not do the following yet, it does afterwards:

- An `Add To Stack` line is judged by how it starts: the player's name, then `cast`, `activated` or `triggered`. Card text later in the line can hold the same words. `Shock (5) - [AI did not cast, no legal targets] - Whenever you cast ...` is left out.
- `AI cast of card #12 was taken back` is left out, although it looks like a player named `AI`. Forge has this line, switched off today.
- An entry can have several lines, such as an attack on a player and a planeswalker. It is judged as a whole.

**At the table.** `ClaudeController.printLog` prints an entry only if it passes today's filter and `OpenLog.open`. The same check decides for the text and for `said`, so the two cannot differ. It holds for every seat: a model, a Claude agent at `seat.py`, and a person, in `play.py` or in the app. An entry that is left out is not shown later, and nothing says that it was left out.

**In the app.** `Table` goes on filtering the pictures, because the referee gets the whole log. It also goes on filtering `said`. That changes nothing with a new table, and protects a person if `runtime/` is older than the app.

### What a seat no longer reads

- **Its own card that came back to its hand.** The line names a hidden card, so it is left out for its owner too, as in spec 044. The owner still gets `!! engine could not play CARD` and sees the card in hand.
- **`Information` lines**, such as a card revealed to pay a cost. The seat is still shown that card with `REVEALED`.

In `play.py`, a log line also tells `Seat` that something has happened, so that it stops counting equal answers. After a failed cast this line was the only one, and nothing had happened. Now the count goes on, which is what spec 014 meant.

### `runtime.zip`

This spec is built after 044 and before 045. Spec 045 rebuilds the archive, and this change goes in with it. Until then only those who run `make java` have it. If 045 is merged first, the change waits for the next rebuild, in part 2c of step M, and `specs/README.md` says so.

### Other files

- `CLAUDE.md`: the table is four Java files, and which one the app compiles too.
- `docs/ARCHITECTURE.md`: a row for `OpenLog`, and a line under "Trust boundaries".
- `specs/README.md`: the backlog item from spec 044 about seats of models is done here. The numbers of section 1 go under "What has been measured".
- `specs/044-a-persons-seat-in-the-app.md`, one version up: the rule is in `OpenLog`, and `said` is filtered at the table too.
- `specs/045-play-in-the-browser.md`, one version up, unless it is implemented: it depends on this spec, the archive has `OpenLog`, and AC-13 compares that class as well.

Expect about 35 lines of code in five files, most of them moved.

## 5. Acceptance criteria

- **AC-1** With a card in the opponent's hand that has a name found nowhere else, the log gets each of the other `Add To Stack` lines about it, a `Zone Change` line of an unknown form, a milled line with another zone, and an `Information` line. Neither the seat's text nor its `SeatView` has the name. This holds for a model's seat and for a person's.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::logNamesNoHiddenCard
- **AC-2** A seat is still told one line of each open kind that it was told before, and each of the four open forms of `Zone Change`, in the text and in `said`, in the same order. An attack on two targets arrives as one entry.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::openLinesAreTold
- **AC-3** `open` refuses `AI cast of card #12 was taken back`, and a failed cast whose card text has ` cast `, ` activated ` or ` triggered ` in it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::cardTextOpensNoLine
- **AC-4** The app's rule is unchanged: the test of spec 044 passes as it is.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::logNamesNoHiddenCard
- **AC-5** The rule is in one place: of all Java files under `src/main` and `app/src/main`, only `OpenLog.java` has the text `Add To Stack`.
  Check: tests/test_safety.py::Sources.test_one_rule_for_the_log
- **AC-6** The archive will get the new class: every Java file of the table is in `OURS` or in the patch.
  Check: tests/test_safety.py::Sources.test_archive_gets_every_class
- **AC-7** The patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-8** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-9** The count of section 1 holds for all games saved by then.
  Check: manual: run the command of section 1 in the folder that has `games/`. For each line it prints, look in its transcript for `!! engine could not play` with the same card next to it. Report any line without one: then a model was told a hidden card, and the owner decides about that game's run.
- **AC-10** It works with Forge.
  Check: manual: `make java` in the worktree, then `make smoke`. It names a winner.

`SeatViewTest.repliesAreNotSaid` uses an `Information` line as an example of a log line. It gets a `Life` line instead.

## 6. Context files

- `specs/044-a-persons-seat-in-the-app.md`, section 4: the rule and its reasons.
- `ClaudeController.printLog`, the only place where a seat gets log lines.
- `tools/sync_patch.py` and `tests/test_safety.py`: how the patch and the list for the archive are checked.
- In Forge: `GameLogFormatter`, `MagicStack.returnStrandedSpell` and `abortIllegalAddition`, `ComputerUtil.handlePlayingSpellAbility` and `CostReveal.doPayment`.

**Tried on 2026-12-27** in a throwaway copy, before spec 044 was built. A sketch of the rule read all 95,053 log lines in the transcripts, those of people and stand-ins included, and left out the same 35. With the class compiled into both projects as in section 3 and the check in `printLog`, all Java tests of both projects passed after the change to `repliesAreNotSaid`, and so did `tests/test_safety.py` and `tools/prompts.py`. No game was played with it, and no model was asked.

## 7. Open questions

1. **When is it built?** You said after 044 and before 021. If it comes right after 044 and before 045, one rebuild of `runtime.zip` has both. Later, it needs another rebuild of about 30 MB, or waits for the one of 2c. Suggestion: right after 044, before 045.
2. **May IntelliJ mark one name as unknown?** The app compiles `OpenLog.java` from the other project's folder. Gradle is fine with that, but IntelliJ may show `OpenLog` in red in `Table.java`. I have not tried it there. The other way is a third Gradle project just for this class, which touches more build files and goes over the limit of five. Suggestion: accept it.
3. **Should the page of `viewer.py` hide these lines too?** When a person plays with `play.py`, that page hides the opponent's hand but shows the whole log. Python cannot use the Java rule, so it would be a second one, and step L removes that page. Suggestion: no, and add it to debt 9 in `docs/ARCHITECTURE.md`.
