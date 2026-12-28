---
id: "024-finished-games-in-java"
title: "Show finished games from the Java app"
version: 5
status: implemented
depends_on:
  - "000-baseline"
  - "016-java-tests"
produces:
  - "docs/adr/0006-headers-from-a-tomcat-valve.md"
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Games.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/GamesTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java"
touches:
  - "settings.gradle.kts"
  - ".gitignore"
  - ".idea/gradle.xml"
  - "tests/test_gradle.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/003-gradle-build.md"
---

# Spec 024: Show finished games from the Java app

## 1. Purpose

This is step C of `docs/java-move.md`: the first piece of the Spring Boot app from ADR 0005. It shows the finished games in `games/` in the browser, with the same page and the same answers as `python3 viewer.py`. It serves two lines of `INTENT.md`: "You can hand a finished game to someone and they can replay it", and principle 6, one Spring Boot app and no Python for players.

**You start it with one command**, in the project's folder:

    ./gradlew -q :app:run

### Live games are split off

`docs/java-move.md` also wants this step to show games that another program is playing. That does not fit the limit of 300 lines and five code files, which finished games alone fill. It is also more than `viewer.py` does: run alone, it shows only finished games.

It is not only a matter of size. The frames of a running game are in the memory of the Python program that started it, and `replay.json.gz` is written when the game ends. Only that program has the referee key, and only it knows whether a person is playing and which hand to hide. So the program has to pass on what may be shown.

It becomes step C2, with its own spec, after step D. From D on, the app shows the games it starts itself, so C2 only matters for games started with `play.py`. The program that records will write what may be shown into the game's folder while it plays, with the opponent's hand already removed.

## 2. Non-goals

- Live games, and any change to how games are recorded.
- Starting or stopping games. That is step D. `/options` says `{"launch": false}`, so the page shows no menu, as with `viewer.py`.
- Any change to `viewer.py` or `viewer.html`. Specs 011 and 017 change the page. This app serves whatever page is there.
- Answering other computers. That needs its own ADR (ADR 0005, part 5).
- A jar or ZIP for players, or lines in `THIRD-PARTY.md`. Nothing is shipped before step J.
- Spring Security, Spring's error page, or a settings file.
- Windows.

## 3. Interfaces

### Command

    ./gradlew -q :app:run
    ./gradlew -q :app:run --args="--no-browser"

| Option | Meaning |
| --- | --- |
| `--no-browser` | Do not open the browser |
| `--folder=DIR` | The folder with `viewer.html`, `ada.svg`, `ben.svg` and `games/`. Default: the current folder, which is the project's folder with the command above. |
| `--server.address=ADDRESS` | Spring's own setting. Only `127.0.0.1` is accepted. |

It needs a JDK 21 and `JAVA_HOME`, as `make java` does, and a network the first time. It prints:

    Watch it here: http://127.0.0.1:8777/#20261225-125745-8-59790
    Press Ctrl+C to stop.

### Addresses

Only these, with `GET`. The path has to match exactly, before anything in it is decoded.

| Address | Answer | `Content-Type` |
| --- | --- | --- |
| `/` | `viewer.html`, byte for byte | `text/html; charset=utf-8` |
| `/ada.svg`, `/ben.svg` | the file, byte for byte | `image/svg+xml` |
| `/options` | `{"launch": false}` | `application/json` |
| `/games` | a list of `{"id", "winner", "turns", "label"}` | `application/json` |
| `/game?id=ID&from=N&feed=N` | the replay, with `frames` from `from` on, `feed` from `feed` on, and `"live": false` | `application/json` |

**The empty answer** of `/game` is `{"id": "", "frames": [], "feed": [], "cards": {}, "live": false}`.

### Headers

On every answer, refusals and errors included:

    Cache-Control: no-store
    X-Content-Type-Options: nosniff
    Cross-Origin-Resource-Policy: same-origin
    Referrer-Policy: no-referrer
    X-Frame-Options: DENY
    Content-Security-Policy: default-src 'none'; script-src 'sha256-HASH'; style-src 'unsafe-inline'; img-src 'self' data:; connect-src 'self'; base-uri 'none'; form-action 'none'; frame-ancestors 'none'

