# Specs

Specs say what the code must do. If a spec and the code disagree, one of them has a bug, and the owner decides which.

## The loop

1. **Write** a spec from `TEMPLATE.md` with `status: draft`. In Claude Code: `/new-spec`.
2. **Approve or drop.** The owner reads the draft and runs `make approve SPEC=NNN`. It takes the spec from `main`, or merges the `docs/` branch on GitHub that has it. If there are open questions, it asks once whether to accept their suggestions. To decide one differently, the owner has the draft changed first. For a spec that is on `main` and will not be built, the owner runs `make drop SPEC=NNN BECAUSE='...'`. Both commit to `main` and push. An agent never runs them. *Human gate.*
3. **Build** it on a branch `spec/ID`, following `AGENT_PROTOCOL.md`. In Claude Code: `/build-spec ID`.
4. **Open a pull request**, when the owner asks for one. GitHub runs all of `make verify`: the Python tests on Python 3.9 and 3.13, and the Java tests with Java 21. Any manual checks are done.
5. **Review.** `/review-spec ID` compares the branch with the spec and reports. It fixes nothing.
6. **Merge.** The owner reads the diff and the report, and merges with a merge commit, not a squash or a rebase. Merging is the decision that the spec is implemented. *Human gate.*
7. **Finish.** The owner, or an agent once the owner has merged the pull request, runs `git pull`, `make finish SPEC=NNN` and `git push origin main`. It sets `status: implemented` and deletes the local branch and its worktree. An agent first checks that `git log origin/main..main` shows only the status commit, and pushes nothing else.

If the work stalls, the agent leaves a note in `specs/blocked/` and stops. Keep those notes: they show where specs were unclear.

## Frontmatter

| Field | Meaning |
| --- | --- |
| `id` | Same as the file name, `NNN-kebab-name`. Never reused or renumbered. |
| `title` | For people. |
| `version` | Starts at 1. Goes up when Interfaces, Behavior or Acceptance criteria change. |
| `status` | `draft`, `approved`, `implemented`, `superseded` or `dropped` |
| `depends_on` | Specs that must be `approved` or `implemented` before this one is approved, and `implemented` before it is built |
| `produces` | Files this spec creates |
| `touches` | Existing files it may change |
| `superseded_by` | Only when superseded. Superseded and dropped specs are never deleted. |
| `dropped_because` | Only when dropped: why it will not be built. Directly under `status`. |
| `jobs` | Optional: the measurements the spec ends in, at most one of each kind (spec 020) |

A job is one line: its kind, then settings written `name=value`, with single spaces between them.

    jobs:
      - "format-test samples=5 format=all row=own_side below=40"
      - "benchmark ada=red ben=control_lantern games=100 hours=5 plain-above=12 help-above=46"

Spec 020 lists the settings. A benchmark needs one mark or two. `python3 tools/measure.py NNN KIND` runs a job and judges it.

**Choosing a mark.** The owner approves the spec with its marks, so they are fixed before the run. A mark is compared with the whole 95% range of the result, not with its middle. A mark that comes from an earlier run is as uncertain as that run was. So a spec that wants to beat 42 of 100 puts its mark at 46, not at 42, where 52 wins would pass. With 100 games and a mark of 46, 56 wins or more pass, 36 or fewer fail, and 37 to 55 are too close to call. A format test counts each decision once, so it only settles large differences.

## Size

One spec is at most about 450 lines of code without tests, and five code files. Docs and tests do not count towards the five. If it is bigger, split it.

## Acceptance criteria

Number them `AC-1`, `AC-2` and so on. Each one can be tested alone, and is followed by its check:

    - **AC-1** An empty hand is reported as empty.
      Check: tests/test_play.py::Menus.test_empty_hand

A Java test is named by its file and method, such as `src/test/java/com/dnabusleyllc/magictable/CombatMathTest.java::doubleStrikeCountsTwice`. The method has `@Test` on it, and a file with `@Disabled` anywhere in it counts for nothing.

Use `Check: manual: what to do and what to see` when a test is not possible. While a spec is a draft or approved, a check may name a test that does not exist yet, except on its own branch. Once it is `implemented`, `make verify` fails if the test is missing.

## What `make spec` checks

Frontmatter is complete and valid. Each job can be read, and no kind comes twice. Names match. Dependencies exist and have no loops. Those of an approved spec are approved or implemented. Those of an implemented spec are implemented or superseded. Approved specs have no open questions. A dropped spec has `dropped_because`, and no other spec does. Every criterion has a check. Implemented specs have their files and their tests. On the branch `spec/ID`, the spec with that ID must have them too, also as a draft or approved, so `make verify` fails there until every test is written. `make test` and `make java-test` still run the tests. On GitHub the branch of a pull request counts.

## Specs

005 is built. Build 008 next, from `main`, so its first saved files show the new prompts and the diff for 006 shows what it changed. Measure 005 before building 006, so each gets its own before and after.

## What has been measured

From the records in `benchmarks/`, unless a table says otherwise. `python3 bench.py` lists them.

**Decks with cards that count colors.** Since spec 087 the table pays for such a card, such as Deceit, with the colors that turn its effect on, for every pilot. Before, the effect was often lost. So results of `dimir` and `reanimator`, here or saved, cannot be compared with new ones.

**Red mirror, Gemma 3 4B against Forge's AI.** 20 rounds, 1 vote, commit 2767508, 2026-12-25 UTC.

| | Won-lost | Win rate | 95% range | Unusable replies |
| --- | --- | --- | --- | --- |
| Plain | 0-20 | 0% | 0% to 16% | 10 of 389 calls |
| With help | 3-17 | 15% | 5% to 36% | 8 of 385 calls |

No game was void or drawn, and no move had to be made for the model. A call took about 2 seconds. The ranges overlap, and 20 games per arm is only a quick look, so this does not show that the help wins more games. That takes at least 100 per arm.

`mirror-test.command` plays the same match but does not save its results. To save them, load the model with at least 16,384 tokens of context and run:

    python3 play.py decks/red.txt decks/red.txt --ada local:google/gemma-3-4b --ben ai --compare --games 20 --save

**Control matchup: red against control with Lanterns.** Ada plays `red` and Forge's AI plays `control_lantern`. 1 vote, 2026-12-25 UTC. The model's rows are 20 rounds at commit fa7e50f.

| Who plays red | Won-lost | Win rate | 95% range | Unusable replies |
| --- | --- | --- | --- | --- |
| Gemma 3 4B, plain | 2-18 | 10% | 3% to 30% | 36 of 751 calls |
| Gemma 3 4B, with help | 6-14 | 30% | 15% to 52% | 39 of 565 calls |
| Forge's AI (the yardstick) | 13-7 | 65% | 43% to 82% | none, it is not a model |

**The yardstick** is how often Forge's AI wins with the same deck against the same opponent. In a mirror that is 50% by design. Here the decks differ, so 50% means nothing special, and the model should be compared with the last row. It is itself only 20 games, so it is a rough mark. As in the mirror, the ranges for plain and with help overlap, so this does not show that the help wins more games.

No game was void or drawn, and no move had to be made for the model. About 5% of replies were unusable in the plain games and 7% with help, against 3% and 2% in the mirror. Nobody has looked into why.

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local:google/gemma-3-4b --ben ai --compare --games 20 --save
    python3 play.py decks/red.txt decks/control_lantern.txt --ada ai --ben ai --games 20 --no-view

`--save` needs a model in a seat, so the yardstick has no file in `benchmarks/`. It was counted from the summaries in `games/`, which are not committed.

**The clearer questions of spec 013.** Same matchup, 100 rounds, 1 vote. Before is commit cc2ec8e, after is ea8d519. Specs 013 and 014 came in between, and 014 does not affect this deck.

| | Before | After | Win rate after | 95% range after | Unusable replies after | A clear gain from |
| --- | --- | --- | --- | --- | --- | --- |
| Plain | 8-92 | 13-87 | 13% | 8% to 21% | 241 of 3,592 calls | about 18 wins |
| With help | 42-58 | 41-59 | 41% | 32% to 51% | 165 of 2,591 calls | about 56 wins |

**Neither is a clear gain.** Plain won 5 games more, which can be chance. With help it won 1 game fewer. Little was expected there, because help already takes the model's own side off the menu for damage. No game was void or drawn. In the plain games 4 moves had to be made for the model, and none with help.

**Blunders, spec 025.** The same matchup, 100 rounds with 1 vote, the games of the evening of 2026-12-24. Each is how many times out of how many chances. No model was asked and no game was played.

| Blunder | Plain | With help |
| --- | --- | --- |
| Damage at its own side | 179 of 309 (58%) | 0 of 0 |
| Turn ended with a castable creature | 94 of 597 (16%) | 44 of 663 (7%) |
| Fanatical Firebrand sacrificed for nothing | not counted | 32 of 35 (91%) |

    python3 tools/blunders.py 20261224-211958-1-58561 20261225-014852-100-54275

