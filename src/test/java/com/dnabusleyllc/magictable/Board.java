// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import forge.*;
import forge.ai.*;
import forge.card.*;
import forge.deck.*;
import forge.game.*;
import forge.game.ability.*;
import forge.game.card.*;
import forge.game.combat.*;
import forge.game.cost.*;
import forge.game.phase.*;
import forge.game.player.*;
import forge.game.spellability.*;
import forge.game.zone.*;
import forge.util.*;
import java.util.*;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.Future;
import java.util.concurrent.FutureTask;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Function;

/**
 * A game that is never started, set up by hand. It begins in your first main phase, where "you" are
 * the seat that asks for facts.
 */
final class Board {
  static {
    loadCards();
  }

  // The calls and arguments of Duel.main.
  private static void loadCards() {
    String R = Duel.R, E = Duel.E;
    Lang.createInstance("en-US");
    Localizer.getInstance().initialize("en-US", R + "languages/");
    for (Map.Entry<String, List<String>> e :
        FileSection.parseSections(FileUtil.readFile(R + "lists/TypeLists.txt")).entrySet())
      CardType.Helper.parseTypes(e.getKey(), e.getValue());
    CardType.Constant.LOADED.set();
    for (String s : FileUtil.readFile(R + "lists/NonStackingKWList.txt"))
      if (s.length() > 1) CardUtil.NON_STACKING_LIST.add(s);
    new StaticData(
        new CardStorageReader(R + "cardsfolder", null, false),
        new CardStorageReader(R + "tokenscripts", null, false),
        null,
        null,
        R + "editions/",
        E + "custom/editions/",
        R + "blockdata/",
        R + "setlookup/",
        "LATEST_ART_ALL_EDITIONS",
        true,
        true,
        false);
    AiProfileUtil.loadAllProfiles(R + "ai/");
  }

  /** While this is a list, every new board has a person in your seat and is added to it. */
  static List<Board> persons;

  final ClaudeController.Seat seat;

  /** null unless a person has their seat too. */
  final ClaudeController.Seat theirSeat;

  final Game game;
  final Player you, them;
  final ClaudeController pilot;

  Board() {
    this(false);
  }

  /** person: whether a person plays your seat. */
  Board(boolean person) {
    this(GameType.Constructed, person);
  }

  Board(GameType format, boolean person) {
    this(format, person, "You");
  }

  /** name: what your player is called. The log is told only under the names of a real game. */
  Board(GameType format, boolean person, String name) {
    this(format, person, name, false);
  }

  /** A board with a person in both seats. */
  static Board twoPeople() {
    return new Board(GameType.Constructed, true, "You", true);
  }

  /** The same in this format. */
  static Board twoPeople(GameType format) {
    return new Board(format, true, "You", true);
  }

  private Board(GameType format, boolean person, String name, boolean both) {
    theirSeat = both ? new ClaudeController.Seat("Them", "their key", true) : null;
    seat = new ClaudeController.Seat(name, "key", person || persons != null);
    if (persons != null) persons.add(this);
    GameRules rules = Duel.rules(format);
    RegisteredPlayer p1 = new RegisteredPlayer(new Deck("you")),
        p2 = new RegisteredPlayer(new Deck("them"));
    p1.setPlayer(new ClaudeController.Lobby(seat));
    p2.setPlayer(both ? new ClaudeController.Lobby(theirSeat) : new LobbyPlayerAi("Them", null));
    game = new Match(rules, List.of(p1, p2), "Board").createGame();
    you = game.getPlayers().get(0);
    them = game.getPlayers().get(1);
    pilot = (ClaudeController) you.getController();
    game.setAge(GameStage.Play);
    game.getPhaseHandler().devModeSet(PhaseType.MAIN1, you, 3);
  }

  private Card put(Player owner, ZoneType zone, String name) {
    Card c = Card.fromPaperCard(StaticData.instance().getCommonCards().getCard(name), owner);
    owner.getZone(zone).add(c);
    // After the card has arrived, because arriving makes it sick.
    c.setSickness(false);
    game.getAction().checkStaticAbilities();
    return c;
  }

  /** A commander of this player, in the command zone. */
  Card commander(Player owner, String name) {
    Card c = put(owner, ZoneType.Command, name);
    owner.addCommander(c);
    return c;
  }

