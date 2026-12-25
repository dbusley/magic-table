# ADR 0005: Move the Python side to Java 21 and Spring Boot

Date: 2026-12-24
Status: proposed

## Context

The pilots are in Python and the engine is in Java. Between them is printed text: `ClaudeController` writes it and `play.py` takes it apart with regular expressions, so a change to one can quietly break the other (debt 3). The combat math has no automated test (debt 2). Playing a seat in the browser would add a third reader of the same text.

Some things are fixed. Players need only Java 21: no Python, database, accounts or cloud. Forge keeps global state, so each game needs its own process.

## Decision

Move everything a player runs to Java 21. One Spring Boot app serves the viewer, runs the pilots and starts one plain Java process per game. The game's process first learns to send objects next to its text, and a person can play a seat in the browser from those. Then the pilots are ported as they are, text parsing included, and proved equal. Only after that do they read the objects too, and the text goes. `docs/java-move.md` has the steps.

The parts of that decision:

1. **Spring Boot 4.2.1**, the current stable version on 2026-12-24. It needs Java 17 or newer and Gradle 8.14 or newer, and we have 21 and 9.9.4. The 4.2 line gets free updates until 2027-12-31. Check again when the app is first built.
2. **The app never has Forge on its classpath.** It is a separate Gradle project. Forge stays in the game's own process, which has no Spring in it. A test fails if app code names a `forge.` class or can load one.
3. **Pilots get a `SeatView`**: plain Java records with public information and the seat's own hand. The game's process builds it and sends it as JSON. A test changes the cards in the opponent's hand, keeps their number, and expects the same `SeatView`.
4. **Spring stays at the edges**: web requests, JSON, settings, start and stop. Pilots, guardrails and statistics are plain classes that do not import Spring.
5. **The server listens on 127.0.0.1 by default**, and a test checks that, because Spring listens on every interface unless told not to. The address is a setting, not fixed in code. Until item 20 of the backlog in `specs/README.md` (friends over a private network) is done and has its own ADR, any other address is refused with a clear message, and a test checks that too. One small filter does the Host, Origin, fetch-site and header checks and sets the CSP for every answer, error pages included. No Spring Security.
6. **`runtime.zip` stays a separate file.** The app unpacks it with the same checks as `runtime.py`. Near the end our two classes move out of it into a jar of their own. Three patched Forge files name `ClaudeController`, so they get a small interface to use instead. After that, only a change to Forge itself needs a new `runtime.zip`, which removes most of debt 1.
7. **`table.py` and `seat.py` become the commands `table` and `seat`** of the same jar, with the same output, so `PILOT.md` only changes its command. They run without starting Spring.
8. **The harness stays in Python.** `speccheck.py`, `sync_patch.py` and `build_runtime.py` are for people who change the code. They work, start at once and need nothing installed. Porting them gives players nothing.

## What Spring gives us over plain Java

| Part | What Spring adds | Worth it? |
| --- | --- | --- |
| JSON in and out | Jackson, already set up. Java has no JSON library, and we read model replies, replays and menu requests. | Yes, though Jackson alone would do |
| Web server | Routes, input checks and tests without a real socket. `viewer.py` does the same job today in about 100 lines. | A little now, more for the browser seat |
| Browser seat | Pushing updates to a page, sessions, clean shutdown | Yes. This is the best reason |
| Packaging | One jar that runs with `java -jar` | Yes, though a Gradle plugin could do it |
| Security checks | Our rules are unusual, so we write the filter either way | Not much |
| Starting and watching games | `ProcessBuilder` and threads are plain Java | Not much |
| Pilots, guardrails, combat math, statistics | Nothing | No |
| The game's own process | Nothing, and it would mix Forge's jars with Spring's | No |

Without the browser seat, plain Java and Jackson would be enough. Because Spring stays at the edges, leaving it later means rewriting the web layer and not the pilots.

## Consequences

Easier: one language for players, objects in place of parsed text, unit tests for the pilots and the math, and a base for the browser seat.

Harder:

- **Two pilots exist for a while.** Specs 005 and 006 are measured first. Python's pilot is frozen from the first pilot step until Java takes over. New help and prompt changes in that time have to wait, or be built twice.
- **More libraries.** Five jars become many more. Each one shipped needs a line in `THIRD-PARTY.md`, and Spring Boot needs an upgrade about once a year.
- **`make verify` will need a JDK 21, and a network the first time.** Today it needs neither.
- **The app is a built file.** Players get it as a ZIP on GitHub Releases. Once the Python app is gone, a git clone has to be built before it runs.

We would change our minds if Java cannot produce the same prompts, or if the app takes long enough to start that opening a game no longer feels quick.

## Proposed changes to the rules

Nothing below is in force. The owner makes these edits when accepting this ADR.

`INTENT.md`, principle 6, becomes:

> 6. **Few parts.** Java 21, one Spring Boot app, one process per game, one web page. No database, accounts or cloud. Every other library needs an approved spec. Python only checks and builds the repository. Players need neither Python nor Gradle.

`AGENT_PROTOCOL.md`, rule 6, becomes:

> 6. **Add no dependencies.** Python uses the standard library only. Java uses the libraries listed in the Gradle build files, at those versions. Adding or upgrading one needs an approved spec, Spring Boot included. Playing must work with Java 21 alone. `make verify` may use Gradle and a JDK 21.

Until the Python app is removed, playing still needs Python, and that code keeps to the standard library.

## Sources for the version

Read on 2026-12-24: [Maven Central](https://repo1.maven.org/maven2/org/springframework/boot/spring-boot/maven-metadata.xml), [system requirements](https://docs.spring.io/spring-boot/system-requirements.html) (written for 4.2.0), [support dates](https://endoflife.date/spring-boot).
