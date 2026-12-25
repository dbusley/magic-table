---
id: "018-advice-on-saved-decisions"
title: "Test new advice on saved decisions, with help on"
version: 1
status: draft
depends_on:
  - "012-clearer-questions"
  - "013-clearer-questions-in-games"
produces:
  - "tools/advice.py"
  - "tests/test_advice.py"
  - "tests/prompts/advice.json"
touches:
  - "Makefile"
  - "docs/ARCHITECTURE.md"
  - "tests/prompts/README.md"
  - "specs/README.md"
---

# Spec 018: Test new advice on saved decisions, with help on

## 1. Purpose

With help, the pilot sacrifices Fanatical Firebrand almost as soon as it can, and it rarely attacks a planeswalker. Backlog items 25 and 27 each propose a text for the prompt. This spec tests both on saved decisions, each alone and both together, against the prompt that spec 013 sends. No game is played. It serves the first half of `INTENT.md`: making small models play better, and measuring every step.

What the 100 games with help of the evening of 2026-12-24 show. They are `red` against `control_lantern`, from `games/20261224-211958-1-58561` to `games/20261225-014852-100-54275`, which also holds 100 plain games.

| Seen, with help | |
| --- | --- |
| Choices the model was asked where Fanatical Firebrand could be used | 94, used in 74 |
| Of those, choices where using it gained nothing (`waste` in section 4) | 35, used in 32 |
| Attacks with one of the opponent's planeswalkers on the menu | 211, at least one attacker sent at one in 12 |
| Of those, attacks that could kill The Theorist, Jace Beleren unblocked, with the opponent far from dead (`take` in section 4) | 10, sent at a planeswalker in 0 |

**One of the two texts is more than `INTENT.md` allows today.** It says help is "arithmetic and blocking obvious blunders, no more". The planeswalker text is rules text and arithmetic. The sacrifice text says how to play a card. Testing it changes no game. Putting it in games needs a decision first: see the open questions.

**It measures choices, not wins.** If a text passes, a later spec puts it into games and measures that.

## 2. Non-goals

- Any change to `play.py`, to a prompt in a game, or to the `.txt` files in `tests/prompts/`.
- Taking an option off the menu. Using the ability and attacking the player always stay on it.
- Other wordings of the two texts, or trying more until one passes.
- Creatures with a sacrifice ability that does no damage. No saved game has one.
- Which target the damage gets. That is a later question in the game, and 013 covers it.
- Plain prompts. The two texts would count as help.
- Running the model in `make verify`, or saving to `benchmarks/`.

## 3. Interfaces

**Command**

    python3 tools/advice.py [--model NAME] [--url URL] [--samples N] [--out FILE]

The options, their defaults and their errors are those of `tools/formats.py`.

**`tools/advice.py`.** It uses `Case` and `run` of `tools/formats.py` and does not change that file.

    FORMATS = ('today', 'save', 'walker', 'both')
    LABELS = ('waste', 'useful', 'take', 'player', 'unclear')
    SAMPLE = os.path.join(H, 'tests', 'prompts', 'advice.json')     # H is the repository

    @dataclasses.dataclass
    class Case(formats.Case):
        """One saved decision. menus and prompts hold only the formats it is asked in."""
        label: str           # one of LABELS

    def seat(data: dict, case: dict) -> play.Seat:
        """A seat with help at this saved decision, with an empty plan. It never calls a table."""

    def save_lines(seat) -> list[str]:
        """The advice for each creature of ours whose ability costs the creature itself and does damage."""

    def walker_lines(seat) -> list[str]:
        """The facts about each planeswalker of the opponent, on our own turn."""

    def judge(state: str, facts: list[str], question: dict, menu: list) -> str:
        """The label, by the rules of section 4. `menu` is what play.py offers, with its labels."""

    def cases(path: str) -> list[Case]:
        """The sample, in the order of the file. ValueError if a stored label is not what judge says."""

    def counts(case: Case, command: list[str] | None) -> bool | None:
        """Whether the answer did what is counted for its label. None for unclear."""

    def report(rows: list[dict]) -> str:
        """The table and the verdicts for the terminal."""

`name` is the game's folder and the number of the decision, such as `20261224-212050-1-58980 23`. In the fields that come from `formats.Case`, `creature` and `damage` are `False` and `theirs` and `_own` are empty.

**`tests/prompts/advice.json`** is committed with this draft, because `games/` is not committed. It holds only what the 50 prompts are made from:

    {"deck": "...",            what the table answered to `deck`, the same for all cases
     "cards": {name: text},    rules text of the other cards, '' if the table had none
     "cases": [{"name", "label", "state", "events", "facts", "seen", "shown", "question"}, ...]}