  /** An emblem, or another helper that Forge keeps in the command zone. */
  Card effect(Player owner, String name) {
    Card c =
        SpellAbilityEffect.createEffect(
            null, nowhere(owner, "Island"), owner, name, null, game.getNextTimestamp());
    owner.getZone(ZoneType.Command).add(c);
    return c;
  }

  Card yours(String name) {
    return put(you, ZoneType.Battlefield, name);
  }

  Card theirs(String name) {
    return put(them, ZoneType.Battlefield, name);
  }

  Card inHand(String name) {
    return put(you, ZoneType.Hand, name);
  }

  Card theirHand(String name) {
    return put(them, ZoneType.Hand, name);
  }

  Card yourExile(String name) {
    return put(you, ZoneType.Exile, name);
  }

  Card theirExile(String name) {
    return put(them, ZoneType.Exile, name);
  }

  Card yourGraveyard(String name) {
    return put(you, ZoneType.Graveyard, name);
  }

  Card theirGraveyard(String name) {
    return put(them, ZoneType.Graveyard, name);
  }

  Card yourLibrary(String name) {
    return put(you, ZoneType.Library, name);
  }

  Card theirLibrary(String name) {
    return put(them, ZoneType.Library, name);
  }

  /** A card that is in no zone. */
  Card nowhere(Player owner, String name) {
    return Card.fromPaperCard(StaticData.instance().getCommonCards().getCard(name), owner);
  }

  /** A permanent that one player owns and the other controls. */
  Card holds(Player owner, Player holder, String name) {
    Card c = Card.fromPaperCard(StaticData.instance().getCommonCards().getCard(name), owner);
    c.setController(holder, game.getNextTimestamp());
    holder.getZone(ZoneType.Battlefield).add(c);
    return c;
  }

  /** A token of yours on the battlefield, from Forge's script of that name. */
  Card token(String script) {
    Card c = Card.fromPaperCard(StaticData.instance().getAllTokens().getToken(script), you);
    c.setGamePieceType(GamePieceType.TOKEN);
    you.getZone(ZoneType.Battlefield).add(c);
    c.setSickness(false);
    return c;
  }

  /** Turns the card face down where it is. */
  Card faceDown(Card c) {
    // Forge gives the card its hidden number only this way.
    c.turnFaceDown(true);
    return c;
  }

  /** Puts a spell of theirs on the stack, aimed at these. */
  SpellAbility theyCast(String name, GameObject... targets) {
    Card c = Card.fromPaperCard(StaticData.instance().getCommonCards().getCard(name), them);
    game.getStackZone().add(c);
    SpellAbility sa = c.getFirstSpellAbility();
    sa.setActivatingPlayer(them);
    for (GameObject t : targets) sa.getTargets().add(t);
    game.getStack().add(sa);
    return sa;
  }

  /** A creature of yours enters from your hand, and what triggers on that waits for the stack. */
  Card enters(String name) {
    Card c = inHand(name);
    game.getTriggerHandler().resetActiveTriggers();
    return game.getAction().moveToPlay(c, null, AbilityKey.newMap());
  }

  /** Puts what has triggered on the stack. The names of the cards there, the top first. */
  List<String> stackTriggers() {
    game.getTriggerHandler().runWaitingTriggers();
    game.getStack().addAllTriggeredAbilitiesToStack();
    List<String> r = new ArrayList<>();
    for (var on : game.getStack()) r.add(on.getSpellAbility().getHostCard().getName());
    return r;
  }

  /** The views the seat was given so far. */
  List<String> views() {
    return seat.views;
  }

  /**
   * Asks the pilot through this call, with these answers ready, and returns what the call returns.
   * A question that is not answered by them would wait for ever.
   */
  <T> T ask(Function<ClaudeController, T> call, String... answers) {
    // A queue from an earlier turn would be dropped.
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    seat.in.addAll(List.of(answers));
    return call.apply(pilot);
  }

  /**
   * The same over the seat's channel, one answer for each question, for answers that are refused.
   * The table drops what is queued behind those.
   */
  <T> T talk(Function<ClaudeController, T> call, String... answers) throws Exception {
    return talkAfter(call, () -> {}, answers);
  }

