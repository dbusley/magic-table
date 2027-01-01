// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static com.dnabusleyllc.magictable.SeatText.*;
import static org.junit.jupiter.api.Assertions.*;

import forge.ai.PlayerControllerAi;
import forge.card.mana.ManaCost;
import forge.card.mana.ManaCostShard;
import forge.deck.Deck;
import forge.deck.DeckSection;
import forge.game.GameEntityCounterTable;
import forge.game.GameType;
import forge.game.ability.AbilityFactory;
import forge.game.ability.AbilityKey;
import forge.game.card.Card;
import forge.game.card.CardCollection;
import forge.game.card.CardCollectionView;
import forge.game.card.CardDamageTable;
import forge.game.event.GameEventPlayerPriority;
import forge.game.phase.PhaseType;
import forge.game.player.Player;
import forge.game.player.PlayerView;
import forge.game.replacement.ReplacementEffect;
import forge.game.replacement.ReplacementHandler;
import forge.game.spellability.SpellAbility;
import forge.game.staticability.StaticAbility;
import forge.game.zone.Zone;
import forge.game.zone.ZoneType;
import forge.util.MyRandom;
import java.io.IOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.*;
import java.util.concurrent.TimeUnit;
import org.junit.jupiter.api.BeforeAll;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.Timeout;
import org.junit.jupiter.api.io.TempDir;

/** Brawl and Commander: the decks, the choice of format and what is shown. */
@Timeout(20)
class CommanderTest {
  private static final String DANITHA = "Danitha Capashen, Paragon";
  private static final String TORBRAN = "Torbran, Thane of Red Fell";

  @TempDir Path temp;

  @BeforeAll
  static void cards() {
    new Board();
  }

  private static Board commanderBoard() {
    return new Board(GameType.Commander, false);
  }

  private static Map<String, Object> view(Board b) {
    b.ask(p -> p.chooseSpellAbilityToPlay(), "pass");
    return map(Json.read(b.views().get(b.views().size() - 1)));
  }

  private static Map<String, Object> side(Map<String, Object> view, String who) {
    return map(view.get(who));
  }

  private static List<String> names(Map<String, Object> side) {
    return list(side, "command").stream().map(c -> str(map(c), "name")).toList();
  }

  private static String commanders(Map<String, Object> side) {
    return list(side, "commanders").toString();
  }

  private static String cost(Map<String, Object> view) {
    return str(map(list(side(view, "you"), "commanders").get(0)), "cost");
  }

  private static Map<String, Object> spectate(Board b) {
    return map(Json.read(Duel.spectate(b.game)));
  }

  private static Map<String, Object> player(Board b, int i) {
    return map(list(spectate(b), "players").get(i));
  }

  private static void priority(Board b) {
    b.game.fireEvent(
        new GameEventPlayerPriority(PlayerView.get(b.you), PhaseType.MAIN1, PlayerView.get(b.you)));
  }

  private static void move(Board b, Card c, Player owner, ZoneType zone) {
    owner.getZone(ZoneType.Command).remove(c);
    owner.getZone(zone).add(c);
  }

  private static void move(Board b, Card c, Player owner, ZoneType to, ZoneType from) {
    owner.getZone(from).remove(c);
    owner.getZone(to).add(c);
  }

  /** A seat's controller that writes down that it was asked about a cost. */
  private static final class Asked extends PlayerControllerAi {
    final List<String> asked = new ArrayList<>();

    Asked(Player p) {
      super(p.getGame(), p, p.getLobbyPlayer());
    }

    @Override
    public CardCollectionView chooseCardsToDelve(int genericAmount, CardCollection grave) {
      asked.add("delve");
      return super.chooseCardsToDelve(genericAmount, grave);
    }

    @Override
    public Map<Card, ManaCostShard> chooseCardsForConvokeOrImprovise(
        SpellAbility sa,
        ManaCost manaCost,
        CardCollectionView untappedCards,
        boolean artifacts,
        boolean creatures,
        Integer maxReduction) {
      asked.add("tap");
      return super.chooseCardsForConvokeOrImprovise(
          sa, manaCost, untappedCards, artifacts, creatures, maxReduction);
    }

    @Override
    public StaticAbility chooseSingleStaticAbility(List<StaticAbility> possible) {
      asked.add("order");
      return super.chooseSingleStaticAbility(possible);
    }
  }

  /** Their commander with creatures, an artifact and cards to exile, and this card in hand. */
  private static List<String> costBeside(String commander, String inHand, String cost) {
    Board b = new Board(GameType.Commander, true);
    Card theirs = b.commander(b.them, commander);
    b.theirHand(inHand);
    b.yours("Hill Giant");
    b.yours("Craw Wurm");
    for (String card : List.of("Forest", "Grizzly Bears", "Llanowar Elves", "Mind Stone"))
      b.theirs(card);
    b.theirs("Oketra's Monument");
    b.theirGraveyard("Shock");
    b.theirGraveyard("Shock");
    b.theirLife(10);
    b.step(PhaseType.MAIN1, true);
    Asked seat = new Asked(b.them);
    b.them.addController(1, b.them, seat, false);
    Zone from = theirs.getCastFrom();

    MyRandom.setRandom(new Random(1));
    assertEquals(cost, SeatView.commanders(b.them).get(0).cost(), commander);
    assertEquals(new Random(1).nextInt(), MyRandom.getRandom().nextInt(), commander);
    assertEquals(List.of(), seat.asked, commander);
    assertSame(seat, b.them.getController(), commander);
    assertSame(from, theirs.getCastFrom(), commander);
    b.them.removeController(1, false);

    Map<String, Object> view = view(b);
    assertEquals(cost, str(map(list(side(view, "them"), "commanders").get(0)), "cost"));
    return List.of(b.views().get(0), b.text());
  }

