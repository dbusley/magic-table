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
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Shipped.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ShippedTest.java"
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
- Local models, the coach and cloud models in the download. The download is for playing Forge's AI. They need Python, and Windows needs work of its own for it. The menu says so.
- Being the host of a game with a friend, from the download.
- Updates that install themselves, or a message that a new version exists. The app does not ask the internet for it.
- An icon in the notification area, a window of its own in place of the browser, or a start with Windows.
- Signing, the Microsoft Store, and package managers. The first versions are unsigned and meant for friends. Before the link is shared more widely, the owner asks for signing, for example at the SignPath Foundation.
- Running `make verify` on Windows, or developing there.
- A Windows on ARM version, and Windows before 10.
- Deleting a player's decks and games when the app is removed.

## 3. Interfaces

### The file

`Magic-Table-VERSION-windows.exe`, on the page GitHub Releases, such as `Magic-Table-1.0.0-windows.exe`. `VERSION` is three numbers with dots, each 0 to 255. The first one that a friend gets is `1.0.0`. The trials before it are `0.0.x` and are never published. Beside it is `Magic-Table-VERSION-windows.exe.sha256`, one line as `sha256sum` writes it.

### Gradle

    ./gradlew :app:windowsApp -PappVersion=1.0.0         the folder, app/build/windows/Magic Table/
    ./gradlew :app:windowsInstaller -PappVersion=1.0.0   the file, app/build/windows/

Both run the `jpackage` of the JDK 21 toolchain. No Gradle plugin is added. On another system than Windows both fail with `The Windows download can only be built on Windows.` Without `appVersion`, or with one of another form, they fail with `Give the version as -PappVersion=1.0.0.`

### `tools/check_app.py`

    python tools/check_app.py EXE

Starts the app at the path `EXE`, plays one game between two of Forge's AIs through its web server, and stops the app. Standard library only. It exits with 0 and prints `The app works: Ada won.` or the same with `Ben`, or it exits with 1 and one line that says what is wrong.

### `ViewerApp.java`

One new option, `--from=FOLDER`: the folder with the shipped files. The app then brings its own folder in step with it before it does anything else. With `--from` and without `--folder`, its own folder is `%LOCALAPPDATA%\Magic Table Files`. Without `--from` nothing changes.

    static List<String> opener(String os, String url)

The command that opens the browser, for the value of `os.name`:

| `os` begins with | Command |
| --- | --- |
| `Mac` | `open`, url |
| `Windows` | `rundll32`, `url.dll,FileProtocolHandler`, url |
| anything else | `xdg-open`, url |

### `Shipped.java`

    /** Brings the shipped files of `from` into `folder`. What a player made there stays. */
    static void into(Path from, Path folder, Consumer<String> say) throws IOException

### `Pilots.java`

On Windows, `missing()` returns this, and nothing looks for Python:

    Local models do not work on Windows yet. Forge's AI plays without them.

## 4. Behavior

### What a player does

1. They open the page of the latest release from a link near the top of the README, and download the file.
2. They open it. Windows may warn about an unknown publisher, because the file is not signed. The README shows what the warning says and what to press.
3. It installs for this one person, without an administrator's password, into `%LOCALAPPDATA%\Magic Table`. There is an entry `Magic Table` in the Start menu and on the desktop.
4. They start it. A window with text opens, as on a Mac, with these lines, and the browser shows the New game window. The first line is there only at the first start, and at the first one after an update:

       Unpacking the cards. This takes about a minute, and only this once.
       Watch it here: http://127.0.0.1:8777/
       Press Ctrl+C to stop.

5. To stop, they close that window. A running game stops too.

### What is in it

