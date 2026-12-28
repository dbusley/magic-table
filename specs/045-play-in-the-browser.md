---
id: "045-play-in-the-browser"
title: "Play a seat in the browser: the page, and a new runtime.zip"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "030-seat-view"
  - "038-a-persons-seat"
  - "039-a-players-own-turns"
  - "041-games-with-a-commander"
  - "044-a-persons-seat-in-the-app"
produces: []
touches:
  - "viewer.html"
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/forge-changes.patch"
  - "runtime.zip"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
  - "tests/test_viewer.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
  - "specs/038-a-persons-seat.md"
  - "specs/041-games-with-a-commander.md"
---

# Spec 045: Play a seat in the browser: the page, and a new runtime.zip

## 1. Purpose

This is the second part of step O in `docs/java-move.md`. Spec 044 has the split and the server side. Here the page gets the seat: "me" in the New game menu, every legal choice as a button in words, and End turn and pass with what each will skip. `runtime.zip` is rebuilt, so that a person can really play. It serves "try decks and matchups" and "start a game from the browser in under a minute" in `INTENT.md`.

    ./gradlew -q :app:run

## 2. Non-goals

- Clicking cards on the board, and showing the opponent's turn step by step. That is spec 046. Until then the board follows the game live, as it does today.
- Help, combat math, advice, or leaving out a choice.
- Card art, sounds, animations, the deck builder.
- Brawl and Commander with a person, and more than one opponent. The layout only leaves room.
- Asking what Forge's AI still decides. The page names it, and 2b and 2c change it.
- Taking back a spell halfway. The table cannot do it, and the page says so.
- Any change to the app, to `viewer.py` or to `app.py`. Served by those two, the page looks and works as before.
- A second page or a second script. The security policy pins one.

## 3. Interfaces

### `viewer.html`

New functions between `// pure:start` and `// pure:end`. `view` is a `SeatView` as JSON.

    // The view as a picture like the recorder's, so that one function draws both. players[0] is you.
    // log has the lines of `said` of kind log.
    function pictured(view)
    // The question in words: {text, from, to}. from and to are how many choices it takes.
    function question(view)
    // The choices in words, in the table's order: [{id, ids, kind, text, hint, count}].
    // Choices that read the same are one entry, with their ids in `ids`.
    function choices(view)
    // What pass, next, turn or ok will do now, as a sentence.
    function skips(id,view)
    // Whether this choice ends your turn while you can still play a land.
    function landLeft(id,view)
    // The answer for these picked ids, or '' if it cannot be sent yet.
    function reply(view,picked)
    // Whether Forge's AI picks what pays this cost.
    function forgePays(cost)
    // What Forge's AI still decides for you: a list of sentences.
    const FORGE=[...]

### `ClaudeController.java`

    /** The alternative cost of this spell in words, such as "Evoke" or "Web Slinging", or "". */
    static String alternative(SpellAbility sa)

`text` of a `cast` choice, in a person's seat only, starts with it: `Evoke`, `Kicker – {R}`, or `Evoke, Kicker – {R}`. The label, the text for the seat and all other seats stay as they are.

## 4. Behavior

### New game

- When `/options` has `person`, both pilot lists begin with `Me`. `app.py` does not send it, so its menu does not change.
- With `Me` in one seat, `Games` is 1 and cannot be changed. Choosing `Me` in the second seat too shows the server's message.
- What is chosen at first stays as it is today.

### The board

