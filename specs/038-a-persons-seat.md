---
id: "038-a-persons-seat"
title: "Send a seat its view, and ask a person about optional costs and triggers"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "016-java-tests"
  - "030-seat-view"
produces:
  - "src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/PersonTest.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/ClaudeController.java"
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "src/forge-changes.patch"
  - "src/test/java/com/dnabusleyllc/magictable/Board.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/SeatText.java"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
---

# Spec 038: Send a seat its view, and ask a person about optional costs and triggers

## 1. Purpose

Since spec 030 the game's process makes a `SeatView` for every question, but only saves it. The browser seat of step O needs it while the game runs. A person also has to make the choices that Forge's AI makes for a seat today. This spec opens the channel, tells the table which seats are played by a person, and gives a person the first two of those choices: optional costs, such as kicker, and the order of triggers.

It serves two lines of `INTENT.md`: "Hidden information stays hidden", and "The engine does rules and arithmetic".

**Part 2 of step M is split in three**, because all of it is about 650 lines of code:

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **2a, this spec** | A seat can ask for its view. The table knows which seats are people. Optional costs and the order of triggers. | 150 |
| **2b**, how costs are paid | Which cards to sacrifice, exile, tap, return, reveal or behold, and which counters to remove. Convoke, improvise and delve. How often to pay a cost such as multikicker. X above 10. | 230 |
| **2c**, everything else, and the archive | The other rows of the list in section 4 of spec 030. `play.py` says that `me` is a person. `runtime.zip` is rebuilt, once for 030 and all three parts. | 270 |

They are built in this order, and step O waits for 2c. Section 4 says which part has which row, and what was found in Forge's code for 2b and 2c.

## 2. Non-goals

- Rebuilding `runtime.zip`. 2c does it. Approving this spec approves that, as `CLAUDE.md` asks.
- Any new question, line of text or menu line for a seat that is not a person's.
- Any change in Python, the app or the page. After this spec nothing outside the tests says that a seat is a person's or asks for a view.
- Telling Claude agents about the new request. `PILOT.md` and `seat.py` stay as they are.
- A view between two questions, while the opponent thinks. Step O takes the live board from the recorder, as `docs/java-move.md` says.
- Answers to `deck`, `card`, `view`, `facts` and `mana` as data.
- Taking back a spell halfway.

## 3. Interfaces

### Who is a person

The third line on stdin, the referee's key, may be followed by the numbers of the seats that people play, with single spaces:

    Ada KEY /path/to/deck.txt
    Ben AI /path/to/deck.txt
    REFEREEKEY 1

`1` is the first seat and `2` the second. `REFEREEKEY 1 2` means both. Without a number no seat is a person's, which is what every program sends today. The third line was chosen because `Engine$Guard` in the app passes on exactly three.

### Asking for a view

A request whose first line after the key is `json` is answered with one line of JSON instead of text:

    KEY                     KEY
    json                    json
    \x04                    D12
                            #0;#2
                            \x04

The left one waits for this seat's next question. If one is open already, it gets that one at once, as often as it asks. The right one answers question D12 and then waits for the next. It takes exactly one line of answer, the ids that spec 030 describes.

| Answer | When |
| --- | --- |
| `{"decision":12,"view":{...}}` | A question is open. `view` is, byte for byte, the line that is saved for it. |
| `{"rejected":"...","decision":12,"view":{...}}` | Nothing was sent to the game. Without `decision` and `view` if no question is open. |
| `{"waiting":true}` | No question came within the 560 seconds of a text request. Ask again without an answer. |
| `{"over":"GAME OVER. Winner: ..."}` | The game has ended. The text is the line the seat was given at the end. |

`rejected` is one of these:

- `not the current decision`: the number is wrong, or no question is open
- `send one answer`: there is no answer, or more than one line
- `not an answer: X`: X is `deck`, `view`, `facts`, `mana`, `flip`, or starts with `card `

An answer that the game refuses, such as an illegal attack, is not `rejected`. It gives a new decision number and a new view, with a `said` of kind `error`, as in spec 030.

### `ClaudeController.java`

    // In Seat:
    public final boolean person;
    public Seat(String n, String k)                    // person is false
    public Seat(String n, String k, boolean person)
    /** As request, but the answer is one line of JSON. cmds does not hold the word json. */
    public synchronized String requestView(List<String> cmds, long ms) throws InterruptedException

### `Duel.java`

    /** Whether seat 1 and seat 2 are played by people, from the third line on stdin. */
    static boolean[] people(String line)

It throws `IllegalArgumentException` for anything after the key that is not `1` or `2`.

### `SeatView.java`

    /** x as a JSON string, quotes included. */
    static String text(String x)

One new kind of question and one new kind of choice. Only a person's seat gets them.

| | `kind` | What it is |
| --- | --- | --- |
| Question | `order` | Put all choices in order. `min` and `max` are both their number. The answer has every id once: `#1;#0`. |
| Choice | `trigger` | `card` is the card it comes from, `text` is what Forge prints for it. The label is the card's name, `: ` and the text. |