- The app and its libraries, and a Java 21 of its own. The app starts further Java processes for games and deck checks, so this Java needs `java.exe`. `jpackage` leaves it out unless told otherwise, so `--jlink-options` is given without `--strip-native-commands`.
- `viewer.html`, `ada.svg`, `ben.svg` and the decks of the repository: `decks/*.txt`, `decks/brawl/` and `decks/commander/`.
- `runtime.zip` as it is, not unpacked. It holds 37,802 files. With all of them in the installer, `jpackage` had not finished after 20 minutes. With the one file it takes half a minute. It also keeps Forge's jars off the app's class path: `jpackage` puts every jar below its input folder there.
- `LICENSE`, `THIRD-PARTY.md`, `licenses/`, the licence files of Java (`legal/`), and `SOURCE.txt`, with the address of this repository, the commit it was built from, and Forge's address and commit from `runtime.zip`. The code is under GPL-3.0, so whoever gets the program has to be able to get its source.
- No Python file, no game, no picture of a card, no deck of a player and no path of the computer that built it.

### Where a player's files go

The installer clears its whole folder when it installs a newer version. In the trial an own deck and a game in it were gone. So the app does not work there. The shipped files are in `%LOCALAPPDATA%\Magic Table\app`, and the launcher passes that folder with `--from=$APPDIR`. The app works in `%LOCALAPPDATA%\Magic Table Files`, with `runtime\`, `decks\`, `games\` and `pictures\`.

`Shipped.into` does this at each start:

1. If the SHA-256 of the shipped `runtime.zip` is not the one in `runtime\.stamp`, it says the line about unpacking, unpacks into `runtime.new`, writes the stamp there, and puts that folder in the place of `runtime`. A start that is broken off leaves no half-filled `runtime`, and the next one begins again. A name in the archive that leads out of the folder is refused.
2. It copies `viewer.html`, the two pictures and the decks of the repository, where they are missing or differ.
3. It never writes or deletes anything in `games\`, `pictures\` and `decks\mine\`.

- **A newer version** is the same installer. It is marked as an update of the older one by a fixed `--win-upgrade-uuid`, which must never change.
- **A deck the player changed among the shipped ones**, such as `decks\red.txt`, is replaced. The README says to save own decks in the builder, which puts them into `decks\mine\`.
- **Removing the app** leaves `Magic Table Files`. The README says where it is and that it can be deleted.

### When something goes wrong

| What | What the player sees |
| --- | --- |
| The app is started twice | The second one takes the next free port, as today. |
| An older version still runs while a new one starts for the first time | `Magic Table is still running. Close its window and start it again.` |
| The disk is full while unpacking | The window stays open with the reason. The next start begins again. |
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

`check_app.py` starts the program with `--from=`, a new empty `--folder=`, `--no-browser` and `--pictures=no`, so Scryfall is not asked. Arguments of the caller replace all of those that the package holds, so `--from=` has to be given again.

### What was tried

On `windows-2022` at GitHub on 2026-12-29, with throwaway code that is not in the repository:

- WiX 3.14 is there. The installer is 102 MB and takes half a minute to build. The program folder is 210 MB, of which Java is 159 MB.
- Installed silently for one person it took 5 seconds, needed no administrator, and played a whole game. It makes the entries in the Start menu and on the desktop. The one in the Start menu was in a folder `Unknown`, so `--win-menu-group "Magic Table"` is given.
- Unpacking `runtime.zip` took 29 to 43 seconds, with Python.
- `$APPDIR` works in `--arguments`, also with the space in the name. `java` is started by its path without `.exe`. Forge finds its cards, and whole games in Constructed and Brawl had a winner.
- When the window was closed during a game, no process was left after 0.6 seconds. After the app was killed, none after 2 seconds. The folder of the game had no `summary.json` then, so the app does not write that the game was stopped. This spec asks for that.
- `ATOMIC_MOVE` replaces a file that is there. An own deck was checked and saved.
- An update deleted the files in the program folder, which is why this spec has a second folder. It took 148 seconds, because it cleared the 37,802 unpacked files. With them elsewhere it should take seconds.

**Not tried:** `Shipped.java`, the second folder, removing the app, the warning about the publisher, and any Windows computer of a person.

### Other files

- `README.md`: a section "Download for Windows" before "Install", with the link, the warning, where the files are, and how to remove the app. "Windows is not" tested is corrected to what was tested.
- `docs/ARCHITECTURE.md`: the workflow, the two tasks and the folder of the installed app.
- `docs/java-move.md`: "Settled by the owner", point 1: on Windows it is an installer.
- `specs/README.md`: a backlog item for the Mac, one for models on Windows, and one for hosting a friend there.

**Size.** About 300 lines in six code files: 70 in `app/build.gradle.kts`, 60 in `windows.yml`, 60 in `check_app.py`, 80 in `Shipped`, 25 in `ViewerApp` and 5 in `Pilots`.

## 5. Acceptance criteria

- **AC-1** `opener` gives the three commands of the table, for `Mac OS X`, `Windows 11`, `Windows Server 2022` and `Linux`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::opensTheBrowserOnEachSystem
- **AC-2** On Windows, `missing()` gives its sentence, and no program is started to look for Python. On a Mac and on Linux nothing changes.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/PilotsTest.java::noModelsOnWindows
- **AC-3** A start that fails on Windows waits for a key before the window closes. Elsewhere, and with `--no-browser`, it does not wait.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::aFailedStartCanBeRead
- **AC-4** The two Gradle tasks refuse another system, a missing version and a version of another form, each with its sentence. The upgrade id is a fixed value in the build file.
  Check: tests/test_download.py::Build.test_tasks_and_version
- **AC-5** The list of files that go into the download has everything under "What is in it", `runtime.zip` included, and none of `runtime/`, `games/`, `pictures/`, `decks/mine/` and `*.py`.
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
  Check: manual: build `0.0.2`, install it over `0.0.1`, and start it. The own deck, the finished game and the pictures are still there. Remove the app: `Magic Table Files` is still there with the three, and the entries in the Start menu and on the desktop are gone.
- **AC-11** `Shipped.into` fills an empty folder. A second time it changes nothing and says nothing. With a new `runtime.zip` and a changed deck it replaces both, and leaves files in `games`, `pictures` and `decks/mine` as they were, byte for byte.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ShippedTest.java::keepsWhatThePlayerMade
- **AC-12** After a start that was broken off while unpacking, the next one ends with a whole `runtime`. An archive with a name that leads out of the folder is refused, and nothing is written outside.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ShippedTest.java::neverLeavesHalfARuntime
- **AC-13** `--from` without `--folder` uses `Magic Table Files` below `LOCALAPPDATA`. With `--folder` it uses that one. Without `--from` nothing is copied.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::ownFolderOfTheDownload

## 6. Context files

- `docs/java-move.md`: "Settled by the owner", and `docs/adr/0005-move-the-python-side-to-java.md`, which says that the app is a built file.
- `Engine.java`: `ready`, `java` and `start`. `ViewerApp.java`: `main`, `endWithTheApp` and `open`. `Pilots.java`: `python` and `missing`.
- `magic-table-java.command`: what a start does today on a Mac.
- `app/build.gradle.kts`, `tools/build_runtime.py` for what `runtime.zip` holds, and `.github/workflows/verify.yml`.
- The manual page of `jpackage` for Java 21.

## 7. Open questions

1. **Where do a player's decks and games go?** They cannot be in the program's folder, because an update clears it. `%LOCALAPPDATA%\Magic Table Files` is on this computer only, but Windows hides the folder above it, so a player needs the README to find it. `Documents\Magic Table` is easier to find, but OneDrive often copies that folder to the internet, and it would then upload 37,802 card files. Suggestion: `%LOCALAPPDATA%\Magic Table Files`.
2. **Is a wait of about a minute at the first start all right?** The app unpacks the cards once, and again after each update. Unpacking them in the installer does not work, and Forge reading them packed would need a change to how the table is built. Suggestion: yes, with the line that says so.