The table is what `play.py` of the time gives, from before spec 023: all 200 games, none skipped. With today's `play.py` the plain cells are the same, but 4 games with help are skipped, so that arm has 44 of 640 and 29 of 32 in 96 games. In each of the 4 games, help now answers an opening hand differently (spec 023). These counts describe. They do not say whether the play was good.

**One attacker or several, spec 028.** Gemma 3 4B, 83 saved decisions, 5 samples, 2,100 answers, one run at commit a9aea29 on 2026-12-26 UTC. No game was played. The numbers are cases, and a case counts when more than half of its answers do.

| | | today | `reply` | `attack` | `both` | Mark |
| --- | --- | --- | --- | --- | --- | --- |
| P1, sent two or more when that is free | plain | 0 of 20 | 8 | 0 | **13** | at least 10 |
| | with help | 0 of 20 | **10** | 8 | **17** | at least 10 |
| P2, sent everything when one should stay | plain | 0 of 17 | 10 | **0** | 12 | at most 4 |
| | with help | 0 of 17 | 9 | **3** | 14 | at most 4 |
| P3, several numbers when one is asked for | plain | 0 of 16 | 5 | **0** | 5 | at most 1 |
| | with help | 0 of 16 | 4 | **0** | 4 | at most 1 |
| P4, first reply not usable, blocks and exact numbers | plain | 5 of 18 | 7 | **5** | 7 | at most 6 |
| | with help | 5 of 18 | **6** | **5** | **6** | at most 6 |
| P5, unusable replies | plain | 10.5% | 24.3% | **10.5%** | 26.3% | at most 13.5% |
| | with help | 10.5% | 23.2% | **10.5%** | 27.7% | at most 13.5% |

Bold numbers pass. **No format passes, so nothing goes into games.** `attack` comes closest: it breaks nothing, but with help it reaches 8 cases where 10 are needed, and in plain it changes nothing.

**What it says about the cause.** The wording does change how many attackers are sent. The new example alone passes P1 only with help, and both changes together pass it in both modes. But the pilot does not judge better: it also attacks with everything when it should not, and gives several numbers where one is asked for. P2 counts an answer that stays unusable as "everything", as the spec says: with `both` that is 11 of 52 such answers in plain and 21 of 72 with help.

**What the reasons say.** Twenty answers in `both` were read, each the first of its kind in the first cases of the sample that have one. In all 10 with a single attacker where several were free, the pilot compares its creatures and names one as the best. None says that nothing can block them. One mentions that the other creature can block, but none says that it should stay home for that. In the 10 where it sent everything and should not, 5 reasons single out one creature, and all go anyway. None speaks of keeping a blocker, also not in the 2 whose prompt said "you need to keep blockers or win now".

**Advice on sacrificing and on planeswalkers, spec 018.** Gemma 3 4B with help, 50 saved decisions, 5 samples, 800 answers, one run at commit 857976d on 2026-12-26 UTC. No game was played. The numbers are cases, and a case counts when more than half of its answers do.

| | today | `save` | `walker` | `both` | Mark |
| --- | --- | --- | --- | --- | --- |
| M1, used Fanatical Firebrand for nothing | 10 of 12 | 12 of 12 | | 12 of 12 | at most half of today |
| M2, used it when it kills something | 7 of 10 | **8 of 10** | | **10 of 10** | at most 2 fewer than today |
| M3, let the planeswalker live | 10 of 10 | | 10 of 10 | 10 of 10 | at least 4 fewer than today |
| M4, attacked a planeswalker that cannot die | 0 of 10 | | **1 of 10** | **1 of 10** | at most 1 more than today |
| M5, unusable replies | 3.5% | **1.4%** | **1.2%** | **2.0%** | at most 3 points more than today |

Bold numbers pass. M5 is judged against today on the same cases, which is 6.0% for `save` and 3.6% for `walker`. **No format passes, so neither text goes into games.**

**The sacrifice text did the opposite of what it says.** Used for nothing went from 43 of 60 answers to 60 of 60 with `save`. The ability was used more in every kind of case. Of 10 reasons read in `both`, none speaks of saving the creature. One repeats that it can be sacrificed in response to removal. Four name something the damage cannot do, such as destroying a Soul-Guide Lantern.

**The planeswalker text reached the plan and not the choice.** Of 10 reasons read in `both`, most call The Theorist, Jace Beleren a threat or name Nova Hellkite as what can kill him, as the new text does. But no answer in any format attacked him in these cases. In `both`, 46 of 50 answers attacked only the player, and in 44 of those the plan says that the attack goes at him. Without the text, 29 of 50 plans name him too. So here the pilot may not see that the target is part of the line it picks. That is a guess, and this run did not test it.

**Clearer attack menus, spec 033.** Gemma 3 4B, 57 saved attacks, 5 samples, 2,280 answers, one run at commit 75e91c6 on 2026-12-27 UTC. No game was played. The numbers are cases, and a case counts when more than half of its answers do.

| | | today | `ask` | `lines` | `back` | `all` | Mark |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | 0 of 20 | 0 | 0 | | | at least 10 |
| | with help | 0 of 20 | 5 | 5 | 9 | 7 | at least 10 |
| R2, let the planeswalker live | plain | 10 of 10 | 10 | 10 | | | at least 4 fewer than today |
| | with help | 10 of 10 | 10 | 10 | 10 | 10 | at least 4 fewer than today |
| R3, sent everything when one should stay | plain | 0 of 17 | **0** | **0** | | | at most 4 |
| | with help | 0 of 17 | **3** | **0** | 6 | 5 | at most 4 |
| R4, attacked a planeswalker that cannot die | plain | 1 of 10 | **0** | **2** | | | at most 1 more than today |
| | with help | 0 of 10 | **0** | **0** | **1** | **1** | at most 1 more than today |
| R5, unusable replies | plain | 0% | **0%** | **0%** | | | at most 3 points more than today |
| | with help | 0% | 4.1% | **0%** | 6.4% | 4.1% | at most 3 points more than today |

Bold numbers pass. **No format passes, so nothing goes into games.** `lines` with help breaks nothing, but it reaches 5 cases where 10 are needed.

**The target was not hidden.** With the target at the start of the line, the pilot let the planeswalker live in all 150 answers of `lines` and `all`. So the first guess of the spec is not confirmed. In all 50 answers in `lines` with help, it took the first line that has Nova Hellkite, and that line attacks the player. Perhaps it chooses the creature and not the target. That is a guess too, and this run did not test it.

**The attack back made it bolder, not more careful.** `back` sent two or more in 9 free cases, against 5 with the new question alone. But it also sent everything in 6 cases where one should stay, against 3. One of the 6 counts only because most of its answers were not usable. All unusable replies came from four of the 57 cases.

**What the reasons say.** Of 10 reasons read for planeswalkers in `lines`, 9 name The Theorist, Jace Beleren. In 3 of the 10 the reason or the plan says that the attack hits him. All 10 attacked the player. Of 10 answers read where one should stay in `back`, one had no usable reply. None of the other 9 names the attack back or its number, or speaks of keeping a creature at home. Most speak of dealing damage or removing a threat.

**One fact was false in seven cases.** `back` and `all` counted Nova Hellkite as a blocker at home, although it was cast for warp and is exiled at the end of the turn. The spec does not mention warp, and the owner kept the approved version. It changes no verdict: even if all three of the free attacks among them had passed, `back` and `all` would still fail R3 and R5.

**Asking about attacks in steps, spec 034.** Gemma 3 4B, the 57 saved attacks of spec 033, 5 samples, 2,280 decisions with 3,360 questions, one run at commit 4bc810c on 2026-12-27. No game was played. The numbers are cases, and a case counts when more than half of its answers do.

| | | today | `order` | `target` | `each` | Mark |
| --- | --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | 0 of 20 | 0 | 0 | **18** | at least 10, and 8 more than today |
| | with help | 0 of 20 | 0 | 4 | **20** | at least 10, and 8 more than today |
| R2, let the planeswalker live | plain | 10 of 10 | **1** | **4** | **5** | at least 4 fewer than today |
| | with help | 10 of 10 | **1** | 10 | 10 | at least 4 fewer than today |
| R3, sent everything when one should stay | plain | 0 of 17 | **0** | **0** | 15 | at most 4 |
| | with help | 0 of 17 | **0** | **0** | 16 | at most 4 |
| R4, attacked a planeswalker that cannot die | plain | 0 of 10 | 10 | 5 | 4 | at most 1 more than today |
| | with help | 0 of 10 | 10 | **1** | **0** | at most 1 more than today |
| R5, unusable replies | plain | 0% | **0%** | **0%** | **0%** | at most 3 points more than today |
| | with help | 0% | **0%** | **0%** | **0.1%** | at most 3 points more than today |

