---
id: "110-host-a-friend-from-windows"
title: "Host a friend's game from the Windows download"
version: 1
status: draft
depends_on:
  - "063-invite-a-friend-the-server"
  - "064-invite-a-friend-the-page"
  - "069-a-download-for-windows"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/ShippedTest.java"
  - "tools/check_app.py"
  - "tests/test_download.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/069-a-download-for-windows.md"
  - "specs/README.md"
---

# Spec 110: Host a friend's game from the Windows download

## 1. Purpose

Somebody who plays Magic Table from the Windows download can join a friend's game, but cannot invite a friend to their own. Everything that an invitation needs is in the download already. Only one thing is missing: a way to tell the installed app the address that Tailscale shows. On a Mac that is `--friends=` on the command line. The installed program has no such place: whatever is added to its command line takes the place of its own setting `--from`, and it then starts in the wrong folder.

After this spec the player writes the address into a small file, once. It serves "start a game from the browser in under a minute" in `INTENT.md`, for people who do not build software, and stays within its principle 5: a game with a friend "is off unless you start it". It is item 57 of the backlog.

## 2. Non-goals

- A field on the page for the address. Whoever can open the page could then turn friends on, and today only the person at the computer can.
- Installing, starting or setting up Tailscale, or looking up the address there.
- Another way in than Tailscale Serve, and any change to ADR 0008: the app listens on 127.0.0.1 only, friends have their own port, and it is off until the player turns it on.
- The file for the app on a Mac or Linux, or for one that is built from source. Those have `--friends=`.
- What a friend may see or do, and the page. Nothing changes there.
- Local models, the coach and cloud models in the download.

## 3. Interfaces

**The file** is `friends.txt` in the folder that the download works in, `%LOCALAPPDATA%\Magic Table Files`. It holds the address that Tailscale Serve shows, such as `https://my-computer.tail1234.ts.net`, alone on a line.

**`ViewerApp`** gets one new name, not public:

    /** The address in friends.txt of `folder`, or null if there is none. IllegalStateException, with the text for the person. */
    static String friendsFile(Path folder) throws IOException

`main` asks it only when `--from` was given and `--friends` was not. What it returns goes through `friends(String)` like the setting of the command line.

**`tools/check_app.py`** keeps its command line. Before it starts the program it writes `friends.txt` with a made-up address into the folder of the check.

## 4. Behavior

**Reading the file**

| `friends.txt` | The app |
|---|---|
| is not there, is empty, or has only blank lines | starts without friends, as today |
| has one line that is such an address | starts with friends, as with `--friends=` and that address |
| has anything else, also two lines, or cannot be read as UTF-8 | does not start, and says why |

- Spaces around the line and the invisible mark that Notepad can put at the start of a file do not count.
- The refusal is: `friends.txt in PATH must hold only the address that Tailscale Serve shows, such as https://my-computer.tail1234.ts.net. Without friends, delete the file.` `PATH` is the folder. As with every start that fails on Windows, the window stays open until a key is pressed. What the file holds is not repeated.
- The app never writes, changes or deletes the file. An update of the app leaves it, like all of the player's files there.

**With friends on,** everything is as on a Mac: `A friend` is among the pilots, the page shows the link, and friends have port 8797 on 127.0.0.1. If that port is taken, the app does not start. Its message then ends with `or start without --friends.` For an address from the file it ends with `or delete friends.txt.` instead.

**README.** "Play with a friend" says at step 6 what to do with the Windows download: open `%LOCALAPPDATA%\Magic Table Files` in the Explorer, make a text file `friends.txt` with the address, start Magic Table again. Step 2 says where to type the command of Tailscale on Windows. The sentence under "Download for Windows" that one cannot host from it goes.

## 5. Acceptance criteria

- **AC-1** `friendsFile` gives the address, or null, or the refusal, for every row of the table in section 4, with spaces, blank lines, both kinds of line ends and the mark of Notepad.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::friendsFromTheFile
- **AC-2** A start with `--from` and a good file has the friends' port and a page with an invitation. The same start without the file has neither, and a start without `--from` does not read a file that is there.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::theFileTurnsFriendsOn
- **AC-3** A bad file ends the start with exit code 1 and exactly the refusal, without a server and without what the file holds. `--friends=` goes before the file. A taken port says to delete the file.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::aBadFileIsRefused
- **AC-4** The friends' port is on 127.0.0.1 only, and a request without the secret gets the refusal of today, also when the address came from the file.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ViewerAppTest.java::theFileOpensNothingElse
- **AC-5** `check_app.py` fails if the program it started has no friends' port, or if that port gives the page to another `Host` than the one in the file. So GitHub checks it with the real installed program on Windows at every build.
  Check: tests/test_download.py::CheckApp.test_friends
- **AC-6** An update keeps `friends.txt`.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/ShippedTest.java::keepsWhatThePlayerMade
- **AC-7** A real game: the installed app on a PC with Windows is the host, and another computer joins through Tailscale with the link. Both play a few turns. The other computer does not see the host's hand, and cannot open the menu.
  Check: manual: with the owner's yes for turning on Tailscale Serve on that PC. Play three turns on both sides, reload the friend's page once, and ask the friend's port for `/options` and `/games`: both are refused. Afterwards turn Serve off again if the owner wants that.
- **AC-8** The README is right for somebody who only has the download.
  Check: manual: follow it on the PC, word by word, during AC-7.

## 6. Context files

- `docs/adr/0008-friends-through-tailscale-serve.md`: why friends have a port of their own, and what must stay as it is.
- `ViewerApp.main` and `friends(String)`; `Shipped.into`: what an update writes.
- `app/build.gradle.kts`, `windowsApp`: `--arguments` holds `--from`, and arguments that a person gives take their place.
- `tools/check_app.py`, `.github/workflows/windows.yml`, and the part of README "Play with a friend".

## 7. Open questions

1. **Is a small text file the right place?** It is the smallest change, works after a double-click, and only the person at the computer can write it. A field on the page would be nicer, but needs more code and care, as the page could then open a door for others. Suggestion: the file. A field can follow if friends stumble over it.
2. **Should friends stay on once the file is there?** Then the friends' port is open at every start, still on this computer only, and nobody gets in without the link and Tailscale. Nothing leaves the computer before the player starts a game with a friend, so this fits principle 5. Or the app could ask at every start. Suggestion: it stays on until the player deletes the file.
3. **Should the first published version wait for this spec?** It is small and touches one file of the app, so it can be built beside the others, right after 109. Suggestion: yes, so that friends get one version that can do both, join and host.
