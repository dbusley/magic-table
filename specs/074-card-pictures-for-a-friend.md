---
id: "074-card-pictures-for-a-friend"
title: "A friend sees the card pictures too"
version: 1
status: draft
depends_on:
  - "056-card-pictures"
  - "063-invite-a-friend-the-server"
  - "064-invite-a-friend-the-page"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pictures.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Decks.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "INTENT.md"
  - "README.md"
  - "THIRD-PARTY.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 074: A friend sees the card pictures too

## 1. Purpose

In a game with a friend, the owner of the computer sees card pictures and the friend sees only names and text. The first person who played as a friend asked where the art was. This spec gives the friend the same pictures. It serves "start a game from the browser in under a minute" in `INTENT.md`, for the second player.

Spec 063 left them out for a reason: **a picture that is there at once was fetched before, perhaps because the card is in the owner's hand.** So the friend could learn about a hidden hand from how fast a picture comes. This spec takes that tell away: the app fetches the pictures of all cards of both decks when the game starts, and the friend gets them all at the same moment.

## 2. Non-goals

- Letting the friend's browser ask Scryfall itself. The page's CSP does not change.
- A setting of the friend's own. `--pictures=no` turns the pictures off for both.
- Fetching whole decks for any other game. Without a friend, a picture is still fetched when its card shows up.
- Making the game wait for pictures.
- Telling the friend which decks are played.
- Pictures in `app.py` and `viewer.py`.
- Closing the tells under "What is left" in spec 063.

## 3. Interfaces

**`Decks.java`**

    /** The names of the cards in this deck file, with the commander and the sideboard, each once. */
    static Set<String> cards(Path file) throws IOException

A name with ` // ` gives the whole name and each of its two sides. Section names, empty lines and what stands after a `|` are left out.

**`Pictures.java`**

    /** Starts to fetch the pictures of these cards, for a game with a friend. Ends the one before. */
    void prepare(Set<String> names)

    /** Adds `pictures` to the answer for a friend, once what prepare() started is over. */
    void nameForFriend(ObjectNode answer)

    /** As get(), but only for a key that nameForFriend() may give in this game. Otherwise null. */
    byte[] getForFriend(String key)

**`Launcher.java`** gets one more constructor, `Launcher(Path folder, Pilots pilots, String friends, Pictures pictures)`. The others stay and mean no pictures. `ViewerApp` gives it the same `Pictures` that `Web` has, or null.

**The friends' port**

| Path | Answer |
| --- | --- |
| `GET /game` | As today, and `pictures` as in spec 056 once the pictures are ready. Its names are only names in the `cards` of the same answer. |
| `GET /picture/KEY` | With a working link in `X-Magic-Seat`: 200, 202 or 404 as in spec 056, with `Cache-Control: no-store`. Without one: the 403 of every other path. |

**`viewer.html`**: on a friend's page, `fetchPicture` sends the header of the link and keeps the picture as a `data:` address in memory. An `img` cannot send a header, and `data:` is in the CSP already. The secret never gets into an address.

## 4. Behavior

### When the pictures are fetched

`Launcher` calls `prepare` when it starts a set with a friend and pictures are on, with the cards of both decks and before the first game begins. All names go in line at once, sorted by name, so the order says nothing about a hand or about which deck a card is in. What is saved in `pictures/` is not fetched again. The limits of spec 056 hold: one request at a time, a second between two requests to the API, and a minute without any after a failure.

**The pictures are ready** when each of these cards has its picture or is known to have none, and at the latest 2 minutes after `prepare`. At that moment the set of cards with a picture is fixed for this game. It does not grow later, also not when the owner's page fetches one that was missing.

Two decks have about 40 different cards. The builder measures how long it takes with nothing saved, and writes it into the pull request.

### What the friend gets

| The card | The friend's page |
| --- | --- |
| In a deck, before the pictures are ready | Name and text, as today |
| In a deck, ready | The picture, at once |
| In a deck, but its picture could not be fetched in time | Name and text for the whole game, also when the owner sees the picture |
| A token | Fetched when it is asked for, as in spec 056. A token is on the battlefield, where both see it. |
| Any other card, such as the back of a card or one made during the game | Name and text |

A friend's request never starts the fetching of a card from a deck. So what the friend sees, and when, depends on the decks, on what was saved before the game and on the network, and never on a hand.

`nameForFriend` gives a key only for a name in the `cards` of that answer, so the friend does not learn what else is in the decks. The time at which the pictures become ready can tell a little about how many cards were saved from earlier games. That is not hidden information of this game.

### For the owner

The owner's page works as before. It only shows its pictures sooner, because they are there. Scryfall now learns the names of all cards in both decks when a game with a friend starts, also of those that never show up.

### After the game

