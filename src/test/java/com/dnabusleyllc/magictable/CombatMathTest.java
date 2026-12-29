// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.*;

import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityUtils;
import forge.game.ability.ApiType;
import forge.game.card.Card;
import forge.game.card.CounterEnumType;
import forge.game.phase.PhaseType;
import forge.game.spellability.SpellAbility;
import forge.game.trigger.TriggerHandler;
import java.lang.reflect.Method;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.function.Consumer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** Each board's answer is worked out by hand, and facts has to give the same. */
@Timeout(20)
class CombatMathTest {
  private static String attack(int total, int sure, int life) {
    return "  FACT Attacking with everything deals "
        + total
        + " if nothing blocks, and at least "
        + sure
        + " even against their best blocks. They have "
        + life
        + " life.";
  }

  private static String attacker(Card c, String pt, String blocks) {
    return "  FACT " + c.getName() + " " + pt + " id" + c.getId() + " attacking: " + blocks;
  }

  private static String hitBack(int n) {
    return "  FACT Their creatures on the board can hit back for up to "
        + n
        + " next turn. You have 20 life.";
  }

  private static String block(Card b, String pt, Card a, String apt, String result, int saves) {
    return "  FACT Your "
        + b.getName()
        + " "
        + pt
        + " id"
        + b.getId()
        + " blocking "
        + a.getName()
        + " "
        + apt
        + " id"
        + a.getId()
        + ": "
        + result
        + ", saves you "
        + saves;
  }

  private static boolean has(List<String> lines, String start) {
    return lines.stream().anyMatch(l -> l.startsWith(start));
  }

  @Test
  void oneBlockerStopsTheBiggestAttacker() {
    Board b = new Board();
    // The smaller one first, so the answer is right only if facts puts the biggest first.
    Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
    b.theirs("Grizzly Bears");
    assertEquals(
        List.of(
            attack(5, 2, 20),
            attacker(giant, "3/3", "blocked by Grizzly Bears 2/2: Grizzly Bears dies"),
            attacker(bears, "2/2", "blocked by Grizzly Bears 2/2: both die"),
            hitBack(2)),
        b.facts());
  }

  @Test
  void flyerWinsPastGroundBlocker() {
    Board b = new Board();
    Card drake = b.yours("Wind Drake");
    b.theirs("Hill Giant");
    b.theirLife(2);
    assertEquals(
        List.of(
            attack(2, 2, 2),
            "  FACT Attacking with everything WINS THE GAME unless they have a trick.",
            "  LETHAL id" + drake.getId(),
            attacker(drake, "2/2", "nothing they have can block it"),
            hitBack(3)),
        b.facts());

    Board alive = new Board();
    alive.yours("Wind Drake");
    alive.theirs("Hill Giant");
    alive.theirLife(3);
    List<String> lines = alive.facts();
    assertTrue(has(lines, attack(2, 2, 3)), lines.toString());
    assertFalse(has(lines, "  LETHAL"), lines.toString());
  }

  @Test
  void doubleStrikeCountsTwice() {
    Board b = new Board();
    Card ace = b.yours("Fencing Ace");
    assertEquals(
        List.of(attack(2, 2, 20), attacker(ace, "1/1", "nothing they have can block it")),
        b.facts());
  }

  @Test
  void firstStrikeKillsFirst() {
    Board b = new Board();
    Card knight = b.yours("Youthful Knight");
    b.theirs("Grizzly Bears");
    assertEquals(
        List.of(
            attack(2, 0, 20),
            attacker(knight, "2/1", "blocked by Grizzly Bears 2/2: Grizzly Bears dies"),
            hitBack(2)),
        b.facts());
  }

  @Test
  void deathtouchKillsAnything() {
    Board b = new Board();
    Card rats = b.yours("Typhoid Rats");
    b.theirs("Craw Wurm");
    assertEquals(
        List.of(
            attack(1, 0, 20),
            attacker(rats, "1/1", "blocked by Craw Wurm 6/4: both die"),
            hitBack(6)),
        b.facts());
  }

  @Test
  void indestructibleSurvives() {
    Board b = new Board();
    Card wurm = b.yours("Craw Wurm");
    b.theirs("Darksteel Myr");
    assertEquals(
        List.of(
            attack(6, 0, 20), attacker(wurm, "6/4", "blocked by Darksteel Myr 0/1: nothing dies")),
        b.facts());
  }

  @Test
  void damageWithoutABlock() {
    Board b = new Board();
    Card bears = b.yours("Grizzly Bears"), giant = b.theirs("Hill Giant");
    b.theyAttack(giant);
    assertEquals(
        List.of(
            "  FACT If you block nothing you take 3 and go to 17.",
            block(bears, "2/2", giant, "3/3", "Grizzly Bears dies", 3)),
        b.facts());

    Board low = new Board();
    low.yours("Grizzly Bears");
    Card killer = low.theirs("Hill Giant");
    low.yourLife(3);
    low.theyAttack(killer);
    assertEquals(
        "  FACT If you block nothing you take 3 and go to 0. THAT KILLS YOU, so you must block or"
            + " respond.",
        low.facts().get(0));
  }