- **You are always at the bottom**, also as Ben. The opponent is above.
- While a question is open, the board is drawn from its view. So it also shows keywords, what an Aura is attached to and who blocks whom, when you point at a card. Between questions it is drawn from the pictures of `/game`.
- The page draws a list of opponents, each in an element of its own, and each side has an empty, hidden place for the command zone beside its hand. Today the list has one entry.
- Turns are the players' own, as in spec 039: `Ada's turn 4: first main phase`.
- Looking back with Back, Next or the slider shows an older picture and hides the choices. A line says that the game waits, and Live brings them back.

### The question

A panel between the board and the footer has the question and its choices. It is always in view, and scrolls by itself if there are many. Nobody else's question can be there, and without one it says `Waiting for Ben`.

- **Every choice of the view is offered**, in the table's order. Two that read the same, such as two Mountains in hand, are one button with a count, and it sends the first. `tap` choices are behind a button `Tap lands yourself`, because Forge taps for you otherwise, and mana that is left over is lost.
- **In words.** The page writes its own words from the fields, and uses the table's label where the kind has only that:

| Choice | Text |
| --- | --- |
| `play` | `Play Mountain` |
| `cast` | `Cast Burst Lightning, {R}` |
| `cast` with `text` | `Cast Burst Lightning with Kicker – {R}, {R}{R}`, `Cast Deceit with Evoke, {U/B}{U/B}` |
| `cast` for a cost in words | `Cast Bitter Triumph, {1}{B}, Pay 3 life` |
| `activate` | `Use Fanatical Firebrand: {T}, Sacrifice Fanatical Firebrand: It deals 1 damage to any target.` |
| `tap` | `Tap Watery Grave for U` |
| `attack` | `Hired Claw 1/2 attacks Ben`, or `attacks Jace (loyalty 4)` |
| `block` | `Hired Claw 1/2 blocks Deceit 5/5`, and `, needs 2 blockers` |
| `card` | The name, power and toughness, whose it is and where: `Hired Claw 1/2, yours, tapped` |
| `trigger` | The card's name and the trigger's text |
| `player`, `text` | The label |

Forge writes `CARDNAME` in some costs, such as `Sacrifice CARDNAME`. The page puts the card's name there.

- **One choice** (`to` is 1): one press sends it.
- **Several**: each press picks or takes back, and `Done` sends. `Done` is off until enough are picked. With `min` 0 there is `None`, which reads `No attack` or `No block` in combat, and an attack also has `Attack with all`, which picks each creature once, at the player.
- **An attacker** can be picked for one target only. Picking it for another moves it.
- **Order**: each press adds the trigger to a numbered list, and `Start over` empties it. The panel says that the first one resolves last.
- **A card name**: a text field and `Done`.
- **Refused by the game**: the panel shows the table's reason above the question, which is asked again.
- **What you were shown**, such as a revealed hand, is a line in the panel at the next question, and stays in "What happened".
- **The view could not be made**: the panel says so, and that only Stop and Concede are left.
- After sending, all buttons are off until the server has answered. If it refuses, its reason is shown and they are on again.
- Everything can be reached with the keyboard. When a question comes, the focus stays where it was, so that a key meant for one question cannot answer the next. A press does nothing if the question changed less than 0.4 seconds before.

### Pass and End turn

They stand in a row of their own at the right end of the panel, away from the choices about cards, with a line between. Each has its sentence from `skips` below it, always visible.

| Now | Button | What it says |
| --- | --- | --- |
| Your first main phase | `Pass` | Goes to combat. You can still play cards in your second main phase. |
| Your attack, after attackers | `Pass` | Goes on to blocks. |
| Your second main phase | `Pass` | Ends your turn. |
| Any of these | `Pass this phase` (`next`) | The same, and you are not asked again in this phase, unless something is on the stack. |
| Any of these | `End turn` (`turn`) | Skips everything you could still play this turn. You are still asked about attacking, and about triggers and targets. |
| Ben's turn | `Pass` | Lets this step go. You may be asked again this turn. |
| Ben's turn | `Pass until my turn` (`next`) | You can no longer play anything this turn, unless something is on the stack. You are still asked about blocks, triggers and targets. |
| Ben's spell on top | `Let it resolve` (`ok`) | `Fanatical Firebrand resolves.` |
| Your own spell on top | `Pass` | Lets your spell resolve. |

With floating mana, each sentence for an empty stack also says `Your floating mana is lost.`

**The land question.** `End turn`, and in the second main phase also the two passes, end the turn. If a `play` choice is open then, the page first asks `You can still play a land this turn. End your turn anyway?` with `Go back`, which has the focus, and `End turn`. It is part of the page and not a browser dialog.

### What Forge still decides

`What Forge decides for you` in the panel opens a list, `FORGE`. These hold after spec 038, and 2b and 2c take off what they change:

- Which lands and other mana pay, unless you tap them first.
- What you sacrifice, exile, tap, return or reveal to pay a cost, and which counters you remove. You choose what to discard.
- Convoke, improvise and delve, and how often to pay a cost that can be paid many times. X goes up to 10.
- How combat damage is divided, colors, kinds of counters, new targets for a copy, and the order of cards you put back.
- Who begins: whoever wins the coin flip.
- When only one choice is legal, it is taken without asking.
- When you are asked: in your main phases and after your attack, and in the other turn after attacks, after blocks and at the end, and only if you have something to play. Always when you can respond to something on the stack.

A choice whose cost has one of the second line's words, except for a card that pays with itself, also says `Forge picks what pays` on its button.

### Stop, Concede and the end

- While you play, `Concede` stands next to Stop in the header. It asks `Give up this game? It counts as a loss.` first. Stop asks `Throw this game out? It counts for nobody.`
- When the game is over the panel shows the result, and the page loads the whole game again, now with both hands and any reasons. Replay, Back and Next work as for any game.

### Reloading

On `live`, the page asks for the game, reads `people`, and asks again with `as`. If there is one name, that is you. It jumps to the newest picture and shows the open question. Nothing is kept in the browser. If the server is gone, the page says so as today, and the choices are off.

While it waits after an answer, the page asks every 0.15 seconds for the first 2 seconds, and then every 0.5 as today.

### Safety

All text comes from the table or the server and is set with `textContent`. The page puts no address, script or style from it anywhere. The policy with one pinned script stays.

### `runtime.zip`

The archive is older than the source since spec 030. It knows neither the `json` channel nor people's seats, so nobody who only cloned the repository could play. **It is rebuilt here once**, after spec 041 is merged, with everything of 030, 038, 041 and the names of alternative costs. 2c rebuilds it a second time. That is about 30 MB of history for each.

- Until this spec is merged, whoever wants to try a seat runs `make java`.
- After it, a clone can play as soon as the card data is unpacked. The app asks for that, and until step D2 it takes Python once.
- The rebuild is the last commit of the branch, made from the merged `main`, with no game and no benchmark running.
- Pilots get the same text and menus as before. Forge's AI still plays against a clock, so games drift apart as they always do.

### Other files

- `README.md`: playing in the browser, what Forge decides, Concede and Stop. The sentence about `make java` for the formats goes.
- `CLAUDE.md`: the comment behind `./gradlew -q :app:run`.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`, debt 1 (the archive is current again, until the next change), and debt 4.
- `docs/java-move.md`: O says what is done, and the archive is rebuilt here and with 2c.
- `specs/README.md`: items 8, 12 and 16.
- `specs/038-a-persons-seat.md`, one version up: `text` also names the alternative cost, and step O no longer waits for 2c.
- `specs/041-games-with-a-commander.md`, one version up: this spec rebuilds the archive, not 2c.

