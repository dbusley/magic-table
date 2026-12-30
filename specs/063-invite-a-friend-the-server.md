---
id: "063-invite-a-friend-the-server"
title: "Invite a friend to one game: the server side"
version: 1
status: implemented
depends_on:
  - "000-baseline"
  - "037-new-game-in-java"
  - "044-a-persons-seat-in-the-app"
  - "045-play-in-the-browser"
  - "049-open-log-lines"
  - "053-no-deck-names-at-the-table"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Invitation.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/InvitationTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Launcher.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Table.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/Duel.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "docs/adr/0005-move-the-python-side-to-java.md"
  - "docs/adr/0008-friends-through-tailscale-serve.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "CLAUDE.md"
  - "INTENT.md"
  - "specs/README.md"
---

# Spec 063: Invite a friend to one game: the server side

## 1. Purpose

The first part of backlog item 20. The owner starts a game, picks both decks and gets a link. A friend opens it on their own computer, through Tailscale, and plays the other seat. It serves "try decks and matchups" in `INTENT.md`, and principle 1, "hidden information stays hidden", now between two people.

**It is two specs.** Together they are about 390 lines of code in six files, over the limit of 300 lines and five files.

| Part | What it does | Lines, estimated |
| --- | --- | --- |
| **063**, this spec | The server: the setting, the friends' port, the link, and what each side may ask and see | 280 in 5 files |
| **064** | The page: "A friend" in the menu, the link to copy, the friend's view, the setup in the README, and the check on two computers | 110 in 1 file |

After this spec the server can do it, and the page does not offer it yet. ADR 0008 has the comparison of two ways to connect and why this one was chosen. Approving this spec accepts it.

**This goes against `INTENT.md` as it stands.** Principle 5 says that nothing leaves the computer unless you point it at another server or use Claude agents. The friend's side of the game leaves it. So `INTENT.md` changes with this spec, see "Other files".

## 2. Non-goals

- Reconnecting, telling whether a friend is there, and time limits. That is the second part of item 20. Nothing here stops a reload from working, and nothing promises it.
- A friend's own deck. That is the third part. The owner picks both.
- Any change to `viewer.html`, `src/`, `runtime.zip` or a Python file.
- A friend against a model or Forge's AI, two friends, people who only watch, and more than one game at a time.
- Starting, changing or reading Tailscale from the app. No login, no accounts, no list of friends.
- Card pictures for a friend, see section 4.
- Protecting a friend from an owner who cheats. The owner runs the server.
- New libraries.

## 3. Interfaces

### The setting

    ./gradlew -q :app:run --args="--friends=https://my-computer.tail1234.ts.net"

The value is the address that Tailscale Serve shows: `https://`, a name that ends in `.ts.net`, and maybe `:PORT`. A `/` at the end and `:443` are dropped, and capital letters become small. It is not remembered: without the option there are no friends.

| What is wrong | Message, and exit code 1 |
| --- | --- |
| Anything else in the value, such as `http`, another name, a path, or nothing | `--friends must be the address that Tailscale Serve shows, such as https://my-computer.tail1234.ts.net.` |
| Together with `--deck-a`, `--deck-b` or `--format` | `--friends works only with the menu, without decks on the command line.` |
| Port 8797 is taken | `Port 8797 is taken, and friends need it. Close the other program, or start without --friends.` |

With it, the app also listens on **127.0.0.1:8797**, the friends' port. The owner's port stays as it is.

### The owner's port

| Request | What is new |
| --- | --- |
| `GET /options` | With the setting: `"friends": true`, last. While a link works, also `"link": "https://my-computer.tail1234.ts.net/#seat=SECRET"`. |
| `POST /start` | With the setting, `ada` or `ben` may be `friend`, and then the other has to be `me` |
| `GET /game` | In a game with a friend, see "What each side sees" |

### The friends' port

This is all there is. Every other path is a 404 `Not found.`, with a working link and without one.

| Request | Needs the link | Answer |
| --- | --- | --- |
| `GET /`, `/ada.svg`, `/ben.svg` | No | The same files as on the owner's port. They are public and the same for everyone. |
| `GET /game?from=57&decision=12` | Yes | What the friend may see |
| `POST /answer` with `{"decision": 12, "answer": "#0;#2"}` | Yes | `{"error": ""}`, or the reason |
| `POST /concede` with `{}` | Yes | `{"error": ""}`, or the reason |

The secret is sent in the header `X-Magic-Seat`. It is never in a path or a query. In the link it stands after `#`, a part that browsers do not send to a server.