A `cast` choice of a person's seat has a `text` if optional costs are part of it: each cost as Forge's `OptionalCostValue` prints it, joined with `, `. It is empty for a spell without them, and always for other seats. The label does not change.

### Test classes

- `Board` gets a constructor `Board(boolean person)`. `Board()` stays, and is not a person's.
- In `RandomGamesTest`, every second random game has a person in both seats, so the default of two games has one of each kind and takes no longer. The count in `build/random-games.txt` has `order` and `trigger` too.
- `SeatText` writes an `order` question like a `choose` question.

## 4. Behavior

### The channel

- **Every seat with a key may ask for its view.** It holds only what that seat may know, which spec 030 proves. A seat of Forge's AI has a key that nobody knows, so nobody can ask for its view.
- **Views and text do not affect each other.** A `json` request takes nothing out of the text that is waiting for the seat. The next text request prints everything since the last text request. An answer sent either way counts for both.
- **A failed view.** If the view could not be made, `view` is the line with `error` that is saved. The question is still open and can be answered, and a text request shows it. What a page does then is up to step O.
- **Two requests at once** for the same seat get the same question. The first answer counts, and the second is `rejected` because the number has moved on.

### Optional costs

This is for a person only. Other seats keep the menu they have, where Forge's AI picks one set.

- **The menu has one line for each set of optional costs that can be paid**, the empty set included. Burst Lightning with five lands is there twice: for {R}, and for {R} with the kicker. With two optional costs there are up to four lines.
- A line is there only if the spell can be played that way, has its targets and can be paid for, by the same checks as today. So a spell that can only be cast with its optional cost, such as one with jump-start, is there with it and not without.
- The lines of one spell stand together, the one without optional costs first, then in the order in which Forge lists the costs.
- A spell with more than four optional costs gets each cost alone and all together, not every set. No card in `decks/` has more than one.
- **When an effect casts the spell**, the question is `Pay optional costs for CARD?` with the choices `none` and each set that can be paid. It replaces the yes or no for all of them together. If no set can be paid, nothing is asked.

### Order of triggers

This is for a person only too.

- When two or more of the person's triggers happen at the same time, the table asks `ORDER your triggers: the first resolves last`, before targets are chosen. They go on the stack in the order of the answer.
- If all of them read the same, that is the same card name and the same text, nothing is asked.
- An answer that names a trigger twice, or not all of them, is refused with `need each one once`, and the question is asked again.
- `flip` changes nothing for a person's seat.

### When something goes wrong

- A bad number on the third line ends the process before it prints `ready`, with the reason in `err.txt`. The programs that start tables already report that.
- A seat of Forge's AI that is also named as a person's stays Forge's AI.
- If Forge fails while it works out one set of optional costs, that line is left out and the others stay. The seat gets the note that is printed today when a spell is skipped.

### Which part has which row

From the list in section 4 of spec 030.

| Row | Part |
| --- | --- |
| Optional costs. Order of simultaneous triggers. | **2a** |
| What else pays. Convoke, improvise, delve. How often to pay. Whether to pay a part of a cost that asks first. X above 10. | 2b |
| Combat damage. Damage or counters divided as you choose. Colors. Either-or questions. Kind of counter, keyword, protection, number from a list. Which permanents to destroy. New targets. Order of cards, and cards to reveal. Playing first or drawing. Cards that begin in play. When you may act. "Do you want to play". Forced and pointless choices. Cards that a choice brings along. The top card of a library. | 2c |
| Which mana pays: the `tap` choices are enough. What is on the menu: Forge's AI still judges what can be paid. | none |

### Found in Forge's code, for 2b and 2c

At the pinned commit, by reading. None of it was tried.

- **Costs** are decided in `AiCostDecision`, which also runs when the AI only wonders whether to play something. Only three places in `ComputerUtil` use it to pay for a spell or ability on the stack or its effect. If those call `getCostDecisionMaker`, which exists already, a person's controller can return its own version, and Forge's AI plays as before.
- **Convoke, improvise and delve** are asked both when a cost is really paid and when it is only tried out. The controller is not told which. So 2b has to ask only inside `payManaCost`. It also has to check that the rest can be paid before it accepts an answer, because creatures are tapped and cards exiled before the mana is paid.
- **A spell that could not be paid for** is not offered again that turn. For a person that is a trap, and 2b has to undo it.
- **The order of blockers** needs no question. Forge only asks for it under old rules that the table does not turn on. Combat damage is then divided freely among the blockers.
- **New targets for a copy** need one more small change in the patch, because the method is closed to our class.
- **Format lists for step Q** should not go into the rebuild of 2c unless Q's spec is ready by then. Q needs a program of its own that uses Forge's classes, so it probably needs its own rebuild anyway.

### Other files

- `docs/ARCHITECTURE.md`: the `json` request in the table of the protocol, the third line on stdin under "One game", and debt 4, which no longer holds for a person's optional costs and triggers. Debt 1 names 2c as the rebuild.
- `docs/java-move.md`: step M is four specs, and 2c rebuilds the archive.