  @Test
  void costDoesNotDependOnAHiddenHand() {
    Random before = MyRandom.getRandom();
    try {
      // Convoke, delve and improvise, and Oketra's Monument takes {1} off a white creature.
      Map<String, String> costs = new LinkedHashMap<>();
      costs.put("Kasla, the Broken Halo", "{2}{W}{U}{R}");
      costs.put("Hogaak, Arisen Necropolis", "{5}{B/G}{B/G}");
      costs.put("Emmara, Voice of the Conclave", "{W}{G}");
      costs.put("The Wandering Rescuer", "{2}{W}{W}");
      costs.put("Ironheart, Clever Champion", "{4}{U}");
      costs.put("Tasigur, the Golden Fang", "{5}{B}");
      costs.forEach(
          (who, cost) ->
              assertEquals(
                  costBeside(who, "Grizzly Bears", cost), costBeside(who, "Island", cost), who));
    } finally {
      MyRandom.setRandom(before);
    }
  }

  @Test
  void freeAndXCostsAreShown() {
    Map<String, List<String>> costs = new LinkedHashMap<>();
    costs.put("Rograkh, Son of Rohgahh", List.of("{0}", "{2}"));
    costs.put("Mikaeus, the Lunarch", List.of("{X}{W}", "{X}{2}{W}"));
    costs.put("Omarthis, Ghostfire Initiate", List.of("{X}{X}", "{X}{X}{2}"));
    // It has no mana cost, so there is none to show.
    costs.put("Asmoranomardicadaistinaculdacar", List.of("", ""));
    costs.forEach(
        (who, want) -> {
          Board b = commanderBoard();
          Card mine = b.commander(b.you, who);
          assertEquals(want.get(0), SeatView.commanders(b.you).get(0).cost(), who);
          b.you.incCommanderCast(mine);
          assertEquals(want.get(1), SeatView.commanders(b.you).get(0).cost(), who);
        });
  }

  /** A person's board with these commanders of yours in the command zone, as a game has them. */
  private static Board mine(GameType format, String... names) {
    Board b = new Board(format, true);
    for (String name : names) b.commander(b.you, name);
    b.you.createCommanderEffect();
    return b;
  }

  /** The names of the cards that the view offers to cast, one for each choice. */
  private static List<String> offered(Board b) {
    return list(map(view(b).get("question")), "choices").stream()
        .map(c -> map(c))
        .filter(c -> str(c, "kind").equals("cast"))
        .map(c -> str(map(c.get("card")), "name"))
        .toList();
  }

  private static int count(String text, String part) {
    return (text.length() - text.replace(part, "").length()) / part.length();
  }

  @Test
  void theCommanderIsOfferedOnce() {
    for (GameType format : List.of(GameType.Commander, GameType.Brawl)) {
      Board b = mine(format, DANITHA);
      Card danitha = b.you.getCommanders().get(0);
      b.yours("Plains");
      b.yours("Plains");
      b.yours("Plains");
      assertEquals(List.of(DANITHA), offered(b), format.toString());
      assertEquals(1, count(b.text(), "cast " + DANITHA), b.text());
      // Cast once: two more mana, and with one too few it is not offered.
      b.you.incCommanderCast(danitha);
      b.yours("Plains");
      assertEquals(List.of(), offered(b), format.toString());
      b.yours("Plains");
      assertEquals(List.of(DANITHA), offered(b), format.toString());

      // Partners have one each.
      Board two = mine(format, "Ardenn, Intrepid Archaeologist", "Prava of the Steel Legion");
      for (int i = 0; i < 6; i++) two.yours("Plains");
      assertEquals(
          List.of("Ardenn, Intrepid Archaeologist", "Prava of the Steel Legion"),
          offered(two).stream().sorted().toList());

      // One choice for each set of optional costs.
      Board kicked = mine(format, "Josu Vess, Lich Knight");
      for (int i = 0; i < 10; i++) kicked.yours("Swamp");
      assertEquals(2, offered(kicked).size(), kicked.text());
      String plain = "cast Josu Vess, Lich Knight {{2}{B}{B}}";
      assertEquals(1, count(kicked.text(), plain), kicked.text());

      // And one for each face.
      Board faces = mine(format, "Esika, God of the Tree");
      for (String land : List.of("Plains", "Island", "Swamp", "Mountain", "Forest"))
        for (int i = 0; i < 2; i++) faces.yours(land);
      assertEquals(2, offered(faces).size(), faces.text());
    }
    // Another alternative cost, or another cost, is another choice.
    String kolaghan = "Kolaghan, the Storm's Fury";
    Board dash = mine(GameType.Commander, kolaghan);
    for (int i = 0; i < 3; i++) dash.yours("Swamp");
    for (int i = 0; i < 2; i++) dash.yours("Mountain");
    // Dash costs what the card does.
    assertEquals(List.of(kolaghan, kolaghan), offered(dash), dash.text());
    Board suns = mine(GameType.Commander, DANITHA);
    suns.yours("Fist of Suns");
    for (String land : List.of("Plains", "Island", "Swamp", "Mountain", "Forest")) suns.yours(land);
    assertEquals(2, offered(suns).size(), suns.text());
    assertEquals(1, count(suns.text(), "{{W}{U}{B}{R}{G}}"), suns.text());
    // A seat that is not a person's gets it once too.
    Board b = new Board(GameType.Commander, false);
    b.commander(b.you, DANITHA);
    b.you.createCommanderEffect();
    for (int i = 0; i < 3; i++) b.yours("Plains");
    assertEquals(List.of(DANITHA), offered(b), b.text());
    // Cards in other zones are offered as before: two of a name are two choices, and so are two
    // ways to the same spell from the graveyard.
    Board hand = mine(GameType.Commander, DANITHA);
    hand.inHand("Savannah Lions");
    hand.inHand("Savannah Lions");
    hand.yours("Plains");
    assertEquals(List.of("Savannah Lions", "Savannah Lions"), offered(hand));
    Board twice = mine(GameType.Commander, DANITHA);
    twice.yours("Karador, Ghost Chieftain");
    twice.yours("Karador, Ghost Chieftain");
    twice.yourGraveyard("Savannah Lions");
    twice.yours("Plains");
    assertTrue(offered(twice).size() > 1, twice.text());
  }

  private static Card battlefield(Board b, Card c) {
    move(b, c, c.getOwner(), ZoneType.Battlefield);
    return c;
  }

  private static List<String> zone(Board b, ZoneType zone) {
    return b.you.getCardsIn(zone).stream().map(Card::getName).sorted().toList();
  }

