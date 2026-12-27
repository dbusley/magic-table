---
id: "041-games-with-a-commander"
title: "The game's process plays Brawl and two-player Commander"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "016-java-tests"
  - "030-seat-view"
  - "031-start-a-game-in-java"
  - "037-new-game-in-java"
  - "038-a-persons-seat"
produces:
  - "decks/brawl/torbran.txt"
  - "decks/commander/danitha.txt"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/main/java/com/dnabusleyllc/magictable/SeatView.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "viewer.html"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 041: The game's process plays Brawl and two-player Commander

## 1. Purpose

This is the first part of backlog item 14. A game can be Brawl or Commander between two players, and the page and the replay show the commanders. It serves "try decks and matchups" in `INTENT.md`, for the two formats that the table cannot play today.

    ./gradlew -q :app:run --args="--format=brawl --deck-a=torbran --deck-b=torbran"

A person comes first and models later. So this part makes the process, the saved data and the page ready, and Forge's AI plays both seats. Playing such a game in the browser seat is a later spec, and models come after that.

**When to build it.** After 037 and 038, and before part 2c of step M, so that `runtime.zip` is rebuilt once for all of them. It does not need part 2b.

**Size.** About 200 lines in five code files: 95 in `Duel`, 50 in `SeatView`, 30 in `Table`, 15 in `ViewerApp` and 12 in `viewer.html`. That is an estimate from a trial of the first two, so it is one spec. If it grows past 300, split off `Table`, `ViewerApp` and `viewer.html` as a second spec: the process and its tests stand on their own.

## 2. Non-goals

- Rebuilding `runtime.zip`. Part 2c does it. Approving this spec approves that, as `CLAUDE.md` asks.
- Any change to prompts, help, menus, the text a seat gets, `ClaudeController.java` or the patch.
- A model or a Claude agent in a seat of these formats. The process refuses them.
- `play.py`, `table.py`, `app.py`, `viewer.py` and the New game menu. They play Constructed only.
- The browser seat, and an advice text for a person about commanders.
- More than two players. The data has room for them, and nothing else does.
- Lists of banned cards and legal sets, sideboards, companions, Oathbreaker, Duel Commander, and the 60-card Standard Brawl.
- Showing emblems in Constructed.
- Pasting a deck in the browser. That is step Q.

## 3. Interfaces

### The deck file

    Commander
    1 Danitha Capashen, Paragon

    Deck
    1 Adanto Vanguard
    1 Sol Ring (C21) 263
    37 Plains

- `Commander` and `Deck` on a line of their own say where the cards below them go. Before the first of them, cards go into the deck. Two partners are two lines under `Commander`.
- A set in brackets at the end of a card's line, and the number after it, are ignored. Forge picks the printing, as today.
- From the line `About` to the next heading, everything is ignored.
- Everything else is refused, `Sideboard` and `Companion` included.

This is only for the two new formats. A Constructed deck is read as today.

Decks for a format are in a folder of their own: `decks/brawl/` and `decks/commander/`. So every list of `decks/*.txt` stays as it is: the menus, the random games and the deck library.

### Choosing the format

The third line on stdin, of spec 038, may name the format after the referee's key and before the numbers of the people:

    REFEREEKEY
    REFEREEKEY 1
    REFEREEKEY brawl
    REFEREEKEY commander 1 2

Without a format the game is Constructed, which is what every program sends today.

In the app, `--format=brawl` or `--format=commander` goes with `--deck-a` and `--deck-b`, which then name decks in that format's folder.

### `Duel.java`

    /** The format on the third line of stdin: Constructed, Brawl or Commander. */
    static GameType format(String line)

    /** A deck of this format, checked. Refused, with the reason for the person, if it does not fit. */
    static Deck load(String f, GameType type) throws Exception

    /** A game that must not start. The message is for the person. */
    static final class Refused extends Exception

`load(String f)` stays, for Constructed. `people(String line)` of spec 038 keeps its signature and skips the format. Anything else after the key is still an `IllegalArgumentException`, a format in capitals or in the wrong place included.

When a game is refused, the process writes one last line to stderr and ends with exit code 1, before it prints `ready`:

    Refused: danitha.txt does not fit Commander: must not contain more than 1 copies of the card Sol Ring

### `SeatView.java`