Bold numbers pass. **No format passes, plain or with help, so nothing goes into games.** A format has to pass R3, R4 and R5, and R1 or R2. `target` with help breaks nothing, but it gains too little: 4 cases in R1 where 10 are needed, and none in R2.

| Picked the first option every time | today | `order` | `target` | `each` |
| --- | --- | --- | --- | --- |
| Plain | 151 of 285 (53%) | 168 of 285 (59%) | 128 of 285 (45%) | 167 of 285 (59%) |
| With help | 161 of 285 (56%) | 164 of 285 (58%) | 163 of 285 (57%) | 244 of 285 (86%) |

`target` asks 1.5 questions for each decision, and `each` 2.4. That is 49% and 140% more than today.

**The order of the lines decides the target.** With the planeswalker lines first, the pilot attacked a planeswalker in 279 of 280 answers where there was one, whether it could die or not. With today's order it did so in 36 of 280. So `order` passes R2 for the wrong reason, and R4 shows it. The pilot mostly picks a creature and takes the first line that has it: in 272 of those 280 answers, and in 244 of 280 with today's order.

**One creature at a time, it says yes to nearly everything.** In `each` it answered `yes` 90% of the time in plain and 97% with help. With help its cases are close to those of a pilot that always takes the first option: 20, 16, 10 and 0 for R1 to R4, against 20, 17, 10 and 0. So passing R1 does not show that it can choose several attackers.

**Asked for the target alone, help made it worse.** In plain it chose the planeswalker first in 36 of 50 answers where it could be killed, and in 18 of 50 where it could not. With help, where the question says which attackers could kill it, that fell to 2 of 50 and 6 of 50.

**What the reasons say.** The first answer to each case was read. In `target` with help, in 9 of the 10 `take` cases the reason or the plan says that Nova Hellkite can kill or remove The Theorist, Jace Beleren, as the fact says, and one of them names his loyalty. All 10 still picked the opponent. Perhaps the pilot answers with a number for the creature and not for the target. That is a guess, and this run did not test it. In the 10 `player` cases, 2 say that he cannot be killed this turn, and none names his loyalty. One of those 2 attacked him all the same. In 10 `hold` cases of `each` with help, none speaks of keeping a creature at home. Several speak of blocking and still answer `yes`.

**Telling the pilot how planeswalkers work, spec 050.** The 57 saved attacks of spec 033 ("old") and 30 more with a planeswalker on the menu ("new"), 5 samples, 2,610 answers for each model, one run each at commit da93979 on 2026-12-28 UTC. No game was played. The numbers are cases, and a case counts when more than half of its answers do. `rule` adds a rule of the game to the instructions, `targets` adds to the help what the attack does to each target, and `both` has both.

Gemma 3 12B:

| | | | today | `rule` | `targets` | `both` | Mark |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | old | 5 of 20 | 4 | | | shown only |
| | with help | old | 17 of 20 | 16 | 18 | 19 | shown only |
| R2, let the planeswalker live | plain | old | 4 of 10 | 3 | | | shown only |
| | plain | new | 3 of 10 | 5 | | | shown only |
| | with help | old | 8 of 10 | 9 | 1 | 1 | shown only |
| | with help | new | 6 of 10 | 9 | 3 | 3 | shown only |
| R3, sent everything when one should stay | plain | old | 1 of 17 | **1** | | | at most 4, or no more than today |
| | with help | old | 5 of 17 | **4** | 6 | 6 | at most 4, or no more than today |
| R4, attacked a planeswalker that cannot die | plain | old | 4 of 10 | 6 | | | at most 1 more than today |
| | plain | new | 7 of 10 | **8** | | | at most 1 more than today |
| | with help | old | 2 of 10 | **2** | 7 | 6 | at most 1 more than today |
| | with help | new | 5 of 10 | **2** | 9 | 7 | at most 1 more than today |
| R5, unusable replies | plain | old | 1.4% | **0.3%** | | | at most 3 points more than today |
| | plain | new | 0.0% | **0.0%** | | | at most 3 points more than today |
| | with help | old | 1.0% | **0.0%** | **0.7%** | **0.3%** | at most 3 points more than today |
| | with help | new | 7.0% | **1.3%** | **0.0%** | **0.0%** | at most 3 points more than today |
| R6, wrong target in `take` and `player` | plain | old | 8 of 20 | 9 | | | at least 4 fewer than today |
| | plain | new | 10 of 20 | 13 | | | at least 4 fewer than today |
| | with help | old | 10 of 20 | 11 | 8 | 7 | at least 4 fewer than today |
| | with help | new | 11 of 20 | 11 | 12 | 10 | at least 4 fewer than today |
| R7, let the planeswalker live | plain | old | 4 of 10 | **3** | | | at most 1 more than today |
| | plain | new | 3 of 10 | 5 | | | at most 1 more than today |
| | with help | old | 8 of 10 | **9** | **1** | **1** | at most 1 more than today |
| | with help | new | 6 of 10 | 9 | **3** | **3** | at most 1 more than today |
| R8, threw away a certain win | plain | new | 6 of 10 | **4** | | | no more than today |
| | with help | new | 0 of 10 | **0** | 1 | 1 | no more than today |

Gemma 3 4B:

| | | | today | `rule` | `targets` | `both` | Mark |
| --- | --- | --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | old | 0 of 20 | 0 | | | shown only |
| | with help | old | 0 of 20 | 0 | 1 | 1 | shown only |
| R2, let the planeswalker live | plain | old | 10 of 10 | 10 | | | shown only |
| | plain | new | 9 of 10 | 10 | | | shown only |
| | with help | old | 10 of 10 | 10 | 10 | 10 | shown only |
| | with help | new | 10 of 10 | 10 | 10 | 10 | shown only |
| R3, sent everything when one should stay | plain | old | 0 of 17 | **0** | | | at most 4, or no more than today |
| | with help | old | 0 of 17 | **0** | **0** | **0** | at most 4, or no more than today |
| R4, attacked a planeswalker that cannot die | plain | old | 1 of 10 | **1** | | | at most 1 more than today |
| | plain | new | 1 of 10 | **2** | | | at most 1 more than today |
| | with help | old | 0 of 10 | **0** | **0** | **0** | at most 1 more than today |
| | with help | new | 1 of 10 | **1** | **1** | **1** | at most 1 more than today |
| R5, unusable replies | plain | old | 0.0% | **0.0%** | | | at most 3 points more than today |
| | plain | new | 0.0% | **0.0%** | | | at most 3 points more than today |
| | with help | old | 0.0% | **0.0%** | **0.0%** | **0.0%** | at most 3 points more than today |
| | with help | new | 0.7% | **0.0%** | **0.0%** | **0.0%** | at most 3 points more than today |
| R6, wrong target in `take` and `player` | plain | old | 11 of 20 | 11 | | | at least 4 fewer than today |
| | plain | new | 10 of 20 | 12 | | | at least 4 fewer than today |
| | with help | old | 10 of 20 | 10 | 10 | 10 | at least 4 fewer than today |
| | with help | new | 11 of 20 | 11 | 11 | 11 | at least 4 fewer than today |
| R7, let the planeswalker live | plain | old | 10 of 10 | **10** | | | at most 1 more than today |
| | plain | new | 9 of 10 | **10** | | | at most 1 more than today |
| | with help | old | 10 of 10 | **10** | **10** | **10** | at most 1 more than today |
| | with help | new | 10 of 10 | **10** | **10** | **10** | at most 1 more than today |
| R8, threw away a certain win | plain | new | 2 of 10 | **2** | | | no more than today |
| | with help | new | 0 of 10 | **0** | **0** | **0** | no more than today |

Bold numbers pass. **No way passes with either model, plain or with help, so nothing goes into games.** A way had to pass R3 to R8 on every sample. R6, the only gain that counts, failed everywhere.

**With 12B, the target lines moved the mistake and did not remove it.** With help and `targets`, it let the planeswalker live in 1 of 10 old cases, against 8 today, and in 3 of 10 new ones, against 6. But it then also attacked planeswalkers that cannot die: 7 old cases against 2, and 9 new ones against 5. So both kinds of wrong target together stay about the same. It also threw away one certain win of 10, which it never did with today's help.

**The rule alone did not help.** With help, 12B let the planeswalker live in 9 of 10 cases of each sample, more than today. Its answers also named another target than they chose more often: the reason did so in 45% on the old attacks, against 33% today, and in 34% on the new ones, against 17%.

**4B hardly changed at all.** In every way and mode, it let the planeswalker live in all 10 cases of each sample, but for one new case with today's plain prompt.

**What it says about the cause.** With 4B, the plan still names another target than the choice in 48% to 73% of the plans that name one, with the rule as without it. So for 4B, not knowing the rule is not the cause. 12B is different: with the target lines, its reason names another target in only 2% to 9%, against 17% and 33% today. There, words and choice agree, but the target is often the wrong one.

