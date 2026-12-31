---
id: "097-commanders-with-a-friend"
title: "Brawl and two-player Commander with a friend"
version: 1
status: draft
depends_on:
  - "062-play-with-a-commander-in-the-browser"
  - "064-invite-a-friend-the-page"
  - "074-card-pictures-for-a-friend"
  - "080-the-same-link-for-the-next-game"
  - "083-numbers-of-face-down-cards"
  - "085-small-things-from-the-friend-games"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pictures.java"
  - "viewer.html"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/CommanderTest.java"
  - "src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 097: Brawl and two-player Commander with a friend

## 1. Purpose

A person can play Brawl and two-player Commander against Forge's AI (spec 062), and a friend can play 60-card games (specs 063 and 064). The two do not go together: with a friend, the menu does not offer these formats and `/start` refuses them. This spec lets them. It serves "try decks and matchups" and playing with a friend in `INTENT.md`.

Most of it is there. The table seats two people in these formats, and a friend's answer already carries the command zone, the cost of each commander and the commander damage. Nobody has played or tested it so. So this spec is a small change and many checks.

**Size.** About 40 lines of code in three files. If it grows past 150, stop and follow rule 8.

## 2. Non-goals

- More than two players.
- A deck that the friend picks or brings. The owner picks both decks, as in the 60-card games.
- Models, Claude agents or a coach in these formats.
- Any change in the table (the five Java files), in prompts or in help. If a check shows a fault there, stop and follow rule 8.
- A friend's game started from the command line. `--friends` goes on refusing `--format` and decks.
- The extra cost of Liesa, Shroud of Dusk (backlog item 48).

## 3. Interfaces

No request, answer or file gets a new field, and there are no new public names.

**`POST /start`** with `"format": "brawl"` or `"commander"` takes these pilots, on an app that was started with `--friends`:

| Pilots | Result |
| --- | --- |
| `me` and `friend`, either way round | The game starts |
| `me` or `ai` in both seats | As today |
| `friend` and `ai`, or `friend` twice | `A friend can only play against you for now.`, as in Constructed |
| Any other pilot, such as a local model | `Only you, a friend and Forge's AI can play Brawl for now.`, or `Commander` |

Without `--friends`, `friend` is refused as today, with today's words: `Only you and Forge's AI can play Brawl for now.`

**`Pictures.prepare`** keeps its signature. The time that a friend's page waits for the pictures, `FOR_A_FRIEND`, is two minutes today. It becomes two minutes, or two seconds for each picture that is still to be fetched when `prepare` is called, whichever is longer.

## 4. Behavior

### The menu

- In Brawl and Commander the pilots are `Me`, `A friend` if the app has friends, and `Forge's AI`, in the order of Constructed.
- A change of format keeps `Me` and `A friend` where they are. The decks are those of the new format, as today.
- The link, `Copy link` and `New link` work as in Constructed. One link stays good when the next game has another format.
- `Play again` starts a game with the same format, decks and seats.

### What both players see

Each player sees, on their own page and from the first picture on:

- both commanders by name, in the command zone or wherever they are open to all, and what each costs to cast now
- the damage that each commander has dealt to each player
- 25 life in Brawl and 40 in Commander, as Forge gives them

Only the owner of a commander is asked where it goes when it leaves the battlefield. The other player sees where it went, as for every card. A commander that goes to a hand or a library is shown there no more than any other card.

**A face-down commander.** Spec 083 applies to both pages: no number gives it away, and the list of damage names it after it has dealt damage.

**The free mulligan.** In Brawl the first mulligan is free, as Forge has it. Each player's own question says how many cards go to the bottom.

### Pictures

A deck of 100 cards can have more than 60 different ones, and the app fetches one picture each second. With today's two minutes a friend would go without some pictures for the whole first game. With the longer time they get them all, later: until then their page shows names and text, as today. When a picture comes says nothing about a hand, as in spec 074: they come together, and the time depends only on how many are still missing.