**`GET /game` for a friend** has these fields and no others:

    {"id": "friend", "live": true, "result": "", "pilots": ["a friend", "you"],
     "frames": [...], "feed": [], "cards": {...}, "seat": {...}}

- `frames`, `cards` and `seat` are those of spec 044 for the friend's seat. `format` is there too if the game has one.
- `seat` has exactly `name`, `decision`, `pictures`, `problem`, `revealed` and `view`.
- `pilots` is in the order Ada, Ben. The friend's seat is `you` and the owner's `a friend`.
- Before the table is ready, `id` is `""`, `live` is true, and `frames` and `cards` are empty.
- So there is no `label`, `decks`, `people`, `record` or `over`, and `id` is not the name of the game's folder.

### Classes

Package `com.dnabusleyllc.magictable.app`. `Invitation` does not import Spring.

    /** The link to one seat in one game. The secret is kept in memory only. */
    final class Invitation {
      /** `address` is the setting. Makes a secret of 32 random bytes. */
      Invitation(String address, LongSupplier nanos)
      /** The whole link, for the owner. */
      String link()
      /** Whether this is the secret and the link still works. Takes equally long for every wrong one of the same length. */
      boolean opens(String secret)
      /** The game is over: the link works for 30 more seconds, for reading only. */
      void over()
      /** The link stops working now. */
      void close()
      /** "an invitation", so that the secret is never printed by accident. */
      public String toString()
    }

    // Launcher. `friends` is the setting, or null.
    Launcher(Path folder, Pilots pilots, String friends)
    boolean invited(String secret)
    /** For the friend with this link, or null if it does not work. */
    ObjectNode shownToFriend(String secret, int from, int decision)
    String answerFriend(String secret, int decision, String answer)
    String concedeFriend(String secret)

    // Table. The friend's seat is the one whose pilot is "friend".
    ObjectNode shownToFriend(int from, int decision)
    String answerFriend(int decision, String answer)
    String concedeFriend()

    // Web. `friends` is the setting, or null.
    Web(Path folder, Table table, Launcher launcher, String friends)
    /** `friendsPort` 0 means that there is none. */
    TomcatServletWebServerFactory server(int port, int friendsPort)

    // ViewerApp
    static final int FRIENDS_PORT = 8797;
    /** The setting in its short form. IllegalStateException, with the text for the person. */
    static String friends(String setting)
    static ConfigurableApplicationContext start(
        Path folder, Launcher launcher, String friends, int friendsPort, int first, int last, String... args)

`Table.Player` takes the pilot `friend`. The constructors and methods that are there today stay and mean no friends. If spec 056 is built first, `Web` has a parameter `pictures` already, and `friends` comes after it.

## 4. Behavior

### How the app tells a friend from the owner

By the port that the connection arrived on, and by nothing in the request. For that `Web` asks `getLocalPort()`, which is the socket's. **`getServerPort()` is wrong here: it comes from the `Host` header, so the friend writes it.** Nothing may read `X-Forwarded-*` or `Tailscale-User-*`.

- On the friends' port only the routes of its table exist.
- On the owner's port `X-Magic-Seat` means nothing.
- Which seat a friend has is what the server remembers for the link. `as`, `game`, `id`, or a name in a request to the friends' port are not read.

### The checks

In this order. The first that fails is the answer. For the owner's port nothing changes, neither a check nor a text.

| Check | Owner's port, as today | Friends' port |
| --- | --- | --- |
| Method | `GET` and `POST`, or 501 | The same |
| `Host` | 127.0.0.1 or localhost, with any port, or 403 `Forbidden.` | Exactly the name of the setting, with its port if it has one, or 403 `Forbidden.` 127.0.0.1 is refused here. |
| `Tailscale-Funnel-Request` | Not looked at | If it is there: 403 `Forbidden.` |
| `X-Magic-Table` on a POST | `1`, or 403 | The same |
| `Origin` on a POST, if there is one | `http://` and the `Host` | `https://` and the `Host` |
| `Sec-Fetch-Site` on a POST, if there is one | `same-origin` | The same |
| `Sec-Fetch-Site` on a GET | Not `cross-site`, except for `/` | The same |
| Path | 404 at the end | 404 `Not found.` here, before the link is looked at |
| The link | None | Exactly one `X-Magic-Seat` that opens the seat, or 403 `This link does not work.` |
| Size and JSON of a POST | 413 and 400 | The same, and not before the link is right |

The security headers are on every answer of both ports. The valve of ADR 0006 does that for both. **The settings of the connector do not carry over:** Spring applies its connector customizers only to the first one, so the friends' connector has to get the same settings, and the address 127.0.0.1, by itself.