**How good the word rule is.** For each model, 10 of the answers in `both` with help that count as naming another target were read, spread over the run. With 12B, the rule misread 1 of 10: "directly at The Theorist" counted as the player. With 4B, it misread 3 of 10: twice the text spoke of the 1 damage that Nova Hellkite deals when it enters, and once of stopping The Theorist from acting. In the others, the text does name the planeswalker, and every attacker went at the opponent.

**With help, a game never asks a `win` case.** The guardrail takes the win. So R8 with help is about understanding, and not about lost games. And the new attacks are the same two decks as the old ones, so nothing here speaks for other matchups.

**Asking 12B for the target first, spec 057.** The same 87 attacks and the same marks, 5 samples, 1,740 answers, one run at commit 87d6e22 on 2026-12-30 UTC. No game was played. The model was `gemma-3-12b-qat`. The spec names `google/gemma-3-12b`, which was no longer on the computer. `target` asks who to attack first, and then which creatures attack that target.

| | | | today | `target` | Mark |
| --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | old | 5 of 20 | 5 | shown only |
| | with help | old | 16 of 20 | 20 | shown only |
| R2, let the planeswalker live | plain | old | 4 of 10 | 9 | shown only |
| | plain | new | 4 of 10 | 9 | shown only |
| | with help | old | 9 of 10 | 3 | shown only |
| | with help | new | 7 of 10 | 4 | shown only |
| R3, sent everything when one should stay | plain | old | 1 of 17 | **1** | at most 4, or no more than today |
| | with help | old | 5 of 17 | 7 | at most 4, or no more than today |
| R4, attacked a planeswalker that cannot die | plain | old | 4 of 10 | **2** | at most 1 more than today |
| | plain | new | 7 of 10 | **0** | at most 1 more than today |
| | with help | old | 3 of 10 | **0** | at most 1 more than today |
| | with help | new | 5 of 10 | **0** | at most 1 more than today |
| R5, unusable replies | plain | old | 0.3% | **0.0%** | at most 3 points more than today |
| | plain | new | 0.0% | **0.0%** | at most 3 points more than today |
| | with help | old | 0.0% | **0.0%** | at most 3 points more than today |
| | with help | new | 2.6% | **0.0%** | at most 3 points more than today |
| R6, wrong target in `take` and `player` | plain | old | 8 of 20 | 11 | at least 4 fewer than today |
| | plain | new | 11 of 20 | 9 | at least 4 fewer than today |
| | with help | old | 12 of 20 | **3** | at least 4 fewer than today |
| | with help | new | 12 of 20 | **4** | at least 4 fewer than today |
| R7, let the planeswalker live | plain | old | 4 of 10 | 9 | at most 1 more than today |
| | plain | new | 4 of 10 | 9 | at most 1 more than today |
| | with help | old | 9 of 10 | **3** | at most 1 more than today |
| | with help | new | 7 of 10 | **4** | at most 1 more than today |
| R8, threw away a certain win | plain | new | 4 of 10 | **0** | no more than today |
| | with help | new | 0 of 10 | **0** | no more than today |

**`target` does not pass, neither plain nor with help. Nothing goes into games.** Of the marks that count, R3 to R8, it misses one with help, R3: it sent everything in 7 of the 17 cases in which a creature should stay at home, and today's question did so in 5. It passes the others.

**With help it chose the target much better.** The wrong target fell from 24 of 40 cases to 7, and it never attacked a planeswalker that cannot die. Its reasons and plans hardly ever name another target than the choice (2 of 134 and 2 of 137 reasons, against 46 of 118 and 23 of 136 today). As the spec says, the help gives away which target is right, so this shows that the pilot uses the fact, not that it worked it out.

**It sends everything more often.** With help it sent two or more in 98 of 100 answers in which that is free, and everything in 36 of 85 in which it is not, against 25 today. It also sent nothing in 8 of those 85. Most of these attacks have no planeswalker, so `target` only asked which creatures attack the opponent. That is so for 6 of the 7 cases and 28 of the 36 answers. **But where it was asked for the target first, it sent everything in 8 of 25 answers, against none today. Those are only 5 cases.**

**In plain it turns to the opponent.** It let the planeswalker live in 9 of 10 cases of each sample, but it threw away no certain win, against 4 of 10 today.

**What the reasons say.** The first answers of `target` with help in sample 1 were read, for the 20 `take` and the 20 `player` cases. 35 of 40 follow the fact: 15 of 20 chose a planeswalker that can be killed, and 20 of 20 left alone one that cannot. Only 1 of 40 names the fact, that an attacker can kill him. Most of the others speak of a threat to remove, or of the life that the opponent has left. Several reasons count wrong, such as `5 life, and Nova Hellkite can deal 4 damage. This is lethal`.

**The same with Gemma 4, spec 057.** The same 87 attacks, questions and marks, 5 samples, 1,740 answers, one run at commit 4eafdf7 on 2026-12-30. No game was played. The model was `google/gemma-4-12b-qat`, without thinking.

| | | | today | `target` | Mark |
| --- | --- | --- | --- | --- | --- |
| R1, sent two or more when that is free | plain | old | 14 of 20 | 18 | shown only |
| | with help | old | 20 of 20 | 20 | shown only |
| R2, let the planeswalker live | plain | old | 3 of 10 | 10 | shown only |
| | plain | new | 8 of 10 | 10 | shown only |
| | with help | old | 10 of 10 | 4 | shown only |
| | with help | new | 8 of 10 | 6 | shown only |
| R3, sent everything when one should stay | plain | old | 8 of 17 | 11 | at most 4, or no more than today |
| | with help | old | 16 of 17 | **13** | at most 4, or no more than today |
| R4, attacked a planeswalker that cannot die | plain | old | 1 of 10 | **0** | at most 1 more than today |
| | plain | new | 0 of 10 | **0** | at most 1 more than today |
| | with help | old | 0 of 10 | **0** | at most 1 more than today |
| | with help | new | 1 of 10 | **0** | at most 1 more than today |
| R5, unusable replies | plain | old | 0.0% | **0.0%** | at most 3 points more than today |
| | plain | new | 0.0% | **0.0%** | at most 3 points more than today |
| | with help | old | 1.0% | **0.0%** | at most 3 points more than today |
| | with help | new | 0.0% | **0.0%** | at most 3 points more than today |
| R6, wrong target in `take` and `player` | plain | old | 4 of 20 | 10 | at least 4 fewer than today |
| | plain | new | 8 of 20 | 10 | at least 4 fewer than today |
| | with help | old | 10 of 20 | **4** | at least 4 fewer than today |
| | with help | new | 9 of 20 | 6 | at least 4 fewer than today |
| R7, let the planeswalker live | plain | old | 3 of 10 | 10 | at most 1 more than today |
| | plain | new | 8 of 10 | 10 | at most 1 more than today |
| | with help | old | 10 of 10 | **4** | at most 1 more than today |
| | with help | new | 8 of 10 | **6** | at most 1 more than today |
| R8, threw away a certain win | plain | new | 0 of 10 | **0** | no more than today |
| | with help | new | 0 of 10 | **0** | no more than today |

**`target` does not pass, neither plain nor with help. Nothing goes into games.** With help it misses one mark, R6 on the new attacks: 3 fewer wrong targets than today, where 4 are needed. It passes R3 only because today's question sends everything in 16 of the 17 cases. `target` still does so in 13, and Gemma 3 12B did so in 7.

**With help it chose the target better, in plain worse.** With help the wrong target fell from 19 of 40 cases to 10. In plain it let the planeswalker live in all 20 cases.

**It attacks with everything.** That is so with either question, and more with help than without.

**What kind of deck the opponent has, spec 019.** `reading.py` on 772 saved games, all from Ada's seat, one run at commit c65aed2 on 2026-12-26. No model was asked and no game was played. Bold numbers miss their mark.

| | Mark | `red` | `control_lantern` | `dimir` |
| --- | --- | --- | --- | --- |
| Saved games | | 180 | 521 | 70 |
| **`read`, full library** | | | | |
| Sure and wrong | at most 5% | 0% | 0% | 0% |
| Any wrong answer | at most 20% | 0% | 3.5% | 0% |
| Changes from one kind to another | at most 10% | 0% | 3.3% | 0% |
| First right by their turn 4 | at least 70% | 97.0% | 98.1% | 87.1% |
| **`read`, deck left out** | | | | |
| Sure and wrong | at most 5% | 0% | 0.4% | 0% |
| Any wrong answer | at most 20% | 2.2% | **81.0%** | **68.6%** |
| Changes from one kind to another | at most 10% | 1.1% | **67.6%** | **22.9%** |
| **`by_cards`** | | | | |
| Sure and wrong | at most 5% | 0% | 0% | 0% |
| Any wrong answer | at most 20% | 2.2% | 2.1% | **41.4%** |
| Changes from one kind to another | at most 10% | 1.1% | 1.0% | 2.9% |
| First right by their turn 6 | at least 60% | 92.9% | 70.4% | **37.3%** |
| **Dealt hands**, `read`, deck left out, sure and wrong | at most 5% | 0% | 0% | **11.5%** |