  private static String lastTitle(Board b) {
    Map<String, Object> view = map(Json.read(b.views().get(b.views().size() - 1)));
    return str(map(view.get("question")), "title");
  }

  /** The cards that the last view tells about. */
  private static Set<String> told(Board b) {
    return map(map(Json.read(b.views().get(b.views().size() - 1))).get("cards")).keySet();
  }

  private static String wouldGo(String name, String place) {
    return name + " would go to your " + place + ". Put it into the command zone instead?";
  }

  @Test
  void backFromTheHandOrTheLibrary() {
    for (GameType format : List.of(GameType.Commander, GameType.Brawl)) {
      for (ZoneType to : List.of(ZoneType.Hand, ZoneType.Library)) {
        for (String answer : List.of("yes", "no")) {
          Board b = mine(format, DANITHA);
          Card c = battlefield(b, b.you.getCommanders().get(0));
          b.ask(
              p ->
                  to == ZoneType.Hand
                      ? b.game.getAction().moveToHand(c, null)
                      : b.game.getAction().moveToLibrary(c, null),
              answer);
          String where = format + " " + to + " " + answer;
          assertEquals(wouldGo(DANITHA, to.name().toLowerCase()), lastTitle(b), where);
          assertEquals(1, b.views().size(), where);
          ZoneType now = answer.equals("yes") ? ZoneType.Command : to;
          assertTrue(zone(b, now).contains(DANITHA), where);
          assertEquals(List.of(), zone(b, ZoneType.Battlefield), where);
        }
      }
    }
    // Partners that leave together: each question names its own card.
    String ardenn = "Ardenn, Intrepid Archaeologist", prava = "Prava of the Steel Legion";
    Board b = mine(GameType.Commander, ardenn, prava);
    List<Card> both = new ArrayList<>(b.you.getCommanders());
    both.forEach(c -> battlefield(b, c));
    b.ask(p -> b.game.getAction().moveToHand(both.get(0), null), "yes");
    assertEquals(wouldGo(ardenn, "hand"), lastTitle(b));
    b.ask(p -> b.game.getAction().moveToHand(both.get(1), null), "no");
    assertEquals(wouldGo(prava, "hand"), lastTitle(b));
    assertEquals(List.of(prava), zone(b, ZoneType.Hand));
    // The view tells about the card that asks, also from the library, where no other part has it.
    Board deep = mine(GameType.Commander, DANITHA);
    Card top = battlefield(deep, deep.you.getCommanders().get(0));
    deep.ask(p -> deep.game.getAction().moveToLibrary(top, null), "no");
    Card buried = deep.you.getCardsIn(ZoneType.Library).get(0);
    deep.ask(p -> deep.game.getAction().moveToHand(buried, null), "no");
    assertEquals(wouldGo(DANITHA, "hand"), lastTitle(deep));
    assertTrue(told(deep).contains(DANITHA), told(deep).toString());
  }

  private static boolean apply(Board b, ReplacementEffect re, SpellAbility sa) {
    return b.ask(p -> p.confirmReplacementEffect(re, sa, b.you, "Do it?"), "yes");
  }

  /** What the commander's move to the hand replaces, as Forge tells it to the controller. */
  private static SpellAbility replaced(ReplacementEffect re, Card c, Object destination) {
    SpellAbility sa = re.ensureAbility();
    Map<AbilityKey, Object> params = AbilityKey.newMap();
    if (destination != null) params.put(AbilityKey.Destination, destination);
    sa.setReplacingObject(AbilityKey.Card, c);
    sa.setReplacingObject(AbilityKey.OriginalParams, params);
    return sa;
  }

  @Test
  void otherReplacementsAskAsBefore() {
    Board b = mine(GameType.Commander, DANITHA);
    Card c = b.you.getCommanders().get(0);
    ReplacementEffect commander =
        b.you.getCardsIn(ZoneType.Command).stream()
            .flatMap(x -> x.getReplacementEffects().stream())
            .filter(x -> x.hasParam("CommanderMoveReplacement"))
            .findFirst()
            .get();
    // Without the place, or without the card, it asks as for any effect.
    apply(b, commander, null);
    assertEquals("Apply? Do it?", lastTitle(b));
    apply(b, commander, replaced(commander, c, null));
    assertEquals("Apply? Do it?", lastTitle(b));
    apply(b, commander, replaced(commander, c, ZoneType.Graveyard));
    assertEquals("Apply? Do it?", lastTitle(b));
    apply(b, commander, replaced(commander, null, ZoneType.Hand));
    assertEquals("Apply? Do it?", lastTitle(b));
    apply(b, commander, replaced(commander, c, ZoneType.Hand));
    assertEquals(wouldGo(DANITHA, "hand"), lastTitle(b));
    // Under the name of something else it is named as the card that it is.
    c.setName("Grizzly Bears");
    apply(b, commander, replaced(commander, c, ZoneType.Library));
    assertEquals(wouldGo(DANITHA, "library"), lastTitle(b));
    // Their commander, when you decide for them: it is not going to your hand.
    Card theirs = b.commander(b.them, TORBRAN);
    apply(b, commander, replaced(commander, theirs, ZoneType.Hand));
    assertEquals("Apply? Do it?", lastTitle(b));
    // Another effect on your commander.
    ReplacementEffect other =
        ReplacementHandler.parseReplacement(
            "Event$ Moved | ValidCard$ Card.Self | Destination$ Hand | Optional$ True", c, true);
    other.setOverridingAbility(AbilityFactory.getAbility("DB$ GainLife | LifeAmount$ 1", c));
    apply(b, other, replaced(other, c, ZoneType.Hand));
    assertEquals("Apply? Do it?", lastTitle(b));
  }

