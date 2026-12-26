---
id: "030-seat-view"
title: "Describe each decision as data, next to the text"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "016-java-tests"
produces:
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatText.java"
  - "src/test/java/com/dnabusleyllc/magictable/Json.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/forge-changes.patch"
  - "tools/build_runtime.py"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "tests/test_safety.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 030: Describe each decision as data, next to the text

## 1. Purpose

A seat gets its decisions as text that was written for pilots. A browser cannot show a board from that without taking the text apart, which is debt 3. This spec makes the game's process describe every decision as data too: a `SeatView` with the public board, the seat's own hand, the question, and every choice the table offers with an id to answer with. A person has to be able to play from it in step O without reading the text.

It is the first part of step M of `docs/java-move.md`. It serves two lines of `INTENT.md`: "Hidden information stays hidden", and "You can hand a finished game to someone and they can replay it".

**Step M is split**, because all of it would be well over 300 lines of code:

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **This spec** | Makes the `SeatView`, proves that it says what the text says and hides what it must, and saves it with the game | 280 |
| **Part 2**, a spec of its own | A seat can ask for its `SeatView` over its channel. A person is asked what Forge's AI decides today (section 4). `runtime.zip` is rebuilt. | 60 for the channel, plus the questions |

So nothing is sent yet after this spec. The ids are already commands that the table accepts, which AC-4 tests. Part 2 only has to carry them.

## 2. Non-goals

- Sending the view to a seat, a new protocol line, or anything in Python, the app or the page.
- Any change to the text channel. No pilot, prompt or menu changes.
- Asking a new question. Section 4 lists what Forge's AI decides, for part 2.
- Printing the text from the `SeatView` in the game itself. Both are made side by side, or comparing them would prove nothing. Step N does that.
- Pilot help. What `facts` works out is not in the view.
- The seat's own deck list, and answers to `deck`, `card`, `view`, `facts` and `mana`.
- Fixing what the text gets wrong or leaves out, such as backlog item 10.
- Rebuilding `runtime.zip`.

## 3. Interfaces

### `SeatView.java`

In the package `com.dnabusleyllc.magictable`. All lists and maps keep their order.

    public record SeatView(
        int line,                      // lines in the seat's transcript once this question is printed
        int turn,
        String phase,                  // as in the text, such as MAIN1. "" before the first turn
        boolean yourTurn,
        Map<String, Integer> pool,     // your floating mana: W U B R G C
        Side you,
        Side them,
        List<Shown> hand,              // yours
        List<Fight> combat,
        List<OnStack> stack,           // top first, as in the text
        List<Said> said,               // what was printed since the last view
        Question question,
        Map<String, Info> cards) {     // by name, for every card named anywhere in this view

      /** One side of the table. It has no field for a hand, only for its size. */
      record Side(String name, int life, int library, int handSize, Map<String, Integer> counters,
          List<Shown> battlefield, List<Shown> graveyard, List<Shown> exile) {}

      record Shown(int id, String name, String zone, boolean mine, String type,
          boolean land, boolean creature, boolean planeswalker, boolean token,
          int power, int toughness, int damage, int loyalty,
          boolean tapped, boolean sick, boolean faceDown, String under,
          String chosenType, int attachedTo, Map<String, Integer> counters,
          List<String> keywords) {}

      /** attacked is the id of a planeswalker or battle, 0 for the player, or -1 if it has left combat. */
      record Fight(int attacker, int attacked, List<Integer> blockers) {}

      record OnStack(int card, String name, String by, String text) {}

      record Said(String kind, String text, String zone, List<Shown> cards, int of) {}

      record Question(String kind, String title, int min, int max, List<Choice> choices) {}

      record Choice(String id, String kind, String label, Shown card, int other,
          String cost, String text, String color, int needs) {}

      record Info(String cost, String type, String text, String colors) {}

      static SeatView of(ClaudeController pilot, int line, List<Said> said, Question question)

      /** One line of JSON. */
      String json()

      /** The line that is saved when a view could not be made: {"line":N,"error":"..."} */
      static String failed(int line, Throwable why)
    }

**JSON.** The keys are the names of the fields. A field that is `false`, `0`, `""`, `null` or empty is left out, and a reader takes a missing one as exactly that. Strings are escaped as JSON asks, so a view is always one line.

**`Shown`**

- `mine`: you control it. `zone` is Forge's name, such as `Battlefield` or `Library`.
- `type` is the card's type line as it is now, so an animated land says so. `power` and `toughness` are filled in for every creature card, in any zone.
- `sick` is what the text calls `sick`. `attachedTo` is the id of the card it is attached to.
- `keywords` holds what the card has now, granted ones included. Only on the battlefield.
- `under`: the card's real name, if it is face down and you may look at it. Forge decides that (`canFaceDownBeShownTo`).

