# Magic Table

Watch two pilots play Magic: The Gathering against each other on your own computer. A pilot can be a small AI model running locally, the computer player built into [Forge](https://github.com/Card-Forge/forge), a Claude agent, or you. You can also play against a friend on another computer.

Forge is an open-source rules engine. It deals the cards and enforces the rules. Each pilot sees only its own hand and public information, and picks from a list of legal moves.

**On Windows** you can play Forge's AI with one download, and install nothing else: see [Download for Windows](#download-for-windows).

![The page of the app, showing a finished game between a local model and Forge's AI](docs/viewer.png)

**This is unofficial fan work.** It is not affiliated with, endorsed by or sponsored by Wizards of the Coast. Magic: The Gathering, its card names and its card text belong to Wizards of the Coast. This project does not connect to MTG Arena or any other online game, and it cannot play there for you.

## Download for Windows

For Windows 10 and 11. You play against Forge's AI in your browser. You need no Java, no Python and no Git.

1. Open [the latest release](https://github.com/dbusley/magic-table/releases/latest) and download `Magic-Table-VERSION-windows.exe`.
2. Open the file. It is not signed yet, so Windows may warn you that it does not know the publisher. Whether to go on is your decision. Use only a file that you got from the page above. You can compare it with its SHA-256, in the file beside it that ends in `.sha256`.
3. It installs for you alone and asks for no administrator's password. There is an entry `Magic Table` in the Start menu and on the desktop.
4. Start it. A window with text opens, and then your browser with the New game window. The first start, and the first one after an update, takes about a minute, because it unpacks the cards.
5. To stop, close the window with the text. A running game stops too, and is not in the list of games then. Finished games stay.

**Your files** are in `%LOCALAPPDATA%\Magic Table Files`: your decks, your games and the card pictures. Paste that into the address bar of the Explorer to open it. Save your own decks in the deck builder, which puts them into `decks\mine`. A change to a deck that came with the app, such as `decks\red.txt`, is replaced at the next start.

**A newer version** is the same kind of file. Close Magic Table first, then open it. Your files stay. The app does not look for new versions.

**To remove it**, use Windows Settings, Apps, `Magic Table`. `Magic Table Files` stays. Delete that folder yourself if you want nothing to be left.

The download plays Forge's AI only. Local models, cloud models and the coach do not work on Windows yet. You can host a game with a friend from it, as [Play with a friend](#play-with-a-friend) says. To join a friend's game you do not need the download: see [Play with a friend](#play-with-a-friend).

## Installation

You need a JDK 21 and Git. That is enough to play in your browser against Forge's AI, or to watch it play itself.

For everything with a model, such as a local model in a seat, Claude agents and benchmarks, you also need Python 3.9 or newer. There are no Python packages to install. The programs in Python also work with a newer Java. The app needs 21.

### On a Mac

1. Install [Homebrew](https://brew.sh) if you do not have it.
2. Install Java 21:

       brew install openjdk@21

3. Put it on your PATH, then open a new Terminal window. The double-click files find Java on their own, but the commands below need this.

       echo 'export PATH="$(brew --prefix openjdk@21)/bin:$PATH"' >> ~/.zshrc

4. For models, check for Python with `python3 --version`. If it is missing, run `xcode-select --install`.
5. Get the code:

       git clone https://github.com/dbusley/magic-table.git
       cd magic-table

6. For a local model, install [LM Studio](https://lmstudio.ai) and download one. You can skip this and watch Forge's AI play itself.

### On Linux

Install Java 21, Python 3 and Git with your package manager. On Ubuntu:

    sudo apt install openjdk-21-jdk python3 git

Then get the code as in step 5 above. For a local model, use LM Studio or [Ollama](https://ollama.com).

Linux is tested. On Windows only the download above is tested: GitHub builds it, installs it and plays a game between two of Forge's AIs. Running the code on Windows is not tested.

### Check that it works

Start the app, as in the next section. Or, with Python, play one game without a browser:

    python3 play.py decks/red.txt decks/auras.txt --ada ai --ben ai --no-view

The first run unpacks the card data into `runtime/`, which takes up to a minute. It should end by naming a winner. If it says the class file version is wrong, an older Java is being used. Set `JAVA` to the full path of the Java 21 `java`.

### IntelliJ IDEA

Only needed to change the code.

1. This was tested with IntelliJ IDEA 2026.3. Older versions may fail to sync with Gradle 9.
2. Open the folder. It loads the Gradle project.
3. In File, Project Structure, SDKs, add your Java 21 and name it `21`. On a Mac with Homebrew its home is `/opt/homebrew/opt/openjdk@21/libexec/openjdk.jdk/Contents/Home`, or the same under `/usr/local` on Intel. If an SDK named `21` already exists, check that it really points to Java 21.
4. Build once. This unpacks `build/engine` from `runtime.zip` and leaves `runtime/` alone. A build here does not change what a game runs. `make java` does.

## Running it

On a Mac, double-click `magic-table-java.command`. On Linux, run it in this folder:

    ./magic-table-java.command

It finds the JDK, unpacks the card data if needed and starts the app, which opens a menu in your browser. Pick a deck and a pilot for Ada and Ben, and press Start. The first time, Ada is `Me`, which is you, and Ben is Forge's AI. Leave the Terminal window open while you play. Ctrl+C stops the app.

The first start needs a network and can take a few minutes. Without a JDK 21 it asks before it installs one with Homebrew. For a local model, start LM Studio's server first, because this file does not.

If you downloaded a ZIP instead of cloning, macOS may block the file the first time. Right-click it and choose Open.

**The older menu, in Python,** still works: double-click `magic-table.command` on a Mac, or run `python3 app.py`. It has nearly the same page, and the Mac file also starts LM Studio's server if it can. But you cannot play a seat in it, and it has no card pictures and no friends. It will be removed once the app does all that it does.

To play a game from Terminal, without a menu:

    python3 play.py decks/red.txt decks/red.txt --ada ai --ben ai

`practice-run.command` plays one game with `gemma-3-4b`. To use another model, run `./practice-run.command MODEL` in Terminal.

## Choosing the pilots

The app's menu has local models, Forge's AI and you. The command line also has cloud models, and runs that are compared and saved. Ada plays the first deck and Ben plays the second.

    python3 play.py DECK_A DECK_B --ada PILOT --ben PILOT

| Pilot | What it is |
| --- | --- |
| `local` | whatever model is loaded in LM Studio or Ollama |
| `local:NAME` | a particular local model |
| `cloud:NAME` | a model of a service on the internet, with your own API key. See [Cloud models](#cloud-models) |
| `ai` | Forge's own AI |
| `me` | you, typing move numbers. To play in the browser, use [the app](#the-app) |

Useful options: `--games 5` plays several games, `--show` prints each decision, `--no-view` keeps the browser closed, and `--minutes 60` sets the time limit of a game. Run `python3 play.py -h` for the rest.

**Time limit.** A game that runs too long is stopped. It is void and counts for nobody, and the next game starts. The limit is 30 minutes for each vote, so 150 minutes with 5 votes. If you play a seat there is none. `--minutes 0` turns it off. The longest finished game in 600 saved ones took 7.5 minutes, with 1 vote and Gemma 3 4B at about 2 seconds a call. If your model is more than four times slower, give a higher `--minutes`. Games that run out of time are the long ones, so leaving them out would distort a result.

**LM Studio:** load the model with a context length of at least 16,000 and start the server in the Developer tab.

**Ollama:** have it running with a model pulled. The context size is set for you.

### Cloud models

With an API key of your own, a model of a service on the internet can take a seat of `play.py`. It can be any service that speaks OpenAI's chat format. Give the model's exact name, the base address from the service's manual, and your key:

    read -rs EXAMPLE_KEY && export EXAMPLE_KEY    # type or paste the key. It is not shown.
    python3 play.py decks/red.txt decks/auras.txt --ada cloud:NAME --ben ai --url https://api.example.com/v1 --key-env EXAMPLE_KEY

For Claude the address is `https://api.anthropic.com/v1`. The menu and the other programs that play games do not offer cloud models yet.

The tools that ask a model saved decisions without playing a game take a cloud model too: `tools/formats.py`, `tools/several.py`, `tools/advice.py`, `tools/attacks.py` and `tools/steps.py`. Give the model's exact name with `--model`, without `cloud:`, and `--url` and the key as above:

    python3 tools/formats.py --model NAME --url https://api.example.com/v1 --key-env EXAMPLE_KEY --max-calls 2500

A run with more decisions than `--max-calls` (default 300) does not start, because each decision takes at least one call. A full run has hundreds or thousands of decisions. `tools/steps.py` asks more than one question for some of them, so it needs more calls than it has decisions.

- **What leaves your computer.** Every prompt of that seat goes to the service: the board, that seat's hand, its deck and the rules text of cards. The program says so before the first call. The address must be `https`, unless the server is on this computer.
- **It costs money.** The service charges your account for every call. A run of `play.py` makes at most 300 calls, unless `--max-calls` says otherwise, and then stops, even in the middle of a game. That game counts for nobody. 300 calls are about one game with `--votes 5`, or about 8 to 15 games with 1 vote. The last lines of a run say how many calls and tokens it used. Set a spending limit at the service too.
- **Where to keep the key.** In an environment variable, as above, or in a file that holds only the key, given with `--key-file PATH`. The file must be outside this folder. Keep it readable only by you. Never put the key on the command line. The program sends it only to the address in `--url`, and writes `[key]` where the service repeats it.
- **Long answers.** Some models think a lot before they answer and use up `--max-tokens` (default 3000). The last lines then say that replies were cut off. Give a higher number.
- **Temperature.** Some models, newer Claude models among them, do not take one. The program then leaves it out and says so.

If the service refuses the key or the model's name, has no credit left, or stops answering, the game is void and the run ends. A local model can play against a cloud model. `--url` then belongs to the service, and the local model is looked for on this computer.

### Two Claude agents

This way uses [Claude Code](https://claude.com/claude-code). Open it in this folder and ask:

> Open a table with decks/control_lantern.txt and decks/reanimator.txt, then start two agents, one per seat, each briefed with PILOT.md and only its own key.

Behind the scenes, `table.py` starts a game and prints one private key per seat. Each agent plays through `seat.py` with its key. The agents run on your Claude plan. Everything else here is local.

## The viewer

It shows the board, the stack and both hands. In a game that you play, the opponent's hand and thoughts stay hidden until it is over. Beside each model's picture is what it was thinking. A row between the players shows the phase, and you can click one to jump to the next time the game was in it.

Each battlefield scrolls by itself, so both players' life and hands stay in view. The background of each half shows that deck's colors, as far as the game has shown them.

"What happened" has one short line for each move by either player, grouped by turn. Hover over or click a line marked "why" to read the model's reason. "hit own side" means a spell or ability damaged its own player or their card. Forge's full log is folded away below. Forge's own AI does not explain itself, so it has no reasons.

**Reading the table.** The lands in a hand stand at the left, equal names together. A card that came into a hand this turn says `new`. When a turn begins, whose it is flies over the table. While you wait, the page says what goes on, such as `Ben may answer Burst Lightning.` `Read the cards`, under the title, lists every card in sight with its cost, type and text. It works with the keyboard, the mouse and touch. While the game waits for you, the title of the question starts with `Your move:` and the strip has an edge. The half of the player whose turn it is has an edge too, and a badge such as `Your turn`. When several of your triggers happen at once, the page puts them in the order that Forge's AI would use, and says so, with a button `Order them myself`. With the box `Put my triggers in order for me`, under "What Forge decides for you", off, you pick the one that happens first, then the next. When a game is over, the page says who won, why and on whose turn, such as `Ben's life went to 0 on your turn 6.`, and names the card when damage did it. In a game that you play, the text of your own cards comes as soon as you can see them, except for a card that is also on the battlefield.

You can pause, step back and replay. Finished games stay in `games/`. The app lists them after you press Cancel in its menu, and `python3 viewer.py` opens them too.

**The chance to win.** After the number of cards in a player's library, the page says such as "62% to win". It is an estimate from the life, lands, creatures and cards in hand at the start of the turn, from a model that learned from games between Forge's AI and small local models. In your own game you see only yours, worked out from what you can see. A game with a friend shows none, and neither does Brawl, Commander or a game between two people. It needs no Python and no package. The button `Chance` under the board opens a graph of this number over all turns, and a click on it goes to that turn (spec 081). `training/export.py` puts the model into the page, after a change of `training/model.py` (spec 072).

Turns are counted for each player, as players do: "Ada's turn 3" is the third turn Ada takes. The files in `games/` keep Forge's number, which counts the turns of both players in one row.

## The app

[Running it](#running-it) says how to start it. `magic-table-java.command` takes the app's options, such as `--no-browser`, which keeps it from opening the browser. The options must have no spaces in them.

You can also start it with Gradle, with `JAVA_HOME` set to the JDK:

    ./gradlew -q :app:run

Options then go into `--args`, such as `--args="--no-browser"`.

The page opens with the New game menu. New game and Stop work, and one Start can play up to 100 games in a row. Finished games are in the list after Cancel. You can play a seat against Forge's AI, a local model or a [friend](#play-with-a-friend), one game at a time. Or watch Forge's AI and local models play each other. No model is needed.

**Local models.** The menu also lists the models that LM Studio or Ollama offer on this computer, for either seat or both, with the votes and help settings. You can watch a model play, with its reasons, or play against one, and then its reasons show when the game is over. The app does not talk to a model itself. It starts `pilot.py` for that, so local models need Python 3.9 or newer and the `pilot.py` in this folder. The app takes `python3` or `python`. To use another one, set `PYTHON` to its path. Without Python the app does everything else, and the menu says why there are no models. For a model server on another computer, use the older menu, with `python3 app.py --url ADDRESS`.

You can also name a deck from `decks/` for each seat, to play one game without the menu:

    ./gradlew -q :app:run --args="--deck-a=red --deck-b=auras"

The games are saved in `games/` like any other. With `./gradlew`, the card data has to be unpacked first, which `magic-table-java.command` or playing any game with Python does. If it is not, the app says how.

**Playing in the browser.** Pick `Me` as the pilot of one seat, and Forge's AI or a local model for the other, and press Start. You are at the bottom of the board. The question stands in a strip across the middle, under the phases. Answer it by clicking a card or a player. What no card can answer is a button in the strip. Pass and End turn stand at the right, each with what it will skip. A phase with a ring is one you can click to get there. A long list opens over the board, and you can fold it away. After a mulligan you see all seven cards and press `Keep` or `Mulligan`. You pick the cards for the bottom only after you keep. If you would end your turn with a land left to play, the page asks first. Everything also works with Tab and Enter.

**What happens.** The toughness on a card is what is left after damage, with the number in red. `💫` marks a creature that came this turn. While you follow a live game, what changed moves for a moment: a new permanent drops in, a damaged creature shakes, and a life total that changed shows by how much. With your system's setting for less motion, only the colors and the numbers show. In your own game the cards in your hand have their pictures, as long as the hand fits in one line and leaves your creatures their room.

**Faces.** The pictures of Ada and Ben show who is in trouble. They look worried under 10 life, beaten up under 5, and are skeletons at 0. In Commander, damage from one commander counts too: a red ring goes round the picture and is full at 21, with a number such as `18/21`. Point at it to see which commander. The worried look starts at 12 damage, the beaten one at 17 and the skeleton at 21.

**Sounds.** While you follow a live game, a spell that is cast has a whoosh: rising if it is yours, lower and falling if not. Damage to a creature or a planeswalker has a short hit, a player who loses life a deeper one, and the start of your own turn a soft chime. A game that you play ends with a short fanfare when you win, and with three falling notes when you lose. They play after your first click or key on the page, also while the page is in the background. `Sound on` at the top turns them off, and your browser keeps the choice.

**Seeing what you choose from.** When you choose among cards that are not on the board, such as the top cards of your library, the page shows them large. Point at one to read it. For surveil and scry there are two piles, and a click moves a card from one to the other. The button below says what you are about to do. The modes of a spell stand below it on the stack, and an ability or a trigger is a box of its own, not a card. A card says what was named or which color was chosen for it. A hand that you cannot see is drawn as backs of cards with their number.

**Clicking the cards.** A card with a gold edge can be clicked, and does what its button does, with one difference: for a lone attacker or block the button sends at once, and a click on the card only picks it. A card in your hand with one choice is played at once, unless that choice costs something else than the card says, such as evoke: then its list opens and says what that means. Every other card opens a small list first, so a wrong click sacrifices nothing. A target takes one click. So does an attacker or a block: to block, click your creature and then the attacker. The same again takes it back, and "Done" sends it, also when there is only one. To pick a player, click the name beside their life. After "Tap lands yourself", a click on a land taps it, and that stays on until you cast something or pass. When the board has just changed, a click of the mouse on something that slid under it does nothing until you move the mouse.

**Paying.** Some cards, such as Deceit, do more if certain colors were spent on them. When more than one set of those colors can be paid, you are asked which effect you pay for. For an X, you are offered only numbers you can pay, also where the X is life or another cost that is not mana.

You pick what you sacrifice, exile, tap, untap, return, put back, reveal or behold to pay a cost, and which counters you remove. Cards on the board or in your hand are clicked there, and `Done` pays. Cards in your graveyard are in the window for choices. For evidence and crew the page adds up what you pick. `Go back` takes the spell back, and nothing is paid. With exactly as many cards as are needed, they are taken without a question. A card with an extra cost that you cannot pay says why when you click it.

You also decide about a cost that comes up while you cast, such as casualty, conspire, offspring, multikicker, replicate, squad and harmonize. The page asks whether you want to pay it, or how many times. `Cast it without` pays nothing extra. For harmonize the page asks which creature to tap to pay less, and `Tap no creature` pays the whole cost. `Go back` takes the spell back. You are not asked if you cannot pay it.

**Naming a card.** Some cards ask you to name a card. The page lists names under the box while you type, and a name that is nearly right is found too. You can also describe the card, such as `black blue land that becomes a 4/4 shark`. Names that the other player has shown stand first, then those of your deck. Pick a name with a click, or with the arrow keys and Enter, and send it with `Done`. Nothing in the list depends on cards that you have not seen.

**When you are asked.** In your main phases and after your attack. In the other player's turn after attacks, after blocks and at the end, and before the attack when a permanent of theirs has just become a creature, such as an animated land or a crewed vehicle. You need something to play for that. You are always asked when you can respond to something on the stack. `Full control`, at the top, asks you at every step at which you may act, on both turns, also with nothing to play. It is for your seat only, nothing tells the other player, and it lasts until you turn it off or the game ends. Your friend has the button too.

**Following the opponent.** Each move of the opponent, and each new turn of theirs, is shown by itself, and the question waits for them. A move stays for twice the time set at "Replay speed": 1.6 seconds at Normal, 3.2 at Slow and 0.6 at Fast. "Skip" or the space bar ends them at once. With each question, "Since your last action" lists what happened. The gold line in the strip starts with the same words and tells the main of it, also when the other player had a whole turn. Point at it to read all of it.

**Cards on cards, and the piles.** An Aura or Equipment is a line on the card it is attached to: point at the line, or reach it with Tab, for its text, and click it where it can be chosen. One on a land keeps its own card. A card that has copied another says so, and its text is what it is now. Click `graveyard` or `exile` beside a name to read every card there, newest first. While a ward of the other player waits, the page says that you will be asked to pay.

**Lands.** A nonbasic land is a card with its picture and its mana below it. Basic lands, and all lands where the cards are small or a picture is missing, are small tiles. Each round sign is a color that the land can make now. An empty ring with a gray letter is a color that it cannot make now, and the window for the card says which. Equal lands are one tile with their number. Tapped ones stand apart, lean and say `tapped`. A star after the name means that the land can do more than make mana. The window for a land says its special rules in plain words, such as `Enters tapped, unless you control a Swamp.` The bar of each player says how many of their lands are untapped.

**Card pictures.** The Java app shows the pictures of cards, from [Scryfall](https://scryfall.com): small beside each card on the battlefield and in your own hand, and large when you point at a card, also a land or a card in another hand. It is on at first. Turn it off with `--pictures=no`, and on again with `--pictures=yes`. The app remembers the choice. `python3 app.py` and `python3 viewer.py` show no pictures.

    ./gradlew -q :app:run --args="--pictures=no"

- **What Scryfall learns.** The names of the cards that show up, and your computer's internet address. The app asks only for a card that the page shows you, so never for one in a hidden hand. A game with a friend is different: when it starts, the app asks for all cards of both decks, so Scryfall also learns the names of those that never show up.
- **Where they are.** A picture is fetched when the card first shows up, and kept in `pictures/`, which is never committed. You can delete it, but that also forgets `--pictures=no`, so pictures are on again at the next start. Saved pictures show without a network. A card without a picture looks as it always did.
- **Which picture.** The newest printing of the card. A token gets one only if it is certain which token it is.

> Magic Table is unofficial Fan Content permitted under the Fan Content Policy. Not approved/endorsed by Wizards. Portions of the materials used are property of Wizards of the Coast. ©Wizards of the Coast LLC.

Forge still decides some things for you, and "What Forge decides for you" lists them on the page. Above all, it picks the lands that pay, unless you tap them first with "Tap lands yourself". It also decides which creatures and cards pay for convoke, improvise and delve. A spell can be taken back while you are asked what pays its cost, and not later.

While you play, Concede, at the top, gives up the game, which counts as a loss. Stop, at the top, throws it out, which counts for nobody. Both ask first. When the game is over, the page shows both hands. A reload brings the open question back. Anyone who can open the page on your own computer can ask for your seat. A friend you [invite](#play-with-a-friend) cannot.

**A coach.** While you play Forge's AI or a local model, a local model can say which move it would make and why. It is off unless you choose one: **Coach** in the New game window, or **Coach** at the top during the game. It needs a local model, as above.

- **What you see.** The move and the reason stand in the strip, and a suggested button has an outline and the word `Coach`. A card, a player or a spell that you would click for it has the small word `Coach` too, and so does the choice in the list that a card opens. Under the advice stands how well the model has played against Forge's AI, or that nobody has measured it. You never wait for it, and it plays nothing: every move is yours.
- **What it sees.** Only what you see: your own seat. It is not told your deck list or what happened earlier. It has the combat math and the guardrails of the models, which may leave it fewer moves, while you see every option.
- **Only against an AI.** A game with a friend or between two people has no coach, and neither has Brawl or Commander.
- **What is saved.** A coached game keeps each suggestion and what you did. When the game is over, and in its replay, "What happened" says how often you followed it. The index of games marks the game as coached, and the data for the chance to win leaves it out.

**Brawl and two-player Commander.** Choose the format at the top of the New game window. The lists then have the decks of that format, and the pilots are you, a [friend](#play-with-a-friend) if the app has friends, and Forge's AI. A local model cannot play these yet. The command line plays them between two of Forge's AIs:

    ./gradlew -q :app:run --args="--format=brawl --deck-a=torbran --deck-b=torbran"

`play.py`, `table.py` and `app.py` play 60-card games only. The page shows each commander, what it costs to cast now, and commander damage. The cost is in mana: convoke, delve and the like are not taken off.

- **Casting your commander.** When you can, its card lies beside your hand, marked "command zone", and there is a button for it. From the command zone it costs {2} more for each time you cast it from there before, and the choice says so, such as `Cast Danitha Capashen, Paragon, {2}{W} plus {2}`.
- **Putting it back.** When your commander dies or is exiled, the page asks whether to put it into the command zone. When it would go to your hand or your library, it asks before, and says which of the two. From your hand you could cast it without the extra {2}. In your library it is as good as gone.

If the server stops answering, the page says that it is not live, dims the board and keeps trying to reconnect. When a set of games ends, the page shows the final score.

## Play with a friend

A friend can play the other seat from their own computer, in a game of the Java app. They connect through [Tailscale](https://tailscale.com), to the one computer you share with them. Nothing is opened to the internet or to your Wi-Fi.

**Your friend needs the Tailscale app, installed and connected.** The invitation alone is not enough. They need no Java, no Python and no copy of this project.

Below, `my-computer.tail1234.ts.net` is made up. Use the address that Tailscale shows you.

1. **You:** install Tailscale and sign in. Look at the name of your computer there. The next step writes it to a public list of certificates, so change it first if it says too much.
2. **You:** turn on MagicDNS and HTTPS certificates for your network, on the DNS page of Tailscale's admin console. Then run:

       tailscale serve --bg --https=443 http://127.0.0.1:8797

   On Windows, type it in PowerShell: open the Start menu, type `PowerShell` and press Enter. If it says that it does not know `tailscale`, type `& "C:\Program Files\Tailscale\tailscale.exe"` in place of `tailscale`.

   It shows your address, such as `https://my-computer.tail1234.ts.net`. On a Mac, if there is no command `tailscale`: with the app from Tailscale's website, install the command line from the app's settings. With the app from the App Store, use `/Applications/Tailscale.app/Contents/MacOS/Tailscale` instead of `tailscale`.
3. **You:** limit shared friends to that port, with this rule under `grants` in the access controls:

       {"src": ["autogroup:shared"], "dst": ["*"], "ip": ["443"]}

   Look for another rule that allows them more. A rule with `"src": ["*"]` covers your friend too. Change it to `"src": ["autogroup:member"]`, which is only the people of your own network.
4. **You:** share this one computer with your friend, by email, from the Machines page of the admin console. The invitation works once, and an unused one ends after 30 days.
5. **Your friend:** makes a Tailscale account, installs the app, accepts the invitation and stays connected.
6. **You:** start the app with your address.

   **With the [Windows download](#download-for-windows):** close Magic Table. Paste `%LOCALAPPDATA%\Magic Table Files` into the address bar of the Explorer and press Enter. The folder is there once Magic Table has run. Right-click in it, pick New, then Text Document, and name it `friends`. Windows adds `.txt`, which it may not show, so the file is `friends.txt`. Open it, paste your address as the only line, such as `https://my-computer.tail1234.ts.net`, and save. Start Magic Table again. You do this once: the file stays, also after an update. If the window says that `friends.txt` must hold only the address, put right what is in it. If `A friend` is not among the pilots, look at the name of the file: it must not be `friends.txt.txt`.

   **On a Mac or Linux,** in this folder, with `--friends=` and your address:

       ./magic-table-java.command --friends=https://my-computer.tail1234.ts.net

   It finds a JDK 21, unpacks the card data if needed and starts the app. It needs a network the first time.

   **Then, on Windows too,** pick `Me` for one seat and `A friend` for the other, press Start, and send your friend the link that the page shows. This works in Constructed, Brawl and Commander. In the last two you pick both decks there too, each player sees both commanders and the commander damage, and only a commander's owner is asked where it goes.
7. **To end it for good:** run `tailscale serve --https=443 off` (on Windows in PowerShell, with the full path of step 2 if `tailscale` is not known), and stop sharing the computer. Until then Serve stays on, also when the app is closed and after a restart. With the Windows download, also delete `friends.txt`.

**Never use `tailscale funnel` for this**, which opens the port to the whole internet, **or Tailscale's userspace mode** (`--tun=userspace-networking`), in which a friend could reach more than their own seat.

**The link.** One link is good for all your games together, until you close the app or press `New link`. It always gives the other seat of your newest game with a friend. When a game is over, your friend keeps the page open, and it goes on by itself to the next game that you start with a friend. `Play again`, under the result, starts one with the same seats and decks, and `New game` lets you change them. Between games the friend sees the last board and result, and nothing of what you play without them. A friend who closed the page can open the same link again. **If the link got into the wrong hands,** whoever has it and your share can play that seat: press Stop if a game is on, then `New link`, and send the new one to your friend. The old link stops at once. A wrong or old link gives a page that says `This link does not work.` Your friend opens it in a browser and gets the board and their own seat, with no menu and no saved games. They see the card pictures too. Those come from your computer, not from Scryfall, all at the same moment, at the latest 2 minutes after the start, or 2 seconds for each picture still to be fetched if that is longer. With two 100-card decks that can be several minutes in the first game. A card whose picture was not there by then has its name and text for that game. A card that is in neither deck and is no token, such as one made during the game, has no picture on your own page until the game is over, unless it was saved before. They never see your hand or the names of the decks, also after the game.

**What a friend can guess, and you about them.** The table asks a person only when there is something to decide, so a wait tells that the other one can do something. With `Full control` a person is asked at every step, so a wait no longer tells that. The page and the log can also tell that something hidden changed, and the number behind a card that was shown says a little about the rest of the deck.

The owner of the computer runs the game, so your friend has to trust you. So far you pick both decks, and a friend who closes the page leaves the game waiting until they open the link again, or you press Stop or Concede.

## Help for small models

Small models are bad at arithmetic and easy to distract. So by default the table helps them:

- It works out the combat math and puts it in the prompt.
- It takes obvious mistakes off the menu. For example, removal is never aimed at the model's own side.
- It always plays a land when it can, keeps sensible opening hands (with lands that make the colors of a cheap card), and takes a guaranteed win, including burn plus an attack. The guaranteed win counts Hired Claw's attack trigger, and leaves out attackers that the burn could use up.
- It taps Cavern of Souls when that makes a creature uncounterable.
- With `--votes 5` it asks five times and takes the most common answer.

`--plain` turns off the first three. A few things stay on: duplicate actions, endless repeats and unpayable X values are left off the menu, forced choices are answered, and Cavern of Souls is tapped. An endless repeat is an action tried three times in a turn, or the same answer given three times to the same question while nothing in the game changes. The model gets extra tries if its answer cannot be used. After that, a safe legal move is made for it. The summary counts those moves. More than a few percent means the model is too small, or its context is.

### A trial: the target first

With help, some models rarely attack a planeswalker. `--target-first` asks such an attack as two questions: first who to attack, then which creatures. It applies only when there is a planeswalker to attack. It is a trial, to find out whether it wins more games, and is off unless you give it. It needs a model and help, so it cannot be used with `--plain` or `--compare`. To measure it, play two runs on the same deals, one with it, and compare them with `bench.py`.

    python3 play.py decks/red.txt decks/control_lantern.txt --ada local --ben ai --games 200 --deals 3 --save --target-first

## Does the help work?

The mirror test gives both sides the same deck, so 50% means the model plays as well as Forge's AI. Each round is played once plain and once with help. Both use the same number of votes (`--votes`, default 1), so help is the only difference.

    python3 play.py decks/red.txt decks/red.txt --ada local --ben ai --compare --games 20 --save

On a Mac you can double-click `mirror-test.command`, which does not save its results. It plays random deals. Expect either to run for hours.

The summary prints the range the true win rate could fall in. 20 games per arm is a quick look. Claiming an improvement takes at least 100 per arm.

### The same deals

Part of the difference between two results is who drew better. So a saved run plays a fixed list of deals. A deal is who begins, both opening hands and the order of both decks. With `--save` the list is 1, unless `--deals` says otherwise, and round N of a list is dealt the same way in every arm and every run. A shorter run plays the start of a longer one.

`--deals N` picks another list. It also works without `--save`, so Forge's AI in both seats can play the same deals. `--seed N` plays one game, or one `--compare` round, on one seed. The `result.txt` of a finished game has its seed. Without these three options the deals are random. A seed is never shown while you play.

This is the same deal, not the same game. A seed cannot fix this:

- Forge's AI works against a clock. On a busier computer it can choose differently.
- The model's answers vary, even to the same prompt.
- Games drift apart after the first different choice. The AI's thinking may also use up random numbers, so a later shuffle, a mulligan included, can come out differently.

Measured once, with two equal runs of 100 deals: a comparison needs about 57% of the games that it needs with random deals. That number is rough, and could be anywhere from about 40% to 80%.

Compare runs deal by deal:

    python3 bench.py FILE          # plain against with help, in one run
    python3 bench.py FILE FILE     # the first run against the second

A deal counts when both sides played it. If either game is void or a draw, the deal is left out. The verdict looks only at the deals that one side won and the other lost. With fewer than six of those it can never say "more than chance".

- A change tuned on list 1 may only fit those 100 deals. Before claiming that it helps, play a list that was not used while tuning.
- Play at least 100 deals per arm. Do not stop a run when the numbers look good.
- Do not use the computer for other heavy work during a run, because of the AI's clock.

### Saved results

`--save` writes each run to a new file in `benchmarks/`. It needs a local or a cloud model in one of the seats. A file names a cloud model and counts its calls and tokens, and does not name the service. `python3 bench.py` lists every saved run. Commit these files. Only quote a run that finished and was made from committed code: its line has no `+` after the commit and does not end in `unfinished`.

Under a run, a second line counts three blunders of the model: damage aimed at its own side, turns it ended while it could cast a creature, and Fanatical Firebrand sacrificed for nothing. Each is how many times out of how many chances. With help the first has no chances, and the last is only counted with help. These counts describe. They do not change a win rate or a verdict.

Saved games can be counted too, from one folder name in `games/` to another:

    python3 tools/blunders.py FIRST LAST

A spec can name its measurement and its pass mark. `python3 tools/measure.py NNN KIND` runs it from committed code with Gemma 3 4B in LM Studio, and prints a table and a verdict (see `specs/README.md`).

The prompt has changed since some results were saved. It now calls the two players "you" and "opponent" instead of using their names. Do not compare plain results from before that change with plain results after it, or results with help from before with results with help after. The one exception is the before and after check of the change itself (spec 005).

## Decks

Decks are text files in `decks/`, with 60 cards. The simplest one has a line `count card name` for each card:

    4 Lightning Strike
    20 Mountain

A deck as Arena exports it works too, so you can paste it into a file:

    About
    Name Burn

    Deck
    4 Lightning Strike (DMU) 137
    20 Mountain

    Sideboard
    2 Shock

A set in brackets and a number after it are ignored, and so is an `About` part. A sideboard and a companion are read and not played: the games are single games, and a card that looks for one outside the game finds nothing. Names must match Forge's, and a deck with an unknown card or a line that is not understood is refused. The card data is a copy from December 2026, so newer cards are missing.

**For a 60-card deck a game checks no more than that.** It does not check the size, the number of copies, banned cards or legal sets.

Brawl and Commander decks are in `decks/brawl/` and `decks/commander/`. A line `Commander` comes before the commander, or before two partners, and a line `Deck` before the other cards:

    Commander
    1 Danitha Capashen, Paragon

    Deck
    1 Sol Ring (C21) 263
    98 Plains

Sets and an `About` part are ignored here too, but a deck with a `Sideboard` or a `Companion` is refused. There are 100 cards with the commander, in both formats. The 60-card Brawl of Arena is not supported.

A game does not start with a deck that breaks these rules: a commander that can be one, partners, 100 cards, one of each card except basic lands and cards that allow more, the commander's colors, and cards that Forge knows. **For the decks of the repository, banned cards are not checked, and neither are the sets that are legal in Brawl.** Your own decks are checked for both before a game from the menu (see "Your own decks").

### Your own decks

In the app's menu, open **New game** and press **Your decks**.

1. In Arena, export a deck. It is then on your clipboard.
2. Paste it into the box, pick its format and press **Check**. A problem with a line number is a button that selects that line. Correct the text and check again.
3. Give the deck a name and press **Save**. A deck with problems can be saved too, if every line is understood and every card exists, so an unfinished deck is kept.
4. **Play it** saves, then opens the New game window with the format, the deck and `Me` for Ada. Pick the opponent and press Start.
5. To take a deck back, open it, press **Copy**, and press Import in Arena's decks.

The formats are Standard, Pioneer, Modern, Historic, Any cards, Brawl and Commander. A deck of the repository can be opened and changed, and saving it makes a deck of your own.

**What is checked:** that every card exists, the size, the number of copies, banned cards and legal sets. A deck for Any cards is checked for its size and copies only. The card data and the lists are a copy from December 2026. Cards that Arena has changed, with `A-` before the name, may be reported as not legal.

**What is not checked:** a companion, against the banned list and the legal sets, and whether Arena takes the text back exactly as it gave it. A game from the command line does not check your decks against their format.

**Where they are:** `decks/mine/FORMAT/NAME.txt`, where `FORMAT` is `standard`, `pioneer`, `modern`, `historic`, `any`, `brawl` or `commander`, such as `decks/mine/standard/Burn.txt`. Git ignores this folder, so your decks are not published, and git does not back them up either. A name has up to 40 letters from A to Z, digits, spaces, `-` and `'`, and begins and ends with a letter or a digit. A link below `decks/mine/` is left out. The app does not delete a deck: do that in the folder. Saving under another name or format makes a new file, but a change of only upper and lower case renames the file.

The New game menu lists your decks under their format, such as `Burn (Standard)`: the 60-card decks under Constructed, and your Brawl and Commander decks under Brawl and Commander. Before it starts a game from the menu, it checks your own decks again and says why one does not fit. The command line plays your decks without that check, such as `--deck-a=mine/standard/Burn` or `--format=brawl --deck-a=mine/brawl/Mice`. In a set of several games, each game reads the file anew and only the first check is made, so do not change a deck while its set runs.

### How the cards of a deck did

After many games, this makes a table of one deck's cards:

    python3 tools/deck_report.py Mono-Red

For each card it shows how many copies were drawn, how many of those were played and how many were still in hand at the end. It also shows how often the deck won with the card drawn and without it, and the difference with its margin. With fewer than 30 games on either side it says `too few games`. Cards that are hardly ever played are listed again, because that is often about the pilot.

What was cast comes from the game's `gamelog.txt`. A game without a whole one is counted from its replay, where some casts can be missing, and a line says how many such games there are.

`--against DECK` takes only games against that deck. `--pilot TEXT` takes only games in which this deck's pilot has that text in its name, and `--label TEXT` only games whose label has it. `--games FOLDER` reads another folder than `games/`. It only reads.

A long game shows more cards, so a card can look good or bad because of when games end. With many cards, one or two differences beyond their margin are normal by chance.

## Limitations

- Small local models play badly. The help stops the worst mistakes, but it does not make them good. Expect them to lose to Forge's AI much of the time.
- Forge's AI is a decent opponent, not an expert.
- Secrecy between two agents on one computer rests on their keys. The key is typed on the command line of `seat.py`, so an agent that went looking could find the other one in the process list. `PILOT.md` tells them not to. Nothing stops them.
- Anyone logged in to the same computer could open the viewer while a game is running. It is not reachable from other computers, except for the one seat of a friend you [invite](#play-with-a-friend).
- Some rare choices are still made by Forge's AI on the pilot's behalf.
- Games are single games. There is no sideboarding.

## Changing the code

Changes start from a spec. `INTENT.md` says what the project is for, `docs/ARCHITECTURE.md` how it works, and `specs/README.md` how a spec becomes code. Coding agents follow `AGENT_PROTOCOL.md`.

    make verify    # specs and tests, needs a JDK 21
    make smoke     # one real game between two AI pilots
    make java      # after editing the Java source

`make verify` also tests the Java. It needs a JDK 21, and a network the first time, for Gradle, the jars and JUnit. It never touches `runtime/`, because the tests unpack their own copy of the engine into `build/engine`. The app needs a JDK 21 too, and gets Gradle and its libraries by itself. `play.py` and `app.py` need only Java 21 or newer.

`make java` uses Gradle, which comes with the repository. Set `JAVA_HOME` to a JDK 21 first, because Gradle may not find it by itself. With Homebrew:

    export JAVA_HOME="$(brew --prefix openjdk@21)/libexec/openjdk.jdk/Contents/Home"

The first build needs a network. Do not run `make java` during a game or a benchmark.

To rebuild `runtime.zip` from Forge's source, run `make runtime`. See `THIRD-PARTY.md`.

`src/forge-changes.patch` has the changes to Forge, the controller among them. The patched Forge needs `SeatView.java`, from `src/main/java`, next to it to compile.

## Credits and licence

The engine and card data are the work of the [Forge](https://github.com/Card-Forge/forge) team and its contributors. This project adds the pilots, the viewer and a small patch.

The code is licensed under GPL-3.0, the same as Forge. See `LICENSE`. The licences of everything else in `runtime.zip` and in the download for Windows are listed in `THIRD-PARTY.md`.