  @Test
  void backFromTheGraveyardOrExile() {
    for (GameType format : List.of(GameType.Commander, GameType.Brawl)) {
      for (ZoneType to : List.of(ZoneType.Graveyard, ZoneType.Exile)) {
        for (String answer : List.of("yes", "no")) {
          Board b = mine(format, DANITHA);
          Card c = battlefield(b, b.you.getCommanders().get(0));
          if (to == ZoneType.Graveyard) b.game.getAction().moveToGraveyard(c, null);
          else b.game.getAction().exile(c, null, null);
          assertEquals(List.of(DANITHA), zone(b, to));
          assertEquals(0, b.views().size(), "asked before it got there");
          b.ask(p -> b.game.getAction().checkStateEffects(true), answer);
          String where = format + " " + to + " " + answer;
          assertEquals(
              DANITHA
                  + ": "
                  + DANITHA
                  + ": If a commander is in a graveyard or in exile and that card was put into that"
                  + " zone since the last time state-based actions were checked, its owner may"
                  + " put it into the command zone.",
              lastTitle(b),
              where);
          ZoneType now = answer.equals("yes") ? ZoneType.Command : to;
          assertTrue(zone(b, now).contains(DANITHA), where);
          // It is not asked again: the answer that is ready is not taken.
          b.ask(p -> b.game.getAction().checkStateEffects(true), "yes");
          assertEquals(1, b.views().size(), where);
          assertTrue(zone(b, now).contains(DANITHA), where);
          b.seat.in.clear();
        }
      }
    }
  }

  @Test
  void eachPartnerHasItsOwnCostAndCasts() {
    Board b = commanderBoard();
    b.commander(b.you, DANITHA);
    b.commander(b.them, "Ardenn, Intrepid Archaeologist");
    Card akroma = b.commander(b.them, "Akroma, Vision of Ixidor");
    b.them.incCommanderCast(akroma);
    Duel.watch(b.game);
    priority(b);
    assertEquals(
        List.of(Map.of("n", DANITHA, "cast", 0, "cost", "{2}{W}")), list(player(b, 0), "cmd"));
    assertEquals(
        List.of(
            Map.of("n", "Ardenn, Intrepid Archaeologist", "cast", 0, "cost", "{2}{W}"),
            Map.of("n", "Akroma, Vision of Ixidor", "cast", 1, "cost", "{7}{W}{W}")),
        list(player(b, 1), "cmd"));
  }

  @Test
  void aFileThatIsNotTextIsRefused() throws Exception {
    String good = with("1 " + DANITHA + "\n", "99 Plains\n");
    Path file = temp.resolve("my.txt");
    for (byte[] bytes :
        List.of(
            (good + "// Lim-D\u00fbl\n").getBytes(StandardCharsets.ISO_8859_1),
            good.getBytes(StandardCharsets.UTF_16),
            good.getBytes(StandardCharsets.UTF_16LE),
            new byte[] {(byte) 0xff, 0, 1, 2})) {
      Files.write(file, bytes);
      assertEquals("my.txt is not a text file in UTF-8.", unread(file));
    }
    // Neither says where the folder is.
    assertEquals("none.txt cannot be read.", unread(temp.resolve("none.txt")));
    assertEquals(temp.getFileName() + " cannot be read.", unread(temp));

    // The mark that some editors put first is read over.
    accepted("\uFEFF" + good, GameType.Commander);
    String marked = deck("\uFEFF" + good).toString();
    assertEquals(
        "my.txt has a commander. It needs the format brawl or commander.",
        assertThrows(Duel.Refused.class, () -> Duel.load(marked)).getMessage());
  }

  private static String unread(Path file) {
    return assertThrows(Duel.Refused.class, () -> Duel.load(file.toString(), GameType.Commander))
        .getMessage();
  }

  @Test
  void constructedHasNothingNew() {
    Board b = new Board();
    b.yours("Mountain");
    b.effect(b.you, "Emblem — Test");
    b.effect(b.them, "Emblem — Test");
    // Even a card that says it is a commander shows nothing here.
    Card torbran = b.commander(b.them, TORBRAN);
    move(b, torbran, b.them, ZoneType.Battlefield);
    hit(b, b.you, torbran, 3, true);
    move(b, torbran, b.them, ZoneType.Command, ZoneType.Battlefield);
    // As a card can in the middle of a game.
    b.game.getRules().addAppliedVariant(GameType.Commander);
    Duel.watch(b.game);
    priority(b);
    String spectate = Duel.spectate(b.game);
    for (String key : List.of("\"cz\"", "\"cmd\"", "\"cd\"", "Emblem"))
      assertFalse(spectate.contains(key), key);
    view(b);
    String view = b.views().get(0);
    for (String key : List.of("\"command\"", "\"commanders\"", "\"commanderDamage\"", "Emblem"))
      assertFalse(view.contains(key), key);
    assertEquals(List.of(), SeatView.command(b.you));
    assertEquals(List.of(), SeatView.commanders(b.them));
    assertEquals(List.of(), SeatView.commanderDamage(b.you));
  }

  @Test
  void thirdLineNamesTheFormat() {
    Map<String, List<Object>> good = new LinkedHashMap<>();
    good.put("KEY", List.of(GameType.Constructed, false, false));
    good.put("KEY 1", List.of(GameType.Constructed, true, false));
    good.put("KEY brawl", List.of(GameType.Brawl, false, false));
    good.put("KEY commander 1 2", List.of(GameType.Commander, true, true));
    good.put("KEY commander 2", List.of(GameType.Commander, false, true));
    good.forEach(
        (line, want) -> {
          boolean[] people = Duel.people(line);
          assertEquals(want, List.of(Duel.format(line), people[0], people[1]), line);
        });
    for (String line :
        List.of("KEY Brawl", "KEY 1 brawl", "KEY brawl commander", "KEY modern", "KEY brawl 3")) {
      assertThrows(IllegalArgumentException.class, () -> Duel.format(line), line);
      assertThrows(IllegalArgumentException.class, () -> Duel.people(line), line);
    }
  }

  private Path deck(String text) throws IOException {
    return Files.writeString(temp.resolve("my.txt"), text);
  }

