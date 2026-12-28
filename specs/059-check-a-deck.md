---
id: "059-check-a-deck"
title: "Read a deck in Arena's format, and check it against a format's rules"
version: 1
status: draft
depends_on:
  - "041-games-with-a-commander"
  - "055-small-fixes-and-a-double-click"
produces:
  - "src/main/java/com/dnabusleyllc/magictable/DeckCheck.java"
  - "src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java"
touches:
  - "src/main/java/com/dnabusleyllc/magictable/Duel.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/DuelTest.java"
  - "tools/build_runtime.py"
  - "tests/test_safety.py"
  - "runtime.zip"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 059: Read a deck in Arena's format, and check it against a format's rules

## 1. Purpose

This is the first of three parts of step Q in `docs/java-move.md`, the deck builder (backlog item 21). It adds a small Java program that reads a deck as Arena exports it and says everything that is wrong with it. The table then reads Constructed decks in the same way.

Useful by itself: a deck pasted from Arena into a file in `decks/` plays, also with `play.py`. Today it ends in a Java error. It serves "try decks and matchups" in `INTENT.md`.

- **059**, this one: the program, in Forge's world. It rebuilds `runtime.zip`.
- **060**: the app's side. It saves decks and starts games with them.
- **061**: the page.

**When to build it.** After 043, 055, 056 and 058. Spec 058 rebuilds `runtime.zip` too, so this one starts from a `main` that has it. 058 is not in `depends_on`, because it is not on `main` yet.

## 2. Non-goals

- Anything in `app/`, `viewer.html` or a Python program that plays.
- Refusing a game because of banned cards or legal sets. The table checks what it checks today. Spec 060 checks a player's own decks before a game.
- Playing with a sideboard or a companion.
- Alchemy and Timeless. Forge has only old, dated lists for them.
- The 60-card Standard Brawl.
- Fetching newer lists. They are as old as the card data, and change with Forge's commit.
- Card search, and suggesting the right name for a misspelled one.

## 3. Interfaces

### The text of a deck

    About
    Name Burn

    Commander
    1 Danitha Capashen, Paragon (DOM) 12

    Companion
    1 Lurrus of the Dream-Den (IKO) 226

    Deck
    4 Lightning Strike (DMU) 137
    20 Mountain

    Sideboard
    2 Shock

| Line | Meaning |
| --- | --- |
| `About`, `Commander`, `Companion`, `Deck`, `Sideboard` | A heading, exactly so, on a line of its own |
| `4 NAME`, `4x NAME`, each with or without `(SET)` and then a number | A card of the section it is in. Before the first heading that is `Deck`. |
| Below `About` | Ignored until the next heading, except `Name ...`, which names the deck |
| Empty | Ignored |
| Anything else | A problem: `is not understood: ` and the line |

`Commander` is a problem in Constructed formats. `Sideboard` and `Companion` are problems in Brawl and Commander, as today.

### `DeckCheck.java`

    /** The text of a deck: reading it, and checking it against a format. */
    public final class DeckCheck {
      /** `line` counts from 1. It is 0 for a problem of the whole deck. */
      record Problem(int line, String text) {}

      /** `section` is a heading. `name` and `printing` are as written, `printing` maybe "". `card` is Forge's name. */
      record Entry(int line, String section, int count, String name, String printing, String card) {}

      /** `name` is the one below About, or "". */
      record Read(String name, List<Entry> entries, List<Problem> problems) {
        /** The deck in Arena's format, tidied up. */
        String text()
        /** The deck for Forge, without its companion. */
        Deck deck(String called)
      }

      static Read read(String text, GameType type)

      /** Forge's name for a card as Arena or a person writes it, or null if there is none. */
      static String card(String name)

      /** What is wrong with a deck that was read without problems. `format` is one of FORMATS. */
      static List<Problem> check(Read read, String format)

      static final List<String> FORMATS =
          List.of("standard", "pioneer", "modern", "historic", "any", "brawl", "commander");

      public static void main(String[] args)
    }

### The program

It is started like the table, with `-Dres` and `-Dempty`, and with the class `com.dnabusleyllc.magictable.DeckCheck`. It uses no port and writes no file.

On stdin, in UTF-8, comes one block for each deck: a line with the format and the number of lines, then those lines.

    standard 3
    Deck
    4 Lightnig Strike
    56 Mountain

On stdout it writes one line of JSON for each deck, in the same order, and nothing else. When stdin ends, it ends with exit code 0. A first line that it cannot read ends it with exit code 1.

    {"usable":false,"name":"","text":"","deck":56,"sideboard":0,"commander":0,"problems":[{"line":2,"text":"there is no card \"Lightnig Strike\""}]}

- `usable`: every line was understood and Forge knows every card.
- `text`: the tidy text, or empty if the deck is not usable.
- `deck`, `sideboard`, `commander`: how many cards were read there.
- `problems`: empty means that the deck fits the format.