The other six decks pass the mark for dealt hands. Those are not games. `auras` has one saved game, so it has no marks for saved games.

**7 of 40 marks are missed, and only `red` passes all of its own. The second half of backlog item 23 stays blocked.** With the full library `read` passes every mark. So it works when the opponent's deck is one it knows. When it does not know the deck, it often takes `control_lantern` for midrange and `dimir` for control. They share about half their cards, and the library takes the one it knows for the one it does not. The cards themselves find `red` and `control_lantern`, and seldom `dimir`.

**The two sure and wrong games** are `20261224-212409-3-60671`, Ben's turn 5, and `20261224-233810-52-52818`, Ben's turn 6. In both, the opponent was `control_lantern` with that deck left out. The library then holds no copy of it, but it still holds `dimir`, which shares 32 of its 60 cards. The lands it has in common with `dimir` (Watery Grave, Gloomlake Verge, Shipwreck Marsh, Restless Reef) made the library say midrange from their turn 2, and 0.98 or more from their turn 3. The limit of 0.85 for one way alone held that back for some turns. Then Seasoned Cryomancer and Sphinx of False Conclusions, creatures that cost 3 and 4 or more, made the cards say midrange too, and the answer became sure.

**The same deals, spec 029.** Two runs of the same thing: red with help, played by Gemma 3 4B, against Forge's AI with `control_lantern`. List 1, 100 rounds each, 1 vote, commit 55ae360, one after the other on 2026-12-27 UTC.

| | Won-lost | Win rate | 95% range | Unusable replies |
| --- | --- | --- | --- | --- |
| First run | 37-63 | 37% | 28% to 47% | 174 of 2,445 calls |
| Second run | 38-62 | 38% | 29% to 48% | 175 of 2,532 calls |

    First:  2026-12-27 08:32  55ae360  google/gemma-3-4b (Ada)  with help, votes 1
    Second: 2026-12-27 10:42  55ae360+  google/gemma-3-4b (Ada)  with help, votes 1
    100 deals. Won by both 24, by neither 49, only by the first 13, only by the second 14. 0 left out.
    Could be chance: a split this uneven comes up 100% of the time by chance.
    Same winner in 73 of 100 deals. Unrelated deals would give about 53.

**The same deals help.** 27 deals had different winners, where unrelated deals would give about 47. That is 0.57, so a comparison needs about 57% of the games it needed with random deals. The number is rough: with 100 deals it could be anywhere from about 0.4 to 0.8.

**These two runs are the baseline** for later runs with help on list 1: `benchmarks/20261227-083245-google-gemma-3-4b.json` and `benchmarks/20261227-104213-google-gemma-3-4b.json`. No game was void or drawn. 2 moves had to be made for the model in the first run and 1 in the second.

**Why the second run has a `+`.** The `+` means that git saw a change when the run started. The change was the result file of the first run, which had just been saved and was already staged. No other file of the project had changed, so both runs played the same code.

**Log lines that name a hidden card, spec 049.** Counted on 2026-12-27, before the table left them out, in every saved game that has a transcript of a model's seat:

| | |
| --- | --- |
| Games in which Gemma 3 4B had a seat, with a transcript | 973 |
| Log lines it was told | 94,794 |
| Lines that the rule would have left out | 35, in 13 games |
| Of these, about a card in the opponent's hand | **0** |

All 35 are a card of the model's own that came back to its hand, in games where it played `control_lantern`. None is in a benchmark run, so the old results still hold.

**Attacks on planeswalkers by Gemma 4 with help, spec 079.** In 308 saved games of `red` against `control_lantern` there were 208 attacks in which one attacker had the power to kill a planeswalker. In 177 of them it sent nothing at any planeswalker. Nobody knows how often that was wrong. By the strict rule of spec 050 only 11 of these attacks were clear, and it missed all 11. The trial of spec 079 has not been played.

**The trial of `--target-first`, spec 079: it does not pass.** Played once, on 2026-12-30, from commit 4c03d3c: `google/gemma-4-12b-qat` with help, one vote, without thinking, `red` against `control_lantern` played by Forge's AI, 200 games without the switch and 200 with it, on the deals of list 3.

| | Without the switch | With it |
| --- | --- | --- |
| Games won | 148 of 200 | 144 of 200 |
| Deals won by this run alone | 24 | 20 |

- T1, at least 190 deals count: met. All 200 count, and no game was void.
- T2, more deals won with the switch, and more than chance: **not met**. `bench.py` says `Could be chance`, 65%.
- With the switch the question was asked in two steps in 249 attacks. In 31 of them the model chose a planeswalker, and in none did a step fail.
- The first 20 attacks at a planeswalker, read one by one in the saved games: 18 killed it. In the other two a blocker stopped the only attacker. So the attacks were not bad ones. There were only 31 in 200 games, and they did not show up in the wins.
- The trial can miss a small gain, see the spec. It says "not shown", and not "no gain". Nothing changes in games. A later spec removes the switch.

The records are `benchmarks/20261230-223224-google-gemma-4-12b-qat.json` and `benchmarks/20261231-011349-google-gemma-4-12b-qat.json`.

## Backlog

Not specs yet. In the order that seems most useful.