`HASH` is the SHA-256, in Base64, of the bytes between the first `<script>` and the next `</script>` in `viewer.html`. It is worked out when the app starts, from the same bytes that are served.

### `app/build.gradle.kts`

A second project in the same build. `settings.gradle.kts` gets `include("app")`. It uses the plugin `application`, a Java 21 toolchain, and these libraries:

    implementation(platform("org.springframework.boot:spring-boot-dependencies:4.2.1"))
    implementation("org.springframework.boot:spring-boot-starter-webmvc")
    testImplementation(platform("org.junit:junit-bom:6.1.3"))
    testImplementation("org.junit.jupiter:junit-jupiter")
    testRuntimeOnly("org.junit.platform:junit-platform-launcher")

4.2.1 is still the newest stable Spring Boot on 2026-12-25. It brings about 40 jars, all from Maven Central, Tomcat 11 and Jackson 3 among them. The Spring Boot plugin for Gradle is not used, because no jar is built yet.

| Task | Settings |
| --- | --- |
| `run` | Works in the repository's folder. The app's exit code does not fail the build, so no Gradle error follows the app's own message. |
| `test` | JUnit Platform, at most 512 MB of heap, stopped after 180 seconds, `testLogging.quiet` as in spec 016. `viewer.py`, `viewer.html`, `ada.svg` and `ben.svg` are declared as inputs, so a change to one of them runs the tests again. |

### Classes

Package `com.dnabusleyllc.magictable.app`.

    public final class ViewerApp {
        public static void main(String[] args)

        /** Starts the server on the first free port. IllegalStateException, with the text for the person, if it cannot. */
        static ConfigurableApplicationContext start(Path folder, int first, int last, String... args)
    }

    /** The finished games on disk. It does not import Spring. */
    final class Games {
        Games(Path folder)

        /** What /games answers. */
        ArrayNode list()

        /** What /game answers. */
        ObjectNode game(String id, int from, int feed)
    }

`Web` holds the routes, the checks and the headers. `main` calls `start` with 8777 and 8796.

## 4. Behavior

### Starting

1. If `server.address` is anything but `127.0.0.1`, also when it is empty or comes from the environment, the app does not listen at all: `The viewer answers only this computer, so its address has to be 127.0.0.1, not "ADDRESS".`
2. If the folder has no `viewer.html`, or there is no script in it: `There is no usable viewer.html in FOLDER.`
3. If there is no finished game: `No recorded games yet. Play one with play.py first.`
4. It takes the first free port from 8777 to 8796, on 127.0.0.1. If another program takes that port before Spring does, it goes on with the next. If none is free: `Could not start the viewer.`
5. It prints the address with the newest game after the `#`, and opens it with `open` on a Mac and `xdg-open` elsewhere. If that fails, nothing is said, because the address is on the screen.

From spec 031 on, what case 3 says about a folder without finished games, and what case 5 says about the address with the newest game after the `#`, hold when no deck is given. From spec 037 on, cases 3 and 5 no longer apply.

In cases 1 to 4 the message goes to stderr, and the app ends with exit code 1. Neither Spring's banner nor its log lines are printed, except warnings and errors. No setting from the environment changes the port. Ctrl+C stops the app and frees the port.

`viewer.py` and this app can run at the same time. The second one gets the next port.

### Checks, in this order

| Check | Answer |
| --- | --- |
| The method is not `GET` or `POST` | 501 |
| The part of `Host` before the first `:` is not `127.0.0.1` or `localhost`, in lower case | 403 |
| The method is `POST` | 403, since there is nothing to start |
| `Sec-Fetch-Site` is `cross-site` and the path is not `/` | 403 |
| The path is not in the table of addresses | 404 |
| Something goes wrong while answering, such as a missing `ben.svg` | 500 |

From spec 037 on, the third row, and `{"launch": false}` for `/options`, hold when decks are given. Without decks, spec 037 says who may `POST`.