### `Duel.java`

    /** Loads Forge's card data. For main and for DeckCheck. */
    static void cards()

Both `load` keep their signatures and use `DeckCheck.read`.

### `runtime.zip`

`FILES` in `tools/build_runtime.py` gets `formats/Sanctioned/Standard.txt`, `Pioneer.txt`, `Modern.txt` and `Historic.txt` from the same folder, and `formats/Casual/Brawl.txt` and `Commander.txt`. `OURS` gets `DeckCheck.java`.

## 4. Behavior

### Finding a card

`card` tries these in order and takes the first name that `CardDb.contains`:

1. the name as written
2. with ` /// ` in the place of ` // `, or the other way round
3. the part before the first ` // ` or ` /// `

The third is needed because Forge knows `Fire // Ice`, but `Bonecrusher Giant` only without `// Stomp`. **Tried on 2026-12-28 with today's card data:** upper and lower case and accents do not matter, and one half of a split card is enough. `Lightning Strike+` and `Sol Ring|C21` are not known, which stays so.

### The tidy text

- The sections in the order Commander, Companion, Deck, Sideboard, with an empty line between them, and without empty ones. `Deck` always has its heading.
- One line for each line of a card, in the order given, as `COUNT NAME PRINTING`. The name, the set and the number stay as they were written, so that Arena gets back what it gave. Two lines of the same card stay two.
- `About` is left out. The name is in `name`.

Reading the tidy text gives the same cards in the same sections, and the same tidy text.

### Checking

Reading reports every line with a problem, not only the first. If there is one, the deck is not usable and is not checked further, and `line` counts in the text that was sent. Otherwise `line` counts in the tidy text. The checks are:

1. **Forge's deck rules**: `getDeckConformanceProblem` of `DeckFormat.Constructed`, `Brawl` or `Commander`. For Constructed that is at least 60 cards, at most 15 in the sideboard, and at most 4 of a card in both together. Forge reports only the first problem. It has `line` 0, and is put in one line as `Duel.load` does today.
2. **Legal cards**, for every format but `any`: each line whose card does not pass `getFilterRules()` of the format's `GameFormat`. The text is `NAME is banned in Standard` if the list bans it, and otherwise `NAME is not legal in Standard`. This covers the commander and the sideboard, but not the companion.

`GameFormat.Reader` reads the lists from `res/formats`. If one is missing, the program ends with exit code 1.

What Forge prints while it loads would mix with the answers. So `main` keeps stdout for itself first, and points `System.out` at stderr.

### The table

- A Constructed deck may have everything in the table of section 3 but `Commander`. The refusal for that stays word for word: `FILE has a commander. It needs the format brawl or commander.`
- **The sideboard and the companion are read and left out of the game.** A card that looks for one outside the game finds nothing, as today.
- The first problem of reading is the refusal. In Constructed it is `FILE: ` and the text, so that of spec 055 stays: `my.txt: there is no card "Lightnig Strike"`. A line is `FILE: line 3 is not understood: Lands`. For Brawl and Commander every message stays as it is.
- The size of a Constructed deck, copies and legal cards are still not checked here.
- Every deck in `decks/` loads as the same cards as before.

### Tried on 2026-12-28

With throwaway code on today's `runtime.zip`, the lists of the pinned commit, Java 21 and a Mac:

- **The whole check takes about 2.6 seconds**, nearly all of it to load the cards. The rules themselves take less than a millisecond. Memory was 155 MB, and a limit of 512 MB was enough. So a program for each check is fine, and nothing has to stay open.
- The six lists take about 30 KB. No set in them was unknown to the card data.
- All seven decks in `decks/` fit Standard. Both decks with a commander fit their format, with the lists too.
- Screaming Nemesis is banned in Standard and Chalice of the Void in Brawl. Black Lotus is banned in Commander.

**A known gap.** Arena has changed some cards, and writes them as `A-` and the name. Forge puts some of these in no set. `A-Omnath, Locus of Creation` is reported as not legal in Historic for that reason, and is accepted in Commander.

**Not checked against Arena:** the form of the text. The four headings with cards and their order are from a description by others, `About` is from memory, and how Arena writes cards with two names is not known. That is why `card` takes several ways. AC-13 checks it.

### Other files

- `README.md`, "Decks": the format, that sideboards are read and not played, and what a game checks and does not.
- `CLAUDE.md`: the table is five Java files, `DeckCheck.java` too. `make java` recompiles five.
- `docs/ARCHITECTURE.md`: a row for `DeckCheck.java`, its stdin and stdout, and the lists in `res/formats`.
- `docs/java-move.md`: step Q is three specs, and the lists are in `runtime.zip`.
- `specs/README.md`: item 21.

