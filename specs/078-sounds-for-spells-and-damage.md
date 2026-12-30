---
id: "078-sounds-for-spells-and-damage"
title: "Sounds when a spell is cast and when damage is dealt"
version: 3
status: implemented
depends_on:
  - "077-see-that-something-happened"
produces: []
touches:
  - "viewer.html"
  - "tests/test_viewer.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 078: Sounds when a spell is cast and when damage is dealt

## 1. Purpose

A player who looks at their hand or at another window misses what the opponent does. Spec 077 makes the page move when something happens, but that helps only while you look at it. The owner asked for a sound when a spell is cast, when damage is dealt and when your own turn starts. This serves the "person against an AI or a friend" part of `INTENT.md`.

## 2. Non-goals

- Sound files, music, voices, and sounds of a single card.
- Sounds for anything else, such as a land, a drawn card, another player's turn, a question for you or the end of the game.
- A slider for the volume. The computer has one.
- Any change to the table, the app, its security headers or what is sent. No request to any site.
- Waiting for a sound to end. The game never does.

## 3. Interfaces

**`viewer.html`** has this function, next to the others that need no page:

    function sounds(before,after,me) // [] or up to three of 'mine','theirs','hurt','life','turn', from two pictures. me is your name, or '' without a seat

**The page** has a button `#sound` at the top, for all who see the game live. It says `Sound on` or `Sound off`, and has `aria-pressed`.

**The browser** keeps the choice in `localStorage` under `sound`, as `on` or `off`.

## 4. Behavior

### What makes a sound

A picture's `log` has the lines that are new in it. The page reads these lines, the life totals and what the table shows of each planeswalker, and nothing else.

| What happened | Name | Sound |
| --- | --- | --- |
| You cast a spell: `Add To Stack: Ada cast ...` | `mine` | A soft whoosh that rises |
| Another player casts one | `theirs` | The same whoosh, lower, and falling |
| Damage is dealt to a creature: a `Damage:` line that does not name a player as the one who is hit | `hurt` | A short, dull hit |
| A planeswalker is hit, see below | `hurt` | The same |
| A player's life total goes down, for any reason | `life` | A deeper and longer hit |
| Your own turn starts: the last `Turn:` line of the picture names you | `turn` | A soft chime, two notes that rise |

- **A planeswalker.** Forge writes no line for damage to one. So it counts as hit when its loyalty is lower than in the picture before, or when it was on the battlefield then and lies in a graveyard now, and no new line says that an ability of a planeswalker with its name was activated (`Add To Stack: Ada activated Chandra, Torch of Defiance`). It is told from others by its id. A token that is a planeswalker never lies in a graveyard, so it counts as hit when it is gone. A planeswalker that is destroyed without damage sounds as a hit too, and one that is hit in the same picture in which its ability was used makes no sound.
- An ability that is activated or triggers makes no sound. Only `cast` counts.
- A spell that is cast and resolves between two pictures still has its sound, because its line is there. So does damage that kills a creature.
- Without a seat, every spell is `theirs`, and no turn has a sound.
- An extra turn of yours has its chime too. If your turn started and ended within one picture, there is none.

### One at a time

- One picture makes at most one sound for spells, one for damage and one for your turn. `theirs` goes before `mine`, and `life` before `hurt`. With both kinds, the spell comes first and the hit 150 milliseconds later. The chime comes last, 150 milliseconds after the one before it, or at once if it is alone.
- A sound lasts at most 400 milliseconds. A sound of the same kind that would start within 200 milliseconds of the last one is left out.
- All are quiet: the loudest point is at most a quarter of full volume.

### When it is quiet

- In a replay, when you look back, after a jump, and for the first picture that a page gets. These are the cases in which spec 077 moves nothing. `prefers-reduced-motion` does not turn sounds off.
- With `Sound off`.
- Before the first click or key on the page, because browsers do not allow it. Nothing is saved up for later.
- A page that lies in the background plays its sounds too. That is when they help most.

### The button

- Sound is on for a player who never chose. The button changes it at once, and plays the whoosh when it is turned on.
- Each browser has its own choice, so a friend's is theirs. It stays for the next game.

### When things go wrong

- A browser without `AudioContext`, or one that refuses to play: the page works as before and shows no error. Without `AudioContext` there is no button.
- A browser that does not let the page keep the choice: the button works until the page is loaded again.
- A line that the page cannot read makes no sound.

### How the sounds are made

The page makes them with `AudioContext`, from oscillators and noise. There is one `AudioContext` for the page, made at the first click or key. No file is loaded, so the content security policy stays as it is.

### Other files

`README.md` says that there are sounds and how to turn them off. `docs/ARCHITECTURE.md` names them in the row of `viewer.html`.

## 5. Acceptance criteria

- **AC-1** `sounds` gives every row of the table, with lines as Forge writes them: a spell of yours, a spell of theirs, an ability and a trigger (nothing), damage to a creature that survives and to one that dies, a planeswalker that is hit, one that dies, one whose ability was used, one that goes back to a hand, damage to a player, life paid, a player whose name is in a card's name, your turn, an extra turn of yours, another player's turn, a turn of yours that is over in the same picture, your turn without a seat, and an empty list for a line it cannot read and for the first picture.
  Check: tests/test_viewer.py::Page.test_which_sounds_a_picture_makes
- **AC-2** Three spells and four hits in one picture make two sounds, and with the start of your turn three, in the right order, and the same kind within 200 milliseconds is left out.
  Check: tests/test_viewer.py::Page.test_one_sound_at_a_time
- **AC-3** Nothing plays in a replay, looking back, after a jump, for the first picture, before the first click, and with `Sound off`.
  Check: tests/test_viewer.py::Page.test_when_it_is_quiet
- **AC-4** The button turns sound off and on, keeps the choice for a page that is loaded again, and works without a place to keep it.
  Check: tests/test_viewer.py::Page.test_the_sound_button
- **AC-5** Without `AudioContext`, and when it refuses, the page works, there is no error, and an answer is sent as before.
  Check: tests/test_viewer.py::Page.test_no_sound_is_no_error
- **AC-6** The page makes no request for a sound, and works under the app's content security policy.
  Check: tests/test_viewer.py::Page.test_sounds_need_no_file
- **AC-7** The sounds are pleasant, tell the five cases apart, and do not annoy over a whole game.
  Check: manual: a game against Forge's AI, with the volume as usual.

## 6. Context files

- `viewer.html`: `draw`, `losses`, `lives`, the button for `Hands`, and from spec 077 `happenings` and the rules for when nothing moves.
- `app/src/main/java/com/dnabusleyllc/magictable/app/Web.java`: the content security policy, which must not change.
- `specs/077-see-that-something-happened.md`: when two pictures follow each other.

About 100 lines of code are expected, all in `viewer.html`.

## 7. Open questions

None
