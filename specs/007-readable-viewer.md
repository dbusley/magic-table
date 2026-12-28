---
id: "007-readable-viewer"
title: "Make the viewer easier to read"
version: 3
status: implemented
depends_on:
  - "000-baseline"
produces: []
touches:
  - "viewer.html"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/viewer.png"
---

# Spec 007: Make the viewer easier to read

## 1. Purpose

`INTENT.md` says a good game is one where you can "follow what is happening and why". Today the side panel mixes choices, rules text and long reasons, a spell and its target are two entries, and Forge's AI is missing from it. This spec shows the latest thought beside the pilot, one short line per action for both players, and the current phase between them.

Only `viewer.html` changes, plus docs and tests. **Python does not have to change.** The saved games already hold what is needed: Forge's log has both players' actions with their targets, and the feed has the reasons.

The rules below were tried on the 53 games saved in `games/` on 2026-12-24:

- The log gave 857 spells and abilities. All but 5 of the feed's casts, activations and targets found their line.
- The damage label in section 4.3 fired 21 times. Each was a pilot damaging itself or its own creature.
- Of 641 turns, Main 1 was recorded in 582, Attack in 205, Main 2 in 86, Damage in 55, Block in 45, End in 41 and Draw in 29.

## 2. Non-goals

- Any change to Python, Java, the replay format, or how often the recorder takes a picture.
- Judging play. A label states a fact the log proves. It never says "bad move".
- Rewriting or summarising a model's reason.
- Libraries, web fonts, image files, or icons copied from Arena or any other game.
- Tidying other parts of `viewer.html`.

## 3. Interfaces

Five functions in the page's one script, between the comment lines `// pure:start` and `// pure:end`. They use only their arguments: no `document`, no `G`, no timers. Tests run this block alone.

    // The index of the frame a feed entry belongs to: the last one with frame.at <= x.at, or 0.
    function frameOf(frames, x)

    // The pilot's latest reason to show at frame `at`, or ''.
    function thought(frames, feed, at, name)

    // Every action up to frame `at`, in play order.
    // [{key, turn, active, who, text, why, label}]   all strings, except turn, a number
    function actions(frames, feed, cards, at)

    // 'Draw', 'Main 1', 'Attack', 'Block', 'Damage', 'Main 2', 'End', or '' if the frame has none.
    function phaseOf(frame)

    // The first frame of the next recorded stretch of that phase after `at`, or -1.
    function nextPhase(frames, at, phase)

`key` is `FRAME:LINE`, the position of the log line in the recording. It stays the same when more frames arrive. `why` and `label` are `''` when there is none.

New ids in the page: `#acts` (the list, replaces `#feed`), `#phases` (the strip). `#log` stays, inside a `<details>`.

## 4. Behavior

### 4.1 Thinking bubble

- Each pilot with a reason has a bubble beside its avatar. It shows the reason, cut to two lines with an ellipsis.
- **Which reason.** An entry belongs to the last frame taken before it, which is the board the pilot was looking at. At frame `at`, the bubble shows the pilot's newest entry that belongs to frame `at` or earlier, in the same turn as frame `at`. If there is none, there is no bubble. So it clears when the turn passes, whoever's turn it was.
- This matters in replays. Now, an entry shows only once a later frame reaches its time, and by then the turn has often passed.
- **Live games hold it a little longer.** A pilot's last choice often ends its turn, so in the saved games 35% of reasons would be gone within half a second. While the page follows a live game, a bubble stays for at least 4 seconds after it first shows, or until that pilot's next reason if that comes sooner. If the turn has passed by then, it clears. A reason that arrives in the same update as the next turn is still shown, for the same time. Reasons that were already there when the page opened are not held. Pausing, stepping or dragging ends the hold. Replays have no hold: they clear exactly with the turn. The hold is kept outside the pure block, so `thought` does not know about it.
- An empty reason, or `you`, which is what a person's own move records, counts as no reason.
- Forge's AI writes no feed entries, so it never has a bubble. No placeholder is shown.
- The bubble must not push the board around when it is opened. The full text opens in `#tip`.

### 4.2 Action list

It replaces "What the pilots are thinking" and is called "What happened". Lines come from `frames[].log`, so both players are in it. They are grouped by turn under a heading such as "Ada's turn 2", or "Opening hands" before turn 1. The newest turn is on top. Inside a turn the lines are in play order.

