---
id: "078-sounds-for-spells-and-damage"
title: "Sounds when a spell is cast and when damage is dealt"
version: 1
status: draft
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

A player who looks at their hand or at another window misses what the opponent does. Spec 077 makes the page move when something happens, but that helps only while you look at it. The owner asked for a sound when a spell is cast and when damage is dealt. This serves the "person against an AI or a friend" part of `INTENT.md`.

## 2. Non-goals

- Sound files, music, voices, and sounds of a single card.
- Sounds for anything else, such as a land, a drawn card, a new turn, a question for you or the end of the game.
- A slider for the volume. The computer has one.
- Any change to the table, the app, its security headers or what is sent. No request to any site.
- Waiting for a sound to end. The game never does.

## 3. Interfaces

**`viewer.html`** has this function, next to the others that need no page:

    function sounds(before,after,me) // [] or up to two of 'mine','theirs','hurt','life', from two pictures. me is your name, or '' without a seat

**The page** has a button `#sound` at the top, for all who see the game live. It says `Sound on` or `Sound off`, and has `aria-pressed`.

**The browser** keeps the choice in `localStorage` under `sound`, as `on` or `off`.

## 4. Behavior

### What makes a sound

A picture's `log` has the lines that are new in it. The page reads these lines and the life totals, and nothing else.

| What happened | Name | Sound |
| --- | --- | --- |
| You cast a spell: `Add To Stack: Ada cast ...` | `mine` | A soft whoosh that rises |
| Another player casts one | `theirs` | The same whoosh, lower, and falling |
| Damage is dealt to a creature or another permanent: a `Damage:` line that does not name a player as the one who is hit | `hurt` | A short, dull hit |
| A player's life total goes down, for any reason | `life` | A deeper and longer hit |

- An ability that is activated or triggers makes no sound. Only `cast` counts.
- A spell that is cast and resolves between two pictures still has its sound, because its line is there. So does damage that kills a creature.
- Without a seat, every spell is `theirs`.

### One at a time

- One picture makes at most one sound for spells and one for damage. `theirs` goes before `mine`, and `life` before `hurt`. With both kinds, the spell comes first and the hit 150 milliseconds later.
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

- **AC-1** `sounds` gives every row of the table, with lines as Forge writes them: a spell of yours, a spell of theirs, an ability and a trigger (nothing), damage to a creature that survives and to one that dies, damage to a player, life paid, a player whose name is in a card's name, and an empty list for a line it cannot read and for the first picture.
  Check: tests/test_viewer.py::Page.test_which_sounds_a_picture_makes
- **AC-2** Three spells and four hits in one picture make two sounds, in the right order, and the same kind within 200 milliseconds is left out.
  Check: tests/test_viewer.py::Page.test_one_sound_at_a_time
- **AC-3** Nothing plays in a replay, looking back, after a jump, for the first picture, before the first click, and with `Sound off`.
  Check: tests/test_viewer.py::Page.test_when_it_is_quiet
- **AC-4** The button turns sound off and on, keeps the choice for a page that is loaded again, and works without a place to keep it.
  Check: tests/test_viewer.py::Page.test_the_sound_button
- **AC-5** Without `AudioContext`, and when it refuses, the page works, there is no error, and an answer is sent as before.
  Check: tests/test_viewer.py::Page.test_no_sound_is_no_error
- **AC-6** The page makes no request for a sound, and works under the app's content security policy.
  Check: tests/test_viewer.py::Page.test_sounds_need_no_file
- **AC-7** The sounds are pleasant, tell the four cases apart, and do not annoy over a whole game.
  Check: manual: a game against Forge's AI, with the volume as usual.

## 6. Context files

- `viewer.html`: `draw`, `losses`, `lives`, the button for `Hands`, and from spec 077 `happenings` and the rules for when nothing moves.
- `app/src/main/java/com/dnabusleyllc/magictable/app/Web.java`: the content security policy, which must not change.
- `specs/077-see-that-something-happened.md`: when two pictures follow each other.

About 90 lines of code are expected, all in `viewer.html`.

## 7. Open questions

1. **Is sound on from the start?** If it is off, most players will never find it. If it is on, the first game makes noise that nobody asked for. Suggestion: on, with the button in sight at the top.
2. **Does life that you pay or lose without damage make the deep hit too?** An example is paying 2 life for Watery Grave. Spec 077 shakes the half for every loss of life, so the two would fit together. Suggestion: yes, every loss of life.
3. **Do abilities make a sound?** Some decks trigger several times each turn, and that gets loud. Suggestion: no, only spells that are cast.
4. **Do games between two computer players have sounds, when you watch them live?** Suggestion: yes, with the same button.