### The link

- A new secret for each game with a friend: 32 bytes of `SecureRandom`, as 43 characters of base64url. It is made when `/start` has passed every check.
- It is compared in a way that takes equally long wherever the first difference is.
- It works from Start until the game is over. At most one link works at a time, because one game is on at a time.
- **A wrong, an old and a missing link get the same answer**, byte for byte, as do two headers and an empty one. The server does not say which it was.
- It is good for a seat, not for a browser. Two browsers with the link show the same seat, and the first answer to a question counts.
- **The secret is never written.** It is not in a file, not printed, not in an exception's text, not on a command line, not in the environment and not in an answer, except as `link` in `/options` on the owner's port. The app writes no log of requests.
- The owner's seat has no link. The owner plays through the owner's port, as today. So there is no such link that could leak.

### When it ends

| What happens | The link |
| --- | --- |
| The game is over, by a result, Concede or Stop, or it is void | For 30 seconds `GET /game` still answers, with `live` false and the result, so that the friend sees who won. An answer or a concession gets `You have no seat in a game that is on.` After that the link is an old one. |
| The table does not start, or Stop comes before it is ready | Stops working at once |
| The owner starts another game | Stops working at once |
| The app is closed | Gone with the app. Tailscale shows its own error. |

In those 30 seconds the friend gets the last picture as during the game, without the owner's hand. A friend never gets both hands, the names of the decks, or the finished game.

### Starting

- `friend` may have either seat. The checks of today come first, with `friend` as a known pilot if the setting is on. Then:

| What is wrong | `error` |
| --- | --- |
| The setting is off | `That pilot is not available. ...`, the text of today for an unknown pilot |
| The other seat is not `me` | `A friend can only play against you for now.` |
| More than one game | `With a person in a seat, play one game at a time.`, as today |

- The third line on the table's stdin names both seats: the referee's key, then `1 2`. The table can do that since spec 038.
- Both seats get their own `Person` with its own key, and there is no time limit. The table waits for a friend who has not opened the link yet, for as long as it takes.

### What each side sees

**While the game is on, no answer on either port has what only the other side knows.** The lists of spec 044 do most of it: `Table.seen` for a named viewer. What is new:

| | The friend's port | The owner's port |
| --- | --- | --- |
| The other hand | Only how many cards | Only how many cards |
| The other seat's question and choices, `revealed`, `problem` | Never | Never. `as` counts only for the seat with the pilot `me`. For the friend's seat it means nobody in particular, and `/answer` and `/concede` say `You have no seat in a game that is on.` |
| `label` and `decks` | Never, also not when the game is over | Left out while the game is on. The menu still has the names, because the owner picked both. |
| `people` | Not there | Only the owner's seat, so the page works as it does today |
| `pilots` | See section 3 | `you` and `a friend` |
| The link | Never | In `/options` only |

- **The friend's answer is built from nothing, field by field.** It is not a copy of the owner's with some fields taken out. So a field that a later spec adds to `/game` does not reach a friend until somebody adds it there. `seat` is built the same way, because later fields may go there too, such as `coach` of spec 066.
- That includes `pictures` of spec 056. A picture that is there at once was fetched before, perhaps because the card is in the owner's hand. So friends get no pictures for now, and the page looks as it does without them.
- Once the game is over and its files are written, the owner sees everything, as today. The saved game is on the owner's computer.
- The friend's port shares no finished game, no list and no other game.

### No coach between people

**When both seats are people, the server refuses a coach for either of them, at the start and during the game, whatever the page sends.**

The coach is spec 066, a draft on `docs/spec-065` when this was written, and it is not built yet. So there are two steps:

- **Here:** nothing in this spec gives a friend a coach. The friend's answers have no field for one, the friends' port has no `/coach`, and a `coach` in a friend's request is not read.
- **Spec 066 brings the refusal and its tests.** Its `Coach.allowed` lets a coach in only for `me` against an AI, so it refuses the pilot `friend`. Its AC-1 tests the start and its AC-2 the game. If 066 is built first, `Coach.allowed` does not change here, and both tests still pass.

### What is left

These tells stay, all small:

- The table asks a person only when there is something to decide. So each side can guess from the waiting that the other can do something. Arena has the same tell.
- Card ids follow the order of card names in a deck (backlog item 39), so the id of a card that was shown says a little about the others.
- `nlog` and the number of pictures can tell that something hidden changed (spec 044).

### Settled by the owner

On 2026-12-28 the owner decided:

- Friends connect through Tailscale Serve, on a port of their own (ADR 0008).
- The link works for 30 more seconds after the end, for reading only, so that the friend sees who won. The owner's hand and the deck names stay hidden.
- Anyone whom Tailscale lets in may open the empty page. The secret stands after `#`, so that it cannot end up in a log on the way.
- A friend can concede in this version.
- The link is not tied to the first browser that opens it.
- Friends get no card pictures for now, because how fast one comes can tell that it was fetched for the owner.
- The tells under "What is left" are fine for games with friends.
- `--friends` is given at each start and not remembered.
- `INTENT.md` gets the sentence under "Other files".
- There is no coach when both seats are people.

### When things go wrong

| What happens | What the app does |
| --- | --- |
| The friend closes the browser | Nothing. The game waits. The owner can press Stop or Concede. |
| The friend's seat loses the table | `void`, as in spec 044. The owner reads why. The friend sees `Game not finished`. |
| Serve points at the owner's port by mistake | Every request is refused, because of its `Host` |
| Funnel is on for the friends' port by mistake | Every request from the internet is refused |
| Something fails while a friend's request is answered | 500 `Something went wrong.`, and nothing about what |

### Other files

- `INTENT.md`, principle 5, gets: `Playing with a friend is another exception: the friend's side of the game goes to the friend's computer, through Tailscale, where both need an account. It is off unless you start it.`
- `docs/adr/0008-friends-through-tailscale-serve.md` becomes `accepted`, and `docs/adr/0005-move-the-python-side-to-java.md` gets `replaced in part by 0007 and 0008`.
- `CLAUDE.md`: the sentence of ADR 0008 in the rule about 127.0.0.1.
- `docs/ARCHITECTURE.md`: `Invitation`, the second port, both tables of routes, and under "Trust boundaries" what separates two people. The sentence that a game between two people needs a secret for each goes.
- `docs/java-move.md` and `specs/README.md`, item 20: what is built.

About 280 lines in five code files: 45 in `Invitation`, 60 in `Table`, 55 in `Launcher`, 75 in `Web` and 45 in `ViewerApp`. That is an estimate. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

The stand-in `Duel.java` learns to ask two people. In the tests each side's hand, deck, view and card texts have names found nowhere else.

**Off by default**

- **AC-1** Without `--friends` the app listens on one port, `/options` and `/game` are the same as before, and `/start` refuses `friend` with the text of today.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::friendsAreOffByDefault
- **AC-2** With `--friends` both ports answer on 127.0.0.1 and on no other address of the computer. `--server.address` is refused as before.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::friendsPortIsThisComputerOnly
- **AC-3** Each row of the table of wrong settings gives its message and exit code 1, and nothing listens. The good forms give the short form.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::friendsSetting

**What a friend can reach**

- **AC-4** With a working link, the friends' port answers only the paths of its table. `/options`, `/games`, `/start`, `/stop`, `/decks`, `/deck`, `/check`, `/save`, `/picture/KEY` and a path that nobody knows give the same 404. After all of them no game was started or stopped.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::reachesOnlyTheirSeat
- **AC-5** With a working link, `/game` on the friends' port with the `id` of a finished game, of the game that is on, and of a game before it gives the friend's own game each time.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::noOtherGames

**What stays hidden**

- **AC-6** No answer of the friends' port has anything of the owner: a card in hand, its id or text, the open question, what was revealed to the owner, the name of either deck, the label, the game's folder, the owner's `record`, a key, or the link. The test sends every request that the port knows, with good and bad links, during the game and in the 30 seconds after. It searches status line, headers and body. It does so with the owner as Ada and as Ben.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::friendSeesNothingOfTheOwner
- **AC-7** While the game is on, no answer of the owner's port has anything of the friend's: a card in hand, its id or text, the open question, or what was revealed. It is asked with `as` for each seat, for nobody and for a wrong name, for `live` and for the folder's name. `/answer` and `/concede` for the friend's seat are refused, and the table gets nothing.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::ownerSeesNothingOfTheFriend
- **AC-8** The friend's answer and the `seat` in it have exactly the fields of section 3, also when the table's own answer or `seat` gets a new one.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/TableTest.java::friendsFieldsAreAList

**The link decides**

