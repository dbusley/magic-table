---
id: "056-card-pictures"
title: "Card pictures from Scryfall in the Java app"
version: 1
status: implemented
depends_on:
  - "037-new-game-in-java"
  - "043-models-in-the-java-app"
  - "046-click-cards-and-follow-the-game"
produces:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pictures.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java"
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "viewer.html"
  - "tests/test_viewer.py"
  - ".gitignore"
  - "INTENT.md"
  - "README.md"
  - "THIRD-PARTY.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 056: Card pictures from Scryfall in the Java app

## 1. Purpose

Backlog item 42. The page shows a card as a name and a few words. A player knows a card by its picture, so a board of pictures is quicker to read.

The Java app fetches a picture from Scryfall when the card first shows up, and keeps it. The page gets it from the app, for the live game, replays and a person's own game. It is on by default, and one setting turns it off.

**This goes against `INTENT.md` as it stands.** Principle 5 says that nothing leaves the computer unless you point it at another server or use Claude agents. With pictures on, Scryfall learns the names of the cards that show up, and the computer's internet address. The owner decided that card pictures are an exception, so `INTENT.md` changes with this spec.

## 2. Non-goals

- Pictures in `app.py` and `viewer.py`. They show no pictures and look as today (ADR 0007).
- Shipping or committing a picture, or fetching the pictures of a whole deck in advance.
- Loading anything into the page from another site. Its CSP does not change.
- Mana symbols, set symbols and logos.
- A choice of printing, language or size.
- Pictures for the pilots. No prompt changes.
- Clearing the folder of pictures by itself.
- A new library. The JDK has an HTTP client.

## 3. Interfaces

**The setting**

    ./gradlew -q :app:run --args="--pictures=no"

`--pictures=no` turns pictures off and `--pictures=yes` turns them on again. The app remembers the choice, as an empty file `pictures/off`. Without the option the last choice holds, and at first they are on. Any other value stops the app with `--pictures must be yes or no.` and exit code 1.

**`/game`** gets one more field in the Java app, if pictures are on:

    "pictures": {"Lightning Strike": "4f0c9d...", ...}

It has a name for each name in `cards` of the same answer, and no other. The value is 32 random hex digits, new for each start of the app.

**`GET /picture/KEY`**

| Answer | When |
| --- | --- |
| 200, `image/webp` | The picture is there. With `Cache-Control: private, max-age=86400`. |
| 202, empty | It is being fetched, or waits for its turn. |
| 404 | There is no picture for this card, the key is unknown, or pictures are off. |

**`Pictures.java`**, without Spring:

    final class Pictures implements AutoCloseable {
      /** What one request brings. The tests have one of their own that needs no network. */
      interface Net { Answer send(URI to, String json) throws IOException, InterruptedException; }
      record Answer(int status, byte[] body) {}

      Pictures(Path folder)
      Pictures(Path folder, Net net, Clock clock, long pauseMillis)

      /** Adds `pictures` to an answer of /game. */
      void name(ObjectNode game)
      /** The picture, an empty array while it is on its way, or null if there is none. */
      byte[] get(String key)
      void close()
    }

`json` is null for a GET. `Web` gets a second constructor, `Web(Path folder, Table table, Launcher launcher, Pictures pictures)`. The one with three arguments stays and has pictures off.

## 4. Behavior

### Scryfall's and Wizards' rules

**How this was checked.** On 2026-12-28, from search extracts of the official pages. The network of the session that wrote this does not reach scryfall.com or company.wizards.com, so nobody read the pages in full, and **nothing was tried against Scryfall**. The builder reads the pages below first. If one of them contradicts this spec, rule 8 of `AGENT_PROTOCOL.md` applies.

| Rule | What this spec does |
| --- | --- |
| Each request to `api.scryfall.com` has a `User-Agent` that names the app, and an `Accept` header. | `MagicTable/1.0` and `application/json`. Images: the same agent and `image/webp`. |
| `/cards/collection` and `/cards/search`: 2 requests a second. After 429, access is limited for 30 seconds, and ignoring that can lead to a ban. | One request at a time, at least 1 second apart. After 429, nothing for 60 seconds. |
| Files on `*.scryfall.io` have no limit. | One at a time all the same. |
| Data is kept for at least 24 hours. | A picture is kept until someone deletes it. |
| From January 1, 2027 the JPEGs `small`, `large`, `border_crop` and `art_crop` are gone. The new WebP sizes are `thumb`, `grid`, `display`, `crop` and `art`. | Only `grid`, 488 by 680, the size Scryfall recommends. |
| Addresses of images are not built by hand. | They come from `image_uris` in the API's answer. |
| Artist and copyright are not covered, cropped or clipped. No stretching, blur, sharpening, or change of color. No marks of one's own. | The whole card, in its own proportions, with nothing on it. |
| No paywall, and no mere copy of Scryfall. | The app is free, and its address answers only this computer. |