  /** The same, doing something while the first question waits for its answer. */
  <T> T talkAfter(Function<ClaudeController, T> call, Runnable meanwhile, String... answers)
      throws Exception {
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    var result = CompletableFuture.supplyAsync(() -> call.apply(pilot));
    for (String answer : answers) {
      seat.request(List.of(), 10_000);
      meanwhile.run();
      meanwhile = () -> {};
      // Several lines are sent together, as a pilot may queue commands.
      List<String> sent = new ArrayList<>(List.of("D" + seat.prompts));
      sent.addAll(List.of(answer.split("\n")));
      seat.request(sent, 0);
    }
    return result.get(10, TimeUnit.SECONDS);
  }

  /** The same, doing something at every question before it is answered. */
  <T> T talkAlong(Function<ClaudeController, T> call, Runnable meanwhile, String... answers)
      throws Exception {
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    var result = CompletableFuture.supplyAsync(() -> call.apply(pilot));
    for (String answer : answers) {
      seat.request(List.of(), 10_000);
      meanwhile.run();
      seat.request(List.of("D" + seat.prompts, answer), 0);
    }
    return result.get(10, TimeUnit.SECONDS);
  }

  /** The same, with a command already queued that was meant for an earlier turn. */
  <T> T talkWithStale(Function<ClaudeController, T> call, String stale, String answer)
      throws Exception {
    seat.in.add(stale);
    pilot.batchTurn = -1;
    var result = CompletableFuture.supplyAsync(() -> call.apply(pilot));
    seat.request(List.of(), 10_000);
    seat.request(List.of("D" + seat.prompts, answer), 0);
    return result.get(10, TimeUnit.SECONDS);
  }

  /**
   * Asks the pilot on a thread of its own, as a game does, and leaves the answers to the caller.
   */
  <T> Future<T> start(Function<ClaudeController, T> call) {
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    FutureTask<T> task = new FutureTask<>(() -> call.apply(pilot));
    Thread thread = new Thread(task);
    thread.setDaemon(true);
    thread.start();
    return task;
  }

  /** A step of this turn of theirs or yours, from which the game is then played on. */
  void begin(PhaseType phase, boolean yourTurn) {
    step(phase, yourTurn);
    game.getPhaseHandler().setPriority(yourTurn ? you : them);
  }

  /** What a person is asked while the game is played: their view. The answer is the return. */
  interface Answers {
    String to(ClaudeController.Seat asked, Map<String, Object> view);
  }

  /**
   * Plays the game on, on a thread of its own as the table does, until this holds before a step of
   * the engine. Every question of a person is answered.
   */
  void play(BooleanSupplier until, Answers answers) throws Exception {
    Future<?> playing =
        start(
            p -> {
              while (!until.getAsBoolean() && !game.isGameOver())
                game.getPhaseHandler().mainLoopStep();
              return null;
            });
    List<ClaudeController.Seat> seats = new ArrayList<>(List.of(seat));
    if (theirSeat != null) seats.add(theirSeat);
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(15);
    while (!playing.isDone()) {
      if (System.nanoTime() > end) throw new AssertionError("the game does not go on\n" + text());
      for (ClaudeController.Seat s : seats) {
        String open = s.requestView(List.of(), 5);
        if (!open.startsWith("{\"decision\"")) continue;
        Map<String, Object> read = SeatText.map(Json.read(open));
        String answer = answers.to(s, SeatText.map(read.get("view")));
        s.requestView(List.of("D" + SeatText.num(read, "decision"), answer), 0);
      }
    }
    playing.get();
  }

  /** Whether the game is at this step of this turn. */
  boolean at(PhaseType phase, boolean yourTurn) {
    PhaseHandler ph = game.getPhaseHandler();
    return ph.getPhase() == phase && ph.getPlayerTurn() == (yourTurn ? you : them);
  }

  /** Resolves this card's ability that makes a creature, as if its player had used it. */
  void animate(Card c) {
    SpellAbility sa =
        c.getSpellAbilities().stream()
            .filter(a -> a.getApi() == ApiType.Animate)
            .findFirst()
            .orElseThrow();
    sa.setActivatingPlayer(c.getController());
    game.getStack().add(sa);
    game.getStack().resolveStack();
    if (!c.isCreature()) throw new AssertionError(c + " is no creature\n" + text());
  }