The friend's pictures work as long as the link does, so for 30 more seconds. What the page has stays until it is closed.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| No network, or Scryfall fails | The game starts and goes on. After 2 minutes the friend has the pictures that were there by then, maybe none. |
| Scryfall refuses (401 or 403) | As in spec 056: no more requests until the next start. The pictures are ready at once, with what is saved. |
| A deck file cannot be read | The game does not start for that reason already. `prepare` gets no names. |
| Stop, and a new game with a friend | `prepare` ends the one before. Its cards that are still in line are taken out, unless the owner's page asked for them. |
| `--pictures=no` | No `pictures` for the friend, `/picture/` is 404, and nothing is fetched. |
| A key of the owner's that the friend may not have | 404, the same as for a wrong key |

### Other files

- `INTENT.md`, principle 5: after `the app asks Scryfall for the picture of a card that shows up, by name` comes `, and in a game with a friend for all cards of both decks when it starts`.
- `README.md`: under "Card pictures", what Scryfall learns in a game with a friend. Under "Play with a friend", the friend sees the pictures, from your computer.
- `THIRD-PARTY.md`: `Each computer fetches them for itself` gets the exception that a friend's page gets them from the owner's computer during the game and does not save them.
- `docs/ARCHITECTURE.md`: the rows of `Pictures.java` and `GET /picture/KEY`, the sentence `A friend gets no card pictures`, and the paragraph on Scryfall.

## 5. Acceptance criteria

- **AC-1** `Decks.cards` gives the names of a Constructed deck, of a commander deck with its commander, and of a deck with a sideboard, a set code and a name with ` // `.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/DecksTest.java::theCardsOfADeck
- **AC-2** After `prepare`, all cards that are not saved are asked for, sorted by name, without any request from a page. Saved ones are not asked for.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::fetchesBothDecksForAFriend
- **AC-3** Until every card is done, `nameForFriend` adds nothing. Then it adds a key for each name in `cards` that has a picture, and none for a name that is not in `cards`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::aFriendGetsThemAllAtOnce
- **AC-4** A card whose picture failed stays without one for the friend after the 2 minutes, also when the owner's page fetches it afterwards. The answers are the same whether the owner's page asked for a card or not.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::whatTheOwnerFetchesTellsAFriendNothing
- **AC-5** A friend's request for a card that is in neither deck and is no token is 404 and starts no request. One for a token does start one.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::onlyDecksAndTokensForAFriend
- **AC-6** On the friends' port `/picture/KEY` gives the picture only with a working link, with `no-store`. Without the link, with an old one and with two of them it is the same 403 as for `/game`. An owner's key for a card that the friend has not seen is 404.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::picturesNeedTheLink
- **AC-7** With `--pictures=no` the friend's answer has no `pictures`, and starting a game with a friend asks for nothing. A game without a friend does not call `prepare`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::noPicturesWithoutThem
- **AC-8** A friend's page asks for a picture with the header of its link, shows it from a `data:` address, and never puts the secret into an address. The owner's page asks as before.
  Check: tests/test_viewer.py::Seat.test_a_friends_pictures_come_with_the_link
- **AC-9** It works on two computers.
  Check: manual: start a game with a friend with an empty `pictures/`. Write down how long it takes until the friend sees pictures, and whether the game is slow meanwhile. Then play on, point at cards in the hand and on the battlefield, and make a token.

## 6. Context files

- `specs/063-invite-a-friend-the-server.md`, "What each side may know": why the pictures were left out, and that the friend's answer is built field by field.
- `specs/056-card-pictures.md`: keys, limits and tokens.
- `Pictures.java`, whole. Everything it fetches goes through one line and one thread.
- `Web.java`, `doFilter`: the friends' port.
- `viewer.html`: from `const pics` to `fetchPicture`, and `point`.
- `FriendTest.java`: the tests that say that a friend gets no pictures change with this spec, and no others.

About 120 lines of code are expected.

## 7. Open questions

1. **Where should the friend's pictures come from?** Your computer can send them, or the friend's browser can fetch them from Scryfall. The second would show the friend's internet address to Scryfall and open the page to another website. It would also make Scryfall's answers part of the friend's page. Suggestion: from your computer, only during the game, and never saved on the friend's side.
2. **May the app ask Scryfall for all cards of both decks when a game with a friend starts?** Today it asks only for cards that show up, and spec 056 ruled out fetching whole decks. It is what keeps your hand secret here. It needs the half sentence for `INTENT.md` above, so the pull request is yours to merge. Suggestion: yes, only in games with a friend.
3. **What about a card whose picture was not there in time?** Showing it later would tell the friend that you have just seen it. Suggestion: the friend sees its name and text for the whole game.
4. **Should the game wait until the pictures are ready?** Only the first game with two new decks takes long. Suggestion: no. The friend sees names and text at first, and then all pictures at once.