  @Test
  void menaceNeedsTwoBlockers() {
    String open = "  FACT If you block nothing you take 3 and go to 17.";
    Board one = new Board();
    one.yours("Grizzly Bears");
    one.theyAttack(one.theirs("Boggart Brute"));
    assertEquals(List.of(open), one.facts());

    Board two = new Board();
    Card bears = two.yours("Grizzly Bears"), giant = two.yours("Hill Giant");
    Card brute = two.theirs("Boggart Brute");
    two.theyAttack(brute);
    assertEquals(
        List.of(
            open,
            block(bears, "2/2", brute, "3/2", "both die", 3),
            block(giant, "3/3", brute, "3/2", "both die", 3)),
        two.facts());
  }

  private static List<String> boltBoard(int theirLife) {
    Board b = new Board();
    b.yours("Goblin Piker");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(theirLife);
    return b.factsWithSpells();
  }

  @Test
  void burnPlusAttackWins() {
    List<String> wins = boltBoard(5);
    assertTrue(has(wins, "  WINCAST cast Lightning Bolt "), wins.toString());
    assertTrue(
        wins.contains(
            "  FACT Lightning Bolt aimed at the opponent does 3 and your attack does at least 2."
                + " They have 5 life. THAT WINS THE GAME unless they have a trick."),
        wins.toString());

    List<String> notYet = boltBoard(6);
    assertTrue(has(notYet, attack(2, 2, 6)), notYet.toString());
    assertFalse(has(notYet, "  WINCAST"), notYet.toString());
  }

  private static String counting(int damage, String cards) {
    return " That counts " + damage + " damage from attack triggers (" + cards + ").";
  }

  private static String burnWins(String spell, int does, int sure, int life) {
    return "  FACT "
        + spell
        + " aimed at the opponent does "
        + does
        + (sure > 0 ? " and your attack does at least " + sure : "")
        + ". They have "
        + life
        + " life. THAT WINS THE GAME unless they have a trick.";
  }

  private static String lethal(Card... attackers) {
    StringBuilder b = new StringBuilder("  LETHAL");
    for (Card c : attackers) b.append(" id").append(c.getId());
    return b.toString();
  }

  @Test
  void sacrificedCreatureDoesNotAttack() {
    Board b = new Board();
    b.yours("Fanatical Firebrand");
    b.yours("Hill Giant");
    b.theirLife(5);
    List<String> lines = b.factsWithSpells();
    assertTrue(has(lines, attack(4, 4, 5)), lines.toString());
    assertFalse(has(lines, "  WINCAST"), lines.toString());

    Board low = new Board();
    Card brand = low.yours("Fanatical Firebrand"), giant = low.yours("Hill Giant");
    low.theirLife(4);
    List<String> wins = low.factsWithSpells();
    assertTrue(wins.contains(lethal(giant, brand)), wins.toString());
  }

  @Test
  void burnLineLeavesOutTheSacrifice() {
    Board b = new Board();
    b.yours("Fanatical Firebrand");
    b.yours("Hill Giant");
    b.theirLife(5);
    assertEquals("  BURN 1 3 5", b.burnLine("activate Fanatical Firebrand"));
  }

  @Test
  void attackTriggerCounts() {
    Board b = new Board();
    b.yours("Hired Claw");
    b.theirs("Grizzly Bears");
    List<String> lines = b.facts();
    assertTrue(lines.contains(attack(2, 1, 20) + counting(1, "Hired Claw")), lines.toString());

    Board low = new Board();
    Card claw = low.yours("Hired Claw");
    low.theirs("Grizzly Bears");
    low.theirLife(1);
    List<String> wins = low.facts();
    assertTrue(wins.contains(lethal(claw)), wins.toString());

    Board two = new Board();
    two.yours("Hired Claw").setTapped(true);
    two.yours("Hired Claw");
    List<String> both = two.facts();
    assertTrue(
        both.contains(attack(3, 3, 20) + counting(2, "Hired Claw, Hired Claw")), both.toString());
  }

  private static List<String> clawBolt(int theirLife) {
    Board b = new Board();
    b.yours("Hired Claw");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirs("Grizzly Bears");
    b.theirLife(theirLife);
    return b.factsWithSpells();
  }

  @Test
  void burnPlusTriggerWins() {
    List<String> wins = clawBolt(4);
    assertTrue(has(wins, "  WINCAST cast Lightning Bolt "), wins.toString());
    assertTrue(wins.contains(burnWins("Lightning Bolt", 3, 1, 4)), wins.toString());

    List<String> notYet = clawBolt(5);
    assertFalse(has(notYet, "  WINCAST"), notYet.toString());
  }