`Side` gets three fields at its end:

    List<Shown> command,
    List<Commander> commanders,
    List<Struck> commanderDamage

    /** cost: to cast it now from the command zone, or empty if it is not there. */
    record Commander(String name, int cast, String cost) {}

    /** Combat damage that this side has taken from one commander in this game. */
    record Struck(String by, String name, int damage) {}

    static List<Card> command(Player p)
    static List<Commander> commanders(Player p)
    static List<Struck> commanderDamage(Player p)

An example of a side, shortened:

    {"name":"You","life":36,
     "command":[{"id":1,"name":"Danitha Capashen, Paragon","zone":"Command","mine":true,...}],
     "commanders":[{"name":"Danitha Capashen, Paragon","cast":1,"cost":"{4}{W}"}],
     "commanderDamage":[{"by":"Them","name":"Torbran, Thane of Red Fell","damage":4}]}

Empty fields are left out, as in the rest of the view. So in a Constructed game every line is the same as before.

### `spectate` and the replay

In a Commander or Brawl game, and only there, each player has three more keys:

    "cz":  [{"i":100,"n":"Danitha Capashen, Paragon"}]
    "cmd": [{"n":"Danitha Capashen, Paragon","cast":1,"cost":"{4}{W}"}]
    "cd":  [{"by":"Ben","n":"Danitha Capashen, Paragon","d":10}]

`cz` is the command zone, written like the other zones. `cmd` is `commanders`, and `cd` is `commanderDamage`. All three are always there, empty or not. The cards in `cz` are in `cards` too.

`replay.json.gz` and `summary.json` get `"format": "brawl"` or `"commander"`. In a Constructed game the key is not there.

### `Table.java`

    /** The names of the decks for this format, sorted. "" is Constructed. */
    static List<String> decks(Path folder, String format)

    Table(Path folder, int number, String format, Player ada, Player ben, Duration limit)

The method and the constructor without a format stay, and mean Constructed.

### `viewer.html`

Between `// pure:start` and `// pure:end`:

    // What to say about a player's commanders: [{text, name}], or [] without any.
    function commanders(player)

## 4. Behavior

### What Forge does

We tell Forge the format, with `GameRules`, `addAppliedVariant` and `RegisteredPlayer.forVariants`. Forge does the rest, and nothing here calculates it again.

| | Brawl | Commander |
| --- | --- | --- |
| Deck | 99 cards and a commander | 99 cards and a commander, or 98 and two partners |
| Life | 25 | 40 |
| Commander | A legendary creature or planeswalker | What the rules of Commander allow |
| Extra cost | {2} for each time it was cast from the command zone | The same |
| 21 damage from one commander | Does not count | Loses the game |
| First mulligan | Free | Costs a card |

**Brawl has no commander damage** in Forge, so in Brawl the page and the data never show any. Forge's Brawl is the 100-card one. It has no 60-card Brawl.

### Which rules are checked

`DeckFormat.getDeckConformanceProblem` works with today's `runtime.zip`. Each of these was tried.

| Rule | Checked today |
| --- | --- |
| There is a commander, and it can be one in this format | yes |
| Two commanders are allowed as partners | yes |
| The number of cards | yes |
| One of each card, the commander included, except basic lands and cards that say otherwise, such as Rat Colony and Seven Dwarves | yes |
| Every card fits the commander's color identity | yes |
| Every card exists in Forge | yes |
| **Banned cards** | **no**: a Commander deck with Black Lotus is accepted |
| **Sets that are legal in Brawl** | **no**: a Brawl deck with Chalice of the Void is accepted |

The last two need `Commander.txt` and `Brawl.txt` from `forge-gui/res/formats/Casual`, and code that reads them. Neither file is in `runtime.zip`. The README says that banned cards are not checked.

### Refusing a game

- Our reader comes first: a line it does not understand, and a name that Forge does not know (`CardDb.contains`). Then comes Forge's check. The first problem is reported, for the first seat's deck before the second's.
- The message is `FILE does not fit Brawl: ` and the reason. Forge's own words are used, in one line, with `, ` between the cards it lists. When they are about the number of cards, ` besides the commander` follows.
- A deck that has a line `Commander`, in a Constructed game, is refused with `FILE has a commander. It needs the format brawl or commander.` Today it ends in an exception.
- A seat that is neither Forge's AI nor a person's is refused with `Only Forge's AI and people can play Brawl for now.` In Constructed nothing changes.
- The app shows `The table did not start: ` and the text after `Refused: `, and ends with exit code 1. Without such a line it shows the end of `err.txt`, as today. The game's folder stays, without a summary, as for any table that does not start.
- In the app, an unknown format gives `There is no format "x". There are: brawl, commander.`, and a deck that is not in the format's folder gives today's message with the decks that are. Neither starts anything.