**`Fight`**: with -1 the text prints `<Nothing>` as what is attacked.

**`Said`**

| `kind` | Text | Other fields |
| --- | --- | --- |
| `log` | A line of the game log, without the leading bar | |
| `error` | Why an answer was refused, without the leading `!!` | |
| `revealed` | | `zone`, `cards` with only `id` and `name`. `of` is the size of their hand when a card made them reveal some of it for a discard, and otherwise 0. |
| `note` | Any other line, such as `HARMFUL` or `BURN`, unchanged. Hints for pilots. A page need not show them. | |

Replies to `deck`, `card`, `view`, `facts` and `mana` are not in `said`. New lines of the game log that `view` prints are, because the text shows each only once.

**`Question`**

| `kind` | When | `title` |
| --- | --- | --- |
| `priority` | You may act | `""` |
| `attack`, `block` | Combat | As printed |
| `choose` | Every other list | As printed, such as `TARGET for ...` |
| `name` | Any card name may be typed. There are no choices: the name is the answer. | As printed |

**`Choice`**

| `kind` | Id | What it is, and which fields it has |
| --- | --- | --- |
| `play`, `cast`, `activate` | `#0`, `#1` ... | `card`, `cost`, and `text` for an ability. A spell with two costs is two choices. |
| `tap` | `#5` ... | `card`, `color`. Always here, also when the text does not list them. |
| `pass` | `pass` | Nothing on the stack, or your own spell on top |
| `ok` | `ok` | The opponent's spell or ability is on top: let it resolve |
| `next` | `next` | Only with an empty stack. On your turn: go on to the next step. On theirs: no more `priority` questions before your turn, unless something is on the stack or you have mana floating. Blocks and all other questions still come. |
| `turn` | `turn` | Your turn, empty stack: no more `priority` questions this turn, unless something is on the stack or you have mana floating. The attack question and all others still come. |
| `attack` | `#0` ... | `card` attacks `other`, the id of a planeswalker or battle, or 0 for the player |
| `block` | `#0` ... | `card` blocks `other`. `needs` is how many blockers it takes, if more than one. |
| `card` | `#0` ... | `card` |
| `player`, `text` | `#0` ... | Only `label`: a player, yes or no, a mode, a number, a type, a name, or a spell on the stack |

`label` is what the text prints for the choice. For the last four in the first column of ids, `pass`, `ok`, `next` and `turn`, it is the id. A page shows its own words.

**The answer** is the ids, joined with `;`, between `min` and `max` of them: `#0;#2`. If `min` is 0, `none` picks nothing. With `priority`, `min` and `max` are 1. The table accepts all of this today. It does not notice an id that is given twice, so whoever answers has to check that.

### `ClaudeController.java`

    /** In Seat: one line of JSON for each question, in order. */
    final List<String> views

    /** Adds the view of this question. Never throws and never changes the game. */
    void show(Supplier<SeatView.Question> question)

`show` is called right after a question is printed, in the three places that print one: `ask`, `chooseCardName` with a predicate, and `chooseSpellAbilityToPlay`. So a question that is asked again gives a new view.

### `Duel.java`

At the end of a game it writes `seat1.jsonl.gz` and `seat2.jsonl.gz` next to `seat1.txt` and `seat2.txt`: UTF-8, one view on each line. A seat of Forge's AI gets no file.

### `tools/build_runtime.py`

`TABLE` becomes a list, `OURS`, with `Duel.java` and `SeatView.java`. The patch keeps holding only changes to Forge and the controller. `README.md` says that the patched Forge needs `SeatView.java` next to it to compile.

### Test classes

- `SeatText` writes text from the JSON of a view, and `Json` reads JSON. Both are test code, because step N decides where the text is written later.
- `RandomGamesTest` starts `Duel` with `-Dfuzz=true` in a process of its own, with the classpath, `res` and `empty` of the test. It writes to a temporary folder and takes a free port. Two games by default, at the same time. `SEATVIEW_GAMES=12` plays 12, four at a time, which should fit in the 60 seconds that Gradle gives the tests. It writes how often each kind of question and choice came up to `build/random-games.txt`, because Gradle does not print what a test prints.
- `Board` gets cards for the opponent's hand, for either library and for exile, face down too, and a way to answer a question and read `views`.

## 4. Behavior

### Hidden information

**The rule: a view depends only on what the seat may know.** If two games differ only in cards that are hidden from the seat, its views are the same, byte for byte. The one exception is the ids that Forge gives the cards when a game begins, see below.