About 230 lines of code in three files: 190 in `DeckCheck.java`, 30 in `Duel.java` and 8 in `tools/build_runtime.py`. That is an estimate. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

**Reading**

- **AC-1** The example of section 3 without `Commander` is read as a Constructed deck, with its name, and each card in its section. `4x`, a set without a number, spaces around a line, Windows line ends and a byte order mark are accepted.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::readsArenasFormat
- **AC-2** Every line that is not understood and every unknown card is reported with its line, not only the first. `Commander` is a problem in Constructed, `Sideboard` and `Companion` are in Brawl and Commander.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::reportsEveryLine
- **AC-3** `Fire // Ice`, `Fire /// Ice`, `Fire`, `Bonecrusher Giant // Stomp`, `lightning strike` and `Seance` are found. `Lightnig Strike`, `Lightning Strike+` and `Sol Ring|C21` are not.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::findsNames
- **AC-4** The tidy text has the order of section 4 and keeps names, sets and numbers. Read again, it gives the same cards in the same sections and the same text, for the example and for every deck in the repository.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::tidyTextIsTheSameDeck

**Checking**

- **AC-5** Constructed: 59 cards, 16 in the sideboard, and a fifth copy in the sideboard are each a problem of the whole deck. 20 Relentless Rats are none.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::deckRules
- **AC-6** In Standard, a deck with Screaming Nemesis and Lightning Bolt gives one problem for each, `is banned in` and `is not legal in`, at its line of the tidy text. In `any` it gives none. A banned card in the sideboard is reported too.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::legalCards
- **AC-7** A Brawl deck with Chalice of the Void and a Commander deck with Black Lotus are reported. Both decks with a commander in the repository have no problem.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::formatsWithACommander
- **AC-8** The program answers two decks with two lines on stdout and nothing else, also with quotes, backslashes and accents in the text. It ends with 0 when stdin ends, and with 1 after a first line such as `modern x` or `vintage 1`.
  Check: src/test/java/com/dnabusleyllc/magictable/DeckCheckTest.java::theProgram

**The table**

- **AC-9** A Constructed deck with `About`, `Deck`, `Companion`, `Sideboard` and sets loads, with only the cards of `Deck`. A line that is not understood is refused with the text of section 4.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::arenaDeckLoads
- **AC-10** Every deck in `decks/*.txt` has the same cards as its lines say.
  Check: src/test/java/com/dnabusleyllc/magictable/DuelTest.java::everyDeckLoads
- **AC-11** Every refusal of Brawl and Commander keeps its words.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::badDecks

**The archive**

- **AC-12** `runtime.zip` has `DeckCheck.class` and the six lists.
  Check: tests/test_safety.py::Unpacking.test_shipped_formats

**By hand**

- **AC-13** It reads what Arena really writes.
  Check: manual: in Arena, export a deck with a sideboard, one with a companion, a Brawl deck, and one with a split card, an adventure and a card with two faces. Paste each into a file and run the program on it. Every card is found. Copy the tidy text and import it in Arena: it is the same deck. Write down how Arena names each of the three cards.
- **AC-14** The rebuilt archive plays.
  Check: manual: run `make runtime`, then `make smoke`, and read that it names a winner. Compare the size of `runtime.zip` before and after.

## 6. Context files

- `Duel.java`: `main`, both `load`, `CARD`, `text`, `Refused` and `q`, which writes a JSON string.
- `CommanderTest.java`: `goodDecks` and `badDecks`, for the exact words.
- `specs/041-games-with-a-commander.md`, "Which rules are checked", and `specs/055-small-fixes-and-a-double-click.md`, part C.
- `tools/build_runtime.py`: `FILES` and `OURS`.
- Forge at the pinned commit: `DeckFormat.getDeckConformanceProblem`, `GameFormat.getFilterRules` and `GameFormat.Reader`.

## 7. Open questions

1. **Is `runtime.zip` rebuilt for this alone?** It adds about 30 MB to git's history. `docs/java-move.md` leaves this to the spec for Q. 058 also rebuilds, but it is finished as a draft and is about something else. Suggestion: yes, rebuild once here. 060 and 061 need no rebuild.
2. **Which formats?** Forge also has Legacy, Vintage, Pauper and others, and each is one more file. Suggestion: Standard, Pioneer, Modern, Historic, Brawl, Commander, and "Any cards", which checks only the size and the number of copies.
3. **What happens to a sideboard?** Games are single games, so there is no sideboarding. If Forge got the sideboard, cards that fetch from outside the game would work, but Forge could also ask about a companion, which no seat knows how to answer. Suggestion: keep it in the deck's text and check it, but leave it out of the game.
4. **What about lists without headings, where an empty line stands before the sideboard?** Some websites write them so. Guessing could split a deck that only has an empty line in it. Suggestion: do not guess. All cards go into the deck, and the counts show 75 cards, so it is easy to see and to fix.