  /** Everything the seat has been told, its own answers included. */
  String text() {
    return seat.all.toString();
  }

  void yourLife(int n) {
    you.setLife(n, null);
  }

  void theirLife(int n) {
    them.setLife(n, null);
  }

  /** Makes it their turn, with these attacking you. */
  Combat theyAttack(Card... attackers) {
    PhaseHandler ph = game.getPhaseHandler();
    ph.devModeSet(PhaseType.COMBAT_DECLARE_ATTACKERS, them, 4);
    Combat combat = new Combat(them);
    for (Card c : attackers) combat.addAttacker(c, you);
    ph.setCombat(combat);
    return combat;
  }

  /** Your declare attackers step, with nothing declared yet. */
  Combat attacking() {
    PhaseHandler ph = game.getPhaseHandler();
    ph.devModeSet(PhaseType.COMBAT_DECLARE_ATTACKERS, you, 3);
    Combat combat = new Combat(you);
    ph.setCombat(combat);
    return combat;
  }

  /** Attackers are declared, and these of yours attack. */
  void youAttack(Card... attackers) {
    youAttackWith(attackers);
  }

  /** The same, with the combat to add blockers to. */
  Combat youAttackWith(Card... attackers) {
    PhaseHandler ph = game.getPhaseHandler();
    ph.devModeSet(PhaseType.COMBAT_DECLARE_ATTACKERS, you, 3);
    Combat combat = new Combat(you);
    for (Card c : attackers) combat.addAttacker(c, them);
    ph.setCombat(combat);
    return combat;
  }

  /** Moves on to this step, of your turn or of theirs. */
  void step(PhaseType phase, boolean yourTurn) {
    game.getPhaseHandler().devModeSet(phase, yourTurn ? you : them, yourTurn ? 3 : 4);
  }

  /** What facts prints when asked for at the question of which creatures attack. */
  List<String> factsAtTheAttack() {
    PhaseHandler ph = game.getPhaseHandler();
    ph.devModeSet(PhaseType.COMBAT_DECLARE_ATTACKERS, you, 3);
    Combat combat = new Combat(you);
    ph.setCombat(combat);
    pilot.batchTurn = ph.getTurn();
    seat.in.add("facts");
    seat.in.add("none");
    pilot.declareAttackers(you, combat);
    return seat.all.toString().lines().filter(l -> l.matches("  (FACT|LETHAL)\\b.*")).toList();
  }

  /** The sure attack when an ability of this card, written as in a card script, is used first. */
  int sureAttack(Card source, String script) {
    return sureAttack(source, script, "0");
  }

  /** The same, with a cost added to the ability's own, as the engine does for an additional one. */
  int sureAttack(Card source, String script, String extra) {
    SpellAbility sa = AbilityFactory.getAbility(script, source);
    sa.setActivatingPlayer(you);
    sa.getPayCosts().add(new Cost(extra, false));
    return pilot.sureAttack(them, sa);
  }

  /** What facts prints, line by line. */
  List<String> facts() {
    pilot.facts();
    return seat.all.toString().lines().toList();
  }

  /**
   * The same, asked for while the pilot has priority. Only then does facts know which spells may be
   * cast.
   */
  List<String> factsWithSpells() {
    // A queue from an earlier turn would be dropped, and the pilot would wait for ever.
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    seat.in.add("facts");
    seat.in.add("pass");
    pilot.chooseSpellAbilityToPlay();
    return seat.all
        .toString()
        .lines()
        .filter(l -> l.matches("  (FACT|LETHAL|WINCAST)\\b.*"))
        .toList();
  }

  /**
   * Picks this action while the pilot has priority, and returns the BURN line of its target
   * question.
   */
  String burnLine(String action) {
    pilot.batchTurn = game.getPhaseHandler().getTurn();
    seat.in.add(action);
    SpellAbility sa = pilot.chooseSpellAbilityToPlay().get(0);
    // Read only if the question has more than one answer.
    seat.in.add("#0");
    pilot.askTargets(sa);
    seat.in.clear();
    return seat.all
        .toString()
        .lines()
        .filter(l -> l.startsWith("  BURN "))
        .findFirst()
        .orElseThrow();
  }
}