- **Hands and libraries.** The opponent's hand is a number. Both libraries are numbers. Your own library is hidden from you too.
- **Reveals.** `revealed` has the cards that were revealed and no others. The rest of the hand stays a number. A reveal is in one view, the next one. Remembering it is up to the reader.
- **Choices.** Some effects let you choose from the opponent's hand or library, such as Deadly Cover-Up. Then the cards you may choose from are in `choices`, as they are in the text today. Nothing else from that zone is.
- **Face down.** On the battlefield and the stack, a face-down card has the id and the empty name it has in the text. `under` is there only if you may look. In exile, a face-down card that you may not look at has no id, name or type, only `faceDown`. If a question offers such a card as a choice, its `card` has the id, because the text prints it.
- **`cards`** has only names that are in the view. It comes from the printed card, or from the token itself.
- **The file** of a seat holds what that seat was told, like `seat1.txt`. It is written when the game is over.

**What an id gives away.** Forge numbers the cards of both decks when the game begins, each deck in the order of its card names. So every id you see says a little about the deck list: another list gives other ids. It says most about a face-down creature, because the id narrows down which card it is. The text has this leak today. The view has it too, because both must show the same ids. See question 2. The tests of AC-7 to AC-9 give the cards that differ the same ids, so they prove everything but this.

### The same as the text

- Taking the views in order, the text between two `line` numbers equals what `SeatText` writes from the view. Lines that start with `  > ` are the seat's own answers and are left out. So are the replies to `deck`, `card`, `view`, `facts` and `mana`, which random games never ask for.
- `SeatText` writes a `label` as it is only for `player` and `text`. It builds all other labels from the other fields. So the test also proves that the fields are right.
- The view may hold more than the text: exile, keywords, `under`, attachments, blockers, mana colors, `tap` choices, card text, and the choices when there are more than 45. `SeatText` skips those. AC-5 checks them on set up boards.
- What is printed after the last question, such as `GAME OVER`, is in no view.

### When something goes wrong

If making a view fails, `failed` is saved in its place, the game goes on, and the text is not affected. `said` starts empty again. A random game with such a line fails the test. A game that is stopped leaves no view files, as it leaves no `seat1.txt` today.

### What the table and Forge's AI decide for a seat

Found by reading `ClaudeController` and Forge at the pinned commit. "Seen" means that a card in `decks/` does it. The rest was not looked for in games.

**None of these gets a question in this spec.** A new question changes the text, and a pilot that does not know it gets stuck. In this spec the view only shows what is already on offer.

**Part 2 asks a person, and only a person.** The table is told at the start, on stdin, that a seat is played by a person. Without that, the table asks what it asks today and prints the same text. So pilots, Claude agents and saved prompts do not notice.

*For part 2, needed before step O:*

| Choice | Who decides now |
| --- | --- |
| **Optional costs**, such as kicker. Seen: Burst Lightning, Consult the Star Charts. | Forge's AI picks one set of them. If it picks any, the menu has the spell with that set and without. If it picks none, only without. Other combinations are never offered. When an effect casts the spell, the seat gets a yes or no for all of them together. |
| **Which mana pays** | Forge's AI. A seat can tap first, and the `tap` choices in the view are enough for that. |
| **What else pays**: which card to sacrifice, exile, tap, return, reveal or behold, and which counters to remove | Forge's AI. Two are asked today: which card to discard, except for a few unusual costs, and where a -1/-1 counter goes. |
| **Convoke, improvise, delve** | Forge's AI |
| **How often to pay** a cost that can be paid many times, such as multikicker, and by how much to reduce one | Forge's AI |
| **Order of simultaneous triggers** | Forge's AI. `flip` turns its order around, but the seat is not told that there is anything to order. |
| **Combat damage** among several blockers, with trample too, and the order of blockers | Forge's AI |
| **Damage or counters divided as you choose** | Nobody. The seat picks the targets and nothing sets the shares. By reading, dealing the damage then fails. Not reproduced. Pilots have this problem too, so it is a bug to fix for everyone. |
| **Colors**, other than for a mana ability picked from the menu | Forge's AI |
| **Either-or questions**: tap or untap, heads or tails, odd or even | Forge's AI |
| **Kind of counter**, a keyword or protection to give, and a number from a given list | Forge's AI |
| **Which permanents to destroy**, when an effect lets you pick | Forge's AI |
| **Whether to pay** a part of a cost that asks first | Forge's AI |
| **New targets** for a copied or redirected spell | Forge's AI for a copy. Otherwise they never change, and if a spell has several targets, the first is the one that is redirected. |
| **Order of cards** put into a library or graveyard, and which cards to reveal from hand | Forge's AI |
| **Playing first or drawing** | The winner of the coin flip always plays first |
| **Cards that begin in play** from the opening hand | Forge's AI |
| **When you may act** | On your turn the table stops in both main phases and after attackers are declared. On the opponent's turn it stops after attacks, after blocks and in the end step. In every other step, and after blocks on your own turn, it stops only if something is on the stack and you can respond. It never stops while your own spell is on top. Floating mana makes it stop anywhere. |
| **What is on the menu** | Forge's AI judges whether a cost can be paid, so it can leave out something legal. X goes from 0 to 10. |
| **"Do you want to play"** a card from an effect | Always yes |
| **Forced and pointless choices** | With one legal choice the table takes it and does not say so. It skips "tap up to N" when only your own cards could be tapped, and Superior Spider-Man's copy when no graveyard has a creature. |

