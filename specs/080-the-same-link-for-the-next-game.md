---
id: "080-the-same-link-for-the-next-game"
title: "Play again with a friend on the same link"
version: 1
status: draft
depends_on:
  - "063-invite-a-friend-the-server"
  - "064-invite-a-friend-the-page"
  - "071-results-and-room-on-the-page"
  - "074-card-pictures-for-a-friend"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Invitation.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/InvitationTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 080: Play again with a friend on the same link

## 1. Purpose

Every game with a friend has a link of its own, and it stops working 30 seconds after the game. On 2026-12-29 a friend tried the old link for the second game, saw `This link does not work.`, and could not join. With this spec one link is good for all games of an evening, and the friend's open page goes on to the next game by itself. It serves "you can start a game from the browser in under a minute" in `INTENT.md`.

## 2. Non-goals

- A link that works after the app was closed and started again. The secret stays in memory only.
- A friend who starts a game, asks for one, or picks a deck.
- Showing whether a friend is there, a chat, and time limits.
- A score over several games, sideboards, and a best of three.
- `Play again` for a game against an AI.
- Two friends, or more than one link that works at a time.
- Telling a friend anything about games that they do not play in.

## 3. Interfaces

**`Invitation`** no longer ends by a clock. `over()` and the parameter `nanos` go.

    /** The link to the friend's seat. It works until close(). The secret is kept in memory only. */
    final class Invitation {
      Invitation(String address)
      String link()
      boolean opens(String secret)
      void close()
      public String toString()
    }

**`Launcher`**

    /** Makes a new link, and the old one stops working. Returns the reason why not, or "". */
    String newLink()
    /** `game` is the id that the friend's page was told. */
    String answerFriend(String secret, String game, int decision, String answer)
    String concedeFriend(String secret, String game)

**The owner's port** gets one route: `POST /link` with `{}`. The answer is `{"error": ""}` or the reason. Without `--friends` it is a 404. On the friends' port it does not exist.

**The friends' port**

| Request | What is new |
| --- | --- |
| `GET /game` | `id` is `friend-1` in the first game with a friend since the app was started, `friend-2` in the second, and so on. It was `friend`. |
| `POST /answer` | Needs `"game": "friend-2"` too |
| `POST /concede` | Needs `{"game": "friend-2"}` |

**`viewer.html`**

| Element | What it is |
| --- | --- |
| `#newlink` | On the owner's page, in the row `#invite`: the button `New link` |
| `#rematch` | On the owner's page, under the result: the button `Play again` |
| `#later` | On the friend's page, under the result: a line of text, `role="status"` |

## 4. Behavior

### How long the link works

This replaces "The link" and "When it ends" of spec 063, as far as they say something else.

| What happens | The link |
| --- | --- |
| The first game with a friend is started | Made then, as today |
| The game is over, stopped, void, or does not start | Goes on working |
| Another game with a friend is started | The same link, for the friend's seat in that game, also if the seats were changed |
| A game without a friend is started | Goes on working. It shows the friend nothing of that game. |
| `New link` | The old one stops at once |
| The app is closed | Gone |

- A game that is over can only be read, as today: `/answer` and `/concede` get `You have no seat in a game that is on.`
- Everything else about the link stays: 32 random bytes, compared in the same time, never written, the same answer for a wrong, an old and a missing one, and at most one that works.
- `POST /link` while a game with a friend is on gets `Stop the game with your friend first.` If there is no link yet, it gets `Start a game with a friend first.`

### What a friend gets between two games

- **Until the next game with a friend has begun, the friend gets the answer of the last one**, with `live` false and the result: their own view, without the owner's hand. "Begun" means that the table has its first picture. That holds also while the next table is getting ready, when it does not start, and while the owner plays without the friend.
- Before the very first game has begun the answer is as today, with an empty `id`.
- So a friend cannot tell from any answer whether the owner plays another game, with whom, or that one is about to start.
- **Pictures only during a game with a friend.** When none is on, the answer has no `pictures`, and `/picture/KEY` on the friends' port is a 404. Otherwise the cards of the last game that get a picture would tell which of them are in the decks of the next one. A page that is open keeps the pictures that it has.
- `Launcher.friendGame()` of spec 074 is about the game that is on, not about the link. In a game without a friend the owner's pictures come as they do without `--friends`.

### An answer for the wrong game

The numbers of the questions start again in every game. So an answer or a concession counts only if `game` is the id of the game that is on. With another one, or without one, it is `You have no seat in a game that is on.`, and nothing happens in the game. A dialog that asks `Give up this game?` closes when another game begins.

### The friend's page

- When the game is over it shows the result and the last board as today, and `#later` says: `Keep this page open. If your friend starts another game, it begins here.`
- It goes on asking, every 2 seconds.
- When `id` changes, the page starts from nothing: board, log, question, marks and result go, and the new game shows. It learns its seat again from `seat.name`.
- If the server does not answer after a game is over, the result stays, and `#later` says `The table does not answer. Trying again.` It has no other error, because the owner may just have closed the app.
- If it answers 403 then, the result stays, `#later` says `This link does not work any more. Ask your friend for a new one.`, and the page stops asking. During a game and before the first one a 403 empties the page, as today.
- A reload between two games shows the last result again, without pictures.