A refusal by one of these checks has a short plain text as its body. It never repeats anything from the request, and never shows an exception.

**The headers are set before the checks, by a Tomcat valve on the engine.** A filter is too late: Tomcat refuses a malformed request before any filter runs. In a trial, those answers had none of our headers with a filter and all of them with a valve. ADR 0005, part 5, says that one filter does the checks and sets the headers. The filter still does the checks. The new ADR 0006 records that the headers come from a valve, because only that reaches the ADR's own goal, "error pages included". The builder writes ADR 0006 with only that change. The owner agreed to it, and approving this spec accepts it. ADR 0005 stays as it is.

`TRACE` has to be allowed in Tomcat's connector, so that it reaches our check and gets 501.

### Finished games

- **The list** has the newest 200 folders in `games/` that hold a `replay.json.gz`. The order is by folder name with a `/` after it, compared by code point, the highest first. Folders that start with a dot are skipped.
- `winner`, `turns` and `label` come from `summary.json`, with their values unchanged. A missing one becomes `"?"`, `0` or `""`, and so do all three if the file is missing or unreadable.
- **A game** is the saved file with three changes: `frames` and `feed` are cut, and `live` is `false`. Other fields are passed on, also ones that this app does not know. The order of the fields stays, because the page sorts the card names and leaves equal ones in the order they came.
- `id` may hold letters, digits, `_` and `-`, from any alphabet, and is not `live`. Anything else that Tomcat lets through gets the empty answer, and no file is opened. So does a game that is not there, or a replay that is damaged, cut off or still being written.
- From spec 031 on, what is said here about `/game` for `live` and for a game that is still being played holds when no deck is given.
- `from` and `feed` count from 0. If the value is not only decimal digits, it is 0. A number past the end gives an empty list, also when it is too big for a Java `int` or `long`.
- In the query, the first value that is not empty counts. Without one, `id` is `live`, and the others are 0. `+` is a space. A `%` that is not followed by two hex digits does not cause an error.
- JSON is sent in ASCII, with `\u` for the rest, as Python does. A model's reason can hold half of an emoji, which is legal in the file but cannot be written as UTF-8.

### Where it differs from `viewer.py`

These are the only differences. The comparison in AC-1 allows them and nothing else.

| | `viewer.py` | This app |
| --- | --- | --- |
| Security headers on refusals and errors | None. It sends them only with 200. | All six |
| The text of a refusal, and its `Content-Type` | A small HTML page from Python, `text/html;charset=utf-8` | A short plain text, `text/plain;charset=utf-8`. Where Tomcat refuses by itself, its own small HTML page. |
| Requests that Tomcat finds malformed, such as `/../play.py`, `/%2e%2e/play.py`, a path with `%2f` or `\|`, no `Host`, `Host: a_b`, two `Host` lines, `Content-Length: x`, a `#`, or a query with a raw `\|`, `"`, `{`, `[`, `\` or `é` | 403 or 404, or 200 where it does not look at that part | 400, or 414 for a very long address |
| `//games`, `/games;x=1` | 200 | 404 |
| `Host: 127.0.0.1:x`, or a full `http://` address of another host in the request line | 200 | 400 |
| `from` or `feed` with more than 4300 digits | Drops the connection on newer Pythons, an empty list on 3.9 | An empty list, or 414 |
| A replay with broken compression, or without `frames` or `feed` | Drops the connection | The empty answer |
| A replay or a `summary.json` with `NaN` in it, which no browser can read | Passes it on | The empty answer, or the three defaults |
| A `summary.json` that is not an object | Drops the connection | The three defaults |
| A picture is missing | Drops the connection | 500 |
| Other requests that no browser sends, and files that no recorder writes | Its own answer | May differ, and Tomcat's own pages also have `Content-Language`. The app gives more in six cases only: a space or tab after `Host: 127.0.0.1`, `GET http://127.0.0.1:PORT` with no path, exactly 100 header lines, an empty line before the request, `Sec-Fetch-Site: cross-site` written over two lines, and a replay with other bytes after the compressed data. |
| `Server`, `Date`, `Connection`, `Content-Length`, `Transfer-Encoding`, the HTTP version, the space in `text/html; charset=utf-8`, the spaces in JSON | | May differ |