- **AC-9** The seat comes from the link. On the friends' port, `as` and `game` in the query or the body, a `Host` or `X-Forwarded-Port` with the owner's port, and `Tailscale-User-Login` with the owner's name change nothing in the answer, or it is refused. On the owner's port a working `X-Magic-Seat` changes nothing.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theLinkDecidesTheSeat
- **AC-10** A wrong link, one of another length, the link of the game before, none, an empty one, and two headers get the same status, headers and body on each of the three routes that need it, apart from `Date`. It is the same with a game on and without one. The refusal comes without waiting for the body.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::everyBadLinkIsRefusedAlike
- **AC-11** The link has 43 characters after `#seat=`, two games have different ones, and it is in `/options` of the owner's port only while it works.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::aLinkForEachGame
- **AC-12** The link ends as in each row of "When it ends": after a win, Concede by either side, Stop, a table that does not start, and the next Start. With a clock of the test, `/game` works for 30 seconds and not longer, and nothing can be answered in that time.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/InvitationTest.java::endsWithTheGame
- **AC-13** After a whole game with good and bad links, the secret is in no file below the app's folder, not in its output or errors, and not on the command line or in the environment of the game's process. `toString` does not have it.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::theSecretIsNeverWritten

**The checks**

- **AC-14** On the owner's port, with friends on, every case of `otherSitesCannotStartOrStop` and `otherSitesCannotAnswer` is refused as before. So is the name of the setting as `Host`, with a working link too.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::ownersPortIsAsStrictAsBefore
- **AC-15** On the friends' port, with a working link, each wrong `Host`, `Origin`, `Sec-Fetch-Site` and `X-Magic-Table` is refused: 127.0.0.1, localhost, the name with another port, with a dot at the end or with more behind it, `http` instead of `https`, and every other case of AC-14. What a friend's browser sends is accepted.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::friendsPortIsAsStrict
- **AC-16** A request with `Tailscale-Funnel-Request` is refused on the friends' port, for every path and with a working link.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::funnelIsRefused
- **AC-17** Every answer of the friends' port has the six security headers and no permission for other sites, also a refusal by Tomcat itself. `TRACE`, `OPTIONS *`, a long header and an early refusal of a body behave as on the owner's port.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::friendsPortHasTheSameHeaders

**Playing**

- **AC-18** Two people play a game to its end, one on each port. The table gets each answer from the right seat. The third line on stdin names both seats, and there is no time limit.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::twoPeoplePlayAGame
- **AC-19** `/start` takes `friend` in either seat, and each row of the table of wrong starts gives its text.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/LauncherTest.java::startsWithAFriend
- **AC-20** It works with Forge, on one computer.
  Check: manual: start the app with `--friends=https://test.tail1234.ts.net` and a game with `me` as Ada and `friend` as Ben, by `curl`. Take the link from `/options`. Play five questions as Ben with `curl` on port 8797, with the headers `Host: test.tail1234.ts.net`, `X-Magic-Table: 1` and `X-Magic-Seat`, and five as Ada in the browser. Search every answer of port 8797 for the cards in Ada's hand and for the names of the decks: none is there, except cards that Ada has shown. Search `games/` for the secret: nothing.
- **AC-21** The page, the table and the Python side are unchanged.
  Check: manual: `git diff --stat main...spec/063-invite-a-friend-the-server` lists none of `viewer.html`, `src/`, `runtime.zip` and `.py` files.

**No coach**

- **AC-22** A friend's answers and requests have no coach in them. In a game with a friend, no answer of the friends' port has a field `coach`, at any depth, before, during and after the game. `POST /coach` there is the same 404 as an unknown path, with a working link too. `/game`, `/answer` and `/concede` with a `coach` in the query or the body give the same as without it. The test for the refusal itself, on the owner's port, comes with spec 066.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::noCoachForAFriend

## 6. Context files

- `docs/adr/0008-friends-through-tailscale-serve.md`: the two ways, and what was checked in Tailscale's docs.
- `Web.java`: `doFilter`, `post`, `server` and `Headers`. `ViewerApp.java`: `tryPort` and `check`. ADR 0006 for the valve.
- `Table.java`: `shown`, `seat`, `sitting`, `seen`, `publish` and `begin`. `Launcher.java`: `start`, `play`, `shown` and `keep`.
- `specs/044-a-persons-seat-in-the-app.md`: "What stays hidden" and "Room for more".
- `specs/038-a-persons-seat.md`: `REFEREEKEY 1 2`. `RandomGamesTest` plays games with a person in both seats.
- `specs/066-a-coach-in-the-app.md`, on `docs/spec-065` until it is merged: "Who may have a coach".
- Specs 056, 060 and 062, all approved, change `Web`, `Launcher` and `Table` too. This spec needs none of them. Whichever is built later starts from a `main` that has the others.
- Spring Boot 4.2.1, `TomcatWebServerFactory.addAdditionalConnectors`: its comment says that connector customizers are not applied to them.

**Not tried:** nothing here was run. The rest comes from reading the code.

## 7. Open questions

None
