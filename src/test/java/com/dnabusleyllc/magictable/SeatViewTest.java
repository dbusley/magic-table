// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.StaticData;
import forge.card.CardFacePredicates;
import forge.card.CardStateName;
import forge.card.MagicColor;
import forge.card.mana.ManaCost;
import forge.game.GameActionUtil;
import forge.game.GameLogEntryType;
import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityKey;
import forge.game.ability.AbilityUtils;
import forge.game.ability.ApiType;
import forge.game.ability.effects.CharmEffect;
import forge.game.card.Card;
import forge.game.card.CardCollection;
import forge.game.card.CounterEnumType;
import forge.game.card.token.TokenInfo;
import forge.game.combat.Combat;
import forge.game.cost.Cost;
import forge.game.phase.PhaseType;
import forge.game.player.DelayedReveal;
import forge.game.player.Player;
import forge.game.spellability.AbilitySub;
import forge.game.spellability.SpellAbility;
import forge.game.trigger.WrappedAbility;
import forge.game.zone.Zone;
import forge.game.zone.ZoneType;
import forge.util.MyRandom;
import java.io.BufferedReader;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStreamReader;
import java.io.PrintStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Random;
import java.util.Set;
import java.util.concurrent.TimeUnit;
import java.util.function.BiConsumer;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import java.util.zip.GZIPInputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

/** Views of set up boards. */
@Timeout(20)
class SeatViewTest {
  @Test
  void textIsAsBefore() {
    Board b = new Board();
    b.yours("Mountain");
    Card bears = b.yours("Grizzly Bears");
    b.theirs("Hill Giant");
    Card shock = b.inHand("Shock");
    b.theirHand("Grizzly Bears");
    b.inHand("Mountain");
    var sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast Shock").get(0);
    b.ask(p -> p.askTargets(sa), "#1");
    Combat attack = b.attacking();
    b.ask(
        p -> {
          p.declareAttackers(attack.getAttackingPlayer(), attack);
          return null;
        },
        "none");
    Card giant = b.theirs("Hill Giant");
    Combat block = b.theyAttack(giant);
    b.ask(
        p -> {
          p.declareBlockers(block.getDefendingPlayers().get(0), block);
          return null;
        },
        "none");
    b.ask(p -> p.chooseCardsToDiscardToMaximumHandSize(1), "#1");
    assertEquals(
        """
== Turn 3 (MINE) MAIN1 | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
    #0 play Mountain  id6
    #1 cast Shock {{R}}  id4
  > cast Shock
  HARMFUL
  BURN 2 0 20
? TARGET for Shock: CARDNAME deals 2 damage to any target.  [choose 1]
    #0 You
    #1 Them
    #2 Grizzly Bears 2/2 [mine] id2
    #3 Hill Giant 3/3 [theirs] id3
  > #1
== Turn 3 (MINE) COMBAT_DECLARE_ATTACKERS | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
? ATTACK with  [choose 0..1]
    #0 Grizzly Bears 2/2 [mine] id2 -> player
  > none
== Turn 4 (THEIRS) COMBAT_DECLARE_ATTACKERS | me 20 life, lib 0 | them 20 life, hand 1 | pool 0
  THEIRS {} | Hill Giant 3/3 [theirs] id3 | Hill Giant 3/3 [theirs] id7
  MINE {Mountain=1} | Grizzly Bears 2/2 [mine] id2
  MY GY {}
  THEIR GY {}
  MY HAND: Shock, Mountain,\s
  ATTACKERS: [Hill Giant 3/3 [theirs] id7 -> You]
? BLOCKS  [choose 0..1]
    #0 Grizzly Bears 2/2 [mine] id2 blocks Hill Giant 3/3 [theirs] id7
  > none
? DISCARD to hand size  [choose 1]
    #0 Shock (Hand) id4
    #1 Mountain (Hand) id6
  > #1
""",
        b.text());
  }

  private static List<SpellAbility> priority(Board b, String... answers) {
    return b.ask(p -> p.chooseSpellAbilityToPlay(), answers);
  }

  /** A trigger of a card of yours that is nowhere. */
  private static SpellAbility triggerOf(Board b, String name) {
    var trigger = b.nowhere(b.you, name).getTriggers().iterator().next();
    return new WrappedAbility(trigger, trigger.ensureAbility(), b.you);
  }

  private static List<String> hosts(List<SpellAbility> l) {
    return l.stream().map(sa -> sa.getHostCard().getName()).toList();
  }

  /** Spec 092: the choices stand as Forge's AI would put them on the stack. */
  @Test
  void triggersStandInForgesOrder() throws Exception {
    // Forge's AI puts what only hurts the other player on the stack last, so it resolves first.
    Board ai = new Board();
    List<String> forges =
        hosts(
            ai.ask(
                p ->
                    p.orderSimultaneousSa(
                        new ArrayList<>(
                            List.of(
                                triggerOf(ai, "Impact Tremors"), triggerOf(ai, "Soul Warden"))))));
    assertEquals(List.of("Soul Warden", "Impact Tremors"), forges);
    Board b = new Board(true);
    List<SpellAbility> given =
        List.of(triggerOf(b, "Impact Tremors"), triggerOf(b, "Soul Warden"));
    List<String> top = hosts(b.talk(p -> p.orderSimultaneousSa(given), "#0;#1"));
    assertEquals(
        forges,
        choices(b).stream().map(c -> str(map(c.get("card")), "name")).toList(),
        b.views().get(0));
    assertEquals(forges, top);

    // Where Forge's AI fails, the choices stand as they came.
    Board broken = new Board(true);
    var trigger = broken.nowhere(broken.you, "Impact Tremors").getTriggers().iterator().next();
    SpellAbility fails =
        new WrappedAbility(trigger, trigger.ensureAbility(), broken.you) {
          @Override
          public forge.game.ability.ApiType getApi() {
            throw new IllegalStateException("no order");
          }
        };
    List<SpellAbility> as = List.of(fails, triggerOf(broken, "Soul Warden"));
    List<String> kept = hosts(broken.talk(p -> p.orderSimultaneousSa(as), "#0;#1"));
    assertEquals(List.of("Impact Tremors", "Soul Warden"), kept);
    assertEquals(
        kept, choices(broken).stream().map(c -> str(map(c.get("card")), "name")).toList());
  }

  private static <T> T run(Board b, Consumer<ClaudeController> call, String... answers) {
    return b.ask(
        p -> {
          call.accept(p);
          return null;
        },
        answers);
  }

  private static void attack(Board b, Combat combat, String... answers) {
    run(b, p -> p.declareAttackers(b.you, combat), answers);
  }

  private static void block(Board b, Combat combat, String... answers) {
    run(b, p -> p.declareBlockers(b.you, combat), answers);
  }

  /** Asks what there is to do, and then picks the tap of this card by the id it has there. */
  private static void tapForMana(Board b, Card land) {
    priority(b, "pass");
    b.pilot.playChosenSpellAbility(priority(b, id(b, "tap", land)).get(0));
  }

  private static Map<String, Object> view(Board b) {
    return map(Json.read(b.views().get(b.views().size() - 1)));
  }

  private static Map<String, Object> question(Board b) {
    return map(view(b).get("question"));
  }

  private static List<Map<String, Object>> choices(Board b) {
    return list(question(b), "choices").stream().map(SeatText::map).toList();
  }

  private static List<String> kinds(Board b) {
    return choices(b).stream().map(c -> str(c, "kind")).toList();
  }

  /** The id of the choice of this kind for this card. */
  private static String id(Board b, String kind, Card card) {
    return choices(b).stream()
        .filter(
            c ->
                str(c, "kind").equals(kind)
                    && num(map(c.get("card")), "id") == SeatView.number(card))
        .map(c -> str(c, "id"))
        .findFirst()
        .orElseThrow(() -> new AssertionError("no " + kind + " of " + card + " in " + view(b)));
  }

  private static Map<String, Object> side(Board b, String side) {
    return map(view(b).get(side));
  }

  private static List<Map<String, Object>> cards(Map<String, Object> from, String zone) {
    return list(from, zone).stream().map(SeatText::map).toList();
  }

  private static Map<String, Object> card(Board b, String side, String zone, Card c) {
    return cards(side(b, side), zone).stream()
        .filter(x -> num(x, "id") == SeatView.number(c))
        .findFirst()
        .orElseThrow(() -> new AssertionError("no " + c + " in " + view(b)));
  }

  private static Map<String, Object> info(Board b, String name) {
    return map(map(view(b).get("cards")).get(name));
  }

  private static void assertJson(String expected, Object actual) {
    assertEquals(Json.read(expected.replace('\'', '"')), actual);
  }

  private static SpellAbility ability(Card host, String script) {
    SpellAbility sa = AbilityFactory.getAbility(script, host);
    sa.setActivatingPlayer(host.getController());
    return sa;
  }