  @Test
  void goodDecks() throws Exception {
    Map<String, GameType> mine =
        Map.of(
            "decks/brawl/torbran.txt", GameType.Brawl,
            "decks/commander/danitha.txt", GameType.Commander);
    for (var e : mine.entrySet()) {
      Deck d = Duel.load(e.getKey(), e.getValue());
      assertEquals(99, d.getMain().countAll(), e.getKey());
      assertEquals(1, d.getCommanders().size(), e.getKey());
    }
    assertEquals(
        TORBRAN,
        Duel.load("decks/brawl/torbran.txt", GameType.Brawl).getCommanders().get(0).getName());
    // As Arena exports it, with cards before the first heading too.
    String arena =
        """
        About
        Name My deck
        1 Black Lotus

        Commander
        1 Danitha Capashen, Paragon (DOM) 12

        Deck
          1 Sol Ring (C21) 263
        1 Arcane Signet (ELD)
        97 Plains (PLST) M21-1
        """;
    Deck d = Duel.load(deck(arena).toString(), GameType.Commander);
    assertEquals(99, d.getMain().countAll());
    assertEquals(1, d.get(DeckSection.Commander).countByName(DANITHA));
    assertEquals(1, d.getMain().countByName("Sol Ring"));
    assertEquals("my", d.getName());
    String first = "99 Plains\nCommander\n1 " + DANITHA + "\n";
    assertEquals(99, Duel.load(deck(first).toString(), GameType.Brawl).getMain().countAll());
  }

  private String refusal(String text, GameType type) throws IOException {
    String file = deck(text).toString();
    return assertThrows(Duel.Refused.class, () -> Duel.load(file, type), text).getMessage();
  }

  private void accepted(String text, GameType type) throws Exception {
    Duel.load(deck(text).toString(), type);
  }

  private static String with(String commanders, String cards) {
    return "Commander\n" + commanders + "Deck\n" + cards;
  }

  @Test
  void badDecks() throws Exception {
    GameType c = GameType.Commander, b = GameType.Brawl;
    String danitha = "1 " + DANITHA + "\n";
    String no = "my.txt does not fit Commander: ";
    assertEquals(no + "doesn't have a commander", refusal("Deck\n99 Plains\n", c));
    assertEquals(
        no + "has an illegal commander", refusal(with("1 Serra Angel\n", "99 Plains\n"), c));
    assertEquals(
        no + "has an illegal commander partnership",
        refusal(with(danitha + "1 Ardenn, Intrepid Archaeologist\n", "98 Plains\n"), c));
    assertEquals(
        no + "should have at least 99 cards besides the commander",
        refusal(with(danitha, "98 Plains\n"), c));
    assertEquals(
        no + "should have no more than 99 cards besides the commander",
        refusal(with(danitha, "100 Plains\n"), c));
    assertEquals(
        no + "must not contain more than 1 copies of the card Sol Ring",
        refusal(with(danitha, "2 Sol Ring\n97 Plains\n"), c));
    assertEquals(
        no + "must not contain more than 1 copies of the card " + DANITHA,
        refusal(with(danitha, danitha + "98 Plains\n"), c));
    assertEquals(
        no
            + "contains one or more cards that do not match the commanders color identity:"
            + " Lightning Strike, Shock",
        refusal(with(danitha, "1 Shock\n1 Lightning Strike\n97 Plains\n"), c));
    assertEquals(
        no + "there is no card \"Serra Angle\"",
        refusal(with(danitha, "1 Serra Angle\n98 Plains\n"), c));
    assertEquals(
        no + "there is no card \"Sol Ring|C21\"",
        refusal(with(danitha, "1 Sol Ring|C21\n98 Plains\n"), c));
    assertEquals(
        no + "line 5 is not understood: Sideboard",
        refusal(with(danitha, "99 Plains\nSideboard\n1 Shock\n"), c));
    assertEquals(no + "line 1 is not understood: Companion", refusal("Companion\n1 Lurrus\n", c));
    assertEquals(no + "line 4 is not understood: Plains", refusal(with(danitha, "Plains\n"), c));
    assertEquals(
        no + "line 4 is not understood: 99999999999 Plains",
        refusal(with(danitha, "99999999999 Plains\n"), c));
    // About ends at a heading, a refused one too.
    assertEquals(
        no + "line 3 is not understood: Sideboard", refusal("About\nName x\nSideboard\n", c));
    assertEquals(
        no + "line 3 is not understood: Companion", refusal("About\nName x\nCompanion\n", c));
    assertEquals(
        "my.txt does not fit Brawl: there is no card \"Nope\"", refusal("1 Nope\n1 Nah\n", b));

    accepted(
        with("1 Ardenn, Intrepid Archaeologist\n1 Prava of the Steel Legion\n", "98 Plains\n"), c);
    accepted(with("1 Ayara, First of Locthwain\n", "40 Rat Colony\n59 Swamp\n"), c);
    String walker = with("1 Teferi, Hero of Dominaria\n", "99 Plains\n");
    accepted(walker, b);
    assertEquals(no + "has an illegal commander", refusal(walker, c));

    // A Constructed deck is read as before, but for one with a commander.
    String file = deck(with(danitha, "99 Plains\n")).toString();
    assertEquals(
        "my.txt has a commander. It needs the format brawl or commander.",
        assertThrows(Duel.Refused.class, () -> Duel.load(file)).getMessage());
    Deck plain = Duel.load(deck("4 Shock\n\n 20 Mountain \n").toString());
    assertEquals(24, plain.getMain().countAll());
  }