The page never sends any of the requests in rows 3 to 6. None of them is answered with more than `viewer.py` gives.

Three of these are the owner's decisions:

- **`viewer.py` keeps sending no security headers with its refusals.** They hold no game data, `viewer.py` goes away in step L, and the change would be a sixth code file.
- **400 or 414 is fine where Tomcat refuses a malformed request.** The app is stricter, never looser, and its refusal has all the headers. Exactly the same answers would need our own code in front of Tomcat's reading of requests.
- **The row for other requests and files is one row, and its six cases are accepted.** The list of such differences cannot be proved complete, so the row names the kind. In the six cases the host is still this computer, or the file is the person's own. `specs/blocked/024-finished-games-in-java.md` lists all that were found. Decided on 2026-12-26, in version 2.

### From then on

Until step L, a change to an answer of `viewer.py` for finished games is also made here. AC-1 fails until it is. Specs 011 and 017 need nothing here, in either order: 017 changes only the page, and what 011 adds to `/game` is only for live games.

### The gate

`tools/java_tests.py` runs `./gradlew test`, which also covers the new project, so `Makefile`, `speccheck.py` and the workflow stay as they are. The tests need no Forge and do not read `games/` or `runtime/`. The comparison needs `python3`, which `make verify` needs anyway.

In a trial the app started in under a second. The tests should add about 5 seconds to the gate when something changed. The limit of 30 seconds from spec 016 stays, and going over it is reported to the owner.

### Other files

- `.gitignore`: `/app/build/`. The line `/build/` covers only the top folder.
- `.idea/gradle.xml`: the module `$PROJECT_DIR$/app`, which IntelliJ would add by itself.
- `README.md`: under "The viewer", the command, and that it shows finished games only. Players can go on using `python3 viewer.py`.
- `CLAUDE.md`: the command.
- `docs/ARCHITECTURE.md`: rows for the new files, and that two programs can serve the page.
- `specs/003-gradle-build.md`, one version up from what `main` has then: "one project named `magic-table`" becomes the main project, with `app` described in this spec. The non-goal about plugins other than `java` and `idea` speaks of the main project only.
- `docs/adr/0006-headers-from-a-tomcat-valve.md`: as in "Checks" above.
- `docs/java-move.md`: row C says finished games only. A new row C2 after D: "The app also shows games that another program is playing", done when "A game started with `play.py --no-view` can be watched, and with a person in a seat the opponent's hand never reaches the app".

Expect about 280 lines of code in five files: `settings.gradle.kts`, `app/build.gradle.kts` and the three classes.

## 5. Acceptance criteria

The tests start the app inside JUnit, on a temporary folder with copies of `viewer.html` and the pictures and a few made-up games. They write requests to a socket, because Java's own HTTP client does not send a malformed path or a missing `Host`.

**The same as `viewer.py`**

- **AC-1** The same requests, sent to `viewer.py` and to this app on the same folder, get the same status, the same `Content-Type`, the same six headers and no other header, and the same body. JSON is compared after parsing, with the order of the fields. Only the differences in section 4 are allowed, each for the requests it names. The requests cover every address, every check in the order of the table, `from` and `feed` in the middle, at the end, past it and not a number, `id` empty, twice, with `%zz` and with `../..`, and each request named in the table of differences, except the one with 4300 digits, because its answer depends on the Python version, and those in the row for other requests and files. From spec 037 on, it compares with `viewer.py` and the launcher of `app.py`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameAnswers
- **AC-2** The games in that folder include a reason with accents, a long dash, an emoji and half an emoji, times such as `1.0` and `116.6`, an unknown field, a card list in an unusual order, a missing and a damaged `summary.json`, a damaged and a cut-off replay, and more than 200 games. `/games` and `/game` for each of them match, as in AC-1.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/SameAsPythonTest.java::sameGames