*Later, each when a deck needs it:*

- exert and enlist, attack taxes, splice, assist, and which prevention or replacement effect applies first
- piles, votes, bids, clash, dice, and choosing one card of each kind
- naming a face or state of a card, and which static ability applies
- sideboarding, stickers, contraptions, sectors, planes, and other cards that no constructed deck here can have

*For part 2 to show, not to ask:* cards that a choice brings along (backlog item 10), and the top card of a library when you may look at it.

### `runtime.zip`

**This spec does not rebuild it**, although it changes Java. Each rebuild adds about 30 MB to the repository for good, and nothing reads the view before step O.

- **Specs 027 and 029.** 027 rebuilds once for itself and for 029, which changes no Java. That can go ahead at any time.
- **Part 2** rebuilds once, for itself and for this spec, when it holds everything step O needs from the game's process. The format lists of step Q go in then too, if that spec is ready.
- That is **two rebuilds** for 027, 029, this spec and part 2. If this spec is merged before 027 rebuilds, that archive simply has this code too. It saves nothing, because part 2 needs its own.
- **One rebuild** is possible only if 027 waits for part 2. See question 1.

Until then the archive is older than the source, on purpose. Players get the old code, which plays the same. Whoever wants view files runs `make java`. `docs/ARCHITECTURE.md` says so under debt 1. `make verify` tests our classes from the source, so it does not notice.

### Order of work

- AC-1 is written first, in a commit of its own, and passes on today's code.
- Spec 027 changes the same Java files. Whichever is built second starts from a `main` that has the other. The lines of 027 are `FACT` lines, which are not in the view, and `BURN`, which is a `note`. So neither spec changes the other.

### Other files

- `docs/ARCHITECTURE.md`: `SeatView.java`, the two new files of a game, debt 1 as above, and debt 4 points to the list here.
- `docs/java-move.md`: step M is split, and part 2 rebuilds the archive.
- `CLAUDE.md`: the table is three Java files. `SeatView.java` is not in the patch. The rule that a Java change rebuilds `runtime.zip` gets one exception: an approved spec may leave it to a later spec, if it says so. Approving this spec approves that. The reminder that `make java` prints stays.
- `specs/README.md`: divided damage and what card ids give away become backlog items.

## 5. Acceptance criteria

**The text**

- **AC-1** On set up boards, what the seat is shown at a priority, target, attack, block and discard question equals the text written down in the test. The test passes before the change and is not edited after it.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::textIsAsBefore
- **AC-2** In random games, the text written from each view equals the printed text, for both seats, and no line is one that `failed` wrote. If it fails, the message names the decks, the line and both texts, and the game's files are kept.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::viewsSayWhatTheTextSays
- **AC-3** The same holds for 24 random games, and they include every kind of question and choice in section 3 except `tap`, `pass`, `ok`, `next` and `turn`, which the text does not list.
  Check: manual: run `SEATVIEW_GAMES=12 ./gradlew test --rerun --tests '*RandomGamesTest'` twice, with `JAVA_HOME` at a JDK 21. It passes both times. Put `build/random-games.txt` of both runs in the pull request. For a kind with 0 in both, add a board to `SeatViewTest`.

**Enough to play from**

- **AC-4** Sending a choice's id does what the choice says: playing a land, casting a spell at a target, tapping for a color, `ok`, `pass`, `next`, `turn`, an attack on a planeswalker, a block, two of three cards with `;`, and `none`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::idsAreAnswers
- **AC-5** What the text leaves out is in the view: exile, an Aura and what it is attached to, a keyword until end of turn, who blocks whom, floating mana by color, `tap` choices, all 46 choices of a list of 46, and the cost, type and text of every card named.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::holdsWhatTheTextLeavesOut
- **AC-6** With an empty stack there is `pass` and no `ok`. With the opponent's spell on top there is `ok`, and no `pass`, `next` or `turn`. In the opponent's turn there is no `turn`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::waysToPass