### The owner's page

- The row says: `Send this link to your friend. It works until you close the app or make a new one.`
- The row opens by itself only for a link that was not shown before. In the second game with the same link it stays behind the button `Friend's link`, also in a narrow window, and that button is there while the server gives a link.
- `New link` is in the row, and is hidden while a game with a friend is on. It asks first: `Make a new link? The old one stops working.` Then the row shows the new link.
- **`Play again`** shows when a game with a friend is over or was stopped and nothing is running. It starts the same game again: the same seats, decks and format, through `/start` with what this page sent the last time. If the server refuses, its message shows where the result is. After a reload the page does not know what it sent, so the button is not there, and `New game` is the way.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| The friend's page was closed and is opened again in the second game | The second game shows |
| Two browsers have the link | Both go on to the next game, and the first answer counts, as today |
| Somebody else got the link | They can play the friend's seat until the owner presses Stop and `New link`. That is longer than today. |
| A page of an older version sends no `game` | `You have no seat in a game that is on.` A reload repairs it. |

### Tests of older specs

`InvitationTest.endsWithTheGame` and `LauncherTest.aLinkForEachGame` of spec 063, and `Seat.test_the_link_to_copy` and `Seat.test_a_friend_sees_the_result` of spec 064, check what this spec changes. They keep their names, because the older specs name them, and check the new rules.

### Other files

- `README.md`, "Play with a friend": the paragraph **The link**, with what to do if it got into the wrong hands.
- `docs/ARCHITECTURE.md`: the rows of `Invitation` and `Launcher`, both tables of routes, and "Two people" under "Trust boundaries".
- `specs/README.md`: the backlog item.

## 5. Acceptance criteria

- **AC-1** A link works before, during and after a game, after Stop, after a table that does not start, and in the next game, with the friend in either seat. `close` ends it. The secret is in no file and no output.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/InvitationTest.java::oneLinkForAllGames
- **AC-2** `POST /link` gives a new link and ends the old one, whose answer is the same as for a wrong one. It is refused during a game with a friend and before the first one, and is not found on the friends' port and without the setting.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/InvitationTest.java::aNewLinkEndsTheOldOne
- **AC-3** Between two games a friend gets the last game's answer. It is the same, byte for byte, whether the owner does nothing, plays an AI, or has just started a table that is not ready.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::nothingAboutOtherGames
- **AC-4** After a game the friend's answer has no owner's hand and no deck name, also hours later and after other games.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theHandStaysHiddenAfterwards
- **AC-5** An answer and a concession with the id of an old game, with none and with a wrong one change nothing in the game that is on.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::anOldAnswerDoesNotCount
- **AC-6** When no game with a friend is on, the friend's answer has no `pictures` and every `/picture/KEY` on that port is a 404. In a game against an AI the owner's pictures of cards in neither deck are fetched, also while a link works.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::picturesOnlyDuringAGame
- **AC-7** The friend's page goes on to the second game by itself, in the other seat too, with nothing left of the first, and an open dialog closes.
  Check: tests/test_viewer.py::Seat.test_a_friends_page_goes_on_to_the_next_game
- **AC-8** After a result, a lost server and a 403 leave the result where it is, with the sentences above. During a game a 403 still empties the page.
  Check: tests/test_viewer.py::Seat.test_the_result_stays_when_the_link_ends
- **AC-9** The owner's page shows the row for a new link only, asks before `New link`, and hides that button during a game with a friend.
  Check: tests/test_viewer.py::Seat.test_the_row_of_the_link
- **AC-10** `Play again` sends the same body as before, shows only after a game with a friend, and shows the server's message if it is refused.
  Check: tests/test_viewer.py::Seat.test_play_again
- **AC-11** It works on two computers.
  Check: manual: play a short game with a friend, press `Play again` while their page is open, and play on. Then let them close the page and open the same link.

## 6. Context files

- `Launcher.java`: `start`, `stop`, `play`, `shownToFriend`, `friendGame` and what follows from `invitation != null`, which means "a game with a friend is on" today.
- `Table.java`: `friendsAnswer`, `shownToFriend`, `answerFriend`, `concedeFriend`.
- `Web.java`: the routes with `friend `, `post` and `friendsPicture`.
- `viewer.html`: `ask`, `unlinked`, `quit`, `invite`, `fold`, and the click on `#go`.
- `specs/063-invite-a-friend-the-server.md` and `docs/adr/0008-friends-through-tailscale-serve.md`. The ADR does not change: the port decides what can be asked, and the link decides the seat.
- `specs/074-card-pictures-for-a-friend.md`: why a picture can tell something about a hand.

About 130 lines of code are expected: 70 in Java and 60 in `viewer.html`.

## 7. Open questions

1. **How long does the link work?** The longer it works, the longer somebody who got hold of it can take the seat. They also need your Tailscale share. Suggestion: until you press `New link` or close the app.
2. **Does the friend's page go on to the next game by itself?** The last board goes away then, maybe while they still look at it. Suggestion: yes. The game waits for their first choice, and nobody has to explain a button.
3. **Does `Play again` keep the seats and the decks?** Changing them needs `New game`, where the menu still has the last choices. Suggestion: yes, the same seats and decks.