### What the views and the replay say

- **The command zone** holds the commander and emblems. Forge also keeps helpers there, such as one called "Commander Effect". They are left out: only a card that is not `isImmutable()`, or that `isEmblem()`, is shown. The zone is public, so both sides are shown to both seats.
- **The cost** is what Forge would ask now, with the extra cost and everything else that changes it: `ComputerUtilMana.calculateManaCost` on a copy of the spell, as a test. With Sphere of Resistance in play and one cast before, Danitha costs {5}{W}. It is the cost of the front side. If Forge fails here, the cost is empty and the game goes on.
- **The cost is worked out only in the game's own thread**, because Forge changes the card for a moment while it does it. `spectate` runs in another thread. So `Duel` listens for `GameEventPlayerPriority`, keeps the costs of both players, and `spectate` reads what was kept. It listens only in the two new formats.
- **A commander that is not in the command zone has no cost**, and nothing says where it is. If it went to a hand or a library, or lies face down, its place may be hidden. For the same reason `commanders` and `commanderDamage` have no card ids.
- **Room for more opponents.** Everything belongs to the player it is about, and damage names whose commander dealt it. So a third player only adds an entry. `them` stays one side until backlog item 15.

### The page

Next to a player's hand, library and graveyard, the page says for each commander:

- `Commander: Danitha Capashen, Paragon, {4}{W} to cast` while it is in the command zone, and without the cost when it is not
- `10 commander damage from Danitha Capashen, Paragon (Ben)` for each entry in `cd`
- `Command zone: ` and the name, for anything else in `cz`, such as an emblem

Pointing at one shows the card's text, as for any card. A replay without these keys looks as it does today.

### Until part 2c

`runtime.zip` keeps the old `Duel`, which does not know formats. A format game with it does not start, because the old loader fails on the line `Commander`. Whoever wants to play one first runs `make java`. The README says so until 2c, which removes that sentence.

### The two decks

Both were made for this repository, from card names only. In the trial Forge accepted them, and the lists of banned cards and legal sets of the pinned commit have nothing against them. No card in them divides damage, because of backlog item 38.

`decks/brawl/torbran.txt`, commander Torbran, Thane of Red Fell, 38 Mountain and one each of:

> Fervent Champion; Monastery Swiftspear; Ghitu Lavarunner; Viashino Pyromancer; Goblin Chainwhirler; Runaway Steam-Kin; Rimrock Knight; Robber of the Rich; Bonecrusher Giant; Anax, Hardened in the Forge; Phoenix of Ash; Rekindling Phoenix; Legion Warboss; Goblin Instigator; Siege-Gang Commander; Krenko, Mob Boss; Krenko, Tin Street Kingpin; Glorybringer; Goldspan Dragon; Etali, Primal Storm; Drakuseth, Maw of Flames; Terror of the Peaks; Leyline Tyrant; Shivan Dragon; Shock; Lightning Strike; Wizard's Lightning; Light Up the Stage; Skewer the Critics; Slaying Fire; Scorching Dragonfire; Burst Lightning; Play with Fire; Fiery Emancipation; Embercleave; Mind Stone; Arcane Signet; Thermo-Alchemist; Kari Zev, Skyship Raider; Reckless Stormseeker; Bloodthirsty Adversary; Falkenrath Pit Fighter; Fanatical Firebrand; Heartfire Hero; Emberheart Challenger; Manifold Mouse; Screaming Nemesis; Hired Claw; Nova Hellkite; Zurgo Bellstriker; Lightning Bolt; Stoke the Flames; Roil Eruption; Castle Embereth; Bomat Courier; Dragon Fodder; Hordeling Outburst; Goblin Trashmaster; Volley Veteran; Skyship Stalker; Thunderbreak Regent

`decks/commander/danitha.txt`, commander Danitha Capashen, Paragon, 37 Plains and one each of:

