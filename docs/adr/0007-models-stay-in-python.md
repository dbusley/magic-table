# ADR 0007: Everything about models stays in Python

Date: 2026-12-27
Status: accepted

This replaces ADR 0005 in part. The section "What is left of ADR 0005" says which parts.

## Context

ADR 0005 moves everything a player runs to Java, the pilots included. Its reasons were one language for players, no parsed text, and a seat in the browser.

The prompts, the guardrails, the benchmarks and the tests on saved decisions are all in Python, and they change often. Porting the pilot means freezing it, writing it a second time and proving both equal, and no pilot plays better for it. Win probability and training may come later, and Python is the usual place for those.

Two of the three reasons do not need the port. A person can play in the browser from the `SeatView`. A Python pilot can read the same `SeatView` as JSON, and then it takes no text apart either.

## Decision

Everything about models stays in Python for good. Java has everything else. They meet at the seat's channel.

| Python | Java |
| --- | --- |
| The pilots: finding and asking a model, menus, guardrails, votes | The game's process, with Forge and the combat math (`facts`) |
| Prompts and help | The app and the page |
| Benchmarks and their statistics | A person's seat in the browser |
| Tests on saved decisions | Friends over a private network |
| The client for Claude agents, `table.py` and `seat.py` | The deck builder |
| Later: win probability and training | |

1. **The seat's channel is the border.** A pilot is a program with a port and a key. It will read the `SeatView` as JSON and send back an answer, as spec 038 describes. Until that is built it reads the text, as today.
2. **Playing without a model must never need Python.** Two of Forge's AIs, a person against Forge's AI, friends, replays and the deck builder work with Java 21 alone. If the app finds no Python, it says so, does not offer models, and does everything else.
3. **The app never talks to a model.** When a model has a seat, the app starts the Python pilot for that seat and gives it the key on stdin. Python also finds the models that the menu lists.
4. **Python keeps to the standard library.** Win probability and training get no exception here. A package needs an approved spec, like any other library.

`docs/java-move.md` has the steps.

## What is left of ADR 0005

| Part | Now |
| --- | --- |
| The decision to move everything a player runs, and to port the pilots | Replaced |
| 1. Spring Boot, 2. no Forge on the app's classpath, 5. the address and the checks | In force, with ADR 0006 |
| 3. `SeatView` | In force. The pilots that read it are in Python. |
| 4. Spring stays at the edges | In force for the app. There are no pilots or statistics in it. |
| 6. `runtime.zip` stays a separate file, and our classes move out of it | In force. The move is no longer tied to removing the Python app. The Python side starts games too, so it has to find the new jar as well. |
| 7. `table` and `seat` as Java commands | Replaced. `table.py` and `seat.py` stay. |
| 8. The harness stays in Python | In force |
| Changes to the rules | Replaced by those below |

## Consequences

Easier:

- The pilot is never frozen. Prompts and help can change at any time.
- No second pilot has to be written and proved equal. Eight steps of the plan are dropped: E to K, and N.
- Work on models and work on the app can go on side by side.

Harder:

- **Two languages for good.** Whoever wants a model in a seat needs Python 3.9 or newer next to Java 21. The ZIP for players has to hold the pilot's Python files.
- **The channel is a contract between two programs.** A change to the `SeatView` can break a pilot, so tests on both sides have to read the same saved views.
- **Two programs start and record games for good**, the app and `play.py`, which plays the benchmarks. A change to the files of a game is made in both.
- **The text stays** for Claude agents, for a person at the command line and for the saved transcripts. So debt 3 ends for the models, but `ClaudeController` goes on printing.

We would change our minds if starting Python from the app proves unreliable on players' computers, or if almost nobody who wants a model has Python.

## Changes to the rules

`INTENT.md`, principle 6, becomes:

> 6. **Few parts.** Java 21, one Spring Boot app, one process per game, one web page, and Python for everything about models. No database server, accounts or cloud. Every other library needs an approved spec, and Python uses the standard library only. Playing without a model needs neither Python nor Gradle. A model in a seat needs Python.

"No database" became "No database server": a local SQLite index that can be rebuilt from the files is allowed (backlog item 40).

`AGENT_PROTOCOL.md`, rule 6: "Playing must work with Java 21 alone" becomes "Playing without a model must work with Java 21 alone".

This is the goal, and the steps lead there. Until the app unpacks `runtime.zip` itself and has the menu, playing still needs Python.