| Forge's log | Line |
| --- | --- |
| `Add To Stack: Ada cast X targeting [Y (12)]` | `Ada cast X -> Y` |
| `Add To Stack: Ada cast X` | `Ada cast X` |
| `Add To Stack: Ada activated X targeting [Y (12)]` | `Ada used X -> Y` |
| `Add To Stack: Ada triggered X targeting [Y (12)]` | `Ada's X triggered -> Y` |
| `Land: Ada played X (24)` | `Ada played X` |
| `Combat: Ada assigned X (1) and Y (2) to attack Ben.` | `Ada attacked Ben with X and Y` |
| `Combat: Ada assigned X (1) to block Y (2).` | `Ada blocked Y with X` |
| `Discard: Ada discards X (7).` | `Ada discarded X` |
| `Mulligan: Ada has kept a hand of 7 cards` | `Ada kept 7 cards` |
| `Mulligan: Ada has mulliganed down to 6 cards.` | `Ada mulliganed to 6 cards` |

- Everything else is left out: damage, life, resolving, cards changing zones, "didn't block", and triggers with no target. `targeting []` is no target. It is all still in the game log.
- One log entry can hold several lines of text. Each is read by itself.
- Ids such as ` (24)` are removed. Card names can contain commas, so a list of cards is never split on them.
- **No rules text.** Forge names a spell on the stack by its text, as in `targeting [Lightning Strike deals 3 damage to any target.]`. A target with no id that is not a player becomes the longest name in `cards` that it starts with, or `a spell` if none fits.
- Routine choices such as "done here, go to combat", "end the turn" and "do not respond" get no line. Their reasons appear only in the bubble.
- **Reasons.** Go through the lines in play order. A cast, activation, land, attack, block, discard or mulligan takes the earliest unused entry by the same player, for the same kind of choice and the same card where the entry names one, whose time is at most 0.3 seconds after the line's frame. An unused `TARGET for X` entry of that player joins the line for X in the same way, on a new line of the same reason. An entry that fits nothing is not shown in the list.
- **Only its own turn.** A line only takes an entry from its own turn, which is the turn the line is listed under. An entry counts if the frame it belongs to has that turn, or if it was made between the previous frame and the line's frame. Older unused entries are dropped, never saved for a later line. Times are rounded to 0.1 seconds, so for this rule an entry with the same time as a frame was made before that frame.
- A line with a reason is a button with a small "why" mark. A line without one is plain text. In a game with a person nothing marks that the opponent has a hidden reason.
- **Gaps.** The table sends only its 40 newest log lines at a time. When `nlog` grows by more than 40 between two frames, the list shows `Some moves here may be missing` at that point, with `who`, `why` and `label` empty. This happened in 21 of the 53 games. Fixing the cause needs Java and is not part of this.
- A log line in a form not listed here is left out of the list. It never causes an error.

### 4.3 Labels

One label for now, `hit own side`, on a spell, ability or trigger. It is the common blunder, and the log proves it. Others, such as destroying your own card or losing a second copy of a legendary card, are not part of this spec. It appears when all of these are true:

- The line has a target, and that target is the acting player, or a card it controlled in the latest frame that shows the card on the battlefield.
- A later `Damage:` line, before that player's next line for the same source, has that source dealing damage to that target.

So it appears when the damage lands, not when the spell is cast, and a countered spell gets none. If the controller is not known, there is no label. Combat damage never counts. The label is text in a small outlined tag, so it reads without colour. It applies to both players, Forge's AI too.

### 4.4 Game log

Folded away in a `<details>` named "Full game log", closed when the page opens. It holds every recorded line up to the current step, newest first, with the same lines filtered out as today. The limit of 120 lines goes. Redrawing does not close it.

### 4.5 Phase strip

A row between the two players, above the stack: Draw, Main 1, Attack, Block, Damage, Main 2, End. Before it is the owner of the turn, as text: "Ada's turn". At turn 0 it says "Opening hands" and nothing is lit.

| Shown | Forge's steps |
| --- | --- |
| Draw | `UNTAP`, `UPKEEP`, `DRAW` |
| Main 1 | `MAIN1` |
| Attack | `COMBAT_BEGIN`, `COMBAT_DECLARE_ATTACKERS` |
| Block | `COMBAT_DECLARE_BLOCKERS` |
| Damage | `COMBAT_FIRST_STRIKE_DAMAGE`, `COMBAT_DAMAGE`, `COMBAT_END` |
| Main 2 | `MAIN2` |
| End | `END_OF_TURN`, `CLEANUP` |