Expect about 270 lines of code in two files: 260 in `viewer.html` and 10 in `ClaudeController.java`. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

The functions run in Node, as those of spec 007 do. The views in the tests come from real games.

**Every choice, in words**

- **AC-1** For saved views of every kind of question and choice, the ids of `choices` are exactly those of the view, each once. Every row of the table of texts is among them, and no text holds `CARDNAME`.
  Check: tests/test_viewer.py::Seat.test_every_choice_in_words
- **AC-2** `reply` gives the ids for one choice, several, an order, `none` and a card name. It gives `''` for too few, too many and an order with one missing.
  Check: tests/test_viewer.py::Seat.test_reply
- **AC-3** A person's `cast` choice names its alternative cost, alone and with a kicker. For evoke, warp and flashback the name is right, and `WebSlinging` becomes `Web Slinging`. For another seat `text` stays empty.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::alternativeCostsHaveNames
- **AC-4** `forgePays` is true for sacrificing, exiling, tapping, returning, revealing and removing counters, and false for mana, life, a discard, `{T}` and `Sacrifice CARDNAME`.
  Check: tests/test_viewer.py::Seat.test_what_forge_pays

**Pass and End turn**

- **AC-5** `skips` gives the sentence of each row of its table, with floating mana and without.
  Check: tests/test_viewer.py::Seat.test_what_each_pass_skips
- **AC-6** `landLeft` is true for `turn` with a land to play in either main phase, and for `pass` and `next` only in the second. Without a land to play, and in the other turn, it is false.
  Check: tests/test_viewer.py::Seat.test_land_question

**The board**

