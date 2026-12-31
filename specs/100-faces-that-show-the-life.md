---
id: "100-faces-that-show-the-life"
title: "Ada and Ben look the way their life stands"
version: 1
status: draft
depends_on:
  - "007-readable-viewer"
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

# Spec 100: Ada and Ben look the way their life stands

## 1. Purpose

The page shows a small picture of Ada and of Ben beside their life. It looks the same at 20 life and at 1. The owner wants to see at a glance who is in trouble: worried under 10 life, beaten up and slightly bloodied under 5, and as a skeleton at 0 or less. It serves "follow what is happening" in `INTENT.md`, and it is fun.

**Size.** About 10 lines of code in `viewer.html`, and the drawings. If the code grows past 60 lines, stop and follow rule 8.

## 2. Non-goals

- Pictures for other names. Only Ada and Ben have one, as today.
- Movement, sounds, or a way to choose a picture.
- More than these four looks.
- A change to the server or to the list of files in the download.

## 3. Interfaces

`ada.svg` and `ben.svg` hold all four looks. The part behind `#` picks one, so the address on the server stays the same:

| Life | Address | Look |
| --- | --- | --- |
| 10 or more | `/ada.svg` | as today |
| 5 to 9 | `/ada.svg#worried` | brows drawn up, clenched teeth, sweat, some hair standing up |
| 1 to 4 | `/ada.svg#beaten` | a black eye, scratches, a plaster, a little blood at the nose and the mouth |
| 0 or less | `/ada.svg#skeleton` | a drawn skull and neck bones, with the hair and clothes of today |

One new function between `// pure:start` and `// pure:end`:

    // Which look a player has at this life: '', '#worried', '#beaten' or '#skeleton'.
    function look(life)

## 4. Behavior

- The look follows the life that stands beside it, also when a person looks back and in the replay of a finished game. Somebody who gains life looks better again. Somebody who loses in another way, for example by conceding, keeps the look of their life.
- The limits are the same in every format, also in Brawl and Commander. They count life only, not poison or damage by a commander.
- Everybody who sees the life sees the look: both players, a friend and whoever watches. Life is public.
- The change comes at once, without movement. The picture keeps its size and place, and nothing on the page moves.
- The picture stays without a text for screen readers (`alt=""`), because the life stands beside it as a number.
- If the life is missing, or if the pictures are older than the page, the look of today is shown.
- The drawings stay small and drawn: a little blood, no open wounds, and a clean skeleton.
- The files hold no script and ask for nothing from elsewhere.

## 5. Acceptance criteria

- **AC-1** `look` gives today's look at 10, 20 and 40, the worried one at 9 and 5, the beaten one at 4 and 1, the skeleton at 0 and -3, and today's look without a number.
  Check: tests/test_viewer.py::Page.test_the_look_at_each_life
- **AC-2** The page shows the look of each player for the picture it is at: when life is lost, when it is gained, when looking back, and in a replay. Another name than Ada and Ben has no picture.
  Check: tests/test_viewer.py::Page.test_faces_follow_the_life
- **AC-3** In the browser, as the server sends them, each file gives four different pictures, and without `#` the picture is the same as before, pixel by pixel.
  Check: tests/test_layout.py::Layout.test_four_looks_in_one_file
- **AC-4** Nothing on the page moves when the look changes, at 1440x813 and 390x844.
  Check: tests/test_layout.py::Layout.test_a_new_look_moves_nothing
- **AC-5** The two files have no script, no event attribute and no address of another server.
  Check: tests/test_viewer.py::Page.test_faces_are_only_drawings
- **AC-6** By hand: they look right on the owner's page and on a friend's.
  Check: manual: look at both faces in a real game, over 9 life, under 10, under 5, and at the end of the game

## 6. Context files

- `viewer.html`: `side`, where the picture gets its address, and the class `av`: 52 pixels wide, 30 on a narrow page. The page asks for each file once, and what stands behind `#` is not sent.
- `ada.svg`, `ben.svg`. Drawings of all four looks were made on 2026-12-31 and shown to the owner. Whoever starts the builder hands them over.
- `Web.java` and `viewer.py` send the two files. They do not change.

## 7. Open questions

1. **Should the limits be the same in Brawl and Commander?** Those games start at 25 and 40 life. Suggestion: yes, 10 and 5 everywhere. That much life is dangerous in every format, and the rule is easy to remember.