- Any other value, such as `null`, lights nothing.
- Each is a button with an original icon, drawn for this project as inline SVG in the page's markup. The current one is lit, larger, underlined, shows its name, and has `aria-current="step"`. The others show their name as a tooltip on hover and focus, and always have it as their accessible name.
- All seven icons stay in place, so the row does not jump. **Only a phase that was recorded is ever lit.** A phase the recorder missed is passed over, with no guess and no made-up step.
- A click goes to `nextPhase` and pauses, as Next does. It means the next time in anyone's turn. If the current frame is in that phase, it skips to the next stretch of it. A stretch is a run of frames with the same turn and phase.
- With no later one recorded, the button has `aria-disabled="true"` and does nothing. That is always so at the newest frame of a live game.
- Any movement is a CSS transition, so the page's existing reduced motion rule turns it off.

### 4.6 Rules for all of it

- **In time with the board.** Bubble, list, log and strip are all drawn for frame `at`, whether playing, stepping, dragging or live. The one exception is the live hold in 4.1. Going back takes lines and labels away again.
- **Opening a reason.** Hover or focus shows the full text in `#tip`, next to the bubble or line. Click, Enter or Space keeps it open until the next click or Escape. The text is linked with `aria-describedby`.
- **Redrawing keeps your place.** The live page redraws often. Existing nodes are reused, by `key` in the list, so focus, an open reason and the scroll position survive. If the open item is gone, `#tip` closes.
- **Keyboard.** Everything clickable is a `<button>` or `<summary>` with the page's focus outline. The Left, Right and Space shortcuts work as now.
- **Narrow window.** At 860 px and below, the list takes the full width under the board with the log below it, and the strip shows icons with only the current name. At 360 px the page does not scroll sideways.
- **Hidden information.** The page uses only what `/game` sends. In a game with a person that leaves out the opponent's entries, so its bubble and reasons are missing. As now, they can be seen by opening the finished game from the list of games.
- **Safety.** Text is set with `textContent`. There is still one script, pinned by its hash, and no request to anywhere new.
- **Old games.** Every saved `replay.json.gz` opens. A frame without `nlog` shows no gap. An empty feed gives a list without reasons.

### 4.7 Building it

A server reads the page once when it starts, so a running game keeps the old one. Even so, do not edit `viewer.html` while a benchmark runs: a run started after the edit is saved as `dirty`.

Expect about 200 to 250 lines. If it passes 300, stop and follow rule 8.

`README.md` ("The viewer") and the `viewer.html` row in `docs/ARCHITECTURE.md` describe the new page. `docs/viewer.png` is taken again from a finished game with a real model, and the README's note about the stand-in goes.

## 5. Acceptance criteria

Tests go in a new file, `tests/test_viewer.py`. `Page` runs the pure block with `node`. Its inputs are small frames and feeds written in the test. Where Node is not installed, the `Page` tests are skipped with a message that says so, and those criteria are checked by hand. Playing and `make verify` still do not need Node. `Source` needs only Python.

- **AC-1** A reason given between frames 3 and 4 shows at frame 3, also when frame 4 is a new turn, and is gone at frame 4.
  Check: tests/test_viewer.py::Page.test_thought_clears_with_the_turn
- **AC-2** The newest reason wins, each pilot has its own, and an empty reason, `you` or a pilot with no entries gives `''`.
  Check: tests/test_viewer.py::Page.test_thought_latest_per_pilot
- **AC-3** Each row of the table in 4.2 gives exactly the line shown, for both players.
  Check: tests/test_viewer.py::Page.test_every_kind_of_line
- **AC-4** A cast and its target give one line, and its reason holds both reasons.
  Check: tests/test_viewer.py::Page.test_spell_and_target_are_one_line
- **AC-5** Rules text never appears: a spell targeted on the stack shows by name, or as `a spell` if unknown.
  Check: tests/test_viewer.py::Page.test_no_rules_text
- **AC-6** Routine choices, triggers without a target and unknown log lines give no line and no error.
  Check: tests/test_viewer.py::Page.test_left_out
- **AC-7** Two casts of the same card in one turn each get their own reason.
  Check: tests/test_viewer.py::Page.test_same_card_twice
- **AC-8** `hit own side` appears for damage to the acting player and to its own creature. It does not for the opponent's creature, combat damage, a countered spell or an unknown controller.
  Check: tests/test_viewer.py::Page.test_own_side_label