Wizards' Fan Content Policy asks for free access, no logos, and a note. The page and `README.md` show it:

> Magic Table is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Sources: [API](https://scryfall.com/docs/api), [limits](https://scryfall.com/docs/api/rate-limits), [images](https://scryfall.com/docs/api/images), [collection](https://scryfall.com/docs/api/cards/collection), [layouts](https://scryfall.com/docs/api/layouts), [the change of 2027](https://scryfall.com/blog/new-webp-images-jpeg-deprecations-237), [headers](https://scryfall.com/blog/user-agent-and-accept-header-now-required-on-the-api-225), [Fan Content Policy](https://company.wizards.com/en/legal/fancontentpolicy).

### Hidden cards

- A key exists only for a name in the `cards` of an answer that this asker got. That map already holds only what the asker may see (spec 044). A key cannot be guessed, and `/picture/` takes no names.
- A picture is fetched only after the page asks for it by its key. So no request goes out, and no file appears, for a card that nobody was shown. That is why nothing is fetched in advance.
- An unknown key and a card without a picture get the same answer.

### Fetching

One background thread does it, so no answer of the app waits for Scryfall.

1. `get` looks in `pictures/`. A file's name is the SHA-256 of the card's name, and for a token of everything it is looked up by, with `.webp`. If it is there, that is the answer, also without a network.
2. If not, the card goes into the queue once. The thread takes up to 75 waiting cards and asks `POST /cards/collection` for them, by name. Without a printing in the question, Scryfall answers with the newest one.
3. An answer belongs to the card with the same name, or with a face of that name. Upper and lower case do not matter, and the order of the answers is not trusted. If the matching face has `image_uris` of its own, those count, else the card's.
4. The picture is downloaded, written to a `.part` file and renamed.

There is **no picture** if Scryfall does not know the card, if `image_status` is `missing` or `placeholder`, or if there is no `grid`. The app asks for that card again only after a restart.

**Limits.** Only `https://api.scryfall.com` and hosts that end in `.scryfall.io` are asked. Redirects are not followed. An answer over 5 MB, or a picture that does not begin as WebP does, counts as a failure. Each request ends after 10 seconds.

**Failures.** After 429, any other failure, or no network, nothing is asked for 60 seconds. Then the waiting cards are tried again. After 401 or 403 nothing is asked until the app starts again, and one line on stderr says so. If the folder cannot be written, pictures are shown from memory. No failure disturbs a game, and none is shown on the page.

### Tokens

Forge names a token `Goblin Token`. Many tokens share a name, so a wrong picture is easy to get. `GET /cards/search` finds the tokens called `Goblin`. One of them is taken only if its colors, its types and its text are those of the token in the game, without reminder text. If the ones that fit differ in power or toughness, there is no picture, because the app does not know which it is. A token that is a copy of a real card has that card's name and gets its picture.

### The page

- **On the battlefield**, a card has its whole picture at the left, 50 by 70 pixels, with name, power, counters, damage and states beside it as today. Nothing lies on the picture.
- **On hover**, the box with the card's text has the picture beside the text, 244 by 340.
- **Lands and the cards in a hand** have it only on hover. Lands of one name are one entry, and a hand has no room.
- If a field is too full and changes to its small form, as today, the small pictures go away. The big one on hover stays.
- A tapped card is faded and turned a little. The text is still faded, the picture is only turned.
- A picture has no rounded corners, no filter and no transparency. Its `alt` is empty, because the name stands beside it.
- The page asks for one picture at a time. After 202 it asks again after a second and goes on with the others meanwhile. After 404 it does not ask for that key again.
- Without a picture, and without `pictures` in the answer, a card looks exactly as it does today.
- The note for Wizards and `Card pictures from Scryfall` stand below "What happened" as soon as an answer has `pictures`.

The picture is an `img` element with the address `/picture/KEY`, which the CSP already allows (`img-src 'self'`).

### Settled by the owner

On 2026-12-28 the owner decided:

- `INTENT.md` names card pictures as the one exception to "nothing leaves the computer".
- The whole card is shown and not only the art: small on the battlefield, large on hover.
- Cards in a hand have their picture only on hover. This is looked at again after some games.
- The setting is a start option that the app remembers, not a box in the menu.
- The app's name for Scryfall is `MagicTable/1.0`, without a link, because a link would put the owner's account name into each request.
- When it is not certain which token it is, there is no picture. A wrong power on the board misleads.

### Other files

- `.gitignore`: `/pictures/`.
- `INTENT.md`, principle 5, gets: `Card pictures are the one exception: the app asks Scryfall for the picture of a card that shows up, by name. One setting turns that off.`
- `README.md`: the setting, what Scryfall learns, where the pictures are, and the note.
- `THIRD-PARTY.md`: pictures are fetched on each computer and are not part of the repository.
- `docs/ARCHITECTURE.md`: the class, the route, the folder. `specs/README.md`: item 42.

About 280 lines in four code files: 180 in `Pictures.java`, 25 in `Web.java`, 15 in `ViewerApp.java` and 60 in `viewer.html`.

## 5. Acceptance criteria

No automatic test asks Scryfall.

**Fetching**

- **AC-1** Many cards asked for at once are one request to `/cards/collection` with at most 75 names. Answers in another order, and one missing, go to the right cards. A card that is asked for twice is fetched once.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::asksTogether
- **AC-2** A picture that is saved is given after a restart without any request, also with a network that always fails.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::keptOnDisk
- **AC-3** Requests to the API are at least the pause apart. After 429, a failure or a time-out there is none for 60 seconds, and then the waiting cards are asked for again. After 403 there is none at all.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::keepsTheLimits
- **AC-4** An unknown card, a status of `missing` or `placeholder`, and a card without `grid` have no picture and are not asked for again.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::noPicture
- **AC-5** An address on another host or without https is not asked. A body that is too large or not WebP is not saved, and no `.part` file stays.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::onlyPicturesOfScryfall
- **AC-6** The real client sends both headers and follows no redirect, against a server of the test.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::headers
- **AC-7** The back of a two-faced card gets the picture of its own face, and half a split card gets the picture of the whole card.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::faces
- **AC-8** A token gets a picture only if colors, types and text fit, and none if the fitting ones differ in size. Two tokens of one name with different texts have two files.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PicturesTest.java::tokens

**Hidden cards and the server**

- **AC-9** In a person's game, `pictures` has exactly the names in `cards` of the same answer. No key and no request exists for a card in the opponent's hand, before and after the page has asked for everything it was given.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::noPictureOfAHiddenCard
- **AC-10** `/picture/` answers 200, 202 and 404 as in section 3, also for a name instead of a key and for `..`. Only a picture may be kept by the browser. The checks of the `Host` header hold for it.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::picturesByKey
- **AC-11** With pictures off, `/game` is the same as before this spec, `/picture/` answers 404 and nothing is asked. The choice is remembered, and another value is refused.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::picturesOff
- **AC-12** The CSP is, word for word, the one from before this spec, except for the hash of the script.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::headersOnEveryAnswer

**The page**

- **AC-13** A card has its picture beside its text, and the text is complete. Lands, hands, a small field and hover are as in section 4.
  Check: tests/test_viewer.py::Seat.test_pictures_beside_the_text
- **AC-14** The page asks for one picture at a time, again after 202, and not again after 404.
  Check: tests/test_viewer.py::Seat.test_asks_for_pictures_in_turn
- **AC-15** Without `pictures` in the answer the page is built as before and shows no note.
  Check: tests/test_viewer.py::Seat.test_no_pictures
- **AC-16** The note has the exact words of section 4 on the page and in `README.md`.
  Check: tests/test_viewer.py::Page.test_fan_content_note

**By hand**

- **AC-17** It works with Scryfall.
  Check: manual: start the app with an empty `pictures/`. Play one game as a person and watch one between two of Forge's AIs in which tokens are made. The pictures are the right cards, artist and copyright can be read on hover, and stderr is empty. List every card and token without a picture. Look at a two-faced card and a split card.
- **AC-18** It works without a network, and the board stays readable.
  Check: manual: turn the network off and open the same replay: saved pictures show. Open one with other cards: they look as today. Then look at a full board in a small and a large window, with tapped, damaged and countered cards.

## 6. Context files

- `Web.java`: `get`, the headers and the CSP. `Table.java`: `shown`, `seen` and `describe`, which decide what `cards` holds.
- `ViewerApp.java`: the options. `Games.java`: `game`, for replays.
- `viewer.html`: `card`, `lands`, `fit` and the listener for `mousemove`.
- `specs/044-a-persons-seat-in-the-app.md`: what a person may see.
- The Scryfall pages in section 4. Read them before the first line of code.

**Not tried:** whether Scryfall finds a card by the name of its back face, how it names split cards, and how many tokens get a picture. AC-17 answers all three.

## 7. Open questions

None