  /** The process, given these seats and this third line. Its exit code, stdout and stderr. */
  private Process duel(String name, String seat1, String seat2, String referee) throws Exception {
    Path dir = Files.createDirectory(temp.resolve(name));
    Process p =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-Xmx1g",
                "-XX:TieredStopAtLevel=1",
                "-Dport=0",
                "-Dlinger=0",
                "-Ddir=" + dir,
                "-Dres=" + System.getProperty("res"),
                "-Dempty=" + System.getProperty("empty"),
                "-cp",
                System.getProperty("java.class.path"),
                Duel.class.getName())
            .redirectOutput(dir.resolve("out.txt").toFile())
            .redirectError(dir.resolve("err.txt").toFile())
            .start();
    try (var in = p.getOutputStream()) {
      in.write((seat1 + "\n" + seat2 + "\n" + referee + "\n").getBytes(StandardCharsets.UTF_8));
    }
    return p;
  }

  /** A process to start. last is its last line on stderr, or null if it is to be let in. */
  private record Start(String name, String seat1, String seat2, String referee, String last) {}

  /** Waits until the process has ended or said ready, and checks which it was. */
  private void expect(Start start, Process p, long end) throws Exception {
    Path dir = temp.resolve(start.name());
    boolean ready = false;
    while (p.isAlive() && !ready) {
      assertTrue(System.nanoTime() < end, "still running: " + start.name());
      Thread.sleep(20);
      ready = Files.readString(dir.resolve("out.txt")).contains("ready");
    }
    ready = Files.readString(dir.resolve("out.txt")).contains("ready");
    List<String> err = Files.readAllLines(dir.resolve("err.txt"));
    String told = start.name() + ": " + String.join("\n", err);
    if (start.last() == null) {
      assertTrue(ready, "not let in, " + told);
      return;
    }
    assertFalse(ready, "printed ready: " + start.name());
    assertEquals(start.last(), err.isEmpty() ? "" : err.get(err.size() - 1), start.name());
    assertEquals(1, p.exitValue(), told);
  }

  // More than the class allows: the processes may take turns, and one that hangs is to be named.
  @Test
  @Timeout(50)
  void refusedBeforeTheGame() throws Exception {
    Path good = Path.of("decks/brawl/torbran.txt").toAbsolutePath();
    Path other = Path.of("decks/commander/danitha.txt").toAbsolutePath();
    Path bad =
        Files.writeString(temp.resolve("Jötun.txt"), with("1 " + TORBRAN + "\n", "99 Jötun\n"));
    Path worse = Files.writeString(temp.resolve("first.txt"), "Sideboard\n");
    Path red = Path.of("decks/red.txt").toAbsolutePath();
    Path misspelled = Files.writeString(temp.resolve("my.txt"), "4 Lightnig Strike\n20 Mountain\n");
    String only = "Refused: Only Forge's AI and people can play ";
    List<Start> all =
        List.of(
            // The first seat's deck is fine, so it is the second's that is named.
            new Start(
                "deck",
                "Ada AI " + good,
                "Ben AI " + bad,
                "admin brawl",
                "Refused: Jötun.txt does not fit Brawl: there is no card \"Jötun\""),
            new Start(
                "format",
                "Ada AI " + good,
                "Ben AI " + good,
                "admin",
                "Refused: torbran.txt has a commander. It needs the format brawl or commander."),
            new Start(
                "seat",
                "Ada AI " + good,
                "Ben b " + good,
                "admin brawl 1",
                only + "Brawl for now."),
            new Start(
                "first",
                "Ada a " + other,
                "Ben AI " + other,
                "admin commander 2",
                only + "Commander for now."),
            // The first seat's deck is reported before the second's.
            new Start(
                "both",
                "Ada AI " + worse,
                "Ben AI " + bad,
                "admin brawl",
                "Refused: first.txt does not fit Brawl: line 1 is not understood: Sideboard"),
            // A Constructed deck, in the second seat.
            new Start(
                "card",
                "Ada AI " + red,
                "Ben AI " + misspelled,
                "admin",
                "Refused: my.txt: there is no card \"Lightnig Strike\""),
            // Forge's AI may play both seats.
            new Start("ai", "Ada AI " + other, "Ben AI " + other, "admin commander", null));
    // Each one loads the card data, so a small computer starts few at a time.
    int atOnce = Math.max(2, Runtime.getRuntime().availableProcessors() / 2);
    for (int from = 0; from < all.size(); from += atOnce) {
      List<Start> some = all.subList(from, Math.min(all.size(), from + atOnce));
      List<Process> started = new ArrayList<>();
      try {
        for (Start s : some) started.add(duel(s.name(), s.seat1(), s.seat2(), s.referee()));
        long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(25);
        for (int i = 0; i < some.size(); i++) expect(some.get(i), started.get(i), end);
      } finally {
        started.forEach(Process::destroyForcibly);
      }
    }
  }

  @Test
  void costToCastNow() {
    Board b = new Board(GameType.Commander, true);
    Card mine = b.commander(b.you, DANITHA);
    b.commander(b.them, TORBRAN);
    b.effect(b.them, "Emblem — Test");
    b.effect(b.them, "Some Effect");
    // It is worked out on a copy of the spell, which leaves the card's own as it was.
    Object asked = mine.getFirstSpellAbility().getActivatingPlayer();
    assertEquals("{2}{W}", SeatView.commanders(b.you).get(0).cost());
    assertEquals(asked, mine.getFirstSpellAbility().getActivatingPlayer());
    Duel.watch(b.game);
    // Before anyone has had priority there is no cost.
    assertEquals(List.of(Map.of("n", DANITHA, "cast", 0, "cost", "")), list(player(b, 0), "cmd"));
    Map<String, Object> view = view(b);
    assertEquals(List.of(DANITHA), names(side(view, "you")));
    assertEquals(List.of(TORBRAN, "Emblem — Test"), names(side(view, "them")));
    assertEquals("{2}{W}", cost(view));
    assertEquals("{1}{R}{R}{R}", str(map(list(side(view, "them"), "commanders").get(0)), "cost"));
    // The card in the command zone is described like any other.
    assertTrue(map(view.get("cards")).containsKey(TORBRAN), view.toString());

    priority(b);
    assertHas(b, "\"cz\":[{\"i\":" + mine.getId() + ",\"n\":\"" + DANITHA + "\"}]");
    assertHas(b, "\"cost\":\"{2}{W}\"");
    assertEquals(
        List.of(TORBRAN, "Emblem — Test"),
        list(player(b, 1), "cz").stream().map(c -> str(map(c), "n")).toList());
    assertTrue(map(spectate(b).get("cards")).containsKey(DANITHA));
    assertEquals(List.of(), list(player(b, 0), "cd"));

    b.you.incCommanderCast(mine);
    assertEquals("{4}{W}", cost(view(b)));
    b.theirs("Sphere of Resistance");
    var before = mine.getCastFrom();
    assertEquals("{5}{W}", cost(view(b)));
    assertEquals(before, mine.getCastFrom());
    // What was kept is old until the next priority.
    assertHas(b, "\"cost\":\"{2}{W}\"");
    priority(b);
    assertHas(b, "\"cmd\":[{\"n\":\"" + DANITHA + "\",\"cast\":1,\"cost\":\"{5}{W}\"}]");

    // In play it has none, whether or not anyone has had priority since.
    move(b, mine, b.you, ZoneType.Battlefield);
    assertEquals("", cost(view(b)));
    assertEquals("", str(map(list(player(b, 0), "cmd").get(0)), "cost"));
    assertEquals(1, num(map(list(player(b, 0), "cmd").get(0)), "cast"));
  }

  private static void assertHas(Board b, String part) {
    String all = Duel.spectate(b.game);
    assertTrue(all.contains(part), part + " is not in " + all);
  }

  /** Working out a cost must not ask anyone anything, and a cost that fails is left empty. */
  @Test
  void aCostAsksNothingAndMayFail() {
    Board b = new Board(GameType.Commander, true);
    b.commander(b.you, "Tasigur, the Golden Fang");
    b.yourGraveyard("Island");
    b.yourGraveyard("Shock");
    // What a player may exile to pay is not taken off.
    assertEquals("{5}{B}", SeatView.commanders(b.you).get(0).cost());
    assertEquals(2, b.you.getCardsIn(ZoneType.Graveyard).size());
    assertEquals("", b.text());

    Card broken = b.commander(b.them, TORBRAN);
    broken
        .getCurrentState()
        .addStaticAbility(
            StaticAbility.create(
                "Mode$ SetCost | EffectZone$ All | ValidCard$ Card.Self | Type$ Spell"
                    + " | Amount$ broken",
                broken,
                broken.getCurrentState(),
                true));
    b.game.getAction().checkStaticAbilities();
    var before = broken.getCastFrom();
    var seat = b.them.getController();
    assertEquals(List.of(new SeatView.Commander(TORBRAN, 0, "")), SeatView.commanders(b.them));
    assertEquals(before, broken.getCastFrom());
    // The controller that stood in is gone, also after a cost that failed.
    assertSame(seat, b.them.getController());
  }

  private static void hit(Board b, Player to, Card from, int amount, boolean combat) {
    to.addDamageAfterPrevention(amount, from, null, combat, new GameEntityCounterTable());
  }

  @Test
  void commanderDamage() {
    Board b = commanderBoard();
    Card mine = b.commander(b.you, DANITHA);
    Card theirs = b.commander(b.them, TORBRAN);
    Card bears = b.theirs("Grizzly Bears");
    move(b, theirs, b.them, ZoneType.Battlefield);
    hit(b, b.you, bears, 2, true);
    hit(b, b.you, theirs, 3, false);
    assertEquals(List.of(), SeatView.commanderDamage(b.you));
    hit(b, b.you, theirs, 3, true);
    hit(b, b.you, theirs, 1, true);
    assertEquals(List.of(new SeatView.Struck("Them", TORBRAN, 4)), SeatView.commanderDamage(b.you));
    assertEquals(List.of(), SeatView.commanderDamage(b.them));
    // Whose commander it is, not who controls it.
    mine.setController(b.them, b.game.getNextTimestamp());
    move(b, mine, b.you, ZoneType.Battlefield);
    hit(b, b.them, mine, 5, true);
    assertEquals(List.of(new SeatView.Struck("You", DANITHA, 5)), SeatView.commanderDamage(b.them));
    Map<String, Object> view = view(b);
    assertEquals(
        List.of(Map.of("by", "Them", "name", TORBRAN, "damage", 4)),
        list(side(view, "you"), "commanderDamage"));
    assertHas(b, "\"cd\":[{\"by\":\"Them\",\"n\":\"" + TORBRAN + "\",\"d\":4}]");
    assertHas(b, "\"cd\":[{\"by\":\"You\",\"n\":\"" + DANITHA + "\",\"d\":5}]");

    Board brawl = new Board(GameType.Brawl, false);
    Card torbran = brawl.commander(brawl.them, TORBRAN);
    move(brawl, torbran, brawl.them, ZoneType.Battlefield);
    hit(brawl, brawl.you, torbran, 4, true);
    assertEquals(List.of(new SeatView.Commander(TORBRAN, 0, "")), SeatView.commanders(brawl.them));
    assertEquals(List.of(), SeatView.commanderDamage(brawl.you));
    assertEquals(List.of(), list(player(brawl, 0), "cd"));
  }

  @Test
  void aFaceDownCommander() {
    Board b = commanderBoard();
    Card theirs = b.commander(b.them, TORBRAN);
    int seen = num(map(list(side(view(b), "them"), "command").get(0)), "id");
    move(b, theirs, b.them, ZoneType.Battlefield);
    b.faceDown(theirs);
    Map<String, Object> them = side(view(b), "them");
    Map<String, Object> down = map(list(them, "battlefield").get(0));
    assertEquals(1000001, num(down, "id"), them.toString());
    assertNotEquals(seen, num(down, "id"));
    assertFalse(down.containsKey("name"), down.toString());
    assertEquals(List.of(Map.of("name", TORBRAN)), list(them, "commanders"));

    hit(b, b.you, theirs, 3, true);
    Map<String, Object> view = view(b);
    assertEquals(
        List.of(Map.of("by", "Them", "name", TORBRAN, "damage", 3)),
        list(side(view, "you"), "commanderDamage"));
    // The list of damage and the list of commanders, and nothing else.
    assertEquals(3, b.views().get(2).split(TORBRAN, -1).length, b.views().get(2));
    assertFalse(b.text().matches("(?s).*\\bid" + seen + "\\b.*"), b.text());
    assertEquals(1000001, num(map(list(side(view, "them"), "battlefield").get(0)), "id"));
  }

  /** Their commander has been cast once, has hit you, and now lies in this zone. */
  private static List<String> hidden(ZoneType where) {
    Board b = commanderBoard();
    b.yourLibrary("Island");
    b.commander(b.you, DANITHA);
    Card theirs = b.commander(b.them, TORBRAN);
    // The same two cards are made in both, and only change places.
    Card other = b.nowhere(b.them, "Island");
    Duel.watch(b.game);
    priority(b);
    b.them.incCommanderCast(theirs);
    hit(b, b.you, theirs, 3, true);
    move(b, theirs, b.them, where);
    b.them.getZone(where == ZoneType.Hand ? ZoneType.Library : ZoneType.Hand).add(other);
    view(b);
    Map<String, Object> seen = player(b, 1);
    return List.of(b.views().get(0), seen.get("cmd").toString(), seen.get("cz").toString());
  }

  @Test
  void hiddenCommanderStaysHidden() {
    List<String> hand = hidden(ZoneType.Hand), library = hidden(ZoneType.Library);
    assertEquals(hand, library);
    Map<String, Object> them = side(map(Json.read(hand.get(0))), "them");
    assertEquals(1, num(them, "handSize"));
    assertEquals(1, num(them, "library"));
    assertEquals(List.of(), names(them));
    assertEquals(List.of(Map.of("name", TORBRAN, "cast", 1)), list(them, "commanders"));
    assertFalse(map(map(Json.read(hand.get(0))).get("cards")).containsKey(TORBRAN));

    // Face down it is still named the same, and has no cost.
    Board b = commanderBoard();
    Card theirs = b.commander(b.them, TORBRAN);
    move(b, theirs, b.them, ZoneType.Battlefield);
    b.faceDown(theirs);
    assertEquals(List.of(new SeatView.Commander(TORBRAN, 0, "")), SeatView.commanders(b.them));
  }

  // Spec 097

  /** Puts a commander of this player on the battlefield, under this player's control. */
  private static void fields(Board b, Card c, Player holder) {
    c.getOwner().getZone(ZoneType.Command).remove(c);
    c.setController(holder, b.game.getNextTimestamp());
    holder.getZone(ZoneType.Battlefield).add(c);
  }

  @Test
  void onlyTheOwnerIsAskedAboutTheirCommander() {
    for (GameType format : List.of(GameType.Commander, GameType.Brawl)) {
      for (boolean mine : List.of(true, false)) {
        for (boolean stolen : List.of(false, true)) {
          for (ZoneType to :
              List.of(ZoneType.Graveyard, ZoneType.Exile, ZoneType.Hand, ZoneType.Library)) {
            Board b = Board.twoPeople(format);
            Card c = b.commander(b.you, DANITHA);
            Card other = b.commander(b.them, TORBRAN);
            b.you.createCommanderEffect();
            b.them.createCommanderEffect();
            if (!mine) c = other;
            Player owner = c.getOwner(), opponent = mine ? b.them : b.you;
            String where = format + " " + owner + " " + to + (stolen ? ", stolen" : "");
            fields(b, c, stolen ? opponent : owner);
            ClaudeController theirs = (ClaudeController) b.them.getController();
            b.pilot.batchTurn = theirs.batchTurn = b.game.getPhaseHandler().getTurn();
            // Both have an answer ready, so that a wrong one asked does not wait for ever.
            b.seat.in.add("yes");
            b.theirSeat.in.add("yes");
            Card moved = c;
            if (to == ZoneType.Hand) b.game.getAction().moveToHand(moved, null);
            else if (to == ZoneType.Library) b.game.getAction().moveToLibrary(moved, null);
            else {
              if (to == ZoneType.Graveyard) b.game.getAction().moveToGraveyard(moved, null);
              else b.game.getAction().exile(moved, null, null);
              b.game.getAction().checkStateEffects(true);
            }
            assertEquals(mine ? 1 : 0, b.seat.views.size(), where);
            assertEquals(mine ? 0 : 1, b.theirSeat.views.size(), where);
            assertEquals(
                1,
                owner.getCardsIn(ZoneType.Command).stream()
                    .filter(x -> x.getName().equals(moved.getName()))
                    .count(),
                where);
          }
        }
      }
    }
  }

  /** The view that this seat is given at a priority. */
  private static Map<String, Object> seen(Board b, ClaudeController.Seat seat) {
    ClaudeController pilot = (ClaudeController) (seat == b.seat ? b.you : b.them).getController();
    pilot.batchTurn = b.game.getPhaseHandler().getTurn();
    // Or a person is not asked in the other's main phase.
    seat.fullControl = true;
    seat.in.add("pass");
    pilot.chooseSpellAbilityToPlay();
    return map(Json.read(seat.views.get(seat.views.size() - 1)));
  }

  /** Combat damage, dealt as the engine deals it: it also takes the life. */
  private static void fights(Board b, Card from, Player to, int amount) {
    CardDamageTable damage = new CardDamageTable();
    damage.put(from, to, amount);
    b.game
        .getAction()
        .dealDamage(true, damage, new CardDamageTable(), new GameEntityCounterTable(), null);
    b.game.getAction().checkStateEffects(true);
  }

  @Test
  void commanderDamageEndsAGameOfTwoPeople() {
    for (boolean yours : List.of(true, false)) {
      Board b = Board.twoPeople(GameType.Commander);
      // Neither adds to the damage, as Torbran would.
      Card danitha = b.commander(b.you, DANITHA);
      Card isamaru = b.commander(b.them, "Isamaru, Hound of Konda");
      Player victim = yours ? b.you : b.them, other = yours ? b.them : b.you;
      Card from = yours ? isamaru : danitha;
      fields(b, from, other);
      victim.setLife(40, null);
      fights(b, from, victim, 20);
      assertFalse(b.game.isGameOver());
      assertEquals(20, victim.getLife());
      List<Map<String, Object>> taken =
          List.of(Map.of("by", other.getName(), "name", from.getName(), "damage", 20));
      for (boolean theirView : List.of(false, true)) {
        Map<String, Object> view = seen(b, theirView ? b.theirSeat : b.seat);
        boolean own = yours != theirView;
        assertEquals(taken, list(side(view, own ? "you" : "them"), "commanderDamage"));
        assertEquals(List.of(), list(side(view, own ? "them" : "you"), "commanderDamage"));
      }
      fights(b, from, victim, 1);
      // Not out of life: it is the commander's damage that ends it.
      assertEquals(19, victim.getLife());
      assertTrue(b.game.isGameOver());
      assertTrue(victim.hasLost());
      assertFalse(other.hasLost());
    }
  }
}