**Hidden information**

- **AC-7** Two boards that differ only in the cards in the opponent's hand and in both libraries give the same JSON, at a priority, an attack and a target question.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::hiddenCardsChangeNothing
- **AC-8** The opponent has two cards and reveals one. Changing the other one changes nothing. Changing the revealed one changes the view. This holds for a plain reveal and for a discard that the seat chooses, and the next view no longer has the reveal.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::onlyWhatIsRevealed
- **AC-9** Changing the opponent's face-down card on the battlefield or in exile changes nothing. In exile it has no id, unless it is a choice. Your own face-down creature has `under`.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::faceDownStaysHidden
- **AC-10** `SeatView.java` reads no hand but the seat's own, and of a library only the size. The check on the controller now covers both files.
  Check: tests/test_safety.py::Hidden.test_controller_reads_only_its_own_hand

**The rest**

- **AC-11** Quotes, backslashes, line breaks, control characters and accents come out as valid JSON on one line, compared with JSON written out in the test. Empty fields are left out.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::jsonIsOneValidLine
- **AC-12** When the question cannot be made, `show` does not throw, a line with `error` is saved, and the next view is complete.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::failureLeavesTheGameAlone
- **AC-13** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-14** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-15** Every Java file of ours goes into the archive: it is the controller, or it is in `OURS`.
  Check: tests/test_safety.py::Sources.test_archive_gets_every_class
- **AC-16** A real game with a pilot plays as before and leaves views.
  Check: manual: run `make java` in the worktree and play one game, `red` against `red`, with a local model in one seat. The game is not void. `gzip -dc games/ID/seat1.jsonl.gz | grep -cE '^\{"line":[0-9]+,"error":'` says 0. A refused answer is a `said` of kind `error`, and that is fine. Put the size of the new file next to that of `replay.json.gz` in the pull request.
- **AC-17** `runtime.zip` was not rebuilt here.
  Check: manual: `git diff --stat origin/main...HEAD -- runtime.zip` prints nothing.

## 6. Context files

- `ClaudeController.java`: `ask`, `pick`, `desc`, `state`, `printLog` and `chooseSpellAbilityToPlay`. They print everything a view has to say.
- `Duel.java`: `js` and `spectate` describe a table with both hands, for the viewer. Do not reuse them for a seat.
- `Board.java` and `CombatMathTest.java`: how a board is set up.
- `docs/java-move.md`: steps M, N and O, and "The browser seat".
- `tools/build_runtime.py` and `tools/sync_patch.py`: what goes into the archive and the patch.
- Forge's `PlayerControllerAi.java` and `AiCostDecision.java` at the pinned commit: what the list in section 4 comes from.

## 7. Open questions

1. **Two rebuilds of `runtime.zip`, or one?** With two, 027 rebuilds for itself and 029, and part 2 rebuilds for itself and this spec. With one, 027 waits until part 2 is done. That saves about 30 MB of history, but the fixes of 027 and the benchmarks of 029 wait for two more specs, and AC-15 and the order of work in 027 have to be rewritten. Suggestion: two. This spec itself adds none.
2. **Leave the card ids as they are?** Forge gives them out in the order of the names in each deck. So they say a little about the opponent's deck list, and they narrow down what a face-down card is, in the text and so in the view. Hiding them in the view alone would break the comparison with the text, and changing the text is not allowed here. No card in `decks/` was found with morph, cloak, manifest or foretell. Suggestion: leave it, and add a backlog item to fix both at once, before anyone plays such a deck.
3. **Ask a person, and only a person, what Forge's AI decides?** The alternative is to ask every pilot too. That changes prompts and the pilots' code, and would need new measurements. Suggestion: only a person, in part 2, with the first table of section 4. If that is over the size limit, costs and triggers come first.
4. **Save the views of every game?** `docs/java-move.md` wants boards in both forms for step N. It makes `games/` bigger, and by how much is not measured. Suggestion: save them always. AC-16 reports the size.
5. **Play two random games in `make verify`?** Each took 5 to 8 seconds here, and two at a time should add about 8 seconds. The gate should stay under 30, but on 2026-12-26 it already took 65 here, before any of this, nearly all of it in the Python tests. Random games can also fail on a card nobody thought of, in a pull request that has nothing to do with it. That is a real bug each time, but it can be a nuisance. Suggestion: yes, two.