## 5. Acceptance criteria

**The channel**

- **AC-1** A `json` request gets the decision number and exactly the saved line, and the same again when it is repeated. An answer sent with it is played, and the next question comes back with a higher number.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::asksAndAnswers
- **AC-2** A wrong number, a missing answer, two answers and each command that is not an answer are `rejected` with the words of section 3. The game gets nothing, and the open question comes with it.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::refusesWhatIsNoAnswer
- **AC-3** Without a question in time the answer is `{"waiting":true}`. After the end it is `over` with the result, quotes in it escaped.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::waitsAndEnds
- **AC-4** A text request after several `json` requests prints the same as it would without them.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::textIsNotUsedUp
- **AC-5** A game in a process of its own, against Forge's AI, is played to its end over the socket with `json` requests alone.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::playsAWholeGame

**Who is a person**

- **AC-6** `KEY`, `KEY 1`, `KEY 2` and `KEY 1 2` give the right seats. `KEY 3` and `KEY x` are refused.
  Check: src/test/java/com/dnabusleyllc/magictable/ViewChannelTest.java::thirdLineNamesThePeople
- **AC-7** A seat that is not a person's gets the same text, menu and views as before, with a kicker to pay and two triggers at once.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::othersAreAskedNothingNew
- **AC-8** The text that spec 030 wrote down for its set up boards has not changed.
  Check: src/test/java/com/dnabusleyllc/magictable/SeatViewTest.java::textIsAsBefore
- **AC-9** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

**Optional costs**

- **AC-10** With five lands a person has Burst Lightning twice, the plain one first, and only the other has a `text`. With one land it is there once. Each line, when picked, costs what it says, and the kicked one does 4 damage.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::kickerIsAChoice
- **AC-11** A card with two optional costs has four lines, and only those that can be paid.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::everySetThatCanBePaid
- **AC-12** A card with jump-start in the graveyard is offered with that cost and not without.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::onlyWithItsOptionalCost
- **AC-13** When an effect casts a spell with a kicker, `none` and the kicker are the choices, and each does what it says.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::anEffectCastsIt

**Order of triggers**

- **AC-14** Two different triggers at once are asked about, with their cards and texts, and go on the stack in the order of the answer, both ways round.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::triggersGoInThisOrder
- **AC-15** `#0;#0` is refused and the question comes again. Two triggers that read the same are not asked about.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::eachTriggerOnce

**The rest**

- **AC-16** In random games with people in both seats, the text written from each view equals the printed text.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::viewsSayWhatTheTextSays
- **AC-17** For a person too, two boards that differ only in the opponent's hand and in both libraries give the same JSON, at a priority question with a kicker and at an `order` question.
  Check: src/test/java/com/dnabusleyllc/magictable/PersonTest.java::hiddenCardsChangeNothing
- **AC-18** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-19** `runtime.zip` was not rebuilt here.
  Check: manual: `git diff --stat origin/main...HEAD -- runtime.zip` prints nothing.

## 6. Context files

- `specs/030-seat-view.md`: sections 3 and 4. What a view holds, what an answer is, and the list this spec starts on.
- `ClaudeController.java`: `Seat`, `ask`, `chooseSpellAbilityToPlay`, `chooseOptionalCosts`, `playSaFromPlayEffect` and `orderSimultaneousSa`.
- `Duel.java`: `main` reads stdin and answers the socket.
- `app/.../Engine.java`: `Guard` passes on three lines.
- Forge at the pinned commit: `GameActionUtil.getOptionalCostValues` and `addOptionalCosts`, `ComputerUtilAbility.getOriginalAndAltCostAbilities`, and `PlayerControllerAi.orderAndPlaySimultaneousSa`.
- `docs/java-move.md`: steps M and O, and "The browser seat".

## 7. Open questions

1. **Is the split in three right?** It decides what step O waits for: with this split, all three parts. Suggestion: yes, in the order 2a, 2b, 2c, with the rebuild in 2c.
2. **Does a person who plays in the terminal count too?** `play.py` calls that seat `me`. You said a person, and only a person, is asked. The new questions have the same text form as the old ones, so `play.py` can show them without other changes. Suggestion: yes. `play.py` says so from 2c on, together with the new archive, because the old one would take the number for a part of the key.
3. **Are optional costs lines on the menu, or a question after the spell is picked?** Lines show at once what can be paid, and a person cannot pick a set that then fails. A question would keep the menu shorter. Suggestion: lines. The page can still show them as one card with a choice.
4. **May every seat ask for its view, or only a person's?** The view holds more than the text, such as keywords and card text, though nothing the seat may not know. A Claude agent that found the request could use it. Suggestion: every seat, because pilots are to read the view in step N, and `PILOT.md` does not mention it.
5. **Should triggers that read the same be asked about?** Their order can matter in rare cases, when they come from two cards with the same name but different counters or targets. Asking each time would be tiring with several equal creatures. Suggestion: do not ask.
