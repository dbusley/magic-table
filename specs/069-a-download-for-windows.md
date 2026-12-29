---
id: "069-a-download-for-windows"
title: "A download for Windows with Java included"
version: 1
status: draft
depends_on:
  - "055-small-fixes-and-a-double-click"
  - "056-card-pictures"
  - "061-a-deck-builder-on-the-page"
  - "062-play-with-a-commander-in-the-browser"
produces:
  - ".github/workflows/windows.yml"
  - "tools/check_app.py"
  - "tests/test_download.py"
touches:
  - "app/build.gradle.kts"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Pilots.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "specs/README.md"
---

# Spec 069: A download for Windows with Java included

## 1. Purpose

A friend of the owner wanted to try Magic Table and gave up: they had none of the things it needs, and did not know what those are. They use Windows, where the project has never been tested.

After this spec, a player on Windows downloads one file from GitHub, opens it, and plays Forge's AI in the browser. They install no Java, no Python and no Git. It serves "start a game from the browser in under a minute" in `INTENT.md`, for people who do not build software.

It is the first half of "Players get the app as a download" in `docs/java-move.md`. The Mac follows in a spec of its own.

**Not needed to join a friend's game.** Whoever only takes a friend's seat needs Tailscale and a browser, as the README says.

## 2. Non-goals

- A download for the Mac or for Linux. Those go on as today.
- Local models, the coach and cloud models in the download. They need Python, and Windows needs work of its own for it. The menu says so.
- Being the host of a game with a friend, from the download.
- Updates that install themselves, or a message that a new version exists. The app does not ask the internet for it.
- An icon in the notification area, a window of its own in place of the browser, or a start with Windows.
- Signing (open question 2), the Microsoft Store, and package managers.
- Running `make verify` on Windows, or developing there.
- A Windows on ARM version, and Windows before 10.
- Deleting a player's decks and games when the app is removed.

## 3. Interfaces

### The file

`Magic-Table-VERSION-windows.exe`, on the page GitHub Releases, such as `Magic-Table-1.0.0-windows.exe`. `VERSION` is three numbers with dots, each 0 to 255. Beside it is `Magic-Table-VERSION-windows.exe.sha256`, one line as `sha256sum` writes it.

### Gradle

    ./gradlew :app:windowsApp -PappVersion=1.0.0         the folder, app/build/windows/Magic Table/
    ./gradlew :app:windowsInstaller -PappVersion=1.0.0   the file, app/build/windows/

Both run the `jpackage` of the JDK 21 toolchain. No Gradle plugin is added. On another system than Windows both fail with `The Windows download can only be built on Windows.` Without `appVersion`, or with one of another form, they fail with `Give the version as -PappVersion=1.0.0.`

### `tools/check_app.py`

    python tools/check_app.py EXE

Starts the app at the path `EXE`, plays one game between two of Forge's AIs through its web server, and stops the app. Standard library only. It exits with 0 and prints `The app works: Ada won.` or the same with `Ben`, or it exits with 1 and one line that says what is wrong.

### `ViewerApp.java`

    static List<String> opener(String os, String url)

The command that opens the browser, for the value of `os.name`:

| `os` begins with | Command |
| --- | --- |
| `Mac` | `open`, url |
| `Windows` | `rundll32`, `url.dll,FileProtocolHandler`, url |
| anything else | `xdg-open`, url |

### `Pilots.java`

On Windows, `missing()` returns this, and nothing looks for Python:

    Local models do not work on Windows yet. Forge's AI plays without them.

## 4. Behavior

### What a player does

1. They open the page of the latest release from a link near the top of the README, and download the file.
2. They open it. Windows warns about an unknown publisher (open question 2). The README shows what the warning says and what to press.
3. It installs for this one person, without an administrator's password, into `%LOCALAPPDATA%\Magic Table`. There is an entry `Magic Table` in the Start menu and on the desktop.
4. They start it. A window with text opens, as on a Mac, with these lines, and the browser shows the New game window:

       Watch it here: http://127.0.0.1:8777/
       Press Ctrl+C to stop.

5. To stop, they close that window. A running game stops too.

### What is in it