  @Test
  void idsAreAnswers() {
    Board b = new Board();
    Card mountain = b.inHand("Mountain");
    priority(b, "pass");
    SpellAbility play = priority(b, id(b, "play", mountain)).get(0);
    b.pilot.playChosenSpellAbility(play);
    assertTrue(mountain.isInPlay());

    b = new Board();
    b.yours("Mountain");
    Card shock = b.inHand("Shock"), giant = b.theirs("Hill Giant");
    priority(b, "pass");
    SpellAbility cast = priority(b, id(b, "cast", shock)).get(0);
    run(b, p -> p.askTargets(cast), "#0");
    String atGiant = id(b, "card", giant);
    // You, them and the creature
    assertEquals(List.of("player", "player", "card"), kinds(b));
    run(b, p -> p.playChosenSpellAbility(cast), atGiant);
    assertEquals(1, b.game.getStack().size());
    assertEquals(
        List.of(giant), List.copyOf(b.game.getStack().peekAbility().getTargets().getTargetCards()));

    b = new Board();
    b.yours("Mountain");
    Card dual = b.yours("Shivan Reef");
    priority(b, "pass");
    String blue =
        choices(b).stream()
            .filter(c -> str(c, "kind").equals("tap") && str(c, "color").equals("U"))
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow();
    SpellAbility tap = priority(b, blue).get(0);
    assertEquals(dual, tap.getHostCard());
    b.pilot.playChosenSpellAbility(tap);
    priority(b, "pass");
    assertJson("{'U':1}", view(b).get("pool"));

    // ok, with their spell on top
    b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    b.theyCast("Lightning Strike", b.you);
    assertNull(priority(b, "ok"));
    assertEquals(1, b.views().size());
    assertFalse(b.text().contains("!!"), b.text());

    b = new Board();
    b.inHand("Mountain");
    assertNull(priority(b, "pass"));
    assertNull(priority(b, "pass"));
    assertEquals(2, b.views().size());
    assertFalse(b.text().contains("!!"), b.text());

    // next: asked no more in this step, and again in the next one
    assertNull(priority(b, "next"));
    assertNull(priority(b));
    assertEquals(3, b.views().size());
    b.step(PhaseType.MAIN2, true);
    priority(b, "pass");
    assertEquals(4, b.views().size());

    // turn: asked no more this turn
    b.step(PhaseType.MAIN1, true);
    assertNull(priority(b, "turn"));
    b.step(PhaseType.MAIN2, true);
    assertNull(priority(b));
    assertEquals(5, b.views().size());

    b = new Board();
    b.yours("Grizzly Bears");
    Card walker = b.theirs("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Combat attacking = b.attacking();
    attack(b, attacking, "none");
    assertTrue(attacking.getAttackers().isEmpty());
    String atWalker =
        choices(b).stream()
            .filter(c -> num(c, "other") == walker.getId())
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow();
    attack(b, attacking, atWalker);
    assertEquals(walker, attacking.getDefenderByAttacker(attacking.getAttackers().get(0)));

    b = new Board();
    Card bears = b.yours("Grizzly Bears"), ogre = b.yours("Gray Ogre");
    Card theirs = b.theirs("Hill Giant");
    Combat blocking = b.theyAttack(theirs);
    block(b, blocking, "none");
    assertTrue(blocking.getBlockers(theirs).isEmpty());
    // There only when one blocker is not enough.
    assertFalse(choices(b).get(0).containsKey("needs"), choices(b).toString());
    block(b, blocking, id(b, "block", ogre));
    assertEquals(List.of(ogre), List.copyOf(blocking.getBlockers(theirs)));
    assertNotEquals(bears, ogre);

    b = new Board();
    Card one = b.inHand("Shock"), three = b.inHand("Mountain");
    Card two = b.inHand("Gray Ogre");
    b.ask(p -> p.chooseCardsToDiscardToMaximumHandSize(2), "#0;#1");
    String both = id(b, "card", one) + ";" + id(b, "card", two);
    assertEquals(
        List.of(one, two),
        List.copyOf(b.ask(p -> p.chooseCardsToDiscardToMaximumHandSize(2), both)));
    assertTrue(three.isInZone(ZoneType.Hand));

    // none, where nothing may be picked
    discardFrom(b, b.theirHand("Grizzly Bears"), "none");
  }

  /** A discard of theirs that may also take nothing, and the board for more checks. */
  private static void discardFrom(Board b, Card revealed, String answer) {
    CardCollection valid = new CardCollection(revealed);
    var reveal = new DelayedReveal(valid, ZoneType.Hand, b.them.getView());
    CardCollection taken =
        b.ask(p -> p.chooseCardsToDiscardFrom(b.them, null, valid, 0, 1, reveal), answer);
    assertEquals(answer.equals("none") ? 0 : 1, taken.size());
  }

  @Test
  void holdsWhatTheTextLeavesOut() {
    Board b = new Board();
    b.yours("Mountain");
    Card forest = b.yours("Forest"), island = b.yours("Island");
    b.inHand("Shock");
    Card bears = b.yours("Grizzly Bears"), giant = b.theirs("Hill Giant");
    Card exiled = b.yourExile("Gray Ogre"), theirs = b.theirExile("Serra Angel");
    Card wastes = b.yours("Wastes");
    b.yourGraveyard("Fire // Ice");
    Card aura = b.yours("Pacifism");
    aura.attachToEntity(giant, null);
    AbilityUtils.resolve(
        ability(
            giant,
            "DB$ Pump | Defined$ Self | KW$ Vigilance & Flying & CARDNAME can't be blocked."));
    Combat combat = b.youAttackWith(bears);
    combat.addBlocker(bears, giant);
    for (Card land : List.of(wastes, forest, island)) tapForMana(b, land);
    priority(b, "pass");
    assertEquals("Gray Ogre", str(card(b, "you", "exile", exiled), "name"));
    assertEquals("Serra Angel", str(card(b, "them", "exile", theirs), "name"));
    assertEquals(giant.getId(), num(card(b, "you", "battlefield", aura), "attachedTo"));
    assertEquals(
        List.of("Flying", "Hill Giant can't be blocked.", "Vigilance"),
        card(b, "them", "battlefield", giant).get("keywords"));
    assertJson(
        "[{'attacker':" + bears.getId() + ",'blockers':[" + giant.getId() + "]}]",
        view(b).get("combat"));
    assertEquals(List.of("U", "G", "C"), List.copyOf(map(view(b).get("pool")).keySet()));
    // keywords are what a permanent has, not what is printed on a card elsewhere
    assertFalse(card(b, "them", "exile", theirs).containsKey("keywords"));
    // Both halves, and not only the first one
    assertTrue(
        str(info(b, "Fire // Ice"), "text").contains("Draw a card"),
        info(b, "Fire // Ice").toString());
    assertEquals("{2}{R}{U}", str(info(b, "Fire // Ice"), "cost"));
    assertTrue(kinds(b).contains("tap"), kinds(b).toString());
    assertFalse(b.text().contains(" tap Mountain"), b.text());
    for (String name :
        List.of("Mountain", "Shock", "Gray Ogre", "Serra Angel", "Pacifism", "Hill Giant"))
      assertFalse(str(info(b, name), "type").isEmpty(), name);
    assertJson(
        "{'cost':'{3}{W}{W}','type':'Creature - Angel','text':'Flying, vigilance','colors':'W'}",
        info(b, "Serra Angel"));
    assertJson(
        "{'cost':'{R}','type':'Instant','text':'Shock deals 2 damage to any target.','colors':'R'}",
        info(b, "Shock"));

    run(b, p -> p.chooseNumber(null, "How many", 0, 45), "45");
    assertEquals(46, choices(b).size());
    assertEquals("45", str(choices(b).get(45), "label"));
    assertEquals("#45", str(choices(b).get(45), "id"));
    assertTrue(b.text().contains("    (46 options; type the name)"), b.text());
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void waysToPass() {
    Board b = new Board();
    b.yours("Mountain");
    Card other = b.yours("Mountain");
    Card shock = b.inHand("Shock");
    b.inHand("Shock");
    priority(b, "pass");
    assertEquals(
        List.of("pass", "next", "turn"),
        kinds(b).stream().filter(k -> List.of("pass", "ok", "next", "turn").contains(k)).toList());
    for (Map<String, Object> c : choices(b))
      if (List.of("pass", "next", "turn").contains(str(c, "kind"))) {
        assertEquals(str(c, "kind"), str(c, "id"));
        assertEquals(str(c, "kind"), str(c, "label"));
      }

    b.step(PhaseType.END_OF_TURN, false);
    priority(b, "pass");
    assertFalse(kinds(b).contains("turn"), kinds(b).toString());
    assertTrue(kinds(b).containsAll(List.of("pass", "next")), kinds(b).toString());
    assertFalse(kinds(b).contains("ok"));

    // your own spell on top, with mana floating
    b.step(PhaseType.MAIN1, true);
    Card mountain = b.game.getCardsIn(ZoneType.Battlefield).get(0);
    for (Card land : List.of(mountain, other)) tapForMana(b, land);
    priority(b, "pass");
    SpellAbility cast = priority(b, id(b, "cast", shock)).get(0);
    run(b, p -> p.playChosenSpellAbility(cast), "#0");
    assertEquals(1, b.game.getStack().size());
    priority(b, "pass");
    assertTrue(kinds(b).contains("pass"), kinds(b).toString());
    for (String no : List.of("ok", "next", "turn"))
      assertFalse(kinds(b).contains(no), kinds(b).toString());

    b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    b.theyCast("Lightning Strike", b.you);
    priority(b, "ok");
    assertTrue(kinds(b).contains("ok"), kinds(b).toString());
    for (String no : List.of("pass", "next", "turn"))
      assertFalse(kinds(b).contains(no), kinds(b).toString());
  }

  /** The views of a priority, a target and an attack question of one board. */
  private static List<String> threeViews(Consumer<Board> hidden) {
    Board b = new Board();
    b.yours("Mountain");
    b.yours("Grizzly Bears");
    Card shock = b.inHand("Shock");
    b.theirs("Hill Giant");
    hidden.accept(b);
    priority(b, "pass");
    SpellAbility sa = priority(b, id(b, "cast", shock)).get(0);
    run(b, p -> p.askTargets(sa), "#0");
    attack(b, b.attacking(), "none");
    assertEquals(4, b.views().size());
    return b.views();
  }

  @Test
  void hiddenCardsChangeNothing() {
    List<String> one =
        threeViews(
            b -> {
              b.theirHand("Grizzly Bears");
              b.theirHand("Shock");
              b.yourLibrary("Forest");
              b.yourLibrary("Counterspell");
              b.theirLibrary("Island");
              b.theirLibrary("Serra Angel");
            });
    List<String> other =
        threeViews(
            b -> {
              b.theirHand("Counterspell");
              b.theirHand("Island");
              b.yourLibrary("Gray Ogre");
              b.yourLibrary("Swamp");
              b.theirLibrary("Pacifism");
              b.theirLibrary("Forest");
            });
    assertEquals(one, other);
    Map<String, Object> first = map(Json.read(one.get(0)));
    assertEquals(2, num(map(first.get("them")), "handSize"));
    assertEquals(2, num(map(first.get("them")), "library"));
    assertEquals(2, num(map(first.get("you")), "library"));
  }

  /** The views up to and at the target question of this spell, with this card on your library. */
  private static Board atTheTarget(boolean person, String spell, String top) {
    Board b = new Board(person);
    for (int i = 0; i < 5; i++) b.yours("Mountain");
    Card card = b.inHand(spell);
    b.yourLibrary(top);
    b.yourLibrary("Island");
    priority(b, "pass");
    SpellAbility sa = priority(b, id(b, "cast", card)).get(0);
    run(b, p -> p.askTargets(sa), "#1");
    assertEquals("choose", str(question(b), "kind"));
    return b;
  }

  @Test
  void aBurnLineSaysNothingAboutTheLibrary() {
    Board creature = atTheTarget(true, "Riddle of Lightning", "Craw Wurm");
    Board land = atTheTarget(true, "Riddle of Lightning", "Forest");
    assertEquals(land.views(), creature.views());
    assertEquals(land.text(), creature.text());
    assertFalse(creature.text().contains("BURN"), creature.text());
  }

  @Test
  void aBurnLineIsKeptWhereItSaysNothingHidden() {
    Board person = atTheTarget(true, "Lightning Bolt", "Craw Wurm");
    assertTrue(person.text().contains("\n  BURN 3 0 20\n"), person.text());
    assertTrue(view(person).toString().contains("BURN 3 0 20"), view(person).toString());
    // A pilot's guardrails read the line, and it is as it was.
    Board pilot = atTheTarget(false, "Riddle of Lightning", "Craw Wurm");
    assertTrue(pilot.text().contains("\n  BURN 6 0 20\n"), pilot.text());
    assertTrue(view(pilot).toString().contains("BURN 6 0 20"), view(pilot).toString());
  }

  private static List<String> revealViews(String shown, String kept, boolean discard) {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    Card revealed = b.theirHand(shown);
    b.theirHand(kept);
    if (discard) discardFrom(b, revealed, "#0");
    else
      run(
          b,
          p -> {
            p.reveal(new CardCollection(revealed), ZoneType.Hand, b.them, "", true);
            p.chooseSpellAbilityToPlay();
          },
          "pass");
    priority(b, "pass");
    SeatText.check(b.text(), b.views(), "");
    Map<String, Object> first = map(Json.read(b.views().get(0)));
    Map<String, Object> said = map(list(first, "said").get(0));
    assertEquals("revealed", str(said, "kind"));
    assertEquals("Hand", str(said, "zone"));
    assertEquals(discard ? 2 : 0, num(said, "of"));
    assertJson("[{'id':" + revealed.getId() + ",'name':'" + shown + "'}]", list(said, "cards"));
    assertEquals(2, num(map(first.get("them")), "handSize"));
    assertFalse(str(info(b, "Shock"), "type").isEmpty());
    assertTrue(map(first.get("cards")).containsKey(shown));
    assertFalse(b.views().get(1).contains("revealed"), b.views().get(1));
    assertFalse(b.views().get(1).contains(shown), b.views().get(1));
    return b.views();
  }

  @Test
  void onlyWhatIsRevealed() {
    for (boolean discard : new boolean[] {false, true}) {
      List<String> views = revealViews("Grizzly Bears", "Counterspell", discard);
      assertEquals(views, revealViews("Grizzly Bears", "Serra Angel", discard));
      assertNotEquals(views, revealViews("Gray Ogre", "Counterspell", discard));
    }
  }

  private static List<String> faceDownViews(String hidden, String exiled) {
    Board b = new Board();
    b.yours("Mountain");
    b.yours("Grizzly Bears");
    Card shock = b.inHand("Shock");
    Card mine = b.faceDown(b.yours("Serra Angel"));
    Card theirs = b.faceDown(b.theirs(hidden));
    theirs.setChosenType("Goblin " + hidden);
    Card gone = b.faceDown(b.theirExile(exiled));
    gone.setCounters(CounterEnumType.P1P1, 3);
    priority(b, "pass");
    SpellAbility sa = priority(b, id(b, "cast", shock)).get(0);
    run(b, p -> p.askTargets(sa), "#0");
    attack(b, b.attacking(), "none");

    assertEquals("Serra Angel", str(card(b, "you", "battlefield", mine), "under"));
    assertFalse(str(info(b, "Serra Angel"), "type").isEmpty());
    Map<String, Object> down = card(b, "them", "battlefield", theirs);
    assertJson(
        "{'id':"
            + SeatView.number(theirs)
            + ",'zone':'Battlefield','type':'Creature','creature':true,'power':2,'toughness':2,"
            + "'faceDown':true}",
        down);
    assertJson("[{'faceDown':true}]", side(b, "them").get("exile"));

    b.ask(
        p -> p.chooseCardsForEffect(new CardCollection(gone), sa, "Take", 0, 1, true, Map.of()),
        "none");
    Map<String, Object> offered = map(choices(b).get(0).get("card"));
    assertEquals(SeatView.number(gone), num(offered, "id"));
    for (String no : List.of("name", "type", "under", "counters", "chosenType"))
      assertFalse(offered.containsKey(no), offered.toString());
    assertTrue(flag(offered, "faceDown"));
    assertJson("[{'faceDown':true}]", side(b, "them").get("exile"));
    SeatText.check(b.text(), b.views(), "");
    return b.views();
  }

  @Test
  void faceDownCardsThatYouMayLookAt() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    Card exiled = b.faceDown(b.yourExile("Gray Ogre"));
    exiled.addMayLookFaceDownExile(b.you);
    Card theirs = b.faceDown(b.theirs("Serra Angel"));
    theirs.addMayLookAt(1, List.of(b.you));
    Card unseen = b.faceDown(b.yourExile("Counterspell"));
    priority(b, "pass");
    assertEquals("Gray Ogre", str(card(b, "you", "exile", exiled), "under"));
    assertTrue(flag(card(b, "you", "exile", exiled), "mine"));
    assertEquals("Serra Angel", str(card(b, "them", "battlefield", theirs), "under"));
    // Your own, but you may not look at it.
    assertJson("{'faceDown':true}", cards(side(b, "you"), "exile").get(1));
    assertFalse(b.views().get(0).contains("Counterspell"), b.views().get(0));
    assertTrue(unseen.isFaceDown());
  }

  @Test
  void faceDownStaysHidden() {
    assertEquals(
        faceDownViews("Grizzly Bears", "Gray Ogre"), faceDownViews("Serra Angel", "Counterspell"));
  }

  @Test
  void logNamesNoHiddenCard() {
    String hidden = "Colossal Dreadmaw";
    for (boolean person : new boolean[] {false, true}) {
      Board b = new Board(person);
      b.theirHand(hidden);
      var log = b.game.getGameLog();
      String card = hidden + " (55)";
      for (String line :
          List.of(
              card + " - returned to Hand (could not be put on the stack)",
              card + " - [AI did not cast, no legal targets] - Whenever you cast a spell",
              card + " - [Couldn't add to stack, failed to target] - Whenever you cast a spell",
              card + " cast",
              hidden + " cast",
              "AI cast of " + card + " was taken back")) {
        log.add(GameLogEntryType.STACK_ADD, line);
      }
      log.add(GameLogEntryType.ZONE_CHANGE, card + " was put into Hand from Library.");
      log.add(GameLogEntryType.ZONE_CHANGE, "Ben milled " + card + " (Exile).");
      log.add(GameLogEntryType.INFORMATION, "Ben reveals " + card + ".");
      // An entry is judged as a whole, not by its first or its last line.
      String open = "Opt (3) was put into Graveyard from Battlefield.";
      log.add(GameLogEntryType.ZONE_CHANGE, open + "\nBen draws " + card + ".");
      log.add(GameLogEntryType.ZONE_CHANGE, "Ben draws " + card + ".\n" + open);
      b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
      assertFalse(b.text().contains(hidden), b.text());
      assertFalse(b.views().get(0).contains(hidden), b.views().get(0));
      assertFalse(view(b).containsKey("said"), view(b).toString());
    }
  }

  @Test
  void openLinesAreTold() {
    Board b = new Board();
    var log = b.game.getGameLog();
    List<String> told = new ArrayList<>();
    BiConsumer<GameLogEntryType, String> add =
        (type, message) -> {
          log.add(type, message);
          told.add(log.getLogEntries(null).get(0).toString());
        };
    add.accept(GameLogEntryType.TURN, "Turn 1 (Ada)");
    add.accept(GameLogEntryType.MULLIGAN, "Ada has kept a hand of 7 cards");
    add.accept(GameLogEntryType.LAND, "Ada played Mountain (85)");
    add.accept(GameLogEntryType.STACK_ADD, "Ada cast Three Steps Ahead\n• Counter target spell.");
    add.accept(GameLogEntryType.STACK_ADD, "Ben activated Rockface Village targeting [Claw (18)]");
    add.accept(GameLogEntryType.STACK_ADD, "Ben triggered Hired Claw targeting [Ada]");
    add.accept(
        GameLogEntryType.COMBAT,
        "Ada assigned Claw (18) to attack Ben.\nAda assigned Elf (2) to attack Liliana (30).");
    add.accept(GameLogEntryType.DISCARD, "Ben discards Duress (5).");
    add.accept(GameLogEntryType.LIFE, "Life: Ben 20 > 19");
    add.accept(GameLogEntryType.ZONE_CHANGE, "Claw (18) was put into Graveyard from Battlefield.");
    add.accept(GameLogEntryType.ZONE_CHANGE, "Elf (2) was put into Exile from Battlefield.");
    add.accept(GameLogEntryType.ZONE_CHANGE, "Ada milled Mountain (8) and Duress (9).");
    add.accept(GameLogEntryType.ZONE_CHANGE, "Send countered spell to Exile");
    add.accept(
        GameLogEntryType.ZONE_CHANGE, "Torbran (1) has moved from Command Zone to Ada's hand.");
    // Every player may see damage, but a seat was never told it.
    log.add(GameLogEntryType.DAMAGE, "Claw (18) deals 1 combat damage to Ben.");
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    assertTrue(b.text().startsWith("  | " + String.join("\n  | ", told) + "\n"), b.text());
    assertEquals(
        told, list(view(b), "said").stream().map(o -> str(map(o), "text")).toList(), b.text());
  }

  // Spec 088, AC-3
  @Test
  void aFizzledSpellIsTold() {
    Board b = new Board();
    var bear = b.yours("Grizzly Bears");
    b.theyCast("Bitter Triumph", bear);
    // Its target is gone when it resolves.
    b.game.getAction().moveToGraveyard(bear, null);
    b.game.getStack().resolveStack();
    // A spell that resolves, and a line of this type that names a card in a hand, reach no seat.
    b.theyCast("Shock", b.you);
    b.game.getStack().resolveStack();
    var log = b.game.getGameLog();
    log.add(GameLogEntryType.STACK_RESOLVE, "Colossal Dreadmaw (55) - returned to Hand.");
    assertTrue(
        log.getLogEntries(null).stream()
            .anyMatch(e -> e.toString().startsWith("Resolve Stack: Shock")));
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    String fizzled = "Resolve Stack: Bitter Triumph ability fizzles.";
    var told = list(view(b), "said").stream().map(o -> str(map(o), "text")).toList();
    assertTrue(told.contains(fizzled), told.toString());
    assertEquals(
        List.of(fizzled), told.stream().filter(l -> l.startsWith("Resolve Stack:")).toList());
    assertFalse(b.text().contains("Colossal Dreadmaw"), b.text());
    assertEquals(1, b.text().split("Resolve Stack:", -1).length - 1, b.text());
    assertTrue(OpenLog.open(fizzled));
    for (String hidden :
        List.of(
            "Resolve Stack: Shock (3) - Shock (3) deals 2 damage to Ben.",
            "Resolve Stack: Bitter Triumph (3) ability fizzles.",
            fizzled + "\nBen draws Duress (5).",
            "Ben draws Duress (5).\n" + fizzled,
            fizzled + " Ben draws Duress.",
            "Add To Stack: " + fizzled)) {
      assertFalse(OpenLog.open(hidden), hidden);
    }
  }

  @Test
  void cardTextOpensNoLine() {
    assertFalse(OpenLog.open("Add To Stack: AI cast of card #12 was taken back"));
    for (String word : List.of("cast", "activated", "triggered")) {
      String line =
          "Add To Stack: Shock (5) - [AI did not cast, no legal targets] - If you " + word + " it";
      assertFalse(OpenLog.open(line), line);
    }
    // Nor does the start of an open line that comes later in the entry.
    for (String start : List.of("Combat: ", "\nAdd To Stack: Ada cast ")) {
      assertFalse(OpenLog.open("Add To Stack: Shock (5) - [AI did not cast] - " + start + "x"));
    }
  }

  @Test
  void jsonIsOneValidLine() {
    String hard =
        "q\" b\\ n\n r\r t\t c\u0001 d\u007f e\u0085 s\u2028\u2029 é 中 😀 h\ud800 l\udc00";
    var said = new SeatView.Said(hard, "", null, List.of(), 0);
    var question = new SeatView.Question("", "", 0, 0, List.of());
    var side =
        new SeatView.Side(
            "", 0, 0, 0, Map.of(), List.of(), List.of(), List.of(), List.of(), List.of(),
            List.of());
    var view =
        new SeatView(
            7,
            0,
            "",
            false,
            Map.of(),
            side,
            null,
            List.of(),
            List.of(new SeatView.Fight(5, -1, List.of(0, 2))),
            List.of(),
            List.of(said),
            question,
            new LinkedHashMap<>(Map.of(hard, new SeatView.Info("", "", "", ""))),
            null,
            false);
    String escaped =
        "q\\\" b\\\\ n\\n r\\r t\\t c\\u0001 d\\u007f e\\u0085 s\\u2028\\u2029 é 中 😀"
            + " h\\ud800 l\\udc00";
    assertEquals(
        "{\"line\":7,\"you\":{},\"combat\":[{\"attacker\":5,\"attacked\":-1,"
            + "\"blockers\":[0,2]}],\"said\":[{\"kind\":\""
            + escaped
            + "\"}],\"question\":{},\"cards\":{\""
            + escaped
            + "\":{}}}",
        view.json());
    assertEquals(hard, str(map(list(map(Json.read(view.json())), "said").get(0)), "kind"));
  }

  @Test
  void failureLeavesTheGameAlone() {
    Board b = new Board();
    b.inHand("Mountain");
    priority(b, "pass");
    b.pilot.err("before the failure");
    for (Throwable why :
        new Throwable[] {new IllegalStateException("Counterspell"), new StackOverflowError()}) {
      b.pilot.show(
          () -> {
            if (why instanceof Error e) throw e;
            throw (RuntimeException) why;
          });
      Map<String, Object> failed = view(b);
      assertEquals(List.of("line", "error"), List.copyOf(failed.keySet()));
      assertEquals(b.text().lines().count(), num(failed, "line"));
      assertTrue(str(failed, "error").startsWith(why.getClass().getName()), failed.toString());
      // The message of an exception may name a card that the seat may not know.
      assertFalse(str(failed, "error").contains("Counterspell"));
    }
    assertTrue(SeatView.failed(3, new Error()).startsWith("{\"line\":3,\"error\":\""));
    priority(b, "pass");
    assertEquals(4, b.views().size());
    assertFalse(view(b).containsKey("error"));
    assertFalse(view(b).containsKey("said"), view(b).toString());
    assertEquals("priority", str(question(b), "kind"));
    assertEquals(1, list(view(b), "hand").size());
  }

  @Test
  void readingChangesNothing() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirs("Hill Giant");
    MyRandom.setRandom(new Random(5));
    var question = new SeatView.Question("priority", "", 1, 1, List.of());
    b.pilot.show(() -> question);
    b.pilot.show(() -> question);
    assertEquals(new Random(5).nextLong(), MyRandom.getRandom().nextLong());
    assertEquals(b.views().get(0), b.views().get(1));
    assertEquals("", b.text());
    assertEquals(0, b.game.getStack().size());
  }

  /** "makes/couldMake" of a land as the view has it, with nothing for a field that is left out. */
  private static String mana(Map<String, Object> card) {
    return Objects.toString(card.get("makes"), "") + "/" + Objects.toString(card.get("couldMake"), "");
  }

  private static String mana(Board b, Card land) {
    priority(b, "pass");
    return mana(card(b, "you", "battlefield", land));
  }

  @Test
  void whichManaALandMakes() {
    Board b = new Board();
    Map<String, String> basics =
        Map.of("Plains", "W", "Island", "U", "Swamp", "B", "Mountain", "R", "Forest", "G");
    for (Map.Entry<String, String> e : basics.entrySet()) {
      Board one = new Board();
      assertEquals(e.getValue() + "/", mana(one, one.yours(e.getKey())), e.getKey());
    }
    assertEquals("C/", mana(b, b.yours("Wastes")));
    assertEquals("UB/", mana(b, b.yours("Watery Grave")));
    assertEquals("WUBRG/", mana(b, b.yours("City of Brass")));
    assertEquals("C/", mana(b, b.yours("Mutavault")));
    Card tapped = b.yours("Watery Grave");
    tapped.setTapped(true);
    assertEquals("UB/", mana(b, tapped));

    b = new Board();
    Card verge = b.yours("Gloomlake Verge");
    assertEquals("U/B", mana(b, verge));
    verge.setTapped(true);
    assertEquals("U/B", mana(b, verge));
    Card island = b.yours("Island");
    assertEquals("UB/", mana(b, verge));
    b.game.getAction().exile(island, null, null);
    assertEquals("U/B", mana(b, verge));
    b.yours("Swamp");
    assertEquals("UB/", mana(b, verge));
    // Their Island is not one that you control.
    b = new Board();
    verge = b.yours("Gloomlake Verge");
    b.theirs("Island");
    assertEquals("U/B", mana(b, verge));

    // Petrified Hamlet gives the lands of the chosen name its {C}.
    b = new Board();
    Card mountain = b.yours("Mountain");
    Card hamlet = b.yours("Petrified Hamlet");
    assertEquals("R/", mana(b, mountain));
    hamlet.setNamedCards(List.of("Mountain"));
    b.game.getAction().checkStaticAbilities();
    assertEquals("RC/", mana(b, mountain));
    assertEquals("C/", mana(b, hamlet));

    // A cost that the card itself cannot pay is a condition that is not met.
    b = new Board();
    Card vivid = b.yours("Vivid Creek");
    assertEquals("U/WBRG", mana(b, vivid));
    vivid.setCounters(CounterEnumType.CHARGE, 2);
    assertEquals("WUBRG/", mana(b, vivid));
    Card hub = b.yours("Aether Hub");
    assertEquals("C/WUBRG", mana(b, hub));
    b.you.setCounters(CounterEnumType.ENERGY, 3, b.you, false);
    assertEquals("WUBRGC/", mana(b, hub));

    // A creature to sacrifice, and counters to remove where their number is free, are such costs.
    b = new Board();
    Card tower = b.yours("Phyrexian Tower");
    Card quarry = b.yours("Lazotep Quarry");
    Card steppe = b.yours("Saltcrusted Steppe");
    assertEquals("C/B", mana(b, tower));
    assertEquals("C/WUBRG", mana(b, quarry));
    assertEquals("C/WG", mana(b, steppe));
    b.theirs("Llanowar Elves");
    assertEquals("C/B", mana(b, tower));
    b.yours("Llanowar Elves");
    steppe.setCounters(CounterEnumType.STORAGE, 2);
    assertEquals("BC/", mana(b, tower));
    assertEquals("WUBRGC/", mana(b, quarry));
    assertEquals("WGC/", mana(b, steppe));
    // A land that sacrifices itself for its mana still makes it.
    assertEquals("WUBRGC/", mana(b, b.yours("Archaeological Dig")));

    // Nothing that a creature is, and no card that is not on the battlefield, has the fields.
    b = new Board();
    b.yours("Llanowar Elves");
    b.inHand("Mountain");
    b.yourGraveyard("Watery Grave");
    priority(b, "pass");
    assertEquals("/", mana(cards(side(b, "you"), "battlefield").get(0)));
    assertEquals("/", mana(cards(view(b), "hand").get(0)));
    assertEquals("/", mana(cards(side(b, "you"), "graveyard").get(0)));
  }

