---
id: "120-friends-at-a-table-for-four"
title: "Commander for four: the menu, and up to three friends"
version: 1
status: draft
depends_on:
  - "110-host-a-friend-from-windows"
  - "118-four-at-the-table"
  - "119-four-boards-on-one-page"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Invitation.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Games.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Coach.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 120: Commander for four: the menu, and up to three friends

## 1. Purpose

The last part: the owner starts a game of Commander for three or four, sends each friend a link of their own, and they play. The owner said on 2027-01-01 that the part with friends matters most. Seats without a friend are played by Forge's AI.

## 2. Non-goals

- Friends who play without the owner, or without Tailscale.
- Friends who pick their deck on their own page. They send the list to the owner, who pastes it, as today.
- Several games at the same time, names that players choose, and a chat.
- Coming back after one has conceded.

## 3. Interfaces

**`POST /start`** has a new field `players` for a game with more than two. Without it the request is the one of today.

    {"format": "commander", "players": [
      {"pilot": "me", "deck": "danitha"}, {"pilot": "friend", "deck": "krenko"},
      {"pilot": "friend", "deck": "talrand"}, {"pilot": "ai", "deck": "atraxa"}]}

**`GET /options`** has `links` in place of `link` while such a game waits or runs: `[{"seat": "Ben", "link": "https://...#seat=...", "here": true}]`. `here` says whether that friend's page has asked for the game within the last 10 seconds.

**`POST /remove`** with `{"game": ..., "seat": "Ben"}` lets the owner take a friend out of the game. That player concedes.

Both `POST` requests need the `X-Magic-Table` header, and neither is there on the friends' port.

## 4. Behavior

### The menu

- With the format Commander there is a choice `Players`: 2, 3 or 4. With 3 or 4 there is a row for each seat, with the pilot and the deck.
- Pilots are `Me`, `A friend` and `Forge's AI`. `A friend` is there only with `--friends` or the setting of spec 110.
- One seat at most is the owner's. With a friend in a seat one of the seats must be the owner's, as today.
- The same deck can be picked more than once. `Games` is 1 with a person in a seat. Four of Forge's AIs may play a set.

### The links

- Each friend has a link with a secret of its own, which is good for that one seat in this one game. It works as in spec 063 in all else.
- The owner's page lists them: `Ben`, the link, `Copy link`, and `is here` or `not here yet`. The list folds away as the one link does today (spec 071).
- The game begins at once, as today. Who comes later finds the game waiting for them.

### When somebody is gone

- If the game waits for a player for more than 20 seconds, everybody reads `Waiting for Ben`. If that friend's page does not ask any more: `Ben's page is not connected.`
- After 3 minutes the owner has the button `Go on without Ben`. It asks once, and then Ben is out as if he had conceded. Until then the friend can come back with the same link and goes on where they were.
- A friend who concedes, or who is out, can go on watching with the same link until the game is over. The page then shows them no hand.
- If the owner concedes, the game goes on for the others, and the owner can go on watching. Stop ends it for all, and asks first if two or more others are still in.

### Hidden information

- What each friend is sent is made from that friend's own sight, field by field, as in spec 063. One friend's link never gives anything of another's seat, whatever is asked.
- No friend is told the decks, the links, or whether another seat is a friend's, the owner's or Forge's AI. The page says `a player`.
- The owner is a player too: no hand of a friend reaches the owner's page while the game is on, also not after the owner is out.
- After the end friends see what they see today, and the owner the whole game.

### Saved games

- A game for three or four is in the list with all names, decks and the result, and can be replayed. The record counts wins for each name.
- There is no coach and no model in such a game. The menu says so, and the server refuses it.

### README

"Play with a friend" gets a part for three friends: each of them is shared with and gets a link of their own. It says that the owner's computer does the work for all four.

## 5. Acceptance criteria

- **AC-1** The new form of `/start` is taken with every allowed mix, and every wrong one is refused with a sentence. The form of today does the same as before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::LauncherTest.seatsForFour
- **AC-2** Three friends with three links each get their own seat. A link for another seat, of an old game, with a letter changed or without its end gets the same refusal.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::FriendTest.threeLinks
- **AC-3** In a whole game with four people everything that each of the four pages is sent is searched for the cards of the other three hands, the deck names, the other links and who plays which seat: nothing, before, during and after somebody is out.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::FriendTest.nothingOfTheOtherThree
- **AC-4** `/remove`, `/start`, `/stop` and `/options` are not there on the friends' port, whatever link is sent, and `/remove` needs the header.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::FriendTest.onlyTheOwnerRemoves
- **AC-5** A friend goes away and comes back, is taken out after 3 minutes and not before, concedes, and watches to the end. The game goes on each time.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::TableTest.goesOnWithoutOne
- **AC-6** The owner concedes and watches: no hand of anybody is sent to the page until the game is over.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::TableTest.theOwnerIsOut
- **AC-7** The menu, the list of links, `is here` and the words for waiting are right on the owner's page and on a friend's.
  Check: tests/test_viewer.py::Seat.test_a_menu_for_four
- **AC-8** A saved game for four is listed and replayed, and games for two are listed as before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::WebTest.listsAGameForFour
- **AC-9** Four browsers on this computer play a whole game through the real page.
  Check: manual: an agent plays all four seats, 1440x813 for two of them, 1024x700 and 390x844 for the others
- **AC-10** A game on four computers.
  Check: manual: the owner and three friends, through Tailscale

## 6. Context files

- `Table.java`: `Player`, `ada`, `ben`, `friend`, `Sitter`, `sights`, `shownToFriend`, `concede`. `Launcher.java`: `start`, `friendsSeat`, `record`.
- `specs/063-invite-a-friend-the-server.md`, `specs/064-invite-a-friend-the-page.md` and `docs/adr/0008-friends-through-tailscale-serve.md`. Its rules stay: the port decides what can be asked, and the link decides the seat.

About 430 lines of code. That is close to the limit of 450. If it gets there, stop: then "When somebody is gone" becomes a spec of its own.

## 7. Open questions

1. **What if a friend does not come back?** One missing player stops the game for three others. Suggestion: after 3 minutes the owner can go on without them, and they are out. Forge's AI taking over the seat would be kinder, but it would see the friend's hand and play their deck in a way they may not like.
