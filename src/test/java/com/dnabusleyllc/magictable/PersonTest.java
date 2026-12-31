// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.card.CardStateName;
import forge.card.GamePieceType;
import forge.game.GameType;
import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityKey;
import forge.game.ability.SpellAbilityEffect;
import forge.game.card.Card;
import forge.game.card.CardCopyService;
import forge.game.cost.Cost;
import forge.game.mulligan.MulliganService;
import forge.game.phase.PhaseType;
import forge.game.spellability.AlternativeCost;
import forge.game.spellability.OptionalCost;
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
        .addStaticAbility(
            StaticAbility.create(mode + zones + more, c, c.getCurrentState(), true));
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
      assertEquals(
          2, kinds(b, 0).stream().filter("cast"::equals).count(), alike + " " + b.text());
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
        kite.getTriggers().stream().filter(x -> x.getMode() == TriggerType.ChangesZone).findFirst()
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
}