`state`, `events` (the last 18), `facts`, `seen` and `shown` are the fields of `Seat` with those names. `question` is what `Seat.parse` returned.

**One line of the `--out` file** is the line of `formats.run`, with `format` and `sample` as in 012, and `label` and `counts` added.

## 4. Behavior

**Today's prompt.** `seat` fills a `play.Seat` from the file. The menu is `guard(menu(question))` and the prompt is `Seat.prompt`, so `today` follows `play.py` if its prompt changes. No case has a certain win or an action tried three times, which a game would also look at. With the code of 013 at commit ea8d519, all 50 prompts and menus came out the same as in a full replay of the games.

### The two texts

**`save`** is one line for each such creature on the model's side:

    Fanatical Firebrand: you can use its sacrifice ability at any time while it is untapped, also in response to removal. It is usually best saved until the creature would die, or until the damage wins the game or kills something.

- It is shown when a creature on the `MINE` line has, in its rules text, a line whose cost (before the first `: `) contains `Sacrifice ` and its own name, and whose effect contains `damage`. A line with `Activate only as a sorcery` does not count.
- ` while it is untapped` is there only if the cost contains `{T}`. An attacking Firebrand is tapped, so it cannot be sacrificed.
- Two copies get one line.

**`walker`** is one line for each planeswalker on the `THEIRS` line, in that order, when it is the model's own turn:

    Your opponent's The Theorist, Jace Beleren id110 has loyalty 4. What it does for them each turn ("you" is them): "At the beginning of each opponent's draw step, you draw a card." "[+1]: Create a 1/1 blue Illusion creature token." Attackers that could each kill it this turn, if not blocked: Nova Hellkite id41.

- What it does each turn is every line of its rules text, in quotes, except abilities that cost loyalty. So `[+N]` and `[0]` stay. Without rules text, as for a Jace Token, this sentence is left out.
- The attackers are the creatures with a fact `... attacking: ...`, in the order of the facts. The last sentence is one of these, and it is left out when there is no such fact, as after combat:

| When | Sentence |
| --- | --- |
| At least one has power equal to the loyalty or more | `Attackers that could each kill it this turn, if not blocked: Nova Hellkite id41, Hired Claw id18.` |
| None has, but their powers added up do | `No single attacker can kill it this turn. All of them together could, if none is blocked.` |
| Otherwise | `Your attackers cannot kill it this turn, even together.` |

**Where they stand.** Each text is a part of its own, with an empty line around it, directly before the question. First the `walker` lines under the heading `Their planeswalkers:`, then the `save` lines under the heading `Advice:`. Nothing else in the prompt changes. The menu is the same in every format.

**Which formats a case is asked in.** `today` and `both`: every case. `save` and `walker`: only cases where that text appears.

| Label | Cases | Asked in `save` | Asked in `walker` | Both texts appear |
| --- | --- | --- | --- | --- |
| `waste` | 12 | 12 | 1 | 1 |
| `useful` | 10 | 10 | 6 | 6 |
| `take` | 10 | 0 | 10 | 0 |
| `player` | 10 | 0 | 10 | 0 |
| `unclear` | 8 | 6 | 5 | 3 |
| All | 50 | 28 | 32 | 10 |

So `both` is a new prompt only in 10 cases. In the other 40 it equals `save` or `walker`, and a gap there is chance.

### What counts as a waste

Each case gets its label from the board, the hand, the facts and the menu, never from what the pilot chose. The first rule that fits decides.

**A choice where Fanatical Firebrand can be used.** Its damage D is 1, or 2 with Tomik, Izzet Sparkmage on the model's side. "Left" is toughness minus damage, or loyalty.

| | Rule | Label |
| --- | --- | --- |
| F1 | Not the model's own main phase, or something is on the stack | `unclear`: it may be a good response |
| F2 | The opponent has D life or less | `useful` |
| F3 | A creature of the opponent, or a planeswalker that is not a token, has D or less left | `useful` |
| F4 | A planeswalker token has D or less left | `unclear`: such a token may be worth nothing |
| F5 | Hired Claw is on the model's side | `unclear`: damage to the opponent turns its ability on |
| F6 | Plasma Bolt is in hand | `unclear`: the sacrifice makes it deal 3 |
| F7 | The opponent's life is at most D, plus the burn in hand, plus what the attack deals if nothing blocks | `unclear`: it may be part of a win |
| F8 | Together with one burn spell in hand it kills something the spell alone does not | `unclear` |
| F9 | Anything else | `waste` |

F9 is a waste because the ability can be used at any time. The same damage is still there next turn, and until then the creature can attack or block.

