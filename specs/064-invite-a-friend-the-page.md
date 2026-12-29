---
id: "064-invite-a-friend-the-page"
title: "Invite a friend to one game: the page, the setup, and a game on two computers"
version: 1
status: draft
depends_on:
  - "045-play-in-the-browser"
  - "046-click-cards-and-follow-the-game"
  - "053-no-deck-names-at-the-table"
  - "058-keep-first-and-concede-in-the-panel"
  - "063-invite-a-friend-the-server"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "CLAUDE.md"
  - "docs/ARCHITECTURE.md"
  - "docs/java-move.md"
  - "docs/adr/0008-friends-through-tailscale-serve.md"
  - "specs/README.md"
---

# Spec 064: Invite a friend to one game: the page, the setup, and a game on two computers

## 1. Purpose

The page for spec 063. The owner picks "A friend" for a seat and gets a link to copy. The friend opens it and gets the board and their own seat, and nothing else. The README says how to set up Tailscale. It ends with a whole game on two computers. It serves "start a game from the browser in under a minute" in `INTENT.md`, for a game with a friend.

## 2. Non-goals

- Any change to Java or Python programs.
- A second page or a second script. The security policy pins one, and both ports serve the same file.
- Sending the link from the page, by mail or message.
- Showing whether the friend has opened the link or left. That comes with reconnecting.
- Names other than Ada and Ben, a chat, card pictures for the friend.
- Anything in `app.py` and `viewer.py`. Served by those, the page looks and works as before.

## 3. Interfaces

In `viewer.html`, between `// pure:start` and `// pure:end`:

    // The secret in the address of a friend's page, or ''. Only '#seat=' and 43 letters, digits, - or _.
    function seatKey(hash)

New elements:

| Element | What it is |
| --- | --- |
| `#invite` | On the owner's page, below the header: a sentence, the link and a button. Hidden without a link. |
| `#link` | A read-only text field with the link, labelled `Link for your friend` |
| `#copylink` | The button `Copy link` |
| `#nolink` | `This link does not work.`, `role="alert"`. Hidden until the server refuses. |

The page is a **friend's page** when `seatKey(location.hash)` is not empty. It then sends the secret as `X-Magic-Seat` with `/game`, `/answer` and `/concede`, and only with these.

## 4. Behavior

### The owner

- With `friends` in `/options`, both pilot lists have `A friend` after `Me`. Without it nothing changes.
- With a friend, `Games` is 1 and cannot be changed, as with `Me`. If the other seat is not `Me`, the server's message shows. Any deck of the list can be picked for either seat.
- After Start, `#invite` shows the `link` of `/options`: `Send this link to your friend. It is good for one seat in this game.` It stays while the server gives a link, also after a reload, and then goes away.
- `Copy link` puts it on the clipboard and says `Copied.` If the browser refuses, the link is selected and the button says `Press Cmd+C or Ctrl+C`.
- The link is put into the field's value and nowhere else: not into the page's address, not into a title, not into storage.
- Everything else is as in a game against Forge's AI. The owner can keep or mulligan before the friend is there.

### The friend

- The page asks for `/game?from=N&decision=N` and learns its seat from `seat.name`. It never asks for `/options`, `/games`, `/start` or `/stop`.
- New game, Stop, the list of games and the menu are hidden. Everything of a person's seat works: the board with the friend at the bottom, the choices, clicking cards, the opponent's moves step by step, Back, Next and Live, and Concede.
- Where the panel says that only Stop and Concede are left, it names only Concede.
- Until the table is ready it says `Waiting for the game to start`.
- **When the game is over** it shows the result and the last board. The owner's hand stays hidden, and it does not load the game again. It stops asking, so the end of the link shows no error over the result.
- The secret stays in the address, so a reload asks again. Nothing is kept in the browser's storage.
- If another link is pasted into the same tab, only the part after `#` changes and the browser does not load the page. So the page then loads itself again.

### A link that does not work

- When `/game` answers 403, the page empties itself, shows only `This link does not work.` and stops asking. That is the same for a wrong link, an old one and an address without one.
- After the result of a game was shown, this does not happen, because the page no longer asks.
- If no answer comes at all, the page says what it says today for a lost server, and tries again.

### Safety

All text is set with `textContent`. The policy with one pinned script stays. The page writes the secret into no text, title, attribute or message.

### `README.md`: "Play with a friend"

Short steps, in this order. The builder reads the pages of Tailscale that ADR 0008 names, in full, before writing them.

1. **You:** install Tailscale and sign in. Look at the name of your computer there. The next step writes it to a public list, so change it first if it says too much.
2. **You:** turn on HTTPS for your network and run `tailscale serve --bg --https=443 http://127.0.0.1:8797`. It shows your address.
3. **You:** limit shared friends to that port, with this rule in the access controls: `{"src": ["autogroup:shared"], "dst": ["*"], "ip": ["443"]}`. Look for another rule that allows them more.
4. **You:** share this one computer with your friend, by email.
5. **Your friend:** makes a Tailscale account, installs it and accepts.
6. **You:** start the app with `--friends=` and your address, pick `Me` and `A friend`, and send the link.
7. **To end it for good:** `tailscale serve --https=443 off`, and stop sharing the computer.

It also says: never use `tailscale funnel` for this, or Tailscale's userspace mode. Whoever has the link and your share can play the seat. What a friend can guess, from "What is left" in spec 063. The sentence that anyone who can open the page can ask for your seat stays, and says that it means your own computer.

### Other files

