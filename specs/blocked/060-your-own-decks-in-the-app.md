# Spec 060 is blocked: the code is larger than the spec allows

## The sentence

Section 4: "About 260 lines in five code files: 160 in `Decks`, 30 in `Web`, 25 in `Launcher`, 25 in
`Table` and 20 in `Engine`. That is an estimate. If it grows past 300, stop and follow rule 8."

## What happened

The code and its tests are written. The code is 399 lines added, or 371 after the lines it takes
away. Counted without blank lines, comments and imports, after google-java-format.

| File | Spec | Added | Taken away |
| --- | --- | --- | --- |
| `Decks.java` | 160 | 320 | 0 |
| `Engine.java` | 20 | 36 | 11 |
| `Web.java` | 30 | 27 | 1 |
| `Launcher.java` | 25 | 11 | 5 |
| `Table.java` | 25 | 5 | 11 |

| Part of `Decks.java` | Lines |
| --- | --- |
| Running `DeckCheck`: the process, the time limit, three pipes, the app's end, the answers | 88 |
| Saving: the name, a taken name, the `.part` file, the reason for a failure | 66 |
| Which decks there are: the folders, links, ids, files and menu names | 46 |
| Refusing a game: `problem` and its sentence | 39 |
| `GET /decks`: the list and its order | 26 |
| `GET /deck` | 16 |
| `check` | 14 |
| The constants, the fields and the constructor | 14 |
| The program's input | 11 |

The estimate most likely missed what it takes to run a program safely, and how far the formatter
spreads a stream. The two known faults below need a few lines more.

## Ways to read it

1. The limit is for the size of one review. Then the spec has to be split.
2. The limit was a check on the estimate. Then the owner can raise it and keep one spec.
3. Keep 300 lines. That means taking out about 75 lines or more. No spare part of that size was
   found. It would mean dense code, or dropping something the spec asks for.

## What is needed to go on

One of these from the owner:

- **A higher limit**, about 450 lines, and the spec stays whole. This is the smaller step.
- **A split.** One cut: first checking, saving and listing (`Decks`, `Engine`, `Web`, about 370
  lines, so it is still past 300), then starting games. A cut under 300 needs three parts.

## What the spec does not say, or says differently from the code

- **A NUL.** "A NUL is a line that is not understood." `DeckCheck` trims a NUL at the start or end
  of a line, and takes one inside a name as part of the name. The app now sends such a line with the
  sign for NUL in front of it. Tried with the stand-in only.
- **A line end of any kind** is read as Java's `\R`.
- **Order of `/decks`.** Own decks of one name are in the order of the formats. Names are compared
  with upper and lower case ignored.
- **`/check` when two things are wrong:** the card data, then the format, then the text.
- **`decks/mine` itself** may be a link. Only links below it are left out.

## What is changed already

It compiles and is formatted. It is not finished and has had no review.

- `Decks.java`: new, the whole class of section 3. It also has `label` and `own`, and a field
  `limit` that a test shortens. None is public.
- `Engine.java`: `run`. `start` shares its classpath with it.
- `Launcher.java`: a field `decks`, `builder` and the menu's names, the check in `/start`.
- `Table.java`: `decks`, `title` and `line` use `Decks`.
- `Web.java`: the four routes and the larger bodies. A friend's port has none of them.
- `.gitignore`: `/decks/mine/`.
- Tests: `DecksTest.java`, the stand-in `DeckCheck.java`, new tests in `LauncherTest`, `TableTest`,
  `WebTest`, `SameAsPythonTest` and `FriendTest`.

Not done: `README.md`, `docs/ARCHITECTURE.md`, `docs/java-move.md`, `specs/README.md`, the small
changes against the tests, AC-13 with Forge, and `make verify`.

## Known faults

1. **A linked format folder is written through.** `decks/mine/FORMAT` as a link to another folder
   takes a saved deck there, outside `decks/`. `Files.createDirectories` accepts a link to a folder.
   `neverOverwritesAnotherDeck` fails on it.
2. **A killed check is not waited for.** `answers` can give its answer while the process still ends.
   `whenACheckFails` fails on it.
3. Two faults of the tests: `refusesNames` reads the class files as text, and `onlyDecksCanBeRead`
   sends a backslash that Tomcat refuses with 400. It needs `%5C`.

`DecksTest` has 5 of 8 tests passing. Of 9 tests run in the other classes, 8 pass. A test that
failed did not run what comes after the failure. The other older tests were not run.