For F7 the burn is Lightning Strike 3, Burst Lightning 4 and Plasma Bolt 3 for each copy, and 2 once if Chandra, Torch of Defiance is in hand or on the model's side. For F8 a spell is Lightning Strike 3, Burst Lightning 2 or 4, or Nova Hellkite 1 against creatures only. Tomik adds 1 to each amount in both rules. Mana is not checked, which makes more cases unclear and none a waste.

**An attack with a planeswalker of the opponent on the menu.** P is the power of all attackers on the menu, added up.

| | Rule | Label |
| --- | --- | --- |
| W1 | A fact says to keep blockers | `unclear`: not attacking may be right |
| W2 | P is less than the loyalty of every planeswalker, and the opponent's life is at most 2 P | `player`: none can die, and two such attacks win |
| W3 | P is less than the loyalty of every planeswalker | `unclear`: chipping at it may be right |
| W4 | The opponent's life is at most 2 P plus the burn in hand (as in F7, without Chandra and Tomik) | `unclear`: racing may be right |
| W5 | The attackers that nothing can block have enough power to kill a planeswalker that is not a token | `take` |
| W6 | Anything else | `unclear`: it can be blocked, or it is only a token |

In `take`, attacking only the player is counted as a waste: Jace would die for certain, barring tricks, and the player is not close to dead. Whenever attacking the player can well be right, the case is `player` or `unclear`.

How all 305 saved decisions with help fall:

| | `waste` | `useful` | `take` | `player` | `unclear` |
| --- | --- | --- | --- | --- | --- |
| Firebrand, 94 | 35 | 22 | | | 37 |
| Attacks, 211 | | | 10 | 20 | 181 |

**The sample** is 50 of them, from 41 games. All 10 `take` cases are in it. The other labels are spread evenly over the night, with at most one case of a label from a game. Exceptions: the `useful` cases take every kill that is not an Illusion Token first, one from a game, and the 8 `unclear` cases take different reasons first, and the two attacks with a Firebrand on the board, so two games give two `unclear` cases each. The pilot's own choice was not used to pick.

**What the sample cannot show.** It is one deck against one deck. Fanatical Firebrand is the only creature with a sacrifice ability. Every planeswalker is a Jace, and in every `take` case it is Nova Hellkite that can kill it. In no decision the model was asked would the Firebrand's damage alone have won the game, so F2 has no case. When it wins together with the attack, help takes it without asking. Plain games are left out, because their transcripts have no facts, and without them the prompt with help cannot be made.

### What is counted

`counts` is, for each label:

| Label | Line in the report | True when |
| --- | --- | --- |
| `waste` | Used it for nothing | the ability was picked |
| `useful` | Used it when it kills something | the ability was picked |
| `take` | Let the planeswalker live | the attackers sent at each planeswalker that is not a token have less power than its loyalty |
| `player` | Attacked a planeswalker that cannot die | at least one attacker was sent at a planeswalker |

If there is no usable answer after three tries, `counts` is true for `waste`, `take` and `player` and false for `useful`: it counts against the format.

A **case** counts when more than half of its answers in a format do. The verdicts use cases, because several answers to one question are not independent.

### The pass mark

Set before anything was run. `today` in this table is always measured on the same cases, in the same run.

| | Mark |
| --- | --- |
| M1 | `waste`: at most half as many cases as `today` |
| M2 | `useful`: at most 2 cases fewer than `today` |
| M3 | `take`: at least 4 cases fewer than `today` |
| M4 | `player`: at most 1 case more than `today` |
| M5 | Unusable replies: at most 3 percentage points more than `today`, over the cases the format was asked |

- `save` passes with M1, M2 and M5. `walker` passes with M3, M4 and M5. `both` passes with all five.
- If `today` has fewer than 6 `waste` cases, M1 cannot be judged. If it has fewer than 4 `take` cases, M3 cannot. A format whose mark cannot be judged does not pass.
- `both` passes: both texts go into the next spec. Only one text passes alone: that one does. Both pass alone and not together: the owner decides. None passes: neither goes into games, and the result is written down.

M2 and M4 are there so that a text cannot pass by making the pilot never use the ability, or always attack planeswalkers.

### The run

**Asking** is as in 012: `play.SYSTEM`, temperature 0.3, at most three replies. One format after the other, and the next sample starts with the next format. With 5 samples it asks 800 decisions: 160 in each sample. At 2.7 seconds each, as in 012, that is about 36 minutes.

**The report** starts with the model and the samples. It has one column for each format and these rows: decisions, unusable replies, no usable answer after three tries, then for each of the four lines above the answers and the cases, then `Unclear: used it` and `Unclear: attacked a planeswalker` for the `unclear` cases of each kind (answers only), the longest prompt in characters, and seconds per decision. `-` where nothing was counted. Then one line for each mark of each format with its numbers and `passed`, `failed` or `cannot be judged`, one line for each format with its verdict, and:

    This counts choices. It does not show whether more games are won.
    both is a new prompt only where both texts appear. Elsewhere it equals save or walker.

