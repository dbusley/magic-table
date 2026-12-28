// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.card.GamePieceType;
import forge.game.GameType;
import forge.game.card.Card;
import forge.game.spellability.SpellAbility;
import forge.game.staticability.StaticAbility;
import forge.game.trigger.Trigger;
import forge.game.trigger.WrappedAbility;
import forge.game.zone.ZoneType;
import java.util.*;
import java.util.function.Consumer;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;

/** What a person is asked and a pilot is not. */
@Timeout(20)
class PersonTest {
  /** Five Mountains and a kicker to pay, and two creatures with something to say about a third. */
  private static void kickerAndTwoTriggers(Board b) {
    for (int i = 0; i < 5; i++) b.yours("Mountain");
    b.yours("Soul Warden");
    b.yours("Impact Tremors");
    b.inHand("Burst Lightning");
  }

  private static SpellAbility fromAnEffect(Board b, String name) {
    SpellAbility sa = b.yourExile(name).getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    return sa.copyWithNoManaCost();
  }

  @Test
  void othersAreAskedNothingNew() {
    Board b = new Board(GameType.Constructed, false, "Ada");
    kickerAndTwoTriggers(b);
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    b.enters("Grizzly Bears");
    assertEquals(List.of("Impact Tremors", "Soul Warden"), b.stackTriggers());
    b.game.getStack().clear();
    SpellAbility free = fromAnEffect(b, "Burst Lightning");
    b.ask(p -> p.playSaFromPlayEffect(free), "#1", "#1");
    assertEquals(
        """
== Turn 3 (MINE) MAIN1 | me 20 life, lib 0 | them 20 life, hand 0 | pool 0
  THEIRS {}
  MINE {Mountain=5} | Soul Warden 1/1 [mine] id6 | Impact Tremors [mine] id7
  MY GY {}
  THEIR GY {}
  MY HAND: Burst Lightning,\s
    #0 cast Burst Lightning {{4}{R}}  id8
    #1 cast Burst Lightning {{R}}  id8
  > pass
  | Add To Stack: Ada triggered Soul Warden
  | Add To Stack: Ada triggered Impact Tremors
? Pay optional cost [Kicker – {4}] for Burst Lightning (10)?  [choose 1]
    #0 yes
    #1 no
  > #1
  HARMFUL
  BURN 2 1 20
? TARGET for Burst Lightning: CARDNAME deals 2 damage to any target. If CARDNAME was kicked, it deals 4 damage instead. (without paying its mana cost)  [choose 1]
    #0 Ada
    #1 Them
    #2 Soul Warden 1/1 [mine] id6
    #3 Grizzly Bears 2/2 [mine,sick] id9
  > #1
""",
        b.text());
    // As they were, with no text on a spell and nothing about an order.
    assertEquals(
        List.of(
            "#0 cast cast Burst Lightning {{4}{R}}  id8 {4}{R} ",
            "#1 cast cast Burst Lightning {{R}}  id8 {R} "),
        choices(b, 0).stream().limit(2).map(PersonTest::brief).toList());
    assertEquals(
        List.of("cast", "cast", "tap", "tap", "tap", "tap", "tap", "pass", "next", "turn"),
        choices(b, 0).stream().map(c -> str(c, "kind")).toList());
    assertEquals(
        Json.read(
            "{\"kind\":\"choose\",\"title\":\"Pay optional cost [Kicker – {4}] for Burst Lightning"
                + " (10)?\",\"min\":1,\"max\":1,\"choices\":[{\"id\":\"#0\",\"kind\":\"text\",\"label\":\"yes\"},{\"id\":\""
                + "#1\",\"kind\":\"text\",\"label\":\"no\"}]}"),
        question(b, 1));
    assertEquals(List.of("player", "player", "card", "card"), kinds(b, 2));
    // flip still turns the order of a pilot's triggers around.
    b.game.getStack().clear();
    b.ask(p -> p.chooseSpellAbilityToPlay(), "flip", "pass");
    b.enters("Grizzly Bears");
    assertEquals(List.of("Soul Warden", "Impact Tremors"), b.stackTriggers());
  }