> Adanto Vanguard; Student of Warfare; Kor Duelist; Puresteel Paladin; Stoneforge Mystic; Kor Skyfisher; Knight of the White Orchid; Mirran Crusader; Brimaz, King of Oreskos; Blade Splicer; Attended Knight; Benalish Marshal; Hero of Bladehold; Restoration Angel; Baneslayer Angel; Sun Titan; Serra Angel; Angel of Sanctions; Lyra Dawnbringer; Danitha, Benalia's Hope; Heavenly Blademaster; Kemba, Kha Regent; Sram, Senior Edificer; Kor Spiritdancer; Valorous Stance; Swords to Plowshares; Path to Exile; Condemn; Oblivion Ring; Banishing Light; Journey to Nowhere; Wrath of God; Loxodon Warhammer; Sword of Vengeance; Vulshok Morningstar; Bonesplitter; Swiftfoot Boots; Lightning Greaves; Fireshrieker; Trailblazer's Boots; Darksteel Plate; Shadowspear; Ethereal Armor; All That Glitters; Spectra Ward; Angelic Destiny; On Serra's Wings; Daybreak Coronet; Unquestioned Authority; Angelic Gift; Sol Ring; Arcane Signet; Mind Stone; Marble Diamond; Commander's Sphere; Glorious Anthem; Honor of the Pure; Mentor of the Meek; Mesa Enchantress; Reliquary Tower; Myriad Landscape; Windbrisk Heights

### Tried on 2026-12-27

With throwaway code on the Java of `main`, Java 21 and macOS. The app, the page, the new keys of `spectate` and the third line on stdin were not tried.

**How long a game takes**, between two of Forge's AIs, both with the same deck. The computer was busy with other work, and the AI thinks against a clock, so take these as rough. Starting the process adds a few seconds.

| | Games | Seconds | Turns |
| --- | --- | --- | --- |
| Brawl, Torbran | 8 | 11 to 33 | 9 to 17 |
| Commander, Danitha | 5 | 24 to 69 | 13 to 27 |
| Constructed, red, to compare | 3 | 14 to 32 | 9 to 11 |

Five of the Brawl games were played with Inferno Titan in the place of Etali, Primal Storm. All 16 games ended with a winner. So the limit of 30 minutes stays.

- **It works as described.** Life began at 25 and 40, and the cost went from {2}{W} to {4}{W} and {6}{W}. Four of the five Commander games were lost to commander damage, with 9 to 13 life left. Working out the costs took at most 0.3 seconds in a whole game.
- **Random answers.** Six games with the final decks and both seats played at random took 2 to 12 seconds. In all six, the text written from each view was the text that was printed.

### Found on the way, not fixed here

- **For the browser seat:** the line on the menu for casting a commander, and `cost` of that choice, give the printed cost and not the one with the extra cost. The question whether the commander goes back to the command zone is asked already.
- **Backlog item 38 is real.** A seat that answers at random crashed a game, because nothing sets the shares of divided damage (`getDividedValue` is null). The item says "Not reproduced".
- **A misspelled card in a Constructed deck is accepted.** Forge makes an empty card of that name. This becomes a backlog item.

### Other files

- `README.md`: the formats under "Decks" and in the section on the Java app, what is not checked, and `make java` until 2c.
- `CLAUDE.md`: the command with `--format`.
- `docs/ARCHITECTURE.md`: the third line on stdin, the deck folders, the new keys, and the rows of `Duel`, `SeatView` and `Table`.
- `docs/java-move.md`: part 2c rebuilds the archive for this spec too, and step O names the second part of item 14.
- `specs/README.md`: items 14 and 38, and a new item for the misspelled card.

## 5. Acceptance criteria

**Constructed stays as it is**

- **AC-1** The saved prompts match, and no file in `tests/prompts/` is changed.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-2** In a Constructed game, `spectate` has none of the new keys, and a view has none of the new fields, also with an emblem in the command zone.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::constructedHasNothingNew
- **AC-3** The published patch holds the same controller as the source.
  Check: tests/test_safety.py::Sources.test_patch_holds_the_same_controller
- **AC-4** Without `--format`, the app sends the same three lines as before, and `replay.json.gz` and `summary.json` have no `format`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::constructedIsAsBefore

**Choosing and refusing**

- **AC-5** Every third line in section 3 gives its format and its people. `KEY Brawl`, `KEY 1 brawl`, `KEY brawl commander` and `KEY modern` are refused.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::thirdLineNamesTheFormat
- **AC-6** Both decks in the repository are accepted, each in its own format. So is a deck with an `About` part, sets and numbers. Without its commander, each has 99 cards.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::goodDecks
- **AC-7** Each of these is refused with its reason: no commander, a commander that cannot be one, two that are not partners, 98 and 100 cards, two copies, the commander again in the deck, a card of another color, an unknown name, a `Sideboard`, and a line without a number. Partners with 98 cards, 40 Rat Colony, and a planeswalker as commander in Brawl are accepted. In Commander that planeswalker is refused.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::badDecks
- **AC-8** A process that is given a bad deck, a commander deck without a format, or a seat with a key that is no person's in Brawl, ends with exit code 1. It never prints `ready`, and its last line on stderr starts with `Refused: `.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::refusedBeforeTheGame
- **AC-9** The app shows only the reason of a refused game. It refuses an unknown format and a deck of another folder without making a folder in `games/`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::refusedGameSaysWhy

