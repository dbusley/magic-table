// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import com.google.common.collect.Multiset;
import forge.StaticData;
import forge.ai.PlayerControllerAi;
import forge.card.CardStateName;
import forge.card.MagicColor;
import forge.card.mana.ManaAtom;
import forge.card.mana.ManaCost;
import forge.card.mana.ManaCostShard;
import forge.game.Game;
import forge.game.GameEntity;
import forge.game.GameObject;
import forge.game.GameType;
import forge.game.card.Card;
import forge.game.card.CardCloneStates;
import forge.game.card.CardCollection;
import forge.game.card.CardCollectionView;
import forge.game.card.CardState;
import forge.game.card.CardUtil;
import forge.game.card.CounterType;
import forge.game.combat.Combat;
import forge.game.cost.CostAdjustment;
import forge.game.cost.CostPartMana;
import forge.game.cost.CostPayEnergy;
import forge.game.cost.CostRemoveCounter;
import forge.game.cost.CostSacrifice;
import forge.game.cost.CostTapType;
import forge.game.keyword.Keyword;
import forge.game.keyword.KeywordInterface;
import forge.game.mana.ManaCostBeingPaid;
import forge.game.phase.PhaseHandler;
import forge.game.player.Player;
import forge.game.spellability.SpellAbility;
import forge.game.spellability.SpellAbilityStackInstance;
import forge.game.staticability.StaticAbilityCantBeCast;
import forge.game.zone.Zone;
import forge.game.zone.ZoneType;
import forge.util.collect.FCollectionView;
import java.lang.reflect.RecordComponent;
import java.util.*;
import java.util.function.Function;

/**
 * One question to a seat as data: what the seat may know, and nothing else. It only reads the game.
 */
