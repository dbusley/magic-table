# Magic Table

Two pilots play Magic in the Forge rules engine on this computer. A pilot is a local model, Forge's AI, a Claude agent or a person.

@AGENT_PROTOCOL.md

## Read when you need it

- `INTENT.md`: why this exists and what it will not do. Read before proposing features.
- `docs/ARCHITECTURE.md`: processes, protocol, data, known debts. Read before touching more than one file.
- `specs/README.md`: how specs work, and the backlog. `specs/000-baseline.md` is what the code promises today.
- `docs/adr/`: decisions already made. Do not reopen one without a new ADR.
- `PILOT.md`: the brief for a Claude agent *playing* a seat. It is not for coding.

## Commands

    make verify      # the gate: compile, shell syntax, specs, tests. Needs a JDK 21, and a network the first time. Never touches runtime/. Seconds.
    make verify-text # only the checks that read specs and docs. make approve and make drop use it. It does not replace make verify.
    make smoke       # one real AI-vs-AI game. Needs Java 21. About a minute. Exits 0 even if the game is void, so read the output.
    make java        # recompile the five Java files into runtime/ and sync the patch. Needs JAVA_HOME at a JDK 21.
    make runtime     # rebuild runtime.zip, fetching Forge. Needed before committing Java changes, see below.
    make runtime FORGE=/path/to/forge    # the same, from your own checkout
    make finish SPEC=NNN    # only after the owner merged the spec's pull request: mark it implemented, delete its branch and worktree.
    make approve SPEC=NNN   # merge a draft's docs/ branch if need be, ask about its open questions, approve on main and push. Only the owner runs it.
    make drop SPEC=NNN BECAUSE='...'    # drop a draft on main with the reason, commit and push. Only the owner runs it.
    python3 app.py   # the browser menu
    ./gradlew -q :app:run    # the Java app: the menu, where a person plays Forge's AI in the browser, finished games and sets of games. Needs JAVA_HOME at a JDK 21.
    ./gradlew -q :app:run --args="--deck-a=red --deck-b=auras"    # one game between two of Forge's AIs, shown live. Needs runtime/ unpacked.
    ./gradlew -q :app:run --args="--friends=https://my-computer.tail1234.ts.net"    # the menu, where a seat can be a friend's, through Tailscale Serve. README, "Play with a friend".
    ./gradlew -q :app:run --args="--format=brawl --deck-a=torbran --deck-b=torbran"    # the same in Brawl or commander, with decks from decks/brawl/ or decks/commander/.

## Rules that are easy to break

- **Hidden information.** A seat is told public information and its own hand, nothing more. In a game with a person, the live viewer, the live feed and `--show` must not reveal the opponent's hand or reasoning.
- **Servers bind to 127.0.0.1 only.** Friends come in through Tailscale Serve, to a port of their own that is on 127.0.0.1 too and off by default (ADR 0008). `viewer.html` runs under a CSP that pins its one script by hash. Build page content with `textContent`, never from HTML strings: model output is untrusted. POSTs need the `X-Magic-Table` header.
- **Models are Python, everything else a player uses is Java** (ADR 0007). Do not port pilots, prompts, help or benchmarks to Java, and do not call a model from the app. Playing without a model must never need Python. Until the steps in `docs/java-move.md` are built, it still does.
- **Python 3.9 to 3.13, standard library only**, except `training/model.py` (spec 048). Shell scripts must run on macOS bash 3.2.
- **A Java change touches four things:** the source, `runtime/`, `src/forge-changes.patch`, and `runtime.zip`. `make java` does the first three. A test compares source and patch. **Nothing catches a stale `runtime.zip`**, so rebuild it yourself. The one exception: an approved spec may leave the rebuild to a later spec, if it says so.
- **The table is five Java files:** `ClaudeController.java`, `Duel.java`, `SeatView.java`, `OpenLog.java` and `DeckCheck.java`. Only the controller is in the patch. The app compiles `OpenLog.java` too, so it must not import Forge or Spring.
- **Never commit** `runtime/`, `games/`, keys, or paths from your own computer. The repository is public. The one place for a copied transcript from `games/` is `tests/prompts/`.
- **Saved prompts** must not change unless an approved spec changes prompts, menus or help. See `tests/prompts/README.md`.

## Traps

- Every prompt has a decision number, and a command with an old one is rejected. This exists because pilots kept ending a turn they had not read. Do not work around it.
- `ok` lets the opponent's spell resolve. `pass` passes with an empty stack. `next` goes to combat. `turn` ends the turn.
- A pilot cannot respond to its own spell while it is on top of the stack.
- Models see menus numbered from 1. Inside `play.py` they are numbered from 0. `Seat.zero` converts.
- The engine sometimes refuses a spell it offered, usually one with extra costs. The seat stops offering it for that turn.
- Attackers with menace need two blockers, so the menu must not offer a single one.
- Superior Spider-Man can copy another copy of himself forever if a pilot keeps saying yes. That overflows the stack. For a model, `Seat.fresh` takes `yes` off after three times with no change. A Claude agent at `seat.py` has no such guard.
- LM Studio may load a model with a small context. Prompts reach about 14,000 characters. `Model.warm` asks for 16,384 tokens, but only `app.py` calls it. Running `play.py`, set the context when you load the model.

## Testing with a real model

Play a game, then read `games/*/decisions-Ada.txt`. It has every choice, the reason given, and every reply that could not be used. `summary.json` counts them. The `T7` in a decisions file is Forge's number. A stand-in server that picks at random proves the plumbing, not the play.

## Style

Java is formatted with google-java-format, as set up in IntelliJ. Python is formatted with `ruff format --line-length 100 --config "format.quote-style='preserve'"`. Elsewhere, match the code around you. Few comments, and comments that say why. Docs and user-facing text use short, plain sentences and no em dashes. In text for people, a turn is a player's own, such as 'Ada's turn 3'. Forge's running number stays in files and prompts.