**What is shown**

- **AC-10** On a set up board, the view shows both command zones, without Forge's helpers. The cost of a commander is {2}{W}, then {4}{W} after one cast, and {5}{W} with Sphere of Resistance. In play it has no cost. `spectate` says the same after the next priority.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::costToCastNow
- **AC-11** In Commander, combat damage from a commander is listed with its owner, for the side that took it. Other damage is not. In Brawl nothing is listed.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::commanderDamage
- **AC-12** Two boards that differ only in whether the opponent's commander is in their hand or in their library, with hands and libraries of the same size, give the same view.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::hiddenCommanderStaysHidden
- **AC-13** A game with people in both seats who answer at random ends, in each format. The text written from each view equals the printed text, and every frame of `spectate` has the new keys.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::gamesWithACommander
- **AC-14** `commanders` gives the sentences of section 4 for a commander in the command zone, one in play, two partners, damage from one commander, and an emblem. It gives `[]` for a player of an old replay.
  Check: tests/test_viewer.py::Page.test_commanders
- **AC-15** A format game of the app saves `format`, and its frames keep `cz`, `cmd` and `cd`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::formatIsSaved

**By hand**

- **AC-16** Two of Forge's AIs play a full game in each format.
  Check: manual: run `make java`, then the command of section 1, and the same with `--format=commander` and `danitha` twice. Each ends with a winner. The page begins at 25 and 40 life and shows both commanders with their costs. In the Commander game the damage appears when a commander hits. Write both times in the pull request.
- **AC-17** Old replays look as before.
  Check: manual: open a game from before this spec in the app and with `python3 viewer.py`. Nothing about commanders is shown. Open one of the new games with `python3 viewer.py` too: it shows the commanders.
- **AC-18** `runtime.zip` was not rebuilt here.
  Check: manual: `git diff --stat origin/main...HEAD -- runtime.zip` prints nothing.
- **AC-19** The gate keeps to its limit.
  Check: manual: run `make verify` three times with nothing else running. The last line of the second and third says at most 30 s.

## 6. Context files

- `Duel.java`: `load`, `main`, `js`, `zone` and `spectate`. `SeatView.java`: `Side`, `side` and `cards`.
- `specs/038-a-persons-seat.md`: the third line on stdin, and what part 2c is.
- `specs/030-seat-view.md`: what a view may hold, and that empty fields are left out.
- `Table.java`: `line`, `ready`, `begin` and `save`. `Engine$Guard` passes on three lines, which is why the format is on the third.
- `viewer.html`: `side`, and `tests/test_viewer.py`: `Page`, which runs the pure functions with Node.
- Forge at the pinned commit: `DeckFormat`, `RegisteredPlayer.forVariants`, `CostAdjustment.adjust`, and in `Player` `getCommanders`, `getCommanderCast`, `getCommanderDamage` and `createCommanderEffect`. `Game.getCardState` gives the card as it is now, because `getCommanders` may hold an old copy.

## 7. Open questions

1. **Where do the decks go?** In `decks/` itself they would appear in every menu for Constructed and be dealt in the random games, and fail there. Suggestion: `decks/brawl/` and `decks/commander/`.
2. **Should banned cards be checked now?** It needs two more files in `runtime.zip`, which is rebuilt in 2c anyway, and about 30 lines. But the lists get old between rebuilds, and step Q needs them for every format. Suggestion: no, leave it to step Q, and say in the README that it is not checked.
3. **How much of Arena's export is read?** You asked for the commander the way Arena names it. With the sets, the numbers and the `About` part, a whole export can be saved as a file. The form is from memory and was not checked against Arena. Suggestion: read those, and refuse `Sideboard` and `Companion`, which cannot be played here.
4. **Which programs offer the formats?** Suggestion: only the app's command line. `play.py` will be removed, and the New game menu gets the choice with the browser seat.
5. **May a person already have a seat?** Nothing offers it yet, but the process has to tell people from models. Suggestion: yes, the process accepts a person's seat and refuses every other one, and the random games test it.
6. **Are emblems shown?** They are in the command zone too, but no Constructed game shows them today. Suggestion: show them in the two new formats, and leave Constructed as it is.