  /** Forge's AI picks one set for a pilot, and no other is added to it. */
  @Test
  void aPilotHasTheTwoLinesItHad() {
    Board b = new Board();
    lands(b, 9, "Mountain");
    b.inHand("Burst Lightning");
    assertEquals(List.of("Burst Lightning: ", "Burst Lightning: "), casts(b));
  }

  private static final String KICKER = "Kicker – {4}";

  /** Your lands, as many of each as said. */
  private static void lands(Board b, int count, String name) {
    for (int i = 0; i < count; i++) b.yours(name);
  }

  private static int tapped(Board b) {
    return (int) b.you.getCardsIn(ZoneType.Battlefield).stream().filter(Card::isTapped).count();
  }

  /** Asks what there is to do and passes, then says what may be cast: the id and the text. */
  private static List<String> casts(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return choices(b, b.views().size() - 1).stream()
        .filter(c -> str(c, "kind").equals("cast"))
        .map(c -> str(map(c.get("card")), "name") + ": " + str(c, "text"))
        .toList();
  }

  /** Casts the choice with this id at them, and lets it resolve. */
  private static void cast(Board b, String id) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), id).get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), "#1");
    b.game.getStack().resolveStack();
  }

  @Test
  void kickerIsAChoice() {
    for (int kicked = 0; kicked < 2; kicked++) {
      Board b = new Board(true);
      lands(b, 5, "Mountain");
      b.inHand("Burst Lightning");
      assertEquals(List.of("Burst Lightning: ", "Burst Lightning: " + KICKER), casts(b));
      assertEquals(
          List.of("{R}", "{4}{R}"),
          choices(b, 0).stream().limit(2).map(c -> str(c, "cost")).toList());
      cast(b, "#" + kicked);
      assertEquals(kicked == 0 ? 1 : 5, tapped(b));
      assertEquals(kicked == 0 ? 18 : 16, b.them.getLife());
      SeatText.check(b.text(), b.views(), "");
    }
    Board b = new Board(true);
    lands(b, 1, "Mountain");
    b.inHand("Burst Lightning");
    assertEquals(List.of("Burst Lightning: "), casts(b));
    // The one line that is left is the plain one.
    cast(b, "#0");
    assertEquals(18, b.them.getLife());
  }

  @Test
  void alternativeCostsHaveNames() {
    Board b = new Board(true);
    lands(b, 3, "Island");
    lands(b, 3, "Mountain");
    lands(b, 3, "Plains");
    Card bounced = b.yours("Grizzly Bears");
    bounced.setTapped(true);
    b.inHand("Deceit");
    b.inHand("Nova Hellkite");
    b.inHand("Spider-Man, Web-Slinger");
    b.yourGraveyard("Think Twice");
    List<String> lines = casts(b);
    for (String line :
        List.of(
            "Deceit: Evoke",
            "Nova Hellkite: Warp",
            "Nova Hellkite: ",
            "Think Twice: Flashback",
            "Spider-Man, Web-Slinger: Web Slinging",
            "Spider-Man, Web-Slinger: ")) assertTrue(lines.contains(line), line + " in " + lines);
    // With a kicker the alternative cost comes first.
    Board both = new Board(true);
    lands(both, 6, "Island");
    Card deceit = both.inHand("Deceit");
    deceit
        .getCurrentState()
        .addStaticAbility(
            StaticAbility.create(
                "Mode$ OptionalCost | EffectZone$ All | ValidCard$ Card.Self | ValidSA$ Spell"
                    + " | Cost$ 1",
                deceit,
                deceit.getCurrentState(),
                true));
    assertTrue(casts(both).containsAll(List.of("Deceit: Evoke", "Deceit: Evoke, {1}")));
    // Another seat reads nothing new.
    Board pilot = new Board();
    lands(pilot, 6, "Island");
    pilot.inHand("Deceit");
    assertEquals(List.of("Deceit: ", "Deceit: "), casts(pilot));
  }

  private static final String RED = "Kicker – {R}", WHITE = "Kicker – {W}";

  private static List<String> battlemage(String... texts) {
    return Arrays.stream(texts).map(t -> "Thornscape Battlemage: " + t).toList();
  }

  @Test
  void everySetThatCanBePaid() {
    // Kicker {R} and/or {W}, on a creature for {2}{G}.
    Board all = new Board(true);
    lands(all, 3, "Forest");
    lands(all, 1, "Mountain");
    lands(all, 1, "Plains");
    all.inHand("Thornscape Battlemage");
    assertEquals(battlemage("", RED, WHITE, RED + ", " + WHITE), casts(all));
    Board one = new Board(true);
    lands(one, 2, "Forest");
    lands(one, 1, "Mountain");
    lands(one, 1, "Plains");
    one.inHand("Thornscape Battlemage");
    assertEquals(battlemage("", RED, WHITE), casts(one));
    Board red = new Board(true);
    lands(red, 3, "Forest");
    lands(red, 1, "Mountain");
    red.inHand("Thornscape Battlemage");
    red.inHand("Shock");
    // The lines of one spell stand together.
    assertEquals(
        List.of("Thornscape Battlemage: ", "Thornscape Battlemage: " + RED, "Shock: "), casts(red));
    // Four optional costs still give every set, and five only each alone and all together.
    for (int costs = 4; costs <= 5; costs++) {
      Board many = new Board(true);
      lands(many, 9, "Mountain");
      Card shock = many.inHand("Shock");
      for (int i = 1; i <= costs; i++)
        shock
            .getCurrentState()
            .addStaticAbility(
                StaticAbility.create(
                    "Mode$ OptionalCost | EffectZone$ All | ValidCard$ Card.Self | ValidSA$ Spell"
                        + " | Cost$ "
                        + i,
                    shock,
                    shock.getCurrentState(),
                    true));
      List<String> lines = casts(many);
      if (costs == 4) {
        // Eight are left for them after {R}, which rules out 2+3+4 and all four.
        assertEquals(14, lines.size(), lines.toString());
        assertFalse(lines.contains("Shock: {2}, {3}, {4}"));
        assertFalse(lines.contains("Shock: {1}, {2}, {3}, {4}"));
        assertEquals(
            List.of("Shock: ", "Shock: {1}", "Shock: {2}", "Shock: {3}", "Shock: {4}"),
            lines.subList(0, 5));
        assertEquals("Shock: {1}, {2}", lines.get(5));
      } else
        assertEquals(
            List.of(
                "Shock: ", "Shock: {1}", "Shock: {2}", "Shock: {3}", "Shock: {4}", "Shock: {5}"),
            lines);
    }
    Board rich = new Board(true);
    lands(rich, 16, "Mountain");
    Card shock = rich.inHand("Shock");
    for (int i = 1; i <= 5; i++)
      shock
          .getCurrentState()
          .addStaticAbility(
              StaticAbility.create(
                  "Mode$ OptionalCost | EffectZone$ All | ValidCard$ Card.Self | ValidSA$ Spell"
                      + " | Cost$ "
                      + i,
                  shock,
                  shock.getCurrentState(),
                  true));
    List<String> lines = casts(rich);
    assertEquals(7, lines.size(), lines.toString());
    assertEquals("Shock: {1}, {2}, {3}, {4}, {5}", lines.get(6));
  }

  @Test
  void onlyWithItsOptionalCost() {
    Board b = new Board(true);
    lands(b, 2, "Island");
    b.yourGraveyard("Radical Idea");
    b.inHand("Island");
    b.yourLibrary("Forest");
    List<String> lines = casts(b);
    assertEquals(1, lines.size(), lines.toString());
    assertTrue(lines.get(0).startsWith("Radical Idea: Jump-start – "), lines.toString());
    // With nothing to discard it cannot be cast at all.
    Board empty = new Board(true);
    lands(empty, 2, "Island");
    empty.yourGraveyard("Radical Idea");
    assertEquals(List.of(), casts(empty));
  }

  @Test
  void anEffectCastsIt() {
    for (String answer : List.of("#0", "none", "#1")) {
      Board b = new Board(true);
      lands(b, 5, "Mountain");
      SpellAbility free = fromAnEffect(b, "Burst Lightning");
      b.ask(p -> p.playSaFromPlayEffect(free), answer, "#1");
      b.game.getStack().resolveStack();
      Map<String, Object> asked = question(b, 0);
      assertEquals(
          "Pay optional costs for " + free.getHostCard() + "?", str(asked, "title"), answer);
      assertEquals(
          List.of("none", KICKER), choices(b, 0).stream().map(c -> str(c, "label")).toList());
      assertEquals(answer.equals("#1") ? 4 : 0, tapped(b), answer);
      assertEquals(answer.equals("#1") ? 16 : 18, b.them.getLife(), answer);
      SeatText.check(b.text(), b.views(), answer);
    }
    // Nothing to pay with, nothing to ask.
    Board poor = new Board(true);
    SpellAbility free = fromAnEffect(poor, "Burst Lightning");
    poor.ask(p -> p.playSaFromPlayEffect(free), "#1");
    assertEquals(1, poor.views().size(), poor.text());
    assertTrue(str(question(poor, 0), "title").startsWith("TARGET"));
    // Two costs, one of which can be paid.
    Board two = new Board(true);
    lands(two, 1, "Plains");
    SpellAbility mage = fromAnEffect(two, "Thornscape Battlemage");
    two.ask(p -> p.playSaFromPlayEffect(mage), "#0");
    assertEquals(
        List.of("none", WHITE), choices(two, 0).stream().map(c -> str(c, "label")).toList());
  }

  @Test
  void aSpellNeedsTargetsWithItsOptionalCost() {
    // Destroys a creature of mana value 2 or less, or with the kicker any creature.
    Board b = new Board(true);
    lands(b, 4, "Swamp");
    b.theirs("Hill Giant");
    b.inHand("Bloodchief's Thirst");
    assertEquals(List.of("Bloodchief's Thirst: Kicker – {2}{B}"), casts(b));
  }

  /** Two optional costs, of which Forge fails to work out the second: it has no number. */
  private static void brokenCost(Card card) {
    for (String cost : List.of("1", "Teamwork<X>"))
      card.getCurrentState()
          .addStaticAbility(
              StaticAbility.create(
                  "Mode$ OptionalCost | EffectZone$ All | ValidCard$ Card.Self | ValidSA$ Spell"
                      + " | Cost$ "
                      + cost,
                  card,
                  card.getCurrentState(),
                  true));
  }

  private static long skipped(Board b) {
    return b.text().lines().filter(l -> l.startsWith("(skipped Shock (")).count();
  }

  @Test
  void aSetThatForgeFailsOnIsLeftOut() {
    Board b = new Board(true);
    lands(b, 2, "Mountain");
    brokenCost(b.inHand("Shock"));
    assertEquals(List.of("Shock: ", "Shock: {1}"), casts(b));
    // Alone and together with the other.
    assertEquals(2, skipped(b), b.text());
    Board effect = new Board(true);
    lands(effect, 1, "Mountain");
    SpellAbility free = fromAnEffect(effect, "Shock");
    brokenCost(free.getHostCard());
    effect.ask(p -> p.playSaFromPlayEffect(free), "#1", "#1");
    assertEquals(
        List.of("none", "{1}"), choices(effect, 0).stream().map(c -> str(c, "label")).toList());
    assertEquals(2, skipped(effect), effect.text());
    assertEquals(1, tapped(effect));
  }

  @Test
  void aPilotWhoNamesAnOptionTwiceReadsThatNothingMatches() throws Exception {
    Board b = new Board();
    b.inHand("Shock");
    b.inHand("Mountain");
    b.talk(p -> p.chooseCardsToDiscardToMaximumHandSize(2), "Shock;Shock", "#0;#1");
    assertTrue(b.text().contains("!! no option matches 'Shock'"), b.text());
  }

  /** A spell that an effect casts may be in no zone. The question is still about that card. */
  @Test
  void theQuestionOfAnEffectDescribesItsCard() {
    Board b = new Board(true);
    lands(b, 5, "Mountain");
    SpellAbility sa = b.nowhere(b.you, "Burst Lightning").getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    SpellAbility free = sa.copyWithNoManaCost();
    b.ask(p -> p.playSaFromPlayEffect(free), "#0", "#1");
    assertTrue(map(view(b, 0).get("cards")).containsKey("Burst Lightning"), b.views().get(0));
  }

  private static final String ORDER = "ORDER your triggers: the first resolves last";
  private static final String WARDEN =
      "Whenever another creature enters, you gain 1 life. [Zone Changer: Grizzly Bears (3)]";
  private static final String TREMORS =
      "Whenever a creature you control enters, Impact Tremors deals 1 damage to each opponent."
          + " [Zone Changer: Grizzly Bears (3)]";

  /** A person's two creatures with something to say, and a third that has just entered. */
  private static Board twoTriggers() {
    Board b = new Board(true);
    b.yours("Soul Warden");
    b.yours("Impact Tremors");
    b.enters("Grizzly Bears");
    return b;
  }

  private static List<String> order(Board b, String... answers) {
    return b.ask(p -> b.stackTriggers(), answers);
  }

  @Test
  void triggersGoInThisOrder() {
    Board b = twoTriggers();
    List<String> top = order(b, "#0;#1");
    Map<String, Object> asked = question(b, 0);
    assertEquals("order", str(asked, "kind"));
    assertEquals(ORDER, str(asked, "title"));
    assertEquals(2, num(asked, "min"));
    assertEquals(2, num(asked, "max"));
    List<Map<String, Object>> l = choices(b, 0);
    assertEquals(List.of("trigger", "trigger"), kinds(b, 0));
    assertEquals(
        List.of("Soul Warden: " + WARDEN, "Impact Tremors: " + TREMORS),
        l.stream().map(c -> str(c, "label")).toList());
    assertEquals(List.of(WARDEN, TREMORS), l.stream().map(c -> str(c, "text")).toList());
    assertEquals(
        List.of("Soul Warden", "Impact Tremors"),
        l.stream().map(c -> str(map(c.get("card")), "name")).toList());
    // The first of the answer goes on the stack first, so it is at the bottom.
    assertEquals(List.of("Impact Tremors", "Soul Warden"), top);
    SeatText.check(b.text(), b.views(), "");
    assertEquals(List.of("Soul Warden", "Impact Tremors"), order(twoTriggers(), "#1;#0"));
    // flip is for pilots.
    Board flipped = twoTriggers();
    flipped.ask(p -> p.chooseSpellAbilityToPlay(), "flip", "pass");
    assertEquals(top, order(flipped, "#0;#1"));
  }

  /** Three, in an order that is not its own inverse. */
  @Test
  void theAnswerIsTheOrderNotThePlaces() {
    Board b = new Board(true);
    b.yours("Soul Warden");
    b.yours("Impact Tremors");
    b.yours("Essence Warden");
    b.enters("Grizzly Bears");
    List<String> top = order(b, "#1;#2;#0");
    List<String> l = choices(b, 0).stream().map(c -> str(map(c.get("card")), "name")).toList();
    assertEquals(List.of(l.get(0), l.get(2), l.get(1)), top);
  }

  @Test
  void targetsComeAfterTheOrder() {
    Board b = new Board(true);
    b.yours("Soul Warden");
    b.theirs("Hill Giant");
    b.enters("Flametongue Kavu");
    order(b, "#1;#0", "#0");
    assertEquals("order", str(question(b, 0), "kind"), b.text());
    assertTrue(str(question(b, 1), "title").startsWith("TARGET for Flametongue Kavu"), b.text());
  }

  @Test
  void eachTriggerOnce() throws Exception {
    Board b = twoTriggers();
    List<String> top =
        b.talk(p -> b.stackTriggers(), "#0;#0", "#0", "none", "#0;#1;#1", "#7;#1", "#1;#0");
    assertEquals(List.of("Soul Warden", "Impact Tremors"), top);
    assertEquals(6, b.views().size());
    for (int i = 1; i < 6; i++) {
      assertEquals("order", str(question(b, i), "kind"));
      List<String> errors =
          list(view(b, i), "said").stream()
              .map(SeatText::map)
              .filter(x -> str(x, "kind").equals("error"))
              .map(x -> str(x, "text"))
              .toList();
      assertEquals(
          List.of(i == 5 ? "no option matches '#7'" : "need each one once"), errors, "view " + i);
    }
    SeatText.check(b.text(), b.views(), "");
    // Named by their labels, the same goes.
    Board named = twoTriggers();
    named.talk(p -> named.stackTriggers(), "Soul Warden;Soul Warden", "Impact;Soul");
    assertEquals(
        "need each one once", str(map(list(view(named, 1), "said").get(0)), "text"), named.text());
    // Two that read the same among others do not stop the question.
    Board some = new Board(true);
    some.yours("Soul Warden");
    some.yours("Soul Warden");
    some.yours("Impact Tremors");
    some.enters("Grizzly Bears");
    order(some, "#0;#1;#2");
    assertEquals("order", str(question(some, 0), "kind"));
    assertEquals(3, choices(some, 0).size());
    // Two that read the same are not asked about.
    Board same = new Board(true);
    same.yours("Soul Warden");
    same.yours("Soul Warden");
    same.enters("Grizzly Bears");
    assertEquals(List.of("Soul Warden", "Soul Warden"), order(same));
    assertEquals(List.of(), same.views());
    // Nor is one on its own.
    Board alone = new Board(true);
    alone.yours("Soul Warden");
    alone.enters("Grizzly Bears");
    assertEquals(List.of("Soul Warden"), order(alone));
    assertEquals(List.of(), alone.views());
  }

  /**
   * A trigger of a token that is in no zone any more, as one that has died. No printed card has its
   * name, so only the token can say what it is.
   */
  private static SpellAbility ofToken(Board b, String name) {
    Card token = b.nowhere(b.you, name);
    token.setGamePieceType(GamePieceType.TOKEN);
    token.setName(name + " Spawn");
    Trigger t = token.getTriggers().iterator().next();
    return new WrappedAbility(t, t.ensureAbility(), b.you);
  }

  @Test
  void onlyTriggersAreOrdered() {
    Board b = new Board(true);
    SpellAbility other = b.inHand("Shock").getFirstSpellAbility();
    SpellAbility first = ofToken(b, "Soul Warden"), second = ofToken(b, "Impact Tremors");
    List<SpellAbility> r =
        b.ask(p -> p.orderSimultaneousSa(List.of(first, other, second)), "#1;#0");
    assertEquals(List.of(second, other, first), r);
    assertEquals(2, choices(b, 0).size());
    // Every card that is named is described, a token that is gone too.
    assertEquals(
        Set.of("Soul Warden Spawn", "Impact Tremors Spawn", "Shock"),
        map(view(b, 0).get("cards")).keySet(),
        b.views().get(0));
  }

  private static List<String> personViews(Consumer<Board> hidden) {
    Board b = new Board(true);
    kickerAndTwoTriggers(b);
    hidden.accept(b);
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    b.enters("Grizzly Bears");
    order(b, "#0;#1");
    assertEquals("priority", str(question(b, 0), "kind"));
    assertEquals(KICKER, str(choices(b, 0).get(1), "text"));
    assertEquals("order", str(question(b, 1), "kind"));
    return b.views();
  }

  @Test
  void hiddenCardsChangeNothing() {
    assertEquals(
        personViews(
            b -> {
              b.theirHand("Grizzly Bears");
              b.theirHand("Shock");
              b.yourLibrary("Forest");
              b.theirLibrary("Island");
            }),
        personViews(
            b -> {
              b.theirHand("Counterspell");
              b.theirHand("Island");
              b.yourLibrary("Swamp");
              b.theirLibrary("Pacifism");
            }));
  }

  private static Map<String, Object> view(Board b, int i) {
    return map(Json.read(b.views().get(i)));
  }

  private static Map<String, Object> question(Board b, int i) {
    return map(view(b, i).get("question"));
  }

  private static List<Map<String, Object>> choices(Board b, int i) {
    return list(question(b, i), "choices").stream().map(SeatText::map).toList();
  }

  private static List<String> kinds(Board b, int i) {
    return choices(b, i).stream().map(c -> str(c, "kind")).toList();
  }

  private static String brief(Map<String, Object> c) {
    return String.join(
        " ", str(c, "id"), str(c, "kind"), str(c, "label"), str(c, "cost"), str(c, "text"));
  }
}