### When something goes wrong

- A deck that does not fit its format is refused before the game, with today's words, and the link stays as it is.
- A friend who closes the page leaves the game waiting, as in Constructed.
- `Concede` and `Stop` are as in Constructed, and `ended` of spec 085 too. A loss by 21 commander damage or by poison has an empty `ended`.

## 5. Acceptance criteria

- **AC-1** `/start` starts a Brawl and a Commander game with `me` and `friend`, in both orders, and the friend's answer has the `format`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::aFriendPlaysAFormat
- **AC-2** Every other pair of pilots in the table of section 3 gets its answer, with and without `--friends`. Nothing starts, and no folder is made in `games/`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::whoMayPlayAFormat
- **AC-3** The menu offers `A friend` in Brawl and Commander only if the app has friends, and a change of format keeps the pilots.
  Check: tests/test_viewer.py::Seat.test_a_friend_in_a_format
- **AC-4** `Play again` sends the format, and the friend's link gives the seat of that game too.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theSameLinkInAnotherFormat
- **AC-5** The friend's answer has both players' command zone, commanders with their cost, and commander damage, and the same as the owner's. It has no name, text or number of a card in the owner's hand or library, also when a commander is there.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::aFriendSeesBothCommanders
- **AC-6** On the real engine, two people play whole games of Brawl and of Commander with random answers. No game ends with an error, and no view of a seat names a card that only the other player may see.
  Check: src/test/java/com/dnabusleyllc/magictable/RandomGamesTest.java::twoPeopleWithCommanders
- **AC-7** When a commander dies, is exiled, or would go to a hand or a library, only its owner is asked, in both seats, and also while the other player controls it.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::onlyTheOwnerIsAskedAboutTheirCommander
- **AC-8** 21 damage by one commander ends the game for the player who took it, with two people in the seats. The views of both say the damage before that.
  Check: src/test/java/com/dnabusleyllc/magictable/CommanderTest.java::commanderDamageEndsAGameOfTwoPeople
- **AC-9** With 150 pictures to fetch, a friend's page waits up to 300 seconds for them, and with 60 or fewer up to 120. All of them come together, and none before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::moreCardsMayTakeLonger
- **AC-10** With the lines about commanders for both players, no page is wider than its window and the board does not jump, at 1440x813, 1280x720, 390x844 and 375 wide, on the owner's page and on a friend's.
  Check: tests/test_layout.py::Layout.test_commanders_with_a_friend
- **AC-11** One game of Brawl with a friend on a second computer, with a commander cast twice and `Play again` after it.
  Check: manual: start the app with `--friends`, pick Brawl, `Me` and `A friend`, and play it on both computers

## 6. Context files

- `Launcher.java`: `start` and `mayPlay`. The order of the checks stays that of spec 062.
- `Pictures.java`: `prepare`, `settle`, `FOR_A_FRIEND`.
- `Table.java`: `seen`, `player`, `shownToFriend`. They carry the commanders already. Read them for AC-5, and do not change them.
- `Duel.java`: `commanders`, `watch`. `SeatView.java`: `commanders`, `commanderDamage`.
- `viewer.html`: `lists`, `coachChoice`, `begin`, `commanders`.
- Specs 062, 063, 074 and 083 for what stays hidden, and ADR 0008.

## 7. Open questions

1. **How long should a friend's page wait for the pictures of two large decks?** At one picture each second, two new 100-card decks take two to three minutes. Today's limit is two minutes, and what is missing then stays missing for that game. Suggestion: two minutes, or two seconds for each missing picture if that is longer. So up to about five minutes, and only the first time that the decks are played.
2. **Should this wait until a friend can pick their own deck?** So far the owner picks both, and with a commander the choice of a deck is more personal. Suggestion: no. The owner picks both for now, and picking from the friend's page becomes a spec of its own if you want it.