- `CLAUDE.md`: the command with `--friends`.
- `docs/ARCHITECTURE.md`: the row of `viewer.html`, and the picture gets the friend's browser.
- `docs/java-move.md` and `specs/README.md`, item 20: the first of its three parts is built.
- `docs/adr/0008-friends-through-tailscale-serve.md`: under "Not checked", what AC-11 to AC-13 found.

About 110 lines of code in `viewer.html`. If it grows past 300, stop and follow rule 8.

## 5. Acceptance criteria

The page runs in Node with a stand-in server, as in spec 045.

**The owner's page**

- **AC-1** With `friends` in `/options` both lists have `A friend`, and `Games` is fixed at 1 when it is picked. Without it, the page sends the same requests and has the same lists as before.
  Check: tests/test_viewer.py::Seat.test_a_friend_in_the_menu
- **AC-2** `#invite` shows the link exactly while `/options` has one, also after a reload. The link is in the value of `#link` and in no other text, attribute or address. Copy works, and when the browser refuses, the link is selected.
  Check: tests/test_viewer.py::Seat.test_the_link_to_copy

**The friend's page**

- **AC-3** `seatKey` gives the secret for a right address, and `''` for one that is too short, too long, has other characters or is a game's name.
  Check: tests/test_viewer.py::Seat.test_seat_key
- **AC-4** From loading to the end of a game a friend's page asks only for `/game`, `/answer` and `/concede`, each with the header, and with neither `as` nor `game`. The secret is in no path, query or body.
  Check: tests/test_viewer.py::Seat.test_a_friend_asks_only_for_the_seat
- **AC-5** A friend plays from either seat with buttons and by clicking cards, and is at the bottom. New game, Stop, the list of games and the menu cannot be seen or reached with Tab.
  Check: tests/test_viewer.py::Seat.test_a_friend_plays
- **AC-6** When the game is over, the result and the last board stay, the other hand is hidden, and no more requests are sent.
  Check: tests/test_viewer.py::Seat.test_a_friend_sees_the_result
- **AC-7** After a 403 the page shows `This link does not work.`, no board and nothing of the game, and sends no more requests. It is the same with a wrong secret and without one. A new link in the same tab loads the page again.
  Check: tests/test_viewer.py::Seat.test_a_link_that_does_not_work
- **AC-8** The page still has one script, makes no HTML from text, and uses no storage.
  Check: tests/test_viewer.py::Seat.test_builds_no_html_from_text
- **AC-9** The page of `app.py` and `viewer.py` is as before.
  Check: tests/test_viewer.py::Seat.test_other_games_are_unchanged

**By hand**

- **AC-10** It looks right for both.
  Check: manual: with `--friends`, look at the menu, the link and a game in progress at 1400 and 900 pixels. The link does not cover the board or the panel.

**A full game on two computers.** The owner does this with a friend, or with a second Tailscale account on a second computer. That computer must not be in the owner's Tailscale network: it only gets the share.

- **AC-11** A whole game is played.
  Check: manual: follow the README from its first step, on a computer that never had Serve on. Computer 2 is on another network, such as a phone's hotspot. On computer 1 start `red` for `Me` as Ada against `auras` for `A friend` as Ben, and send the link. On both: keep or mulligan, play lands, cast a spell with a target, attack, block, and respond once on the other's turn. Play until somebody has won. Both pages name the same winner. `summary.json` does too, with a winner that is not `void`. Then play a second game with the friend as Ada, and let the friend concede. Write down every step of the README that was wrong or missing.
- **AC-12** Nothing hidden crosses over.
  Check: manual: during the first game open the browser's network tools on computer 2 and save all requests as a HAR file at the end. Search it for each card that stayed in Ada's hand, for the deck names `Mono-Red` and `Mono-White Auras`, and for `label` and `decks` as fields: nothing. The only paths are `/`, the two pictures, `/game`, `/answer` and `/concede`. Search computer 1's saved requests for a card that stayed in Ben's hand, before the game was over: nothing.
- **AC-13** Only the friend gets in, and only to the seat.
  Check: manual: during a game, from computer 2, open `/options`, `/games` and `/start` on the link's address: `Not found.` Open the link with one letter changed, and without its end: both say `This link does not work.` Run `curl` on computer 2 against computer 1's Tailscale address on ports 8777 and 8797: no connection. From a third device on computer 1's Wi-Fi, without Tailscale, try computer 1's Wi-Fi address on ports 443, 8777 and 8797, and the link: none answers. One minute after the game, reload the friend's page: `This link does not work.` `tailscale funnel status` on computer 1 shows no Funnel. At last search the folder `games/` and the app's window for the secret: nothing.

## 6. Context files

- `specs/063-invite-a-friend-the-server.md`: every request and field. `docs/adr/0008-friends-through-tailscale-serve.md`.
- `viewer.html`: `want` and `location.hash`, `ask`, `send`, `options`, `list`, `alone`, the `onclick` of `go`, `stop` and `concede`, `heading` and `notice`. The first request goes out in the last lines of the script.
- `tests/test_viewer.py`: `Seat`, `Page` and the stand-in server.
- `specs/058-keep-first-and-concede-in-the-panel.md`: where Concede is when this is built.
- Specs 056, 061 and 062, all approved, change `viewer.html` too. This spec needs none of them.

**Not tried:** nothing here was run, and no Tailscale network was used.

## 7. Open questions

1. **Does the link stay on your page for the whole game?** You can copy it again if the friend lost it, but someone who looks at your screen sees it. They would need your Tailscale share to use it. Suggestion: yes, while it works.
2. **Is the friend's last board enough at the end, without your hand?** Against Forge's AI you see both hands after a game. You asked that yours never reaches the friend's browser. Suggestion: yes, keep it hidden after the end too.
