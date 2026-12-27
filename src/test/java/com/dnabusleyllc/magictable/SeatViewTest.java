// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.game.GameLogEntryType;
import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityUtils;
import forge.game.card.Card;
import forge.game.card.CardCollection;
import forge.game.card.CounterEnumType;
import forge.game.card.token.TokenInfo;
import forge.game.combat.Combat;
import forge.game.phase.PhaseType;
import forge.game.player.DelayedReveal;
import forge.game.spellability.SpellAbility;
import forge.game.zone.ZoneType;
import forge.util.MyRandom;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Random;
import java.util.function.Consumer;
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
        .filter(c -> str(c, "kind").equals(kind) && num(map(c.get("card")), "id") == card.getId())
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
        .filter(x -> num(x, "id") == c.getId())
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
            + theirs.getId()
            + ",'zone':'Battlefield','type':'Creature','creature':true,'power':2,'toughness':2,"
            + "'faceDown':true}",
        down);
    assertJson("[{'faceDown':true}]", side(b, "them").get("exile"));

    b.ask(
        p -> p.chooseCardsForEffect(new CardCollection(gone), sa, "Take", 0, 1, true, Map.of()),
        "none");
    Map<String, Object> offered = map(choices(b).get(0).get("card"));
    assertEquals(gone.getId(), num(offered, "id"));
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
  void jsonIsOneValidLine() {
    String hard =
        "q\" b\\ n\n r\r t\t c\u0001 d\u007f e\u0085 s\u2028\u2029 é 中 😀 h\ud800 l\udc00";
    var said = new SeatView.Said(hard, "", null, List.of(), 0);
    var question = new SeatView.Question("", "", 0, 0, List.of());
    var side = new SeatView.Side("", 0, 0, 0, Map.of(), List.of(), List.of(), List.of());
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
            new LinkedHashMap<>(Map.of(hard, new SeatView.Info("", "", "", ""))));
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
            + "'land':true,'tapped':true,'chosenType':'Goblin'}",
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
    assertEquals(List.of("card", "name", "by", "text"), List.copyOf(spell.keySet()));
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
        () -> b.game.getGameLog().add(GameLogEntryType.INFORMATION, "Something happened."),
        "view",
        "facts",
        "deck",
        "card Shock",
        "mana",
        "pass");
    assertTrue(b.text().contains("  FACT "), b.text());
    assertEquals(3, b.views().size());
    assertNull(said(b, 1));
    assertJson("[{'kind':'log','text':'Information: Something happened.'}]", said(b, 2));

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
    assertJson("[{'id':" + down.getHiddenId() + "}]", list(said, "cards"));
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
}