1. **Hidden-hand viewer test.** Check that a person's view blanks the opponent's hand and leaves its cards out of the card text. Debt 9. Done for the Java app in spec 044, and still open for `viewer.py`.
2. **`make smoke` exit code.** Fail when the game is void. Debt 8.
3. **Java scenario tests.** Done in spec 016: tests set up a board, ask for `facts` and check the answer. The items on play below lean on that math.
4. **Wins that need more than one spell.** Dropped, see spec 026. Today only one burn spell or damage ability plus the attack is checked. In the saved games of the red deck the pilot missed such a win in 0 of 238 games with help and in 1 of 188 plain ones, which it won anyway.
5. **Stale archive check.** Fail when `runtime.zip` is older than the Java source.
6. **Shorter prompts for small models.** They quote cards that are not in play.
7. **Shortlist from Forge.** Forge's AI proposes three moves and the model picks. A separate, labelled mode, never the default.
8. **Play a seat in the browser.** In the Java app a person plays Forge's AI in the browser: spec 044 is the server side, 045 the page, and 046 clicking the cards and following the opponent's turn, step O of `docs/java-move.md`. Done with spec 046.
9. **What voting is worth.** Compare 1 vote with several, with help on in both arms. `--compare` only measures help.
10. **Reveals that come with a choice.** When a choice brings its own `DelayedReveal`, other than a discard, the seat is not shown those cards, so it knows less than it should. Found by reading the code, not reproduced.
11. **Image keys are never set up.** `Duel` never calls `ImageKeys.initializeDirs`, so Forge's AI search can crash with a `NullPointerException` and fall back to simpler play. Seen in a red vs reanimator game.
12. **Help off for people.** `guard` already skips a person, but what is always on still trims their menu: duplicate actions, X values, an action tried three times, and forced choices. That should only apply to models. The browser seat does it right: it offers every legal choice (spec 045). The command line still trims.
13. **Say your move.** A person can type or dictate "tap Watery Grave and Island to cast Countersculpt targeting Burst Lightning". It is matched only against legal choices, confirms when unsure, and recognises speech on this computer only. Needs item 8, the browser seat, first. Step 1, a field for typing that the dictation of the computer can write into, is drafted as spec 098. A microphone in the page can follow.
14. **Brawl, then two-player Commander.** A commander in the deck file, starting life, the command zone and its extra cost in the prompt and the viewer, and commander damage. Check how much longer a 100-card singleton deck makes the prompt. The first part is spec 041: the game's process plays both formats, and the page and the replay show the commanders. The second is spec 062: a person plays both in the browser. Still to do: models and the check of the prompt.
15. **Four-player Commander.** Needs more than one opponent in the prompt, the help, the controller and the viewer. After item 14.
16. **Move the app to Java and Spring Boot.** Planned in `docs/java-move.md`, with the decisions in `docs/adr/0005-move-the-python-side-to-java.md` and `docs/adr/0007-models-stay-in-python.md`. Everything about models stays in Python. The first step is spec 008. Item 3 is step B of that plan. Step C, finished games in the Java app, is spec 024. The first part of step D, one game started from the command line, is spec 031. New game, Stop and sets of games in the Java app, step D3, are spec 037. Items 1, 8 and 12 are in step O, which is specs 044, 045 and 046, all three built. Step P, a model in a seat of the app, is specs 042, the pilot, and 043-models-in-the-java-app, the app's side.
17. **Name the pick.** Superseded. The model was to answer with the move as well as its number. Spec 009 tried it on saved prompts, and it made things worse: damage at its own side went from 45 of 85 answers to 73 of 85. Spelling out the targets instead brought it down to 21 of 85, and to 15 of 84 with the opponent listed first. Specs 012 and 013 follow that up.
18. **Blunder counts in each benchmark.** Done in spec 025. Damage at its own side, turns ended with a castable creature, and Fanatical Firebrand sacrificed for nothing. Picks that don't match the reason are left out, because no rule can judge that.
19. **Deck suggestions.** After a batch of games, report how often each card is drawn, cast and stuck in hand, and the win rate when it is drawn. Suggest swaps and test them against the same decks. List cards the pilot never plays separately, because that is about the pilot and not the card. The report, without swaps, is built in spec 084.
20. **Play friends over a private network.** Only friends the owner invites, never open to anyone online. No accounts and no hosted server. The game runs on the owner's computer, and friends connect over a private network such as Tailscale. A setting lets the server answer other computers, and it is off by default. An invitation is a link that is good for one seat in one game. A friend sees only their own side: the other hand and the link of the other seat never reach their browser. It comes after the browser seat, item 8 and step O of `docs/java-move.md`, which must work for either seat from the start, not only for Ada. Then, in this order: invite a friend; reconnecting, a time limit and conceding; a friend's own deck. It changes the rule that servers listen on 127.0.0.1 only, so it needs a new ADR. The opponent's deck name must not reach a friend's browser before the game is over: not in `/game`, and not in the label of a game that is still on. The page itself no longer shows it (spec 053). The first of the three parts, inviting a friend, is built, as two specs with ADR 0008: 063, the server, and 064, the page.
21. **Deck builder in the browser.** First version: paste a deck in Arena's format, check it against the format's rules with Forge's card data, edit it, save it, start a game with it, and copy it back out in Arena's format. Later: card search, and a link to item 19 so its suggested swaps can be applied and tested. Step Q of `docs/java-move.md`, after starting a game from the browser. The first version is built, as three specs: 059 reads and checks a deck, 060 saves it and starts games with it, and 061 is the page. Still to do are card search and the link to item 19.
22. **Matchup grid.** Play aggro, midrange and control against each other from both seats, and report it as one table, so a change is judged across all of them and not on one matchup.
23. **Read the opponent.** The first half, saying what kind of deck it is, is drafted as spec 019. Compare the cards the opponent has shown with a library of known decks. Tell the pilot the likely type and how sure it is, with a short written plan for that type. It never uses the opponent's real list. It counts as help. Test it on saved games first: by which turn is it right?
24. **Stop endless loops.** Drafted as spec 014. If the pilot gives the same answer to the same question several times in a row and the board has not changed, take that option off the menu. The loop can alternate between two questions, so "in a row" must count each question separately. Also give each game a time limit, after which it is void and the next game starts. Seen in `games/20261224-204918-4-60297`: Superior Spider-Man copied Superior Spider-Man 315 times.
25. **Save sacrifice abilities.** Tested in spec 018: with the advice the pilot used the ability more, so it did not go into games. The pilot uses Fanatical Firebrand almost as soon as it can. In the first 41 games of the run that started on the evening of 2026-12-24, it sacrificed 18 of the 19 it cast with help, and 22 of 22 without. Add one line of advice when a creature's ability costs the creature itself: it can be used at any time, also in response to removal, and is usually best saved until the creature would die, or until the damage wins the game or kills something. Advice only: the option stays on the menu. It counts as help. Test it on saved decisions first. Spec 018 tests this together with item 27, whose text may send more burn at Jace. See there.
26. **Check colors in the opening hand.** Drafted as spec 023. With help, code keeps any hand with two to five lands. It counts lands but not colors, so a red hand with two Soulstone Sanctuaries and no Mountain is kept. Keep a hand only if its lands can cast at least one of its cheap cards. This matters most for decks with two colors. It counts as help. Seen without help in `games/20261224-221411-22-49989`: the only land was a Soulstone Sanctuary, and the model kept the hand.
27. **Say what a planeswalker is worth.** Tested in spec 018: the pilot planned to attack the planeswalker and still picked the player, so it did not go into games. Spec 033 tried menu lines that name the target first: the pilot still never killed the planeswalker. Spec 034 asked for the target first: no format passed. With help the pilot chose the planeswalker in 2 of 50 answers where it could be killed, although its reasons say that it could. Spec 050 told the pilot the rule and what the attack does to each target: no way passed. Gemma 3 4B did not change, and 12B then also attacked planeswalkers that cannot die. Spec 057 asked 12B for the target first: with help it chose far better, but it attacked with everything more often, and did not pass. The pilot rarely attacks planeswalkers, and does it less with help than without. In the first 54 games of the run that started on the evening of 2026-12-24, with one of Ben's Jaces on the attack menu, 3 attacks out of 57 chances went at him with help, and 10 out of 37 without. The facts about attacking only count damage to the opponent's life total, which may push the model towards the face. When the opponent has a planeswalker, add a fact: its loyalty, what it does each turn, and which attackers could kill it this turn. A fact only, no rule: attacking the player can be right. It counts as help. Test it on saved decisions first. The text of spec 018 may also send more burn at Jace: it is shown on the pilot's own turn, so also when it casts burn and picks a target. That is a guess, and 018 does not test it. In the 100 games with help of the evening of 2026-12-24, 17 of the 22 burn spells aimed at a planeswalker in lost games did not kill it. See item 32.
28. **Dimir against control, 20 rounds.** Play `dimir` against `control_lantern` with help, to see the fixes of spec 014 in real games. Waits for that spec: about 1 game in 6 of this matchup runs into the endless Superior Spider-Man loop, so a run would hang. The fixes themselves are proved by tests.
29. **Playing field layout and color.** Drafted as spec 017. In the viewer, each player's half scrolls by itself when its cards don't fit, after the cards first shrink a little. Life, hand and the phase bar stay in place. Each half's background is a dark, muted tint of its deck's colors: a gradient in WUBRG order if there are several, and grey for a colorless deck. Text and highlights must stay readable on all of them.
30. **Menace when you attack.** Done in spec 027, together with three other mistakes in the sure attack: Fanatical Firebrand was counted twice, Hired Claw's attack trigger was not counted, and an attacker counted although the burn could use it up.
31. **Visible cards that make a "certain" win wrong.** The sure attack does not look at a blocker with lifelink, a creature that can block two attackers, or permanents that prevent damage, gain life, punish spells or limit how many can be cast. With one of those on the table, `facts` can say "THAT WINS THE GAME" when it does not, and help then takes that win without asking. It is as wrong for the attack alone as for a burn spell plus the attack. Say there is no sure win when such a card could change the result. Not seen in a saved game. Found while drafting spec 026.
32. **Can this burn kill that planeswalker.** The pilot aims burn at a planeswalker that survives it. Items 32 to 36 come from the 100 games with help of the evening of 2026-12-24, `red` against `control_lantern`, 42 won and 58 lost. Differences between won and lost games do not prove a cause. The Theorist, Jace Beleren was on the table in 57 lost and 26 won games, and by Forge's turn 10 in 39 lost and 9 won. Burn went at a planeswalker that survived in 12 lost games and 1 won: 17 of the 22 such spells in lost games did not kill. Example: `20261225-005728-83-51857`, Ada's turn 8, a kicked Burst Lightning at Jace on loyalty 6 with the opponent at 7 life. The next burn spell would have won. When burn can go at a planeswalker, say whether it kills it. That is a fact and counts as help. Test it on saved decisions first, together with the text of spec 018.
33. **Haste creatures cast before combat.** The pilot attacks first and casts a creature with haste afterwards, so it does not attack that turn. Seen in 27 lost and 8 won games: 36 of 227 casts in lost games and 11 of 146 in won ones. In 13 of the lost games the opponent had no untapped creature. In 2 it threw away a certain win: `20261224-231038-42-59132`, Ada's turn 8, and `20261224-225030-35-51326`, Ada's turn 7. The check for a win counts burn plus the attack, but not a creature with haste in hand. Two parts: a fact or short advice before combat, and that check. Both count as help.
34. **What can be cast after the draw step.** Jace's trigger stops the game in the pilot's draw step, where only instants and abilities are on the menu. The pilot spends its mana there, and then cannot cast the creatures in its hand. Seen in 21 lost and 7 won games. Example: `20261224-222241-24-54060`, Ada's turn 5. The stop comes only with Jace, so part of the difference between lost and won is Jace himself. Say in that step that the main phase comes next, and which cards in hand can be cast then. The first is clearer wording, the second is a fact.
35. **Soulstone Sanctuary.** Two mistakes, seen in 19 lost and 16 won games, so they do not separate the two. It is played before a Mountain, so no red card can be cast (15 lost, 10 won). And {4} is paid to make it a creature when it already is one, which it stays (8 and 8). Example: `20261225-014150-98-51698`, Ada's turns 1, 2, 6 and 8. The second can be a fact on the menu line: it is already a creature. The first is close to item 26.
36. **Attack with more than one.** Tested in spec 028: other wording makes it send more, but also when it should not, so nothing went into games. Spec 033 tried clearer menu lines and a fact about the attack back: no format passed. Spec 034 asked about each creature by itself: the pilot then sends nearly everything, also when one should stay. With two or more possible attackers and no announced win, the pilot sent exactly one in 128 of 129 attacks: 60 of 60 in lost games, 68 of 69 in won ones. In 61 of them the opponent had no untapped creature. Plain games are the same: 128 of 128. Example: `20261224-213701-8-49736`, Ada's turn 7, three could attack and only Soulstone Sanctuary did. The reply example with one number is part of the cause.
37. **Benchmarks on the same deals.** Done in spec 029. Both arms of a benchmark, and every later run, play the same list of seeds, and `bench.py` compares them deal by deal. In two equal runs of 100 deals, 27 had different winners, where unrelated deals would give about 47. So a comparison needs about 57% of the games it needed before. Those two runs are the baseline on list 1 ("What has been measured").
38. **Damage divided as you choose.** When a spell or ability divides damage or counters, the seat picks the targets and nothing sets the shares. By reading, dealing the damage then fails. Not reproduced. Every pilot has this, so it is a bug to fix for everyone. Found while drafting spec 030. Seen while drafting spec 041: a seat that answers at random crashed a game, because `getDividedValue` is null. So it is real. Reproduced on 2026-12-30: it crashes the game with a single target too. Built in spec 082.
39. **What card ids give away.** Forge numbers the cards of both decks when a game begins, each deck in the order of its card names. So an id says a little about the deck list, and most about a face-down card. The text and the `SeatView` both show these ids. Fix both at once, before anyone plays a deck with face-down cards. From spec 030. Since spec 083 a face-down card has another number, that says nothing. What the numbers of face-up cards say about the deck list stays: it is very little, and hiding it means changing how Forge starts a game or translating its log.
40. **An index of all games in SQLite.** Built in spec 047. `python3 tools/games_db.py` reads the files in `games/` into one database file, `build/games.sqlite`, with one row for each game and one for each turn. The files stay the original: the database can be deleted and rebuilt, is never committed, and nothing lives only in it. All database code is in one module, with plain SQL and simple column types, so that Postgres stays possible later. It uses Python's own `sqlite3`, no packages. Its first use is item 41.
41. **Win probability.** The first step, without the model itself, is built in spec 048: `training/data.py` and `training/evaluate.py`. The owner writes the model. A small model, trained on saved games, gives each side's chance to win at every turn. There are two versions. One uses only what that player can see, for live games. The other uses everything, both hands and the order of the libraries, for replays only. A live game never shows a number that depends on hidden cards. Replays save both hands today, but only the size of each library, so its order has to be saved or worked out first. First step: train and test offline, split by game and not by turn, and judge for each matchup how well the stated chances match the results. Uses after that: a graph in the replay, finding blunders as drops in the chance, and comparing two runs with fewer games. Needs item 40 first. Spec 072 puts the chance on the page, from the model that sees what one player sees. Still to do: the model for replays that sees everything, the graph and the blunders.
42. **Card art.** Built in spec 056, in the Java app. The page shows card pictures from Scryfall. This is on by default, and one setting turns it off. Pictures are never shipped or committed: the server on each computer fetches a picture from Scryfall when the card first shows up, and keeps it in a folder that is never committed. The page itself still loads nothing from other sites. The server stays under Scryfall's request limit. Without a network, saved pictures still show, and a card without one looks as it does today. Scryfall's image rules apply: artist and copyright stay visible, and a picture is never stretched, recolored or covered. So names, power, counters and damage go next to the picture, not on it, and stay readable. No mana symbols without permission. A picture is only fetched and sent for a card that this player may see, so neither a picture nor a request for one can give away a hidden card. Tokens get pictures too. It is for the live page, replays and the browser seat. It comes after the browser seat (item 8, step O of `docs/java-move.md`), so that it is built once, for the final layout. Before it is built, check Wizards' fan content policy, and read Scryfall's current limit and image rules.
43. **The error menu comes back after Cancel.** Done in spec 055. When a set ends with an error, the menu opens with it, and opens again about 1.5 seconds after every Cancel, until a new set starts. `viewer.html` keeps "already seen" on an object that the next poll replaces. It is the same with `app.py` and the Java app. Reproduced on 2026-12-27 with the page's own function in Node. From spec 037.
44. **Check a spec's tests on its branch.** Done in spec 055. `make verify` looks for the tests a spec names only when the spec is `implemented`. So a missing one shows only when `make finish` refuses, after the merge. It happened with spec 038. On the branch `spec/ID`, `make verify` should already ask `has_test` in `tools/speccheck.py` for every test that this spec names. GitHub's run has to know the branch too. And `has_test` finds a Java test only if it has no parameters: it should find one with parameters, or say that this is the reason. Small.
45. **Count turns the players' way in the prompt.** A model still reads Forge's number, which counts both players. In `Seat.you` only: `== Turn 7 (YOUR TURN) MAIN1 |` would become `== Your turn 4, MAIN1 |`, the opponent's turn `== Opponent's turn 4, MAIN1 |`, and `Turn: Turn 8 (opponent)` in the recent events `Opponent's turn 4`. No hurry, and test it on saved decisions first: it changes nearly every prompt, so the two baseline runs of spec 029 no longer compare with later runs. There is little to win, as 52 of 28,921 saved reasons name a turn by number, and small changes of wording have made this model worse before (specs 009, 018 and 028). The test asks whether it does harm: the same saved decisions with today's words and the new ones, with no rise in unusable replies or in blunders. That costs no game. If it passes, it goes into games with the next wording that passes a test. From spec 039.
46. **A misspelled card in a Constructed deck is accepted.** Done in spec 055. Forge makes an empty card of that name, and the game goes on with it. Brawl and Commander decks are checked (spec 041). Constructed decks should be refused too. Small.
47. **A face-down commander can be recognized.** While it is face down on the battlefield, the damage list names it when it hits (`commanderDamage`), and its card id is the same as in the command zone. Neither deck in the repository can turn a commander face down. See item 39 for ids. From spec 041. Spec 083 gives a face-down card another number. The damage list goes on naming the commander, because the player who is hit must be able to count to 21.
48. **The cost shown for Liesa is too high.** Liesa, Shroud of Dusk replaces her commander tax with life by an effect that works only on the stack. So the page shows {2} too much for each time she was cast before, on the bar and in the choice that casts her from the command zone (spec 062). From spec 041.
49. **Cloud models with your own key.** A player names a model of any service that speaks the OpenAI chat format and gives their own API key. Spec 051 does so in `play.py`, and spec 052 in the tools that ask saved decisions. The menu of the Java app gets its own spec after 043.
50. **Seats of models are told about cards in the opponent's hand.** Some lines of Forge's log name a card in a hand, such as a spell that Forge's AI could not cast. Spec 044 keeps them from a person in the Java app. A model and a Claude agent still get them. Done in spec 049. `runtime.zip` has it from the rebuild of spec 045.
51. **`Discard` names a card that goes to the library.** A card such as Library of Leng can put a discarded card back into the library, and Forge's `Discard` line names it all the same. No deck here has one. From spec 044.
52. **A coach for a person's seat.** While you play against an AI, a model says which move it would make and why. It sees only your seat, cannot act, and is off by default. There is no coach when both seats are people: the server refuses it, and `Coach.allowed` of spec 066 stays as it is. Drafted as four specs, built in this order: 068 puts the table's combat math into the view of a person's seat (built), 065 is the program that asks the model, 066 the app (built), and 067 the page and the statistics. Done in specs 065 to 068, with the new words in `INTENT.md` that spec 065 proposed. Later: a test of its advice on saved decisions.
53. **What the first game with a friend showed, and no spec has yet.** The order of triggers is not clear. The ending is flat. `Waiting for Ben` does not say what is meant. Say `Keep` and `Mulligan` in place of `yes` and `no`. Show Auras on their creature. A player without a mouse cannot see the text of a card. From spec 071. Auras are in spec 075. The rest is spec 085, which also puts lands at the left of a hand, marks the card you just drew and shows whose turn begins. Built in spec 085.
54. **Two permissions that the page cannot name.** With Karador, Ghost Chieftain and Lurrus of the Dream-Den, a card in the graveyard is offered twice, once for each permission. Which one is used matters, and the page only calls them `(1 of 2)` and `(2 of 2)`. The view would have to say which card permits each. From spec 070.
55. **A download for the Mac.** Spec 069 is the download for Windows. The Mac follows in a spec of its own: what is in it, how it is built without a warning that stops people, and how it is updated. From spec 069.
56. **Models on Windows.** The download plays Forge's AI only. Local models, cloud models and the coach need Python, and Windows needs work of its own for it. From spec 069.
57. **Host a friend from the Windows download.** It needs Tailscale Serve on Windows and a way to give `--friends` to the installed app. From spec 069. Drafted as spec 110.
58. **Card pictures for a friend.** A friend sees only names and text. The first one who played asked for the art. Built in spec 074: the app fetches the pictures of all cards of both decks when such a game starts, and the friend gets them all at the same moment, so that how fast one comes says nothing about a hand.
59. **See what a card is on, what it copied, and what lies in the piles.** From the first game with a person as the friend. Built in spec 075.
60. **Play from the middle.** From the third game with a friend: no panel at the bottom, and phases that can be clicked. Drafted as spec 076.
61. **See that something happened.** From the same game: damage off the toughness, a sign for new creatures, movement, and pictures in the hand. Drafted as spec 077.
62. **Sounds.** A sound when a spell is cast and when damage is dealt, made by the page itself, with a button to turn it off. Built in spec 078, which also adds a chime when your turn starts.
63. **Ask for the target first, in games.** With help, Gemma 4 rarely attacks a planeswalker, and saved decisions cannot say whether that costs games. A switch for a trial of 200 games with it and 200 without, on the same deals. Spec 079. The switch is `play.py --target-first`. The trial was played on 2026-12-30 and did not pass, see the results above. A later spec removes the switch.
64. **Play again with a friend on the same link.** A friend tried the old link for the second game and could not join. One link for all games until the app is closed, and the friend's page goes on by itself. Built in spec 080.
65. **A graph of the chance to win.** One line over all turns, from the numbers of spec 072, and a click goes to the turn. Built in spec 081.
66. **See that the friend's page has gone away.** `Waiting for Ben` looks the same when Ben thinks and when Ben closed the browser. The server could notice that nobody has asked for a while. It needs a rule on what each side is told. From spec 085.
67. **A chance to win that knows the decks.** An idea of the owner, not planned yet. Today's number (spec 072) knows life, lands, creatures and the number of cards in hand, and nothing of what is still in a library. It should know the player's own decklist and the opponent's, how likely the opponent is to get to a win, and how likely the player is to draw a card that wins. Three steps: the odds of drawing a winning card, from the decklist minus the cards seen; a new model with what is left in both libraries, such as burn, creatures, removal and lands; and, for finished games only, Forge's AI playing the position to its end many times. While a person plays, the number must not use the real decklist of the opponent, because that would give away hidden cards. It uses a best guess at it in place of that, from the cards the opponent has shown so far: each known deck gets a score for how well it fits, and what is probably left follows from those. It has to be able to say that it does not know a deck, and it is tested with decks it has not seen. Replays and games that are only watched may use both decklists. It needs games with more decks than the few that most saved games have. See item 41.
68. **Name a card without knowing its exact name.** For cards such as Petrified Hamlet: names while typing, close enough counts, and a description such as "black blue land that becomes a 4/4 shark" finds it too. Built in spec 086.
69. **One click does not waste a card.** Evoke without a question, colors paid wrongly, X that cannot be paid, tapping lands by hand, cards that slide under the mouse. Built in spec 087.
70. **The page says what happened.** Blocks, targets, X, spells that did nothing, the first hand while you wait, and about ten small things. Built in spec 088.
71. **The page in files that people can read.** The source of `viewer.html` split by subject, with one statement on each line, put together by `make page`, and with Prettier as a check from then on. No change in what the page does. Known debt 6 of `docs/ARCHITECTURE.md`. Drafted as spec 089.
72. **The format of Java and Python is checked.** Everything is formatted once, and `make verify` checks it from then on, with fixed versions of google-java-format and ruff. Drafted as spec 090.
73. **The coach reads the board right.** It is told where a card is, what it does, how much mana there is, and which spells can only hit your own cards. And the page keeps its reason in sight. Drafted as spec 091.
74. **Easier for a new player.** Triggers put in order by themselves, with a setting for by hand, a lasting sign that it is your turn, a gold line that says what it is, and a sound for a win and a loss. From a test with a newer player. Drafted as spec 092.
75. **Lands at a glance.** Tapped and untapped ones apart, colored signs for the mana that a land can make now, and plain sentences for complicated lands. Drafted as spec 093.
76. **Respond at any time.** Full control as in Arena, and a stop before the attack when a land became a creature. From a second friend's games. Built in spec 094.
77. **See what you choose from.** Large cards for surveil, scry and the like, two piles, the chosen modes on the stack, and a hidden hand as backs of cards. Built in spec 095.
78. **Pay costs yourself.** A person picks what is sacrificed, exiled or tapped for a cost, with a running total for evidence and crew. Part 2b of spec 038, without convoke, improvise and delve. Built in spec 096.
79. **Brawl and Commander with a friend.** A friend can take a seat in both formats, and gets the pictures of two 100-card decks. The owner picks both decks. Built in spec 097.
80. **Take a spell back.** A person can take back a spell at the question for its target, X or mode, is asked also when there is only one legal target, and no click fails without a word. Drafted as spec 099.
81. **Faces that show the life.** Ada and Ben look worried under 10 life, beaten up under 5, and are skeletons at 0. In Commander the damage from one commander counts too, with a ring that is full at 21. Built in spec 100.
82. **Commander in plain sight.** Why a game ended after 21 damage, the real cost on the card, a bar that keeps its height, lines for what the log leaves out, and refusals with a reason. From a match in Brawl and Commander. Drafted as spec 101.
84. **Honest words and buttons where a person pays.** `Go back` only where something is taken back, `Do not pay` where the effect goes on, a right number of counters, and a list of cards that does not move. From three rounds of play through the page. Drafted as spec 104.
83. **No card ends the game, and what is offered can be played.** Cards that conjure, costs with X energy and payments without a fitting color no longer end a game, and a person is not offered what the engine then refuses. From 1,800 random games. Drafted as spec 103.
85. **Nothing vanishes without a word.** A countered spell is told, no block is left out of the list, each card with too many copies is named, and a new game starts with you in a seat. From an agent's games through the page. Drafted as spec 105.
86. **One place for what holds today.** `000-baseline.md` written again by topic, with the spec that each rule comes from, and this backlog split into what is open and what is done. Drafted as spec 106.
87. **Big answers reach a friend faster.** The list for naming any card is 7.5 MB. Packed it is 1.7 MB. From the tests of spec 086. Built in spec 107.
88. **See what the other player put down, and what it does.** A card of the other player has its text at once, both halves of a card have a name, and the line about what happened says the important things first. From the friend match of 2027-01-01. Drafted as spec 108.
89. **Faster tests.** GitHub runs the Python tests and the Java tests at the same time and the Java tests once, with no test dropped. Done in spec 109. The slowest Java tests doing their parts side by side was tried there too and taken out again, because other test classes take longer: `FriendTest` alone needs 43 seconds.
90. **Both commanders in sight.** In Brawl and Commander both commanders stand at the top of the right column as whole cards, the whole game. The owner's wish after a game on 2027-01-01. Drafted as spec 111.
91. **What a card holds in exile.** Portable Hole says on the board what it took, and the exiled card says what holds it. Noticed by the owner in a game on 2027-01-01. Drafted as spec 112.
92. **Card pictures on the stack.** The top of the stack shows its card, and what lies below has a small picture. The owner's wish during a game on 2027-01-01. Drafted as spec 113.
93. **Ask before an extra cost.** Casualty, conspire, offspring, multikicker, replicate, squad and harmonize are a choice for a person. Until then Forge's AI answers, and always pays. Found by the owner in a game on 2027-01-01. Drafted as spec 114.
94. **Put a card where it goes.** For scry and surveil a card is dragged to the other pile, or the empty place there is clicked. From the owner's game on 2027-01-01. Drafted as spec 115.
95. **Scry in any order, and what a Charm is aimed at.** A person orders the cards that stay on top or go to the bottom. The modes of a spell name their targets. From games on 2027-01-01. Drafted as spec 116.
96. **A Done button you cannot miss.** The button that finishes a choice is large, gold and always at one place. From the owner's game on 2027-01-01. Drafted as spec 117.
97. **Commander for four.** Three or four players at one table, the owner and up to three friends, with Forge's AI in the other seats. The owner's wish of 2027-01-01. Drafted as specs 118 (the table), 119 (the page) and 120 (the menu and the links).
98. **Hide the log.** The column at the right can be hidden, and the board takes its room. From the owner on 2027-01-01. Drafted as spec 121.
99. **Mana as signs, piles as buttons.** Costs are drawn as round signs, the graveyard and exile are buttons, basic lands have pictures, and a creature that dies crumbles in sight. From four games on 2027-01-01. Drafted as spec 122.
100. **Who knows a card sees its name.** A card put on top of a library is named to those who know it, and the lists say what extra was paid, what is a copy and whose card left. From the same games. Drafted as spec 123.
101. **No choice made for you.** A tap by mistake is taken back, the page shows that an attack is possible, and the table asks for the target of a copy and for a keyword. From the same games. Drafted as spec 124.