  @Test
  void triggerThatCouldFailIsNotCounted() {
    Board hexproof = new Board();
    hexproof.yours("Hired Claw");
    hexproof.theirs("Grizzly Bears");
    hexproof.theirs("Leyline of Sanctity");
    List<String> lines = hexproof.facts();
    assertTrue(lines.contains(attack(1, 0, 20)), lines.toString());

    Board noLizard = new Board();
    noLizard.yours("Hired Claw").setTapped(true);
    noLizard.yours("Goblin Piker");
    noLizard.theirs("Grizzly Bears");
    lines = noLizard.facts();
    assertTrue(lines.contains(attack(2, 0, 20)), lines.toString());

    Board anyTarget = new Board();
    anyTarget.yours("Raging Regisaur");
    anyTarget.theirs("Grizzly Bears");
    lines = anyTarget.facts();
    assertTrue(lines.contains(attack(4, 0, 20)), lines.toString());

    Board myr = new Board();
    myr.yours("Hired Claw").setTapped(true);
    myr.yours("Maskwood Nexus");
    myr.yours("Iron Myr");
    myr.yours("Mountain");
    myr.inHand("Lightning Bolt");
    myr.theirs("Grizzly Bears");
    myr.theirLife(4);
    lines = myr.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
    assertTrue(lines.contains(attack(2, 1, 4) + counting(1, "Hired Claw")), lines.toString());

    Board bombardment = new Board();
    bombardment.yours("Hired Claw");
    bombardment.yours("Goblin Bombardment");
    bombardment.theirs("Grizzly Bears");
    bombardment.theirLife(2);
    lines = bombardment.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
    assertTrue(lines.contains(attack(2, 1, 2) + counting(1, "Hired Claw")), lines.toString());
  }

  @Test
  void oneCreatureCannotBlockMenace() {
    Board b = new Board();
    Card brute = b.yours("Boggart Brute");
    b.theirs("Grizzly Bears");
    b.theirLife(3);
    assertEquals(
        List.of(
            attack(3, 3, 3),
            "  FACT Attacking with everything WINS THE GAME unless they have a trick.",
            lethal(brute),
            attacker(brute, "3/2", "nothing they have can block it"),
            hitBack(2)),
        b.facts());
  }

  @Test
  void twoCreaturesCanBlockMenace() {
    Board b = new Board();
    Card brute = b.yours("Boggart Brute");
    b.theirs("Grizzly Bears");
    b.theirs("Hill Giant");
    assertEquals(
        List.of(
            attack(3, 0, 20),
            attacker(
                brute,
                "3/2",
                "only 2 or more of these together can block it: Grizzly Bears 2/2, Hill Giant 3/3"),
            hitBack(5)),
        b.facts());
  }

  @Test
  void bestBlocksWithMenace() {
    Board b = new Board();
    b.yours("Boggart Brute");
    b.yours("Grizzly Bears");
    b.yours("Grizzly Bears");
    b.theirs("Grizzly Bears");
    b.theirs("Grizzly Bears");
    List<String> lines = b.facts();
    assertTrue(lines.contains(attack(7, 3, 20)), lines.toString());
  }

  private static Board myrBolt(int theirLife) {
    Board b = new Board();
    b.yours("Iron Myr");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(theirLife);
    return b;
  }

  @Test
  void attackerThatCouldPayIsNotCounted() {
    List<String> notYet = myrBolt(4).factsWithSpells();
    assertFalse(has(notYet, "  WINCAST"), notYet.toString());
    assertEquals("  BURN 3 0 4", myrBolt(4).burnLine("cast Lightning Bolt"));

    List<String> boltAlone = myrBolt(3).factsWithSpells();
    assertTrue(has(boltAlone, "  WINCAST cast Lightning Bolt "), boltAlone.toString());

    Board piker = myrBolt(5);
    piker.yours("Goblin Piker");
    List<String> wins = piker.factsWithSpells();
    assertTrue(has(wins, "  WINCAST cast Lightning Bolt "), wins.toString());
    assertTrue(wins.contains(burnWins("Lightning Bolt", 3, 2, 5)), wins.toString());
  }

  @Test
  void attackerThatCouldBeSacrificedIsNotCounted() {
    Board b = new Board();
    b.yours("Goblin Bombardment");
    b.yours("Hill Giant");
    b.theirLife(4);
    List<String> lines = b.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());

