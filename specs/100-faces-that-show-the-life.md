---
id: "100-faces-that-show-the-life"
title: "Ada and Ben look as close to losing as they are"
version: 1
status: implemented
depends_on:
  - "007-readable-viewer"
  - "041-games-with-a-commander"
  - "062-play-with-a-commander-in-the-browser"
  - "085-small-things-from-the-friend-games"
produces: []
touches:
  - "ada.svg"
  - "ben.svg"
  - "viewer.html"
  - "tests/test_viewer.py"
  - "tests/test_layout.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 100: Ada and Ben look as close to losing as they are

## 1. Purpose

The page shows a small picture of Ada and of Ben beside their life. It looks the same at 20 life and at 1. The owner wants to see at a glance who is in trouble: worried under 10 life, beaten up and slightly bloodied under 5, and as a skeleton at 0 or less. In Commander a player also loses at 21 damage from one commander, often with much life left: four of five test games of spec 041 ended so, with 9 to 13 life. So the look counts that too. It serves "follow what is happening" in `INTENT.md`, and it is fun.

**Size.** About 40 lines of code in `viewer.html`, and the drawings. If the code grows past 100 lines, stop and follow rule 8.

## 2. Non-goals

- Pictures for other names. Only Ada and Ben have one, as today.
- Movement, sounds, or a way to choose a picture.
- More than these four looks.
- A change to the server or to the list of files in the download.

## 3. Interfaces

`ada.svg` and `ben.svg` hold all four looks. The part behind `#` picks one, so the address on the server stays the same:

| Life | Most damage from one commander | Address | Look |
| --- | --- | --- | --- |
| 10 or more | 0 to 11 | `/ada.svg` | as today |
| 5 to 9 | 12 to 16 | `/ada.svg#worried` | brows drawn up, clenched teeth, sweat, some hair standing up |
| 1 to 4 | 17 to 20 | `/ada.svg#beaten` | a black eye, scratches, a plaster, a little blood at the nose and the mouth |
| 0 or less | 21 or more | `/ada.svg#skeleton` | a drawn skull and neck bones, with the hair and clothes of today |

Two new functions between `// pure:start` and `// pure:end`:

    // The most damage that this player of a picture took from one commander, or 0. Damage of two commanders is not added.
    function struck(player)
    // Which look this player has: '', '#worried', '#beaten' or '#skeleton'. The worse of life and struck(player) counts.
    function look(player)

## 4. Behavior

- The look follows the life that stands beside it, also when a person looks back and in the replay of a finished game. Somebody who gains life looks better again. Somebody who loses in another way, for example by conceding, keeps the look of their life.
- The limits are the same in every format, also in Brawl and Commander. Poison does not count.
- **Damage by a commander.** As soon as `struck` is over 0, a thin red ring stands around the picture. It begins at the top, goes clockwise and is full at 21. A small `18/21` stands at the lower edge of the picture, readable on both faces. Both are gone in a picture in which there was no such damage yet, and in every game without it. Forge counts none in Brawl.
- The ring has the text `18 of 21 damage from Danitha Capashen, Paragon` for a screen reader and for a mouse that rests on it. The line in the bar that lists the damage of each commander stays.
- Everybody who sees the life sees the look and the ring: both players, a friend and whoever watches. Both numbers are public.
- The change comes at once, without movement. The picture keeps its size and place, and nothing on the page moves.
- The picture stays without a text for screen readers (`alt=""`), because the life stands beside it as a number.
- If the life is missing, or if the pictures are older than the page, the look of today is shown.
- The drawings stay small and drawn: a little blood, no open wounds, and a clean skeleton.
- The files hold no script and ask for nothing from elsewhere.

## 5. Acceptance criteria

- **AC-1** Without damage by a commander, `look` gives today's look at 10, 20 and 40 life, the worried one at 9 and 5, the beaten one at 4 and 1, the skeleton at 0 and -3, and today's look without a number.
  Check: tests/test_viewer.py::Page.test_the_look_at_each_life
- **AC-2** The page shows the look of each player for the picture it is at: when life is lost, when it is gained, when looking back, and in a replay. Another name than Ada and Ben has no picture.
  Check: tests/test_viewer.py::Page.test_faces_follow_the_life
- **AC-3** `struck` takes the highest of several commanders and never their sum. With 30 life, 11 damage gives today's look, 12 and 16 the worried one, 17 and 20 the beaten one, 21 the skeleton. With 4 life and 12 damage it is the beaten one.
  Check: tests/test_viewer.py::Page.test_the_look_after_commander_damage
- **AC-4** The ring, its number and its text are there from the first point of damage, follow the picture, and are missing without damage and in a game that is not Commander. A commander's name with HTML in it stays text.
  Check: tests/test_viewer.py::Page.test_a_ring_for_commander_damage
- **AC-5** In the browser, as the server sends them, each file gives four different pictures, and without `#` the picture is the same as before, pixel by pixel.
  Check: tests/test_layout.py::Layout.test_four_looks_in_one_file
- **AC-6** Nothing on the page moves when the look changes or the ring comes, at 1440x813 and 390x844, and the number is not cut off.
  Check: tests/test_layout.py::Layout.test_a_new_look_moves_nothing
- **AC-7** The two files have no script, no event attribute and no address of another server.
  Check: tests/test_viewer.py::Page.test_faces_are_only_drawings
- **AC-8** By hand: they look right on the owner's page and on a friend's.
  Check: manual: look at both faces in a real game, over 9 life, under 10, under 5, and at the end of the game. In a game of Commander look at the ring

## 6. Context files

- `viewer.html`: `commanders`, which reads the damage from `cd` (`by`, `n`, `d`) of a player in a picture. `side`, where the picture gets its address, and the class `av`: 52 pixels wide, 30 on a narrow page. The page asks for each file once, and what stands behind `#` is not sent.
- `ada.svg`, `ben.svg`. Drawings of all four looks were made on 2026-12-31 and shown to the owner. Whoever starts the builder hands them over.
- `Web.java` and `viewer.py` send the two files. They do not change.

## 7. Open questions

None