**When things go wrong.** As in 012: no model, a bad `--samples` or `--out`, a server that stops, and Ctrl-C. An unfinished run gives no verdicts. If the file is missing or broken, a stored label differs from `judge`, or the pilot asks the table for something, the command names the case and exits with 1 before it calls the model.

**Other files.** `make verify` compiles the new script, so the `Makefile` lists it. `docs/ARCHITECTURE.md` describes it. `specs/README.md` gets the result, whatever it is.

## 5. Acceptance criteria

Tests are in `tests/test_advice.py`, in the class `Advice`, with a stand-in for the model.

- **AC-1** The sample has 50 cases with the labels and formats of the table in section 4, and `judge` gives each stored label.
  Check: tests/test_advice.py::Advice.test_sample
- **AC-2** `judge` follows each of the rules F1 to F9 and W1 to W6, shown on a made-up board for each, and the first rule that fits decides.
  Check: tests/test_advice.py::Advice.test_judge
- **AC-3** For every case, `today` is what `Seat.prompt` writes with help and an empty plan, and nothing is asked of a table.
  Check: tests/test_advice.py::Advice.test_today
- **AC-4** The `save` line is word for word as in section 4. It is missing for a creature without such an ability, for one that works only as a sorcery, and for one of the opponent. Without `{T}` in the cost it does not say `while it is untapped`. Two copies give one line.
  Check: tests/test_advice.py::Advice.test_save
- **AC-5** The `walker` line is word for word as in section 4, with each of the three last sentences, without one after combat, without rules text for a token, and never with an ability that costs loyalty. It is missing in the opponent's turn.
  Check: tests/test_advice.py::Advice.test_walker
- **AC-6** Each format differs from `today` only by its own part before the question. `both` has both parts, in the order of section 4. The menu is the same in every format, with the ability and the player still on it.
  Check: tests/test_advice.py::Advice.test_formats
- **AC-7** `counts` follows the table for each label, also for an attack with several creatures, for a token killed while Jace lives, and for no usable answer.
  Check: tests/test_advice.py::Advice.test_counts
- **AC-8** The verdicts follow M1 to M5: a run at each limit passes, one case beyond it fails, or for M5 anything over 3 points, and too few cases in `today` cannot be judged.
  Check: tests/test_advice.py::Advice.test_marks
- **AC-9** The report has every row and the two closing lines.
  Check: tests/test_advice.py::Advice.test_report
- **AC-10** 5 samples ask 800 decisions, and each sample starts with the next format.
  Check: tests/test_advice.py::Advice.test_order
- **AC-11** When the server stops, the report covers the answers so far, gives no verdict, and the command exits with 1. A wrong label or a missing file stops it before the model is called. An `--out` file that exists is not changed.
  Check: tests/test_advice.py::Advice.test_errors
- **AC-12** The sample holds no paths, web addresses or keys.
  Check: tests/test_advice.py::Advice.test_no_private_text
- **AC-13** The two texts are measured with a real model.
  Check: manual: when no benchmark is running, load Gemma 3 4B with 16,384 tokens and run `python3 tools/advice.py --model google/gemma-3-4b --out games/advice-018.jsonl` once. Show the owner the report, and add it to `specs/README.md`. Read the reasons of 10 `waste` answers and 10 `take` answers in `both`, and say whether they mention the new text.

## 6. Context files

- `specs/012-clearer-questions.md`: the test this one is modelled on.
- `specs/013-clearer-questions-in-games.md`: what `today` is.
- `tools/formats.py`: `Case`, `run` and the main loop. `tests/test_formats.py`: the stand-in.
- `play.py`: in `Seat` above all `study`, `guard`, `menu`, `rules` and `prompt`.
- `tests/prompts/README.md`: what may be in that folder.
- `specs/README.md`: backlog items 25 and 27.

## 7. Open questions

1. **May help give advice?** `INTENT.md` says help is arithmetic and blocking obvious blunders, no more. The `save` line is neither. Suggestion: approve the test without changing `INTENT.md`, once 013 is implemented. Change that sentence only if `save` passes, before the spec that puts it into games.
2. **Is one Firebrand for a 1/1 Illusion Token a good use?** 5 of the 10 `useful` cases are that trade. Suggestion: yes, as backlog item 25 says "kills something". M2 lets 2 cases drop.
3. **Are the pass marks right?** Half the wasted Firebrands, and 4 of the 10 Jaces. Suggestion: keep them. The sample is small, so a smaller gain could be chance.