- **AC-9** Lines and labels at frame `at` do not depend on later frames, and keys stay the same as frames are added.
  Check: tests/test_viewer.py::Page.test_in_time_with_the_board
- **AC-10** `nlog` growing by 41 gives the gap line, and by 40 does not. Frames without `nlog` work.
  Check: tests/test_viewer.py::Page.test_gaps_and_old_games
- **AC-11** Every Forge step in 4.5 maps as shown, and `null`, an empty value and an unknown one give `''`.
  Check: tests/test_viewer.py::Page.test_phase_groups
- **AC-12** `nextPhase` skips the rest of the current stretch, passes over turns where the phase is missing, and gives -1 when there is no later one.
  Check: tests/test_viewer.py::Page.test_next_phase
- **AC-13** With the opponent's entries left out of the feed, its thought is `''` and its lines have no reason. The server still leaves them out.
  Check: tests/test_viewer.py::Page.test_hidden_opponent
  Check: tests/test_safety.py::Hidden.test_a_person_does_not_see_the_opponents_thoughts
- **AC-14** The page has one script, pinned by hash, never builds HTML from text, and loads nothing from another address.
  Check: tests/test_safety.py::Viewer.test_script_is_pinned
  Check: tests/test_safety.py::Viewer.test_page_never_builds_html_from_text
  Check: tests/test_viewer.py::Source.test_one_script_and_nothing_from_outside
- **AC-15** Each phase button has an accessible name and an inline SVG, and the log is in a closed `<details>`.
  Check: tests/test_viewer.py::Source.test_markup
- **AC-16** A replay works by hand.
  Check: manual: open a finished game with `python3 viewer.py`. Play it, step back and forward, and drag the slider. Bubble, list, labels, log and strip follow the board. Click each phase. Open the oldest saved game too.
- **AC-17** It works from the keyboard, and nothing closes by itself.
  Check: manual: in a live game, use Tab, Enter and Escape on a bubble, a line, a phase and the log. Wait for several redraws. Focus, scroll position and an open reason stay.
- **AC-18** It works in a narrow window and with less motion.
  Check: manual: try 860, 600 and 360 px wide. Turn on Reduce motion and step through a turn: nothing slides or fades. In greyscale, the current phase and the label are still clear.
- **AC-19** A person sees no trace of the opponent's reasoning.
  Check: manual: start a game with `--ada me --ben local` and play three turns. Ben has no bubble, and none of Ben's lines has a "why" mark.
- **AC-20** In a live game a reason can be read after the turn passes. In a replay it clears with the turn.
  Check: manual: watch a live game between two models. When a pilot's last choice ends its turn, its bubble stays about 4 seconds, or until its next reason. Pause during a hold: the bubble clears if the turn has passed. Then step through the finished game: each bubble is gone at the first step of the next turn.
- **AC-21** A line never takes a reason from an earlier turn, and an old unused entry is not saved for a later line. An entry made just before the line's frame still counts when the turn has passed in between.
  Check: tests/test_viewer.py::Page.test_reason_from_its_own_turn

## 6. Context files

- `viewer.html`: `draw`, `side`, `poll`, and the `mousemove` handler that fills `#tip`.
- `viewer.py`: `Recorder.snap`, `Recorder.say` and `Show.fetch`, for what a frame and an entry hold. `serve` for the hash.
- `play.py`: the `rec.say` call in `Seat.play`, for what `q`, `pick` and `why` look like.
- `tests/test_safety.py`: `Viewer` and `Hidden`.

A few real entries, for tests:

    {"who": "Ada", "q": "", "pick": "cast Plasma Bolt {R}", "why": "...", "at": 35.3}
    {"who": "Ada", "q": "TARGET for Plasma Bolt: CARDNAME deals 2 damage to any target. Void", "pick": "Ben", "why": "...", "at": 36.9}
    {"who": "Ada", "q": "ATTACK with", "pick": "Nova Hellkite 4/5 -> player", "why": "...", "at": 39.0}
    "Add To Stack: Ada cast Burst Lightning targeting [Tersa Lightshatter (57)]"
    "Damage: Burst Lightning (1) deals 2 damage to Tersa Lightshatter (57)."
    "Damage: Burst Lightning (4) deals 2 non-combat damage to Ada."
    "Add To Stack: Ben cast Spell Snare targeting [Lightning Strike deals 3 damage to any target.]"

## 7. Open questions

None