public record SeatView(
    int line,
    int turn,
    String phase,
    boolean yourTurn,
    Map<String, Integer> pool,
    SeatView.Side you,
    SeatView.Side them,
    List<SeatView.Shown> hand,
    List<SeatView.Fight> combat,
    List<SeatView.OnStack> stack,
    List<SeatView.Said> said,
    SeatView.Question question,
    Map<String, SeatView.Info> cards,
    SeatView.Worked worked,
    boolean fullControl) {

  /** One side of the table. It has no field for a hand, only for its size. */
  record Side(
      String name,
      int life,
      int library,
      int handSize,
      Map<String, Integer> counters,
      List<Shown> battlefield,
      List<Shown> graveyard,
      List<Shown> exile,
      List<Shown> command,
      List<Commander> commanders,
      List<Struck> commanderDamage) {}

  /** cost: to cast it now from the command zone, or empty if it is not there. */
  record Commander(String name, int cast, String cost) {}

  /** Combat damage that this side has taken from one commander in this game. */
  record Struck(String by, String name, int damage) {}

  record Shown(
      int id,
      String name,
      String zone,
      boolean mine,
      String type,
      boolean land,
      boolean creature,
      boolean planeswalker,
      boolean token,
      int power,
      int toughness,
      int damage,
      int loyalty,
      boolean tapped,
      boolean sick,
      boolean faceDown,
      String under,
      String chosenType,
      String chosenName,
      String chosenColors,
      int attachedTo,
      Map<String, Integer> counters,
      List<String> keywords,
      Now now,
      String makes,
      String couldMake) {}

  /** What a copy is now, or a prepared spell. as: what it copied, or "". */
  record Now(String as, String type, String text) {}

  /**
   * attacked is the id of a planeswalker or battle, 0 for the player, or -1 if it has left combat.
   */
  record Fight(int attacker, int attacked, List<Integer> blockers) {}

  /** kind: "spell", "ability" for one that a player activated, or "trigger". */
  record OnStack(int card, String name, String by, String text, String kind, List<String> modes) {}

  record Said(String kind, String text, String zone, List<Shown> cards, int of) {}

  /** total: what the picks of a cost must reach, or 0. closed: what a card cannot pay now. */
  record Question(
      String kind,
      String title,
      int min,
      int max,
      List<Choice> choices,
      int total,
      List<Closed> closed) {
    Question(String kind, String title, int min, int max, List<Choice> choices) {
      this(kind, title, min, max, choices, 0, List.of());
    }
  }

  /** An optional cost of the card with this number that cannot be paid, and why. */
  record Closed(int card, String text) {}

  record Choice(
      String id,
      String kind,
      String label,
      Shown card,
      int other,
      String cost,
      String text,
      String color,
      int needs) {}

  record Info(String cost, String type, String text, String colors) {}

  /**
   * What the table worked out for the seat that is asked: the lines of `facts` without " FACT ",
   * the ids of the creatures that win by attacking, and the id of the choice that wins now.
   */
  record Worked(List<String> facts, List<Integer> lethal, String win, boolean failed) {}

  static SeatView of(ClaudeController pilot, int line, List<Said> said, Question question) {
    Game g = pilot.getGame();
    PhaseHandler ph = g.getPhaseHandler();
    Player player = pilot.getPlayer();
    Player o = g.getPlayers().stream().filter(p -> p != player).findFirst().get();
    Map<String, Integer> pool = new LinkedHashMap<>();
    for (char c : "WUBRGC".toCharArray()) {
      int n = player.getManaPool().getAmountOfColor(ManaAtom.fromName(c));
      if (n > 0) pool.put(String.valueOf(c), n);
    }
    Iterable<Card> own = player.getCardsIn(ZoneType.Hand);
    List<Shown> hand = shown(own, player);
    List<Fight> combat = new ArrayList<>();
    Combat cb = g.getCombat();
    if (cb != null)
      for (Card a : cb.getAttackers()) {
        GameEntity d = cb.getDefenderByAttacker(a);
        // For one that has left, Forge puts a card there with the id -1.
        int attacked = d instanceof Card x ? number(x) : d instanceof Player ? 0 : -1;
        combat.add(
            new Fight(
                number(a), attacked, cb.getBlockers(a).stream().map(SeatView::number).toList()));
      }
    List<OnStack> stack = new ArrayList<>();
    Map<String, Card> tokens = new HashMap<>();
    for (SpellAbilityStackInstance si : g.getStack()) {
      Card host = si.getSpellAbility().getHostCard();
      if (host.isToken()) tokens.put(host.getName(), host);
      stack.add(
          new OnStack(
              number(host),
              host.getName(),
              String.valueOf(si.getActivatingPlayer()),
              si.getStackDescription(),
              kind(si.getSpellAbility()),
              modes(si.getSpellAbility())));
    }
    for (Player p : List.of(o, player))
      for (Card c : p.getCardsIn(ZoneType.Battlefield)) if (c.isToken()) tokens.put(c.getName(), c);
    // The card that asks may be in none of the zones, as one that is being cast.
    Card asks = pilot.source;
    if (asks != null && asks.isToken()) tokens.putIfAbsent(asks.getName(), asks);
    for (Card c : pilot.triggering) if (c.isToken()) tokens.putIfAbsent(c.getName(), c);
    Side you = side(player, player);
    // While the other one is asked for a cost, their side stands as it did before.
    Side them =
        o.getController() instanceof ClaudeController c && c.held != null
            ? c.held.side()
            : side(o, player);
    return new SeatView(
        line,
        ph.getTurn(),
        ph.getPhase() == null ? "" : ph.getPhase().name(),
        ph.getPlayerTurn() == player,
        pool,
        you,
        them,
        hand,
        combat,
        stack,
        said,
        question,
        cards(tokens, asks, List.of(you, them), hand, stack, said, question),
        pilot.worked(question.kind()),
        // This seat's only: nothing tells the other one (spec 094).
        pilot.seat.person && pilot.seat.fullControl);
  }

  static String kind(SpellAbility sa) {
    return sa.isSpell() ? "spell" : sa.isTrigger() ? "trigger" : "ability";
  }

  /**
   * The texts of the chosen modes in the order of the card, or [] (spec 095), each with what it is
   * aimed at (spec 116).
   */
  static List<String> modes(SpellAbility sa) {
    try {
      String name = sa.getHostCard().getName();
      List<String> r = new ArrayList<>();
      List<SpellAbility> heads = new ArrayList<>();
      for (SpellAbility s = sa.getSubAbility(); s != null; s = s.getSubAbility())
        // The modes are numbered from 1. What a mode leads to has the number of its mode.
        if (String.valueOf(r.size() + 1).equals(s.getSVars().get("CharmOrder"))) {
          r.add(s.getParam("SpellDescription").replace("CARDNAME", name).replace("NICKNAME", name));
          heads.add(s);
        }
      for (int i = 0; i < r.size(); i++)
        r.set(i, r.get(i) + aimed(heads.get(i), i + 1 < r.size() ? heads.get(i + 1) : null));
      return r;
    } catch (RuntimeException e) {
      return List.of();
    }
  }

  /** What a mode and its further parts are aimed at, behind an arrow, or "". */
  private static String aimed(SpellAbility mode, SpellAbility next) {
    try {
      List<String> names = new ArrayList<>();
      for (SpellAbility s = mode; s != next; s = s.getSubAbility())
        if (s.usesTargeting()) for (GameObject t : s.getTargets()) names.add(targetName(t));
      return names.isEmpty() ? "" : " → " + String.join(", ", names);
    } catch (RuntimeException e) {
      return "";
    }
  }

  /** A spell or ability goes by the name of its card. A face-down card has none, for anybody. */
  private static String targetName(GameObject t) {
    Object x = t instanceof SpellAbility s ? s.getHostCard() : t;
    if (x instanceof Card c && c.isFaceDown()) return "a face-down card";
    return ((GameEntity) x).getName();
  }

  /**
   * The type, the name and the colors, as letters of WUBRG, that were chosen for a card, or "".
   * From the public view: the card's own fields also hold what was chosen in secret. A card that is
   * face down has none: what was chosen before would tell what it is.
   */
  static List<String> chosen(Card c) {
    if (c.isFaceDown()) return List.of("", "", "");
    var view = c.getView();
    List<String> names = view.getNamedCard(), colors = view.getChosenColors();
    StringBuilder letters = new StringBuilder();
    if (colors != null)
      // Forge keeps the names in the order in which they were picked.
      for (char letter : "WUBRG".toCharArray())
        if (colors.stream().anyMatch(n -> MagicColor.toShortString(n).charAt(0) == letter))
          letters.append(letter);
    return List.of(
        Objects.toString(view.getChosenType(), ""),
        names == null || names.isEmpty() ? "" : names.get(names.size() - 1),
        letters.toString());
  }

  static Side side(Player p, Player viewer) {
    return new Side(
        p.getName(),
        p.getLife(),
        p.getCardsIn(ZoneType.Library).size(),
        p.getCardsIn(ZoneType.Hand).size(),
        counts(p.getCounters()),
        shown(p.getCardsIn(ZoneType.Battlefield), viewer),
        shown(p.getCardsIn(ZoneType.Graveyard), viewer),
        shown(p.getCardsIn(ZoneType.Exile), viewer),
        shown(command(p), viewer),
        commanders(p),
        commanderDamage(p));
  }

  /** Not rules.hasCommander(), which a card can change in the middle of a Constructed game. */
  static boolean commanderGame(Game g) {
    GameType type = g.getRules().getGameType();
    return type == GameType.Commander || type == GameType.Brawl;
  }

  /** The command zone without the helpers that Forge keeps there. It is public. */
  static List<Card> command(Player p) {
    if (!commanderGame(p.getGame())) return List.of();
    List<Card> r = new ArrayList<>();
    for (Card c : p.getCardsIn(ZoneType.Command)) if (!c.isImmutable() || c.isEmblem()) r.add(c);
    return r;
  }

  /** Only for the game's own thread: working out a cost changes the card for a moment. */
  static List<Commander> commanders(Player p) {
    return commanders(p, c -> castCost(p, c));
  }

  /** cost is asked only about a commander that is in the command zone, with the card there. */
  static List<Commander> commanders(Player p, Function<Card, String> cost) {
    if (!commanderGame(p.getGame())) return List.of();
    List<Commander> r = new ArrayList<>();
    for (Card c : p.getCommanders()) {
      // Where it is may be hidden, so nothing else depends on the zone.
      String now = "";
      for (Card there : p.getCardsIn(ZoneType.Command))
        if (there.equals(c)) now = cost.apply(there);
      r.add(new Commander(commanderName(c), p.getCommanderCast(c), now));
    }
    return r;
  }

  /** The same face down or turned into a copy of something else. */
  static String commanderName(Card c) {
    return c.getPaperCard().getName();
  }

  private static String castCost(Player p, Card c) {
    // Without a mana cost there is none to pay, though Forge would still add the tax.
    if (c.getManaCost().isNoCost()) return "";
    Zone from = c.getCastFrom();
    // Forge asks the payer's controller what to tap or exile, and Forge's AI looks at hidden cards
    // and draws random numbers to answer. So another controller answers for it, and chooses
    // nothing.
    // With the last timestamp there is, so no timestamp of the game is used up.
    p.addController(Long.MAX_VALUE, p, new NoChoices(p), false);
    try {
      // The commander tax depends on this.
      c.setCastFrom(c.getLastKnownZone());
      SpellAbility sa = c.getFirstSpellAbility().copy(p);
      // What ComputerUtilMana.calculateManaCost does, but that one leaves {X} out.
      CostPartMana part = CostAdjustment.adjust(sa.getPayCosts(), sa, false).getCostMana();
      ManaCost raised = part == null ? ManaCost.ZERO : part.getManaCostFor(sa);
      ManaCostBeingPaid due = new ManaCostBeingPaid(raised);
      CostAdjustment.adjust(due, sa, p, null, true, false);
      // Forge calls a cost of nothing no cost.
      return cost(due.toManaCost().isNoCost() ? ManaCost.ZERO : due.toManaCost());
    } catch (RuntimeException e) {
      return "";
    } finally {
      c.setCastFrom(from);
      p.removeController(Long.MAX_VALUE, false);
    }
  }

  /**
   * Taps, exiles and sacrifices nothing, and asks nobody for help. What Forge's AI does with the
   * other choices in a cost, the order of reductions and how much of an optional one, looks at
   * nothing.
   */
  private static final class NoChoices extends PlayerControllerAi {
    NoChoices(Player p) {
      super(p.getGame(), p, p.getLobbyPlayer());
    }

    @Override
    public CardCollectionView chooseCardsToDelve(int genericAmount, CardCollection grave) {
      return new CardCollection();
    }

    @Override
    public Map<Card, ManaCostShard> chooseCardsForConvokeOrImprovise(
        SpellAbility sa,
        ManaCost manaCost,
        CardCollectionView untappedCards,
        boolean artifacts,
        boolean creatures,
        Integer maxReduction) {
      return Map.of();
    }

    @Override
    public Player choosePlayerToAssistPayment(
        FCollectionView<Player> options, SpellAbility sa, String title, int max) {
      return null;
    }

    @Override
    public CardCollectionView choosePermanentsToSacrifice(
        SpellAbility sa, int min, int max, CardCollectionView valid, String message) {
      return new CardCollection();
    }
  }

  static List<Struck> commanderDamage(Player p) {
    if (!commanderGame(p.getGame())) return List.of();
    List<Struck> r = new ArrayList<>();
    // In the order of the players and their commanders, not of Forge's map.
    for (Player owner : p.getGame().getRegisteredPlayers())
      for (Card c : owner.getCommanders())
        if (p.getCommanderDamage(c) > 0)
          r.add(new Struck(owner.getName(), commanderName(c), p.getCommanderDamage(c)));
    return r;
  }

  private static List<Shown> shown(Iterable<Card> cards, Player viewer) {
    List<Shown> r = new ArrayList<>();
    for (Card c : cards) r.add(shown(c, viewer, false));
    return r;
  }

  /** The number a seat is told for this card. Face down it is another one, that says nothing. */
  static int number(Card c) {
    return c.isFaceDown() ? FACE_DOWN + c.getHiddenId() : c.getId();
  }

  /** Added to Forge's hidden number, so that it is not taken for an ordinary one. */
  private static final int FACE_DOWN = 1_000_000;

  /**
   * A card as this viewer may see it. offered: it is a choice, so the text prints it with its id.
   */
  static Shown shown(Card c, Player viewer, boolean offered) {
    boolean down = c.isFaceDown();
    boolean look = !down || c.getView().canFaceDownBeShownTo(viewer.getView());
    ZoneType zone = c.getZone() == null ? null : c.getZone().getZoneType();
    boolean unknown = !look && zone == ZoneType.Exile;
    if (unknown && !offered)
      return new Shown(
          0, "", "", false, "", false, false, false, false, 0, 0, 0, 0, false, false, true, "", "",
          "", "", 0, Map.of(), List.of(), null, "", "");
    List<String> chosen = chosen(c);
    boolean creature = c.isCreature(), field = zone == ZoneType.Battlefield;
    Card on = c.getAttachedTo();
    Mana mana = mana(c);
    return new Shown(
        number(c),
        unknown ? "" : c.getName(),
        zone == null ? "" : zone.toString(),
        c.getController() == viewer,
        unknown ? "" : String.valueOf(c.getType()),
        !unknown && c.isLand(),
        creature,
        c.isPlaneswalker(),
        c.isToken(),
        creature ? c.getNetPower() : 0,
        creature ? c.getNetToughness() : 0,
        c.getDamage(),
        c.isPlaneswalker() ? c.getCurrentLoyalty() : 0,
        c.isTapped(),
        field && creature && c.hasSickness(),
        down,
        down && look ? c.getState(CardStateName.Original).getName() : "",
        // A choice in secret is left out even for who made it, because the card can change control.
        chosen.get(0),
        chosen.get(1),
        chosen.get(2),
        on == null ? 0 : number(on),
        unknown ? Map.of() : counts(c.getCounters()),
        field ? keywords(c) : List.of(),
        unknown ? null : now(c, viewer),
        mana.makes(),
        mana.couldMake());
  }

  /**
   * The mana of a land on the battlefield, as letters of WUBRGC: what its abilities can make now if
   * it were untapped, and what is on them that they cannot make now.
   */
  record Mana(String makes, String couldMake) {}

  /**
   * Only for a face-up land, which is public. It pays nothing, asks nothing and leaves the game as
   * it is. Nothing of it if it cannot be worked out.
   */
  static Mana mana(Card c) {
    Mana none = new Mana("", "");
    try {
      if (c.isFaceDown() || !c.isInPlay() || !c.isLand()) return none;
      Set<String> now = new HashSet<>(), all = new HashSet<>();
      for (SpellAbility ability : c.getManaAbilities()) {
        // A copy that takes no number and has no view, because Forge writes on the one it looks at.
        SpellAbility sa = ability.copy(c, c.getController(), true);
        Set<String> types = CardUtil.canProduce(6, sa, new HashSet<>());
        all.addAll(types);
        if (usable(c, sa)) now.addAll(types);
      }
      all.removeAll(now);
      return new Mana(letters(now), letters(all));
    } catch (Throwable e) {
      // Forge throws more than RuntimeException here, and the game must go on.
      return none;
    }
  }

  /** Whether the conditions of a mana ability are met, whatever the card's tap. */
  private static boolean usable(Card c, SpellAbility sa) {
    Player by = sa.getActivatingPlayer();
    var restrictions = sa.getRestrictions();
    return !StaticAbilityCantBeCast.cantBeActivatedAbility(sa, c, by)
        && restrictions.checkTimingRestrictions(c, sa)
        && restrictions.checkOtherRestrictions(c, sa, by)
        // Only costs that public things decide: a cost from the hand would tell what is in it.
        && sa.getPayCosts().getCostParts().stream()
            .filter(
                p ->
                    p instanceof CostRemoveCounter
                        || p instanceof CostPayEnergy
                        || p instanceof CostTapType
                        || p instanceof CostSacrifice)
            // Forge lets a free number of counters be none, which makes no mana.
            .allMatch(
                p ->
                    p.canPay(sa, by, false)
                        && !(p instanceof CostRemoveCounter r
                            && "X".equals(r.getAmount())
                            && Integer.valueOf(0).equals(r.getMaxAmountX(sa, by, false))));
  }

  private static String letters(Set<String> types) {
    StringBuilder r = new StringBuilder();
    for (char c : "WUBRGC".toCharArray()) {
      String type = c == 'C' ? "colorless" : MagicColor.toLongString(MagicColor.fromName(c));
      if (types.contains(type)) r.append(c);
    }
    return r.toString();
  }

  /** What a copy or a prepared spell is now, else null. Null too if this viewer may not look. */
  static Now now(Card c, Player viewer) {
    try {
      // Face down, its text could tell what it is, so nobody is told. What lies face up on the
      // battlefield or in exile is public, so the viewer changes nothing more.
      if (c.isFaceDown() || c.getZone() == null) return null;
      ZoneType zone = c.getZone().getZoneType();
      boolean prepared =
          zone == ZoneType.Exile && c.getCurrentStateName() == CardStateName.PreparedSpell;
      if (!prepared) {
        if (zone != ZoneType.Battlefield || !c.isCloned()) return null;
        Info printed = printed(c.getName());
        CardState is = c.getCurrentState();
        // Not the card's type: other cards add to that one.
        if (printed == null
            || printed.type().equals(String.valueOf(is.getType()))
                && printed.text().equals(is.getOracleText())) return null;
      }
      return new Now(copied(c), String.valueOf(c.getType()), c.getOracleText());
    } catch (RuntimeException e) {
      return null;
    }
  }

  /** The name of what this card copied, or "". Never that of a card that was face down then. */
  private static String copied(Card c) {
    if (!c.isCloned()) return "";
    CardCloneStates last = null;
    for (CardCloneStates states : c.getCloneStates().values()) last = states;
    Card from = last.getOrigin();
    if (from == null) return "";
    CardState is = c.getCurrentState(), was = from.getCurrentState();
    // A face-down card is copied without a text and a cost, and it may have been turned up since.
    boolean same =
        is.getOracleText().equals(was.getOracleText())
            && String.valueOf(is.getManaCost()).equals(String.valueOf(was.getManaCost()));
    return same && !from.getName().equals(c.getName()) ? from.getName() : "";
  }

  /** A revealed card: its number and name, and no more. */
  static Shown revealed(forge.game.card.CardView c) {
    // The number of number(Card). Forge gives a view here and not the card.
    return new Shown(
        c.isFaceDown() ? FACE_DOWN + c.getHiddenId() : c.getId(),
        c.getName(),
        "",
        false,
        "",
        false,
        false,
        false,
        false,
        0,
        0,
        0,
        0,
        false,
        false,
        false,
        "",
        "",
        "",
        "",
        0,
        Map.of(),
        List.of(),
        null,
        "",
        "");
  }

  private static Map<String, Integer> counts(Multiset<CounterType> counters) {
    Map<String, Integer> r = new LinkedHashMap<>();
    for (Multiset.Entry<CounterType> e : counters.entrySet())
      r.merge(String.valueOf(e.getElement()), e.getCount(), Integer::sum);
    return r;
  }

  private static List<String> keywords(Card c) {
    List<String> r = new ArrayList<>();
    for (KeywordInterface k : c.getKeywords())
      if (k.getKeyword() != Keyword.UNDEFINED) r.add(k.getTitle());
      // One that Forge has no name for is a sentence, or else a line of card script for the engine.
      else if (!k.getOriginal().matches("[^ ]*:.*"))
        r.add(k.getOriginal().replace("CARDNAME", c.getName()));
    // Forge hands them out in an order that changes from one run to the next.
    Collections.sort(r);
    return r;
  }

  private static Map<String, Info> cards(
      Map<String, Card> tokens,
      Card asks,
      List<Side> sides,
      List<Shown> hand,
      List<OnStack> stack,
      List<Said> said,
      Question question) {
    List<Shown> all = new ArrayList<>(hand);
    for (Side s : sides) {
      all.addAll(s.battlefield());
      all.addAll(s.graveyard());
      all.addAll(s.exile());
      all.addAll(s.command());
    }
    for (Said s : said) all.addAll(s.cards());
    for (Choice c : question.choices()) if (c.card() != null) all.add(c.card());
    // Whether each name belongs to tokens only.
    Map<String, Boolean> names = new LinkedHashMap<>();
    for (Shown s : all) {
      names.merge(s.name(), s.token(), Boolean::logicalAnd);
      names.putIfAbsent(s.under(), false);
    }
    for (OnStack s : stack) names.putIfAbsent(s.name(), tokens.containsKey(s.name()));
    if (asks != null) names.merge(asks.getName(), asks.isToken(), Boolean::logicalAnd);
    // A card may be named by its name alone.
    if (question.title().endsWith("NAME"))
      for (Choice c : question.choices()) names.putIfAbsent(c.label(), false);
    Map<String, Info> r = new LinkedHashMap<>();
    names.forEach(
        (name, token) -> {
          if (name.isEmpty()) return;
          Info i = token && tokens.containsKey(name) ? info(tokens.get(name)) : printed(name);
          // A revealed card does not say that it is a token.
          if (i == null && tokens.containsKey(name)) i = info(tokens.get(name));
          if (i != null) r.put(name, i);
        });
    return r;
  }

  private static Info info(Card token) {
    return new Info(
        cost(token.getManaCost()),
        String.valueOf(token.getType()),
        token.getOracleText(),
        token.getColor().toString());
  }

  private static Info printed(String name) {
    var db = StaticData.instance().getCommonCards();
    var f = db.getFaceByName(name);
    if (f != null)
      return new Info(
          cost(f.getManaCost()),
          String.valueOf(f.getType()),
          f.getOracleText(),
          f.getColor().toString());
    // A card with two names has no face of its own.
    var card = db.getCard(name);
    if (card == null) return null;
    var rules = card.getRules();
    return new Info(
        cost(rules.getManaCost()),
        String.valueOf(rules.getType()),
        rules.getOracleText(),
        rules.getColor().toString());
  }

  private static String cost(Object mana) {
    return String.valueOf(mana).replace("no cost", "");
  }

  /** One line of JSON. */
  String json() {
    StringBuilder b = new StringBuilder();
    write(b, this);
    return b.toString();
  }

  /** The line that is saved when a view could not be made: {"line":N,"error":"..."} */
  static String failed(int line, Throwable why) {
    // Not its message, which may name a card that the seat may not know.
    StackTraceElement[] at = why.getStackTrace();
    StringBuilder b = new StringBuilder("{\"line\":" + line + ",\"error\":");
    write(b, why.getClass().getName() + (at.length > 0 ? " at " + at[0] : ""));
    return b.append('}').toString();
  }

  /** x as a JSON string, quotes included. */
  static String text(String x) {
    StringBuilder b = new StringBuilder();
    quote(b, x);
    return b.toString();
  }

  private static void write(StringBuilder b, Object v) {
    if (v instanceof String s) quote(b, s);
    else if (v instanceof List<?> list) {
      b.append('[');
      String comma = "";
      for (Object x : list) {
        b.append(comma);
        write(b, x);
        comma = ",";
      }
      b.append(']');
    } else if (v instanceof Map<?, ?> map) {
      b.append('{');
      String comma = "";
      for (Map.Entry<?, ?> e : map.entrySet()) {
        b.append(comma);
        quote(b, String.valueOf(e.getKey()));
        b.append(':');
        write(b, e.getValue());
        comma = ",";
      }
      b.append('}');
    } else if (v instanceof Record r) {
      b.append('{');
      String comma = "";
      for (RecordComponent c : r.getClass().getRecordComponents()) {
        Object x;
        try {
          x = c.getAccessor().invoke(r);
        } catch (ReflectiveOperationException e) {
          throw new IllegalStateException(e);
        }
        if (leftOut(x)) continue;
        b.append(comma);
        quote(b, c.getName());
        b.append(':');
        write(b, x);
        comma = ",";
      }
      b.append('}');
    } else b.append(v);
  }

  private static boolean leftOut(Object x) {
    return x == null
        || x.equals(false)
        || x.equals(0)
        || x.equals("")
        || x instanceof List<?> l && l.isEmpty()
        || x instanceof Map<?, ?> m && m.isEmpty();
  }

  private static void quote(StringBuilder b, String s) {
    b.append('"');
    for (int i = 0; i < s.length(); i++) {
      char c = s.charAt(i);
      if (c == '"' || c == '\\') b.append('\\').append(c);
      else if (c == '\n') b.append("\\n");
      else if (c == '\r') b.append("\\r");
      else if (c == '\t') b.append("\\t");
      // Some readers end a line at more than the two above, and half a pair is not valid UTF-8.
      else if (c < 32
          || c >= 127 && c < 160
          || c == 0x2028
          || c == 0x2029
          || Character.isSurrogate(c) && !paired(s, i)) b.append(String.format("\\u%04x", (int) c));
      else b.append(c);
    }
    b.append('"');
  }

  private static boolean paired(String s, int i) {
    return Character.isHighSurrogate(s.charAt(i))
        ? i + 1 < s.length() && Character.isLowSurrogate(s.charAt(i + 1))
        : i > 0 && Character.isHighSurrogate(s.charAt(i - 1));
  }
}