- The app and its libraries, and a Java 21 of its own. The app starts further Java processes for games and deck checks, so this Java needs `java.exe`. `jpackage` leaves it out unless told otherwise, so `--jlink-options` is given without `--strip-native-commands`.
- `viewer.html`, `ada.svg`, `ben.svg` and the decks of the repository: `decks/*.txt`, `decks/brawl/` and `decks/commander/`.
- `runtime/` as it is in `runtime.zip`, unpacked when the download is built, and without `runtime.zip` itself. `Engine.ready` accepts that today.
- `LICENSE`, `THIRD-PARTY.md`, `licenses/`, the licence files of Java (`legal/`), and `SOURCE.txt`, with the address of this repository, the commit it was built from, and Forge's address and commit from `runtime.zip`. The code is under GPL-3.0, so whoever gets the program has to be able to get its source.
- No Python file, no game, no picture of a card, no deck of a player and no path of the computer that built it.

### Where a player's files go

`games/`, `pictures/` and `decks/mine/` are made beside the shipped files, in the folder that the app gets with `--folder=`. Installing for one person makes that folder writable.

- **A newer version** replaces the shipped files and leaves the player's own. It is the same installer. It is marked as an update of the older one by a fixed `--win-upgrade-uuid`, which must never change.
- **A deck the player changed among the shipped ones**, such as `decks\red.txt`, may be replaced. The README says to save own decks in the builder, which puts them into `decks\mine\`.
- **Removing the app** leaves `games\`, `pictures\` and `decks\mine\`. The README says where they are.

### When something goes wrong

| What | What the player sees |
| --- | --- |
| The app is started twice | The second one takes the next free port, as today. |
| The browser does not open | The address is in the window. |
| The window is closed during a game | The game's process ends too, within 10 seconds, and its folder says that the game was stopped, as with Ctrl+C on a Mac. |
| The app cannot start | The window stays open with the reason until a key is pressed. Without that it would close before anybody can read it. |
| The computer has less memory than a game needs | As today: the game is void and the page says why. |

### Building it on GitHub

`windows.yml` runs on `windows-2022` by hand (`workflow_dispatch`, with the version as input) and for a tag `vVERSION`. It does not run for pull requests, and it does not touch `verify.yml`.

1. `actions/checkout`, `setup-java` with Temurin 21 and `setup-python`, as in `verify.yml`.
2. `windowsApp`, then `tools/check_app.py` with the program in that folder.
3. `windowsInstaller`. Install the file silently, run `check_app.py` with the installed program, and remove it silently.
4. Keep the file and its checksum as a build artifact for 14 days.
5. For a tag only: a second job makes a **draft** release with both files. Only this job has `contents: write`, and it runs no code of the project.

The owner looks at the draft and publishes it. No agent makes a tag or publishes a release without being asked.

The app of the workflow gets `--no-browser` and `--pictures=no`, so Scryfall is not asked.

### To be tried before approval

Nothing of this has been tried on Windows. These decide whether the plan holds, and one run on GitHub with throwaway code answers all of them:

- `windows-2022` has the WiX Toolset 3, which `jpackage` of Java 21 needs for an installer.
- The token `$APPDIR` works in `--arguments "--folder=$APPDIR"`, also with the space in `Magic Table`.
- `ProcessBuilder` starts `java` by its full path without `.exe`.
- Closing the window runs the app's shutdown hook, and the game's process ends.
- Forge finds its card data by paths with a backslash, and a whole game ends with a winner.
- `Files.move` with `ATOMIC_MOVE` replaces a file that is there, for decks and pictures.
- How large the file is. `runtime/` alone is 164 MB unpacked and 30 MB packed.

### Other files

- `README.md`: a section "Download for Windows" before "Install", with the link, the warning, where the files are, and how to remove the app. "Windows is not" tested is corrected to what was tested.
- `docs/ARCHITECTURE.md`: the workflow, the two tasks and the folder of the installed app.
- `docs/java-move.md`: "Settled by the owner", point 1: on Windows it is an installer.
- `specs/README.md`: a backlog item for the Mac, one for models on Windows, and one for hosting a friend there.

**Size.** About 200 lines in five code files: 70 in `app/build.gradle.kts`, 60 in `windows.yml`, 50 in `check_app.py`, 15 in `ViewerApp` and 5 in `Pilots`.

## 5. Acceptance criteria

- **AC-1** `opener` gives the three commands of the table, for `Mac OS X`, `Windows 11`, `Windows Server 2022` and `Linux`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::opensTheBrowserOnEachSystem
- **AC-2** On Windows, `missing()` gives its sentence, and no program is started to look for Python. On a Mac and on Linux nothing changes.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java::noModelsOnWindows
- **AC-3** A start that fails on Windows waits for a key before the window closes. Elsewhere, and with `--no-browser`, it does not wait.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::aFailedStartCanBeRead
- **AC-4** The two Gradle tasks refuse another system, a missing version and a version of another form, each with its sentence. The upgrade id is a fixed value in the build file.
  Check: tests/test_download.py::Build.test_tasks_and_version
- **AC-5** The list of files that go into the download has everything under "What is in it", and none of `games/`, `pictures/`, `decks/mine/`, `runtime.zip` and `*.py`.
  Check: tests/test_download.py::Build.test_what_is_in_it
- **AC-6** `windows.yml` does not run for pull requests. Only the job for the release may write, it runs no code of the project, and it makes a draft. No action is used that `verify.yml` does not use, apart from the two of GitHub that keep and fetch build artifacts.
  Check: tests/test_download.py::Workflow.test_only_the_release_job_may_write
- **AC-7** Against a stand-in app, `check_app.py` exits with 0 after a game with a winner. It exits with 1, with its reason, after a void game, for an app that ends early, for one that never answers, and for one whose game's process is still there after the app was stopped. In every case it leaves no process behind.
  Check: tests/test_download.py::CheckApp.test_verdicts
- **AC-8** The workflow passes on GitHub with version `0.0.1`: the app in its folder and the installed one each play a game with a winner.
  Check: manual: run the workflow by hand on the branch and read its log. Look into the artifact for a path of the build computer, and for `java.exe` in the app's own Java.
- **AC-9** It works for a player.
  Check: manual: on a Windows computer without Java, download the artifact in a browser, open it, and follow only the README. Play a game as `Me`, save an own deck, and close the window during a second game: Task Manager shows no `java.exe` and no `Magic Table` 10 seconds later. Write down every step that was wrong or missing, and what each warning said.
- **AC-10** An update keeps a player's files.
  Check: manual: build `0.0.2`, install it over `0.0.1`, and find the own deck, the finished game and the pictures. Remove the app: these three folders are still there, and the Start menu entry is gone.

## 6. Context files

- `docs/java-move.md`: "Settled by the owner", and `docs/adr/0005-move-the-python-side-to-java.md`, which says that the app is a built file.
- `Engine.java`: `ready`, `java` and `start`. `ViewerApp.java`: `main`, `endWithTheApp` and `open`. `Pilots.java`: `python` and `missing`.
- `magic-table-java.command`: what a start does today on a Mac.
- `app/build.gradle.kts`, `tools/build_runtime.py` for what `runtime.zip` holds, and `.github/workflows/verify.yml`.
- The manual page of `jpackage` for Java 21.

## 7. Open questions

1. **An installer, or a ZIP?** `docs/java-move.md` has settled on a ZIP. A ZIP needs no WiX to build and changes nothing on the computer. But the player has to unpack it first, starting the program inside a closed ZIP does not work, and a newer version is a new folder without the old decks and games. Suggestion: an installer on Windows. If WiX turns out to be missing or broken, come back to the ZIP.
2. **Is an unsigned file good enough for the start?** Windows warns about an unknown publisher, and some computers with stricter settings may refuse the file altogether. A certificate costs money or needs an application: the SignPath Foundation signs open-source projects for free, but it decides whom it accepts, and it would be named as the publisher. Suggestion: start unsigned, for friends, with the warning explained in the README. Apply for signing before the link is shared more widely.
3. **May the download come without models?** They are what the project is about, but they need Python and a model server, which a player who wants "download now" does not have. Suggestion: yes. The download is for playing Forge's AI, with the decks of the repository and own ones, and models on Windows get a spec of their own.
4. **Is a text window all right as the sign that the app runs?** Without it, nothing on the screen shows that the app is still running after the browser is closed, and nothing stops it. An icon in the notification area would be nicer, but it is more code and new kinds of faults. Suggestion: the text window for now.
5. **Which version number comes first?** Suggestion: `1.0.0` for the first one that a friend gets. The trials before it are `0.0.x` and are never published.