    Board low = new Board();
    low.yours("Goblin Bombardment");
    low.yours("Hill Giant");
    low.theirLife(1);
    lines = low.factsWithSpells();
    assertTrue(has(lines, "  WINCAST activate Goblin Bombardment "), lines.toString());
  }

  private static List<String> stoke(int theirLife) {
    Board b = new Board();
    for (int i = 0; i < 4; i++) b.yours("Mountain");
    b.yours("Goblin Piker");
    b.inHand("Stoke the Flames");
    b.theirLife(theirLife);
    return b.factsWithSpells();
  }

  @Test
  void attackerThatCouldConvokeIsNotCounted() {
    List<String> lines = stoke(6);
    assertFalse(has(lines, "  WINCAST"), lines.toString());

    lines = stoke(4);
    assertTrue(has(lines, "  WINCAST cast Stoke the Flames "), lines.toString());
  }

  /** Hired Claw, after a change to its card, attacking into an empty board. */
  private static String changedClaw(Consumer<Card> change) {
    Board b = new Board();
    change.accept(b.yours("Hired Claw"));
    return b.facts().get(0);
  }

  private static Consumer<Card> param(String key, String value) {
    return c -> c.getTriggers().forEach(t -> t.putParam(key, value));
  }

  private static Consumer<Card> ability(String script) {
    return c ->
        c.getTriggers().forEach(t -> t.setOverridingAbility(AbilityFactory.getAbility(script, c)));
  }

  @Test
  void onlyASureTriggerIsCounted() {
    String counted = attack(2, 2, 20) + counting(1, "Hired Claw"), not = attack(1, 1, 20);
    assertEquals(counted, changedClaw(c -> {}));
    assertEquals(not, changedClaw(c -> c.getTriggers().forEach(t -> t.setSuppressed(true))));
    assertEquals(not, changedClaw(param("OptionalDecider", "You")));
    assertEquals(not, changedClaw(param("CheckSVar", "X")));
    assertEquals(not, changedClaw(param("ActivationLimit", "1")));
    assertEquals(not, changedClaw(param("TriggerZones", "Graveyard")));
    assertEquals(
        not, changedClaw(c -> c.getTriggers().forEach(t -> t.removeParam("ValidAttackers"))));
    String deals = "DB$ DealDamage | ValidTgts$ Opponent | NumDmg$ ";
    assertEquals(attack(3, 3, 20) + counting(2, "Hired Claw"), changedClaw(ability(deals + "2")));
    assertEquals(not, changedClaw(ability(deals + "X")));
    assertEquals(not, changedClaw(ability(deals + "1 | TargetMin$ 0")));
    assertEquals(not, changedClaw(ability(deals + "1 | SubAbility$ TrigDealDamage")));
    assertEquals(not, changedClaw(ability("DB$ DealDamage | ValidTgts$ Any | NumDmg$ 1")));
    assertEquals(not, changedClaw(ability("DB$ LoseLife | ValidTgts$ Opponent | LifeAmount$ 1")));
    assertEquals(not, changedClaw(ability("DB$ Draw | ValidTgts$ Opponent | NumDmg$ 1")));
  }

  @Test
  void triggerNeedsItsCardOnYourSide() {
    Board b = new Board();
    b.yours("Maskwood Nexus");
    b.yours("Goblin Piker");
    b.inHand("Hired Claw");
    b.theirs("Hired Claw").setTapped(true);
    assertEquals(attack(2, 2, 20), b.facts().get(0));

    Board arrived = new Board();
    arrived.yours("Hired Claw");
    arrived.yours("Hired Claw").setSickness(true);
    assertEquals(attack(3, 3, 20) + counting(2, "Hired Claw, Hired Claw"), arrived.facts().get(0));
  }

  @Test
  void noTriggerOnceAttackersAreDeclared() {
    Board b = new Board();
    b.yours("Hired Claw").setTapped(true);
    Card other = b.yours("Hired Claw");
    b.youAttack(other);
    assertEquals(attack(1, 1, 20), b.facts().get(0));
  }

  @Test
  void onlyTheCostsKnownToLeaveCreaturesAloneKeepTheAttack() {
    Board b = new Board();
    Card giant = b.yours("Hill Giant"), myr = b.yours("Iron Myr"), land = b.yours("Mountain");
    String burn = "AB$ DealDamage | ValidTgts$ Any | NumDmg$ 1 | Cost$ ";
    // The card that pays, the cost, and what is left of an attack for 3 and 1.
    record Use(Card card, String cost, int left) {}
    for (Use u :
        List.of(
            new Use(land, "T", 4),
            new Use(land, "Sac<1/CARDNAME>", 4),
            new Use(giant, "T", 1),
            new Use(giant, "Sac<1/CARDNAME>", 1),
            new Use(myr, "T", 3),
            new Use(land, "0", 4),
            new Use(land, "1", 3),
            new Use(land, "R T", 3),
            new Use(land, "PayLife<2>", 4),
            new Use(land, "Discard<1/Card>", 4),
            new Use(land, "AddCounter<1/LOYALTY>", 4),
            new Use(land, "SubCounter<2/LOYALTY>", 4),
            new Use(land, "SubCounter<1/P1P1>", 0),
            new Use(land, "AddCounter<1/P1P1>", 0),
            new Use(land, "Sac<1/Creature>", 0),
            new Use(land, "Sac<1/Artifact>", 0),
            new Use(land, "T tapXType<1/Creature>", 0),
            new Use(land, "Exile<1/CARDNAME>", 0),
            new Use(land, "PayEnergy<1>", 0),
            new Use(land, "Waterbend<2>", 0)))
      assertEquals(u.left, b.sureAttack(u.card, burn + u.cost), u.cost + " " + u.card);
  }

  @Test
  void theCardThatPaysGivesNoTrigger() {
    Board b = new Board();
    Card claw = b.yours("Hired Claw");
    b.yours("Hired Claw");
    // The other Hired Claw attacks for 1, and only its own trigger is left.
    assertEquals(2, b.sureAttack(claw, "AB$ DealDamage | ValidTgts$ Any | NumDmg$ 1 | Cost$ T"));
  }

  private static List<String> withSpell(String spell, int lands, int theirLife) {
    Board b = new Board();
    for (int i = 0; i < lands; i++) b.yours("Mountain");
    b.yours("Goblin Piker");
    b.inHand(spell);
    b.theirLife(theirLife);
    return b.factsWithSpells();
  }

  @Test
  void improviseAndHarmonizeCouldTakeACreature() {
    List<String> lines = withSpell("Bottle-Cap Blast", 5, 7);
    assertFalse(has(lines, "  WINCAST"), lines.toString());
    lines = withSpell("Bottle-Cap Blast", 5, 5);
    assertTrue(has(lines, "  WINCAST cast Bottle-Cap Blast "), lines.toString());

    lines = withSpell("Channeled Dragonfire", 1, 4);
    assertFalse(has(lines, "  WINCAST"), lines.toString());
    lines = withSpell("Channeled Dragonfire", 1, 2);
    assertTrue(has(lines, "  WINCAST cast Channeled Dragonfire "), lines.toString());
  }

  @Test
  void anotherSpellLeavesTheFirebrandAttacking() {
    List<String> lines = withSpell("Lightning Bolt", 1, 6);
    assertFalse(has(lines, "  WINCAST"), lines.toString());

    Board b = new Board();
    b.yours("Fanatical Firebrand");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(4);
    lines = b.factsWithSpells();
    assertTrue(lines.contains(burnWins("Lightning Bolt", 3, 1, 4)), lines.toString());
  }

  @Test
  void burnLineCountsTheTrigger() {
    Board b = new Board();
    b.yours("Hired Claw");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirs("Grizzly Bears");
    assertEquals("  BURN 3 1 20", b.burnLine("cast Lightning Bolt"));
  }

  private static String menaceAttack(String attacker, int n, String... blockers) {
    Board b = new Board();
    for (int i = 0; i < n; i++) b.yours(attacker);
    for (String s : blockers) b.theirs(s);
    return b.facts().get(0);
  }

  @Test
  void pastEightOneBlockerIsEnough() {
    assertEquals(
        attack(24, 24, 20), menaceAttack("Boggart Brute", 8, "Grizzly Bears").split("  LETHAL")[0]);
    assertEquals(attack(27, 24, 20), menaceAttack("Boggart Brute", 9, "Grizzly Bears"));
  }

  @Test
  void anAttackerThatNeedsThree() {
    String two = "Grizzly Bears";
    assertEquals(attack(9, 9, 20), menaceAttack("Pathrazer of Ulamog", 1, two, two));

    Board b = new Board();
    Card big = b.yours("Pathrazer of Ulamog");
    for (int i = 0; i < 3; i++) b.theirs(two);
    List<String> lines = b.facts();
    assertEquals(attack(9, 0, 20), lines.get(0));
    assertEquals(
        attacker(
            big,
            "9/9",
            "only 3 or more of these together can block it:"
                + " Grizzly Bears 2/2, Grizzly Bears 2/2, Grizzly Bears 2/2"),
        lines.get(1));
  }

  @Test
  void eachBlockerHasToBeAbleToBlock() {
    Board b = new Board();
    Card terror = b.yours("Sky Terror");
    b.theirs("Wind Drake");
    b.theirs("Grizzly Bears");
    List<String> lines = b.facts();
    assertEquals(attack(2, 2, 20), lines.get(0));
    assertEquals(attacker(terror, "2/2", "nothing they have can block it"), lines.get(1));
  }

  @Test
  void theMenaceOneCanBeTheBetterBlock() {
    Board b = new Board();
    b.yours("Goblin Piker");
    b.yours("Boggart Brute");
    b.theirs("Grizzly Bears");
    b.theirs("Grizzly Bears");
    assertEquals(attack(5, 2, 20), b.facts().get(0));
  }

  @Test
  void triggerStillCountsAtTheAttackQuestion() {
    Board b = new Board();
    Card claw = b.yours("Hired Claw");
    b.theirs("Grizzly Bears");
    b.theirLife(1);
    List<String> lines = b.factsAtTheAttack();
    assertTrue(lines.contains(attack(2, 1, 1) + counting(1, "Hired Claw")), lines.toString());
    assertTrue(lines.contains(lethal(claw)), lines.toString());
  }

  @Test
  void conspireCouldTakeACreature() {
    Board b = new Board();
    for (int i = 0; i < 4; i++) b.yours("Mountain");
    b.yours("Goblin Piker");
    b.yours("Goblin Piker");
    b.inHand("Burn Trail");
    b.theirLife(7);
    List<String> lines = b.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
  }

  @Test
  void casualtyCouldTakeACreature() {
    Board b = new Board();
    b.yours("Goblin Piker");
    Card bolt = b.inHand("Lightning Bolt");
    String cast = "SP$ DealDamage | ValidTgts$ Any | NumDmg$ 3 | Cost$ R";
    assertEquals(2, b.sureAttack(bolt, cast));
    bolt.addIntrinsicKeyword("Casualty:1");
    assertEquals(0, b.sureAttack(bolt, cast));
  }

  @Test
  void anOptionalAdditionalCostCouldTakeACreature() {
    Board b = new Board();
    for (int i = 0; i < 10; i++) b.yours("Mountain");
    b.yours("Goblin Piker");
    b.inHand("Explosive Singularity");
    b.theirLife(12);
    List<String> lines = b.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
  }

  private static List<String> strike(String source) {
    Board b = new Board();
    b.yours(source);
    b.yours("Mountain");
    b.yours("Goblin Piker");
    b.inHand("Lightning Strike");
    b.theirLife(5);
    return b.factsWithSpells();
  }

  @Test
  void manaFromAnotherCreatureLeavesNoSureAttack() {
    List<String> drum = strike("Springleaf Drum");
    assertFalse(has(drum, "  WINCAST"), drum.toString());
    List<String> altar = strike("Phyrexian Altar");
    assertFalse(has(altar, "  WINCAST"), altar.toString());
    // Its second mana ability is the one that takes a creature.
    List<String> tower = strike("Phyrexian Tower");
    assertFalse(has(tower, "  WINCAST"), tower.toString());
    // Its mana takes only itself.
    List<String> petal = strike("Lotus Petal");
    assertTrue(has(petal, "  WINCAST cast Lightning Strike "), petal.toString());

    Board free = new Board();
    free.yours("Springleaf Drum");
    free.yours("Seismic Assault");
    free.yours("Goblin Piker");
    free.inHand("Mountain");
    free.theirLife(4);
    List<String> lines = free.factsWithSpells();
    assertTrue(has(lines, "  WINCAST activate Seismic Assault "), lines.toString());
  }

  @Test
  void onlySomeOfTheMenaceAttackersCanBeBlocked() {
    Board two = new Board();
    two.yours("Boggart Brute");
    two.yours("Boggart Brute");
    two.theirs("Grizzly Bears");
    two.theirs("Grizzly Bears");
    two.theirLife(6);
    List<String> lines = two.facts();
    assertEquals(attack(6, 3, 6), lines.get(0));
    assertFalse(has(lines, "  LETHAL"), lines.toString());

    assertEquals(
        attack(6, 0, 20),
        menaceAttack(
            "Boggart Brute",
            2,
            "Grizzly Bears",
            "Grizzly Bears",
            "Grizzly Bears",
            "Grizzly Bears"));
  }

  @Test
  void noTriggerFromACreatureThatIsNotCounted() {
    Board b = new Board();
    b.yours("Hired Claw").setTapped(true);
    b.yours("Maskwood Nexus");
    b.yours("Ornithopter");
    b.theirLife(1);
    List<String> lines = b.facts();
    assertFalse(has(lines, "  LETHAL"), lines.toString());
  }

  @Test
  void anActionThatDoesNotBurnHidesNothing() {
    Board b = new Board();
    b.inHand("Mountain");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(3);
    List<String> lines = b.factsWithSpells();
    assertTrue(has(lines, "  WINCAST cast Lightning Bolt "), lines.toString());
  }

  @Test
  void eachBurnIsCountedWithItsOwnCost() {
    Board b = new Board();
    b.yours("Goblin Bombardment");
    b.yours("Mountain");
    b.yours("Hill Giant");
    b.inHand("Lightning Bolt");
    b.theirLife(4);
    List<String> lines = b.factsWithSpells();
    assertTrue(has(lines, "  WINCAST cast Lightning Bolt "), lines.toString());
    assertFalse(has(lines, "  WINCAST activate Goblin Bombardment "), lines.toString());
  }

  @Test
  void anAttackerThatCannotBeStoppedDoesNotEndTheSearch() {
    Board b = new Board();
    b.yours("Two-Headed Dragon");
    b.yours("Boggart Brute");
    b.theirs("Grizzly Bears");
    b.theirs("Grizzly Bears");
    b.theirLife(7);
    List<String> lines = b.facts();
    assertEquals(attack(7, 4, 7), lines.get(0));
    assertFalse(has(lines, "  LETHAL"), lines.toString());
  }

  @Test
  void burnInASecondPartStillPaysTheCostOfTheSpell() {
    Board b = new Board();
    b.yours("Mountain");
    b.yours("Mountain");
    b.yours("Iron Myr");
    b.yours("Goblin Piker");
    b.inHand("Skullcrack");
    b.theirs("Grizzly Bears");
    b.theirLife(5);
    // The Bears stop the Piker, so only the Myr could add to this.
    assertEquals("  BURN 3 0 5", b.burnLine("cast Skullcrack"));
  }

  @Test
  void eachAttackerNeedsItsOwnNumberOfBlockers() {
    Board b = new Board();
    b.yours("Pathrazer of Ulamog");
    b.yours("Boggart Brute");
    b.theirs("Grizzly Bears");
    b.theirs("Grizzly Bears");
    assertEquals(attack(12, 9, 20), b.facts().get(0));
  }

  @Test
  void aBlockerMovesOverToMakeRoomForAnother() {
    Board b = new Board();
    b.yours("Hill Giant");
    b.yours("Wind Drake");
    // Only the Spider can block the Drake, and it is the first the Giant would get.
    b.theirs("Giant Spider");
    b.theirs("Grizzly Bears");
    assertEquals(attack(5, 0, 20), b.facts().get(0));
  }

  @Test
  void doubleStrikeCountsTwiceWhenItIsBlockedToo() {
    Board one = new Board();
    one.yours("Fencing Ace");
    one.theirs("Grizzly Bears");
    assertEquals(attack(2, 0, 20), one.facts().get(0));

    Board menace = new Board();
    menace.yours("Boggart Brute").addIntrinsicKeyword("Double Strike");
    menace.theirs("Grizzly Bears");
    menace.theirs("Grizzly Bears");
    assertEquals(attack(6, 0, 20), menace.facts().get(0));
  }

  private static void addTrigger(Card c, String mode) {
    c.setSVar("TrigDealDamage", "DB$ DealDamage | ValidTgts$ Opponent | NumDmg$ 1");
    c.addTrigger(
        TriggerHandler.parseTrigger(
            "Mode$ "
                + mode
                + " | ValidAttackers$ Goblin.YouCtrl | TriggerZones$ Battlefield"
                + " | Execute$ TrigDealDamage",
            c,
            true));
  }

  @Test
  void eachTriggerOfOneCardCountsOnce() {
    Board b = new Board();
    Card piker = b.yours("Goblin Piker");
    addTrigger(piker, "AttackersDeclared");
    addTrigger(piker, "AttackersDeclared");
    assertEquals(attack(4, 4, 20) + counting(2, "Goblin Piker, Goblin Piker"), b.facts().get(0));

    Board other = new Board();
    addTrigger(other.yours("Goblin Piker"), "AttackersDeclaredOneTarget");
    assertEquals(attack(2, 2, 20), other.facts().get(0));
  }

  @Test
  void noAttackIsAddedOnTheirTurn() {
    Board b = new Board();
    b.yours("Goblin Piker");
    Card land = b.yours("Mountain");
    String burn = "AB$ DealDamage | ValidTgts$ Any | NumDmg$ 1 | Cost$ T";
    assertEquals(2, b.sureAttack(land, burn));
    b.step(PhaseType.MAIN1, false);
    assertEquals(0, b.sureAttack(land, burn));
  }

  @Test
  void waterbendInsideTheManaCostCouldTakeACreature() {
    Board b = new Board();
    b.yours("Goblin Piker");
    Card land = b.yours("Mountain");
    String burn = "AB$ DealDamage | ValidTgts$ Any | NumDmg$ 1 | Cost$ 1";
    assertEquals(2, b.sureAttack(land, burn));
    assertEquals(0, b.sureAttack(land, burn, "Waterbend<2>"));
  }

  @Test
  void aFlyerOverheadDoesNotHideTheBlockBelow() {
    Board b = new Board();
    b.yours("Nova Hellkite");
    b.yours("Tersa Lightshatter");
    b.theirs("Seasoned Cryomancer");
    assertEquals(attack(7, 4, 20), b.facts().get(0));
  }

  @Test
  void aThirdBlockerStopsTheOneBesideMenace() {
    Board b = new Board();
    b.yours("Boggart Brute");
    b.yours("Goblin Piker");
    for (int i = 0; i < 3; i++) b.theirs("Grizzly Bears");
    assertEquals(attack(5, 0, 20), b.facts().get(0));
  }

  @Test
  void animatedLandCouldPay() {
    Board b = new Board();
    Card land = b.yours("Soulstone Sanctuary");
    for (SpellAbility a : land.getSpellAbilities())
      if (a.getApi() == ApiType.Animate) {
        a.setActivatingPlayer(land.getController());
        AbilityUtils.resolve(a);
      }
    b.yours("Mountain");
    b.inHand("Lightning Strike");
    b.theirLife(6);
    List<String> lines = b.factsWithSpells();
    assertTrue(has(lines, attack(3, 3, 6)), lines.toString());
    assertFalse(has(lines, "  WINCAST"), lines.toString());
  }

  @Test
  void aCreatureLeftAtHomeDoesNotAttackLater() {
    Board b = new Board();
    b.yours("Hill Giant");
    Card claw = b.yours("Hired Claw");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirLife(6);
    b.youAttack(claw);
    List<String> lines = b.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
  }

  @Test
  void damageToACreatureIsNoBurn() {
    Board b = new Board();
    b.yours("Chandra, Torch of Defiance").setCounters(CounterEnumType.LOYALTY, 4);
    b.theirs("Grizzly Bears");
    b.theirLife(4);
    List<String> lines = b.factsWithSpells();
    assertFalse(has(lines, "  WINCAST"), lines.toString());
  }

  @Test
  @Timeout(60)
  void theViewSaysTheSame() throws Exception {
    List<Board> boards = new ArrayList<>();
    for (Method test : getClass().getDeclaredMethods()) {
      if (!test.isAnnotationPresent(Test.class) || test.getName().equals("theViewSaysTheSame"))
        continue;
      Board.persons = boards;
      try {
        test.invoke(this);
      } finally {
        Board.persons = null;
      }
    }
    int facts = 0, lethals = 0, wins = 0;
    for (Board b : boards) {
      SeatView.Worked worked = assertViewSaysTheSame(b);
      facts += worked.facts().size();
      lethals += worked.lethal().size();
      if (!worked.win().isEmpty()) wins++;
    }
    assertTrue(
        boards.size() > 50 && facts > 100 && lethals > 3 && wins > 5, boards.size() + " boards");
  }

  private static SeatView.Worked assertViewSaysTheSame(Board b) {
    int before = b.text().length();
    b.pilot.facts();
    List<String> facts = new ArrayList<>();
    List<Integer> lethal = new ArrayList<>();
    String win = "";
    for (String line : b.text().substring(before).lines().toList()) {
      if (line.startsWith("  FACT ")) facts.add(line.substring(7));
      else if (line.startsWith("  LETHAL "))
        for (String id : line.substring(9).split(" "))
          lethal.add(Integer.parseInt(id.substring(2)));
      else if (win.isEmpty() && line.startsWith("  WINCAST ")) win = choice(b, line.substring(10));
      else assertTrue(line.startsWith("  WINCAST "), line);
    }
    SeatView.Worked worked = b.pilot.worked("priority");
    assertEquals(new SeatView.Worked(facts, lethal, win, false), worked, b.text());
    return worked;
  }

  /** The id that the choice with this label has in the last priority question. */
  private static String choice(Board b, String label) {
    for (int i = b.views().size() - 1; i >= 0; i--) {
      Map<String, Object> question =
          SeatText.map(SeatText.map(Json.read(b.views().get(i))).get("question"));
      if (!question.get("kind").equals("priority")) continue;
      for (Object c : SeatText.list(question, "choices"))
        if (SeatText.map(c).get("label").equals(label)) return (String) SeatText.map(c).get("id");
      break;
    }
    throw new AssertionError("no choice " + label);
  }

  @Test
  void factsAreAsBefore() {
    Board b = new Board();
    Card claw = b.yours("Hired Claw"), brute = b.yours("Boggart Brute");
    Card drake = b.yours("Wind Drake");
    b.yours("Mountain");
    b.inHand("Lightning Bolt");
    b.theirs("Grizzly Bears");
    b.theirs("Hill Giant");
    b.theirLife(6);
    String bolt = "  WINCAST cast Lightning Bolt {{R}}  id" + (drake.getId() + 2);
    assertEquals(
        List.of(
            burnWins("Lightning Bolt", 3, 4, 6),
            bolt,
            attack(7, 4, 6) + counting(1, "Hired Claw"),
            attacker(
                brute,
                "3/2",
                "only 2 or more of these together can block it: Grizzly Bears 2/2, Hill Giant 3/3"),
            attacker(drake, "2/2", "nothing they have can block it"),
            attacker(
                claw,
                "1/2",
                "blocked by Grizzly Bears 2/2: Hired Claw dies; blocked by Hill Giant 3/3: Hired"
                    + " Claw dies"),
            hitBack(5)),
        b.factsWithSpells());

    Board lethal = new Board();
    Card flyer = lethal.yours("Wind Drake");
    lethal.theirLife(2);
    assertEquals(
        List.of(
            attack(2, 2, 2),
            "  FACT Attacking with everything WINS THE GAME unless they have a trick.",
            lethal(flyer),
            attacker(flyer, "2/2", "nothing they have can block it")),
        lethal.facts());

    Board block = new Board();
    Card bears = block.yours("Grizzly Bears"), giant = block.theirs("Hill Giant");
    block.yourLife(3);
    block.theyAttack(giant);
    assertEquals(
        List.of(
            "  FACT If you block nothing you take 3 and go to 0. THAT KILLS YOU, so you must block"
                + " or respond.",
            block(bears, "2/2", giant, "3/3", "Grizzly Bears dies", 3)),
        block.facts());
  }
}
