// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.game.ability.ApiType;
import forge.card.CardStateName;
import forge.card.GamePieceType;
import forge.game.GameActionUtil;
import forge.game.GameObject;
import forge.game.GameType;
import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityKey;
import forge.game.ability.effects.CharmEffect;
import forge.game.ability.SpellAbilityEffect;
import forge.game.card.Card;
import forge.game.card.CardCopyService;
import forge.game.card.CounterEnumType;
import forge.game.cost.Cost;
import forge.game.cost.CostSacrifice;
import forge.game.mulligan.MulliganService;
import forge.game.phase.PhaseType;
import forge.game.player.Player;
import forge.game.spellability.AlternativeCost;
import forge.game.spellability.OptionalCost;
import forge.game.spellability.Spell;
import forge.game.spellability.SpellAbility;
import forge.game.staticability.StaticAbility;
import forge.game.trigger.Trigger;
import forge.game.trigger.TriggerHandler;
import forge.game.trigger.TriggerType;
import forge.game.trigger.WrappedAbility;
import forge.game.zone.ZoneType;
import forge.util.MyRandom;
import java.util.*;
import java.util.concurrent.TimeUnit;
import java.util.function.Consumer;
import java.util.function.Function;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import java.util.stream.Stream;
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

  /** A permission of the card's own to cast it from where it is. */
  private static Card may(Card c, ZoneType from, String more) {
    String mode = "Mode$ Continuous | Affected$ Card.Self | MayPlay$ True | ";
    String zones = "EffectZone$ " + from + " | AffectedZone$ " + from;
    c.getCurrentState()
        .addStaticAbility(StaticAbility.create(mode + zones + more, c, c.getCurrentState(), true));
    c.getGame().getAction().checkStaticAbilities();
    return c;
  }

  private static Board with(boolean person, int count, String land) {
    Board b = new Board(person);
    lands(b, count, land);
    return b;
  }

  /** How often this card can be cast, which the text and the view have to agree on. */
  private static int ways(Board b, String name) {
    int views = b.views().size();
    int before = b.text().length();
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    long lines =
        b.text().substring(before).lines().filter(l -> l.contains(" cast " + name + " {")).count();
    long listed =
        choices(b, views).stream()
            .filter(c -> str(c, "kind").equals("cast"))
            .filter(c -> str(map(c.get("card")), "name").equals(name))
            .count();
    assertEquals(lines, listed, b.text());
    return (int) lines;
  }

  /** The boards of spec 070, each with the number of ways that are left. */
  private static void boardsOfSpecSeventy(boolean person) {
    String lions = "Savannah Lions", twice = "Think Twice", hellkite = "Nova Hellkite";
    Board exile = with(person, 3, "Plains");
    may(exile.yourExile(lions), ZoneType.Exile, "");
    assertEquals(1, ways(exile, lions), exile.text());
    Board instant = with(person, 3, "Island");
    may(instant.yourExile(twice), ZoneType.Exile, "");
    assertEquals(1, ways(instant, twice), instant.text());
    Board limit = with(person, 3, "Plains");
    may(limit.yourExile(lions), ZoneType.Exile, " | MayPlayLimit$ 1");
    assertEquals(1, ways(limit, lions), limit.text());
    Board free = with(person, 0, "Plains");
    may(free.yourExile(lions), ZoneType.Exile, " | MayPlayWithoutManaCost$ True");
    assertEquals(1, ways(free, lions), free.text());
    Board top = with(person, 3, "Forest");
    top.yours("Future Sight");
    top.yourLibrary("Grizzly Bears");
    assertEquals(1, ways(top, "Grizzly Bears"), top.text());
    Board karador = with(person, 3, "Plains");
    karador.yours("Karador, Ghost Chieftain");
    karador.yourGraveyard(lions);
    assertEquals(1, ways(karador, lions), karador.text());
    Board both = with(person, 3, "Plains");
    both.yours("Karador, Ghost Chieftain");
    both.yours("Lurrus of the Dream-Den");
    both.yourGraveyard(lions);
    assertEquals(2, ways(both, lions), both.text());
    Board flashback = with(person, 3, "Island");
    flashback.yourGraveyard(twice);
    assertEquals(1, ways(flashback, twice), flashback.text());
    Board warp = with(person, 5, "Mountain");
    warp.inHand(hellkite);
    assertEquals(2, ways(warp, hellkite), warp.text());
    // As in the first game with a friend's seat: warped, and castable from exile.
    Board warped = with(person, 5, "Mountain");
    may(warped.yourExile(hellkite), ZoneType.Exile, "");
    assertEquals(2, ways(warped, hellkite), warped.text());
  }

  @Test
  void aSpellIsOfferedOnce() {
    boardsOfSpecSeventy(true);
  }

  @Test
  void aSpellIsOfferedOnceToEverySeat() {
    boardsOfSpecSeventy(false);
  }

  /** A second spell for the card, like its first but for this change. */
  private static Card another(Card c, Consumer<SpellAbility> change) {
    SpellAbility copy = c.getFirstSpellAbility().copy(c.getOwner());
    change.accept(copy);
    c.addSpellAbility(copy);
    return c;
  }

  private static int waysWith(Consumer<SpellAbility> change) {
    Board b = with(true, 5, "Island");
    another(b.inHand("Think Twice"), change);
    return ways(b, "Think Twice");
  }

  private static long activations(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return kinds(b, b.views().size() - 1).stream().filter("activate"::equals).count();
  }

  /** The name of the card whose permission the choice with this id uses. */
  private static String permits(Board b, String id) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), id).get(0);
    return sa.getMayPlay().getHostCard().getName();
  }

  /** Casts the choice with this id and returns the permanent that it becomes. */
  private static Card castAndResolve(Board b, String id) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), id).get(0);
    int card = sa.getHostCard().getId();
    b.ask(p -> p.playChosenSpellAbility(sa));
    b.game.getStack().resolveStack();
    return b.you.getCardsIn(ZoneType.Battlefield).stream()
        .filter(c -> c.getId() == card)
        .findFirst()
        .orElseThrow(() -> new AssertionError(b.text()));
  }

  @Test
  void differentChoicesStay() {
    Board hand = with(true, 3, "Plains");
    hand.inHand("Savannah Lions");
    hand.inHand("Savannah Lions");
    assertEquals(2, ways(hand, "Savannah Lions"), hand.text());

    // Face up and face down cost the same, and each line casts its own.
    Set<Boolean> down = new HashSet<>();
    for (String id : List.of("#0", "#1")) {
      Board b = with(true, 3, "Plains");
      b.inHand("Proteus Machine");
      assertEquals(2, ways(b, "Proteus Machine"), b.text());
      down.add(castAndResolve(b, id).isFaceDown());
    }
    assertEquals(Set.of(true, false), down);
    // When nothing is paid, a prototype card is free in both sizes.
    Set<Integer> power = new HashSet<>();
    for (String id : List.of("#0", "#1")) {
      Board b = new Board(true);
      b.yours("Omniscience");
      b.inHand("Skitterbeam Battalion");
      assertEquals(2, ways(b, "Skitterbeam Battalion"), b.text());
      power.add(castAndResolve(b, id).getNetPower());
    }
    assertEquals(Set.of(2, 4), power);

    // Each thing that the rule compares, alone. An exact copy shows that the copy is found.
    assertEquals(1, waysWith(sa -> {}));
    assertEquals(2, waysWith(sa -> sa.setPayCosts(new Cost("3 U", false))));
    assertEquals(2, waysWith(sa -> sa.setAlternativeCost(AlternativeCost.Dash)));
    assertEquals(2, waysWith(sa -> sa.addOptionalCost(OptionalCost.Buyback)));
    // Cleave: two spells on one face. Only their costs tell them apart.
    Board cleave = with(true, 2, "Swamp");
    lands(cleave, 2, "Forest");
    cleave.inHand("Dig Up");
    assertEquals(2, ways(cleave, "Dig Up"), cleave.text());
    // Two permissions that read the same.
    Board twice = with(true, 3, "Plains");
    Card lions = twice.yourExile("Savannah Lions");
    may(may(lions, ZoneType.Exile, ""), ZoneType.Exile, "");
    assertEquals(2, ways(twice, "Savannah Lions"), twice.text());

    // Both faces of a card, and then with nothing but the face between them.
    for (boolean alike : new boolean[] {false, true}) {
      Board b = new Board(true);
      for (String land : List.of("Plains", "Island", "Swamp", "Mountain", "Forest"))
        lands(b, 2, land);
      Card esika = b.inHand("Esika, God of the Tree");
      if (alike) {
        SpellAbility front = esika.getFirstSpellAbility();
        SpellAbility back = esika.getState(CardStateName.Backside).getFirstSpellAbility();
        back.setDescription(front.getDescription());
        back.setPayCosts(front.getPayCosts().copy());
      }
      b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
      assertEquals(2, kinds(b, 0).stream().filter("cast"::equals).count(), alike + " " + b.text());
    }

    Board sets = with(true, 3, "Forest");
    sets.yours("Mountain");
    sets.yours("Plains");
    sets.inHand("Thornscape Battlemage");
    assertEquals(battlemage("", RED, WHITE, RED + ", " + WHITE), casts(sets));
    // {1} with {4} and {2} with {3} are of one kind and cost the same. Both stay.
    Board sums = with(true, 11, "Mountain");
    Card shock = sums.inHand("Shock");
    String optional = "Mode$ OptionalCost | EffectZone$ All | ValidCard$ Card.Self";
    for (int i = 1; i <= 4; i++)
      shock
          .getCurrentState()
          .addStaticAbility(
              StaticAbility.create(
                  optional + " | ValidSA$ Spell | Cost$ " + i,
                  shock,
                  shock.getCurrentState(),
                  true));
    assertEquals(16, ways(sums, "Shock"), sums.text());
    Board pilot = with(false, 9, "Mountain");
    pilot.inHand("Burst Lightning");
    assertEquals(2, ways(pilot, "Burst Lightning"), pilot.text());

    // Abilities are not looked at: three of Morphling's cost {U} and two cost {1}.
    Board morphling = with(true, 2, "Island");
    morphling.yours("Morphling");
    assertEquals(5, activations(morphling), morphling.text());
    String gain = "AB$ GainLife | Cost$ 0 | LifeAmount$ 1 | SpellDescription$ Gain 1 life.";
    Board same = new Board(true);
    Card bears = same.yours("Grizzly Bears");
    bears.addSpellAbility(AbilityFactory.getAbility(gain, bears));
    bears.addSpellAbility(AbilityFactory.getAbility(gain, bears));
    assertEquals(2, activations(same), same.text());
    // Except in the command zone, where spec 062 has its own rule.
    Board command = new Board(GameType.Commander, true);
    Card danitha = command.commander(command.you, "Danitha Capashen, Paragon");
    command.you.createCommanderEffect();
    String there = gain + " | ActivationZone$ Command";
    danitha.addSpellAbility(AbilityFactory.getAbility(there, danitha));
    danitha.addSpellAbility(AbilityFactory.getAbility(there, danitha));
    assertEquals(1, activations(command), command.text());
    lands(command, 3, "Plains");
    assertEquals(1, ways(command, "Danitha Capashen, Paragon"), command.text());

    // Two permissions of two cards: each line uses its own, and each only once a turn.
    Board karador = with(true, 6, "Plains");
    karador.yours("Karador, Ghost Chieftain");
    karador.yours("Lurrus of the Dream-Den");
    karador.yourGraveyard("Savannah Lions");
    karador.yourGraveyard("Elite Vanguard");
    List<String> uses = new ArrayList<>();
    for (String id : List.of("#0", "#1")) uses.add(permits(karador, id));
    assertEquals(
        List.of("Karador, Ghost Chieftain", "Lurrus of the Dream-Den"),
        uses.stream().sorted().toList());
    SpellAbility first = karador.ask(p -> p.chooseSpellAbilityToPlay(), "#0").get(0);
    String used = first.getMayPlay().getHostCard().getName();
    karador.ask(p -> p.playChosenSpellAbility(first));
    karador.game.getStack().resolveStack();
    String other =
        first.getHostCard().getName().equals("Savannah Lions")
            ? "Elite Vanguard"
            : "Savannah Lions";
    assertEquals(1, ways(karador, other), karador.text());
    assertNotEquals(used, permits(karador, "#0"));
  }

  private static List<String> asked(Board b) {
    return b.text()
        .lines()
        .filter(l -> l.startsWith("? "))
        .map(l -> l.substring(2, l.lastIndexOf("  [")))
        .toList();
  }

  private static final String EERIE =
      "Eerie — Whenever an enchantment you control enters and whenever you fully unlock a Room,"
          + " put a +1/+1 counter on target creature.";
  private static final String KITE =
      "When this creature enters, it deals 1 damage to target creature an opponent controls.";

  /** The title of the target question of each of the three cards. */
  private static List<String> targetTitles(boolean person) {
    Board scavenger = new Board(person);
    scavenger.yours("Optimistic Scavenger");
    scavenger.yours("Grizzly Bears");
    scavenger.enters("Glorious Anthem");
    scavenger.ask(p -> scavenger.stackTriggers(), "#0");
    Board kite = new Board(person);
    kite.theirs("Grizzly Bears");
    kite.theirs("Hill Giant");
    kite.enters("Nova Hellkite");
    kite.ask(p -> kite.stackTriggers(), "#0");
    Board armor = with(person, 1, "Plains");
    armor.yours("Grizzly Bears");
    armor.yours("Hill Giant");
    armor.inHand("Ethereal Armor");
    SpellAbility sa = armor.ask(p -> p.chooseSpellAbilityToPlay(), "#0").get(0);
    armor.ask(p -> p.playChosenSpellAbility(sa), "#0");
    return Stream.of(scavenger, kite, armor)
        .flatMap(b -> asked(b).stream().filter(t -> t.startsWith("TARGET")))
        .toList();
  }

  @Test
  void targetQuestionsSayWhatFor() {
    assertEquals(
        List.of(
            "TARGET for Optimistic Scavenger: " + EERIE,
            "TARGET for Nova Hellkite: " + KITE,
            "TARGET for Ethereal Armor: "),
        targetTitles(true));
    assertEquals(
        List.of(
            "TARGET for Optimistic Scavenger: ",
            "TARGET for Nova Hellkite: ",
            "TARGET for Ethereal Armor: Ethereal Armor"),
        targetTitles(false));
  }

  @Test
  void sharesForAPerson() {
    Board b = with(true, 3, "Mountain");
    Card bears = b.theirs("Grizzly Bears");
    b.inHand("Arc Lightning");
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "cast Arc Lightning").get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), "Grizzly;Them", "2");
    b.game.getStack().resolveStack();
    // The priority question and the targets came first.
    assertEquals(
        Json.read(
            "{\"kind\":\"choose\",\"title\":\"SHARE for Arc Lightning: damage to Grizzly Bears 2/2"
                + " [theirs] id"
                + bears.getId()
                + ", 3 left\",\"min\":1,\"max\":1,\"choices\":[{\"id\":\"#0\",\"kind\":\"text\","
                + "\"label\":\"1\"},{\"id\":\"#1\",\"kind\":\"text\",\"label\":\"2\"}]}"),
        question(b, 2));
    assertEquals(3, b.views().size());
    assertEquals(19, b.them.getLife());
    SeatText.check(b.text(), b.views(), "");
    // A spell that divides nothing asks for its target and no more, whoever plays it.
    for (boolean person : new boolean[] {true, false}) {
      Board shock = with(person, 1, "Mountain");
      shock.theirs("Grizzly Bears");
      shock.inHand("Shock");
      SpellAbility cast = shock.ask(p -> p.chooseSpellAbilityToPlay(), "cast Shock").get(0);
      shock.ask(p -> p.playChosenSpellAbility(cast), "Them");
      assertEquals(
          List.of("TARGET for Shock: CARDNAME deals 2 damage to any target."), asked(shock));
      shock.game.getStack().resolveStack();
      assertEquals(18, shock.them.getLife());
    }
  }

  private static final String VENDOR = "Use trigger? Spellbook Vendor: ";

  /** Your combat begins, and the one trigger of that goes on the stack. */
  private static void combatBegins(Board b) {
    b.step(PhaseType.COMBAT_BEGIN, true);
    b.game.getTriggerHandler().resetActiveTriggers();
    b.game
        .getTriggerHandler()
        .runTrigger(TriggerType.Phase, AbilityKey.mapFromPlayer(b.you), false);
    b.stackTriggers();
    assertEquals(1, b.game.getStack().size());
  }

  /** The combat of your turn begins with a Spellbook Vendor and a land, and you say no. */
  private static Board vendor(boolean person, boolean untapped) {
    Board b = new Board(person);
    b.yours("Spellbook Vendor");
    b.yours("Plains").setTapped(!untapped);
    combatBegins(b);
    b.ask(
        p -> {
          b.game.getStack().resolveStack();
          return null;
        },
        "#1");
    assertTrue(b.game.getStack().isEmpty());
    assertEquals(untapped ? 0 : 1, tapped(b));
    return b;
  }

  @Test
  void aTriggerThatCannotBePaidIsNotAsked() {
    List<String> asked = asked(vendor(true, true));
    assertEquals(1, asked.size(), asked.toString());
    assertTrue(
        asked.get(0).startsWith(VENDOR + "At the beginning of combat on your turn, you may pay"),
        asked.get(0));
    assertEquals(List.of(), asked(vendor(true, false)));
    // And the answer is no.
    Board broke = new Board(true);
    broke.yours("Spellbook Vendor");
    combatBegins(broke);
    WrappedAbility unpaid = (WrappedAbility) broke.game.getStack().peekAbility();
    assertFalse(broke.<Boolean>ask(p -> p.confirmTrigger(unpaid)));
    assertEquals(List.of(VENDOR), asked(vendor(false, true)));
    assertEquals(List.of(VENDOR), asked(vendor(false, false)));
    // Without a cost there is nothing that could not be paid.
    Board free = new Board(true);
    free.yours("Soul's Attendant");
    free.enters("Grizzly Bears");
    free.stackTriggers();
    free.ask(
        p -> {
          free.game.getStack().resolveStack();
          return null;
        },
        "#1");
    assertEquals(1, asked(free).size(), free.text());
    assertTrue(asked(free).get(0).contains(": Whenever another creature enters"), free.text());
  }

  /**
   * The titles of both questions about a trigger of a Nova Hellkite that is put where the call
   * says, on a board where the opponent has two creatures.
   */
  private static List<String> about(Function<Board, Card> place) {
    Board b = new Board(true);
    b.theirs("Grizzly Bears");
    b.theirs("Hill Giant");
    Card kite = b.nowhere(b.you, "Nova Hellkite");
    Trigger t =
        kite.getTriggers().stream()
            .filter(x -> x.getMode() == TriggerType.ChangesZone)
            .findFirst()
            .get();
    Card there = place.apply(b);
    SpellAbility sa = t.ensureAbility().copy(there, b.you, false);
    sa.setTrigger(t);
    sa.setOptionalTrigger(true);
    b.ask(p -> p.askTargets(sa), "#0");
    b.ask(p -> p.confirmTrigger(new WrappedAbility(t, sa, b.you)), "#1");
    return asked(b);
  }

  /** The titles of both questions about a trigger of an effect that another card made. */
  private static List<String> fromEffect(Function<Board, Card> source) {
    Board b = new Board(true);
    b.theirs("Grizzly Bears");
    b.theirs("Hill Giant");
    Card effect =
        SpellAbilityEffect.createEffect(
            null, source.apply(b), b.you, "Kite Effect", null, b.game.getNextTimestamp());
    b.you.getZone(ZoneType.Command).add(effect);
    return bothTitles(b, effect, "EFFECTSOURCE deals 1 damage.");
  }

  /** The same for a trigger that another card lent to a creature of yours. */
  private static List<String> fromLender(Function<Board, Card> lender) {
    Board b = new Board(true);
    b.theirs("Grizzly Bears");
    b.theirs("Hill Giant");
    Card lent = lender.apply(b);
    return bothTitles(b, b.yours("Llanowar Elves"), "ORIGINALHOST deals 1 damage.", lent);
  }

  private static List<String> bothTitles(Board b, Card host, String text, Card... lender) {
    String script =
        "Mode$ ChangesZone | Origin$ Any | Destination$ Battlefield | ValidCard$ Card.Self"
            + " | TriggerDescription$ ";
    Trigger t = TriggerHandler.parseTrigger(script + text, host, false);
    for (Card c : lender) t.setCardState(c.getCurrentState());
    SpellAbility sa =
        AbilityFactory.getAbility("DB$ DealDamage | ValidTgts$ Creature | NumDmg$ 1", host);
    sa.setActivatingPlayer(b.you);
    sa.setTrigger(t);
    sa.setOptionalTrigger(true);
    b.ask(p -> p.askTargets(sa), "#0");
    b.ask(p -> p.confirmTrigger(new WrappedAbility(t, sa, b.you)), "#1");
    return asked(b);
  }

  @Test
  void titlesKeepHiddenCards() {
    String name = "Nova Hellkite";
    List<String> told =
        List.of("TARGET for Nova Hellkite: " + KITE, "Use trigger? Nova Hellkite: " + KITE);
    assertEquals(told, about(b -> b.yours(name)));
    assertEquals(told, about(b -> b.theirs(name)));
    assertEquals(told, about(b -> b.inHand(name)));
    assertEquals(told, about(b -> b.theirExile(name)));
    List<Function<Board, Card>> hidden =
        List.of(
            b -> b.theirHand(name),
            b -> b.theirLibrary(name),
            b -> b.yourLibrary(name),
            b -> b.faceDown(b.theirs(name)),
            b -> b.faceDown(b.theirExile(name)));
    for (Function<Board, Card> place : hidden) {
      List<String> got = about(place);
      assertEquals(2, got.size(), got.toString());
      for (String title : got) assertTrue(title.endsWith(": "), title);
    }
    // The text of a trigger can name a second card.
    String named = "Nova Hellkite deals 1 damage.";
    for (var from :
        List.<Function<Function<Board, Card>, List<String>>>of(
            PersonTest::fromEffect, PersonTest::fromLender)) {
      List<String> seen = from.apply(b -> b.theirGraveyard(name));
      assertEquals(2, seen.size(), seen.toString());
      for (String title : seen) assertTrue(title.endsWith(": " + named), title);
      // An old copy of a card has no zone of its own that hides it: the card as it is now does.
      List<Function<Board, Card>> also = new ArrayList<>(hidden);
      also.add(b -> CardCopyService.getLKICopy(b.theirHand(name)));
      for (Function<Board, Card> place : also) {
        List<String> got = from.apply(place);
        assertEquals(2, got.size(), got.toString());
        for (String title : got) assertTrue(title.endsWith(": "), title);
      }
    }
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

  private static final List<String> LIBRARY =
      List.of(
          "Mountain",
          "Shock",
          "Grizzly Bears",
          "Forest",
          "Island",
          "Counterspell",
          "Swamp",
          "Pacifism",
          "Plains",
          "Soul Warden");

  /** A game about to begin: Ada has twenty cards and seven of them in hand, as has the other. */
  private static Board opening(String format, boolean person) {
    // The same shuffles on every run.
    MyRandom.setRandom(new Random(1));
    // Named inside the call: Forge's formats need what Board loads first.
    Board b = new Board(GameType.valueOf(format), person, "Ada");
    for (int i = 0; i < 20; i++) b.yourLibrary(LIBRARY.get(i % LIBRARY.size()));
    for (int i = 0; i < 3; i++) b.theirHand("Forest");
    for (int i = 0; i < 4; i++) b.theirHand("Grizzly Bears");
    b.you.drawCards(7);
    return b;
  }

  /** Runs Forge's own mulligans with these answers, every one of which is asked for. */
  private static void mulligans(Board b, String... answers) {
    b.ask(
        p -> {
          new MulliganService(b.you).perform();
          return null;
        },
        answers);
    assertEquals(List.of(), List.copyOf(b.seat.in), b.text());
  }

  /** The title of each question, with the list of cards left off. */
  private static List<String> titles(Board b) {
    List<String> r = new ArrayList<>();
    for (int i = 0; i < b.views().size(); i++)
      r.add(str(question(b, i), "title").replaceFirst(" \\|.*", ""));
    return r;
  }

  private static String keep(int bottom) {
    return "KEEP? (on the play) bottom " + bottom;
  }

  private static final String BOTTOM = "BOTTOM after mulligan";

  private static List<String> names(Iterable<Card> cards) {
    List<String> r = new ArrayList<>();
    for (Card c : cards) r.add(c.getName() + " " + c.getId());
    return r;
  }

  private static List<String> hand(Board b) {
    return names(b.you.getCardsIn(ZoneType.Hand));
  }

  private static List<String> library(Board b) {
    return names(b.you.getCardsIn(ZoneType.Library));
  }

  /** The cards of a question's choices, as names(). */
  private static List<String> offered(Board b, int i) {
    return choices(b, i).stream()
        .map(c -> str(map(c.get("card")), "name") + " " + num(map(c.get("card")), "id"))
        .toList();
  }

  private static List<String> shownHand(Board b, int i) {
    return list(view(b, i), "hand").stream()
        .map(SeatText::map)
        .map(c -> str(c, "name") + " " + num(c, "id"))
        .toList();
  }

  private static String log(Board b) {
    return Duel.log(b.game);
  }

  @Test
  void keepComesBeforeTheBottom() {
    Board b = opening("Constructed", true);
    mulligans(b, "no", "no", "yes", "#0;#1");
    assertEquals(List.of(keep(0), keep(1), keep(2), BOTTOM), titles(b));
    for (int i = 0; i < 3; i++) {
      assertEquals(7, shownHand(b, i).size(), b.views().get(i));
      // The text lists the same seven.
      String names =
          shownHand(b, i).stream()
              .map(c -> c.replaceFirst(" \\d+$", ", "))
              .reduce("", String::concat);
      assertTrue(str(question(b, i), "title").endsWith(" | " + names), b.views().get(i));
    }
    assertEquals(2, num(question(b, 3), "min"));
    assertEquals(2, num(question(b, 3), "max"));
    assertEquals(shownHand(b, 3), offered(b, 3));
    assertEquals(7, offered(b, 3).size());
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void thePickedCardsGoToTheBottom() {
    Board b = opening("Constructed", true);
    mulligans(b, "no", "no", "yes", "#4;#1");
    List<String> seven = offered(b, 3);
    List<String> under = List.of(seven.get(4), seven.get(1));
    assertEquals(under, library(b).subList(13, 15));
    assertEquals(seven.stream().filter(c -> !under.contains(c)).toList(), hand(b));
    assertTrue(log(b).contains("Ada has kept a hand of 5 cards"), log(b));
    assertTrue(log(b).contains("Ada has mulliganed down to 7 cards"), log(b));
    // What anyone may read names no card of the hand or of the bottom.
    for (String name : LIBRARY) assertFalse(log(b).contains(name), log(b));
    // Forge puts a pilot's picks there in the same order.
    Board pilot = opening("Constructed", false);
    mulligans(pilot, "no", "#0", "no", "#4;#1", "yes");
    List<String> theirs = offered(pilot, 3);
    assertEquals(List.of(theirs.get(4), theirs.get(1)), library(pilot).subList(13, 15));
  }

  /** A card named twice would be one card, and the hand one too big. */
  @Test
  void aCardNamedTwiceIsAskedAgain() throws Exception {
    Board b = opening("Constructed", true);
    // One answer for each question, because an error drops what is queued.
    b.talk(
        p -> {
          new MulliganService(b.you).perform();
          return null;
        },
        "no",
        "no",
        "yes",
        "#2;#2",
        "#2;#3");
    assertEquals(List.of(keep(0), keep(1), keep(2), BOTTOM, BOTTOM), titles(b));
    assertTrue(b.text().contains("!! need each one once"), b.text());
    assertEquals(5, hand(b).size());
    assertEquals(15, library(b).size());
    SeatText.check(b.text(), b.views(), "");
  }

  @Test
  void theLastMulliganLeavesNoHand() {
    Board b = opening("Constructed", true);
    mulligans(b, "no", "no", "no", "no", "no", "no", "no");
    assertEquals(List.of(keep(0), keep(1), keep(2), keep(3), keep(4), keep(5), keep(6)), titles(b));
    assertEquals(List.of(), hand(b));
    assertEquals(20, library(b).size());
    assertTrue(log(b).contains("Ada has kept a hand of 0 cards"), log(b));
    Board six = opening("Constructed", true);
    mulligans(six, "no", "no", "no", "no", "no", "no", "yes", "#0;#1;#2;#3;#4;#5");
    assertEquals(BOTTOM, titles(six).get(7));
    assertEquals(6, num(question(six, 7), "min"));
    assertEquals(List.of(offered(six, 7).get(6)), hand(six));
    assertEquals(19, library(six).size());
  }

  @Test
  void theFreeMulliganInBrawl() {
    Board one = opening("Brawl", true);
    mulligans(one, "no", "yes");
    assertEquals(List.of(keep(0), keep(0)), titles(one));
    assertEquals(7, hand(one).size());
    Board two = opening("Brawl", true);
    mulligans(two, "no", "no", "yes", "#0");
    assertEquals(List.of(keep(0), keep(0), keep(1), BOTTOM), titles(two));
    assertEquals(1, num(question(two, 3), "min"));
    assertEquals(6, hand(two).size());
    Board eight = opening("Brawl", true);
    mulligans(eight, "no", "no", "no", "no", "no", "no", "no", "no");
    assertEquals(
        List.of(keep(0), keep(0), keep(1), keep(2), keep(3), keep(4), keep(5), keep(6)),
        titles(eight));
    assertEquals(List.of(), hand(eight));
    assertEquals(20, library(eight).size());
  }

  @Test
  void noFreeMulliganInCommander() {
    Board b = opening("Commander", true);
    mulligans(b, "no", "yes", "#0");
    assertEquals(List.of(keep(0), keep(1), BOTTOM), titles(b));
    assertEquals(1, num(question(b, 2), "min"));
    assertEquals(6, hand(b).size());
  }

  @Test
  void aPilotsMulliganIsAsBefore() {
    Board b = opening("Constructed", false);
    mulligans(b, "no", "#0", "no", "#0;#1", "yes");
    assertEquals(
        """
? KEEP? (on the play) bottom 0 | Mountain, Shock, Grizzly Bears, Forest, Island, Counterspell, Swamp,   [choose 1]
    #0 yes
    #1 no
  > no
? BOTTOM after mulligan  [choose 1]
    #0 Island (Hand) id5
    #1 Pacifism (Hand) id18
    #2 Mountain (Hand) id1
    #3 Counterspell (Hand) id16
    #4 Shock (Hand) id12
    #5 Forest (Hand) id14
    #6 Soul Warden 1/1 (Hand) id20
  > #0
  | Mulligan: Ada has mulliganed down to 6 cards.
? KEEP? (on the play) bottom 0 | Pacifism, Mountain, Counterspell, Shock, Forest, Soul Warden,   [choose 1]
    #0 yes
    #1 no
  > no
? BOTTOM after mulligan  [choose 2]
    #0 Plains (Hand) id9
    #1 Forest (Hand) id14
    #2 Mountain (Hand) id11
    #3 Soul Warden 1/1 (Hand) id10
    #4 Counterspell (Hand) id6
    #5 Plains (Hand) id19
    #6 Grizzly Bears 2/2 (Hand) id3
  > #0;#1
  | Mulligan: Ada has mulliganed down to 5 cards.
? KEEP? (on the play) bottom 0 | Mountain, Soul Warden, Counterspell, Plains, Grizzly Bears,   [choose 1]
    #0 yes
    #1 no
  > yes
""",
        b.text());
  }

  /** Asked for all seven, then about an empty hand. A card named twice counts once. */
  @Test
  void aPilotsOddMulligansAreAsBefore() {
    Board b = opening("Constructed", false);
    String all = "#0";
    List<String> answers = new ArrayList<>();
    for (int n = 1; n <= 7; n++) {
      answers.add("no");
      answers.add(all);
      if (n < 7) all += ";#" + n;
    }
    answers.add("yes");
    mulligans(b, answers.toArray(new String[0]));
    assertEquals(keep(0), titles(b).getLast());
    assertEquals(BOTTOM, titles(b).get(titles(b).size() - 2));
    assertEquals(15, titles(b).size());
    Board twice = opening("Constructed", false);
    mulligans(twice, "no", "#0", "no", "#2;#2", "yes");
    assertEquals(6, hand(twice).size());
  }

  private static Map<String, Object> view(Board b, int i) {
    return map(Json.read(b.views().get(i)));
  }

  private static Map<String, Object> question(Board b, int i) {
    return map(view(b, i).get("question"));
  }

  // ---- cards that say something cannot be cast or activated
  /** A permanent of theirs, with the card it names if it names one. */
  private static Card forbids(Board b, String card, String named) {
    Card c = b.theirs(card);
    c.addNamedCard(named);
    b.game.getAction().checkStaticAbilities();
    return c;
  }

  private static void leaves(Board b, Card c) {
    b.them.getZone(ZoneType.Battlefield).remove(c);
    b.game.getAction().checkStaticAbilities();
  }

  /** What the seat is offered: the kind of each line and the card. */
  private static Set<String> menu(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return choices(b, b.views().size() - 1).stream()
        .filter(c -> c.get("card") != null)
        .map(c -> str(c, "kind") + " " + str(map(c.get("card")), "name"))
        .collect(Collectors.toCollection(TreeSet::new));
  }

  /**
   * With this card of theirs, exactly these lines of the board are gone, for a person and for a
   * pilot, and they are back when the card has left.
   */
  private static void forbidden(String card, String named, Consumer<Board> setUp, String... gone) {
    for (boolean person : new boolean[] {false, true}) {
      Board b = new Board(person);
      setUp.accept(b);
      Set<String> all = menu(b);
      assertTrue(all.containsAll(List.of(gone)), all.toString());
      Card c = forbids(b, card, named);
      Set<String> left = new TreeSet<>(all);
      left.removeAll(List.of(gone));
      assertEquals(left, menu(b), person ? "person" : "pilot");
      leaves(b, c);
      assertEquals(all, menu(b));
    }
  }

  private static void stonesAndSorcerers(Board b) {
    b.yours("Mind Stone");
    b.yours("Prodigal Sorcerer");
    lands(b, 2, "Forest");
  }

  @Test
  void pithingNeedleStopsAllButMana() {
    forbidden(
        "Pithing Needle", "Mind Stone", PersonTest::stonesAndSorcerers, "activate Mind Stone");
  }

  @Test
  void sorcerousSpyglassStopsAllButMana() {
    forbidden(
        "Sorcerous Spyglass", "Mind Stone", PersonTest::stonesAndSorcerers, "activate Mind Stone");
  }

  @Test
  void phyrexianRevokerStopsManaToo() {
    forbidden(
        "Phyrexian Revoker",
        "Mind Stone",
        PersonTest::stonesAndSorcerers,
        "activate Mind Stone",
        "tap Mind Stone");
  }

  @Test
  void collectorOupheStopsArtifacts() {
    forbidden(
        "Collector Ouphe",
        "",
        PersonTest::stonesAndSorcerers,
        "activate Mind Stone",
        "tap Mind Stone");
  }

  @Test
  void petrifiedHamletLeavesTheMana() {
    forbidden(
        "Petrified Hamlet",
        "Mutavault",
        b -> {
          b.yours("Mutavault");
          lands(b, 2, "Forest");
          b.yours("Prodigal Sorcerer");
        },
        "activate Mutavault");
  }

  @Test
  void aForbiddenSourceDoesNotPay() {
    forbidden(
        "Collector Ouphe",
        "",
        b -> {
          b.yours("Sol Ring");
          b.inHand("Mind Stone");
        },
        "cast Mind Stone",
        "tap Sol Ring");
  }

  private static void bearsAndElves(Board b) {
    lands(b, 3, "Forest");
    b.inHand("Grizzly Bears");
    b.inHand("Elvish Mystic");
  }

  @Test
  void meddlingMageStopsTheNamedSpell() {
    forbidden("Meddling Mage", "Grizzly Bears", PersonTest::bearsAndElves, "cast Grizzly Bears");
  }

  @Test
  void theNameOfAnAdventureStopsOnlyTheAdventure() {
    for (boolean person : new boolean[] {false, true}) {
      Board b = new Board(person);
      lands(b, 3, "Mountain");
      b.inHand("Bonecrusher Giant");
      b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
      List<String> both = costs(b);
      assertEquals(List.of("{1}{R}", "{2}{R}"), both.stream().sorted().toList());
      forbids(b, "Meddling Mage", "Stomp");
      b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
      assertEquals(List.of("{2}{R}"), costs(b));
    }
  }

  /** The costs of the spells in the last question. */
  private static List<String> costs(Board b) {
    return choices(b, b.views().size() - 1).stream()
        .filter(c -> str(c, "kind").equals("cast"))
        .map(c -> str(c, "cost"))
        .toList();
  }

  @Test
  void voidWinnowerStopsTheirOpponentOnly() {
    forbidden("Void Winnower", "", PersonTest::bearsAndElves, "cast Grizzly Bears");
    Board yours = new Board();
    bearsAndElves(yours);
    yours.yours("Void Winnower");
    assertTrue(menu(yours).contains("cast Grizzly Bears"));
  }

  @Test
  void drannithMagistrateLeavesTheHand() {
    forbidden(
        "Drannith Magistrate",
        "",
        b -> {
          lands(b, 4, "Island");
          b.inHand("Opt");
          b.yourGraveyard("Think Twice");
        },
        "cast Think Twice");
  }

  /** Each line with its cost, so that the ways to cast one card are told apart. */
  private static List<String> ways(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return choices(b, b.views().size() - 1).stream()
        .filter(c -> c.get("card") != null)
        .map(c -> str(c, "kind") + " " + str(map(c.get("card")), "name") + " " + c.get("cost"))
        .sorted()
        .toList();
  }

  @Test
  void aCardThatForbidsNothingHereTakesNothing() {
    for (boolean person : new boolean[] {false, true}) {
      Board b = new Board(GameType.Commander, person);
      lands(b, 6, "City of Brass");
      b.yours("Mind Stone");
      for (String name : List.of("Bonecrusher Giant", "Mulldrifter", "Burst Lightning", "Island"))
        b.inHand(name);
      b.yourGraveyard("Think Twice");
      b.commander(b.you, "Torbran, Thane of Red Fell");
      List<String> all = ways(b);
      for (String line :
          List.of(
              "cast Bonecrusher Giant {1}{R}",
              "cast Bonecrusher Giant {2}{R}",
              "cast Mulldrifter {2}{U}",
              "cast Mulldrifter {4}{U}",
              "cast Think Twice {2}{U}",
              "cast Torbran, Thane of Red Fell {1}{R}{R}{R}",
              "play Island ",
              "activate Mind Stone {T}, {1}, Sacrifice CARDNAME"))
        assertTrue(all.stream().anyMatch(l -> l.startsWith(line)), line + " in " + all);
      // Nothing is named that the board has, nothing was cast, and it is their seat's own turn.
      for (String card :
          List.of(
              "Pithing Needle",
              "Phyrexian Revoker",
              "Meddling Mage",
              "Rule of Law",
              "Teferi, Time Raveler",
              "Lavinia, Azorius Renegade")) {
        Card c = forbids(b, card, "Ornithopter");
        assertEquals(all, ways(b), card);
        leaves(b, c);
      }
    }
  }

  @Test
  void theXThatIsChosenIsTheXThatIsPaid() {
    for (boolean person : new boolean[] {false, true}) {
      Board b = new Board(person);
      lands(b, 5, "Island");
      b.inHand("Mind Spring");
      for (int i = 0; i < 4; i++) b.yourLibrary("Forest");
      // X plus two has to be odd, so the second number on the list is three.
      forbids(b, "Void Winnower", "");
      SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "#0").get(0);
      assertNull(sa.getXManaCostPaid(), "asking changes no X");
      b.ask(p -> p.playChosenSpellAbility(sa), "#1");
      b.game.getStack().resolveStack();
      assertEquals(3, b.you.getCardsIn(ZoneType.Hand).size(), person ? "person" : "pilot");
    }
  }

  @Test
  void aPilotIsNotOfferedThePlainSpellEither() {
    Board b = new Board();
    lands(b, 9, "Mountain");
    b.inHand("Burst Lightning");
    forbids(b, "Meddling Mage", "Burst Lightning");
    assertEquals(Set.of("tap Mountain"), menu(b));
  }

  @Test
  void aCheckThatFailsTakesNothingAwayAndSaysNothing() {
    for (boolean person : new boolean[] {false, true}) {
      List<Board> boards = new ArrayList<>();
      List<List<String>> lines = new ArrayList<>();
      for (boolean broken : new boolean[] {false, true}) {
        Board b = new Board(person);
        lands(b, 9, "Mountain");
        b.inHand("Burst Lightning");
        Card mage = forbids(b, "Meddling Mage", broken ? "Burst Lightning" : "Ornithopter");
        // A limit that is no number: Forge throws when it reads it for the named card.
        if (broken)
          for (StaticAbility st : mage.getStaticAbilities())
            st.putParam("NumLimitEachTurn", "none");
        lines.add(ways(b));
        boards.add(b);
      }
      assertEquals(lines.get(0), lines.get(1));
      assertEquals(2, lines.get(1).stream().filter(l -> l.startsWith("cast ")).count());
      assertEquals(boards.get(0).text(), boards.get(1).text());
    }
  }

  /** The numbers offered for X. */
  private static List<String> xs(Board b) {
    SpellAbility sa = b.ask(p -> p.chooseSpellAbilityToPlay(), "#0").get(0);
    b.ask(p -> p.playChosenSpellAbility(sa), "none", "none");
    for (int i = b.views().size() - 1; ; i--)
      if (str(question(b, i), "title").startsWith("X for "))
        return choices(b, i).stream().map(c -> str(c, "label")).toList();
  }

  @Test
  void onlyAnXThatMayBeCast() {
    // Their opponents cast nothing with an even mana value: X plus one for Blaze.
    Board b = new Board(true);
    lands(b, 5, "Mountain");
    b.inHand("Blaze");
    forbids(b, "Void Winnower", "");
    assertEquals(List.of("0", "2", "4"), xs(b));
    // X plus two, so zero is not one of them, and the spell is still there.
    Board odd = new Board(true);
    lands(odd, 5, "Island");
    odd.inHand("Mind Spring");
    forbids(odd, "Void Winnower", "");
    assertEquals(List.of("1", "3"), xs(odd));
    // The only X that may be cast costs more than there is, so the spell is not offered.
    Board poor = new Board(true);
    lands(poor, 2, "Island");
    poor.inHand("Mind Spring");
    forbids(poor, "Void Winnower", "");
    assertEquals(Set.of("tap Island"), menu(poor));
  }

  @Test
  void anEffectDoesNotCastWhatIsForbidden() {
    Board b = new Board(true);
    lands(b, 5, "Mountain");
    SpellAbility free = fromAnEffect(b, "Burst Lightning");
    forbids(b, "Meddling Mage", "Burst Lightning");
    b.ask(p -> p.playSaFromPlayEffect(free), "none", "#1");
    assertEquals(List.of(), b.views());
    assertEquals(20, b.them.getLife());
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

  private static void switches(ClaudeController.Seat seat, boolean on) throws Exception {
    assertEquals(
        "{\"fullControl\":" + on + "}\n",
        seat.requestView(List.of("control " + (on ? "on" : "off")), 0));
  }

  private static void libraries(Board b) {
    for (int i = 0; i < 4; i++) {
      b.yourLibrary("Wastes");
      b.theirLibrary("Wastes");
    }
  }

  /** Where a question came: whose turn, which step, and whose spell is on top. */
  private static String where(Map<String, Object> view) {
    List<?> stack = (List<?>) view.getOrDefault("stack", List.of());
    return (Boolean.TRUE.equals(view.get("yourTurn")) ? "mine " : "theirs ")
        + view.get("phase")
        + (stack.isEmpty() ? "" : " on " + SeatText.map(stack.get(0)).get("by"));
  }

  /** Their turn and then yours, with their Juggernaut that attacks, and nothing in your hand. */
  private static List<String> twoTurns(boolean full) throws Exception {
    Board b = new Board(true);
    libraries(b);
    b.theirs("Juggernaut");
    if (full) switches(b.seat, true);
    List<String> asked = new ArrayList<>();
    b.begin(PhaseType.END_OF_TURN, true);
    b.play(
        () -> b.at(PhaseType.CLEANUP, true) && b.game.getPhaseHandler().getTurn() == 5,
        (seat, view) -> {
          asked.add(where(view));
          return "pass";
        });
    return asked;
  }

  private static List<String> steps(String whose, String... steps) {
    return Stream.of(steps).map(s -> whose + " " + s).toList();
  }

  @Test
  void fullControlAsksAtEveryStep() throws Exception {
    List<String> every = new ArrayList<>();
    every.addAll(
        steps(
            "theirs",
            "UPKEEP",
            "DRAW",
            "MAIN1",
            "COMBAT_BEGIN",
            "COMBAT_DECLARE_ATTACKERS",
            "COMBAT_DECLARE_BLOCKERS",
            "COMBAT_DAMAGE",
            "COMBAT_END",
            "MAIN2",
            "END_OF_TURN"));
    every.addAll(
        steps(
            "mine",
            "UPKEEP",
            "DRAW",
            "MAIN1",
            "COMBAT_BEGIN",
            "COMBAT_DECLARE_ATTACKERS",
            "COMBAT_END",
            "MAIN2",
            "END_OF_TURN"));
    assertEquals(every, twoTurns(true));
    assertEquals(steps("mine", "MAIN1", "MAIN2"), twoTurns(false));

    // A spell in their upkeep, and a question with it on the stack.
    Board b = new Board(true);
    libraries(b);
    b.yours("Mountain");
    b.inHand("Shock");
    switches(b.seat, true);
    List<String> asked = new ArrayList<>(), answers = new ArrayList<>();
    answers.add("cast Shock");
    answers.add("Them");
    b.begin(PhaseType.END_OF_TURN, true);
    b.play(
        () -> b.at(PhaseType.DRAW, false),
        (seat, view) -> {
          asked.add(where(view));
          return answers.isEmpty() ? "pass" : answers.remove(0);
        });
    // The second is for the target.
    assertEquals(
        List.of("theirs UPKEEP", "theirs UPKEEP", "theirs UPKEEP on You", "theirs UPKEEP"),
        asked,
        b.text());
    assertEquals(18, b.them.getLife(), b.text());
  }

  /** The call that asks for priority, which must return without a question. */
  private static void notAsked(Board b) throws Exception {
    int before = b.seat.prompts;
    assertNull(b.start(p -> p.chooseSpellAbilityToPlay()).get(5, TimeUnit.SECONDS), b.text());
    assertEquals(before, b.seat.prompts, b.text());
  }

  /** The call that asks for priority, answered with this. */
  private static void asked(Board b, String answer) throws Exception {
    var result = b.start(p -> p.chooseSpellAbilityToPlay());
    b.seat.requestView(List.of(), 5_000);
    b.seat.requestView(List.of("D" + b.seat.prompts, answer), 0);
    assertNull(result.get(5, TimeUnit.SECONDS), b.text());
  }

  @Test
  void fullControlOnAndOff() throws Exception {
    Board b = new Board(true);
    // With no question: at once, and it counts from the next point at which the person could act.
    b.step(PhaseType.UPKEEP, false);
    notAsked(b);
    switches(b.seat, true);
    var result = b.start(p -> p.chooseSpellAbilityToPlay());
    String open = b.seat.requestView(List.of(), 5_000);
    assertTrue(open.contains("\"fullControl\":true"), open);
    // With a question open: it stays, with its number, and takes its answer.
    switches(b.seat, false);
    switches(b.seat, true);
    assertTrue(b.seat.waiting);
    assertEquals(1, b.seat.prompts);
    assertTrue(b.seat.in.isEmpty());
    assertFalse(result.isDone());
    switches(b.seat, false);
    b.seat.requestView(List.of("D1", "pass"), 0);
    assertNull(result.get(5, TimeUnit.SECONDS));
    notAsked(b);
    // What is queued keeps its place.
    b.seat.in.addAll(List.of("view", "pass"));
    switches(b.seat, true);
    assertEquals(List.of("view", "pass"), List.copyOf(b.seat.in));
    b.seat.in.clear();

    // Pass until my turn skips, also with the question of an own spell, until your turn.
    asked(b, "next");
    b.step(PhaseType.DRAW, false);
    notAsked(b);
    b.step(PhaseType.END_OF_TURN, false);
    notAsked(b);
    b.step(PhaseType.UPKEEP, true);
    asked(b, "pass");
    // Next on your turn skips the rest of the step, and End turn the rest of the turn.
    asked(b, "next");
    notAsked(b);
    b.step(PhaseType.DRAW, true);
    asked(b, "turn");
    b.step(PhaseType.MAIN1, true);
    notAsked(b);
    b.step(PhaseType.END_OF_TURN, true);
    notAsked(b);
    b.step(PhaseType.UPKEEP, false);
    asked(b, "pass");

    // Nobody but a person has the switch.
    Board pilot = new Board(false);
    String refused = pilot.seat.requestView(List.of("control on"), 0);
    assertTrue(refused.startsWith("{\"rejected\""), refused);
    assertFalse(pilot.seat.fullControl);
  }

  /** What one game tells the person in their seat, with your full control on or off. */
  private static List<String> toldToThem(boolean full, List<String> yours) throws Exception {
    forge.util.MyRandom.setRandom(new Random(7));
    Board b = Board.twoPeople();
    libraries(b);
    b.yours("Mountain");
    b.inHand("Shock");
    b.theirs("Grizzly Bears");
    b.theirHand("Island");
    if (full) switches(b.seat, true);
    List<String> told = new ArrayList<>();
    boolean[] shocked = {false};
    b.begin(PhaseType.END_OF_TURN, false);
    b.play(
        () -> b.at(PhaseType.CLEANUP, false) && b.game.getPhaseHandler().getTurn() > 4,
        (seat, view) -> {
          Map<String, Object> question = SeatText.map(view.get("question"));
          if (seat == b.theirSeat) {
            told.add(seat.views.get(seat.views.size() - 1));
            told.add(Duel.spectate(b.game));
          } else {
            yours.add(where(view));
            if ("TARGET".equals(String.valueOf(question.get("title")).split(" ")[0])) return "Them";
          }
          if (!"priority".equals(question.get("kind"))) return "none";
          List<?> choices = (List<?>) question.get("choices");
          for (Object o : choices) {
            Map<String, Object> c = SeatText.map(o);
            if (seat == b.theirSeat && "play".equals(c.get("kind"))) return (String) c.get("id");
            if (seat == b.seat && "cast".equals(c.get("kind")) && !shocked[0]) {
              shocked[0] = view.get("phase").equals("MAIN1");
              if (shocked[0]) return (String) c.get("id");
            }
          }
          return choices.stream().anyMatch(o -> "ok".equals(SeatText.map(o).get("id")))
              ? "ok"
              : "pass";
        });
    assertEquals(18, b.them.getLife(), b.text());
    told.add(Duel.log(b.game));
    return told;
  }

  @Test
  void nobodyIsToldAboutFullControl() throws Exception {
    List<String> without = new ArrayList<>(), with = new ArrayList<>();
    List<String> off = toldToThem(false, without), on = toldToThem(true, with);
    assertTrue(with.size() > without.size(), "full control asked no more: " + with);
    assertTrue(off.size() > 5, "they were hardly asked: " + off);
    assertEquals(off, on);
    assertFalse(String.join("", on).contains("fullControl"));
  }

  // ---- a person picks what pays a cost (spec 096)
  /** Takes the line whose label has these words. */
  private static SpellAbility line(Board b, String words) {
    return b.ask(p -> p.chooseSpellAbilityToPlay(), words).get(0);
  }

  /** Casts or uses it, with these answers to what is asked. */
  private static void pay(Board b, SpellAbility sa, String... answers) {
    b.ask(p -> p.playChosenSpellAbility(sa), answers);
  }

  /** The same, one answer to each question, for answers that are refused. */
  private static void talkPay(Board b, SpellAbility sa, String... answers) throws Exception {
    b.talk(p -> p.playChosenSpellAbility(sa), answers);
  }

  private static List<String> costQuestions(Board b) {
    return asked(b).stream().filter(t -> t.startsWith("COST ")).toList();
  }

  private static List<Card> zone(Board b, ZoneType zone) {
    return List.copyOf(b.you.getCardsIn(zone));
  }

  private static List<String> titles(Iterable<Card> cards) {
    List<String> r = new ArrayList<>();
    for (Card c : cards) r.add(c.getName());
    return r;
  }

  private static boolean there(Board b, ZoneType zone, Card c) {
    return b.you.getCardsIn(zone).stream().anyMatch(x -> x.getId() == c.getId());
  }

  /** A Fountainport, two lands for its {2}, and Fish of which the last is new. */
  private static List<Card> fountainport(Board b, int fish) {
    b.yours("Fountainport");
    lands(b, 2, "Wastes");
    List<Card> r = new ArrayList<>();
    for (int i = 0; i < fish; i++) r.add(b.token("u_1_1_fish"));
    r.get(r.size() - 1).setSickness(true);
    b.yourLibrary("Wastes");
    return r;
  }

  @Test
  void whichTokenToSacrifice() {
    Board b = new Board(true);
    List<Card> fish = fountainport(b, 3);
    SpellAbility sa = line(b, "Draw a card");
    pay(b, sa, "id" + fish.get(2).getId());
    assertEquals(List.of("COST for Fountainport: sacrifice 1 token"), costQuestions(b), b.text());
    assertFalse(there(b, ZoneType.Battlefield, fish.get(2)));
    assertTrue(there(b, ZoneType.Battlefield, fish.get(0)));
    assertTrue(there(b, ZoneType.Battlefield, fish.get(1)));
    assertEquals(3, tapped(b), "the Fountainport and the two lands");
  }

  /** Deadly Cover-Up in hand, five Swamps, and this graveyard. The line with evidence. */
  private static SpellAbility coverUp(Board b, String... graveyard) {
    lands(b, 5, "Swamp");
    b.inHand("Deadly Cover-Up");
    for (String name : graveyard) b.yourGraveyard(name);
    b.theirGraveyard("Hill Giant");
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    String id =
        choices(b, b.views().size() - 1).stream()
            .filter(c -> str(c, "text").contains("Collect evidence"))
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow(() -> new AssertionError(b.text()));
    return line(b, id);
  }

  private static final String[] YARD = {"Hill Giant", "Grizzly Bears", "Shock", "Mountain"};

  @Test
  void evidenceIsPicked() throws Exception {
    Board b = new Board(true);
    SpellAbility sa = coverUp(b, YARD);
    int from = b.views().size();
    // 5 is too little, 6 is enough.
    talkPay(b, sa, "Hill Giant;Shock", "Hill Giant;Grizzly Bears");
    assertEquals(
        List.of(
            "COST for Deadly Cover-Up: collect evidence 6",
            "COST for Deadly Cover-Up: collect evidence 6"),
        costQuestions(b),
        b.text());
    Map<String, Object> q = question(b, from);
    assertEquals(6, num(q, "total"), q.toString());
    assertEquals(1, num(q, "min"));
    assertEquals(4, num(q, "max"));
    assertEquals(
        List.of("Hill Giant 4", "Grizzly Bears 2", "Shock 1", "Mountain 0"),
        choices(b, from).stream()
            .map(c -> str(map(c.get("card")), "name") + " " + str(c, "text"))
            .toList());
    assertEquals(List.of("Shock", "Mountain"), titles(zone(b, ZoneType.Graveyard)));
    assertEquals(List.of("Hill Giant", "Grizzly Bears"), titles(zone(b, ZoneType.Exile)));
    // The evidence counts as collected: a card of theirs is exiled.
    b.ask(
        p -> {
          b.game.getStack().resolveStack();
          return null;
        },
        "#0");
    assertEquals(List.of("Hill Giant"), titles(b.them.getCardsIn(ZoneType.Exile)), b.text());

    // 7 is enough too, and a land counts for nothing.
    Board more = new Board(true);
    SpellAbility seven = coverUp(more, YARD);
    pay(more, seven, "Hill Giant;Grizzly Bears;Shock");
    assertEquals(List.of("Mountain"), titles(zone(more, ZoneType.Graveyard)), more.text());
    assertEquals(3, zone(more, ZoneType.Exile).size());
  }

  /** What one row of the table asks, and what was picked pays. */
  private static String row(Board b, String label, String... answers) {
    SpellAbility sa = line(b, label);
    pay(b, sa, answers);
    List<String> asked = costQuestions(b);
    assertFalse(asked.isEmpty(), label + "\n" + b.text());
    return asked.get(0);
  }

  @Test
  void everyKindOfCostIsAsked() {
    // Sacrifice.
    Board b = new Board(true);
    lands(b, 1, "Swamp");
    Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
    b.inHand("Village Rites");
    assertEquals(
        "COST for Village Rites: sacrifice 1 creature",
        row(b, "cast Village Rites", "id" + giant.getId()));
    assertTrue(there(b, ZoneType.Graveyard, giant), b.text());
    assertTrue(there(b, ZoneType.Battlefield, bears));

    // Exile from the hand.
    b = new Board(true);
    b.inHand("Unmask");
    Card ritual = b.inHand("Dark Ritual"), duress = b.inHand("Duress");
    assertEquals(
        "COST for Unmask: exile 1 black card from your hand",
        row(b, "Exile a Card.Black", "Them", "Duress"));
    assertTrue(there(b, ZoneType.Exile, duress), b.text());
    assertTrue(there(b, ZoneType.Hand, ritual));

    // Exile from the graveyard.
    b = new Board(true);
    b.yours("Grim Lavamancer");
    lands(b, 1, "Mountain");
    for (String name : List.of("Shock", "Mountain", "Duress")) b.yourGraveyard(name);
    assertEquals(
        "COST for Grim Lavamancer: exile 2 cards from your graveyard",
        row(b, "activate Grim Lavamancer", "Them", "Shock;Duress"));
    assertEquals(List.of("Mountain"), titles(zone(b, ZoneType.Graveyard)), b.text());

    // Exile from the battlefield.
    b = new Board(true);
    b.yours("Altar of Bhaal");
    lands(b, 3, "Swamp");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    b.yourGraveyard("Shivan Dragon");
    assertEquals(
        "COST for Altar of Bhaal: exile 1 creature you control",
        row(b, "activate Altar of Bhaal", "Shivan", "id" + giant.getId()));
    assertTrue(there(b, ZoneType.Exile, giant), b.text());
    assertTrue(there(b, ZoneType.Battlefield, bears));

    // Tap.
    b = new Board(true);
    b.yours("Diversionary Tactics");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    Card elves = b.yours("Llanowar Elves");
    b.theirs("Juggernaut");
    assertEquals(
        "COST for Diversionary Tactics: tap 2 untapped creatures you control",
        row(b, "activate Diversionary Tactics", "Juggernaut", "Hill Giant;Llanowar Elves"));
    assertTrue(giant.isTapped() && elves.isTapped() && !bears.isTapped(), b.text());

    // Untap.
    b = new Board(true);
    b.yours("Halo Fountain");
    lands(b, 1, "Plains");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    bears.setTapped(true);
    giant.setTapped(true);
    assertEquals(
        "COST for Halo Fountain: untap 1 tapped creature you control",
        row(b, "Citizen", "id" + giant.getId()));
    assertTrue(!giant.isTapped() && bears.isTapped(), b.text());

    // Return to the hand.
    b = new Board(true);
    b.yours("Quirion Ranger");
    Card one = b.yours("Forest"), two = b.yours("Forest");
    one.setTapped(true);
    assertEquals(
        "COST for Quirion Ranger: return 1 Forest you control to your hand",
        row(b, "activate Quirion Ranger", "Quirion", "id" + one.getId()));
    assertTrue(there(b, ZoneType.Hand, one), b.text());
    assertTrue(there(b, ZoneType.Battlefield, two));

    // Put into the library.
    b = new Board(true);
    b.yours("Leashling");
    Card shock = b.inHand("Shock");
    bears = b.inHand("Grizzly Bears");
    assertEquals(
        "COST for Leashling: put 1 card from your hand into your library",
        row(b, "activate Leashling", "Grizzly Bears"));
    assertTrue(there(b, ZoneType.Library, bears), b.text());
    assertTrue(there(b, ZoneType.Hand, shock));

    // Reveal and behold.
    b = new Board(true);
    lands(b, 2, "Island");
    b.inHand("Dispelling Exhale");
    b.inHand("Shivan Dragon");
    b.inHand("Nova Hellkite");
    b.theyCast("Shock", b.you);
    b.ask(p -> p.chooseSpellAbilityToPlay(), "ok");
    String beholds =
        choices(b, b.views().size() - 1).stream()
            .filter(c -> str(c, "text").contains("Behold"))
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow();
    assertEquals(
        "COST for Dispelling Exhale: behold 1 Dragon", row(b, beholds, "Shock", "Nova Hellkite"));

    // Counters from among permanents, one for each counter.
    b = new Board(true);
    b.yours("Novijen Sages");
    lands(b, 1, "Wastes");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    bears.addCounterInternal(CounterEnumType.P1P1, 2, b.you, false, null, null);
    giant.addCounterInternal(CounterEnumType.P1P1, 2, b.you, false, null, null);
    b.yourLibrary("Wastes");
    b.yourLibrary("Wastes");
    assertEquals(
        "COST for Novijen Sages: remove 1 +1/+1 counter",
        row(b, "activate Novijen Sages", "id" + giant.getId(), "id" + bears.getId()));
    assertEquals(1, bears.getCounters(CounterEnumType.P1P1), b.text());
    assertEquals(1, giant.getCounters(CounterEnumType.P1P1));
    assertEquals(2, costQuestions(b).size());

    // Counters from one permanent.
    b = new Board(true);
    b.yours("Bolrac-Clan Crusher");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    bears.addCounterInternal(CounterEnumType.P1P1, 1, b.you, false, null, null);
    giant.addCounterInternal(CounterEnumType.P1P1, 1, b.you, false, null, null);
    assertEquals(
        "COST for Bolrac-Clan Crusher: remove 1 +1/+1 counter",
        row(b, "activate Bolrac-Clan Crusher", "Them", "id" + giant.getId()));
    assertEquals(0, giant.getCounters(CounterEnumType.P1P1), b.text());
    assertEquals(1, bears.getCounters(CounterEnumType.P1P1));

    // Crew.
    b = new Board(true);
    b.yours("Heart of Kiran");
    bears = b.yours("Grizzly Bears");
    giant = b.yours("Hill Giant");
    elves = b.yours("Llanowar Elves");
    SpellAbility crew = line(b, "activate Heart of Kiran");
    int from = b.views().size();
    pay(b, crew, "Hill Giant");
    assertEquals(
        List.of("COST for Heart of Kiran: tap creatures with total power 3"), costQuestions(b));
    assertEquals(3, num(question(b, from), "total"), b.text());
    assertEquals(
        List.of("2", "3", "1"), choices(b, from).stream().map(c -> str(c, "text")).toList());
    assertTrue(giant.isTapped() && !bears.isTapped() && !elves.isTapped(), b.text());
  }

  /** All of the board that a cost could change. */
  private static String everything(Board b) {
    StringBuilder r = new StringBuilder("life " + b.you.getLife() + " " + b.them.getLife());
    for (ZoneType zone :
        List.of(
            ZoneType.Battlefield,
            ZoneType.Hand,
            ZoneType.Graveyard,
            ZoneType.Exile,
            ZoneType.Stack))
      for (Card c : b.game.getCardsIn(zone))
        r.append(
            "\n"
                + zone
                + " "
                + c.getId()
                + " "
                + c.getName()
                + (c.isTapped() ? " tapped " : " ")
                + c.getCounters());
    r.append("\nstack " + b.game.getStack().size() + " pool " + b.you.getManaPool().totalMana());
    return r.toString();
  }

  @Test
  void noneTakesTheCostBack() {
    // Three parts, of which two are answered and have a second choice.
    Board b = new Board(true);
    b.yours("Demon's Herald");
    lands(b, 3, "Swamp");
    for (String name :
        List.of(
            "Wind Drake",
            "Cloud Sprite",
            "Walking Corpse",
            "Typhoid Rats",
            "Raging Goblin",
            "Goblin Piker")) b.yours(name);
    b.yourLibrary("Wastes");
    String before = everything(b);
    SpellAbility sa = line(b, "activate Demon's Herald");
    pay(b, sa, "Wind Drake", "Typhoid Rats", "none");
    assertEquals(3, costQuestions(b).size(), b.text());
    assertEquals(before, everything(b), b.text());
    assertFalse(b.text().contains("!!"), b.text());
    assertNotNull(line(b, "activate Demon's Herald"));

    // A spell goes back to its place in the hand, and is offered again.
    b = new Board(true);
    lands(b, 1, "Swamp");
    b.yours("Grizzly Bears");
    b.yours("Hill Giant");
    b.inHand("Shock");
    b.inHand("Village Rites");
    b.inHand("Duress");
    before = everything(b);
    SpellAbility rites = line(b, "cast Village Rites");
    pay(b, rites, "none");
    assertEquals(before, everything(b), b.text());
    assertFalse(b.text().contains("!!"), b.text());
    pay(b, line(b, "cast Village Rites"), "Hill Giant");
    assertEquals(1, b.game.getStack().size(), b.text());

    // X and then the cost, with the life it would take.
    b = new Board(true);
    b.inHand("Unmask");
    b.inHand("Dark Ritual");
    b.inHand("Duress");
    b.yourGraveyard("Shock");
    before = everything(b);
    SpellAbility unmask = line(b, "Exile a Card.Black");
    pay(b, unmask, "Them", "none");
    assertEquals(before, everything(b), b.text());
    assertNotNull(line(b, "Exile a Card.Black"));
  }

  @Test
  void noQuestionWithoutAChoice() {
    Board b = new Board(true);
    List<Card> fish = fountainport(b, 1);
    pay(b, line(b, "Draw a card"));
    assertEquals(List.of(), costQuestions(b), b.text());
    assertFalse(there(b, ZoneType.Battlefield, fish.get(0)));

    // A blue and black creature is the only blue one, so it is not asked for as a black one.
    b = new Board(true);
    b.yours("Demon's Herald");
    lands(b, 3, "Swamp");
    Card both = b.yours("Baleful Strix"), red = b.yours("Raging Goblin");
    Card herald = b.game.getCardsIn(ZoneType.Battlefield).get(0);
    b.yourLibrary("Wastes");
    pay(b, line(b, "activate Demon's Herald"));
    assertEquals(List.of(), costQuestions(b), b.text());
    // The Herald is black, is tapped, and is then sacrificed as the black one.
    for (Card c : List.of(both, herald, red)) assertTrue(there(b, ZoneType.Graveyard, c), b.text());

    // All cards together are the only way to reach the total.
    b = new Board(true);
    pay(b, coverUp(b, "Hill Giant", "Grizzly Bears"));
    assertEquals(List.of(), costQuestions(b), b.text());
    assertEquals(2, zone(b, ZoneType.Exile).size(), b.text());
    // With a land too, one card can stay.
    b = new Board(true);
    pay(b, coverUp(b, "Hill Giant", "Grizzly Bears", "Mountain"), "Hill Giant;Grizzly Bears");
    assertEquals(1, costQuestions(b).size(), b.text());
    assertEquals(List.of("Mountain"), titles(zone(b, ZoneType.Graveyard)));
    noExtraQuestionWithoutAChoice();
  }

  /** Spec 114: offered all the same, and cast without it. */
  private static void noExtraQuestionWithoutAChoice() {
    // No creature to sacrifice, one only for two to tap, and no mana over for the rest.
    record Case(String spell, String land, int lands, String creature, String... targets) {}
    for (Case x :
        List.of(
            new Case("Rob the Archives", "Mountain", 2, null),
            new Case("Burn Trail", "Mountain", 4, "Raging Goblin", "Them"),
            new Case("Manifold Mouse", "Mountain", 3, null),
            new Case("Ultramarines Honour Guard", "Plains", 5, null),
            new Case("Everflowing Chalice", "Wastes", 1, null),
            new Case("Ob Nixilis, the Adversary", "Swamp Mountain", 2, null))) {
      Board b = new Board(true);
      for (String land : x.land().split(" ")) lands(b, x.lands(), land);
      if (x.creature() != null) b.yours(x.creature());
      Card card = b.inHand(x.spell());
      SpellAbility sa = line(b, "cast " + x.spell());
      assertEquals(List.of(), extraQuestions(b), "only looked at\n" + b.text());
      pay(b, sa, x.targets());
      assertEquals(List.of(), extraQuestions(b), b.text());
      assertTrue(there(b, ZoneType.Stack, card), x.spell() + "\n" + b.text());
    }
    // Harmonize with nothing to tap.
    Board b = new Board(true);
    lands(b, 5, "Island");
    Card stories = b.yourGraveyard("Winternight Stories");
    pay(b, harmonizing(b));
    assertEquals(List.of(), extraQuestions(b), b.text());
    assertTrue(there(b, ZoneType.Stack, stories), b.text());
    assertEquals(5, tapped(b));
  }

  /** Crypt Lurker enters: "you may sacrifice a creature or discard a creature card". */
  private static void resolveTriggers(Board b, String... answers) {
    b.stackTriggers();
    b.ask(
        p -> {
          b.game.getStack().resolveStack();
          return null;
        },
        answers);
  }

  @Test
  void costsWhileSomethingResolves() throws Exception {
    // Paid so that an effect happens: none is not to pay.
    for (String answer : List.of("Hill Giant", "none")) {
      Board b = new Board(true);
      b.yourLibrary("Wastes");
      Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
      SpellAbility draw =
          AbilityFactory.getAbility(
              "DB$ Draw | UnlessCost$ Sac<1/Creature> | UnlessPayer$ You | UnlessSwitched$ True",
              bears);
      draw.setActivatingPlayer(b.you);
      b.ask(
          p -> {
            forge.game.ability.AbilityUtils.resolve(draw);
            return null;
          },
          "yes",
          answer);
      assertEquals(1, costQuestions(b).size(), b.text());
      boolean paid = !answer.equals("none");
      assertEquals(paid ? 1 : 0, zone(b, ZoneType.Hand).size(), b.text());
      assertEquals(!paid, there(b, ZoneType.Battlefield, giant));
      assertFalse(b.text().contains("!!"), b.text());
    }
    // The cost of a trigger that may be paid, and one that must.
    for (boolean mandatory : new boolean[] {false, true}) {
      Board b = new Board(true);
      Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
      SpellAbility gain =
          AbilityFactory.getAbility(
              "AB$ GainLife | Cost$ "
                  + (mandatory ? "Mandatory " : "")
                  + "Sac<1/Creature> | LifeAmount$ 3",
              bears);
      gain.setActivatingPlayer(b.you);
      Consumer<String[]> play =
          answers -> {
            try {
              b.talk(
                  p -> {
                    p.playSpellAbilityNoStack(gain, false);
                    return null;
                  },
                  answers);
            } catch (Exception e) {
              throw new AssertionError(b.text(), e);
            }
          };
      if (mandatory) play.accept(new String[] {"none", "Hill Giant"});
      else play.accept(new String[] {"none"});
      assertEquals(mandatory ? 23 : 20, b.you.getLife(), b.text());
      assertEquals(mandatory ? 2 : 1, costQuestions(b).size(), b.text());
      assertEquals(!mandatory, there(b, ZoneType.Battlefield, giant));
    }
    // A spell that an effect casts.
    for (String answer : List.of("Hill Giant", "none")) {
      Board b = new Board(true);
      lands(b, 1, "Swamp");
      b.yours("Grizzly Bears");
      Card giant = b.yours("Hill Giant");
      SpellAbility free = fromAnEffect(b, "Village Rites");
      Card rites = free.getHostCard();
      boolean[] cast = new boolean[1];
      b.ask(
          p -> {
            cast[0] = p.playSaFromPlayEffect(free);
            return null;
          },
          answer);
      boolean paid = !answer.equals("none");
      assertEquals(paid, cast[0], b.text());
      assertEquals(paid ? 1 : 0, b.game.getStack().size(), b.text());
      assertEquals(!paid, there(b, ZoneType.Exile, rites), b.text());
      assertEquals(!paid, there(b, ZoneType.Battlefield, giant));
    }
  }

  @Test
  void xThatIsNotMana() {
    Board b = new Board(true);
    lands(b, 1, "Swamp");
    lands(b, 2, "Mountain");
    Card bears = b.theirs("Grizzly Bears"), giant = b.theirs("Hill Giant");
    b.inHand("Fire Covenant");
    SpellAbility sa = line(b, "cast Fire Covenant");
    int from = b.views().size();
    pay(b, sa, "5", "Grizzly Bears;Hill Giant", "2");
    assertEquals("X for Fire Covenant", str(question(b, from), "title"), b.text());
    assertEquals(0, num(question(b, from), "min"));
    List<String> offered = choices(b, from).stream().map(c -> str(c, "label")).toList();
    assertEquals("0", offered.get(0));
    assertEquals("20", offered.get(offered.size() - 1), "up to the life there is");
    assertEquals(15, b.you.getLife(), b.text());
    b.game.getStack().resolveStack();
    b.game.getAction().checkStateEffects(true);
    assertFalse(b.them.getCardsIn(ZoneType.Battlefield).contains(bears), b.text());
    assertFalse(b.them.getCardsIn(ZoneType.Battlefield).contains(giant), b.text());
  }

  /**
   * What a pilot and Forge's AI give up: the ids that are left of the Fish and of the graveyard.
   */
  private static String othersPay(boolean theirs) {
    MyRandom.setRandom(new Random(3));
    Board b = new Board(false);
    List<Card> fish = fountainport(b, 3);
    SpellAbility sa = line(b, "Draw a card");
    pay(b, sa);
    assertEquals(List.of(), costQuestions(b), b.text());
    StringBuilder r = new StringBuilder();
    for (Card c : fish) r.append(there(b, ZoneType.Battlefield, c) ? "1" : "0");
    // A card with evidence, and Forge's AI that pays for it.
    Board other = new Board(false);
    lands(other, 5, "Swamp");
    SpellAbility cover;
    if (theirs) {
      for (String name : YARD) other.theirGraveyard(name);
      Card card = other.theirHand("Deadly Cover-Up");
      for (int i = 0; i < 5; i++) other.theirs("Swamp");
      cover =
          GameActionUtil.addOptionalCosts(
              card.getFirstSpellAbility(),
              GameActionUtil.getOptionalCostValues(card.getFirstSpellAbility()));
      cover.setActivatingPlayer(other.them);
      other.them.getController().playChosenSpellAbility(cover);
      r.append(" " + titles(other.them.getCardsIn(ZoneType.Graveyard)));
    } else {
      other.inHand("Deadly Cover-Up");
      for (String name : YARD) other.yourGraveyard(name);
      // The one with evidence is the first line.
      cover = line(other, "cast Deadly Cover-Up");
      pay(other, cover);
      assertEquals(List.of(), costQuestions(other), other.text());
      r.append(" " + titles(zone(other, ZoneType.Graveyard)));
    }
    return r.toString();
  }

  @Test
  void othersPayAsBefore() {
    // What the table did before this spec.
    assertEquals("110 []", othersPay(false));
    assertEquals("110 []", othersPay(true));
    // A pilot is asked for no X that is not mana, and gets no list of what is closed.
    Board b = new Board(false);
    lands(b, 1, "Swamp");
    lands(b, 2, "Mountain");
    b.theirs("Grizzly Bears");
    b.inHand("Fire Covenant");
    SpellAbility sa = line(b, "cast Fire Covenant");
    pay(b, sa, "none");
    assertFalse(asked(b).stream().anyMatch(t -> t.startsWith("X ")), b.text());
    assertEquals(20, b.you.getLife());
    assertFalse(b.views().get(0).contains("closed"));
    // A model that casts through an effect is asked nothing either.
    Board cast = new Board(false);
    lands(cast, 1, "Swamp");
    cast.yours("Grizzly Bears");
    cast.yours("Hill Giant");
    SpellAbility free = fromAnEffect(cast, "Village Rites");
    cast.ask(p -> p.playSaFromPlayEffect(free));
    assertEquals(List.of(), costQuestions(cast), cast.text());
    assertEquals(1, cast.game.getStack().size(), cast.text());

    // Nor while something resolves.
    for (boolean theirs : new boolean[] {false, true}) {
      Board c = new Board(false);
      forge.game.player.Player payer = theirs ? c.them : c.you;
      Card bears = theirs ? c.theirs("Grizzly Bears") : c.yours("Grizzly Bears");
      Card giant = theirs ? c.theirs("Hill Giant") : c.yours("Hill Giant");
      c.yourLibrary("Wastes");
      c.theirLibrary("Wastes");
      SpellAbility draw =
          AbilityFactory.getAbility(
              "DB$ Draw | UnlessCost$ Sac<1/Creature> | UnlessPayer$ You | UnlessSwitched$ True",
              bears);
      draw.setActivatingPlayer(payer);
      Function<ClaudeController, Boolean> resolve =
          p -> {
            forge.game.ability.AbilityUtils.resolve(draw);
            return true;
          };
      if (theirs) resolve.apply(null);
      else c.ask(resolve::apply, "yes");
      assertEquals(List.of(), costQuestions(c), c.text());
      // A model gives up what Forge's AI picks, and Forge's AI does what it did.
      assertEquals(1, payer.getCardsIn(ZoneType.Hand).size(), c.text());
      assertFalse(payer.getCardsIn(ZoneType.Battlefield).contains(bears), c.text());
      assertTrue(payer.getCardsIn(ZoneType.Battlefield).contains(giant), c.text());
    }
  }

  /**
   * What the other player is told: their view, and their picture without what the app takes out.
   */
  private static String toThem(Board b) {
    String view =
        SeatView.of(
                (ClaudeController) b.them.getController(),
                0,
                List.of(),
                new SeatView.Question("priority", "", 1, 1, List.of()))
            .json();
    Map<String, Object> picture = map(Json.read(Duel.spectate(b.game)));
    picture.remove("cards");
    map(((List<?>) picture.get("players")).get(0)).put("hand", "hidden");
    return view + "\n" + picture + "\n" + Duel.log(b.game).lines().filter(OpenLog::open).toList();
  }

  /**
   * What they are told before, during and after the question of each cost, with these in your hand:
   * of a spell from the hand, of one from the graveyard and of an ability.
   */
  private static List<String> toThemWhileYouPay(String answer, String... hand) throws Exception {
    Board b = Board.twoPeople();
    b.yours("Leashling");
    lands(b, 3, "Swamp");
    lands(b, 2, "Mountain");
    b.inHand("Unmask");
    Card pick = null;
    for (String name : hand) pick = b.inHand(name);
    b.yourGraveyard("Helbrute");
    b.yourGraveyard("Hill Giant");
    b.yourGraveyard("Grizzly Bears");
    List<String> r = new ArrayList<>();
    // Spells have left their places while they are asked. Unmask asks for a player first.
    for (String spell : List.of("Exile a Card.Black", "cast Helbrute")) {
      SpellAbility sa = line(b, spell);
      String before = toThem(b);
      List<String> during = new ArrayList<>();
      b.talkAlong(
          p -> p.playChosenSpellAbility(sa),
          () -> during.add(toThem(b)),
          spell.startsWith("cast") ? new String[] {"none"} : new String[] {"Them", "none"});
      assertEquals(before, during.get(during.size() - 1), spell + "\n" + b.text());
      assertEquals(before, toThem(b), spell + "\n" + b.text());
      r.add(before);
    }
    SpellAbility sa = line(b, "activate Leashling");
    r.add(toThem(b));
    b.talkAfter(
        p -> p.playChosenSpellAbility(sa),
        () -> r.add(toThem(b)),
        answer.equals("none") ? answer : "id" + pick.getId());
    r.add(toThem(b));
    assertEquals(List.of(), b.theirSeat.views, "they are asked nothing");
    assertEquals("", b.theirSeat.all.toString(), "and told nothing");
    return r;
  }

  @Test
  void theCostQuestionStaysHidden() throws Exception {
    for (String answer : List.of("none", "pay")) {
      List<String> one = toThemWhileYouPay(answer, "Dark Ritual", "Duress"),
          other = toThemWhileYouPay(answer, "Doom Blade", "Thoughtseize");
      assertEquals(5, one.size());
      assertEquals(one, other);
      // The ability: before and during, and after where nothing was paid.
      assertEquals(one.get(2), one.get(3));
      if (answer.equals("none")) assertEquals(one.get(2), one.get(4));
      for (String name : List.of("Dark Ritual", "Duress", "Unmask"))
        assertFalse(String.join("", one).contains(name), name);
    }
  }

  @Test
  void theBoardStaysStillFromTheTargetOn() throws Exception {
    for (String answer : List.of("none", "id")) {
      for (String name : List.of("Fling", "Bone Splinters", "Goblin Grenade")) {
        Board b = Board.twoPeople();
        lands(b, 2, "Swamp");
        lands(b, 2, "Mountain");
        Card bears = b.theirs("Grizzly Bears");
        Card goblin = b.yours("Raging Goblin");
        b.yours("Goblin Piker");
        b.inHand(name);
        SpellAbility sa = line(b, "cast " + name);
        String before = toThem(b);
        List<String> during = new ArrayList<>();
        String target = name.equals("Bone Splinters") ? "id" + bears.getId() : "Them";
        String cost = answer.equals("none") ? answer : "id" + goblin.getId();
        b.talkAlong(p -> p.playChosenSpellAbility(sa), () -> during.add(toThem(b)), target, cost);
        // The target and the cost.
        assertEquals(List.of(before, before), during, name + "\n" + b.text());
        assertEquals(answer.equals("none"), before.equals(toThem(b)), name + "\n" + b.text());
        assertNull(b.pilot.held, name);
      }
    }
    // A spell that asks nothing.
    Board b = Board.twoPeople();
    lands(b, 1, "Mountain");
    b.inHand("Shock");
    String before = toThem(b);
    pay(b, line(b, "cast Shock"), "Them");
    assertNotEquals(before, toThem(b), b.text());
    assertNull(b.pilot.held);
  }

  @Test
  void theOneWhoIsAskedMeanwhileSeesTheBoardAsItIs() throws Exception {
    Board b = Board.twoPeople();
    lands(b, 1, "Swamp");
    b.yours("Grizzly Bears");
    b.yours("Hill Giant");
    b.inHand("Village Rites");
    SpellAbility sa = line(b, "cast Village Rites");
    String before = toThem(b);
    ClaudeController them = (ClaudeController) b.them.getController();
    List<String> theirs = new ArrayList<>(), after = new ArrayList<>();
    b.talkAlong(
        p -> p.playChosenSpellAbility(sa),
        () -> {
          // Their own question, in the middle of the payment.
          var asked = java.util.concurrent.CompletableFuture.supplyAsync(() -> them.yesNo("Now?"));
          try {
            b.theirSeat.request(List.of(), 10_000);
            theirs.add(toThem(b));
            b.theirSeat.request(List.of("D" + b.theirSeat.prompts, "yes"), 0);
          } catch (InterruptedException e) {
            throw new AssertionError(e);
          }
          asked.join();
          after.add(toThem(b));
        },
        "none");
    assertNotEquals(before, theirs.get(0), b.text());
    assertEquals(before, after.get(0), b.text());
  }

  @Test
  void nothingIsPaidWhereTheManaNeedsWhatWasPicked() {
    Board b = new Board(true);
    Card one = b.token("c_a_treasure_sac"), two = b.token("c_a_treasure_sac");
    Card bears = b.yours("Grizzly Bears");
    Card dispute = b.inHand("Deadly Dispute");
    b.yourLibrary("Wastes");
    b.yourLibrary("Wastes");
    String before = everything(b);
    // The other Treasure makes only one of the two mana.
    pay(b, line(b, "cast Deadly Dispute"), "id" + one.getId());
    assertTrue(b.text().contains("!! The game could not pay this."), b.text());
    assertEquals(before, everything(b), b.text());
    assertTrue(there(b, ZoneType.Battlefield, one) && there(b, ZoneType.Battlefield, two));
    assertEquals(0, b.you.getManaPool().totalMana());
    pay(b, line(b, "cast Deadly Dispute"), "id" + bears.getId());
    assertTrue(there(b, ZoneType.Graveyard, bears), b.text());
    assertTrue(there(b, ZoneType.Stack, dispute), b.text());

    // Taken without a question, the source is not left tapped.
    b = new Board(true);
    Card port = b.yours("Fountainport");
    b.yours("Wastes");
    Card treasure = b.token("c_a_treasure_sac");
    b.yourLibrary("Wastes");
    pay(b, line(b, "Draw a card"));
    assertFalse(port.isTapped(), b.text());
    assertTrue(there(b, ZoneType.Battlefield, treasure), b.text());
    assertNotNull(line(b, "Draw a card"));

    // Nothing is tapped, so nothing triggers on it.
    b = new Board(true);
    port = b.yours("Fountainport");
    b.yours("Wastes");
    treasure = b.token("c_a_treasure_sac");
    b.token("u_1_1_fish");
    b.theirs("Blight").attachToEntity(port, null, true);
    b.game.getTriggerHandler().resetActiveTriggers();
    pay(b, line(b, "Draw a card"), "id" + treasure.getId());
    b.stackTriggers();
    assertEquals(0, b.game.getStack().size(), b.text());
  }

  @Test
  void whatCannotBePaidIsSaid() {
    Board b = new Board(true);
    lands(b, 5, "Swamp");
    Card cover = b.inHand("Deadly Cover-Up");
    b.yourGraveyard("Hill Giant");
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    assertEquals(
        List.of(
            Map.of(
                "card",
                SeatView.number(cover),
                "text",
                "Collect evidence 6: your graveyard has only 4.")),
        list(question(b, 0), "closed").stream()
            .map(SeatText::map)
            .map(c -> Map.of("card", num(c, "card"), "text", str(c, "text")))
            .toList(),
        b.text());
  }

  @Test
  void whatIsTappedForACostMayBeGivenUpForIt() {
    // The only Desert pays with itself.
    Board b = new Board(true);
    Card ruins = b.yours("Ramunap Ruins");
    lands(b, 4, "Mountain");
    pay(b, line(b, "activate Ramunap Ruins"));
    assertTrue(there(b, ZoneType.Graveyard, ruins), b.text());
    assertEquals(1, b.game.getStack().size(), b.text());
    // Among other Deserts it is one of the choices.
    b = new Board(true);
    ruins = b.yours("Ramunap Ruins");
    Card one = b.yours("Desert"), two = b.yours("Desert");
    lands(b, 4, "Mountain");
    SpellAbility sa = line(b, "activate Ramunap Ruins");
    int from = b.views().size();
    pay(b, sa, "id" + ruins.getId());
    assertEquals(3, choices(b, from).size(), b.text());
    assertTrue(there(b, ZoneType.Graveyard, ruins), b.text());
    assertTrue(there(b, ZoneType.Battlefield, one) && there(b, ZoneType.Battlefield, two));
    // A cost that names the card itself.
    b = new Board(true);
    Card tools = b.yours("Wickersmith's Tools");
    tools.addCounterInternal(CounterEnumType.CHARGE, 2, b.you, false, null, null);
    lands(b, 5, "Wastes");
    pay(b, line(b, "activate Wickersmith's Tools"));
    assertTrue(there(b, ZoneType.Graveyard, tools), b.text());
  }

  /** The numbers that are offered for X when this is cast or used, and then not taken. */
  private static List<String> xs(Board b, String label) {
    SpellAbility sa = line(b, label);
    int from = b.views().size();
    pay(b, sa, "none");
    return choices(b, from).stream().map(c -> str(c, "label")).toList();
  }

  @Test
  void xIsOnlyWhatCanBePaid() {
    // The spell lies in the graveyard that its cost exiles from, and is not there to be exiled.
    Board b = new Board(true);
    lands(b, 3, "Island");
    lands(b, 2, "Mountain");
    b.yourGraveyard("Summons of Saruman");
    for (String name : List.of("Shock", "Duress", "Mountain")) b.yourGraveyard(name);
    assertEquals(List.of("0", "1", "2", "3"), xs(b, "cast Summons of Saruman"), b.text());
    // The card says up to three.
    b = new Board(true);
    b.yours("Baba Lysaga, Night Witch");
    lands(b, 5, "Swamp");
    assertEquals(List.of("0", "1", "2", "3"), xs(b, "activate Baba Lysaga"), b.text());
    // The card says at least one, and it is one of the artifacts that it may sacrifice.
    b = new Board(true);
    b.yours("Radiant Lotus");
    b.yours("Ornithopter");
    assertEquals(List.of("1", "2"), xs(b, "activate Radiant Lotus"), b.text());
  }

  @Test
  void aCostThatForgeRefusesPaysNothing() {
    Board b = new Board(true);
    b.yours("Fountainport");
    b.yours("Wastes");
    Card treasure = b.token("c_a_treasure_sac");
    b.token("u_1_1_fish");
    b.yourLibrary("Wastes");
    String before = everything(b);
    // The mana needs the Treasure too.
    pay(b, line(b, "Draw a card"), "id" + treasure.getId());
    assertTrue(b.text().contains("!! The game could not pay this."), b.text());
    assertEquals(before, everything(b), b.text());
    assertNotNull(line(b, "Draw a card"));
  }

  /** A sacrifice whose words Forge cannot say. */
  private static final class Broken extends CostSacrifice {
    Broken() {
      super("1", "Creature", null);
    }

    @Override
    public String getDescriptiveType() {
      throw new IllegalStateException("no words");
    }
  }

  @Test
  void aCreatureToBeSacrificedMayTapForManaFirst() {
    // The Drum taps the only creature for the mana, and it is then sacrificed, which is allowed.
    Board b = new Board(true);
    b.yours("Springleaf Drum");
    Card bears = b.yours("Grizzly Bears");
    Card rites = b.inHand("Village Rites");
    pay(b, line(b, "cast Village Rites"));
    assertTrue(there(b, ZoneType.Graveyard, bears), b.text());
    assertTrue(there(b, ZoneType.Stack, rites), b.text());
  }

  @Test
  void aCreatureTappedForACostPaysNoManaAsWell() {
    for (String[] creatures :
        new String[][] {{"Raging Goblin"}, {"Grizzly Bears", "Hill Giant", "Raging Goblin"}}) {
      Board b = new Board(true);
      b.yours("Volrath's Gardens");
      b.yours("Springleaf Drum");
      b.yours("Swamp");
      List<Card> all = Arrays.stream(creatures).map(b::yours).toList();
      // The weakest is what the Drum would take first, and it is what is picked.
      Card goblin = all.get(all.size() - 1);
      pay(b, line(b, "activate Volrath"), "id" + goblin.getId());
      long tapped = all.stream().filter(Card::isTapped).count();
      assertEquals(all.size() == 1 ? 0 : 2, tapped, b.text());
      assertEquals(all.size() == 1 ? 0 : 1, b.game.getStack().size(), b.text());
    }
  }

  @Test
  void goingBackGivesNothingOfAnEarlierUse() {
    // What paid the first use, what is there for the second, whether the first has resolved, and
    // whether the second is refused where it would be taken back.
    record Use(String first, String second, boolean resolved, boolean refused) {}
    for (Use use :
        List.of(
            new Use("Wastes", "Wastes", true, false),
            new Use("c_a_treasure_sac", "c_a_treasure_sac", true, false),
            new Use("Wastes", "Wastes", false, false),
            new Use("Wastes", "c_a_treasure_sac", true, true))) {
      Board b = new Board(true);
      // So that they are asked while their own ability is on the stack.
      b.seat.fullControl = true;
      b.yours("Claws of Gix");
      Card one = b.yours("Ornithopter");
      b.yours("Ornithopter");
      Function<String, Card> source = name -> name.equals("Wastes") ? b.yours(name) : b.token(name);
      source.apply(use.first());
      pay(b, line(b, "activate Claws of Gix"), "id" + one.getId());
      if (use.resolved()) b.game.getStack().resolveStack();
      Card second = source.apply(use.second());
      String before = everything(b) + " pool " + b.you.getManaPool().totalMana();
      pay(b, line(b, "activate Claws of Gix"), use.refused() ? "id" + second.getId() : "none");
      assertEquals(use.refused(), b.text().contains("!! The game could not pay this."), b.text());
      assertEquals(before, everything(b) + " pool " + b.you.getManaPool().totalMana(), use + "");
    }
  }

  @Test
  void costsGoOnAfterAnError() {
    Board b = new Board(true);
    b.yours("Grizzly Bears");
    Card giant = b.yours("Hill Giant");
    SpellAbility gain = AbilityFactory.getAbility("AB$ GainLife | Cost$ 0 | LifeAmount$ 3", giant);
    gain.setActivatingPlayer(b.you);
    gain.getPayCosts().add(new Cost("0", false));
    gain.getPayCosts().getCostParts().add(new Broken());
    b.ask(
        p -> {
          p.playSpellAbilityNoStack(gain, false);
          return null;
        });
    assertEquals(23, b.you.getLife(), b.text());
    assertEquals(1, b.you.getCreaturesInPlay().size(), "Forge has chosen");
    assertEquals(List.of(), costQuestions(b), b.text());
    assertTrue(b.text().contains("(could not work out a cost of Hill Giant)"), b.text());
  }

  /** None of these names in what the other player is told, now. */
  private static void assertUnseen(Board b, List<String> names, String when) {
    String told = toThem(b);
    for (String name : names) assertFalse(told.contains(name), when + ": " + name + " in " + told);
  }

  /** The names that the person who is asked gets with whole cards. */
  private static List<String> offered(Map<String, Object> view) {
    Map<String, Object> texts = map(view.get("cards"));
    return list(map(view.get("question")), "choices").stream()
        .map(c -> map(map(c).get("card")))
        .map(
            c -> {
              assertFalse(str(c, "type").isEmpty(), c.toString());
              assertTrue(texts.containsKey(str(c, "name")), c.toString());
              return str(c, "name");
            })
        .toList();
  }

  @Test
  void cardsToChooseFromStayHidden() throws Exception {
    // The two of the question, the first one first, and what is picked.
    record Case(String what, List<String> top, String answer, List<String> gone) {}
    for (Case each :
        List.of(
            new Case(
                "surveil", List.of("Serra Angel", "Shivan Dragon"), "#1", List.of("Shivan Dragon")),
            new Case("surveil", List.of("Serra Angel", "Shivan Dragon"), "none", List.of()),
            new Case("scry", List.of("Serra Angel"), "#0", List.of()),
            new Case("consult", List.of("Serra Angel", "Shivan Dragon"), "#0", List.of()))) {
      Board b = Board.twoPeople();
      b.yours("Island");
      b.yours("Wastes");
      for (String name : each.top()) b.yourLibrary(name);
      List<String> hidden = new ArrayList<>(each.top());
      assertUnseen(b, hidden, "before");
      Card host = b.nowhere(b.you, "Consult the Star Charts");
      SpellAbility sa =
          switch (each.what()) {
            case "surveil" -> AbilityFactory.getAbility("DB$ Surveil | Amount$ 2", host);
            case "scry" -> AbilityFactory.getAbility("DB$ Scry | ScryNum$ 1", host);
            default -> host.getFirstSpellAbility();
          };
      sa.setActivatingPlayer(b.you);
      List<String> asked = new ArrayList<>();
      b.talkAlong(
          p -> {
            sa.resolve();
            return null;
          },
          () -> {
            asked.addAll(offered(map(Json.read(b.views().get(b.views().size() - 1)))));
            assertUnseen(b, hidden, each.what() + " during");
          },
          each.answer());
      assertEquals(each.top(), asked, each.what());
      hidden.removeAll(each.gone());
      assertUnseen(b, hidden, each.what() + " after");
      for (String name : each.gone()) assertTrue(toThem(b).contains(name), toThem(b));
    }
  }

  /** Puts a spell or ability of yours on the stack, aimed at these. */
  private static SpellAbility youCast(Board b, SpellAbility sa, GameObject... targets) {
    sa.setActivatingPlayer(b.you);
    for (GameObject t : targets) sa.getTargets().add(t);
    b.game.getStack().add(sa);
    return sa;
  }

  private static SpellAbility yourSpell(Board b, String name, GameObject... targets) {
    Card c = b.nowhere(b.you, name);
    b.game.getStackZone().add(c);
    return youCast(b, c.getFirstSpellAbility(), targets);
  }

  /** What the picture that is asked for now tells under this name. */
  private static List<Object> pictured(Board b, String name) {
    Map<String, Object> picture = map(Json.read(Duel.picture(b.game)));
    return picture.containsKey(name) ? list(picture, name) : List.of();
  }

  /** What the next question tells of these kinds, each as its kind and text. */
  private static List<String> told(Board b, String... kinds) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return list(view(b, b.views().size() - 1), "said").stream()
        .map(x -> map(x))
        .filter(x -> List.of(kinds).contains(str(x, "kind")))
        .map(x -> str(x, "kind") + " " + str(x, "text"))
        .toList();
  }

  private static void resolve(Board b, String... answers) {
    b.ask(
        p -> {
          b.game.getStack().resolveStack();
          return null;
        },
        answers);
  }

  private static Board counterBoard(boolean person) {
    Board b = new Board(GameType.Constructed, person, "Ada");
    Duel.gather(b.game);
    lands(b, 3, "Mountain");
    // Something to play, so that a person is asked whenever a test asks.
    b.inHand("Shock");
    return b;
  }

  @Test
  void whatIsCounteredIsTold() {
    // Ward that is not paid.
    Board b = counterBoard(true);
    Card terror = b.theirs("Tolarian Terror");
    b.game.getTriggerHandler().resetActiveTriggers();
    yourSpell(b, "Shock", terror);
    assertEquals(List.of("Tolarian Terror", "Shock"), b.stackTriggers());
    resolve(b, "#1");
    assertEquals(
        "Pay {2} for Tolarian Terror: ? If not, your Shock is countered.",
        str(question(b, 0), "title"));
    assertEquals(
        List.of(Map.of("n", "Shock", "by", "Ada")), pictured(b, "countered"), b.text());
    // Once: the next picture has it no more.
    assertEquals(List.of(), pictured(b, "countered"));
    assertEquals(List.of("countered Ada Shock"), told(b, "countered"));
    // A counterspell.
    b.theyCast("Counterspell", yourSpell(b, "Shock", b.them));
    resolve(b);
    assertEquals(List.of(Map.of("n", "Shock", "by", "Ada")), pictured(b, "countered"));
    // What countered it is told first.
    List<String> said = told(b, "log", "countered");
    int cast =
        IntStream.range(0, said.size())
            .filter(i -> said.get(i).contains("Ada cast Shock"))
            .findFirst()
            .orElseThrow();
    assertTrue(cast < said.indexOf("countered Ada Shock"), said.toString());
    // An ability.
    SpellAbility ping =
        b.yours("Prodigal Sorcerer").getSpellAbilities().stream()
            .filter(a -> a.isActivatedAbility())
            .findFirst()
            .orElseThrow();
    youCast(b, ping, terror);
    b.stackTriggers();
    resolve(b, "#1");
    assertEquals(
        "Pay {2} for Tolarian Terror: ? If not, your ability of Prodigal Sorcerer is countered.",
        str(question(b, b.views().size() - 1), "title"));
    assertEquals(
        List.of(Map.of("n", "Prodigal Sorcerer", "by", "Ada", "ability", true)),
        pictured(b, "countered"));
    assertEquals(List.of("countered Ada ability of Prodigal Sorcerer"), told(b, "countered"));
    // A spell whose target is gone did nothing, and was not countered.
    Card bears = b.theirs("Grizzly Bears");
    yourSpell(b, "Shock", bears);
    b.game.getAction().moveToGraveyard(bears, null, AbilityKey.newMap());
    resolve(b);
    assertTrue(b.game.getStack().isEmpty());
    assertEquals(List.of(), pictured(b, "countered"));
    assertEquals(List.of(), told(b, "countered"));
    // A face-down card has no name.
    Card hidden = b.nowhere(b.you, "Willbender");
    b.game.getStackZone().add(hidden);
    Spell down = (Spell) hidden.getFirstSpellAbility();
    down.setCastFaceDown(true);
    b.faceDown(hidden);
    b.theyCast("Counterspell", youCast(b, down));
    resolve(b);
    assertEquals(List.of(Map.of("n", "", "by", "Ada")), pictured(b, "countered"));
    assertEquals(List.of("countered Ada "), told(b, "countered"));
    // A model's seat is told nothing of it, and its question reads as before.
    Board m = counterBoard(false);
    Card guard = m.theirs("Tolarian Terror");
    m.game.getTriggerHandler().resetActiveTriggers();
    yourSpell(m, "Shock", guard);
    m.stackTriggers();
    resolve(m, "#1");
    assertEquals("Pay {2} for Tolarian Terror: ?", str(question(m, 0), "title"));
    assertEquals(List.of(), told(m, "countered"));
  }

  /** The title of the question whether to pay {3} so that this counter does not counter. */
  private static String unless(Board b, SpellAbility counter) {
    int before = b.views().size();
    b.ask(
        p -> p.payCostToPreventEffect(new Cost("3", true), counter, false, null), "no");
    return str(question(b, before), "title");
  }

  /** Their counter of this spell, not on the stack. */
  private static SpellAbility theirCounter(Board b, String name, SpellAbility of) {
    SpellAbility counter = b.nowhere(b.them, name).getFirstSpellAbility();
    counter.setActivatingPlayer(b.them);
    counter.getTargets().add(of);
    return counter;
  }

  @Test
  void whatIsNotPaidForIsCounteredOnlySometimes() {
    Board b = counterBoard(true);
    lands(b, 3, "Island");
    SpellAbility shock = yourSpell(b, "Shock", b.them);
    SpellAbility leak = theirCounter(b, "Mana Leak", shock);
    assertEquals("Pay {3} for Mana Leak: ? If not, your Shock is countered.", unless(b, leak));
    // The card that asks is face down.
    b.faceDown(leak.getHostCard());
    assertEquals(
        "Pay {3} for a face-down card: ? If not, your Shock is countered.", unless(b, leak));
    // Only for a counter effect, also when what asks has a spell of yours as its target.
    SpellAbility other = theirCounter(b, "Redirect", shock);
    assertEquals("Pay {3} for Redirect: ?", unless(b, other));
    // Not for a spell that cannot be countered.
    Card bears = b.theirs("Grizzly Bears");
    SpellAbility decay = yourSpell(b, "Abrupt Decay", bears);
    assertEquals("Pay {3} for Mana Leak: ?", unless(b, theirCounter(b, "Mana Leak", decay)));
    // Not for a spell of the other player.
    SpellAbility theirs = b.nowhere(b.them, "Shock").getFirstSpellAbility();
    theirs.setActivatingPlayer(b.them);
    theirs.getTargets().add(b.you);
    b.game.getStackZone().add(theirs.getHostCard());
    b.game.getStack().add(theirs);
    assertEquals("Pay {3} for Mana Leak: ?", unless(b, theirCounter(b, "Mana Leak", theirs)));
    // Switched: it is countered if somebody does pay.
    SpellAbility hopes = theirCounter(b, "Mana Leak", shock);
    hopes.putParam("UnlessSwitched", "True");
    assertEquals("Pay {3} for Mana Leak: ?", unless(b, hopes));
  }

  /** The spell with these modes of the card, by their places on it, on the stack. */
  private static void modal(Board b, Card c, int... modes) {
    SpellAbility sa = c.getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    var options = CharmEffect.makePossibleOptions(sa);
    CharmEffect.chainAbilities(
        sa, Arrays.stream(modes).mapToObj(options::get).collect(Collectors.toList()));
    b.game.getStackZone().add(c);
    b.game.getStack().add(sa);
  }

  // ---- scry and surveil in any order, and what modes are aimed at (spec 116)

  /** A board with these cards of yours on top of a library, the first on top, and one below. */
  private static Board library(boolean both, int cards) {
    Board b = both ? Board.twoPeople() : new Board(true);
    for (String name : List.of("Serra Angel", "Shivan Dragon", "Air Elemental").subList(0, cards))
      b.yourLibrary(name);
    b.yourLibrary("Wastes");
    return b;
  }

  /** "Scry" or "Surveil" this many of your library. */
  private static Function<ClaudeController, Object> looking(Board b, String how, int cards) {
    SpellAbility sa =
        AbilityFactory.getAbility(
            "DB$ " + how + (how.equals("Scry") ? " | ScryNum$ " : " | Amount$ ") + cards,
            b.nowhere(b.you, "Island"));
    sa.setActivatingPlayer(b.you);
    return p -> {
      sa.resolve();
      return null;
    };
  }

  private static List<String> names(Board b, ZoneType zone) {
    return b.you.getCardsIn(zone).stream().map(Card::getName).toList();
  }

  @Test
  void scryInAnyOrder() {
    String a = "Serra Angel", d = "Shivan Dragon", e = "Air Elemental", w = "Wastes";
    record Case(String how, int cards, String answer, List<String> library, List<String> yard) {}
    for (Case each :
        List.of(
            new Case("Scry", 2, "#1", List.of(a, w, d), List.of()),
            new Case("Scry", 2, "#0;top;#1", List.of(d, w, a), List.of()),
            new Case("Scry", 2, "top;#1;#0", List.of(d, a, w), List.of()),
            new Case("Scry", 2, "none", List.of(a, d, w), List.of()),
            new Case("Scry", 2, "#1;#0", List.of(w, d, a), List.of()),
            new Case("Scry", 2, "#0;#1", List.of(w, a, d), List.of()),
            new Case("Scry", 3, "#2", List.of(a, d, w, e), List.of()),
            new Case("Scry", 3, "#2;top;#1;#0", List.of(d, a, w, e), List.of()),
            new Case("Scry", 3, "top;#2;#0;#1", List.of(e, a, d, w), List.of()),
            new Case("Scry", 3, "none", List.of(a, d, e, w), List.of()),
            new Case("Scry", 3, "#2;#0;top;#1", List.of(d, w, e, a), List.of()),
            new Case("Surveil", 3, "#2", List.of(a, d, w), List.of(e)),
            new Case("Surveil", 3, "#2;top;#1;#0", List.of(d, a, w), List.of(e)),
            new Case("Surveil", 3, "top;#2;#1;#0", List.of(e, d, a, w), List.of()),
            new Case("Surveil", 3, "none", List.of(a, d, e, w), List.of()))) {
      Board b = library(false, each.cards());
      b.ask(looking(b, each.how(), each.cards()), each.answer());
      String what = each.how() + " " + each.cards() + " " + each.answer() + "\n" + b.text();
      assertEquals(each.library(), names(b, ZoneType.Library), what);
      assertEquals(each.yard(), names(b, ZoneType.Graveyard), what);
    }
  }

  @Test
  void aWrongOrderIsAskedAgain() throws Exception {
    for (String how : List.of("Scry", "Surveil")) {
      Board b = library(false, 3);
      List<String> lay = names(b, ZoneType.Library);
      // Missing, twice, unknown, one that goes away, two `top`, and nothing after it.
      List<String> wrong =
          List.of(
              "top;#1;#0",
              "#2;top;#1",
              "top;#0;#0;#1;#2",
              // As many as are needed, but one of them twice.
              "top;#0;#0;#1",
              "#2;top;#0;#0",
              "top;#0;#1;#9",
              "top;#0;#1;#2;#9",
              "#2;top;#2;#1;#0",
              "top;#0;top;#1;#2",
              "top");
      List<String> answers = new ArrayList<>(wrong);
      answers.add("#1;top;#2;#0");
      List<Object> questions = new ArrayList<>();
      b.talkAlong(
          looking(b, how, 3),
          () -> {
            assertEquals(lay, names(b, ZoneType.Library), how);
            assertEquals(List.of(), names(b, ZoneType.Graveyard), how);
            questions.add(question(b, b.views().size() - 1));
          },
          answers.toArray(String[]::new));
      assertEquals(wrong.size(), b.text().split("!! need each one once", -1).length - 1, b.text());
      assertEquals(wrong.size() + 1, questions.size(), b.text());
      assertEquals(1, questions.stream().distinct().count(), questions.toString());
      assertEquals(
          how.equals("Scry")
              ? List.of("Air Elemental", "Serra Angel", "Wastes", "Shivan Dragon")
              : List.of("Air Elemental", "Serra Angel", "Wastes"),
          names(b, ZoneType.Library));
    }
  }

  @Test
  void aRefusedAnswerLeavesNoOrder() throws Exception {
    // The order is whole and the cards that go away are too many, so the question comes again.
    Board b = library(false, 3);
    b.talk(looking(b, "Scry", 3), "#0;#0;#0;#0;top;#1;#2", "#1");
    assertTrue(b.text().contains("!! need 0..3 choices"), b.text());
    assertEquals(
        List.of("Serra Angel", "Air Elemental", "Wastes", "Shivan Dragon"), names(b, ZoneType.Library), b.text());
  }

  @Test
  void anOrderIsOfOneScryOnly() throws Exception {
    Board b = library(false, 3);
    b.ask(looking(b, "Scry", 3), "top;#2;#1;#0");
    List<String> lay = names(b, ZoneType.Library);
    assertEquals(List.of("Air Elemental", "Shivan Dragon", "Serra Angel", "Wastes"), lay);
    b.ask(looking(b, "Scry", 3), "none");
    assertEquals(lay, names(b, ZoneType.Library), b.text());
    // Any other question has no `top`, and its transcript the answer as it was given.
    b.talk(
        p -> p.pick("Choose a card", b.you.getCardsIn(ZoneType.Library), 1, 1), "top;#1", "#1");
    assertTrue(b.text().contains("  > top;#1\n!! no option matches 'top'\n"), b.text());
  }

  @Test
  void onlyAPersonOrdersTheTop() throws Exception {
    Board b = new Board();
    for (String name : List.of("Serra Angel", "Shivan Dragon")) b.yourLibrary(name);
    List<String> lay = names(b, ZoneType.Library);
    b.talk(looking(b, "Scry", 2), "top;#1;#0", "none");
    assertEquals(lay, names(b, ZoneType.Library), b.text());
    // The question that it had, and what it said of an answer that is none.
    assertTrue(
        b.text().contains("? Put into BOTTOM (rest stays on top)  [choose 0..2]\n    #0 Serra Angel"),
        b.text());
    assertTrue(b.text().contains("  > top;#1;#0\n!! no option matches 'top'\n"), b.text());
  }

  /** What the other player is told after this answer, and what is written down of it. */
  private static List<String> after(String how, String answer) {
    Board b = library(true, 3);
    Duel.gather(b.game);
    b.ask(looking(b, how, 3), answer);
    return List.of(toThem(b), Duel.picture(b.game), Duel.log(b.game), b.text());
  }

  @Test
  void theOrderIsSecret() {
    // The same cards go away, in another order or with another order of those that stay.
    for (String how : List.of("Scry", "Surveil")) {
      assertEquals(after(how, "none"), after(how, "top;#2;#0;#1"), how);
      assertEquals(after(how, "#2"), after(how, "#2;top;#1;#0"), how);
    }
    assertEquals(after("Scry", "#0;#2"), after("Scry", "#2;#0;top;#1"));
    assertTrue(after("Scry", "#2;#0").get(3).contains("  > #0;#2\n"));
  }

  /** The modes of what is on top, as every way out of the table tells them. */
  private static List<String> aimedAt(Board b, List<String> hidden) {
    List<Object> seen = new ArrayList<>();
    for (Player p : List.of(b.you, b.them)) {
      String view =
          SeatView.of(
                  (ClaudeController) p.getController(),
                  0,
                  List.of(),
                  new SeatView.Question("priority", "", 1, 1, List.of()))
              .json();
      seen.add(list(map(list(map(Json.read(view)), "stack").get(0)), "modes"));
    }
    seen.add(list(map(list(map(Json.read(Duel.spectate(b.game))), "stack").get(0)), "mo"));
    assertEquals(seen.get(0), seen.get(1), b.text());
    assertEquals(seen.get(0), seen.get(2), b.text());
    for (String name : hidden) assertFalse(seen.toString().contains(name), seen.toString());
    return ((List<?>) seen.get(0)).stream().map(String::valueOf).toList();
  }

  /**
   * Casts this card with these modes, the targets given to the modes and their further parts in the
   * order of the card.
   */
  private static SpellAbility cast(Board b, String name, List<Integer> modes, GameObject... targets) {
    Card c = b.nowhere(b.you, name);
    SpellAbility sa = c.getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    var options = CharmEffect.makePossibleOptions(sa);
    CharmEffect.chainAbilities(
        sa, modes.stream().map(options::get).collect(Collectors.toList()));
    int next = 0;
    for (SpellAbility s = sa.getSubAbility(); s != null; s = s.getSubAbility())
      if (s.usesTargeting()) s.getTargets().add(targets[next++]);
    assertEquals(targets.length, next, name);
    b.game.getStackZone().add(c);
    b.game.getStack().add(sa);
    return sa;
  }

  @Test
  void modesNameTheirTargets() {
    Board b = Board.twoPeople();
    Duel.gather(b.game);
    Card bears = b.theirs("Grizzly Bears"), ring = b.theirs("Sol Ring");
    Card mine = b.yours("Hill Giant");
    String strike = "Target creature gains double strike until end of turn.";
    // One target, and none for the mode without one.
    cast(b, "Boros Charm", List.of(1, 2), bears);
    assertEquals(
        List.of(
            "Permanents you control gain indestructible until end of turn.",
            strike + " → Grizzly Bears"),
        aimedAt(b, List.of()));
    // A player. The picture of what was chosen has the same.
    b.game.getStack().clear();
    Duel.picture(b.game);
    cast(b, "Boros Charm", List.of(0), b.them);
    String four = "Boros Charm deals 4 damage to target player or planeswalker. → Them";
    assertEquals(List.of(four), aimedAt(b, List.of()));
    assertEquals(
        List.of(Map.of("n", "Boros Charm", "by", "You", "mo", List.of(four))), pictured(b, "chose"));
    // With your own spell on top there is no question, so it goes first. Something to play, so that
    // there is one.
    b.game.getStack().clear();
    lands(b, 1, "Mountain");
    b.inHand("Shock");
    assertTrue(told(b, "chose").contains("chose You Boros Charm\n" + four), b.text());
    // Two modes and two targets, and a further part with a target of its own.
    cast(b, "Kolaghan's Command", List.of(2, 3), ring, bears);
    assertEquals(
        List.of(
            "Destroy target artifact. → Sol Ring",
            "Kolaghan's Command deals 2 damage to any target. → Grizzly Bears"),
        aimedAt(b, List.of()));
    b.game.getStack().clear();
    cast(b, "Dromoka's Command", List.of(2, 3), mine, mine, bears);
    assertEquals(
        List.of(
            "Put a +1/+1 counter on target creature. → Hill Giant",
            "Target creature you control fights target creature you don't control."
                + " → Hill Giant, Grizzly Bears"),
        aimedAt(b, List.of()));
    // A spell on the stack, and then an ability.
    b.game.getStack().clear();
    SpellAbility shock = yourSpell(b, "Shock", bears);
    cast(b, "Dimir Charm", List.of(0), shock);
    assertEquals(List.of("Counter target sorcery spell. → Shock"), aimedAt(b, List.of()));
    b.game.getStack().clear();
    SpellAbility ping =
        b.theirs("Prodigal Sorcerer").getSpellAbilities().stream()
            .filter(x -> x.getApi() == ApiType.DealDamage)
            .findFirst()
            .orElseThrow();
    ping.setActivatingPlayer(b.them);
    cast(b, "Dimir Charm", List.of(0), ping);
    assertEquals(
        List.of("Counter target sorcery spell. → Prodigal Sorcerer"), aimedAt(b, List.of()));
    // Gone from the game, it keeps its name.
    b.game.getStack().clear();
    cast(b, "Boros Charm", List.of(2), bears);
    b.game.getAction().moveToGraveyard(bears, null, AbilityKey.newMap());
    assertEquals(List.of(strike + " → Grizzly Bears"), aimedAt(b, List.of()));
    // A face-down creature, and the card behind a face-down spell and behind its ability.
    b.game.getStack().clear();
    Card morph = b.faceDown(b.theirs("Serra Angel"));
    cast(b, "Boros Charm", List.of(2), morph);
    assertEquals(
        List.of(strike + " → a face-down card"), aimedAt(b, List.of("Serra Angel")), b.text());
    // Nor anywhere else for the seat that cannot look: its view, the picture, what was chosen and
    // what is said.
    String whole =
        SeatView.of(
                    b.pilot, 0, List.of(), new SeatView.Question("priority", "", 1, 1, List.of()))
                .json()
            + Duel.picture(b.game);
    assertFalse(whole.contains("Serra Angel"), whole);
    assertTrue(whole.contains(strike + " → a face-down card\"]}"), whole);
    b.game.getStack().clear();
    String said = told(b, "chose").toString();
    assertTrue(said.contains(strike + " → a face-down card"), said);
    assertFalse(said.contains("Serra Angel"), said);
    b.game.getStack().clear();
    Card cast = b.nowhere(b.them, "Shivan Dragon");
    b.game.getStackZone().add(cast);
    Spell spell = (Spell) cast.getFirstSpellAbility();
    spell.setActivatingPlayer(b.them);
    spell.setCastFaceDown(true);
    b.faceDown(cast);
    b.game.getStack().add(spell);
    cast(b, "Dimir Charm", List.of(0), spell);
    assertEquals(
        List.of("Counter target sorcery spell. → a face-down card"),
        aimedAt(b, List.of("Shivan Dragon")),
        b.text());
    b.game.getStack().clear();
    ping.getHostCard().turnFaceDown(true);
    cast(b, "Dimir Charm", List.of(0), ping);
    assertEquals(
        List.of("Counter target sorcery spell. → a face-down card"),
        aimedAt(b, List.of("Prodigal Sorcerer")),
        b.text());
    // Targets that cannot be read leave the text as it was.
    b.game.getStack().clear();
    SpellAbility lost = ping.copy(b.them);
    lost.setHostCard(null);
    cast(b, "Boros Charm", List.of(2), mine).getSubAbility().getTargets().add(lost);
    assertEquals(List.of(strike), aimedAt(b, List.of()));
  }

  @Test
  void chosenModesAreTold() {
    String artifacts = "Destroy all artifacts.", big = "Destroy all creatures with mana value 4 or greater.";
    for (boolean person : List.of(true, false)) {
      Board b = counterBoard(person);
      // Nobody could respond to it: it is caught as it goes on the stack.
      modal(b, b.nowhere(b.you, "Austere Command"), 3, 0, 3);
      yourSpell(b, "Shock", b.them);
      Card hidden = b.nowhere(b.you, "Austere Command");
      b.game.getStackZone().add(hidden);
      Spell sa = (Spell) hidden.getFirstSpellAbility();
      sa.setActivatingPlayer(b.you);
      sa.setCastFaceDown(true);
      CharmEffect.chainAbilities(
          sa, new ArrayList<>(List.of(CharmEffect.makePossibleOptions(sa).get(0))));
      b.faceDown(hidden);
      assertTrue(hidden.isFaceDown());
      b.game.getStack().add(sa);
      // An ability with modes has nothing new.
      SpellAbility jitte =
          b.yours("Umezawa's Jitte").getSpellAbilities().stream()
              .filter(a -> a.getApi() == ApiType.Charm)
              .findFirst()
              .orElseThrow();
      jitte.setActivatingPlayer(b.you);
      var gains = CharmEffect.makePossibleOptions(jitte);
      CharmEffect.chainAbilities(jitte, new ArrayList<>(List.of(gains.get(gains.size() - 1))));
      b.game.getStack().add(jitte);
      assertEquals(
          "Umezawa's Jitte", b.game.getStack().peekAbility().getHostCard().getName(), b.text());
      assertEquals(
          List.of(
              Map.of("n", "Austere Command", "by", "Ada", "mo", List.of(artifacts, big, big)),
              Map.of("n", "", "by", "Ada", "mo", List.of(artifacts))),
          pictured(b, "chose"));
      // With your own spell on top there is no question.
      b.game.getStack().clear();
      assertEquals(
          person
              ? List.of(
                  "chose Ada Austere Command\n" + artifacts + "\n" + big + "\n" + big,
                  "chose Ada \n" + artifacts)
              : List.of(),
          told(b, "chose"));
    }
  }

  @Test
  void everyBlockIsTold() throws Exception {
    // With two attackers one is not blocked, and with one every attacker is.
    for (int attackers : List.of(2, 1)) {
      Map<Boolean, List<String>> blocks = new HashMap<>();
      for (boolean person : List.of(true, false)) {
        Board b = new Board(GameType.Constructed, person, "Ada");
        Card wall = b.yours("Wall of Stone");
        // Something to play, so that there is a question after the blocks.
        b.yours("Mountain");
        b.inHand("Shock");
        Card bears = b.theirs("Grizzly Bears");
        if (attackers == 2) b.theyAttack(bears, b.theirs("Runeclaw Bear"));
        else b.theyAttack(bears);
        b.game.getPhaseHandler().setPriority(b.them);
        List<String> said = new ArrayList<>();
        b.play(
            () -> b.at(PhaseType.COMBAT_DAMAGE, false),
            (seat, view) -> {
              Map<String, Object> q = map(view.get("question"));
              if (view.containsKey("said"))
                for (Object x : list(view, "said")) {
                  String text = str(map(x), "text");
                  if (text.startsWith("Combat: "))
                    said.add(str(map(x), "zone") + "|" + text);
                }
              return str(q, "kind").equals("block") ? "#0" : "pass";
            });
        blocks.put(person, said);
        assertTrue(wall.isInPlay());
      }
      String block = "Combat: Ada assigned Wall of Stone .* to block .*";
      // The mark is for the app, which does not give the coach what was left out before.
      String mark = attackers == 2 ? "unblocked" : "";
      List<String> person = blocks.get(true);
      assertTrue(
          person.stream().anyMatch(x -> x.matches(mark + "\\|" + block)), blocks.toString());
      // A model's seat drops the whole entry where somebody was not blocked, as it did.
      assertEquals(
          attackers == 2 ? List.of() : person, blocks.get(false), blocks.toString());
    }
  }

  // ---- a person decides about an extra cost (spec 114)
  private static List<String> extraQuestions(Board b) {
    return asked(b).stream().filter(t -> t.startsWith("EXTRA ")).toList();
  }

  /** The label, what it costs and the text under it, of each choice of the view from here on. */
  private static List<String> offers(Board b, int from, String field) {
    return choices(b, from).stream().map(c -> str(c, field)).toList();
  }

  /** Takes the line that casts with harmonize. */
  private static SpellAbility harmonizing(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    String id =
        choices(b, b.views().size() - 1).stream()
            .filter(c -> str(c, "text").contains("Harmonize"))
            .map(c -> str(c, "id"))
            .findFirst()
            .orElseThrow(() -> new AssertionError(b.text()));
    return line(b, id);
  }

  /** Puts what has triggered on the stack, and resolves all of it. */
  private static void settle(Board b) {
    b.stackTriggers();
    while (!b.game.getStack().isEmpty()) {
      b.game.getStack().resolveStack();
      b.stackTriggers();
    }
  }

  private static long named(Board b, ZoneType zone, String name) {
    return b.you.getCardsIn(zone).stream().filter(c -> c.getName().equals(name)).count();
  }

  @Test
  void casualtyIsAChoice() {
    for (boolean yes : new boolean[] {false, true}) {
      Board b = new Board(true);
      lands(b, 2, "Mountain");
      Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
      for (int i = 0; i < 6; i++) b.yourLibrary("Wastes");
      b.inHand("Rob the Archives");
      SpellAbility sa = line(b, "cast Rob the Archives");
      int from = b.views().size();
      if (yes) pay(b, sa, "#1", "id" + giant.getId());
      else pay(b, sa, "#0");
      assertEquals(List.of("EXTRA for Rob the Archives: Casualty 1"), extraQuestions(b), b.text());
      assertEquals(
          List.of("no", "Sacrifice a creature with power 1 or greater"), offers(b, from, "label"));
      assertTrue(str(choices(b, from).get(1), "text").contains("copy"), b.views().get(from));
      assertEquals(yes ? 1 : 0, costQuestions(b).size(), b.text());
      assertEquals(!yes, there(b, ZoneType.Battlefield, giant), b.text());
      assertTrue(there(b, ZoneType.Battlefield, bears));
      settle(b);
      assertEquals(yes ? 4 : 2, zone(b, ZoneType.Exile).size(), b.text());
      assertFalse(b.text().contains("!!"), b.text());
    }
  }

  @Test
  void anExtraCostIsAChoice() {
    for (int yes = 0; yes < 2; yes++) {
      Board b = new Board(true);
      lands(b, 4, "Mountain");
      Card goblin = b.yours("Raging Goblin"), piker = b.yours("Goblin Piker");
      b.inHand("Burn Trail");
      pay(b, line(b, "cast Burn Trail"), "#" + yes, "Them");
      assertEquals(List.of("EXTRA for Burn Trail: Conspire"), extraQuestions(b), b.text());
      assertEquals(yes == 1, goblin.isTapped(), b.text());
      assertEquals(yes == 1, piker.isTapped(), b.text());
      assertEquals(4 + 2 * yes, tapped(b), b.text());

      b = new Board(true);
      lands(b, 4, "Mountain");
      b.inHand("Manifold Mouse");
      SpellAbility mouse = line(b, "cast Manifold Mouse");
      int from = b.views().size();
      pay(b, mouse, "#" + yes);
      assertEquals(List.of("EXTRA for Manifold Mouse: Offspring {2}"), extraQuestions(b), b.text());
      assertEquals(List.of("no", "{2}"), offers(b, from, "label"));
      assertEquals(2 + 2 * yes, tapped(b), b.text());
      settle(b);
      assertEquals(1 + yes, named(b, ZoneType.Battlefield, "Manifold Mouse"), b.text());
    }
    // Two on one spell are two questions. Forge does not keep their order.
    for (int yes = 0; yes < 2; yes++) {
      Board b = new Board(true);
      lands(b, 4, "Mountain");
      Card anhelo = b.yours("Anhelo, the Painter"), goblin = b.yours("Raging Goblin");
      Card giant = b.yours("Hill Giant");
      b.inHand("Burn Trail");
      // The last answer is read only where Forge taps before it sacrifices.
      pay(
          b,
          line(b, "cast Burn Trail"),
          "#" + yes,
          "#" + yes,
          "Them",
          "id" + anhelo.getId() + ";id" + goblin.getId());
      assertEquals(
          Set.of("EXTRA for Burn Trail: Casualty 2", "EXTRA for Burn Trail: Conspire"),
          Set.copyOf(extraQuestions(b)),
          b.text());
      assertEquals(yes == 1, there(b, ZoneType.Graveyard, giant), b.text());
      assertEquals(yes == 1, anhelo.isTapped() && goblin.isTapped(), b.text());
      assertEquals(1, b.game.getStack().size(), b.text());
    }
  }

  @Test
  void howOftenIsAChoice() {
    record Case(
        String spell,
        String keyword,
        String land,
        int lands,
        int base,
        int each,
        List<String> sums,
        String... targets) {}
    for (Case x :
        List.of(
            new Case(
                "Everflowing Chalice",
                "Multikicker {2}",
                "Wastes",
                5,
                0,
                2,
                List.of("{0}", "{2}", "{4}")),
            new Case(
                "Pyromatics",
                "Replicate {1}{R}",
                "Mountain",
                6,
                2,
                2,
                List.of("{0}", "{1}{R}", "{2}{R}{R}"),
                "Them"),
            new Case(
                "Ultramarines Honour Guard",
                "Squad {2}",
                "Plains",
                9,
                4,
                2,
                List.of("{0}", "{2}", "{4}")))) {
      for (int times = 0; times < 3; times++) {
        Board b = new Board(true);
        lands(b, x.lands(), x.land());
        Card card = b.inHand(x.spell());
        SpellAbility sa = line(b, "cast " + x.spell());
        int from = b.views().size();
        List<String> answers = new ArrayList<>(List.of("#" + times));
        answers.addAll(List.of(x.targets()));
        pay(b, sa, answers.toArray(String[]::new));
        assertEquals(
            List.of("EXTRA for " + x.spell() + ": " + x.keyword()), extraQuestions(b), b.text());
        assertEquals(List.of("0", "1", "2"), offers(b, from, "label"), b.text());
        assertEquals(x.sums(), offers(b, from, "cost"), b.text());
        assertEquals(x.base() + x.each() * times, tapped(b), b.text());
        assertTrue(there(b, ZoneType.Stack, card), b.text());
        assertEquals(0, b.you.getManaPool().totalMana());
        assertFalse(b.text().contains("!!"), b.text());
        if (x.spell().equals("Everflowing Chalice")) {
          settle(b);
          assertEquals(
              times,
              b.you.getCardsIn(ZoneType.Battlefield).stream()
                  .filter(c -> c.getName().equals(x.spell()))
                  .findFirst()
                  .orElseThrow()
                  .getCounters(CounterEnumType.CHARGE),
              b.text());
        }
      }
    }
  }

  @Test
  void casualtyXAndHarmonize() {
    for (int x : new int[] {0, 3}) {
      Board b = new Board(true);
      lands(b, 1, "Swamp");
      lands(b, 2, "Mountain");
      Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
      b.inHand("Ob Nixilis, the Adversary");
      SpellAbility sa = line(b, "cast Ob Nixilis");
      int from = b.views().size();
      pay(b, sa, "#" + x);
      assertEquals(
          List.of("EXTRA for Ob Nixilis, the Adversary: Casualty X"), extraQuestions(b), b.text());
      assertEquals(List.of("0", "1", "2", "3"), offers(b, from, "label"), b.text());
      assertEquals("Sacrifice a creature with power 3 or greater", offers(b, from, "cost").get(3));
      assertEquals(x == 0, there(b, ZoneType.Battlefield, giant), b.text());
      assertTrue(there(b, ZoneType.Battlefield, bears), b.text());
      settle(b);
      assertEquals(
          x == 0 ? 1 : 2, named(b, ZoneType.Battlefield, "Ob Nixilis, the Adversary"), b.text());
    }
    for (int pick : new int[] {0, 2}) {
      Board b = new Board(true);
      lands(b, 5, "Island");
      Card bears = b.yours("Grizzly Bears"), giant = b.yours("Hill Giant");
      Card again = b.yours("Hill Giant");
      Card stories = b.yourGraveyard("Winternight Stories");
      SpellAbility sa = harmonizing(b);
      int from = b.views().size();
      pay(b, sa, "#" + pick);
      assertEquals(
          List.of("EXTRA for Winternight Stories: Harmonize {4}{U}"), extraQuestions(b), b.text());
      assertEquals(
          List.of(
              "no",
              "tap Grizzly Bears 2/2 id" + bears.getId(),
              "tap Hill Giant 3/3 id" + giant.getId(),
              "tap Hill Giant 3/3 id" + again.getId()),
          offers(b, from, "label"),
          b.text());
      assertEquals(List.of("{4}{U}", "{2}{U}", "{1}{U}", "{1}{U}"), offers(b, from, "cost"));
      assertTrue(str(choices(b, from).get(1), "text").contains("tap a creature"), b.text());
      // The creature that was picked, and no second question about which.
      assertEquals(List.of(), costQuestions(b), b.text());
      assertEquals(pick != 0, giant.isTapped(), b.text());
      assertFalse(bears.isTapped() || again.isTapped(), b.text());
      assertEquals(pick == 0 ? 5 : 3, tapped(b), b.text());
      assertTrue(there(b, ZoneType.Stack, stories), b.text());
    }
  }

  /** Casts the spell with nothing said about extra costs, and says what was asked about them. */
  private static List<String> castWithout(Board b, String spell, String... targets) {
    Card card = b.inHand(spell);
    pay(b, line(b, "cast " + spell), targets);
    assertTrue(there(b, ZoneType.Stack, card), spell + "\n" + b.text());
    assertFalse(b.text().contains("!!"), b.text());
    return extraQuestions(b);
  }

  @Test
  void whatIsOfferedCanBePaidTogether() {
    // Three energy is one time, not three energy for each time.
    Board b = new Board(true);
    lands(b, 2, "Mountain");
    b.theirs("Grizzly Bears");
    b.you.setCounters(CounterEnumType.ENERGY, 3);
    b.inHand("Reiterating Bolt");
    SpellAbility sa = line(b, "cast Reiterating Bolt");
    int from = b.views().size();
    pay(b, sa, "#1", "Grizzly Bears");
    assertEquals(List.of("0", "1"), offers(b, from, "label"), b.text());
    assertEquals(0, b.you.getCounters(CounterEnumType.ENERGY), b.text());

    // The only creature is sacrificed for the spell itself.
    b = new Board(true);
    lands(b, 1, "Swamp");
    b.yours("Silverquill, the Disputant");
    assertEquals(List.of(), castWithout(b, "Village Rites"), b.text());
    // With a second one there is one to sacrifice for casualty.
    b = new Board(true);
    lands(b, 1, "Swamp");
    b.yours("Silverquill, the Disputant");
    Card giant = b.yours("Hill Giant");
    b.inHand("Village Rites");
    pay(b, line(b, "cast Village Rites"), "#1", "id" + giant.getId());
    assertEquals(1, extraQuestions(b).size(), b.text());
    assertEquals(2, zone(b, ZoneType.Graveyard).size(), b.text());

    // Two casualties, and one creature for one of them.
    b = new Board(true);
    lands(b, 2, "Mountain");
    b.yours("Silverquill, the Disputant");
    b.theirs("Grizzly Bears");
    assertEquals(1, castWithoutAfterYes(b, "Light 'Em Up", "Grizzly Bears").size(), b.text());

    // Casualty has taken the creature that harmonize would tap.
    b = new Board(true);
    lands(b, 5, "Island");
    b.yours("Silverquill, the Disputant");
    b.yourGraveyard("Winternight Stories");
    pay(b, harmonizing(b), "#1");
    assertEquals(1, extraQuestions(b).size(), b.text());
    assertEquals(5, tapped(b), b.text());
    assertFalse(b.text().contains("!!"), b.text());

    // Generator Servant is sacrificed for its mana, so it cannot be sacrificed for casualty too.
    b = new Board(true);
    lands(b, 1, "Mountain");
    b.yours("Generator Servant");
    assertEquals(List.of(), castWithout(b, "Rob the Archives"), b.text());

    // Conspire would tap the creature that has to make the mana.
    b = new Board(true);
    lands(b, 1, "Forest");
    b.yours("Wort, the Raidmother");
    b.yours("Llanowar Elves");
    assertEquals(List.of(), castWithout(b, "Rampant Growth"), b.text());
    b = new Board(true);
    lands(b, 2, "Mountain");
    b.yours("Generator Servant");
    b.yours("Raging Goblin");
    assertEquals(List.of(), castWithout(b, "Burn Trail", "Them"), b.text());
    // With one more creature the two that make no mana are tapped.
    b = new Board(true);
    lands(b, 2, "Mountain");
    Card servant = b.yours("Generator Servant");
    Card goblin = b.yours("Raging Goblin"), piker = b.yours("Goblin Piker");
    b.inHand("Burn Trail");
    pay(b, line(b, "cast Burn Trail"), "#1", "Them", "id" + goblin.getId() + ";id" + piker.getId());
    assertEquals(1, extraQuestions(b).size(), b.text());
    assertTrue(there(b, ZoneType.Graveyard, servant), b.text());
    assertTrue(goblin.isTapped() && piker.isTapped(), b.text());
    assertFalse(b.text().contains("!!"), b.text());

    // Conspire would tap the creatures that convoke needs.
    b = new Board(true);
    lands(b, 2, "Mountain");
    b.yours("Wort, the Raidmother");
    b.yours("Raging Goblin");
    assertEquals(List.of(), castWithout(b, "Stoke the Flames", "Them"), b.text());

    // The creature that is tapped for harmonize makes no mana.
    b = new Board(true);
    lands(b, 4, "Island");
    b.yours("Birds of Paradise");
    b.yours("Hill Giant");
    b.yourGraveyard("Winternight Stories");
    sa = harmonizing(b);
    from = b.views().size();
    pay(b, sa, "none");
    assertEquals(
        List.of("no", "Hill Giant"),
        offers(b, from, "label").stream().map(l -> l.replaceAll("tap | \\d.*", "")).toList(),
        b.text());
  }

  @Test
  void aCreatureThatCannotMakeManaNowIsTappedFirst() {
    Board b = new Board(true);
    lands(b, 2, "Forest");
    b.you.getCardsIn(ZoneType.Battlefield).forEach(c -> c.setTapped(true));
    Card ready = b.yours("Llanowar Elves");
    Card young = b.yours("Fyndhorn Elves"), other = b.yours("Arbor Elf");
    young.setSickness(true);
    other.setSickness(true);
    b.inHand("Barkshell Blessing");
    String both = "id" + young.getId() + ";id" + other.getId();
    pay(b, line(b, "cast Barkshell Blessing"), "#1", "Arbor Elf", both);
    assertEquals(1, extraQuestions(b).size(), b.text());
    assertTrue(young.isTapped() && other.isTapped() && ready.isTapped(), b.text());
    assertFalse(b.text().contains("!!"), b.text());
  }

  @Test
  void theCreatureThatMakesTheMostManaIsKeptForMana() {
    Board b = new Board(true);
    lands(b, 2, "Forest");
    Card wort = b.yours("Wort, the Raidmother");
    Card druid = b.yours("Greenweaver Druid"), elves = b.yours("Llanowar Elves");
    Card spell = b.inHand("Explosive Vegetation");
    String both = "id" + wort.getId() + ";id" + elves.getId();
    pay(b, line(b, "cast Explosive Vegetation"), "#1", both);
    assertEquals(1, extraQuestions(b).size(), b.text());
    assertTrue(there(b, ZoneType.Stack, spell), b.text());
    assertTrue(wort.isTapped() && elves.isTapped() && druid.isTapped(), b.text());
    assertFalse(b.text().contains("!!"), b.text());
  }

  /** As castWithout, but with a yes to the first question. */
  private static List<String> castWithoutAfterYes(Board b, String spell, String target) {
    Card card = b.inHand(spell);
    pay(b, line(b, "cast " + spell), "#1", target);
    assertTrue(there(b, ZoneType.Stack, card), spell + "\n" + b.text());
    assertFalse(b.text().contains("!!"), b.text());
    return extraQuestions(b);
  }

  @Test
  void anEarlierXIsNotPaidAgain() {
    Board b = new Board(true);
    lands(b, 2, "Swamp");
    lands(b, 4, "Mountain");
    b.yours("Grizzly Bears");
    Card giant = b.yours("Hill Giant");
    b.inHand("Ob Nixilis, the Adversary");
    pay(b, line(b, "cast Ob Nixilis"), "#2", "id" + giant.getId());
    assertFalse(there(b, ZoneType.Battlefield, giant), b.text());
    b.game.getStack().clear();
    b.inHand("Ob Nixilis, the Adversary");
    pay(b, line(b, "cast Ob Nixilis"), "#0");
    assertEquals(
        1,
        b.you.getCardsIn(ZoneType.Battlefield).stream().filter(Card::isCreature).count(),
        b.text());
    assertTrue(costQuestions(b).size() < 2, b.text());
  }

  @Test
  void anyAmountOfManaIsANumber() {
    Board b = new Board(true);
    lands(b, 4, "Forest");
    b.yours("Chorus of the Conclave");
    b.inHand("Grizzly Bears");
    SpellAbility sa = line(b, "cast Grizzly Bears");
    int from = b.views().size();
    pay(b, sa, "#1");
    assertEquals(List.of("EXTRA for Grizzly Bears: Extra mana"), extraQuestions(b), b.text());
    assertEquals(List.of("0", "1", "2"), offers(b, from, "label"));
    assertEquals(3, tapped(b), b.text());
  }

  @Test
  void aQuestionThatCannotBeBuiltPaysNothing() {
    Board b = new Board(true);
    lands(b, 4, "Mountain");
    b.yours("Grizzly Bears");
    Card mouse = b.inHand("Manifold Mouse");
    SpellAbility sa = mouse.getFirstSpellAbility();
    sa.setActivatingPlayer(b.you);
    Cost broken = new Cost("1", false);
    // Nor can Forge say whether it can be paid.
    broken
        .getCostParts()
        .add(
            new CostSacrifice("1", "Creature", null) {
              @Override
              public CostSacrifice copy() {
                throw new IllegalStateException("no copy");
              }
            });
    var offspring = mouse.getKeywords().iterator().next();
    assertEquals(
        0, (int) b.ask(p -> p.chooseNumberForKeywordCost(sa, broken, offspring, "", 1)), b.text());
    assertEquals(List.of(), extraQuestions(b));
    assertTrue(b.text().contains("(no question about Offspring"), b.text());
  }

  @Test
  void anExtraCostIsTakenBack() throws Exception {
    for (String last : List.of("#1", "#0")) {
      Board b = Board.twoPeople();
      lands(b, 4, "Mountain");
      b.yours("Anhelo, the Painter");
      b.yours("Raging Goblin");
      b.yours("Goblin Piker");
      b.inHand("Shock");
      b.inHand("Burn Trail");
      String before = everything(b), seen = toThem(b);
      SpellAbility sa = line(b, "cast Burn Trail");
      List<String> during = new ArrayList<>();
      // At the first question, and at the second with a yes to the first behind it.
      String[] answers = last.equals("#0") ? new String[] {"none"} : new String[] {"#1", "none"};
      b.talkAlong(p -> p.playChosenSpellAbility(sa), () -> during.add(toThem(b)), answers);
      assertEquals(Collections.nCopies(answers.length, seen), during, b.text());
      assertEquals(before, everything(b), b.text());
      assertEquals(seen, toThem(b), b.text());
      assertFalse(b.text().contains("!!"), b.text());
      assertEquals(List.of(), b.theirSeat.views);
      assertEquals("", b.theirSeat.all.toString());
      assertNull(b.pilot.held);
      assertNotNull(line(b, "cast Burn Trail"));
    }
    // The two numbers that Forge asks for itself.
    for (String spell : List.of("Ob Nixilis, the Adversary", "Winternight Stories")) {
      Board b = Board.twoPeople();
      lands(b, 1, "Swamp");
      lands(b, 2, "Mountain");
      lands(b, 3, "Island");
      b.yours("Hill Giant");
      boolean ob = spell.startsWith("Ob");
      if (ob) b.inHand(spell);
      else b.yourGraveyard(spell);
      String before = everything(b), seen = toThem(b);
      SpellAbility sa = ob ? line(b, "cast Ob Nixilis") : harmonizing(b);
      pay(b, sa, "none");
      assertEquals(1, extraQuestions(b).size(), b.text());
      assertEquals(before, everything(b), b.text());
      assertEquals(seen, toThem(b), b.text());
      assertFalse(b.text().contains("!!"), b.text());
      assertNotNull(ob ? line(b, "cast Ob Nixilis") : harmonizing(b));
    }
  }

  /** What a pilot and Forge's AI pay for a conspire spell and for one with offspring. */
  private static List<String> othersPayExtras(boolean theirs) {
    MyRandom.setRandom(new Random(3));
    Board b = new Board(false);
    for (int i = 0; i < 6; i++) {
      if (theirs) b.theirLibrary("Wastes");
      else b.yourLibrary("Wastes");
    }
    Player who = theirs ? b.them : b.you;
    List<String> r = new ArrayList<>();
    for (String name : List.of("Manifold Mouse", "Rob the Archives", "Ob Nixilis, the Adversary")) {
      for (int i = 0; i < 3; i++) {
        if (theirs) b.theirs("Mountain");
        else b.yours("Mountain");
      }
      if (theirs) b.theirs("Swamp");
      else b.yours("Swamp");
      Card creature = theirs ? b.theirs("Hill Giant") : b.yours("Hill Giant");
      Card card = theirs ? b.theirHand(name) : b.inHand(name);
      SpellAbility sa = card.getFirstSpellAbility();
      sa.setActivatingPlayer(who);
      if (theirs) who.getController().playChosenSpellAbility(sa);
      // A pilot picks the number of Casualty X itself, as before.
      else b.ask(p -> p.playChosenSpellAbility(sa), "#2");
      r.add(
          name
              + " "
              + who.getCardsIn(ZoneType.Battlefield).stream().filter(Card::isTapped).count()
              + " "
              + creature.isInZone(ZoneType.Battlefield));
    }
    assertEquals(List.of(), extraQuestions(b), b.text());
    return r;
  }

  @Test
  void onlyAPersonIsAskedForExtras() {
    // What the table did before this spec.
    List<String> paid =
        List.of(
            "Manifold Mouse 4 true", "Rob the Archives 6 true", "Ob Nixilis, the Adversary 9 true");
    assertEquals(paid, othersPayExtras(false));
    assertEquals(paid, othersPayExtras(true));
  }
}
