# Intent

Status: draft, for the owner to edit. If code, specs and this file disagree, the owner decides, with this file as the default.

## Why this exists

Testing a Magic deck takes a lot of games. Forge's own AI plays fast but poorly: it dies holding counterspells and wastes removal on tokens, so a win against it says little about the deck. Strong hosted models play better but cost money on every move.

Magic Table asks a question that is fun and useful: **can a small model on your own computer play Magic well enough to teach you something about a deck?**

The work is on the first half: making small models play better, and measuring every step. Testing decks is the payoff, once the pilots are good enough to trust.

## Who it is for

1. The owner: a competitive player who wants to try decks and matchups, and enjoys watching the pilots argue with themselves.
2. Anyone curious about how language models handle a long game with hidden information, and willing to run Python and Java.

## What good looks like

- You can start a game from the browser in under a minute and follow what is happening and why.
- A local model wins against Forge's AI in a mirror match often enough that the result means something. The goal is 50%. That number is a guess until we have a baseline, which has not been measured.
- Every claim that the pilots got better comes with saved games to back it up.
- You can hand a finished game to someone and they can replay it.

## Principles

1. **Hidden information stays hidden.** A pilot sees what a player in that seat would see. A result from a leaky game is worth nothing.
2. **The engine does rules and arithmetic. The model makes choices.** Small models are bad at the first two and passable at the third.
3. **Help must be honest.** Guardrails are listed, can be turned off, and are measured with and without. If the help is doing the playing, say so. Help is arithmetic, blocking obvious blunders, and short advice on how to play. Advice for a model is general, never says which option to pick, leaves every option on the menu, and goes into games only after a test on saved decisions shows that it helps. A shortlist from Forge's AI may come later as a separate, labelled mode, never the default. `--plain` turns off the combat math and the guardrails, but not everything: the menu still drops duplicate actions, repeats that go nowhere and X values that cannot be paid for, forced choices are still answered, and Cavern of Souls is still tapped.
4. **A void game beats a fake one.** When a model server dies or a seat gets stuck, throw the game out rather than play on badly.
5. **Local and free by default.** No accounts, no telemetry, nothing leaves the computer unless you point it at another server or use Claude agents as pilots. Their side of the game goes to Anthropic. Card pictures are the one exception: the app asks Scryfall for the picture of a card that shows up, by name, and in a game with a friend for all cards of both decks when it starts. One setting turns that off. Playing with a friend is another exception: the friend's side of the game goes to the friend's computer, through Tailscale, where both need an account. It is off unless you start it.
6. **Few parts.** Java 21, one Spring Boot app, one process per game, one web page, and Python for everything about models. No database server, accounts or cloud. Every other library needs an approved spec, and Python uses the standard library only, except `training/model.py`, which nothing that plays may need. Playing without a model needs neither Python nor Gradle. A model in a seat needs Python.
7. **A coach is for a person, never for a model.** A person who plays against an AI at this table may ask a model which move it would make and why. The coach is off by default. It sees only what that person may see, and it cannot act: nothing is played that the person did not choose. The page says how well the model plays, or that nobody has measured it. A coached game is marked as one, so that no result takes it for the person's own play. There is no coach when both seats are people.

## Not trying to do

- Connect to MTG Arena or any online client, or help anyone during a live match there or anywhere else. The one exception is the coach of principle 7: at this table, against an AI, never against another person.
- Be the strongest possible Magic AI, or replace Forge's.
- Predict ladder win rates. A few dozen games between two pilots is a hint, not a forecast.
- Train or fine-tune language models, for now. A small model that estimates the chance to win may be trained offline on saved games.
- Run as a public service, or on a phone.

## Target hardware

Models that fit on a 24 GB laptop. Doing well with Gemma 3 4B is a stretch goal.
