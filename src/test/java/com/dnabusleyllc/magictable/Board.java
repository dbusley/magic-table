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

  private final ClaudeController.Seat seat = new ClaudeController.Seat("You", "key");
  private final Game game;
  private final Player you, them;
  private final ClaudeController pilot;

  Board() {
    GameRules rules = new GameRules(GameType.Constructed);
    RegisteredPlayer p1 = new RegisteredPlayer(new Deck("you")),
        p2 = new RegisteredPlayer(new Deck("them"));
    p1.setPlayer(new ClaudeController.Lobby(seat));
    p2.setPlayer(new LobbyPlayerAi("Them", null));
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
    PhaseHandler ph = game.getPhaseHandler();
    ph.devModeSet(PhaseType.COMBAT_DECLARE_ATTACKERS, you, 3);
    Combat combat = new Combat(you);
    for (Card c : attackers) combat.addAttacker(c, them);
    ph.setCombat(combat);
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