- **AC-7** `pictured` gives the same players, stack and cards as the referee's picture of the same moment, with the opponent's hand as blanks, for a person in either seat. A list of two opponents gives three players.
  Check: tests/test_viewer.py::Seat.test_pictured
- **AC-8** With a stand-in server, the page asks for `live`, then with `as`, and shows the open question. The same happens after a reload. When the game is over it asks for everything from 0. An answer is sent once, with the game and the number, and a refused one brings the buttons back.
  Check: tests/test_viewer.py::Seat.test_asks_and_answers
- **AC-9** Without `person` in `/options` and `people` in `/game`, the page sends the same requests as before, and has no `Me` and no panel.
  Check: tests/test_viewer.py::Seat.test_other_games_are_unchanged
- **AC-10** The page has one script and never makes HTML from text.
  Check: tests/test_viewer.py::Seat.test_builds_no_html_from_text

**The archive**

- **AC-11** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-12** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-13** The archive is that of the source.
  Check: manual: after `make runtime`, unpack the new `runtime.zip` into an empty folder. `cmp` finds no difference between its `Duel`, `SeatView` and `ClaudeController` classes, inner ones included, and a fresh build. Then `make smoke` names a winner.

**By hand**

- **AC-14** A person plays whole games in the browser, with a fresh clone of the branch and without `make java`.
  Check: manual: play `red` as Ada against Forge's AI with `auras` to its end, and one game as Ben. On the way: keep or mulligan, play a land, cast a kicked and a plain Burst Lightning, pick a target, attack with two, block, and press End turn with a land in hand. The land question comes. Reload in the middle of a question: it is there again. Read the opponent's hand count and check that no hand is shown.
- **AC-15** Alternative costs read well.
  Check: manual: play `dimir` until Deceit is in hand. Its button says Evoke in words.
- **AC-16** Concede and Stop each ask first and end the game. The list shows `Ben won` for the first and `void` for the second. The page then shows both hands.
  Check: manual: do both, and read both `summary.json` files.
- **AC-17** It can be used with the keyboard alone and at 900 pixels wide, and the panel never covers the hand.
  Check: manual: play three turns with Tab and Enter. Make the window narrow and go on.
- **AC-18** The other two servers are unchanged.
  Check: manual: open the menu with `python3 app.py`, and a finished game with `python3 viewer.py`. Both look as before.

## 6. Context files

- `specs/044-a-persons-seat-in-the-app.md`: every request and field the page uses.
- `specs/030-seat-view.md`: what each kind of choice has, and what `pass`, `ok`, `next` and `turn` do.
- `viewer.html`: `side`, `card`, `draw`, `ask`, `options` and `menu`. `tests/test_viewer.py`: `Page`, and `SERVER_HEAD`, a stand-in for the server.
- `ClaudeController.java`: `chooseSpellAbilityToPlay`, for when a seat is asked and for `extras`, where the name goes.
- Forge at the pinned commit: `AlternativeCost`, and `SpellAbility.getAlternativeCost`.
- `CLAUDE.md`: a Java change touches four things. `tools/build_runtime.py`.

**Tried on 2026-12-27**, see spec 044 for how. No page was built.

- In real views, casting Nova Hellkite for its warp cost and for its full cost differ only in the mana symbols. So does the evoke cost of Deceit. Nothing in the view says which is which, which is why the table has to.
- That `getAlternativeCost` is set on those spells was read in Forge's code and not tried.
- Costs come with `Sacrifice CARDNAME` in them.

## 7. Open questions

1. **Rebuild `runtime.zip` here, and again with 2c?** Without it only people who can run `make java` can play before 2c. Each rebuild adds about 30 MB to the repository for good. Suggestion: yes, once here after 041 is merged, and once with 2c.
2. **Should the table name the alternative cost?** The page could guess it by looking for the cost in the card's text, without touching Java. That fails when something changes the cost. Suggestion: the table says it, in about 10 lines, because the archive is rebuilt anyway.
3. **Does End turn still ask about attacking?** The table asks, and the page could answer "no attack" by itself. Suggestion: ask. The page says so on the button, and a forgotten attack is worse than one more press.
4. **Does one press send a choice?** A wrong press cannot be taken back. Asking each time would make every turn slower. Suggestion: send at once, except when the turn would end with a land left, and for Concede and Stop.