  private static List<Map<String, Object>> pictured(Board b, int player) {
    Map<String, Object> picture = SeatText.map(Json.read(Duel.spectate(b.game)));
    return cards(map(list(picture, "players").get(player)), "bf");
  }

  private static String pictured(Board b, int player, Card c) {
    Map<String, Object> card =
        pictured(b, player).stream()
            .filter(x -> num(x, "i") == SeatView.number(c))
            .findFirst()
            .orElseThrow();
    return Objects.toString(card.get("m"), "") + "/" + Objects.toString(card.get("mo"), "");
  }

  @Test
  void landsInThePicture() {
    Board b = new Board();
    Card verge = b.yours("Gloomlake Verge");
    Card grave = b.theirs("Watery Grave");
    Card vivid = b.theirs("Vivid Creek");
    b.yours("Reflecting Pool");
    b.theirs("Exotic Orchard");
    grave.setTapped(true);
    Card down = b.faceDown(b.yours("Island"));
    // As one that Yedora returns: face down, and a Forest.
    down.getState(CardStateName.FaceDown).addType("Land");
    down.getState(CardStateName.FaceDown).addType("Forest");
    down.updateStateForView();
    b.game.getAction().checkStaticAbilities();
    assertTrue(down.isFaceDown() && down.isLand() && !down.getManaAbilities().isEmpty());
    priority(b, "pass");
    String said = b.text();
    List<SpellAbility> printed = new ArrayList<>();
    for (Card c : b.game.getCardsIn(ZoneType.Battlefield))
      for (SpellAbility sa : c.getManaAbilities()) printed.add(sa);
    int id = printed.get(0).copy(b.you).getId();
    MyRandom.setRandom(new Random(5));

    assertEquals("U/B", pictured(b, 0, verge));
    assertEquals("UB/", pictured(b, 1, grave));
    assertEquals("U/WBRG", pictured(b, 1, vivid));
    assertEquals("/", pictured(b, 0, down));
    for (String side : List.of("you", "them"))
      for (Map<String, Object> c : cards(side(b, side), "battlefield")) {
        int at = side.equals("you") ? 0 : 1;
        Map<String, Object> same =
            pictured(b, at).stream().filter(x -> num(x, "i") == num(c, "id")).findFirst().get();
        assertEquals(
            mana(c),
            Objects.toString(same.get("m"), "") + "/" + Objects.toString(same.get("mo"), ""),
            c.toString());
      }
    // Face down it has neither, also for the one who may look at it.
    assertEquals("/", mana(card(b, "you", "battlefield", down)));

    assertEquals(new Random(5).nextLong(), MyRandom.getRandom().nextLong());
    assertEquals(id + 1, printed.get(0).copy(b.you).getId(), "no number of the game is used up");
    assertEquals(said, b.text(), "nothing is asked");
    assertTrue(b.game.getStack().isEmpty());
    assertTrue(b.you.getManaPool().isEmpty() && b.them.getManaPool().isEmpty());
    assertTrue(grave.isTapped() && !verge.isTapped() && !vivid.isTapped());
    assertEquals(0, vivid.getCounters(CounterEnumType.CHARGE));
  }

  @Test
  void aLandThatCannotBeWorkedOut() {
    for (String condition :
        List.of(
            // an exception, and an error that is no exception
            "IsPresent$ Card | PresentCompare$ G", "CheckSVar$ Loop | SVarCompare$ GE1")) {
      Board b = new Board();
      Card broken = b.yours("City of Brass");
      Card fine = b.yours("Gloomlake Verge");
      broken.setSVar("Loop", "SVar$Loop");
      broken.addSpellAbility(
          AbilityFactory.getAbility("AB$ Mana | Cost$ T | Produced$ W | " + condition, broken));
      assertEquals("/", pictured(b, 0, broken), condition);
      assertEquals("U/B", pictured(b, 0, fine), condition);
      SeatView.Shown shown = SeatView.shown(broken, b.you, false);
      assertEquals("/", shown.makes() + "/" + shown.couldMake(), condition);
      assertEquals("City of Brass", shown.name());
      assertFalse(b.game.isGameOver());
    }
  }

  /** What a player would be asked now, made from their side. */
  private static Map<String, Object> viewOf(Player p) {
    return map(
        Json.read(
            SeatView.of(
                    (ClaudeController) p.getController(),
                    0,
                    List.of(),
                    new SeatView.Question("priority", "", 1, 1, List.of()))
                .json()));
  }

  /** The first entry of the stack in both seats' views and in the picture. */
  private static List<Map<String, Object>> onTop(Board b) {
    return List.of(
        map(list(viewOf(b.you), "stack").get(0)),
        map(list(viewOf(b.them), "stack").get(0)),
        map(list(picture(b), "stack").get(0)));
  }

  /** This spell of theirs on the stack, with these of its modes, counted from 0. */
  private static SpellAbility modal(Board b, String name, int... picks) {
    Card c = Card.fromPaperCard(StaticData.instance().getCommonCards().getCard(name), b.them);
    b.game.getStackZone().add(c);
    SpellAbility sa = c.getFirstSpellAbility();
    sa.setActivatingPlayer(b.them);
    sa.getAdditionalAbilityList("Choices").forEach(x -> x.setActivatingPlayer(b.them));
    List<AbilitySub> all = CharmEffect.makePossibleOptions(sa);
    List<AbilitySub> chosen = new ArrayList<>();
    for (int i : picks) chosen.add(all.get(i));
    CharmEffect.chainAbilities(sa, chosen);
    for (SpellAbility x = sa.getSubAbility(); x != null; x = x.getSubAbility()) {
      if (x.getApi() == ApiType.Counter) {
        x.getTargets().add(b.game.getStack().peek().getSpellAbility());
      } else if (x.getApi() == ApiType.CopyPermanent) {
        x.getTargets().add(b.them.getCreaturesInPlay().get(0));
      }
    }
    b.game.getStack().add(sa);
    return sa;
  }

  private static void assertModes(Board b, String... texts) {
    List<Map<String, Object>> entries = onTop(b);
    List<String> want = List.of(texts);
    assertEquals(want, entries.get(0).getOrDefault("modes", List.of()));
    assertEquals(want, entries.get(1).getOrDefault("modes", List.of()));
    assertEquals(want, entries.get(2).getOrDefault("mo", List.of()));
    // Left out, not empty.
    assertEquals(!want.isEmpty(), entries.get(0).containsKey("modes"));
    assertEquals(!want.isEmpty(), entries.get(2).containsKey("mo"));
  }

  @Test
  void chosenModesOnTheStack() {
    // Each mode that has a target names it (spec 116).
    String counter = "Counter target spell. → Lightning Strike",
        copy =
            "Create a token that's a copy of target artifact or creature you control."
                + " → Grizzly Bears",
        loot = "Draw two cards, then discard a card.";
    for (int[] picks : new int[][] {{2}, {2, 0}, {1, 2, 0}}) {
      Board b = Board.twoPeople();
      b.theirs("Grizzly Bears");
      b.theyCast("Lightning Strike", b.you);
      modal(b, "Three Steps Ahead", picks);
      String[] want =
          Arrays.stream(picks)
              .sorted()
              .mapToObj(i -> List.of(counter, copy, loot).get(i))
              .toArray(String[]::new);
      assertModes(b, want);
    }

    // A mode chosen twice is two lines.
    Board b = Board.twoPeople();
    b.theirs("Grizzly Bears");
    b.theyCast("Lightning Strike", b.you);
    modal(b, "Mystic Confluence", 2, 0, 2);
    assertModes(
        b,
        "Counter target spell unless its controller pays {3}. → Lightning Strike",
        "Draw a card.",
        "Draw a card.");

    b = Board.twoPeople();
    b.theyCast("Lightning Strike", b.you);
    assertModes(b);

    // A mode that cannot be read: the field is left out, and the game goes on.
    b = Board.twoPeople();
    modal(b, "Three Steps Ahead", 0).getSubAbility().removeParam("SpellDescription");
    assertModes(b);
    assertEquals("Three Steps Ahead", str(onTop(b).get(0), "name"));
  }

  @Test
  void spellAbilityOrTrigger() {
    Board b = Board.twoPeople();
    b.theyCast("Seasoned Cryomancer");
    assertKind(b, "spell");

    b = Board.twoPeople();
    b.yourLibrary("Wastes");
    b.enters("Seasoned Cryomancer");
    assertEquals(List.of("Seasoned Cryomancer"), b.stackTriggers());
    assertKind(b, "trigger");

    b = Board.twoPeople();
    Card cryomancer = b.yourGraveyard("Seasoned Cryomancer");
    SpellAbility used =
        cryomancer.getSpellAbilities().stream()
            .filter(SpellAbility::isActivatedAbility)
            .findFirst()
            .orElseThrow();
    used.setActivatingPlayer(b.you);
    b.game.getStack().add(used);
    assertKind(b, "ability");

    // An ability of a token.
    b = Board.twoPeople();
    Card food = b.token("c_a_food_sac");
    SpellAbility eat =
        food.getSpellAbilities().stream()
            .filter(SpellAbility::isActivatedAbility)
            .findFirst()
            .orElseThrow();
    eat.setActivatingPlayer(b.you);
    b.game.getStack().add(eat);
    assertKind(b, "ability");

    // A copy of a spell.
    b = Board.twoPeople();
    SpellAbility strike = b.theyCast("Lightning Strike", b.you);
    b.theyCast("Reverberate", strike);
    b.game.getStack().resolveStack();
    assertTrue(b.game.getStack().peekAbility().isCopied(), b.text());
    assertKind(b, "spell");
  }

  private static void assertKind(Board b, String kind) {
    List<Map<String, Object>> entries = onTop(b);
    assertEquals(kind, str(entries.get(0), "kind"));
    assertEquals(kind, str(entries.get(1), "kind"));
    assertEquals(kind, str(entries.get(2), "kd"));
  }

  /** The card in this zone, in a view of the one it belongs to and of the other one. */
  private static Map<String, Object> seenBy(Map<String, Object> view, String side, Card c) {
    return cards(map(view.get(side)), "battlefield").stream()
        .filter(x -> num(x, "id") == SeatView.number(c))
        .findFirst()
        .orElseThrow();
  }

  private static void assertChosen(Board b, Card c, String type, String name, String colors) {
    for (Map<String, Object> seen :
        List.of(seenBy(viewOf(b.you), "them", c), seenBy(viewOf(b.them), "you", c))) {
      assertEquals(type, seen.getOrDefault("chosenType", ""));
      assertEquals(name, seen.getOrDefault("chosenName", ""));
      assertEquals(colors, seen.getOrDefault("chosenColors", ""));
    }
    Map<String, Object> drawn = pictured(b, b.them, "bf", c);
    assertEquals(type, drawn.getOrDefault("ct", ""));
    assertEquals(name, drawn.getOrDefault("cn", ""));
    assertEquals(colors, drawn.getOrDefault("cc", ""));
  }

  @Test
  void chosenNamesAndColors() {
    Board b = Board.twoPeople();
    Card hamlet = b.theirs("Petrified Hamlet"),
        needle = b.theirs("Pithing Needle"),
        heart = b.theirs("Coldsteel Heart"),
        none = b.theirs("Sol Ring"),
        secret = b.theirs("A Killer Among Us"),
        down = b.faceDown(b.theirs("Serra Angel"));
    hamlet.addNamedCard("Watery Grave");
    // The last name counts.
    needle.setNamedCards(new ArrayList<>(List.of("Shock", "Sol Ring")));
    heart.setChosenColors(new ArrayList<>(List.of("green", "white")));
    secret.setSecretChosenType("Goblin");
    down.addNamedCard("Opt");
    down.setChosenType("Angel");
    down.setChosenColors(new ArrayList<>(List.of("blue")));
    // Also not to one who may look at it.
    down.addMayLookAt(1, List.of(b.you));

    assertChosen(b, hamlet, "", "Watery Grave", "");
    assertChosen(b, needle, "", "Sol Ring", "");
    assertChosen(b, heart, "", "", "WG");
    assertChosen(b, none, "", "", "");
    assertChosen(b, secret, "", "", "");
    assertChosen(b, down, "", "", "");
  }

