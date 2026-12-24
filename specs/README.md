# Specs

Specs say what the code must do. If a spec and the code disagree, one of them has a bug, and the owner decides which.

## The loop

1. **Write** a spec from `TEMPLATE.md` with `status: draft`. In Claude Code: `/new-spec`.
2. **Approve.** The owner reads it, settles every open question, and sets `status: approved`. *Human gate.*
3. **Build** it on a branch `spec/ID`, following `AGENT_PROTOCOL.md`. In Claude Code: `/build-spec ID`.
4. **Verify.** `make verify` passes, and any manual checks are done.
5. **Merge.** The owner reviews the diff, merges, and sets `status: implemented`. *Human gate.*

If the work stalls, the agent leaves a note in `specs/blocked/` and stops. Keep those notes: they show where specs were unclear.

## Frontmatter

| Field | Meaning |
| --- | --- |
| `id` | Same as the file name, `NNN-kebab-name`. Never reused or renumbered. |
| `title` | For people. |
| `version` | Starts at 1. Goes up when Interfaces, Behavior or Acceptance criteria change. |
| `status` | `draft`, `approved`, `implemented` or `superseded` |
| `depends_on` | Specs that must be `implemented` before this one is approved |
| `produces` | Files this spec creates |
| `touches` | Existing files it may change |
| `superseded_by` | Only when superseded. Specs are never deleted. |

## Size

One spec is at most about 300 lines of code without tests, and five code files. Docs and tests do not count towards the five. If it is bigger, split it.

## Acceptance criteria

Number them `AC-1`, `AC-2` and so on. Each one can be tested alone, and is followed by its check:

    - **AC-1** An empty hand is reported as empty.
      Check: tests/test_play.py::Menus.test_empty_hand

Use `Check: manual: what to do and what to see` when a test is not possible. While a spec is a draft or approved, a check may name a test that does not exist yet. Once it is `implemented`, `make verify` fails if the test is missing.

## What `make spec` checks

Frontmatter is complete and valid. Names match. Dependencies exist, have no loops, and are implemented before approval. Approved specs have no open questions. Every criterion has a check. Implemented specs have their files and their tests.

## Specs

Each spec's status is in its frontmatter.

| ID |
| --- |
| [000-baseline](000-baseline.md) |
| [001-benchmark-records](001-benchmark-records.md) |
| [002-java-package](002-java-package.md) |

## What has been measured

- Gemma 3 4B plays full games at about 2 seconds a call. In its last mono-red mirror, with help, it lost with Forge's AI at 2 life after missing a win. `WINCAST` was added because of that game.
- `mirror-test.command` has not been run with a real model, so nobody knows how much the help is worth. Run it once spec 001 is built, with a model around 14B and then with Gemma.

## Backlog

Not specs yet. In the order that seems most useful.

1. **Hand leak.** A seat choosing the opponent's discard is shown their whole hand. Fix: print only the cards in the `DelayedReveal` argument. After the fix, check that Duress still shows the whole hand. Debt 7 in `docs/ARCHITECTURE.md`.
2. **Hidden-hand viewer test.** Check that a person's view blanks the opponent's hand and leaves its cards out of the card text. Debt 9.
3. **`make smoke` exit code.** Fail when the game is void. Debt 8.
4. **Java scenario tests.** Set up a board, ask for `facts`, check the answer. Pays off debt 2, and the items on play below lean on that math.
5. **Wins that need two spells.** Today only one burn spell plus the attack is checked.
6. **Stale archive check.** Fail when `runtime.zip` is older than the Java source.
7. **Shorter prompts for small models.** They mix up who is who and quote cards that are not in play.
8. **Shortlist from Forge.** Forge's AI proposes three moves and the model picks. A separate, labelled mode, never the default.
9. **Play a seat in the browser.** Today a person needs the command line.
10. **What voting is worth.** Compare 1 vote with several, with help on in both arms. `--compare` only measures help.