**Safety**

- **AC-3** The app listens on 127.0.0.1 and on no other address of the computer.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::thisComputerOnly
- **AC-4** `0.0.0.0`, `::`, `localhost` and an empty address are refused with the message in section 4, and nothing listens afterwards.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::otherAddressesRefused
- **AC-5** All six headers are on a 200, 400, 403, 404, 414, 500 and 501, once each, and `Access-Control-Allow-Origin` is on none.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::headersOnEveryAnswer
- **AC-6** The hash in the policy is that of the script in the page that was served, also for a page with another script.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::scriptIsPinned
- **AC-7** A 404 and a 500 repeat nothing from the request and name no class.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::refusalsSayLittle
- **AC-8** No source file of the app names a `forge.` class, and `forge.game.Game` and `ClaudeController` cannot be loaded.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::noForge

**Starting**

- **AC-9** With the first ports of a range taken, `start` uses the next one. With all of them taken, it gives the message. `main` uses 8777 to 8796.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::nextFreePort
- **AC-10** A folder without `viewer.html` gives its message. From spec 037 on, a folder without games opens the menu.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::nothingToShow

**Finished games**

- **AC-11** A replay with broken compression, without `frames`, or with `NaN` gives the empty answer, and a `summary.json` that is a list or has `NaN` in it gives the defaults.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/GamesTest.java::damagedFiles
- **AC-12** No `id` opens a file outside `games/`: `..`, `../x`, `/etc`, a zero byte and `live` give the empty answer, also when such a folder exists.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/GamesTest.java::staysInside

**The build**

- **AC-13** `app/build.gradle.kts` names exactly the libraries in section 3, and nothing from the main project. The four files are inputs of its tests.
  Check: tests/test_gradle.py::App.test_libraries_and_inputs
- **AC-14** `viewer.py` still passes its tests, and this spec changes neither it nor `viewer.html`.
  Check: tests/test_safety.py::Viewer.test_other_host_names_refused
  Check: manual: `git diff --stat main...spec/024-finished-games-in-java` does not list either file.
- **AC-15** It works by hand.
  Check: manual: run `./gradlew -q :app:run`. The browser opens the newest game. Play it, step, and pick another game from the list. The browser's console shows no error. Run `python3 viewer.py` in a second window: it gets the next port and shows the same game. Press Ctrl+C in the first window: the prompt returns with no Gradle error, and the address no longer answers.
- **AC-16** The gate keeps to its limit.
  Check: manual: run `make verify` twice with no benchmark running, change a comment in `Web.java`, and run it again. The last line says at most 30 s in runs 2 and 3.

## 6. Context files

- `viewer.py`: `Show.games`, `Show.fetch` and `serve`. This is what has to match.
- `docs/java-move.md`, "Where a port goes wrong quietly", and `docs/adr/0005-move-the-python-side-to-java.md`, parts 1 to 5.
- `specs/016-java-tests.md`: the JUnit setup and the time limit.
- `tests/test_safety.py`: `Viewer`, for what is tested today. To run `viewer.py` on another folder, set `viewer.H` before calling `serve`. Let that process end when its stdin closes, so that a stopped test leaves nothing running.
- `viewer.html`: `poll`, `list` and `options`, for what the page asks. Read only.

**Tried on 2026-12-25** with throwaway code on macOS, Java 21, Spring Boot 4.2.1 and Python 3.14. Not tried on Linux.

- Both servers got 39 requests, and the table of differences comes from that.
- With `server.address` set to 127.0.0.1 as a default and `SERVER_ADDRESS` empty in the environment, Spring listened on every interface. So the value has to be checked, not only given a default.
- Jackson 3 throws `JacksonException`, which is not an `IOException`, also for a file that is cut off.
- Tomcat 11's `getParameter` throws for `%zz`, `%00` and `%ff`. The query has to be read from `getQueryString`.
- Ctrl+C on `./gradlew -q :app:run` stopped the app in under a second. A second Gradle build ran while the app was up.

## 7. Open questions

None