  @Test
  void holdsEveryField() {
    Board b = new Board();
    b.yourLife(17);
    b.theirLife(9);
    b.them.setCounters(CounterEnumType.POISON, 3, b.you, false);
    b.you.setCounters(CounterEnumType.ENERGY, 2, b.you, false);
    Card cavern = b.yours("Cavern of Souls");
    cavern.setChosenType("Goblin");
    cavern.setTapped(true);
    b.yours("Mountain");
    Card giant = b.yours("Hill Giant");
    giant.setDamage(2);
    giant.setCounters(CounterEnumType.P1P1, 2);
    Card token =
        TokenInfo.getProtoType(
            "r_1_1_goblin", ability(giant, "DB$ Pump | Defined$ Self"), b.you, false);
    b.you.getZone(ZoneType.Battlefield).add(token);
    Card walker = b.theirs("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Card pinger = b.yours("Prodigal Pyromancer");
    Card dead = b.yourGraveyard("Shock"), theirDead = b.theirGraveyard("Gray Ogre");
    b.yourLibrary("Forest");
    b.theirLibrary("Island");
    b.theirLibrary("Island");
    b.theirHand("Island");
    b.theyCast("Lightning Strike", b.you);
    priority(b, "ok");

    Map<String, Object> v = view(b);
    assertEquals(3, num(v, "turn"));
    assertEquals("MAIN1", str(v, "phase"));
    assertTrue(flag(v, "yourTurn"));
    assertFalse(v.containsKey("pool"));
    assertEquals(b.text().lines().filter(l -> !l.startsWith("  > ")).count(), num(v, "line"));
    Map<String, Object> you = side(b, "you"), them = side(b, "them");
    assertEquals("You", str(you, "name"));
    assertEquals("Them", str(them, "name"));
    assertEquals(17, num(you, "life"));
    assertEquals(9, num(them, "life"));
    assertEquals(1, num(you, "library"));
    assertEquals(2, num(them, "library"));
    assertEquals(0, num(you, "handSize"));
    assertEquals(1, num(them, "handSize"));
    assertJson("{'ENERGY':2}", you.get("counters"));
    assertJson("{'POISON':3}", them.get("counters"));
    assertJson(
        "[{'id':"
            + dead.getId()
            + ",'name':'Shock','zone':'Graveyard','mine':true,'type':'Instant'}]",
        you.get("graveyard"));
    assertJson(
        "[{'id':"
            + theirDead.getId()
            + ",'name':'Gray Ogre','zone':'Graveyard','type':'Creature - Ogre','creature':true,"
            + "'power':2,'toughness':2}]",
        them.get("graveyard"));
    assertJson(
        "{'id':"
            + cavern.getId()
            + ",'name':'Cavern of Souls','zone':'Battlefield','mine':true,'type':'Land',"
            + "'land':true,'tapped':true,'chosenType':'Goblin','makes':'WUBRGC'}",
        card(b, "you", "battlefield", cavern));
    assertJson(
        "{'id':"
            + giant.getId()
            + ",'name':'Hill Giant','zone':'Battlefield','mine':true,'type':'Creature - Giant',"
            + "'creature':true,'power':5,'toughness':5,'damage':2,'counters':{'P1P1':2}}",
        card(b, "you", "battlefield", giant));
    assertJson(
        "{'id':"
            + token.getId()
            + ",'name':'Goblin Token','zone':'Battlefield','mine':true,'type':'Creature - Goblin',"
            + "'creature':true,'token':true,'power':1,'toughness':1,'sick':true}",
        card(b, "you", "battlefield", token));
    assertJson(
        "{'id':"
            + walker.getId()
            + ",'name':'Chandra, Torch of Defiance','zone':'Battlefield',"
            + "'type':'Legendary Planeswalker - Chandra','planeswalker':true,'loyalty':4,"
            + "'counters':{'LOYALTY':4}}",
        card(b, "them", "battlefield", walker));
    assertJson("{'type':'Creature - Goblin','colors':'R'}", info(b, "Goblin Token"));
    Map<String, Object> spell = map(list(v, "stack").get(0));
    assertEquals(List.of("card", "name", "by", "text", "kind"), List.copyOf(spell.keySet()));
    assertEquals(b.game.getStack().peekAbility().getHostCard().getId(), num(spell, "card"));
    assertEquals("Lightning Strike", str(spell, "name"));
    assertEquals("Them", str(spell, "by"));
    assertTrue(
        b.text().contains("  STACK: Lightning Strike by Them - " + str(spell, "text") + "\n"));
    assertEquals("{1}{R}", str(info(b, "Lightning Strike"), "cost"));
    assertTrue(
        list(v, "said").stream().allMatch(o -> str(map(o), "kind").equals("log")), v.toString());

    b.game.getStack().clear();
    priority(b, "pass");
    Map<String, Object> ping =
        choices(b).stream()
            .filter(c -> str(c, "kind").equals("activate"))
            .findFirst()
            .orElseThrow();
    assertEquals(id(b, "activate", pinger), str(ping, "id"));
    assertEquals("{T}", str(ping, "cost"));
    assertTrue(str(ping, "text").contains("1 damage"), ping.toString());
    assertTrue(str(ping, "label").startsWith("activate Prodigal Pyromancer {{T}} "));
    assertEquals(pinger.getId(), num(map(ping.get("card")), "id"));
    Map<String, Object> mana =
        choices(b).stream().filter(c -> str(c, "kind").equals("tap")).findFirst().orElseThrow();
    assertEquals("tap Mountain for R id" + num(map(mana.get("card")), "id"), str(mana, "label"));
    Map<String, Object> q = question(b);
    assertEquals("priority", str(q, "kind"));
    assertEquals("", str(q, "title"));
    assertEquals(1, num(q, "min"));
    assertEquals(1, num(q, "max"));
  }

  @Test
  void textIsTheSameForWhatRandomGamesSeldomMeet() throws Exception {
    Board b = new Board();
    Card cavern = b.yours("Cavern of Souls");
    cavern.setChosenType("Goblin");
    cavern.setTapped(true);
    b.yours("Mountain");
    Card giant = b.yours("Hill Giant");
    giant.setDamage(2);
    giant.setCounters(CounterEnumType.P1P1, 2);
    b.yours("Grizzly Bears").setTapped(true);
    b.yourGraveyard("Shock");
    b.yourGraveyard("Shock");
    Card walker = b.theirs("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Card brute = b.theirs("Boggart Brute");

    // a card name, a wrong one first
    String[] named = {null};
    named[0] =
        b.talk(
            p -> p.chooseCardName(null, f -> true, "of any kind", ""),
            "No Such Card",
            "Grizzly Bears");
    assertEquals("Grizzly Bears", named[0]);
    assertEquals(2, b.views().size());
    Map<String, Object> q = question(b);
    assertEquals("name", str(q, "kind"));
    assertEquals("NAME a card for of any kind", str(q, "title"));
    assertFalse(q.containsKey("choices"));
    assertEquals(1, num(q, "min"));
    assertEquals(1, num(q, "max"));
    assertJson("[{'kind':'error','text':'not a legal name: No Such Card'}]", view(b).get("said"));
    b.ask(p -> p.chooseCardName(null, List.of(face("Serra Angel"), face("Shock")), ""), "Shock");
    assertEquals("choose", str(question(b), "kind"));
    assertEquals("text", kinds(b).get(0));
    assertEquals("{3}{W}{W}", str(info(b, "Serra Angel"), "cost"));

    // blockers: two for menace, and the Bears are tapped
    b.yours("Gray Ogre");
    Combat menace = b.theyAttack(brute);
    b.talk(
        p -> {
          p.declareBlockers(b.you, menace);
          return null;
        },
        "#0",
        "none");
    Map<String, Object> blocking = choices(b).get(0);
    assertEquals(2, num(blocking, "needs"));
    assertEquals(brute.getId(), num(blocking, "other"));
    assertTrue(b.text().contains("!! illegal block: "), b.text());

    // an attack that is asked again, with a wrong answer and with pass
    b.step(PhaseType.COMBAT_DECLARE_ATTACKERS, true);
    int before = b.views().size();
    Combat asked = b.attacking();
    b.talk(
        p -> {
          p.declareAttackers(b.you, asked);
          return null;
        },
        "#99",
        "pass",
        "none");
    assertEquals(before + 3, b.views().size());
    assertEquals("attack", str(question(b), "kind"));
    assertTrue(choices(b).stream().anyMatch(c -> num(c, "other") == walker.getId()));

    // a wrong answer to priority, and a reveal from the library
    b.step(PhaseType.MAIN1, true);
    Card seen = b.theirLibrary("Island");
    b.talk(
        p -> {
          p.reveal(new CardCollection(seen), ZoneType.Library, b.them, "", true);
          return p.chooseSpellAbilityToPlay();
        },
        "rubbish",
        "pass");
    SeatText.check(b.text(), b.views(), "");
  }

  /** An attack on your planeswalker, which may then leave combat before you are asked. */
  private static Map<String, Object> attackedWalker(boolean leaves) {
    Board b = new Board();
    b.yours("Grizzly Bears");
    Card walker = b.yours("Chandra, Torch of Defiance");
    Card attacker = b.theirs("Gray Ogre");
    Combat combat = b.theyAttack();
    combat.addAttacker(attacker, walker);
    if (leaves) combat.removeFromCombat(walker);
    block(b, combat, "none");
    SeatText.check(b.text(), b.views(), "");
    assertEquals(leaves, b.text().contains("-> <Nothing>"), b.text());
    Map<String, Object> fight = map(list(view(b), "combat").get(0));
    assertEquals(attacker.getId(), num(fight, "attacker"));
    assertEquals(leaves ? -1 : walker.getId(), num(fight, "attacked"));
    return fight;
  }

  @Test
  void attacksOnWhatIsNotThePlayer() {
    assertFalse(attackedWalker(false).containsKey("blockers"));
    assertFalse(attackedWalker(true).containsKey("blockers"));
  }

  @Test
  void repliesAreNotSaid() throws Exception {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirs("Grizzly Bears");
    priority(b, "pass");
    // view prints the new line of the log, and the text shows each only once
    b.talkAfter(
        p -> p.chooseSpellAbilityToPlay(),
        () -> b.game.getGameLog().add(GameLogEntryType.LIFE, "Life: Ada 20 > 19"),
        "view",
        "facts",
        "deck",
        "card Shock",
        "mana",
        "pass");
    assertTrue(b.text().contains("  FACT "), b.text());
    assertEquals(3, b.views().size());
    assertNull(said(b, 1));
    assertJson("[{'kind':'log','text':'Life: Life: Ada 20 > 19'}]", said(b, 2));

    // commands that were queued before the turn moved on
    b.talkWithStale(p -> p.chooseSpellAbilityToPlay(), "cast Shock", "pass");
    priority(b, "pass");
    assertJson(
        "[{'kind':'error','text':'dropped queued commands: the turn moved on'}]", said(b, 4));
  }

  private static Object said(Board b, int view) {
    return map(Json.read(b.views().get(view))).get("said");
  }

  @Test
  void theStackIsTopFirstAndATokenSpeaksForItself() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    SpellAbility first = b.theyCast("Lightning Strike", b.you);
    // A token that is no longer anywhere to be seen, but whose ability still waits.
    Card token =
        TokenInfo.getProtoType(
            "r_1_1_goblin", ability(first.getHostCard(), "DB$ Pump"), b.them, false);
    SpellAbility second = ability(token, "DB$ Pump | Defined$ Self");
    second.setActivatingPlayer(b.them);
    b.game.getStack().add(second);
    b.them
        .getZone(ZoneType.Battlefield)
        .add(
            TokenInfo.getProtoType(
                "w_1_1_soldier", ability(first.getHostCard(), "DB$ Pump"), b.them, false));
    priority(b, "ok");
    assertEquals(
        List.of("Goblin Token", "Lightning Strike"),
        cards(view(b), "stack").stream().map(x -> str(x, "name")).toList());
    assertJson("{'type':'Creature - Goblin','colors':'R'}", info(b, "Goblin Token"));
    assertJson("{'type':'Creature - Soldier','colors':'W'}", info(b, "Soldier Token"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void choicesFromAHiddenZoneHoldThoseCardsAndNoOthers() {
    Board b = new Board();
    Card shock = b.inHand("Shock");
    Card one = b.theirLibrary("Serra Angel"), two = b.theirLibrary("Gray Ogre");
    b.theirLibrary("Counterspell");
    b.theirHand("Pacifism");
    SpellAbility sa = shock.getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    b.ask(
        p ->
            p.chooseCardsForEffect(
                new CardCollection(List.of(one, two)), sa, "Take", 0, 1, true, Map.of()),
        "none");
    assertEquals(List.of("card", "card"), kinds(b));
    assertJson(
        "{'id':"
            + one.getId()
            + ",'name':'Serra Angel','zone':'Library','type':'Creature - Angel','creature':true,"
            + "'power':4,'toughness':4}",
        choices(b).get(0).get("card"));
    assertEquals(
        List.of("Shock", "Serra Angel", "Gray Ogre"),
        List.copyOf(map(view(b).get("cards")).keySet()));
    assertFalse(b.views().get(0).contains("Counterspell"), b.views().get(0));
    assertFalse(b.views().get(0).contains("Pacifism"), b.views().get(0));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void onlyACreatureOnTheBattlefieldIsSick() {
    Board b = new Board();
    Card land = b.yours("Mountain"), dead = b.yourGraveyard("Gray Ogre");
    Card creature = b.yours("Hill Giant");
    for (Card c : List.of(land, dead, creature)) c.setSickness(true);
    b.inHand("Mountain");
    priority(b, "pass");
    assertTrue(flag(card(b, "you", "battlefield", creature), "sick"));
    assertFalse(card(b, "you", "battlefield", land).containsKey("sick"));
    assertFalse(card(b, "you", "graveyard", dead).containsKey("sick"));
    SeatText.check(b.text(), b.views(), "");
  }

  private static List<String> secretViews(String type) {
    Board b = new Board();
    Card theirs = b.theirs("A Killer Among Us"), mine = b.yours("A Killer Among Us");
    theirs.setSecretChosenType(type);
    mine.setSecretChosenType(type);
    b.inHand("Mountain");
    priority(b, "pass");
    return b.views();
  }

  @Test
  void secretChoicesStaySecret() {
    assertEquals(secretViews("Human"), secretViews("Goblin"));

    Board b = new Board();
    Card theirs = b.theirs("A Killer Among Us");
    theirs.setSecretChosenType("Goblin");
    theirs.revealChosenType();
    b.inHand("Mountain");
    priority(b, "pass");
    assertEquals("Goblin", str(card(b, "them", "battlefield", theirs), "chosenType"));
  }

  @Test
  void aRevealedTokenKeepsItsEntryInCards() {
    Board b = new Board();
    b.inHand("Mountain");
    Card token =
        TokenInfo.getProtoType(
            "r_1_1_goblin", ability(b.yours("Grizzly Bears"), "DB$ Pump"), b.them, false);
    b.them.getZone(ZoneType.Battlefield).add(token);
    b.ask(
        p -> {
          p.reveal(new CardCollection(token), ZoneType.Battlefield, b.them, "", true);
          return p.chooseSpellAbilityToPlay();
        },
        "pass");
    assertEquals("revealed", str(map(list(view(b), "said").get(0)), "kind"));
    assertJson("{'type':'Creature - Goblin','colors':'R'}", info(b, "Goblin Token"));
  }

  @Test
  void mineIsWhatYouControl() {
    Board b = new Board();
    b.inHand("Mountain");
    Card taken = b.holds(b.them, b.you, "Grizzly Bears");
    Card lost = b.holds(b.you, b.them, "Hill Giant");
    priority(b, "pass");
    assertTrue(flag(card(b, "you", "battlefield", taken), "mine"));
    assertFalse(card(b, "them", "battlefield", lost).containsKey("mine"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void aCardSpeaksForANameThatATokenHasToo() {
    Board b = new Board();
    b.inHand("Mountain");
    Card token =
        TokenInfo.getProtoType(
            "r_1_1_goblin", ability(b.yours("Forest"), "DB$ Pump"), b.them, false);
    token.setName("Grizzly Bears");
    b.them.getZone(ZoneType.Battlefield).add(token);
    b.yours("Grizzly Bears");
    priority(b, "pass");
    assertEquals("{1}{G}", str(info(b, "Grizzly Bears"), "cost"));
  }

  @Test
  void aRefusedAnswerSaysWhatItDropped() throws Exception {
    Board b = new Board();
    b.inHand("Mountain");
    b.talk(p -> p.chooseSpellAbilityToPlay(), "rubbish\npass", "pass");
    assertJson(
        "[{'kind':'error','text':'no option matches \\u0027rubbish\\u0027"
            + " (dropping queued: [pass])'}]",
        view(b).get("said"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void aKeywordIsGivenByItsTitle() {
    Board b = new Board();
    b.inHand("Mountain");
    Card bears = b.yours("Grizzly Bears");
    AbilityUtils.resolve(ability(bears, "DB$ Pump | Defined$ Self | KW$ Ward:2"));
    priority(b, "pass");
    assertJson("['Ward {2}']", card(b, "you", "battlefield", bears).get("keywords"));
  }

  @Test
  void aRevealedCardWithoutANameHasTheIdThatTheTextGives() {
    Board b = new Board();
    b.inHand("Mountain");
    Card down = b.theirs("Serra Angel");
    down.turnFaceDown(true);
    assertNotEquals(down.getId(), down.getHiddenId());
    b.ask(
        p -> {
          p.reveal(new CardCollection(down), ZoneType.Battlefield, b.them, "", true);
          return p.chooseSpellAbilityToPlay();
        },
        "pass");
    Map<String, Object> said = map(list(view(b), "said").get(0));
    assertJson("[{'id':" + (1000000 + down.getHiddenId()) + "}]", list(said, "cards"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void aCardThatIsNoCreatureHasNoPower() {
    Board b = new Board();
    b.inHand("Mountain");
    Card copter = b.yours("Smuggler's Copter");
    // Off the battlefield Forge still has the numbers printed on a Vehicle.
    Card buried = b.yourGraveyard("Smuggler's Copter");
    priority(b, "pass");
    for (Map<String, Object> shown :
        List.of(card(b, "you", "battlefield", copter), card(b, "you", "graveyard", buried)))
      for (String no : List.of("creature", "power", "toughness"))
        assertFalse(shown.containsKey(no), shown.toString());
  }

  /** The same things for one player as for the other, and what that player's side should hold. */
  private static String furnish(Board b, boolean yours) {
    Function<String, Card> field = yours ? b::yours : b::theirs;
    Function<String, Card> buried = yours ? b::yourGraveyard : b::theirGraveyard;
    Function<String, Card> exiled = yours ? b::yourExile : b::theirExile;
    Function<String, Card> drawn = yours ? b::inHand : b::theirHand;
    Function<String, Card> deck = yours ? b::yourLibrary : b::theirLibrary;
    Player owner = yours ? b.you : b.them;

    Card giant = field.apply("Hill Giant");
    giant.setDamage(2);
    giant.setCounters(CounterEnumType.P1P1, 2);
    giant.setTapped(true);
    Card aura = field.apply("Pacifism");
    aura.attachToEntity(giant, null);
    Card token = TokenInfo.getProtoType("r_1_1_goblin", of(giant), owner, false);
    owner.getZone(ZoneType.Battlefield).add(token);
    Card walker = field.apply("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Card down = b.faceDown(field.apply("Serra Angel"));
    Card cavern = field.apply("Cavern of Souls");
    cavern.setChosenType("Goblin");
    Card shock = buried.apply("Shock"), ogre = buried.apply("Gray Ogre");
    Card forest = exiled.apply("Forest");
    Card gone = b.faceDown(exiled.apply("Counterspell"));
    // The owner may look at it, and nobody else.
    gone.addMayLookFaceDownExile(owner);
    for (int i = 0; i < (yours ? 2 : 3); i++) drawn.apply(i == 0 ? "Island" : "Grizzly Bears");
    for (int i = 0; i < (yours ? 2 : 4); i++) deck.apply("Swamp");
    owner.setLife(yours ? 17 : 9, null);
    owner.setCounters(CounterEnumType.POISON, 3, b.you, false);
    owner.setCounters(CounterEnumType.ENERGY, 2, b.you, false);

    String mine = yours ? ",'mine':true" : "";
    String battlefield = "'zone':'Battlefield'" + mine;
    return ("{'name':'"
            + (yours ? "You" : "Them")
            + "','life':"
            + (yours ? 17 : 9)
            + ",'library':"
            + (yours ? 2 : 4)
            + ",'handSize':"
            + (yours ? 2 : 3)
            + ",'counters':{'POISON':3,'ENERGY':2},'battlefield':[{'id':GIANT,'name':'Hill"
            + " Giant',FIELD,'type':'Creature - Giant','creature':true,"
            + "'power':5,'toughness':5,'damage':2,'tapped':true,'counters':{'P1P1':2}},{'id':AURA,'name':'Pacifism',FIELD,'type':'Enchantment"
            + " - Aura','attachedTo':GIANT,'keywords':['Enchant"
            + " creature']},{'id':TOKEN,'name':'Goblin Token',FIELD,'type':'Creature - Goblin',"
            + "'creature':true,'token':true,'power':1,'toughness':1,'sick':true},{'id':WALKER,'name':'Chandra,"
            + " Torch of Defiance',FIELD,'type':'Legendary Planeswalker -"
            + " Chandra','planeswalker':true,'loyalty':4,'counters':{'LOYALTY':4}},"
            + "{'id':DOWN,FIELD,'type':'Creature','creature':true,'power':2,'toughness':2,"
            + "'faceDown':true"
            + (yours ? ",'under':'Serra Angel'" : "")
            + "},"
            + "{'id':CAVERN,'name':'Cavern of Souls','makes':'WUBRGC',FIELD,'type':'Land','land':true,"
            + "'chosenType':'Goblin'}],"
            + "'graveyard':["
            + "{'id':SHOCK,'name':'Shock','zone':'Graveyard'MINE,'type':'Instant'},"
            + "{'id':OGRE,'name':'Gray Ogre','zone':'Graveyard'MINE,'type':'Creature - Ogre',"
            + "'creature':true,'power':2,'toughness':2}],"
            + "'exile':["
            + "{'id':FOREST,'name':'Forest','zone':'Exile'MINE,'type':'Basic Land - Forest',"
            + "'land':true},"
            // Face down it is a 2/2 creature, also in exile.
            + (yours
                ? "{'id':GONE,'zone':'Exile','mine':true,'type':'Creature','creature':true,"
                    + "'power':2,'toughness':2,'faceDown':true,'under':'Counterspell'}"
                : "{'faceDown':true}")
            + "]}")
        .replace("FIELD", battlefield)
        .replace("MINE", mine)
        .replace("GIANT", "" + giant.getId())
        .replace("AURA", "" + aura.getId())
        .replace("TOKEN", "" + token.getId())
        .replace("WALKER", "" + walker.getId())
        .replace("DOWN", "" + SeatView.number(down))
        .replace("CAVERN", "" + cavern.getId())
        .replace("SHOCK", "" + shock.getId())
        .replace("OGRE", "" + ogre.getId())
        .replace("FOREST", "" + forest.getId())
        .replace("GONE", "" + SeatView.number(gone));
  }

  @Test
  void bothSidesOfTheTableInEveryZone() {
    Board b = new Board();
    String you = furnish(b, true), them = furnish(b, false);
    priority(b, "pass");
    assertJson(you, view(b).get("you"));
    assertJson(them, view(b).get("them"));
    List<Card> hand = new ArrayList<>();
    b.you.getCardsIn(ZoneType.Hand).forEach(hand::add);
    assertJson(
        "[{'id':"
            + hand.get(0).getId()
            + ",'name':'Island','zone':'Hand','mine':true,'type':'Basic Land - Island',"
            + "'land':true},{'id':"
            + hand.get(1).getId()
            + ",'name':'Grizzly Bears','zone':'Hand','mine':true,'type':'Creature - Bear',"
            + "'creature':true,'power':2,'toughness':2}]",
        view(b).get("hand"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void theirExileIsShownAsYouMaySeeIt() {
    Board b = new Board();
    Card open = b.theirExile("Serra Angel");
    Card gone = b.faceDown(b.theirExile("Counterspell"));
    gone.addMayLookFaceDownExile(b.them);
    b.inHand("Mountain");
    priority(b, "pass");
    assertJson(
        "[{'id':"
            + open.getId()
            + ",'name':'Serra Angel','zone':'Exile','type':'Creature - Angel','creature':true,"
            + "'power':4,'toughness':4},{'faceDown':true}]",
        side(b, "them").get("exile"));
  }

  @Test
  void aCombatWithTwoOfEverything() {
    Board b = new Board();
    Card bears = b.yours("Grizzly Bears"), ogre = b.yours("Gray Ogre");
    Card walker = b.yours("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Card mine = b.yours("Holy Strength");
    mine.attachToEntity(bears, null);
    Card theirs = b.theirs("Holy Strength");
    theirs.attachToEntity(ogre, null);
    Card giant = b.theirs("Hill Giant"), goblin = b.theirs("Raging Goblin");
    Card one = b.yours("Mountain"), two = b.yours("Mountain");
    b.yours("Forest");
    b.inHand("Shock");
    Combat combat = b.theyAttack(giant);
    combat.addAttacker(goblin, walker);
    // The first and the third choice: both block the Giant.
    block(b, combat, "#0;#2");
    assertEquals(
        List.of(giant.getId(), goblin.getId(), giant.getId(), goblin.getId()),
        choices(b).stream().map(c -> num(c, "other")).toList());
    assertEquals(0, num(question(b), "min"));
    assertEquals(4, num(question(b), "max"));
    for (Card land : List.of(one, two)) tapForMana(b, land);
    priority(b, "pass");
    Map<String, Object> v = view(b);
    assertJson(
        "[{'attacker':"
            + giant.getId()
            + ",'blockers':["
            + bears.getId()
            + ","
            + ogre.getId()
            + "]},{'attacker':"
            + goblin.getId()
            + ",'attacked':"
            + walker.getId()
            + "}]",
        v.get("combat"));
    assertJson("{'R':2}", v.get("pool"));
    assertFalse(v.containsKey("yourTurn"), v.toString());
    assertEquals(4, num(v, "turn"));
    assertEquals("COMBAT_DECLARE_ATTACKERS", str(v, "phase"));
    assertEquals(ogre.getId(), num(card(b, "them", "battlefield", theirs), "attachedTo"));
    assertEquals(bears.getId(), num(card(b, "you", "battlefield", mine), "attachedTo"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void yourAttackYourSpellAndTwoRevealedCards() {
    Board b = new Board();
    Card bears = b.yours("Grizzly Bears"), ogre = b.yours("Gray Ogre");
    Card walker = b.theirs("Chandra, Torch of Defiance");
    walker.setCounters(CounterEnumType.LOYALTY, 4);
    Card one = b.theirHand("Serra Angel"), two = b.theirHand("Counterspell");
    b.yours("Mountain");
    b.inHand("Shock");
    Card shock = b.nowhere(b.you, "Shock");
    b.game.getStackZone().add(shock);
    SpellAbility below = shock.getFirstSpellAbility();
    below.setActivatingPlayer(b.you);
    below.getTargets().add(b.them);
    b.game.getStack().add(below);
    // Theirs is on top, so you are asked.
    SpellAbility above = b.theyCast("Lightning Strike", b.you);
    Combat combat = b.youAttackWith(bears);
    combat.addAttacker(ogre, walker);
    run(
        b,
        p -> {
          p.reveal(new CardCollection(List.of(one, two)), ZoneType.Hand, b.them, "", true);
          p.chooseSpellAbilityToPlay();
        },
        "ok");
    assertJson(
        "[{'attacker':"
            + bears.getId()
            + "},{'attacker':"
            + ogre.getId()
            + ",'attacked':"
            + walker.getId()
            + "}]",
        view(b).get("combat"));
    List<Map<String, Object>> stack = cards(view(b), "stack");
    assertEquals(List.of("Them", "You"), stack.stream().map(x -> str(x, "by")).toList());
    assertEquals(
        List.of(above.getHostCard().getId(), shock.getId()),
        stack.stream().map(x -> num(x, "card")).toList());
    Map<String, Object> revealed =
        list(view(b), "said").stream()
            .map(SeatText::map)
            .filter(x -> str(x, "kind").equals("revealed"))
            .findFirst()
            .orElseThrow();
    assertJson(
        "[{'id':"
            + one.getId()
            + ",'name':'Serra Angel'},{'id':"
            + two.getId()
            + ",'name':'Counterspell'}]",
        revealed.get("cards"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void aSpellIsByWhoeverCastIt() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    // Each casts a card that the other owns. Theirs is on top, so you are asked.
    for (Player caster : List.of(b.you, b.them)) {
      Card c = b.nowhere(caster == b.you ? b.them : b.you, "Shock");
      b.game.getStackZone().add(c);
      SpellAbility sa = c.getFirstSpellAbility();
      sa.setActivatingPlayer(caster);
      sa.getTargets().add(b.you);
      b.game.getStack().add(sa);
    }
    priority(b, "ok");
    assertEquals(
        List.of("Them", "You"), cards(view(b), "stack").stream().map(x -> str(x, "by")).toList());
  }

  @Test
  void onlyWhatHasACostOrATextSaysIt() {
    Board b = new Board();
    b.yours("Mountain");
    b.yours("Prodigal Pyromancer");
    b.inHand("Mountain");
    b.inHand("Shock");
    priority(b, "pass");
    Map<String, Map<String, Object>> by = new LinkedHashMap<>();
    for (Map<String, Object> c : choices(b)) by.put(str(c, "kind"), c);
    assertFalse(by.get("play").containsKey("cost"), by.get("play").toString());
    assertFalse(by.get("play").containsKey("text"), by.get("play").toString());
    assertEquals("{R}", str(by.get("cast"), "cost"));
    assertFalse(by.get("cast").containsKey("text"), by.get("cast").toString());
    assertTrue(str(by.get("activate"), "text").contains("1 damage"), by.get("activate").toString());
  }

  @Test
  void aTokenWithRulesTextKeepsIt() {
    Board b = new Board();
    b.inHand("Mountain");
    Card token = TokenInfo.getProtoType("c_a_treasure_sac", of(b.yours("Forest")), b.them, false);
    b.them.getZone(ZoneType.Battlefield).add(token);
    priority(b, "pass");
    assertFalse(token.getOracleText().isEmpty());
    assertEquals(token.getOracleText(), str(info(b, "Treasure Token"), "text"));
  }

  private static boolean named(Board b, String name) {
    return map(view(b).getOrDefault("cards", Map.of())).containsKey(name);
  }

  private static SpellAbility of(Card host) {
    return ability(host, "DB$ Pump | Defined$ Self");
  }

  @Test
  void theCardBeingCastIsInCards() {
    Board b = new Board();
    b.yours("Plains");
    b.yours("Plains");
    b.yours("Grizzly Bears");
    b.theirs("Hill Giant");
    Card pacifism = b.inHand("Pacifism");
    priority(b, "pass");
    SpellAbility cast = priority(b, id(b, "cast", pacifism)).get(0);
    run(b, p -> p.playChosenSpellAbility(cast), "#1");
    assertEquals("TARGET for Pacifism: Pacifism", str(question(b), "title"));
    assertEquals("{1}{W}", str(info(b, "Pacifism"), "cost"));
    assertEquals("Enchantment - Aura", str(info(b, "Pacifism"), "type"));
  }

  @Test
  void aQuestionHasTheCardThatAsksIt() {
    Board b = new Board();
    // In no zone of the view, as a card is while it is being cast.
    Card strike = b.nowhere(b.you, "Lightning Strike");
    Card angel = b.nowhere(b.them, "Serra Angel");
    SpellAbility sa = of(strike);
    run(b, p -> p.chooseNumber(sa, "How many", 0, 1), "#0");
    assertTrue(named(b, "Lightning Strike"), view(b).toString());
    run(b, p -> p.confirmAction(of(angel), null, "Draw?", List.of(), null, Map.of()), "no");
    assertTrue(named(b, "Serra Angel"), view(b).toString());
    assertFalse(named(b, "Lightning Strike"), view(b).toString());
    run(b, p -> p.chooseSomeType("creature type", sa, List.of("Elf", "Goblin"), false), "#0");
    assertTrue(named(b, "Lightning Strike"), view(b).toString());
    // Nothing stays behind for a question that no card asks.
    priority(b, "pass");
    assertFalse(named(b, "Lightning Strike"), view(b).toString());

    // Nor when the question ends in an exception: a seat that is told to stop while it waits.
    Thread.currentThread().interrupt();
    assertThrows(RuntimeException.class, () -> run(b, p -> p.chooseNumber(sa, "How many", 0, 1)));
    assertFalse(Thread.interrupted());
    priority(b, "pass");
    assertFalse(named(b, "Lightning Strike"), view(b).toString());

    // A token that is gone speaks for itself.
    Card token = TokenInfo.getProtoType("r_1_1_goblin", of(strike), b.them, false);
    run(b, p -> p.confirmAction(of(token), null, "Draw?", List.of(), null, Map.of()), "no");
    assertJson("{'type':'Creature - Goblin','colors':'R'}", info(b, "Goblin Token"));
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void everyKindOfQuestionHasItsSource() throws Exception {
    Board b = new Board();
    Card source = b.nowhere(b.you, "Lightning Strike");
    Card land = b.yours("Mountain");
    b.inHand("Shock");
    SpellAbility sa = of(source);
    List<AbilitySub> modes =
        b.nowhere(b.you, "Boros Charm").getFirstSpellAbility().getAdditionalAbilityList("Choices");
    modes.forEach(m -> m.setActivatingPlayer(b.you));
    CardCollection one = new CardCollection(land), two = new CardCollection(land);
    two.add(b.yours("Forest"));
    List<Consumer<ClaudeController>> asks =
        List.of(
            p -> p.chooseModeForAbility(sa, modes, 1, 1, false),
            p -> p.payCostToPreventEffect(new Cost("PayLife<1>", false), sa, false, null),
            p -> p.askDiscard(0, 1, one, sa),
            p -> p.chooseCardsToDiscardFrom(b.them, sa, one, 0, 1, null),
            p -> p.chooseCardsForEffect(one, sa, "Take", 0, 1, true, Map.of()),
            p -> p.chooseSingleEntityForEffect(one, null, sa, "Take", true, null, Map.of()),
            p -> p.chooseEntitiesForEffect(one, 0, 1, null, sa, "Take", null, Map.of()),
            p -> p.chooseSingleCardForZoneChange(null, null, sa, one, null, "Take", true, null),
            p -> p.choosePermanentsToSacrifice(sa, 0, 1, one, "one"),
            p -> p.chooseSingleSpellForEffect(List.of(of(land), of(land)), sa, "Which", Map.of()),
            p -> p.chooseCardName(sa, List.of(face("Shock"), face("Forest")), ""));
    for (Consumer<ClaudeController> ask : asks) {
      int before = b.views().size();
      run(b, ask, "#0");
      assertEquals(before + 1, b.views().size(), b.text());
      assertTrue(named(b, "Lightning Strike"), view(b).toString());
    }
    b.talk(p -> p.chooseCardName(sa, f -> true, "of any kind", ""), "No Such Card", "Shock");
    for (int asked = 1; asked <= 2; asked++)
      assertTrue(
          map(map(Json.read(b.views().get(b.views().size() - asked))).get("cards"))
              .containsKey("Lightning Strike"));
  }

  @Test
  void yesOrNoAboutATriggerAnXAndAnOptionalCost() {
    Board b = new Board();
    for (int i = 0; i < 12; i++) b.yours("Mountain");
    var trigger = b.nowhere(b.you, "Reclamation Sage").getTriggers().iterator().next();
    Card source = b.nowhere(b.you, "Lightning Strike");
    trigger.setHostCard(source);
    SpellAbility may = of(source);
    may.setOptionalTrigger(true);
    run(b, p -> p.confirmTrigger(new WrappedAbility(trigger, may, b.you)), "no");
    assertTrue(named(b, "Lightning Strike"), view(b).toString());

    SpellAbility blaze = b.nowhere(b.you, "Blaze").getFirstSpellAbility();
    blaze.setActivatingPlayer(b.you);
    int before = b.views().size();
    run(b, p -> p.playChosenSpellAbility(blaze), "#1", "#0");
    Map<String, Object> x = map(Json.read(b.views().get(before)));
    assertEquals("X for Blaze", str(map(x.get("question")), "title"));
    assertTrue(map(x.get("cards")).containsKey("Blaze"), x.toString());

    SpellAbility burst = b.nowhere(b.you, "Burst Lightning").getFirstSpellAbility();
    burst.setActivatingPlayer(b.you);
    before = b.views().size();
    run(b, p -> p.playSaFromPlayEffect(burst), "no", "#0");
    Map<String, Object> kick = map(Json.read(b.views().get(before)));
    assertTrue(str(map(kick.get("question")), "title").startsWith("Pay optional cost "));
    assertTrue(map(kick.get("cards")).containsKey("Burst Lightning"), kick.toString());
  }

  @Test
  void aReplacementEffectNamesItsCardOnlyWhenTheSeatMaySeeIt() {
    Board b = new Board();
    b.inHand("Mountain");
    var mine = b.nowhere(b.you, "Rest in Peace").getReplacementEffects().iterator().next();
    run(b, p -> p.confirmReplacementEffect(mine, null, null, "exile it"), "no");
    assertTrue(named(b, "Rest in Peace"), view(b).toString());
    var theirs = b.theirHand("Leyline of the Void").getReplacementEffects().iterator().next();
    run(b, p -> p.confirmReplacementEffect(theirs, null, null, "exile it"), "no");
    assertFalse(b.views().get(1).contains("Leyline"), b.views().get(1));
  }

  @Test
  void aFaceDownSourceStaysNameless() {
    assertEquals(sourceFaceDown("Serra Angel"), sourceFaceDown("Gray Ogre"));
  }

  private static String sourceFaceDown(String hidden) {
    Board b = new Board();
    Card down = b.faceDown(b.theirs(hidden));
    b.inHand("Mountain");
    run(b, p -> p.confirmAction(of(down), null, "Draw?", List.of(), null, Map.of()), "no");
    assertFalse(b.views().get(0).contains(hidden), b.views().get(0));
    return b.views().get(0);
  }

  private static forge.card.ICardFace face(String name) {
    return forge.StaticData.instance().getCommonCards().getFaceByName(name);
  }

  @Test
  void filesHoldTheViews(@TempDir Path dir) throws IOException {
    List<String> views = List.of("{\"line\":1,\"said\":\"é 中\"}", "{\"line\":2}");
    Path file = dir.resolve("seat1.jsonl.gz");
    Duel.writeViews(file, false, views);
    try (var in =
        new BufferedReader(
            new InputStreamReader(
                new GZIPInputStream(Files.newInputStream(file)), StandardCharsets.UTF_8))) {
      assertEquals(views, new ArrayList<>(in.lines().toList()));
    }
    Path ai = dir.resolve("seat2.jsonl.gz");
    Duel.writeViews(ai, true, views);
    assertFalse(Files.exists(ai));
  }

  /** worked in the view with this number, or null if it has none. */
  private static Map<String, Object> worked(Board b, int view) {
    Object worked = map(Json.read(b.views().get(view))).get("worked");
    return worked == null ? null : map(worked);
  }

  private static Map<String, Object> worked(Board b) {
    return worked(b, b.views().size() - 1);
  }

  private static String without(String view) {
    int at = view.lastIndexOf(",\"worked\":");
    return at < 0 ? view : view.substring(0, at) + "}";
  }

  /** A person's board on which Lightning Bolt wins now, and an attack does not. */
  private static Board boltWins(boolean person) {
    Board b = new Board(person);
    b.yours("Mountain");
    b.yours("Goblin Piker");
    b.inHand("Lightning Bolt");
    b.theirs("Grizzly Bears");
    b.theirLife(3);
    return b;
  }

  @Test
  void numbersForThreeKindsOfQuestion() throws Exception {
    Board b = boltWins(true);
    priority(b, "pass");
    assertEquals("#0", worked(b).get("win"), view(b).toString());
    assertTrue(worked(b).toString().contains("aimed at the opponent"), view(b).toString());
    attack(b, b.attacking(), "none");
    assertEquals("attack", str(question(b), "kind"));
    assertEquals(List.of("facts"), List.copyOf(worked(b).keySet()));
    assertTrue(worked(b).toString().contains("Attacking with everything deals"));
    assertFalse(worked(b).toString().contains("aimed"), view(b).toString());
    Card giant = b.theirs("Hill Giant");
    block(b, b.theyAttack(giant), "none");
    assertEquals("block", str(question(b), "kind"));
    assertEquals(List.of("facts"), List.copyOf(worked(b).keySet()));
    assertTrue(worked(b).toString().contains("If you block nothing"));
    assertFalse(worked(b).toString().contains("aimed"), view(b).toString());

    int before = b.views().size();
    b.step(PhaseType.MAIN1, true);
    var bolt = b.game.getCardsIn(ZoneType.Hand).getFirst().getFirstSpellAbility();
    bolt.setActivatingPlayer(b.you);
    run(b, p -> p.askTargets(bolt), "#0");
    run(b, p -> p.mulliganKeepHand(b.you, 0), "yes");
    run(b, p -> p.arrangeForScry(new CardCollection(b.yourLibrary("Island"))), "none");
    var sa = b.nowhere(b.you, "Shock").getFirstSpellAbility();
    b.talk(p -> p.chooseCardName(sa, f -> true, "of any kind", ""), "Shock");
    List<SpellAbility> triggers = new ArrayList<>();
    for (String name : List.of("Soul Warden", "Impact Tremors")) {
      var trigger = b.nowhere(b.you, name).getTriggers().iterator().next();
      triggers.add(new WrappedAbility(trigger, trigger.ensureAbility(), b.you));
    }
    run(b, p -> p.orderSimultaneousSa(triggers), "#1;#0");
    List<String> kinds = new ArrayList<>();
    for (int i = before; i < b.views().size(); i++) {
      assertNull(worked(b, i), b.views().get(i));
      kinds.add(str(map(map(Json.read(b.views().get(i))).get("question")), "kind"));
    }
    assertEquals(List.of("choose", "choose", "choose", "name", "order"), kinds);

    Board quiet = new Board(true);
    priority(quiet, "pass");
    assertTrue(quiet.views().get(0).contains(",\"worked\":{}}"), quiet.views().get(0));
  }

  /** The ability of the attack trigger of this card, replaced by this one. */
  private static SpellAbility trigger(Card card, SpellAbility sa) {
    card.getTriggers().forEach(t -> t.setOverridingAbility(sa));
    return sa;
  }

  @Test
  void onlyAPersonGetsTheNumbers() {
    List<String> views = new ArrayList<>(), texts = new ArrayList<>();
    for (boolean person : new boolean[] {false, true}) {
      Board b = boltWins(person);
      Card claw = b.yours("Hired Claw");
      // Working the numbers out tells the trigger's ability who would use it.
      var ping =
          AbilityFactory.getAbility("DB$ DealDamage | ValidTgts$ Opponent | NumDmg$ 1", claw);
      trigger(claw, ping);
      priority(b, "pass");
      assertEquals(person, ping.getActivatingPlayer() != null);
      assertEquals(person, b.views().get(0).contains("\"worked\""), b.views().get(0));
      assertEquals(person, b.pilot.worked("priority") != null);
      views.add(b.views().get(0));
      texts.add(b.text());
    }
    assertEquals(views.get(0), without(views.get(1)));
    assertEquals(texts.get(0), texts.get(1));
  }

  /** amount: what Lightning Bolt deals, as a value of a card script. */
  private static List<String> numbersViews(
      String amount, String theirDown, String hand, String mine, String theirs) {
    Board b = boltWins(true);
    Card bolt = b.game.getCardsIn(ZoneType.Hand).getFirst();
    bolt.setSVar("X", amount);
    bolt.getFirstSpellAbility().putParam("NumDmg", "X");
    Card down = b.faceDown(b.theirs(theirDown));
    b.faceDown(b.theirExile(hand));
    b.faceDown(b.yourExile(theirs));
    b.theirHand(hand);
    b.theirHand(theirDown);
    b.yourLibrary(mine);
    b.yourLibrary(theirs);
    b.theirLibrary(theirs);
    b.theirLibrary(mine);
    priority(b, "pass");
    attack(b, b.attacking(), "none");
    Card giant = b.theirs("Hill Giant");
    block(b, b.theyAttack(giant, down), "none");
    assertEquals(3, b.views().size());
    for (int i = 0; i < 3; i++) assertNotNull(worked(b, i).get("facts"), b.views().get(i));
    return b.views();
  }

  @Test
  void hiddenCardsDoNotChangeTheNumbers() {
    // The last ones count cards that lie face down, where the card under it must not show.
    for (String amount :
        List.of(
            "3",
            "Count$Valid Creature$CardManaCost/Plus.3",
            "Count$Valid Creature.Black/Plus.3",
            "Count$ValidExile Card$CardManaCost/Plus.3",
            "Count$ValidExile Creature.powerGE3/Plus.3",
            "Count$ValidExile Card.Blue/Plus.3")) {
      List<String> one = numbersViews(amount, "Serra Angel", "Counterspell", "Forest", "Craw Wurm");
      List<String> other =
          numbersViews(amount, "Darksteel Myr", "Fencing Ace", "Craw Wurm", "Typhoid Rats");
      assertEquals(one, other, amount);
      assertTrue(one.get(0).contains("aimed at the opponent"), one.get(0));
      for (String name : List.of("Serra Angel", "Counterspell", "Forest", "Craw Wurm"))
        assertFalse(one.toString().contains(name), name);
    }
  }

  /** Lightning Bolt, dealing what this value of a card script says. */
  private static Board boltFor(Map<String, String> svars) {
    Board b = new Board(true);
    b.yours("Mountain");
    b.yours("Goblin Piker");
    Card bolt = b.inHand("Lightning Bolt");
    b.theirHand("Grizzly Bears");
    b.theirHand("Island");
    b.yourLibrary("Craw Wurm");
    b.theirLibrary("Craw Wurm");
    b.theirLife(1);
    svars.forEach(bolt::setSVar);
    bolt.getFirstSpellAbility().putParam("NumDmg", "X");
    return b;
  }

  @Test
  void numbersReadNothingHiddenOrRandom() {
    for (Map<String, String> secret :
        List.of(
            Map.of("X", "Count$ValidLibrary Card.YouOwn"),
            Map.of("X", "Count$ValidHand Creature.OppOwn"),
            Map.of("X", "Count$ValidHand Card.YouOwn+Red"),
            Map.of("X", "Count$ValidHand Card.Red"),
            Map.of("X", "Count$ValidHand Card.ChosenColor/Plus.1"),
            Map.of("X", "Count$ValidHand Card.YouOwn,Card.Red"),
            Map.of("X", "Count$ValidSideboard Card/Plus.2"),
            Map.of("X", "Count$ValidHand Card.OppOwn$CardManaCost"),
            Map.of("X", "Count$ValidGraveyard,Hand Card"),
            Map.of("X", "PlayerCountOpponents$HighestValidHand Creature.YouOwn"),
            Map.of("X", "Count$TopOfLibraryCMC"),
            Map.of("X", "Count$ValidAll Creature"),
            Map.of("X", "Count$Random.2.5"),
            Map.of("X", "SVar$Y/Plus.1", "Y", "SVar$Z", "Z", "Count$ValidLibrary Card"),
            Map.of("X", "Number$1/Plus.Y", "Y", "Count$Random.2.5"),
            Map.of("X", "Count$Valid Creature.powerGEY", "Y", "Count$TopOfLibraryCMC/Times.0"),
            Map.of("X", "Count$Compare Y GE1.5.5", "Y", "Count$ValidLibrary Card"))) {
      Board b = boltFor(secret);
      MyRandom.setRandom(new Random(5));
      priority(b, "pass");
      assertEquals(new Random(5).nextLong(), MyRandom.getRandom().nextLong(), secret.toString());
      assertFalse(worked(b).containsKey("win"), secret + " " + view(b));
      assertFalse(worked(b).toString().contains("aimed"), secret + " " + view(b));
      assertFalse(worked(b).containsKey("failed"), secret + " " + view(b));
    }
    // What facts tells a pilot is as it was, also where the view says nothing.
    Board told = boltFor(Map.of("X", "Count$ValidLibrary Card.YouOwn"));
    priority(told, "facts", "pass");
    assertTrue(told.text().contains("  WINCAST cast Lightning Bolt "), told.text());
    for (Map<String, String> open :
        List.of(
            Map.of("X", "3"),
            Map.of("X", "Count$Valid Creature.YouCtrl"),
            Map.of("X", "Count$ValidHand Card.YouOwn"),
            Map.of("X", "Count$ValidHand Card.OppOwn"),
            Map.of("X", "Count$ValidHand Card.OppOwn/Minus.1"),
            Map.of("X", "PlayerCountOpponents$HighestCardsInHand"),
            Map.of("X", "Count$CardsInYourHand"),
            Map.of("X", "Count$NumInAllHands"),
            Map.of("X", "Count$ValidHand Card.ChosenCtrl/Plus.1"),
            Map.of("X", "Count$ValidHand Card.RememberedPlayerCtrl/Plus.1"),
            Map.of("X", "SVar$Y/Plus.1", "Y", "Count$Valid Creature.YouCtrl"),
            // A value that no amount leads to is nobody's business.
            Map.of("X", "3", "Unused", "Count$Random.2.5"),
            // Nor is one whose name is only the start of a word.
            Map.of("X", "Count$Valid Creature.YouCtrl", "Y", "Count$Random.2.5"))) {
      Board b = boltFor(open);
      MyRandom.setRandom(new Random(5));
      priority(b, "pass");
      assertEquals(new Random(5).nextLong(), MyRandom.getRandom().nextLong(), open.toString());
      assertEquals("#0", worked(b).get("win"), open + " " + view(b));
      assertTrue(worked(b).toString().contains("aimed"), open + " " + view(b));
    }
    // A card that deals as much as there are cards in your hand.
    Board showdown = new Board(true);
    for (int i = 0; i < 5; i++) showdown.yours("Mountain");
    for (String name : List.of("Fateful Showdown", "Forest", "Craw Wurm")) showdown.inHand(name);
    // The card counts itself while it is in the hand. It deals one less, from the stack.
    showdown.theirLife(2);
    priority(showdown, "pass");
    assertTrue(worked(showdown).containsKey("win"), view(showdown).toString());
    assertTrue(worked(showdown).toString().contains("Fateful Showdown aimed at"));
  }

  @Test
  void anAbilitysOwnValuesCountToo() {
    Board b = boltFor(Map.of());
    var bolt = b.game.getCardsIn(ZoneType.Hand).stream().filter(c -> c.getName().startsWith("Li"));
    SpellAbility sa = bolt.findFirst().orElseThrow().getFirstSpellAbility();
    sa.setSVar("X", "Count$ValidLibrary Card");
    priority(b, "pass");
    assertFalse(worked(b).containsKey("win"), view(b).toString());
  }

  @Test
  void theFirstWinningSpellIsNamed() {
    Board b = boltWins(true);
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirLife(2);
    priority(b, "pass");
    assertEquals(2, worked(b).toString().split("aimed at", -1).length - 1, view(b).toString());
    assertEquals("#0", worked(b).get("win"), view(b).toString());
  }

  @Test
  void failedNumbersLeaveTheView() throws Exception {
    for (Throwable why :
        new Throwable[] {
          new IllegalStateException("Counterspell"), new StackOverflowError("Counterspell")
        }) {
      List<String> views = new ArrayList<>(), texts = new ArrayList<>(), errors = new ArrayList<>();
      for (boolean fails : new boolean[] {false, true}) {
        Board b = boltWins(true);
        Card claw = b.yours("Hired Claw");
        b.theirHand("Counterspell");
        boolean[] armed = {false};
        int[] calls = {0};
        SpellAbility ping =
            new SpellAbility.EmptySa(ApiType.DealDamage, claw) {
              @Override
              public void setActivatingPlayer(Player p) {
                // The first two are for the attack beside Lightning Bolt, whose line is then made.
                boolean now = armed[0] && ++calls[0] > 2;
                if (now && why instanceof Error e) throw e;
                if (now) throw (RuntimeException) why;
                super.setActivatingPlayer(p);
              }
            };
        ping.putParam("ValidTgts", "Opponent");
        ping.putParam("NumDmg", "1");
        trigger(claw, ping);
        armed[0] = fails;
        PrintStream err = System.err;
        var printed = new ByteArrayOutputStream();
        System.setErr(new PrintStream(printed, true, StandardCharsets.UTF_8));
        try {
          var answer = b.start(p -> p.chooseSpellAbilityToPlay());
          String asked = b.seat.requestView(List.of(), 10_000);
          assertFalse(asked.contains("Counterspell"), asked);
          b.seat.requestView(List.of("D" + b.seat.prompts, "pass"), 0);
          assertNull(answer.get(10, TimeUnit.SECONDS));
        } finally {
          System.setErr(err);
        }
        errors.add(printed.toString(StandardCharsets.UTF_8));
        assertEquals(fails, calls[0] > 2, "the numbers did not get that far");
        // The next view has what was said meanwhile.
        armed[0] = false;
        priority(b, "pass");
        views.addAll(b.views());
        texts.add(b.text());
      }
      // Without and with the failure, two views each.
      assertTrue(views.get(0).contains("aimed at the opponent"), views.get(0));
      assertEquals(without(views.get(0)), without(views.get(2)));
      assertTrue(views.get(2).endsWith(",\"worked\":{\"failed\":true}}"), views.get(2));
      assertEquals(views.get(1), views.get(3));
      assertEquals(texts.get(0), texts.get(1));
      assertEquals(errors.get(0), errors.get(1));
    }
  }

  @Test
  void workingItOutChangesNothing() {
    Board b = boltWins(true);
    b.yours("Hired Claw");
    // The first view also has what the log said so far.
    priority(b, "pass");
    String first = b.text();
    priority(b, "pass");
    String text = b.text(), asked = text.substring(first.length());
    int decisions = b.seat.prompts, lines = b.seat.views.size();
    var board = List.copyOf(b.game.getCardsIn(ZoneType.Battlefield));
    MyRandom.setRandom(new Random(5));
    for (String kind : List.of("priority", "attack", "block"))
      assertFalse(b.pilot.worked(kind).failed());
    assertNull(b.pilot.worked("choose"));
    assertEquals(new Random(5).nextLong(), MyRandom.getRandom().nextLong());
    assertEquals(text, b.text());
    assertEquals(decisions, b.seat.prompts);
    assertEquals(lines, b.views().size());
    assertEquals(0, b.game.getStack().size());
    assertEquals(board, List.copyOf(b.game.getCardsIn(ZoneType.Battlefield)));
    var bolt = b.game.getCardsIn(ZoneType.Hand).getFirst().getFirstSpellAbility();
    assertTrue(bolt.getTargets().isEmpty());
    priority(b, "pass");
    // The line is where the question stands in the text, so it has moved on.
    assertEquals(
        b.views().get(1).replaceFirst("\"line\":\\d+", ""),
        b.views().get(2).replaceFirst("\"line\":\\d+", ""));
    assertEquals(text + asked, b.text());
  }

  /** The picture that the viewer is given. */
  private static Map<String, Object> picture(Board b) {
    return map(Json.read(Duel.spectate(b.game)));
  }

  /** This card in this zone of this player, as the picture has it. */
  private static Map<String, Object> pictured(Board b, Player owner, String zone, Card c) {
    return list(picture(b), "players").stream()
        .map(SeatText::map)
        .filter(p -> str(p, "name").equals(owner.getName()))
        .flatMap(p -> list(p, zone).stream().map(SeatText::map))
        .filter(x -> num(x, "i") == SeatView.number(c))
        .findFirst()
        .orElseThrow(() -> new AssertionError("no " + c + " in " + Duel.spectate(b.game)));
  }

  private static Card onTable(Board b, String name, ZoneType zone) {
    return b.game.getCardsIn(zone).stream()
        .filter(c -> c.getName().equals(name))
        .findFirst()
        .orElseThrow(() -> new AssertionError("no " + name + " in " + zone));
  }

  /** Casts this from your hand and lets it resolve. Every question gets its first choice. */
  private static Card cast(Board b, String name) {
    for (String land : List.of("Island", "Island", "Island", "Swamp", "Swamp")) b.yours(land);
    int id = b.inHand(name).getId();
    SpellAbility sa = priority(b, "cast " + name).get(0);
    run(
        b,
        p -> {
          p.playChosenSpellAbility(sa);
          b.game.getStack().resolveStack();
        },
        "#0",
        "#0",
        "#0");
    b.seat.in.clear();
    // By its id: a copy may have taken another name.
    return b.game.getCardsIn(ZoneType.Battlefield).stream()
        .filter(c -> c.getId() == id)
        .findFirst()
        .orElseThrow(() -> new AssertionError("no " + name + " on the battlefield"));
  }

  @Test
  void anAuraSaysWhatItIsOn() {
    Board b = new Board();
    Card bears = b.theirs("Grizzly Bears"), land = b.theirs("Mountain");
    Card armor = b.yours("Ethereal Armor"), sword = b.yours("Short Sword");
    Card spread = b.yours("Wild Growth"), curse = b.yours("Curse of Opulence");
    armor.attachToEntity(bears, null);
    spread.attachToEntity(land, null);
    curse.attachToEntity(b.them, null);
    b.game.getAction().checkStaticAbilities();
    assertEquals(bears.getId(), num(pictured(b, b.you, "bf", armor), "on"));
    assertEquals(land.getId(), num(pictured(b, b.you, "bf", spread), "on"));
    assertFalse(pictured(b, b.you, "bf", sword).containsKey("on"));
    assertFalse(pictured(b, b.you, "bf", curse).containsKey("on"));
    assertFalse(pictured(b, b.them, "bf", bears).containsKey("on"));
    priority(b, "pass");
    assertEquals(bears.getId(), num(card(b, "you", "battlefield", armor), "attachedTo"));
    assertFalse(card(b, "you", "battlefield", sword).containsKey("attachedTo"));
    assertEquals(
        SeatView.shown(armor, b.you, false).attachedTo(),
        SeatView.shown(armor, b.them, false).attachedTo());

    // neither on what is not on the battlefield, nor from there
    Card gone = b.yourGraveyard("Hill Giant"), away = b.yourExile("Gray Ogre");
    sword.setEntityAttachedTo(gone);
    away.setEntityAttachedTo(bears);
    assertFalse(pictured(b, b.you, "bf", sword).containsKey("on"));
    assertFalse(pictured(b, b.you, "ex", away).containsKey("on"));
  }

  @Test
  void aCopySaysWhatItIsNow() {
    Board b = new Board();
    Card emeritus = b.yourGraveyard("Emeritus of Ideation");
    Card spider = cast(b, "Superior Spider-Man");
    var now = map(pictured(b, b.you, "bf", spider).get("now"));
    assertEquals("Emeritus of Ideation", str(now, "as"));
    assertEquals("Creature - Human Wizard Spider Hero", str(now, "type"));
    assertEquals(emeritus.getOracleText(), str(now, "text"));
    assertTrue(str(now, "text").startsWith("Flying, ward {2}"), str(now, "text"));
    priority(b, "pass");
    assertEquals(now, card(b, "you", "battlefield", spider).get("now"));
    assertEquals(
        SeatView.now(spider, b.you), SeatView.now(spider, b.them), "public to both players");

    // as printed, with a counter, and with a keyword from an Aura
    b = new Board();
    Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
    Card armored = b.yours("Gray Ogre");
    b.yours("Ethereal Armor").attachToEntity(armored, null);
    giant.setCounters(CounterEnumType.P1P1, 2);
    b.game.getAction().checkStaticAbilities();
    assertTrue(armored.hasKeyword("First Strike"));
    for (Card c : List.of(bears, giant, armored)) {
      assertFalse(pictured(b, b.you, "bf", c).containsKey("now"), c.getName());
      assertNull(SeatView.now(c, b.you), c.getName());
    }

    // a copy that reads as the card printed under its name, also with a type that another card
    // gives
    b = new Board();
    b.theirs("Grizzly Bears");
    Card clone = cast(b, "Clone");
    assertTrue(clone.isCloned());
    assertEquals("Grizzly Bears", clone.getName());
    Card destiny = b.yours("Angelic Destiny");
    destiny.attachToEntity(clone, null);
    b.game.getAction().checkStaticAbilities();
    assertTrue(clone.getType().hasCreatureType("Angel"));
    assertNull(SeatView.now(clone, b.you));
    assertFalse(pictured(b, b.you, "bf", clone).containsKey("now"));

    // a Room reads otherwise than what is printed, and has copied nothing
    b = new Board();
    Card room = b.yours("Bottomless Pool");
    room.unlockRoom(b.you, CardStateName.LeftSplit);
    assertNull(SeatView.now(room, b.you), room.getName());
    room.unlockRoom(b.you, CardStateName.RightSplit);
    assertEquals("Bottomless Pool // Locker Room", room.getName());
    assertNull(SeatView.now(room, b.you));

    // no text either way, and only the type tells that it is now an artifact too
    b = new Board();
    b.theirs("Grizzly Bears");
    Card metamorph = cast(b, "Phyrexian Metamorph");
    var is = map(pictured(b, b.you, "bf", metamorph).get("now"));
    assertEquals("Artifact Creature - Bear", str(is, "type"));
    assertEquals("", str(is, "text"));

    // the type as printed, and another text
    b = new Board();
    b.theirs("Thieves' Guild Enforcer");
    Card rogue = cast(b, "Sakashima the Impostor");
    assertEquals("Legendary Creature - Human Rogue", String.valueOf(rogue.getType()));
    assertEquals("Thieves' Guild Enforcer", SeatView.now(rogue, b.you).as());

    // one that copied a card of its own name says nothing of it: here the Impostor that is a Rogue
    Card enforcer = onTable(b, "Thieves' Guild Enforcer", ZoneType.Battlefield);
    b.game.getAction().moveToGraveyard(enforcer, null);
    Card twin = cast(b, "Sakashima the Impostor");
    assertTrue(twin.isCloned());
    assertEquals(rogue.getOracleText(), SeatView.now(twin, b.you).text());
    assertEquals("", SeatView.now(twin, b.you).as());

    // Forge throws while it is asked
    Card broken =
        new Card(9999, b.game) {
          @Override
          public Zone getZone() {
            throw new IllegalStateException("as Forge might");
          }
        };
    assertNull(SeatView.now(broken, b.you));
  }

  @Test
  void aPreparedSpellHasItsOwnText() {
    // one that copied nothing
    Board b = new Board();
    cast(b, "Emeritus of Ideation");
    Card spell = onTable(b, "Ancestral Recall", ZoneType.Exile);
    var now = map(pictured(b, b.you, "ex", spell).get("now"));
    assertEquals("Instant", str(now, "type"));
    assertEquals("Target player draws three cards.", str(now, "text"));
    assertEquals("", str(now, "as"));
    priority(b, "pass");
    assertEquals("Instant", str(map(card(b, "you", "exile", spell).get("now")), "type"));

    // one that copied another: it lies under the creature's name
    b = new Board();
    b.yourGraveyard("Emeritus of Ideation");
    Card spider = cast(b, "Superior Spider-Man");
    Card under = onTable(b, "Superior Spider-Man", ZoneType.Exile);
    now = map(pictured(b, b.you, "ex", under).get("now"));
    assertEquals("Instant", str(now, "type"));
    assertEquals("Target player draws three cards.", str(now, "text"));
    // what is printed under the name stays the creature's, though the spell comes first in the
    // picture
    var printed = map(map(picture(b).get("cards")).get("Superior Spider-Man"));
    assertEquals("Legendary Creature - Spider Human Hero", str(printed, "type"));
    assertTrue(str(printed, "text").startsWith("Mind Swap"), str(printed, "text"));
    assertEquals("UB", str(printed, "col"));
  }

  @Test
  void faceDownTellsNothing() {
    // a copy that is turned face down
    Board b = new Board();
    b.yourGraveyard("Emeritus of Ideation");
    Card spider = cast(b, "Superior Spider-Man");
    b.faceDown(spider);
    assertNull(SeatView.now(spider, b.you));
    assertNull(SeatView.now(spider, b.them));
    assertNull(SeatView.now(spider, null));
    assertNull(SeatView.shown(spider, b.you, false).now());
    assertFalse(pictured(b, b.you, "bf", spider).containsKey("now"));
    priority(b, "pass");
    assertFalse(card(b, "you", "battlefield", spider).containsKey("now"));

    // face down, but with a name and a creature type that Psychic Paper gives it
    b = new Board();
    b.yourGraveyard("Emeritus of Ideation");
    spider = cast(b, "Superior Spider-Man");
    b.faceDown(spider);
    Card paper = b.theirs("Psychic Paper");
    paper.attachToEntity(spider, null);
    paper.addNamedCard("Grizzly Bears");
    paper.setChosenType("Bear");
    b.game.getAction().checkStaticAbilities();
    assertEquals("Grizzly Bears", spider.getName());
    assertTrue(spider.isFaceDown() && spider.isCloned());
    assertNull(SeatView.now(spider, b.you));
    assertNull(SeatView.now(spider, b.them));
    assertFalse(pictured(b, b.you, "bf", spider).containsKey("now"));

    // theirs, face down in exile
    b = new Board();
    Card hidden = b.faceDown(b.theirExile("Serra Angel"));
    var seen = pictured(b, b.them, "ex", hidden);
    assertEquals("", str(seen, "n"));
    assertFalse(seen.containsKey("now"));
    assertFalse(Duel.spectate(b.game).contains("Serra Angel"));
    priority(b, "pass");
    assertJson("[{'faceDown':true}]", side(b, "them").get("exile"));
    assertFalse(b.views().get(0).contains("Serra Angel"));

    // a prepared spell that lies face down
    b = new Board();
    cast(b, "Emeritus of Ideation");
    Card spell = b.faceDown(onTable(b, "Ancestral Recall", ZoneType.Exile));
    assertNull(SeatView.now(spell, b.you));

    // what was face down when it was copied gives no name, also once it is turned up
    b = new Board();
    Card angel = b.faceDown(b.theirs("Serra Angel"));
    Card copy = cast(b, "Sakashima the Impostor");
    assertTrue(copy.isCloned());
    assertFalse(Duel.spectate(b.game).contains("Serra Angel"));
    assertEquals("", SeatView.now(copy, b.you).as());
    angel.forceTurnFaceUp();
    assertEquals("Serra Angel", angel.getName());
    assertEquals("", SeatView.now(copy, b.you).as());
    assertFalse(map(pictured(b, b.you, "bf", copy).get("now")).containsValue("Serra Angel"));
    // nor for a creature that has no text, where only its cost tells the two apart
    b = new Board();
    Card bear = b.faceDown(b.theirs("Grizzly Bears"));
    copy = cast(b, "Sakashima the Impostor");
    bear.forceTurnFaceUp();
    assertEquals("Grizzly Bears", bear.getName());
    assertEquals("", SeatView.now(copy, b.you).as());
    // and one that lay face up gives it
    b = new Board();
    b.theirs("Serra Angel");
    copy = cast(b, "Sakashima the Impostor");
    assertEquals("Serra Angel", SeatView.now(copy, b.you).as());
  }

  /** The card in hand is cast by the line that the seat is offered for this cost. */
  private static void castFor(Board b, Card card, String cost, String... answers) {
    priority(b, "pass");
    String id =
        choices(b).stream()
            .filter(c -> str(c, "kind").equals("cast") && str(c, "cost").equals(cost))
            .filter(c -> num(map(c.get("card")), "id") == SeatView.number(card))
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow(
                () -> new AssertionError("no " + card + " for " + cost + " in " + view(b)));
    SpellAbility sa = priority(b, id).get(0);
    run(b, p -> p.playChosenSpellAbility(sa), answers);
  }

  /** The symbols of the mana that was spent on the spell on the stack, in alphabetical order. */
  private static String spent(Board b) {
    return b.game.getStack().peekAbility().getPayingMana().stream()
        .map(m -> MagicColor.toShortString(m.getColor()))
        .sorted()
        .collect(Collectors.joining());
  }

  /** Resolves all there is, with the triggers that come of it. */
  private static void resolveAll(Board b, String... answers) {
    b.ask(
        p -> {
          while (!b.game.getStack().isEmpty()) {
            b.game.getStack().resolveStack();
            b.stackTriggers();
          }
          return null;
        },
        answers);
  }

  private static final String EVOKE = "{U/B}{U/B}", FULL = "{4}{U/B}{U/B}";

  /** A board with these lands of yours, Deceit in your hand, and a card in theirs. */
  private static Card deceit(Board b, String... lands) {
    for (String land : lands) b.yours(land);
    b.theirs("Grizzly Bears");
    b.theirHand("Shock");
    return b.inHand("Deceit");
  }

  private static boolean tappedLands(Board b) {
    return b.you.getCardsIn(ZoneType.Battlefield).stream().anyMatch(Card::isTapped);
  }

  @Test
  void evokeTurnsOnItsEffect() {
    Board b = new Board();
    Card card = deceit(b, "Swamp", "Watery Grave");
    castFor(b, card, EVOKE);
    assertEquals("BB", spent(b));
    assertFalse(b.text().contains("PAY for"), b.text());
    resolveAll(b);
    assertTrue(b.them.getCardsIn(ZoneType.Hand).isEmpty(), b.text());

    b = new Board();
    card = deceit(b, "Island", "Watery Grave");
    castFor(b, card, EVOKE);
    assertEquals("UU", spent(b));
    assertFalse(b.text().contains("PAY for"), b.text());
    resolveAll(b, "#0", "#0", "#0");
    assertTrue(b.them.getCardsIn(ZoneType.Battlefield).isEmpty(), b.text());
    assertEquals(2, b.them.getCardsIn(ZoneType.Hand).size());
  }

  @Test
  void whichEffectToPayFor() throws Exception {
    String black =
        "{B}{B}: When this creature enters, if {B}{B} was spent to cast it, target opponent"
            + " reveals their hand. You choose a nonland card from it. That player discards that"
            + " card.";
    String blue =
        "{U}{U}: When this creature enters, if {U}{U} was spent to cast it, return up to one other"
            + " target nonland permanent to its owner's hand.";
    for (int pick = 0; pick < 2; pick++) {
      Board b = new Board();
      Card card = deceit(b, "Watery Grave", "Watery Grave");
      castFor(b, card, EVOKE, "#" + pick);
      assertTrue(
          b.text()
              .contains(
                  "? PAY for Deceit: which effect?  [choose 1]\n    #0 "
                      + black
                      + "\n    #1 "
                      + blue
                      + "\n"),
          b.text());
      Map<String, Object> asked =
          b.views().stream()
              .map(v -> map(map(Json.read(v)).get("question")))
              .filter(q -> str(q, "title").startsWith("PAY"))
              .findFirst()
              .orElseThrow();
      assertEquals("choose", str(asked, "kind"));
      assertEquals(1, num(asked, "min"));
      assertEquals(1, num(asked, "max"));
      assertEquals(
          List.of("text", "text"),
          list(asked, "choices").stream().map(c -> str(map(c), "kind")).toList());
      assertEquals(pick == 0 ? "BB" : "UU", spent(b));
      resolveAll(b, "#0", "#0", "#0");
      assertEquals(pick == 0 ? 0 : 2, b.them.getCardsIn(ZoneType.Hand).size(), b.text());
    }

    // a person may say no, and the question of what to do comes again
    Board b = new Board(true);
    Card card = deceit(b, "Watery Grave", "Watery Grave");
    castFor(b, card, EVOKE, "none");
    assertTrue(card.isInZone(ZoneType.Hand));
    assertTrue(b.game.getStack().isEmpty());
    assertFalse(tappedLands(b));
    priority(b, "pass");
    assertEquals("priority", str(question(b), "kind"));
    assertTrue(kinds(b).contains("cast"), kinds(b).toString());
  }

  @Test
  void bothEffectsWhenPossible() {
    // Left to itself, Forge pays the other mana from the lands that could have paid for an effect
    String[][] boards = {
      {"Island", "Island", "Swamp", "Swamp", "Forest", "Forest", "Forest", "Forest"},
      {"Watery Grave", "Watery Grave", "Watery Grave", "Watery Grave", "Forest", "Forest", "Forest"}
    };
    for (String[] lands : boards) {
      Board b = new Board();
      Card card = deceit(b, lands);
      castFor(b, card, FULL);
      assertFalse(b.text().contains("PAY for"), b.text());
      assertEquals("BBGGUU", spent(b));
      resolveAll(b, "#0", "#0", "#0");
      // one card discarded, and their permanent back in their hand
      assertEquals(1, b.them.getCardsIn(ZoneType.Graveyard).size(), b.text());
      assertEquals(1, b.them.getCardsIn(ZoneType.Hand).size(), b.text());
      assertTrue(b.them.getCardsIn(ZoneType.Battlefield).isEmpty(), b.text());
    }
  }

  @Test
  void evokeWithoutAnEffect() {
    for (boolean person : List.of(false, true)) {
      Board b = new Board(person);
      Card card = deceit(b, "Island", "Swamp");
      priority(b, "pass");
      Map<String, Object> cast =
          choices(b).stream().filter(c -> str(c, "kind").equals("cast")).findFirst().orElseThrow();
      assertEquals(person ? "Evoke, idle" : "", str(cast, "text"));
      castFor(b, card, EVOKE);
      assertFalse(b.text().contains("PAY for"), b.text());
      assertEquals("BU", spent(b));
      resolveAll(b);
      assertEquals(1, b.them.getCardsIn(ZoneType.Hand).size());
      assertTrue(
          card.getGame().getCardsIn(ZoneType.Battlefield).stream()
              .noneMatch(c -> c.getName().equals("Deceit")));
    }
    // with a way to turn an effect on, nothing is said
    Board b = new Board(true);
    deceit(b, "Swamp", "Watery Grave");
    priority(b, "pass");
    assertTrue(
        choices(b).stream().anyMatch(c -> str(c, "text").equals("Evoke")), view(b).toString());
  }

  @Test
  void everyCardThatCountsColors() {
    Map<String, String> cards = new LinkedHashMap<>();
    cards.put("Catharsis", "R2 W2");
    cards.put("Cauldron's Gift", "B3");
    cards.put("Deceit", "B2 U2");
    cards.put("Desecrate Reality", "C3");
    cards.put("Drowner of Truth", "C1");
    cards.put("Emptiness", "B2 W2");
    cards.put("Foreboding Fruit", "B3");
    cards.put("Once and Future", "G3");
    cards.put("Outmuscle", "G3");
    cards.put("Rally for the Throne", "W3");
    cards.put("Searing Barrage", "R3");
    cards.put("Silverflame Ritual", "W3");
    cards.put("Slaying Fire", "R3");
    cards.put("Sundering Stroke", "R7");
    cards.put("Turn into a Pumpkin", "U3");
    cards.put("Unexplained Vision", "U3");
    cards.put("Vibrance", "G2 R2");
    cards.put("Wistfulness", "G2 U2");
    cards.put("Wumpus Aberration", "C1");
    assertEquals(19, cards.size());
    cards.forEach(
        (name, expected) -> {
          Board b = new Board();
          for (String land : List.of("Plains", "Island", "Swamp", "Mountain", "Forest", "Wastes"))
            for (int i = 0; i < 8; i++) b.yours(land);
          Card card = b.inHand(name);
          SpellAbility sa = card.getFirstSpellAbility();
          sa.setActivatingPlayer(b.you);
          assertEquals(
              expected,
              ClaudeController.conditions(sa).stream()
                  .map(c -> c.symbol() + c.n())
                  .sorted()
                  .collect(Collectors.joining(" ")),
              name);
          List<SpellAbility> all =
              new ArrayList<>(GameActionUtil.getAlternativeCosts(sa, b.you, false));
          all.add(0, sa);
          for (SpellAbility one : all) {
            one.setActivatingPlayer(b.you);
            ManaCost printed = one.getPayCosts().getCostMana().getManaCostFor(one);
            SpellAbility paid = b.ask(p -> p.colored(one), "#0");
            ManaCost cost = paid.getPayCosts().getCostMana().getManaCostFor(paid);
            assertEquals(printed.getCMC(), cost.getCMC(), name + " " + cost);
            // every condition that the cost has room for, else one of them
            var conditions = ClaudeController.conditions(sa);
            var written = conditions.stream().filter(c -> count(cost, c.symbol()) >= c.n()).count();
            boolean room = conditions.stream().mapToInt(c -> c.n()).sum() <= printed.getCMC();
            assertEquals(room ? conditions.size() : 1, written, name + " " + cost);
          }
        });
    // a card without a condition is paid as before
    Board b = new Board();
    b.yours("Mountain");
    SpellAbility shock = b.inHand("Shock").getFirstSpellAbility();
    shock.setActivatingPlayer(b.you);
    assertSame(shock, b.ask(p -> p.colored(shock)));

    // a reduction still counts in full: seven red cannot be written into what a ruby leaves
    for (boolean medallion : List.of(false, true)) {
      b = new Board();
      for (int i = 0; i < 8; i++) b.yours("Mountain");
      if (medallion) b.yours("Ruby Medallion");
      SpellAbility stroke = b.inHand("Sundering Stroke").getFirstSpellAbility();
      stroke.setActivatingPlayer(b.you);
      assertEquals(medallion, stroke == b.ask(p -> p.colored(stroke)));
    }
    b = new Board();
    for (int i = 0; i < 4; i++) b.yours("Island");
    b.yours("Sapphire Medallion");
    Card vision = b.inHand("Unexplained Vision");
    castFor(b, vision, "{4}{U}");
    assertEquals("UUUU", spent(b));
  }

  private static long count(ManaCost cost, String symbol) {
    return cost.toString().split("\\{" + symbol + "\\}", -1).length - 1;
  }

  /** The ids of the choices of the question of X, and what it takes, for a person. */
  private static List<String> numbersOfX(Board b) {
    Map<String, Object> asked =
        b.views().stream()
            .map(v -> map(map(Json.read(v)).get("question")))
            .filter(q -> str(q, "title").startsWith("X for "))
            .reduce((x, y) -> y)
            .orElseThrow();
    assertEquals(b.seat.person ? 0 : 1, num(asked, "min"));
    return list(asked, "choices").stream().map(c -> str(map(c), "label")).toList();
  }

  private static List<String> upTo(int n) {
    return IntStream.rangeClosed(0, n).mapToObj(String::valueOf).toList();
  }

  @Test
  void xThatCanBePaid() {
    for (int top : List.of(0, 2, 12)) {
      Board b = new Board(true);
      for (int i = 0; i <= top; i++) b.yours("Mountain");
      Card fire = b.inHand("Banefire");
      castFor(b, fire, "{X}{R}", String.valueOf(top), "Them");
      assertEquals(upTo(top), numbersOfX(b));
      assertEquals(top + 1, spent(b).length());
    }
    // a Treasure and floating mana count too
    Board b = new Board(true);
    b.yours("Mountain");
    Card floating = b.yours("Mountain");
    Card treasure =
        TokenInfo.getProtoType("c_a_treasure_sac", ability(floating, "DB$ Pump"), b.you, false);
    b.you.getZone(ZoneType.Battlefield).add(treasure);
    b.yours("Mountain");
    tapForMana(b, floating);
    Card fire = b.inHand("Banefire");
    castFor(b, fire, "{X}{R}", "3", "Them");
    assertEquals(upTo(3), numbersOfX(b));
    assertEquals(4, spent(b).length());

    // none casts nothing
    b = new Board(true);
    b.yours("Mountain");
    b.yours("Mountain");
    fire = b.inHand("Banefire");
    castFor(b, fire, "{X}{R}", "none");
    assertTrue(fire.isInZone(ZoneType.Hand));
    assertTrue(b.game.getStack().isEmpty());
    assertFalse(tappedLands(b));

    // where the number is not what is paid, there is no highest one to find
    for (String name : List.of("Voodoo Doll", "Stir the Grave")) {
      Board one = new Board(true);
      for (int i = 0; i < 3; i++) one.yours("Swamp");
      one.yourGraveyard("Grizzly Bears");
      boolean spell = name.startsWith("Stir");
      Card card = spell ? one.inHand(name) : one.yours(name);
      priority(one, "pass");
      String id =
          choices(one).stream()
              .filter(c -> !str(c, "kind").equals("tap") && c.get("card") != null)
              .filter(c -> num(map(c.get("card")), "id") == SeatView.number(card))
              .map(c -> str(c, "id"))
              .findFirst()
              .orElseThrow(() -> new AssertionError(view(one).toString()));
      SpellAbility sa = priority(one, id).get(0);
      run(one, p -> p.playChosenSpellAbility(sa), "none");
      assertEquals(upTo(10), numbersOfX(one), name);
    }

    // a model is asked as before
    b = new Board();
    b.yours("Mountain");
    fire = b.inHand("Banefire");
    castFor(b, fire, "{X}{R}", "0", "Them");
    assertEquals(upTo(10), numbersOfX(b));
  }

  @Test
  void aReductionOfColorsIsNeverPaidShort() {
    for (String cost : List.of(EVOKE, FULL)) {
      Board b = new Board();
      Card card = deceit(b, "Watery Grave", "Watery Grave", "Forest", "Forest", "Forest", "Forest");
      Card morophon = b.yours("Morophon, the Boundless");
      morophon.setChosenType("Elemental");
      b.game.getAction().checkStateEffects(true);
      // {U/B}{U/B} is taken off, so there is nothing to choose and no color to promise
      castFor(b, card, cost);
      assertFalse(b.text().contains("PAY for"), b.text());
      assertEquals(cost.equals(EVOKE) ? 0 : 4, spent(b).length(), b.text());
      assertEquals(1, b.game.getStack().size(), b.text());
    }
  }

  @Test
  void aRefusedSpellKeepsItsName() {
    Board b = new Board(true);
    for (int i = 0; i < 3; i++) b.yours("Mountain");
    Card bear = b.theirs("Grizzly Bears");
    Card ball = b.inHand("Fireball");
    priority(b, "pass");
    SpellAbility sa = priority(b, "cast Fireball").get(0);
    // X is 2, and the second target costs one more than is left
    run(b, p -> p.playChosenSpellAbility(sa), "#2", "#1;#2");
    assertEquals(
        List.of(ball.getId()), b.you.getCardsIn(ZoneType.Hand).stream().map(Card::getId).toList());
    assertFalse(tappedLands(b));
    priority(b, "pass");
    assertTrue(
        view(b).toString().contains("engine could not play Fireball (" + ball.getId() + ")"),
        view(b) + b.text());
    assertTrue(kinds(b).contains("cast"), b.text());
    assertEquals(0, bear.getDamage());
  }

  @Test
  void payingGoesOnAfterAnError() {
    for (boolean person : List.of(false, true)) {
      Board b = new Board(person);
      Card card = deceit(b, "Watery Grave", "Watery Grave");
      // a number that is too large to be read
      card.setSVar("Broken", "Count$Adamant_99999999999.Blue.1.0");
      castFor(b, card, EVOKE);
      assertFalse(b.text().contains("PAY for"), b.text());
      assertEquals(2, spent(b).length());
      assertEquals(1, b.game.getStack().size());
    }
  }

  /**
   * Their face-down creature wears your Aura, attacks and can be blocked, beside one of yours. The
   * cards that are made and thrown away first stand for another deck list: they give the face-down
   * cards other numbers in Forge.
   */
  private static Board besideAFaceDownCard(String hidden, int thrownAway) {
    Board b = new Board(true);
    b.yours("Mountain");
    b.yours("Grizzly Bears");
    b.yours("Cryptolith Rite");
    Card aura = b.yours("Pacifism"), shock = b.inHand("Shock");
    Card giant = b.theirs("Hill Giant");
    b.theirLife(2);
    for (int i = 0; i < thrownAway; i++) b.nowhere(b.them, "Island");
    b.faceDown(b.yours("Gray Ogre"));
    Card down = b.faceDown(b.theirs(hidden));
    aura.attachToEntity(down, null);
    priority(b, "pass");
    SpellAbility sa = priority(b, id(b, "cast", shock)).get(0);
    run(b, p -> p.askTargets(sa), "#0");
    attack(b, b.attacking(), "facts", "none");
    block(b, b.theyAttack(down, giant), "none");
    assertEquals(5, b.views().size());
    return b;
  }

  @Test
  void aFaceDownCardsNumberSaysNothing() {
    Board one = besideAFaceDownCard("Grizzly Bears", 0);
    Board other = besideAFaceDownCard("Serra Angel", 3);
    assertEquals(one.text(), other.text());
    assertEquals(one.views(), other.views());
    // Yours was turned down first and theirs second.
    String all = one.text() + one.views();
    for (String part :
        List.of(
            "[theirs] id1000002",
            "tap  for G id1000001",
            "LETHAL id2 id1000001",
            "\"attacker\":1000002",
            "\"attachedTo\":1000002",
            "\"lethal\":[2,1000001]")) assertTrue(all.contains(part), part + "\n" + all);
  }

  private static Card faceDownOnTheBattlefield(Board b) {
    return b.game.getCardsIn(ZoneType.Battlefield).stream()
        .filter(Card::isFaceDown)
        .findFirst()
        .orElseThrow();
  }

  private static int onBattlefield(Board b, String side) {
    return num(cards(side(b, side), "battlefield").get(3), "id");
  }

  @Test
  void theNumberChangesWhenItIsTurned() {
    Board b = new Board();
    for (int i = 0; i < 3; i++) b.yours("Mountain");
    Card horn = b.inHand("Battering Craghorn");
    priority(b, "pass");
    int ordinary = horn.getId();
    SpellAbility cast = priority(b, id(b, "cast", horn)).get(0);
    run(b, p -> p.playChosenSpellAbility(cast));
    // A pilot is not asked while its own spell is on top, so the view is made here.
    b.pilot.show(() -> new SeatView.Question("priority", "", 1, 1, List.of()));
    assertEquals(1000003, num(map(list(view(b), "stack").get(0)), "card"), view(b).toString());
    Card spell = b.game.getStack().peekAbility().getHostCard();
    assertEquals(1000003, SeatView.shown(spell, b.them, false).id());

    b.game.getStack().resolveStack();
    Card down = faceDownOnTheBattlefield(b);
    priority(b, "pass");
    assertEquals(1000003, onBattlefield(b, "you"), view(b).toString());
    assertEquals(1000003, SeatView.shown(down, b.them, false).id());
    assertTrue(b.text().contains("[mine,sick] id1000003"), b.text());
    // Forge's log has the same hidden number.
    b.theyCast("Shock", down);
    String log = b.game.getGameLog().getLogEntries(null).toString();
    assertTrue(log.contains("(H3)"), log);

    assertTrue(down.turnFaceUp(null));
    b.pilot.show(() -> new SeatView.Question("priority", "", 1, 1, List.of()));
    assertEquals(ordinary, onBattlefield(b, "you"), view(b).toString());
  }

  private static int firstOfTheirs(Board b) {
    priority(b, "pass");
    return num(cards(side(b, "them"), "battlefield").get(0), "id");
  }

  @Test
  void aNewNumberEachTime() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    Card angel = b.theirs("Serra Angel");
    assertEquals(angel.getId(), firstOfTheirs(b));
    b.faceDown(angel);
    assertEquals(1000001, firstOfTheirs(b));
    assertTrue(angel.turnFaceUp(null));
    assertEquals(angel.getId(), firstOfTheirs(b));
    b.faceDown(angel);
    assertEquals(1000002, firstOfTheirs(b));
  }

  @Test
  void theOrdinaryNumberIsUnknown() throws Exception {
    Board b = new Board();
    b.yours("Cryptolith Rite");
    Card down = b.faceDown(b.yours("Serra Angel"));
    for (String number : List.of("999", String.valueOf(down.getId()))) {
      String reply = "!! no option matches 'tap id" + number + " for G'";
      b.talk(p -> p.chooseSpellAbilityToPlay(), "tap id" + number + " for G", "pass");
      assertTrue(b.text().contains(reply), reply + "\n" + b.text());
      assertFalse(down.isTapped(), b.text());
    }
    SpellAbility tap = b.ask(p -> p.chooseSpellAbilityToPlay(), "tap id1000001 for G").get(0);
    assertEquals(down, tap.getHostCard(), b.text());
    b.pilot.playChosenSpellAbility(tap);
    assertTrue(down.isTapped(), b.text());
  }

  @Test
  void oneWayToNumberACard() throws IOException {
    // Each of these only compares cards inside the table, or is the one way to show a number. A
    // new line with getId() that shows nothing is added here. One that shows a number calls
    // SeatView.number instead.
    Map<String, List<String>> allowed =
        Map.of(
            "ClaudeController",
            List.of(
                ".map(Card::getId)",
                "if (!creatures.contains(c.getId())) return true;",
                "if (was.getId() == c.getId()",
                "|| !optHosts.contains(sa.getHostCard().getId())) continue;",
                "sa.getHostCard().getId(),",
                "r.add(sa.getMayPlay() == null ? \"\" : sa.getMayPlay().getId());",
                "optHosts.add(sa.getHostCard().getId());"),
            "SeatView",
            List.of(
                "return c.isFaceDown() ? FACE_DOWN + c.getHiddenId() : c.getId();",
                "c.isFaceDown() ? FACE_DOWN + c.getHiddenId() : c.getId(),"),
            "Duel",
            List.of());
    for (var one : allowed.entrySet()) {
      Path file = Path.of("src/main/java/com/dnabusleyllc/magictable/" + one.getKey() + ".java");
      List<String> found =
          Files.readAllLines(file).stream()
              .filter(l -> l.matches(".*\\bget(Hidden)?Id\\b.*"))
              .map(String::strip)
              .toList();
      assertEquals(one.getValue(), found, one.getKey());
    }
  }

  /**
   * Their face-down creature is the target of an Act of Treason on the stack. Three cards are made
   * and thrown away, before it or after it, so that only its number in Forge differs.
   */
  private static Board atTheTreason(String hidden, int before) {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    for (int i = 0; i < before; i++) b.nowhere(b.them, "Island");
    Card down = b.faceDown(b.theirs(hidden));
    for (int i = before; i < 3; i++) b.nowhere(b.them, "Island");
    b.theyCast("Act of Treason", down);
    priority(b, "ok");
    return b;
  }

  @Test
  void forgesStackTextHidesTheNumber() {
    Board one = atTheTreason("Grizzly Bears", 0), other = atTheTreason("Serra Angel", 3);
    assertEquals(one.text(), other.text());
    assertEquals(one.views(), other.views());
    String picture = Duel.spectate(one.game);
    assertEquals(picture, Duel.spectate(other.game));
    for (String told : List.of(one.text(), one.views().get(0), picture))
      assertTrue(told.contains("control of Face-down creature (H1)"), told);
    // The resolved spell stays in the log that the page shows.
    for (Board b : List.of(one, other)) b.game.getStack().resolveStack();
    assertEquals(Duel.spectate(one.game), Duel.spectate(other.game));
  }

  @Test
  void stackTextStaysAsItWasMade() {
    // Made while the card was face down, also when it is turned up.
    Board b = atTheTreason("Serra Angel", 0);
    assertTrue(faceDownOnTheBattlefield(b).turnFaceUp(null));
    assertTrue(stackText(b).contains("control of Face-down creature (H1) until"), stackText(b));

    // Made while it was face up, also when it is turned down.
    b = new Board();
    Card angel = b.theirs("Serra Angel");
    b.theyCast("Act of Treason", angel);
    b.faceDown(angel);
    String made = "control of Serra Angel (" + angel.getId() + ") until";
    assertTrue(stackText(b).contains(made), stackText(b));
  }

  /** The text of the top of the stack, in a view made now. */
  private static String stackText(Board b) {
    b.pilot.show(() -> new SeatView.Question("priority", "", 1, 1, List.of()));
    return str(map(list(view(b), "stack").get(0)), "text");
  }

  /**
   * Their face-down Serra Angel is the target of an Act of Treason. They answer by returning it to
   * their hand, and then put it, or the other card of their hand, face down again.
   */
  private static Board afterTheReturn(boolean theSameCard, boolean exiled) {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    Card down = b.faceDown(b.theirs("Serra Angel"));
    Card other = b.theirHand("Grizzly Bears");
    b.theyCast("Act of Treason", down);
    b.theyCast("Unsummon", down);
    b.game.getStack().resolveStack();
    Card back =
        b.game.getCardsIn(ZoneType.Hand).stream()
            .filter(c -> c.getName().equals("Serra Angel"))
            .findFirst()
            .orElseThrow(() -> new AssertionError("not returned\n" + b.text()));
    Card again = theSameCard ? back : other;
    if (exiled) b.game.getAction().exile(again, null, AbilityKey.newMap()).turnFaceDown(true);
    else {
      SpellAbility sa = ability(b.game.getCardsIn(ZoneType.Battlefield).get(0), "DB$ Manifest");
      again.manifest(b.them, sa, AbilityKey.newMap());
    }
    priority(b, "ok");
    return b;
  }

  /** The picture as the person in the first seat gets it: without the other hand and its cards. */
  private static Map<String, Object> withoutTheirHand(Board b) {
    Map<String, Object> picture = picture(b);
    map(list(picture, "players").get(1)).remove("hand");
    picture.remove("cards");
    return picture;
  }

  @Test
  void anOldTextSaysNothingAboutTheNextFaceDownCard() {
    for (boolean exiled : new boolean[] {false, true}) {
      Board one = afterTheReturn(true, exiled), other = afterTheReturn(false, exiled);
      assertEquals(one.text(), other.text());
      assertEquals(one.views(), other.views());
      assertEquals(withoutTheirHand(one), withoutTheirHand(other));
      String text = str(map(list(view(one), "stack").get(0)), "text");
      assertTrue(text.contains("control of Face-down creature (H1) until"), text);
    }
  }

  @Test
  void aNamedFaceDownCardHasNoOrdinaryNumberInForgesText() {
    Board b = new Board();
    b.yours("Mountain");
    b.inHand("Shock");
    Card down = b.faceDown(b.theirs("Serra Angel"));
    Card paper = b.theirs("Psychic Paper");
    paper.attachToEntity(down, null);
    paper.addNamedCard("Grizzly Bears");
    paper.setChosenType("Bear");
    b.game.getAction().checkStaticAbilities();
    assertEquals("Grizzly Bears", down.getName());
    b.theyCast("Shock", down);
    priority(b, "ok");
    String picture = Duel.spectate(b.game);
    for (String told : List.of(b.text(), b.views().get(0), picture)) {
      assertTrue(told.contains("Grizzly Bears (H1)"), told);
      assertFalse(told.contains("Grizzly Bears (" + down.getId() + ")"), told);
    }
    // A card that lies face up keeps its ordinary number.
    assertEquals("Psychic Paper (" + paper.getId() + ")", paper.toString());
  }

  @Test
  void theQuestionAboutAFaceDownAttackerHidesItsNumber() {
    Board b = new Board();
    Card host = b.yours("Grizzly Bears"), down = b.faceDown(b.yours("Serra Angel"));
    b.youAttack(down);
    SpellAbility sa =
        ability(
            host,
            "DB$ ChangeCombatants | Defined$ Valid Creature.attacking | Attacking$ True"
                + " | Optional$ True");
    b.game.getStack().add(sa);
    run(b, p -> b.game.getStack().resolveStack(), "no");
    String title = str(question(b), "title");
    assertTrue(title.contains("reselect what  (H1) is attacking"), title);
    assertFalse(b.text().contains("(" + down.getId() + ")"), b.text());
  }

  @Test
  void theQuestionAboutANamedFaceDownAttackerHidesItsNumber() {
    Board b = new Board();
    Card host = b.yours("Grizzly Bears"), down = b.faceDown(b.yours("Serra Angel"));
    // Theirs, so that attaching it asks your seat nothing.
    Card paper = b.theirs("Psychic Paper");
    paper.attachToEntity(down, null);
    paper.addNamedCard("Hill Giant");
    paper.setChosenType("Giant");
    b.game.getAction().checkStaticAbilities();
    b.youAttack(down);
    SpellAbility sa =
        ability(
            host,
            "DB$ ChangeCombatants | Defined$ Valid Creature.attacking | Attacking$ True"
                + " | Optional$ True");
    b.game.getStack().add(sa);
    run(b, p -> b.game.getStack().resolveStack(), "no");
    String title = str(question(b), "title");
    assertTrue(title.contains("reselect what Hill Giant (H1) is attacking"), title);
    assertFalse(b.text().contains("Hill Giant (" + down.getId() + ")"), b.text());
  }

  @Test
  void aNumberIsAnsweredWhole() throws Exception {
    Board b = new Board();
    Card down = b.faceDown(b.theirs("Serra Angel"));
    assertEquals(1, down.getId());
    Card source = b.yours("Mountain");
    Card up = b.nowhere(b.them, "Grizzly Bears");
    while (up.getId() < 100) up = b.nowhere(b.them, "Grizzly Bears");
    b.game.getAction().moveToPlay(up, null, AbilityKey.newMap());
    Card other = b.game.getCardsIn(ZoneType.Battlefield).get(2);
    CardCollection two = new CardCollection(List.of(down, other));
    SpellAbility sa = ability(source, "DB$ Destroy");
    Card picked =
        b.talk(
            p -> p.chooseSingleEntityForEffect(two, null, sa, "Take", false, null, Map.of()),
            "id1",
            "id100");
    assertTrue(b.text().contains("!! no option matches 'id1'"), b.text());
    assertEquals(100, picked.getId(), b.text());
  }

  @Test
  void anActivateLineNumbersAFaceDownCardToo() {
    Board b = new Board();
    Card down = b.faceDown(b.yours("Serra Angel"));
    b.yours("Viridian Longbow").attachToEntity(down, null);
    b.game.getAction().checkStaticAbilities();
    priority(b, "pass");
    assertTrue(
        choices(b).stream()
            .anyMatch(
                c -> str(c, "kind").equals("activate") && str(c, "label").endsWith(" id1000001")),
        choices(b).toString());
  }

  @Test
  void aFaceDownBlockerHasTheNumber() {
    Board b = new Board();
    Card bears = b.yours("Grizzly Bears"), down = b.faceDown(b.theirs("Serra Angel"));
    b.youAttackWith(bears).addBlocker(bears, down);
    b.pilot.show(() -> new SeatView.Question("priority", "", 1, 1, List.of()));
    assertEquals(
        List.of(1000001), list(map(list(view(b), "combat").get(0)), "blockers"), b.views().get(0));
  }

  @Test
  void aRevealedFaceDownCardWithANameHasTheNumber() {
    Board b = new Board();
    Card down = b.faceDown(b.theirs("Serra Angel"));
    Card paper = b.theirs("Psychic Paper");
    paper.attachToEntity(down, null);
    paper.addNamedCard("Grizzly Bears");
    paper.setChosenType("Bear");
    b.game.getAction().checkStaticAbilities();
    assertEquals("Grizzly Bears", down.getName());
    b.ask(
        p -> {
          p.reveal(new CardCollection(down), ZoneType.Battlefield, b.them, "", true);
          return p.chooseSpellAbilityToPlay();
        },
        "pass");
    Map<String, Object> said = map(list(view(b), "said").get(0));
    assertJson("[{'id':1000001,'name':'Grizzly Bears'}]", list(said, "cards"));
  }

  // Spec 086: the names for a question that asks a person for a card's name.

  private static SpellAbility hamlet(Board b) {
    return b.yours("Petrified Hamlet").getSpellAbilities().get(0);
  }

  /** The table's answer while a person is asked to name a land, which is then `answer`. */
  private static String askedToName(Board b, String answer) throws Exception {
    SpellAbility sa = hamlet(b);
    var named = b.start(p -> p.chooseCardName(sa, CardFacePredicates.valid("Land"), "Land", ""));
    String open = b.seat.requestView(List.of(), 10_000);
    b.seat.requestView(List.of("D" + b.seat.prompts, answer), 0);
    assertEquals(answer, named.get(10, TimeUnit.SECONDS));
    return open;
  }

  private static List<Object> names(String open, String field) {
    return list(map(map(Json.read(open)).get("names")), field);
  }

  private static void deck(Player player, String... names) {
    for (String name : names)
      player
          .getRegisteredPlayer()
          .getDeck()
          .getMain()
          .add(StaticData.instance().getCommonCards().getCard(name), 2);
  }

  @Test
  void theNamesThatCount() throws Exception {
    List<String> all =
        names(askedToName(new Board(true), "Island"), "all").stream().map(x -> (String) x).toList();
    assertTrue(all.contains("Hallowed Fountain"));
    assertTrue(all.contains("Barad-d\u00fbr"));
    assertFalse(all.contains("Shock"));
    assertEquals(all.size(), Set.copyOf(all).size());
    assertEquals(all.stream().sorted(String.CASE_INSENSITIVE_ORDER).toList(), all);
    Board b = new Board();
    SpellAbility sa = hamlet(b);
    for (int i = 0; i < all.size(); i += 50) {
      String name = all.get(i);
      // A name that is refused would be asked again, and the test would wait.
      assertEquals(
          name,
          b.ask(p -> p.chooseCardName(sa, CardFacePredicates.valid("Land"), "Land", ""), name));
    }
  }

  @Test
  void theNamesOfYourDeck() throws Exception {
    Board b = new Board(true);
    deck(b.you, "Restless Reef", "Island", "Shock", "Hallowed Fountain", "Hengegate Pathway");
    deck(b.them, "Barad-d\u00fbr");
    b.inHand("Island");
    b.yours("Hallowed Fountain");
    b.yours("Mountain");
    assertEquals(
        List.of(
            "Hallowed Fountain",
            "Hengegate Pathway",
            "Island",
            "Mistgate Pathway",
            "Restless Reef"),
        names(askedToName(b, "Island"), "mine"));
  }

  @Test
  void theNamesSayNothingHidden() throws Exception {
    Board one = new Board(true), two = new Board(true);
    for (Board b : List.of(one, two)) deck(b.you, "Island");
    one.theirHand("Hallowed Fountain");
    one.theirLibrary("Barad-d\u00fbr");
    deck(one.them, "Restless Reef", "Hallowed Fountain");
    two.theirHand("Shock");
    two.theirLibrary("Mountain");
    deck(two.them, "Mountain");
    String first = askedToName(one, "Island"), second = askedToName(two, "Island");
    assertEquals(
        first.substring(first.indexOf(",\"names\":")),
        second.substring(second.indexOf(",\"names\":")));
  }

  @Test
  void whatIsPrintedOnThem() throws Exception {
    Board b = new Board(true);
    String open = askedToName(b, "Island");
    List<Object> all = names(open, "all"), about = names(open, "about");
    assertEquals(all.size(), about.size());
    String reef = (String) about.get(all.indexOf("Restless Reef"));
    assertTrue(reef.startsWith("Land"), reef);
    assertTrue(reef.contains("\nblue black\n"), reef);
    // One line for each thing and for each ability.
    assertTrue(reef.contains("\n{T}: Add {U} or {B}.\n"), reef);
    assertFalse(reef.contains("\\n"), reef);
    assertTrue(reef.contains("4/4") && reef.contains("Shark"), reef);
    assertEquals(
        "Basic Land - Island\nblue", ((String) about.get(all.indexOf("Island"))).substring(0, 24));
    // Its colors are those of its basic land types: no mana sign is printed on it.
    String garden = (String) about.get(all.indexOf("Fetching Garden"));
    assertTrue(garden.contains("\nwhite green\n"), garden);
    // A creature on the battlefield now, and still a land in print.
    Board changed = new Board(true);
    changed.animate(changed.yours("Restless Reef"));
    String later = askedToName(changed, "Island");
    assertEquals(reef, names(later, "about").get(names(later, "all").indexOf("Restless Reef")));
  }
}
