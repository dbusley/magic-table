// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import com.google.common.eventbus.Subscribe;
import forge.LobbyPlayer;
import forge.ai.*;
import forge.card.mana.ManaCost;
import forge.card.mana.ManaCostShard;
import forge.game.*;
import forge.game.ability.AbilityKey;
import forge.game.ability.AbilityUtils;
import forge.game.ability.ApiType;
import forge.game.card.*;
import forge.game.combat.*;
import forge.game.cost.*;
import forge.game.event.GameEventPlayerPriority;
import forge.game.keyword.*;
import forge.game.mana.ManaConversionMatrix;
import forge.game.mana.ManaCostBeingPaid;
import forge.game.phase.*;
import forge.game.player.*;
import forge.game.replacement.*;
import forge.game.spellability.*;
import forge.game.staticability.*;
import forge.game.trigger.*;
import forge.game.zone.*;
import forge.util.Lang;
import forge.util.collect.*;
import java.io.*;
import java.nio.file.*;
import java.util.*;
import java.util.function.*;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.IntStream;
import java.util.stream.Stream;
import java.util.stream.StreamSupport;
import org.apache.commons.lang3.tuple.ImmutablePair;

/**
 * A seat whose decisions come from a private text channel; anything not covered falls back to the
 * AI and is reported.
 */
public class ClaudeController extends PlayerControllerAi {
  /** One seat's private channel. */
  public static class Seat {
    public final String name, key;
    public final StringBuilder buf = new StringBuilder(), all = new StringBuilder();
    public final Deque<String> in = new ArrayDeque<>();
    public boolean waiting = false, over = false;
    public int calls = 0, prompts = 0, rejected = 0;
    String last = "";
    boolean fresh = false;

    /** One line of JSON for each question, in order. */
    final List<String> views = new ArrayList<>();

    /** The names for the open question that asks a person for a card's name, as JSON, or "". */
    volatile String names = "";

    /** Lines in the transcript so far. */
    private int lines = 0;

    public long since = System.currentTimeMillis(), think = 0;

    /** Whether a person plays this seat, and so is asked what Forge's AI decides for others. */
    public final boolean person;

    /** Set while a person scries or surveils: the answer may end with an order (spec 116). */
    private volatile boolean ordering;

    /** Whether the person is asked each time the rules let them act (spec 094). */
    volatile boolean fullControl;

    /** The line that ended the game. */
    private String result = "";

    public Seat(String n, String k) {
      this(n, k, false);
    }

    public Seat(String n, String k, boolean person) {
      name = n;
      key = k;
      this.person = person;
    }

    synchronized void print(String x) {
      buf.append(x).append('\n');
      all.append(x).append('\n');
      lines += 1 + (int) x.chars().filter(c -> c == '\n').count();
    }

    public synchronized void finish(String x) {
      print(x);
      result = x;
      over = true;
      notifyAll();
    }

    public synchronized String request(List<String> cmds, long ms) throws InterruptedException {
      calls++;
      if (over) {
        String b = buf.toString();
        buf.setLength(0);
        return b + "THE GAME IS OVER.\n";
      }
      if (!cmds.isEmpty()) {
        String tk = cmds.get(0);
        if (!waiting || !tk.equalsIgnoreCase("D" + prompts)) {
          rejected++;
          return "REJECTED, nothing was sent: that is not the current decision number"
              + (waiting
                  ? ". Read the state below, then answer with its number.\n" + last
                  : ". Call with no command to wait for your next decision.\n");
        }
        if (cmds.size() < 2) return "REJECTED: no command after the decision number.\n";
        in.addAll(cmds.subList(1, cmds.size()));
        fresh = true;
        waiting = false;
        notifyAll();
      }
      long end = System.currentTimeMillis() + ms;
      while (!waiting && !over) {
        long l = end - System.currentTimeMillis();
        if (l <= 0) return "(still waiting for the opponent; call again with no command)\n";
        wait(l);
      }
      String b = buf.toString();
      buf.setLength(0);
      if (!b.isEmpty()) last = b;
      return over ? b : (b.isEmpty() ? last : b) + ">>> DECISION D" + prompts + "\n";
    }

    /** As request, but the answer is one line of JSON. cmds does not hold the word json. */
    public synchronized String requestView(List<String> cmds, long ms) throws InterruptedException {
      calls++;
      // A switch and no answer: taken at once, and what is open or queued stays.
      if (person && cmds.size() == 1 && cmds.get(0).matches("control (on|off)")) {
        fullControl = cmds.get(0).endsWith("on");
        return "{\"fullControl\":" + fullControl + "}\n";
      }
      if (!over && !cmds.isEmpty()) {
        String why = refusal(cmds);
        if (why != null) {
          rejected++;
          return "{\"rejected\":" + SeatView.text(why) + (waiting ? "," + open() : "") + "}\n";
        }
        in.add(cmds.get(1));
        fresh = true;
        waiting = false;
        notifyAll();
      }
      long end = System.currentTimeMillis() + ms;
      while (!waiting && !over) {
        long l = end - System.currentTimeMillis();
        if (l <= 0) return "{\"waiting\":true}\n";
        wait(l);
      }
      return over ? "{\"over\":" + SeatView.text(result) + "}\n" : "{" + open() + "}\n";
    }

    /** Why this is not sent to the game, or null if it is. */
    private String refusal(List<String> cmds) {
      if (!waiting || !cmds.get(0).equalsIgnoreCase("D" + prompts))
        return "not the current decision";
      if (cmds.size() != 2 || cmds.get(1).isBlank()) return "send one answer";
      // These ask for text, or change what is asked. See next().
      String x = cmds.get(1).trim(), l = x.toLowerCase();
      return List.of("deck", "view", "facts", "mana", "flip").contains(l) || l.startsWith("card ")
          ? "not an answer: " + x
          : null;
    }

    /** The open question: its number and its view. */
    private String open() {
      return "\"decision\":"
          + prompts
          + ",\"view\":"
          + views.get(views.size() - 1)
          + (names.isEmpty() ? "" : ",\"names\":" + names);
    }

    /** Of an answer to scry or surveil, only the cards that go away, as they lay. */
    private static String unordered(String answer) {
      String gone =
          Arrays.stream(answer.split(";"))
              .map(String::trim)
              .takeWhile(x -> !x.equals("top"))
              .filter(x -> x.matches("#\\d{1,4}"))
              .distinct()
              .sorted(Comparator.comparingInt(x -> Integer.parseInt(x.substring(1))))
              .collect(Collectors.joining(";"));
      return gone.isEmpty() ? "none" : gone;
    }

    synchronized String take() {
      try {
        if (in.isEmpty()) {
          waiting = true;
          prompts++;
          since = System.currentTimeMillis();
          notifyAll();
          while (in.isEmpty()) wait();
          think += System.currentTimeMillis() - since;
        }
      } catch (InterruptedException e) {
        throw new RuntimeException(e);
      }
      String x = in.poll().trim();
      // No order is written down, neither of the top nor of the bottom.
      all.append("  > ").append(ordering ? unordered(x) : x).append('\n');
      lines++;
      return x;
    }
  }

  static final boolean FUZZ = Boolean.getBoolean("fuzz");
  static final Random RND = new Random();
  public final Seat seat;
  int batchTurn = -1, logSeen = 0;

  class Out {
    void println(Object o) {
      seat.print(String.valueOf(o));
    }
  }

  final Out out = new Out();

  /** What was printed since the last view, apart from questions and replies to them. */
  private final List<SeatView.Said> said = new ArrayList<>();

  private void say(String kind, String text) {
    said.add(new SeatView.Said(kind, text, "", List.of(), 0));
  }

  private void news(Duel.News x) {
    String text = x.by() + (x.ability() ? " ability of " : " ") + x.name();
    if (x.countered()) {
      // What countered it is told first.
      printLog();
      say("countered", text);
    } else say("chose", text + "\n" + String.join("\n", x.modes()));
  }

  /** The card that asks the question in hand, for the view. The title may be all that names it. */
  Card source;

  /** The cards whose triggers are being ordered. A token among them may be in no zone. */
  List<Card> triggering = List.of();

  private <T> T about(Card card, Supplier<T> question) {
    Card before = source;
    source = card;
    try {
      return question.get();
    } finally {
      source = before;
    }
  }

  private <T> T about(SpellAbility sa, Supplier<T> question) {
    return about(sa == null ? null : sa.getHostCard(), question);
  }

  /** A hint for pilots. */
  private void note(String x) {
    out.println(x);
    say("note", x);
  }

  /** Adds the view of this question. Never throws and never changes the game. */
  void show(Supplier<SeatView.Question> question) {
    List<SeatView.Said> told = List.copyOf(said);
    said.clear();
    int line = seat.lines;
    try {
      seat.views.add(SeatView.of(this, line, told, question.get()).json());
    } catch (Throwable e) {
      // An Error too: a view is no reason to end a game.
      seat.views.add(SeatView.failed(line, e));
    }
  }

  public ClaudeController(Game g, Player p, LobbyPlayer lp, Seat st) {
    super(g, p, lp);
    seat = st;
    // For a person only: a model reads what it read before (spec 105).
    if (st.person) Duel.tell(g, this::news);
    // The first priority of a turn: static abilities are applied, and nothing has resolved.
    if (st.person)
      g.subscribeToEvents(
          new Object() {
            @Subscribe
            void priority(GameEventPlayerPriority event) {
              int turn = g.getPhaseHandler().getTurn();
              if (turn == creaturesTurn) return;
              creatures =
                  g.getCardsIncludePhasingIn(ZoneType.Battlefield).stream()
                      .filter(Card::isCreature)
                      .map(Card::getId)
                      .collect(Collectors.toSet());
              creaturesTurn = turn;
            }
          });
  }

  /** The ids of what was a creature when the turn creaturesTurn began. */
  private Set<Integer> creatures = Set.of();

  private int creaturesTurn = 0;

  /**
   * Whether this player has a creature that became one this turn and did not enter as one, as an
   * animated land or a crewed vehicle. False if that cannot be found out.
   */
  private boolean newCreature(Player p) {
    Game g = getGame();
    if (creaturesTurn != g.getPhaseHandler().getTurn()) return false;
    try {
      for (Card c : p.getCreaturesInPlay()) {
        if (!c.enteredThisTurn()) {
          if (!creatures.contains(c.getId())) return true;
          continue;
        }
        // Forge keeps each card as it entered this turn, in the zone of who it entered under.
        for (Player q : g.getPlayers())
          for (Card was : q.getZone(ZoneType.Battlefield).getCardsAddedThisTurn(null))
            if (was.getId() == c.getId()
                && was.getGameTimestamp() == c.getGameTimestamp()
                && !was.isCreature()) return true;
      }
    } catch (RuntimeException e) {
      return false;
    }
    return false;
  }

  String next() {
    if (seat.in.isEmpty()) batchTurn = getGame().getPhaseHandler().getTurn();
    int now = getGame().getPhaseHandler().getTurn();
    synchronized (seat) {
      if (!seat.in.isEmpty() && batchTurn != now) {
        String dropped = "dropped queued commands: the turn moved on";
        out.println("!! " + dropped);
        say("error", dropped);
        seat.in.clear();
        batchTurn = now;
      }
    }
    while (true) {
      String x = seat.take();
      String l = x.toLowerCase();
      if (x.isEmpty()) continue;
      if (l.equals("view")) {
        state();
        continue;
      }
      if (l.equals("facts")) {
        try {
          facts();
        } catch (RuntimeException e) {
          out.println("  FACT-ERROR " + e);
        }
        continue;
      }
      if (l.equals("deck")) {
        TreeMap<String, Integer> d = new TreeMap<>();
        for (Card c : player.getAllCards())
          if (c.getOwner() == player && !c.isToken()) d.merge(c.getName(), 1, Integer::sum);
        for (String k : d.keySet()) {
          forge.card.ICardFace f = forge.StaticData.instance().getCommonCards().getFaceByName(k);
          out.println(
              d.get(k)
                  + " "
                  + k
                  + (f == null
                      ? ""
                      : " | "
                          + f.getManaCost()
                          + " | "
                          + f.getType()
                          + (f.getPower() == null
                              ? ""
                              : " | " + f.getPower() + "/" + f.getToughness())
                          + " | "
                          + f.getOracleText()));
        }
        continue;
      }
      if (l.startsWith("card ")) {
        forge.card.ICardFace f =
            forge.StaticData.instance().getCommonCards().getFaceByName(x.substring(5).trim());
        out.println(
            f == null
                ? "no such card"
                : f.getName()
                    + " | "
                    + f.getManaCost()
                    + " | "
                    + f.getType()
                    + (f.getPower() == null ? "" : " | " + f.getPower() + "/" + f.getToughness())
                    + " | "
                    + f.getOracleText());
        continue;
      }
      return x;
    }
  }

  void err(String m) {
    String why = m + (seat.in.isEmpty() ? "" : " (dropping queued: " + seat.in + ")");
    out.println("!! " + why);
    say("error", why);
    seat.in.clear();
  }

  static int match(String s, List<String> opts) {
    s = s.trim();
    if (s.startsWith("#")) {
      try {
        int i = Integer.parseInt(s.substring(1));
        return i >= 0 && i < opts.size() ? i : -1;
      } catch (Exception e) {
        return -1;
      }
    }
    String l = s.toLowerCase();
    for (int i = 0; i < opts.size(); i++) if (opts.get(i).toLowerCase().equals(l)) return i;
    // A number is matched whole, so that id1 is not found in id1000001.
    Pattern in =
        Pattern.compile((l.matches("id\\d+") ? "\\b%s\\b" : "%s").formatted(Pattern.quote(l)));
    for (int i = 0; i < opts.size(); i++)
      if (in.matcher(opts.get(i).toLowerCase()).find()) return i;
    return -1;
  }

  List<Integer> ask(String title, List<String> opts, int min, int max) {
    return ask("choose", title, opts, min, max, i -> choice("#" + i, "text", opts.get(i)));
  }

  /**
   * Who is asked while the other one pays a spell sees the board as it is. Run the return after.
   */
  private Runnable othersLive() {
    for (Player p : getGame().getPlayers())
      if (p != player && p.getController() instanceof ClaudeController c && c.held != null) {
        Held was = c.held;
        c.held = null;
        return () -> c.held = was;
      }
    return () -> {};
  }

  private static SeatView.Choice choice(String id, String kind, String label) {
    return new SeatView.Choice(id, kind, label, null, 0, "", "", "", 0);
  }

  /** As above, with what each option is for the view. */
  private List<Integer> ask(
      String kind,
      String title,
      List<String> opts,
      int min,
      int max,
      IntFunction<SeatView.Choice> what) {
    while (true) {
      printLog();
      out.println("? " + title + "  [choose " + min + (max != min ? ".." + max : "") + "]");
      if (opts.size() > 45) out.println("    (" + opts.size() + " options; type the name)");
      else for (int i = 0; i < opts.size(); i++) out.println("    #" + i + " " + opts.get(i));
      Runnable held = othersLive();
      show(
          () ->
              new SeatView.Question(
                  kind,
                  title,
                  min,
                  max,
                  IntStream.range(0, opts.size()).mapToObj(what).toList(),
                  total,
                  List.of()));
      if (FUZZ) {
        List<Integer> z = new ArrayList<>();
        for (int i = 0; i < opts.size(); i++) z.add(i);
        Collections.shuffle(z, RND);
        int hi = Math.min(max, opts.size());
        return new ArrayList<>(z.subList(0, min + (hi > min ? RND.nextInt(hi - min + 1) : 0)));
      }
      String s = next();
      held.run();
      if (takesBack && s.equalsIgnoreCase("none")) throw new TakenBack(false);
      if (s.equalsIgnoreCase("pass") && (title.startsWith("ATTACK") || title.startsWith("BLOCKS")))
        continue;
      // A person who scries or surveils may add `top` and the order of what stays on top.
      List<String> up = null;
      if (seat.ordering) {
        List<String> parts = Arrays.stream(s.split(";")).map(String::trim).toList();
        int at = parts.indexOf("top");
        if (at >= 0) {
          up = parts.subList(at + 1, parts.size());
          s = at == 0 ? "none" : String.join(";", parts.subList(0, at));
        }
      }
      List<Integer> r = new ArrayList<>();
      boolean ok = true;
      // A person's optional costs have a choice of that name.
      if (!s.equalsIgnoreCase("none") || seat.person && min > 0 && opts.contains("none")) {
        List<String> rest = new ArrayList<>(opts);
        for (String part : s.split(";")) {
          int k = match(part, rest);
          if (k < 0) {
            ok = false;
            // A name given twice has nothing left to match the second time.
            boolean twice = kind.equals("order") && match(part, opts) >= 0;
            err(twice ? "need each one once" : "no option matches '" + part.trim() + "'");
            break;
          }
          r.add(k);
          if (!part.trim().startsWith("#")) rest.set(k, "\u0000");
        }
      }
      boolean order = kind.equals("order");
      List<Integer> stay = null;
      if (ok && up != null) {
        // Every card that does not go away stands after `top` exactly once.
        stay = up.stream().map(x -> match(x, opts)).toList();
        Set<Integer> told = new HashSet<>(stay);
        told.addAll(r);
        if (told.contains(-1)
            || told.size() != opts.size()
            || stay.size() != opts.size() - new HashSet<>(r).size()) {
          err("need each one once");
          continue;
        }
      }
      if (ok && r.size() >= min && r.size() <= max && (!order || Set.copyOf(r).size() == max)) {
        // Only of an answer that is taken: what a refused one said of the order is forgotten.
        if (stay != null) onTop = stay;
        return r;
      }
      if (ok) err(order ? "need each one once" : "need " + min + ".." + max + " choices");
    }
  }

  boolean yesNo(String q) {
    return ask(q, List.of("yes", "no"), 1, 1).get(0) == 0;
  }

  <T> List<T> pick(String title, Iterable<T> from, int min, int max) {
    List<T> l = new ArrayList<>();
    for (T t : from) l.add(t);
    List<String> n = new ArrayList<>();
    for (T t : l) n.add(desc(t));
    List<T> r = new ArrayList<>();
    if (l.isEmpty() || max <= 0) return r;
    if (l.size() == 1 && min >= 1) {
      String nx = seat.in.peek();
      if (nx != null
          && nx.trim().length() > 1
          && !nx.matches("(?i)\\s*(cast|play|tap|activate|pass|turn|yes|no|none|flip|mana)\\b.*")
          && match(nx.trim(), n) >= 0)
        out.println("  > " + seat.in.poll().trim() + " (only choice)");
      return new ArrayList<>(l);
    }
    IntFunction<SeatView.Choice> what =
        i ->
            l.get(i) instanceof Card c
                ? new SeatView.Choice(
                    "#" + i, "card", n.get(i), SeatView.shown(c, player, true), 0, "", "", "", 0)
                : choice("#" + i, l.get(i) instanceof Player ? "player" : "text", n.get(i));
    for (int i : ask("choose", title, n, Math.min(min, l.size()), Math.min(max, l.size()), what))
      r.add(l.get(i));
    return r;
  }

  String desc(Object o) {
    if (o instanceof Card c) {
      StringBuilder b = new StringBuilder(c.getName());
      if (c.isCreature())
        b.append(" ")
            .append(c.getNetPower())
            .append("/")
            .append(c.getNetToughness())
            .append(c.getDamage() > 0 ? " (dmg " + c.getDamage() + ")" : "");
      if (c.isPlaneswalker()) b.append(" loyalty ").append(c.getCurrentLoyalty());
      if (c.isInZone(ZoneType.Battlefield)) {
        b.append(c.getController() == player ? " [mine" : " [theirs");
        if (c.isTapped()) b.append(",tapped");
        if (c.isCreature() && c.hasSickness()) b.append(",sick");
        if (!c.getCounters().isEmpty()) b.append(",").append(c.getCounters());
        b.append("]");
      } else if (c.getZone() != null) b.append(" (").append(c.getZone().getZoneType()).append(")");
      return b.append(" id").append(SeatView.number(c)).toString();
    }
    if (o instanceof SpellAbility s) return s.getHostCard().getName() + ": " + s;
    return String.valueOf(o);
  }

  String src(SpellAbility sa) {
    return sa == null || sa.getHostCard() == null ? "" : sa.getHostCard().getName() + ": ";
  }

  void printLog() {
    List<GameLogEntry> l = getGame().getGameLog().getLogEntries(null);
    int n = l.size();
    for (int i = n - 1 - logSeen; i >= 0; i--) {
      String s = l.get(i).toString();
      // A person is told the blocks of an entry that also says who was not blocked. Such an entry
      // is marked, as the coach is not told it (spec 105).
      boolean unblocked =
          seat.person && s.startsWith("Combat: ") && s.matches("(?s).* didn.t block .*");
      if (unblocked)
        s =
            "Combat: "
                + s.substring(8)
                    .lines()
                    .filter(x -> !x.matches(".* didn.t block .*"))
                    .collect(Collectors.joining("\n"));
      if (!s.equals("Combat: ")
          && !s.matches(
              "(?s)(Phase|Mana|Replacement Effect|Damage|Game Outcome|Match"
                  + " Result|Player Control):?.*|.* didn.t block .*")
          && OpenLog.open(s)) {
        out.println("  | " + s);
        said.add(new SeatView.Said("log", s, unblocked ? "unblocked" : "", List.of(), 0));
      }
    }
    logSeen = n;
  }

  // ---- combat arithmetic from public information, for pilots that ask for it
  static int hit(Card c) {
    int d = Math.max(0, c.getNetCombatDamage());
    return c.hasDoubleStrike() ? 2 * d : d;
  }

  static boolean beats(Card a, Card b) {
    return a.getNetCombatDamage() > 0
        && !b.hasKeyword(forge.game.keyword.Keyword.INDESTRUCTIBLE)
        && (a.hasKeyword(forge.game.keyword.Keyword.DEATHTOUCH) || hit(a) >= b.getLethalDamage());
  }

  static boolean early(Card c) {
    return c.hasFirstStrike() || c.hasDoubleStrike();
  }

  static boolean kills(Card a, Card b) {
    return beats(a, b) && !(early(b) && !early(a) && beats(b, a));
  }

  static String clash(Card a, Card b) {
    boolean k = kills(a, b), d = kills(b, a);
    return k && d
        ? "both die"
        : k ? b.getName() + " dies" : d ? a.getName() + " dies" : "nothing dies";
  }

  static boolean augment(int i, List<Card> at, List<Card> bl, int[] of, boolean[] seen) {
    for (int j = 0; j < bl.size(); j++)
      if (!seen[j] && CombatUtil.canBlock(at.get(i), bl.get(j))) {
        seen[j] = true;
        if (of[j] < 0 || augment(of[j], at, bl, of, seen)) {
          of[j] = i;
          return true;
        }
      }
    return false;
  }

  private List<SpellAbility> offered = List.of();
  private List<String> offeredNames = List.of();

  /** Damage this spell or ability would do to the opponent's face, or 0. */
  static int burn(SpellAbility a, Player o) {
    try {
      return a != null
              && a.getApi() == forge.game.ability.ApiType.DealDamage
              && a.usesTargeting()
              && a.canTarget(o)
              && !a.costHasManaX()
          ? forge.game.ability.AbilityUtils.calculateAmount(
              a.getHostCard(), a.getParam("NumDmg"), a)
          : 0;
    } catch (RuntimeException e) {
      return 0;
    }
  }

  /**
   * Damage an all-out attack is sure to do this turn, whatever they block. Zero once attackers can
   * no longer be declared.
   */
  int sureAttack(Player o) {
    return sureAttack(o, null);
  }

  /** As sureAttack(Player), when this spell or ability is used first. */
  int sureAttack(Player o, SpellAbility first) {
    PhaseHandler ph = getGame().getPhaseHandler();
    if (ph.getPlayerTurn() != player || ph.getPhase() != PhaseType.MAIN1) return 0;
    List<Card> at = attackers(o, first), bl = blockers(o);
    List<Card> pings = sureTriggers(at, o);
    // A card that is tapped or sacrificed for it gives no trigger either.
    if (first != null) pings.removeIf(c -> spends(first, c));
    int sure = triggerDamage(pings, at, o) - stopped(at, bl, o);
    for (Card c : at) sure += hit(c);
    return sure;
  }

  /** Those that are sure to be able to attack, after first if there is one. The biggest first. */
  private List<Card> attackers(Player o, SpellAbility first) {
    List<Card> at = new ArrayList<>();
    if (first != null && couldTakeCreature(first)) return at;
    boolean mana = first != null && costsMana(first);
    for (Card c : player.getCreaturesInPlay())
      if (CombatUtil.canAttack(c, o)
          && hit(c) > 0
          && (first == null || !spends(first, c))
          // The engine chooses what pays, so a creature that can make mana may be tapped for it.
          && !(mana && !c.getManaAbilities().isEmpty())) at.add(c);
    at.sort((x, y) -> hit(y) - hit(x));
    return at;
  }

  private static List<Card> blockers(Player o) {
    List<Card> bl = new ArrayList<>();
    for (Card c : o.getCreaturesInPlay()) if (CombatUtil.canBlock(c)) bl.add(c);
    return bl;
  }

  private static List<CostPart> costParts(SpellAbility a) {
    return a.getPayCosts() == null ? List.of() : a.getPayCosts().getCostParts();
  }

  private static boolean spends(SpellAbility a, Card c) {
    return c.equals(a.getHostCard())
        && costParts(a).stream()
            .anyMatch(
                p -> p instanceof CostTap || p instanceof CostSacrifice && p.payCostFromSource());
  }

  private static boolean costsMana(SpellAbility a) {
    return costParts(a).stream()
        .anyMatch(p -> p instanceof CostPartMana m && !m.getMana().isZero());
  }

  private boolean couldTakeCreature(SpellAbility a) {
    Card h = a.getHostCard();
    if (a.isSpell()) {
      if (h.hasKeyword(Keyword.CONVOKE)
          || h.hasKeyword(Keyword.IMPROVISE)
          || h.hasKeyword(Keyword.HARMONIZE)
          || h.hasKeyword(Keyword.CONSPIRE)
          || h.hasKeyword(Keyword.CASUALTY)) return true;
      // An additional cost that the card gives itself is not among the costs of the spell yet.
      for (StaticAbility st : h.getStaticAbilities())
        if (st.checkMode(StaticAbilityMode.RaiseCost)
            && st.hasParam("Cost")
            && takesOthers(new Cost(st.getParam("Cost"), false).getCostParts())) return true;
    }
    if (takesOthers(costParts(a))) return true;
    // To pay mana, the engine may use any mana ability, and what that one costs.
    return costsMana(a)
        && player.getCardsIn(ZoneType.Battlefield).stream()
            .flatMap(c -> c.getManaAbilities().stream())
            .anyMatch(m -> takesOthers(costParts(m)));
  }

  /** Whether paying these could use up a creature other than the card itself. */
  private static boolean takesOthers(List<CostPart> parts) {
    // Only what is known to leave the other creatures alone.
    return !parts.stream()
        .allMatch(
            p ->
                // Waterbend is a kind of mana cost that taps creatures.
                p.getClass() == CostPartMana.class && ((CostPartMana) p).getMaxWaterbend() == null
                    || p instanceof CostTap
                    || p instanceof CostPayLife
                    || p instanceof CostDiscard
                    || p instanceof CostSacrifice && p.payCostFromSource()
                    || p instanceof CostPutCounter in && in.getCounter() == CounterEnumType.LOYALTY
                    || p instanceof CostRemoveCounter out
                        && out.counter == CounterEnumType.LOYALTY);
  }

  /** The damage of the attackers that the best blocks can stop. */
  static int stopped(List<Card> at, List<Card> bl, Player o) {
    List<Card> one = new ArrayList<>(), more = new ArrayList<>();
    List<Integer> need = new ArrayList<>();
    List<Card> order = new ArrayList<>(at);
    order.sort((x, y) -> hit(y) - hit(x));
    for (Card a : order) {
      int n = CombatUtil.getMinNumBlockersForAttacker(a, o);
      // Every choice among these is tried, so there is a limit. Past it one blocker is enough,
      // which can only make the sure attack smaller.
      if (n > 1 && more.size() < 8) {
        more.add(a);
        need.add(Math.min(n, bl.size() + 1));
      } else one.add(a);
    }
    int best = 0;
    for (int set = 0; set < 1 << more.size(); set++) {
      // An attacker is listed once for each blocker it needs.
      List<Card> slots = new ArrayList<>();
      int sum = 0;
      for (int i = 0; i < more.size(); i++)
        if ((set >> i & 1) != 0) {
          sum += hit(more.get(i));
          slots.addAll(Collections.nCopies(need.get(i), more.get(i)));
        }
      int[] of = new int[bl.size()];
      Arrays.fill(of, -1);
      boolean all = true;
      for (int i = 0; all && i < slots.size(); i++)
        all = augment(i, slots, bl, of, new boolean[bl.size()]);
      if (!all) continue;
      // Biggest first is right for those that one creature stops, whoever else is blocked.
      for (Card a : one) {
        slots.add(a);
        if (augment(slots.size() - 1, slots, bl, of, new boolean[bl.size()])) sum += hit(a);
      }
      best = Math.max(best, sum);
    }
    return best;
  }

  /**
   * One Hired Claw or a card like it for each attack trigger that is sure to hit o if these attack.
   */
  List<Card> sureTriggers(List<Card> at, Player o) {
    List<Card> r = new ArrayList<>();
    PhaseHandler ph = getGame().getPhaseHandler();
    Combat cb = getGame().getCombat();
    // The engine enters the declare attackers step before it asks who attacks. Once they are
    // declared, the trigger has gone off or it never will.
    boolean open =
        ph.getPhase().isBefore(PhaseType.COMBAT_DECLARE_ATTACKERS)
            || ph.getPhase() == PhaseType.COMBAT_DECLARE_ATTACKERS
                && (cb == null || cb.getAttackers().isEmpty());
    if (ph.getPlayerTurn() != player || !open) return r;
    for (Card c : player.getCardsIn(ZoneType.Battlefield))
      for (Trigger t : c.getTriggers()) if (ping(t, at, o) > 0) r.add(c);
    return r;
  }

  private int triggerDamage(List<Card> cards, List<Card> at, Player o) {
    int d = 0;
    for (Card c : new LinkedHashSet<>(cards)) for (Trigger t : c.getTriggers()) d += ping(t, at, o);
    return d;
  }

  /** The damage this trigger is sure to do to o, or 0. Anything it does not know means 0. */
  private int ping(Trigger t, List<Card> at, Player o) {
    if (t.isSuppressed()
        || t.getMode() != TriggerType.AttackersDeclared
        || !t.hasParam("ValidAttackers")
        || !Set.of("Mode", "ValidAttackers", "TriggerZones", "Execute", "TriggerDescription")
            .containsAll(t.getMapParams().keySet())
        || !t.getParamOrDefault("TriggerZones", "Battlefield").equals("Battlefield")
        || at.stream().noneMatch(c -> t.matchesValidParam("ValidAttackers", c))) return 0;
    SpellAbility a = t.ensureAbility();
    if (a == null
        || a.getApi() != ApiType.DealDamage
        || !Set.of("DB", "ValidTgts", "NumDmg", "TgtPrompt", "SpellDescription", "StackDescription")
            .containsAll(a.getMapParams().keySet())
        || !"Opponent".equals(a.getParam("ValidTgts"))
        || !a.getParamOrDefault("NumDmg", "").matches("[0-9]{1,3}")) return 0;
    a.setActivatingPlayer(player);
    return a.canTarget(o) ? Integer.parseInt(a.getParam("NumDmg")) : 0;
  }

  // In the amount of a card script: what reads a library, looks into a hand or draws chance.
  private static final Pattern SECRET =
      Pattern.compile("Random|Library|Hand|Sideboard|Valid\\w*All");
  // How many cards are in a hand is public.
  private static final Pattern HAND_SIZE =
      Pattern.compile(
          "CardsIn(Your)?Hand|NumInAllHands|ValidHand Card"
              + "(\\.(You|Opp|ActivePlayer|TargetedPlayer|RememberedPlayer|Chosen)(Own|Ctrl))?"
              + "(?![\\w.+,$])");

  /** Whether the damage of this leads to a value that the seat may not know. */
  private static boolean secret(SpellAbility a) {
    Map<String, String> values = new HashMap<>(a.getHostCard().getSVars());
    values.putAll(a.getSVars());
    Deque<String> left = new ArrayDeque<>(List.of(a.getParamOrDefault("NumDmg", "")));
    while (!left.isEmpty()) {
      String value = left.pop();
      if (SECRET.matcher(HAND_SIZE.matcher(value).replaceAll("")).find()) return true;
      for (String name : List.copyOf(values.keySet())) {
        // A filter has the name right after its comparison, as in cmcLEX.
        String used = "((?<![A-Za-z0-9])|(?<=EQ|NE|LT|LE|GT|GE))" + Pattern.quote(name);
        if (Pattern.compile(used + "(?![A-Za-z0-9])").matcher(value).find())
          left.add(values.remove(name));
      }
    }
    return false;
  }

  /** The numbers for the view of this kind of question, or null if it gets none. Never throws. */
  SeatView.Worked worked(String kind) {
    // Not for others: working it out could change their games.
    if (!seat.person || !List.of("priority", "attack", "block").contains(kind)) return null;
    List<String> facts = new ArrayList<>();
    List<Integer> lethal = new ArrayList<>();
    String[] win = {""};
    try {
      numbers(
          line -> {
            if (line.startsWith("  FACT ")) facts.add(line.substring(7));
            else if (line.startsWith("  LETHAL "))
              for (String id : line.substring(9).split(" "))
                lethal.add(Integer.parseInt(id.substring(2)));
            else if (win[0].isEmpty()) win[0] = "#" + offeredNames.indexOf(line.substring(10));
          },
          // At an attack or a block the spells are from an earlier question.
          kind.equals("priority") ? offered : List.of(),
          true);
    } catch (Throwable e) {
      // An Error too, as in show. Its text may name a hidden card, so it goes nowhere.
      return new SeatView.Worked(List.of(), List.of(), "", true);
    }
    return new SeatView.Worked(facts, lethal, win[0], false);
  }

  void facts() {
    numbers(out::println, offered, false);
  }

  /**
   * The lines of facts, one at a time. With careful, a spell whose damage the seat may not know is
   * left out.
   */
  private void numbers(Consumer<String> to, List<SpellAbility> spells, boolean careful) {
    Player foe = getGame().getPlayers().stream().filter(p -> p != player).findFirst().get();
    for (int i = 0; i < spells.size(); i++) {
      if (careful && secret(spells.get(i))) continue;
      int d = burn(spells.get(i), foe);
      if (d <= 0) continue;
      int sure = sureAttack(foe, spells.get(i));
      if (d + sure >= foe.getLife()) {
        to.accept(
            "  FACT "
                + spells.get(i).getHostCard().getName()
                + " aimed at the opponent does "
                + d
                + (sure > 0 ? " and your attack does at least " + sure : "")
                + ". They have "
                + foe.getLife()
                + " life. THAT WINS THE GAME unless they have a trick.");
        to.accept("  WINCAST " + offeredNames.get(i));
      }
    }
    Game g = getGame();
    Player o = g.getPlayers().stream().filter(p -> p != player).findFirst().get();
    boolean mine = g.getPhaseHandler().getPlayerTurn() == player;
    Combat cb = g.getCombat();
    List<Card> theirs = new ArrayList<>(o.getCreaturesInPlay());
    if (mine && g.getPhaseHandler().getPhase() != PhaseType.MAIN2) {
      List<Card> at = attackers(o, null), bl = blockers(o);
      List<Card> pings = sureTriggers(at, o);
      int triggered = triggerDamage(pings, at, o), total = triggered;
      for (Card c : at) total += hit(c);
      int sure = total - stopped(at, bl, o);
      if (!at.isEmpty()) {
        List<String> names = new ArrayList<>();
        for (Card c : pings) names.add(c.getName());
        to.accept(
            "  FACT Attacking with everything deals "
                + total
                + " if nothing blocks, and at least "
                + sure
                + " even against their best blocks. They have "
                + o.getLife()
                + " life."
                + (pings.isEmpty()
                    ? ""
                    : " That counts "
                        + triggered
                        + " damage from attack triggers ("
                        + String.join(", ", names)
                        + ")."));
        if (sure >= o.getLife()) {
          to.accept("  FACT Attacking with everything WINS THE GAME unless they have a trick.");
          StringBuilder b = new StringBuilder("  LETHAL");
          for (Card c : at) b.append(" id").append(SeatView.number(c));
          to.accept(b.toString());
        }
        for (Card a : at) {
          int need = CombatUtil.getMinNumBlockersForAttacker(a, o);
          List<String> q = new ArrayList<>();
          for (Card b : bl)
            if (CombatUtil.canBlock(a, b)) {
              String who = b.getName() + " " + b.getNetPower() + "/" + b.getNetToughness();
              q.add(need > 1 ? who : "blocked by " + who + ": " + clash(a, b));
            }
          to.accept(
              "  FACT "
                  + a.getName()
                  + " "
                  + a.getNetPower()
                  + "/"
                  + a.getNetToughness()
                  + " id"
                  + SeatView.number(a)
                  + " attacking: "
                  + (q.size() < Math.max(need, 1)
                      ? "nothing they have can block it"
                      : need > 1
                          ? "only "
                              + need
                              + " or more of these together can block it: "
                              + String.join(", ", q)
                          : String.join("; ", new LinkedHashSet<>(q))));
        }
      }
      int back = 0;
      for (Card c : theirs) if (!c.hasKeyword(forge.game.keyword.Keyword.DEFENDER)) back += hit(c);
      if (back > 0)
        to.accept(
            "  FACT Their creatures on the board can hit back for up to "
                + back
                + " next turn. You have "
                + player.getLife()
                + " life"
                + (back >= player.getLife() ? ", so you need to keep blockers or win now." : "."));
    } else if (cb != null && !cb.getAttackers().isEmpty()) {
      int in = 0;
      List<Card> at = new ArrayList<>();
      for (Card a : cb.getAttackers()) {
        at.add(a);
        if (cb.getDefenderByAttacker(a) == player) in += hit(a);
      }
      to.accept(
          "  FACT If you block nothing you take "
              + in
              + " and go to "
              + (player.getLife() - in)
              + (in >= player.getLife() ? ". THAT KILLS YOU, so you must block or respond." : "."));
      for (Card a : at)
        for (Card b : player.getCreaturesInPlay())
          if (CombatUtil.canBlock(a, b, cb)
              && CombatUtil.getMinNumBlockersForAttacker(a, player)
                  <= player.getCreaturesInPlay().stream()
                      .filter(x -> CombatUtil.canBlock(a, x, cb))
                      .count())
            to.accept(
                "  FACT Your "
                    + b.getName()
                    + " "
                    + b.getNetPower()
                    + "/"
                    + b.getNetToughness()
                    + " id"
                    + SeatView.number(b)
                    + " blocking "
                    + a.getName()
                    + " "
                    + a.getNetPower()
                    + "/"
                    + a.getNetToughness()
                    + " id"
                    + SeatView.number(a)
                    + ": "
                    + clash(b, a)
                    + ", saves you "
                    + hit(a));
    }
  }

  static String intent(SpellAbility a) {
    String api = String.valueOf(a.getApi()),
        n = a.getParamOrDefault("NumAtt", "") + a.getParamOrDefault("NumDef", "");
    if (Set.of("DealDamage", "Destroy", "Counter", "Tap", "GainControl").contains(api)
        || (api.equals("ChangeZone") && a.getParamOrDefault("Origin", "").equals("Battlefield"))
        || (api.equals("Pump") && n.contains("-"))
        || a.hasParam("IsCurse")) return "  HARMFUL";
    if ((api.equals("Pump") && n.contains("+"))
        || (api.equals("PutCounter") && a.getParamOrDefault("CounterType", "").equals("P1P1")))
      return "  HELPFUL";
    return null;
  }

  void state() {
    printLog();
    Game g = getGame();
    PhaseHandler ph = g.getPhaseHandler();
    Player o = g.getPlayers().stream().filter(p -> p != player).findFirst().get();
    out.println(
        "== Turn "
            + ph.getTurn()
            + " ("
            + (ph.getPlayerTurn() == player ? "MINE" : "THEIRS")
            + ") "
            + ph.getPhase()
            + " | me "
            + player.getLife()
            + " life, lib "
            + player.getCardsIn(ZoneType.Library).size()
            + " | them "
            + o.getLife()
            + " life, hand "
            + o.getCardsIn(ZoneType.Hand).size()
            + " | pool "
            + player.getManaPool().totalMana());
    for (Player p : List.of(o, player)) {
      Map<String, Integer> lands = new TreeMap<>();
      StringBuilder other = new StringBuilder();
      for (Card c : p.getCardsIn(ZoneType.Battlefield)) {
        if (c.isLand() && !c.isCreature())
          lands.merge(
              c.getName()
                  + (c.hasChosenType() ? "<" + c.getChosenType() + ">" : "")
                  + (c.isTapped() ? "(T)" : ""),
              1,
              Integer::sum);
        else other.append(" | ").append(desc(c));
      }
      out.println("  " + (p == player ? "MINE " : "THEIRS ") + lands + other);
    }
    Map<String, Integer> gy = new TreeMap<>(), og = new TreeMap<>();
    for (Card c : player.getCardsIn(ZoneType.Graveyard)) gy.merge(c.getName(), 1, Integer::sum);
    for (Card c : o.getCardsIn(ZoneType.Graveyard)) og.merge(c.getName(), 1, Integer::sum);
    out.println("  MY GY " + gy + "\n  THEIR GY " + og);
    StringBuilder h = new StringBuilder();
    for (Card c : player.getCardsIn(ZoneType.Hand)) h.append(c.getName()).append(", ");
    out.println("  MY HAND: " + h);
    for (SpellAbilityStackInstance si : g.getStack())
      out.println(
          "  STACK: "
              + si.getSpellAbility().getHostCard().getName()
              + " by "
              + si.getActivatingPlayer()
              + " - "
              + si.getStackDescription());
  }

  // ---- priority
  @Override
  public String chooseCardName(
      SpellAbility sa, java.util.List<forge.card.ICardFace> faces, String m) {
    List<String> names = faces.stream().map(x -> x.getName()).toList();
    return about(sa, () -> pick(src(sa) + "NAME", names, 1, 1).get(0));
  }

  @Override
  public String chooseCardName(
      SpellAbility sa, Predicate<forge.card.ICardFace> cpp, String valid, String m) {
    return about(sa, () -> askCardName(sa, cpp, valid));
  }

  private String askCardName(SpellAbility sa, Predicate<forge.card.ICardFace> cpp, String valid) {
    String names = seat.person ? names(cpp) : "";
    while (true) {
      printLog();
      out.println("? NAME a card for " + src(sa) + valid);
      show(
          () ->
              new SeatView.Question("name", "NAME a card for " + src(sa) + valid, 1, 1, List.of()));
      seat.names = names;
      String s =
          FUZZ ? (RND.nextBoolean() ? "Bringer of the Last Gift" : "Cavern of Souls") : next();
      seat.names = "";
      forge.card.ICardFace c = forge.StaticData.instance().getCommonCards().getFaceByName(s);
      if (c != null && cpp.test(c)) return c.getName();
      err("not a legal name: " + s);
    }
  }

  /**
   * For a person's page (spec 086): every name that the question takes, those of them that are in
   * the own deck, and what is printed on each. Nothing of it comes from a card of the game, so it
   * tells nothing of hidden ones. "" if it cannot be made.
   */
  private String names(Predicate<forge.card.ICardFace> cpp) {
    try {
      var db = forge.StaticData.instance().getCommonCards();
      Map<String, forge.card.ICardFace> all = new TreeMap<>(String.CASE_INSENSITIVE_ORDER);
      for (forge.card.ICardFace face : db.getAllFaces()) {
        forge.card.ICardFace c = db.getFaceByName(face.getName());
        if (c != null && cpp.test(c)) all.put(c.getName(), c);
      }
      Set<String> mine = new HashSet<>();
      for (var card : player.getRegisteredPlayer().getDeck().getMain())
        for (forge.card.ICardFace face : card.getKey().getAllFaces()) mine.add(face.getName());
      return "{\"all\":"
          + array(all.keySet().stream())
          + ",\"mine\":"
          + array(all.keySet().stream().filter(mine::contains))
          + ",\"about\":"
          + array(all.values().stream().map(ClaudeController::printed))
          + "}";
    } catch (Throwable e) {
      // An Error too: a list is no reason to end a game.
      return "";
    }
  }

  private static String array(Stream<String> items) {
    return items.map(SeatView::text).collect(Collectors.joining(",", "[", "]"));
  }

  private static final Pattern SIGN = Pattern.compile("\\{[^}]*\\}");

  /** The type line, the power and toughness, the colors and the rules text, one to a line. */
  private static String printed(forge.card.ICardFace face) {
    // A face keeps its line breaks as a backslash and an n.
    String text = Objects.toString(face.getOracleText(), "").replace("\\n", "\n");
    String signs =
        SIGN.matcher(face.getManaCost() + text)
            .results()
            .map(m -> m.group())
            .collect(Collectors.joining());
    List<String> lands = List.of("Plains", "Island", "Swamp", "Mountain", "Forest");
    List<String> words = List.of("white", "blue", "black", "red", "green");
    String colors =
        IntStream.range(0, 5)
            .filter(
                i ->
                    signs.indexOf("WUBRG".charAt(i)) >= 0
                        || face.getType().hasSubtype(lands.get(i)))
            .mapToObj(words::get)
            .collect(Collectors.joining(" "));
    String size = face.getPower() == null ? "" : face.getPower() + "/" + face.getToughness();
    return Stream.of(face.getType().toString(), size, colors, text)
        .filter(x -> !x.isEmpty())
        .collect(Collectors.joining("\n"));
  }

  private boolean flip = false, untilMine = false;

  @Override
  public List<SpellAbility> orderSimultaneousSa(List<SpellAbility> l) {
    if (seat.person) return askOrder(l);
    List<SpellAbility> r = new ArrayList<>(super.orderSimultaneousSa(l));
    if (flip && r.size() > 1) {
      Collections.reverse(r);
      flip = false;
    }
    return r;
  }

  /** The list in the order that Forge's AI would use, or as it is where that fails. */
  private List<SpellAbility> forgesOrder(List<SpellAbility> l) {
    try {
      // Forge's AI takes out of the list that it is given.
      return super.orderSimultaneousSa(new ArrayList<>(l));
    } catch (RuntimeException e) {
      return l;
    }
  }

  /** The list with the triggers in the order the person wants them put on the stack. */
  private List<SpellAbility> askOrder(List<SpellAbility> l) {
    // Forge's order first, so that the choices as they stand are the answer of Forge's AI.
    List<SpellAbility> t = forgesOrder(l).stream().filter(SpellAbility::isTrigger).toList();
    List<String> n = t.stream().map(this::desc).toList();
    // If they all read the same, no order would differ from another.
    if (Set.copyOf(n).size() < 2) return new ArrayList<>(l);
    IntFunction<SeatView.Choice> what =
        i ->
            new SeatView.Choice(
                "#" + i,
                "trigger",
                n.get(i),
                SeatView.shown(t.get(i).getHostCard(), player, true),
                0,
                "",
                t.get(i).toString(),
                "",
                0);
    triggering = t.stream().map(SpellAbility::getHostCard).toList();
    Iterator<Integer> order;
    try {
      order =
          ask("order", "ORDER your triggers: the first resolves last", n, n.size(), n.size(), what)
              .iterator();
    } finally {
      triggering = List.of();
    }
    List<SpellAbility> r = new ArrayList<>();
    for (SpellAbility sa : l) r.add(sa.isTrigger() ? t.get(order.next()) : sa);
    return r;
  }

  private boolean showMana = false;
  private int skipTurn = -1;
  private Object nextPh = null;
  private int nextTurn = -1;

  @Override
  public List<SpellAbility> chooseSpellAbilityToPlay() {
    Game g = getGame();
    PhaseHandler ph = g.getPhaseHandler();
    PhaseType p = ph.getPhase();
    boolean mine = ph.getPlayerTurn() == player;
    boolean floating = player.getManaPool().totalMana() > 0;
    // Whoever pressed Pass until my turn, End turn or Next wants to skip, with full control too.
    boolean skips =
        mine
            ? skipTurn == ph.getTurn() || (nextTurn == ph.getTurn() && nextPh == ph.getPhase())
            : untilMine;
    boolean full = seat.person && seat.fullControl && !skips;
    if (!g.getStack().isEmpty()
        && g.getStack().peekAbility().getActivatingPlayer() == player
        && !floating
        && !full) return null;
    List<SpellAbility> real = new ArrayList<>(), mana = new ArrayList<>();
    List<String> manaCol = new ArrayList<>();
    pending = null;
    tapped = null;
    for (Card c :
        ComputerUtilAbility.getAvailableLandsToPlay(g, player) == null
            ? new CardCollection()
            : ComputerUtilAbility.getAvailableLandsToPlay(g, player))
      for (SpellAbility sa : c.getAllPossibleAbilities(player, true))
        if (sa.isLandAbility()) {
          sa.setActivatingPlayer(player);
          real.add(sa);
        }
    optSeen = false;
    optHosts.clear();
    // What a person's lines have in alternative and optional costs, for the view.
    Map<SpellAbility, String> extras = new IdentityHashMap<>();
    Map<Card, Set<String>> closed = new LinkedHashMap<>();
    CardCollection av = ComputerUtilAbility.getAvailableCards(g, player);
    for (SpellAbility sa :
        ComputerUtilAbility.getOriginalAndAltCostAbilities(
            ComputerUtilAbility.getSpellAbilities(av, player), player)) {
      if (sa.isLandAbility() || sa.isManaAbility()) continue;
      sa.setActivatingPlayer(player);
      // A person picks the optional costs, so each set of them that can be paid is a line.
      List<OptionalCostValue> costs =
          seat.person ? GameActionUtil.getOptionalCostValues(sa) : List.of();
      for (OptionalCostValue cost : costs) {
        String why = closedBy(sa, cost.getCost());
        if (why != null)
          closed.computeIfAbsent(sa.getHostCard(), c -> new LinkedHashSet<>()).add(why);
      }
      for (List<OptionalCostValue> set : sets(costs)) {
        try {
          SpellAbility w = with(sa, set);
          if (w.canPlay()
              && targetsExist(w)
              && ComputerUtilCost.canPayCost(w, player, false)
              && allowed(w)) {
            real.add(w);
            // Not for others: an identity hash that is taken for them changes their games.
            if (seat.person)
              extras.put(
                  w,
                  Stream.concat(
                          Stream.of(alternative(w), idle(w) ? "idle" : ""),
                          set.stream().map(String::valueOf))
                      .filter(x -> !x.isEmpty())
                      .collect(Collectors.joining(", ")));
          }
        } catch (RuntimeException e) {
          note("(skipped " + sa.getHostCard() + ": " + e + ")");
        }
      }
    }
    if (optSeen) {
      skipOpt = true;
      try {
        for (SpellAbility sa :
            ComputerUtilAbility.getOriginalAndAltCostAbilities(
                ComputerUtilAbility.getSpellAbilities(av, player), player)) {
          if (sa.isLandAbility()
              || sa.isManaAbility()
              || !optHosts.contains(sa.getHostCard().getId())) continue;
          sa.setActivatingPlayer(player);
          if (sa.canPlay()
              && targetsExist(sa)
              && ComputerUtilCost.canPayCost(sa, player, false)
              && allowed(sa)) real.add(sa);
        }
      } finally {
        skipOpt = false;
      }
    }
    // Forge finds a permitted spell twice: as it is, and as permitted. In the command zone it
    // does so with other abilities too.
    Set<Object> once = new HashSet<>();
    real.removeIf(
        sa ->
            (sa.isSpell() || sa.getHostCard().isInZone(ZoneType.Command))
                && !once.add(alike(sa, extras.getOrDefault(sa, alternative(sa)))));
    for (Card c : player.getCardsIn(ZoneType.Battlefield))
      for (SpellAbility m : c.getManaAbilities()) {
        m.setActivatingPlayer(player);
        AbilityManaPart part = manaPart(m);
        // A tap that Forge refuses leaves the card tapped, so these need their mana to be there.
        if (part != null
            && m.canPlay()
            && allowed(m)
            && (part == m.getManaPart()
                || !costsMana(m)
                || ComputerUtilCost.canPayCost(m, player, false))) {
          String op = part.getOrigProduced();
          if (op.equals("Any") || m.getApi() == ApiType.ChooseColor && op.equals("Chosen"))
            op = "Combo W U B R G";
          if (op.startsWith("Combo"))
            for (String x : op.substring(6).split(" ")) {
              mana.add(m);
              manaCol.add(x);
            }
          else {
            mana.add(m);
            manaCol.add(op);
          }
        }
      }
    real.sort(
        Comparator.comparingInt(
            (SpellAbility x) ->
                !x.isSpell() && !x.isLandAbility() && x.getHostCard().isTapped() ? 1 : 0));
    boolean stop;
    if (floating) stop = true;
    else if (real.isEmpty())
      stop = mine && g.getStack().isEmpty() && (p == PhaseType.MAIN1 || p == PhaseType.MAIN2);
    else if (!g.getStack().isEmpty()) stop = true;
    else if (mine)
      stop =
          p == PhaseType.MAIN1
              || p == PhaseType.MAIN2
              || (p == PhaseType.COMBAT_DECLARE_ATTACKERS
                  && g.getCombat() != null
                  && !g.getCombat().getAttackers().isEmpty());
    else {
      boolean atk = g.getCombat() != null && !g.getCombat().getAttackers().isEmpty();
      stop =
          (atk
                  && !untilMine
                  && (p == PhaseType.COMBAT_DECLARE_ATTACKERS
                      || p == PhaseType.COMBAT_DECLARE_BLOCKERS))
              || (p == PhaseType.END_OF_TURN && !untilMine)
              // Before something that was no creature attacks (spec 094).
              || (p == PhaseType.COMBAT_BEGIN
                  && !untilMine
                  && seat.person
                  && newCreature(ph.getPlayerTurn()));
    }
    if (mine) untilMine = false;
    if (!full && (!stop || (mine && skips && !floating && g.getStack().isEmpty()))) return null;
    while (true) {
      state();
      List<SpellAbility> all = new ArrayList<>(real);
      all.addAll(mana);
      List<String> n = new ArrayList<>();
      for (SpellAbility sa : real)
        n.add(
            (sa.isLandAbility() ? "play " : sa.isSpell() ? "cast " : "activate ")
                + sa.getHostCard().getName()
                + (sa.isLandAbility()
                    ? ""
                    : " {"
                        + (sa.getPayCosts() == null ? "" : sa.getPayCosts().toSimpleString())
                        + "}")
                + " "
                + (sa.isSpell() || sa.isLandAbility() ? "" : sa.toString())
                + " id"
                + SeatView.number(sa.getHostCard()));
      offered = real;
      offeredNames = n;
      for (int q = 0; q < mana.size(); q++)
        n.add(
            "tap "
                + mana.get(q).getHostCard().getName()
                + " for "
                + manaCol.get(q)
                + " id"
                + SeatView.number(mana.get(q).getHostCard()));
      for (int i = 0; i < real.size(); i++) out.println("    #" + i + " " + n.get(i));
      if (showMana && !mana.isEmpty()) {
        StringBuilder b = new StringBuilder("    mana:");
        for (int i = real.size(); i < n.size(); i++)
          b.append(" #").append(i).append(" ").append(n.get(i)).append(";");
        out.println(b);
      }
      show(() -> priority(real, mana, manaCol, n, extras, closed));
      if (FUZZ) {
        int t = real.size();
        if (RND.nextInt(4) == 0 || t == 0) {
          return null;
        }
        return new ArrayList<>(List.of(real.get(RND.nextInt(t))));
      }
      String s = next();
      if (s.equalsIgnoreCase("mana")) {
        showMana = true;
        continue;
      }
      showMana = false;
      if ((s.equalsIgnoreCase("pass") || s.equalsIgnoreCase("turn") || s.equalsIgnoreCase("next"))
          && batchTurn != ph.getTurn()) {
        err("ignored stale " + s);
        batchTurn = ph.getTurn();
        continue;
      }
      if (mine
          && (s.equalsIgnoreCase("next") || s.equalsIgnoreCase("turn"))
          && !g.getStack().isEmpty()) {
        err("something is on the stack, use pass");
        continue;
      }
      if (s.equalsIgnoreCase("next")) {
        if (mine) {
          nextPh = ph.getPhase();
          nextTurn = ph.getTurn();
        }
        untilMine = !mine;
        return null;
      }
      if (s.equalsIgnoreCase("flip")) {
        flip = true;
        continue;
      }
      if (s.equalsIgnoreCase("ok")) {
        skipTurn = -1;
        return null;
      }
      if (s.equalsIgnoreCase("pass")
          && !g.getStack().isEmpty()
          && g.getStack().peekAbility().getActivatingPlayer() != player) {
        err("opponent acted: use ok to let it resolve");
        continue;
      }
      if (s.equalsIgnoreCase("pass")) {
        skipTurn = -1;
        return null;
      }
      if (s.equalsIgnoreCase("turn")) {
        skipTurn = ph.getTurn();
        return null;
      }
      java.util.regex.Matcher tm =
          java.util.regex.Pattern.compile("(?i)tap id(\\d+)(?: for)? (\\w)").matcher(s);
      if (tm.matches()) {
        for (String z : n)
          if (z.startsWith("tap ")
              && z.endsWith("for " + tm.group(2).toUpperCase() + " id" + tm.group(1))) s = z;
      }
      int k = match(s, n);
      if (k >= real.size() && !s.startsWith("#") && !s.toLowerCase().startsWith("tap ")) k = -1;
      if (k < 0) {
        err("no option matches '" + s + "'");
        continue;
      }
      if (k >= real.size()) {
        pending = manaCol.get(k - real.size());
        tapped = all.get(k);
        // A player who is chosen picks their own color.
        if (tapped.getApi() != ApiType.ChoosePlayer) manaPart(tapped).setExpressChoice(pending);
      }
      return new ArrayList<>(List.of(all.get(k)));
    }
  }

  /**
   * What two lines of one choice have in common. Only strings and numbers: the identity hash of an
   * enum, taken here, would change the games of others.
   */
  private static List<Object> alike(SpellAbility sa, String extras) {
    List<Object> r =
        new ArrayList<>(
            List.of(
                sa.getHostCard().getId(),
                String.valueOf(sa.getCardStateName()),
                sa.getPayCosts().toSimpleString(),
                // A person's has the optional costs in it too: two can be of one type.
                extras));
    if (sa.isSpell()) {
      r.add(String.valueOf(sa.getOptionalCosts()));
      r.add(sa.getMayPlay() == null ? "" : sa.getMayPlay().getId());
      // The same cost can be for the card face down, and nothing is paid for either size.
      r.add(sa.isCastFaceDown());
      r.add(sa.hasParam("Prototype"));
    }
    return r;
  }

  /** The question of what to do now: n holds the label of each ability, then of each mana tap. */
  private SeatView.Question priority(
      List<SpellAbility> real,
      List<SpellAbility> mana,
      List<String> manaCol,
      List<String> n,
      Map<SpellAbility, String> extras,
      Map<Card, Set<String>> closed) {
    List<SeatView.Choice> l = new ArrayList<>();
    for (int i = 0; i < real.size(); i++) {
      SpellAbility sa = real.get(i);
      String kind = sa.isLandAbility() ? "play" : sa.isSpell() ? "cast" : "activate";
      l.add(
          new SeatView.Choice(
              "#" + i,
              kind,
              n.get(i),
              SeatView.shown(sa.getHostCard(), player, true),
              0,
              sa.isLandAbility() || sa.getPayCosts() == null
                  ? ""
                  : sa.getPayCosts().toSimpleString(),
              kind.equals("activate")
                  ? sa.toString()
                  : seat.person ? extras.getOrDefault(sa, "") : "",
              "",
              0));
    }
    for (int q = 0; q < mana.size(); q++) {
      int i = real.size() + q;
      l.add(
          new SeatView.Choice(
              "#" + i,
              "tap",
              n.get(i),
              SeatView.shown(mana.get(q).getHostCard(), player, true),
              0,
              "",
              "",
              manaCol.get(q),
              0));
    }
    Game g = getGame();
    boolean empty = g.getStack().isEmpty();
    String go =
        !empty && g.getStack().peekAbility().getActivatingPlayer() != player ? "ok" : "pass";
    l.add(choice(go, go, go));
    if (empty) l.add(choice("next", "next", "next"));
    if (empty && g.getPhaseHandler().getPlayerTurn() == player)
      l.add(choice("turn", "turn", "turn"));
    // Only a card that has a line: a click on it opens the list.
    List<SeatView.Closed> not = new ArrayList<>();
    closed.forEach(
        (card, whys) -> {
          if (real.stream().anyMatch(sa -> sa.getHostCard().equals(card)))
            whys.forEach(why -> not.add(new SeatView.Closed(SeatView.number(card), why)));
        });
    return new SeatView.Question("priority", "", 1, 1, l, 0, not);
  }

  private boolean skipOpt = false, optSeen = false;
  private final Set<Integer> optHosts = new HashSet<>();
  public static boolean paying = false;

  @Override
  public List<OptionalCostValue> chooseOptionalCosts(SpellAbility sa, List<OptionalCostValue> l) {
    // A person is asked instead.
    if (skipOpt || seat.person) return new ArrayList<>();
    List<OptionalCostValue> r = super.chooseOptionalCosts(sa, l);
    if (!r.isEmpty()) {
      optSeen = true;
      optHosts.add(sa.getHostCard().getId());
    }
    return r;
  }

  /**
   * The sets of these: none, each alone, then larger ones. Of more than four only none, each alone
   * and all.
   */
  private static <T> List<List<T>> sets(List<T> l) {
    List<List<T>> r = new ArrayList<>();
    if (l.size() > 4) {
      r.add(List.of());
      for (T t : l) r.add(List.of(t));
      r.add(l);
      return r;
    }
    for (int bits = 0; bits < 1 << l.size(); bits++) {
      int set = bits;
      r.add(
          IntStream.range(0, l.size()).filter(i -> (set >> i & 1) != 0).mapToObj(l::get).toList());
    }
    // A stable sort, so sets of one size stay in Forge's order.
    r.sort(Comparator.comparingInt(List::size));
    return r;
  }

  /** The alternative cost of this spell in words, such as "Evoke" or "Web Slinging", or "". */
  static String alternative(SpellAbility sa) {
    AlternativeCost a = sa.getAlternativeCost();
    return a == null ? "" : a.name().replaceAll("(?<=[a-z])(?=[A-Z])", " ");
  }

  /** The spell with these optional costs added. */
  private SpellAbility with(SpellAbility sa, List<OptionalCostValue> costs) {
    SpellAbility w = GameActionUtil.addOptionalCosts(sa, costs);
    w.setActivatingPlayer(player);
    return w;
  }

  public Card chooseCounterCard(CardCollection l) {
    return pick("PUT -1/-1 COUNTER on (cost)", l, 1, 1).get(0);
  }

  private String pending = null;

  /** The mana ability that the seat tapped itself. */
  private SpellAbility tapped;

  /**
   * The part of a mana ability that makes the mana, or null if no line can offer it. Some choose
   * first and make the mana in a sub-ability. The others that do reveal cards, which Forge would
   * pick for the seat, or leave the mana to chance.
   */
  private static AbilityManaPart manaPart(SpellAbility m) {
    if (m.getManaPart() != null) return m.getManaPart();
    ApiType a = m.getApi();
    if (a != ApiType.ChooseColor && a != ApiType.ChoosePlayer && a != ApiType.PutCounter)
      return null;
    return m.getAllManaParts().get(0);
  }

  @Override
  public byte chooseColor(String m, SpellAbility sa, forge.card.ColorSet c) {
    if (pending != null) return forge.card.MagicColor.fromName(pending);
    return super.chooseColor(m, sa, c);
  }

  /**
   * Whether no card forbids this. An X spell stays if X = 0 may be cast, or if X = 1 may and can be
   * paid: a card that counts odd and even forbids one of the two.
   */
  private boolean allowed(SpellAbility sa) {
    if (!sa.costHasManaX()) return unforbidden(sa);
    return withX(sa, 0, () -> unforbidden(sa))
        || withX(sa, 1, () -> unforbidden(sa) && ComputerUtilCost.canPayCost(sa, player, false));
  }

  private static boolean withX(SpellAbility sa, int x, BooleanSupplier ask) {
    Integer was = sa.getXManaCostPaid();
    sa.setXManaCostPaid(x);
    try {
      return ask.getAsBoolean();
    } finally {
      sa.setXManaCostPaid(was);
    }
  }

  /**
   * Forge's canPlay does not ask this. A spell is asked about as Forge's AI asks: on a copy of the
   * card, in the face that is cast, as if on the stack from where the card is now.
   */
  private boolean unforbidden(SpellAbility sa) {
    try {
      Card card = sa.getHostCard();
      if (sa.isSpell()) {
        Card face = sa.getAlternateHost(card);
        Card copy = face != null ? face : CardCopyService.getLKICopy(card);
        copy.setLKICMC(-1);
        copy.setLastKnownZone(getGame().getStackZone());
        copy.setCastFrom(card.getZone());
        card = copy;
      }
      return sa.checkRestrictions(card, player);
    } catch (RuntimeException e) {
      // The choice stays. Nothing is said, as it could tell of a card that may not be told of.
      return true;
    }
  }

  boolean targetsExist(SpellAbility sa) {
    for (SpellAbility a = sa; a != null; a = a.getSubAbility())
      if (a.usesTargeting() && a.getMinTargets() > 0 && candidates(a).isEmpty()) return false;
    return true;
  }

  List<GameObject> candidates(SpellAbility a) {
    List<GameObject> r = new ArrayList<>();
    for (GameEntity e : a.getTargetRestrictions().getAllCandidates(a))
      if (a.getApi() != ApiType.Counter) r.add(e);
    if (a.getApi() == ApiType.Counter)
      for (SpellAbilityStackInstance si : getGame().getStack())
        if (si.getSpellAbility() != a && a.canTargetSpellAbility(si.getSpellAbility()))
          r.add(si.getSpellAbility());
    return r;
  }

  boolean askTargets(SpellAbility root) {
    for (SpellAbility a = root; a != null; a = a.getSubAbility()) {
      if (!a.usesTargeting()) continue;
      // This also works out what a spell divides among its targets.
      a.clearTargets();
      boolean divided = a.isDividedAsYouChoose();
      // With nothing to divide, as with X = 0, there are no targets and the spell is still cast.
      if (divided && a.getStillToDivide() <= 0) continue;
      List<GameObject> c = candidates(a);
      int min = a.getMinTargets(), max = Math.min(a.getMaxTargets(), c.size());
      // Each target gets at least 1.
      if (divided) {
        if (min > a.getStillToDivide()) return false;
        max = Math.min(max, a.getStillToDivide());
      }
      if (c.isEmpty()) {
        if (min > 0) return false;
        continue;
      }
      if (max <= 0) continue;
      if (min == 0
          && a.getApi() == ApiType.Tap
          && c.stream().noneMatch(x -> x instanceof Card k && k.getController() != player))
        continue;
      if (intent(a) != null) note(intent(a));
      Player foe = getGame().getPlayers().stream().filter(p -> p != player).findFirst().get();
      // A person must not learn a hidden card from the number. A pilot's guardrails read the line.
      if (!(seat.person && secret(a)) && burn(a, foe) > 0)
        note("  BURN " + burn(a, foe) + " " + sureAttack(foe, root) + " " + foe.getLife());
      String title = "TARGET for " + src(a) + says(a);
      int most = max;
      for (GameObject o : about(a, () -> pick(title, c, min, most))) a.getTargets().add(o);
      if (divided) share(a);
    }
    return true;
  }

  /** Gives out all that the ability divides among its targets, at least 1 to each. */
  private void share(SpellAbility a) {
    String what =
        a.getApi() == ApiType.DealDamage
            ? "damage"
            : a.getApi() == ApiType.PutCounter
                ? "counters"
                : a.getApi() == ApiType.PreventDamage ? "prevention" : "amount";
    List<GameObject> targets = new ArrayList<>(a.getTargets());
    for (int i = 0; i < targets.size(); i++) {
      GameObject target = targets.get(i);
      int left = a.getStillToDivide(), after = targets.size() - 1 - i;
      int share = after == 0 ? left : 1;
      if (after > 0 && left - after > 1) {
        String title = "SHARE for " + src(a) + what + " to " + desc(target) + ", " + left + " left";
        List<String> numbers =
            IntStream.rangeClosed(1, left - after).mapToObj(String::valueOf).toList();
        share = 1 + about(a, () -> ask(title, numbers, 1, 1)).get(0);
      }
      a.addDividedAllocation(target, share);
    }
  }

  /**
   * What a title says after the card's name. A person also reads the text of a trigger whose
   * ability has none, unless that would tell of a card they may not see.
   */
  private String says(SpellAbility a) {
    String own = a.getDescription();
    Card host = a.getHostCard();
    if (!seat.person || !seen(host)) return own;
    String text = own;
    Trigger t = a.getTrigger();
    if (text.isEmpty() && t != null) {
      // It puts the card's name in place of CARDNAME.
      text = t.replaceAbilityText(t.toString(), a.getRootAbility());
      // It can name a second card too: what made an effect, or what lent the trigger.
      for (Card other : new Card[] {host.getEffectSource(), t.getOriginalHost()})
        if (other != null
            && !seen(getGame().getCardState(other))
            && text.contains(other.getDisplayName())) return own;
    }
    // The name once more says nothing.
    return text.equals(host.getName()) || text.equals("CARDNAME") ? "" : text;
  }

  /** Whether this seat may see which card this is. */
  private boolean seen(Card c) {
    return c.getView().canBeShownTo(player.getView())
        && (!c.isFaceDown() || c.getView().canFaceDownBeShownTo(player.getView()));
  }

  @Override
  public boolean playChosenSpellAbility(SpellAbility sa) {
    if (sa.isLandAbility()) {
      if (sa.canPlay()) sa.resolve();
      return true;
    }
    int otherX = seat.person && !sa.costHasManaX() ? highestOtherX(sa) : -1;
    if (sa.costHasManaX() || otherX >= 0) {
      String title = "X for " + sa.getHostCard().getName();
      // A person gets what can be paid, and may say no. Others are asked as before.
      int top = otherX >= 0 ? otherX : seat.person ? highestX(sa) : 10;
      int least =
          otherX >= 0 && sa.hasParam("XMin")
              ? AbilityUtils.calculateAmount(sa.getHostCard(), sa.getParam("XMin"), sa)
              : 0;
      List<Integer> may =
          IntStream.rangeClosed(least, top)
              .filter(n -> withX(sa, n, () -> unforbidden(sa)))
              .boxed()
              .toList();
      if (may.isEmpty()) return true;
      List<String> numbers = may.stream().map(String::valueOf).toList();
      List<Integer> x = about(sa, () -> ask(title, numbers, seat.person ? 0 : 1, 1));
      if (x.isEmpty()) return true;
      sa.setXManaCostPaid(may.get(x.get(0)));
    }
    SpellAbility paid = colored(sa);
    if (paid == null) return true;
    paying = true;
    Boolean ok;
    try {
      // A person is not playWithRollback's: what it could not play is not tried again that turn.
      ok =
          seat.person
              ? asking(paid, paid.getPayCosts(), false, () -> casts(paid), back(paid))
              : Boolean.valueOf(playWithRollback(paid, a -> askTargets(a)));
    } finally {
      paying = false;
    }
    if (Boolean.FALSE.equals(ok)) err("engine could not play " + sa.getHostCard());
    return true;
  }

  /** The highest X that Forge says can be paid, or 10 if it cannot say. */
  private int highestX(SpellAbility sa) {
    Integer was = sa.getXManaCostPaid();
    int top = 0;
    try {
      // Some cards work their X out themselves. Then no number costs more, and none is the highest.
      sa.setXManaCostPaid(0);
      int none = unpaid(sa).getConvertedManaCost();
      sa.setXManaCostPaid(999);
      if (unpaid(sa).getConvertedManaCost() == none) return 10;
      while (top < 999) {
        sa.setXManaCostPaid(top + 1);
        if (!ComputerUtilCost.canPayCost(sa, player, false)) break;
        top++;
      }
    } catch (RuntimeException e) {
      note("(no highest X for " + sa.getHostCard() + ": " + e + ")");
      top = 10;
    } finally {
      sa.setXManaCostPaid(was);
    }
    return top;
  }

  // ---- what a person gives up to pay a cost (spec 096)
  /** Thrown where a person takes a cost back, or where what is left cannot pay it. */
  private static final class TakenBack extends RuntimeException {
    final boolean refused;

    TakenBack(boolean refused) {
      super(null, null, false, false);
      this.refused = refused;
    }
  }

  /** The board as the others saw it before a spell left its place for the stack. */
  record Held(SeatView.Side side, String picture) {}

  /** Set from before a person's spell moves until it is paid or back, and shown to the others. */
  volatile Held held;

  /** A payment whose costs a person is asked about. */
  private static final class Payment {
    final Card host;
    final boolean must;
    final CardCollection given = new CardCollection(), tapping = new CardCollection();
    boolean asked, mana;

    /** What is to be paid, with the extra costs that were said yes to. */
    Cost cost;

    Payment(Card host, Cost cost, boolean must) {
      this.host = host;
      this.cost = cost;
      this.must = must;
    }
  }

  private Payment payment;

  /** While a cost question is open: whether none is an answer, and the total to reach. */
  private boolean takesBack;

  private int total;

  /**
   * Runs this, asking a person for what its costs take. null if the person took it back, or was
   * told that it could not be paid.
   */
  private Boolean asking(
      SpellAbility sa, Cost cost, boolean must, BooleanSupplier pay, Runnable back) {
    if (!seat.person) return pay.getAsBoolean();
    Payment before = payment;
    Held was = held;
    if (sa.isSpell()) held = seen();
    payment = new Payment(sa.getHostCard(), cost, must);
    try {
      if (pay.getAsBoolean()) return true;
      if (!payment.asked) return false;
      err("The game could not pay this.");
    } catch (TakenBack e) {
      if (back != null) back.run();
      if (e.refused) err("The game could not pay this.");
    } finally {
      for (Card c : payment.given) c.setUsedToPay(false);
      payment = before;
      held = was;
    }
    return null;
  }

  private Held seen() {
    Player other = getGame().getPlayers().stream().filter(p -> p != player).findFirst().get();
    return new Held(SeatView.side(player, other), Duel.spectate(getGame()));
  }

  /** As playWithRollback, but what the person was asked about is not remembered as refused. */
  private boolean casts(SpellAbility sa) {
    Card card = sa.getHostCard();
    int illegal = getGame().getStack().getIllegalAdditionCount(card);
    boolean played =
        ComputerUtil.handlePlayingSpellAbility(player, sa, a -> askTargets(a))
            && getGame().getStack().getIllegalAdditionCount(card) == illegal;
    if (!played && !payment.asked) getAi().noteFailedCast(AiController.castKey(sa));
    return played;
  }

  /** What puts the card of this back where it is now, without a word in the log. */
  private Runnable back(SpellAbility sa) {
    Card card = sa.getHostCard();
    Zone from = sa.isSpell() && !card.isCopiedSpell() ? getGame().getZoneOf(card) : null;
    int place = from == null ? 0 : from.getCards().indexOf(card);
    int waiting = getGame().getTriggerHandler().getWaitingTriggerCount();
    boolean frozen = getGame().getStack().isFrozen();
    // An ability is the same object each time: what paid its last use is not given back.
    sa.clearManaPaid();
    sa.getPayingManaAbilities().clear();
    return () -> {
      CostPayment none = new CostPayment(sa.getPayCosts(), sa);
      GameActionUtil.rollbackAbility(sa, from, place, none, card, waiting);
      sa.setXManaCostPaid(null);
      if (!frozen) getGame().getStack().unfreezeStack();
    };
  }

  @Override
  public boolean payManaCost(
      ManaCost toPay,
      CostPartMana part,
      SpellAbility sa,
      String prompt,
      ManaConversionMatrix matrix,
      boolean effect) {
    BooleanSupplier pay = () -> super.payManaCost(toPay, part, sa, prompt, matrix, effect);
    return payment == null ? pay.getAsBoolean() : withMana(pay);
  }

  /** Runs this, in which Forge chooses what pays mana and asks nothing. */
  private boolean withMana(BooleanSupplier mana) {
    Payment now = payment;
    // What is tapped for the cost cannot be tapped for mana too, by convoke or a Springleaf Drum.
    List<Card> down = now.tapping.stream().filter(c -> !c.isTapped()).toList();
    down.forEach(c -> c.setTapped(true));
    boolean was = now.mana;
    now.mana = true;
    try {
      return mana.getAsBoolean();
    } finally {
      now.mana = was;
      down.forEach(c -> c.setTapped(false));
    }
  }

  @Override
  public void playSpellAbilityNoStack(SpellAbility sa, boolean canSetupTargets) {
    if (!seat.person) {
      super.playSpellAbilityNoStack(sa, canSetupTargets);
      return;
    }
    if (canSetupTargets) getAi().doTrigger(sa, true);
    asking(
        sa,
        sa.getPayCosts(),
        sa.getPayCosts().isMandatory(),
        () -> ComputerUtil.playNoStack(player, sa, getGame(), true),
        null);
  }

  @Override
  public boolean payCombatCost(Card c, Cost cost, SpellAbility sa, String prompt) {
    if (!seat.person) return super.payCombatCost(c, cost, sa, prompt);
    return Boolean.TRUE.equals(
        asking(
            sa,
            sa.getPayCosts(),
            false,
            () -> ComputerUtil.playNoStack(c.getController(), sa, getGame(), true),
            null));
  }

  /** The highest X of a cost that is not mana, or -1 if the person is to pick none. */
  private int highestOtherX(SpellAbility sa) {
    int top = -1;
    try {
      if (!sa.getSVar("X").equals("Count$xPaid")) return -1;
      Card card = sa.getHostCard();
      ZoneType zone = sa.isSpell() ? getGame().getZoneOf(card).getZoneType() : null;
      for (CostPart part : costParts(sa)) {
        Integer most = "X".equals(part.getAmount()) ? part.getMaxAmountX(sa, player, false) : null;
        if (most == null) continue;
        // Forge counts the spell itself, which has left its place by the time it is paid.
        if ((part instanceof CostExile exile && exile.getFrom().contains(zone)
                || part instanceof CostDiscard && player.getCardsIn(ZoneType.Hand).contains(card))
            && !valid(new CardCollection(card), sa, part.getType()).isEmpty()) most--;
        top = top < 0 ? most : Math.min(top, most);
      }
      if (top >= 0 && sa.hasParam("XMax"))
        top = Math.min(top, AbilityUtils.calculateAmount(card, sa.getParam("XMax"), sa));
    } catch (RuntimeException e) {
      note("(no highest X for " + sa.getHostCard().getName() + ": " + e + ")");
    }
    return top;
  }

  /** Why this optional cost cannot be paid now, if it is not mana and cannot be, else null. */
  private String closedBy(SpellAbility sa, Cost cost) {
    try {
      if (cost.isOnlyManaCost() || CostPayment.canPayAdditionalCosts(cost, sa, false)) return null;
      String why = "you cannot pay it now.";
      if (cost.hasSpecificCostType(CostCollectEvidence.class)) {
        CardCollectionView yard = player.getCardsIn(ZoneType.Graveyard);
        yard = CardLists.filter(yard, CardPredicates.canExiledBy(sa, false));
        why = "your graveyard has only " + CardLists.getTotalCMC(yard) + ".";
      }
      return cost.toSimpleString() + ": " + why;
    } catch (RuntimeException e) {
      return null;
    }
  }

  /**
   * What the payer picks for this part of a cost, or null for Forge's AI to decide. AiCostDecision
   * asks it.
   */
  public static PaymentDecision cost(Player p, SpellAbility sa, CostPart part, boolean effect) {
    if (!(p.getController() instanceof ClaudeController c)) return null;
    Payment now = c.payment;
    if (now == null || now.mana || !sa.getHostCard().equals(now.host)) return null;
    try {
      PaymentDecision picked = c.picked(sa, part, effect);
      if (picked != null) c.affordable(sa, effect);
      return picked;
    } catch (TakenBack e) {
      throw e;
    } catch (RuntimeException e) {
      c.note("(could not work out a cost of " + sa.getHostCard().getName() + ")");
      return null;
    }
  }

  /**
   * Refuses the picks, before anything is paid, where the mana cannot be paid with them set aside.
   */
  private void affordable(SpellAbility sa, boolean effect) {
    // To work these out, Forge asks which creature to sacrifice.
    if (sa.isEmerge() || sa.isOffering()) return;
    CardCollection aside = CardLists.filter(payment.given, Card::isUsedToPay);
    if (payment.cost.hasTapCost()) {
      aside.add(sa.getHostCard());
      payment.tapping.add(sa.getHostCard());
    }
    boolean payable = withMana(() -> manaFor(payment.cost, sa, aside, effect));
    if (!payable) throw new TakenBack(true);
  }

  private PaymentDecision picked(SpellAbility sa, CostPart part, boolean effect) {
    if (part.payCostFromSource()) return null;
    String type = part.getType();
    // What Forge's words cannot say, it decides.
    if (type.equals("OriginalHost")
        || type.contains("sharesCreatureTypeWith")
        || type.contains("SameName")
        || type.contains("DifferentNames")) return null;
    // A crew cost has no amount, only a total.
    boolean power = type.contains("+withTotalPowerGE");
    int n = power ? 0 : part.getAbilityAmount(sa);
    if (!power && n <= 0) return null;
    CardCollectionView field = player.getCardsIn(ZoneType.Battlefield);
    CardCollection from;
    String what;
    if (part instanceof CostSacrifice) {
      if (part.getAmount().equals("All")) return null;
      from = CardLists.filter(valid(field, sa, type), CardPredicates.canBeSacrificedBy(sa, effect));
      what = "sacrifice " + counted(n, noun(part));
    } else if (part instanceof CostExile exile) {
      // Zone restriction 0 is from one and the same graveyard.
      if (type.equals("All")
          || type.contains("FromTopGrave")
          || type.contains("withTotalCMCGE")
          || exile.zoneRestriction == 0
          || exile.getFrom().equals(List.of(ZoneType.Library))) return null;
      CardCollection pool = new CardCollection();
      for (ZoneType z : exile.getFrom())
        // Nobody picks from another player's hand or library.
        pool.addAll(
            exile.zoneRestriction == 1 || z.isHidden()
                ? player.getCardsIn(z)
                : getGame().getCardsIn(z));
      from = CardLists.filter(valid(pool, sa, type), CardPredicates.canExiledBy(sa, effect));
      String zones =
          exile.getFrom().stream()
              .map(z -> z.name().toLowerCase(Locale.ROOT))
              .collect(Collectors.joining(" or "));
      boolean own = exile.zoneRestriction == 1;
      what =
          exile.getFrom().equals(List.of(ZoneType.Battlefield))
              ? "exile " + counted(n, noun(part)) + (own ? " you control" : "")
              : "exile " + counted(n, cardNoun(part)) + " from " + (own ? "your " : "a ") + zones;
    } else if (part instanceof CostTapType tap) {
      int need = power ? Integer.parseInt(type.split("withTotalPowerGE")[1]) : 0;
      from = valid(field, sa, type.split("\\+withTotalPowerGE")[0]);
      if (!tap.canTapSource) from.remove(sa.getHostCard());
      // Picked with its number already (spec 114).
      if (harmonizer != null && sa.isHarmonize() && type.contains("powerEQ"))
        from = CardLists.filter(from, c -> c == harmonizer);
      from = CardLists.filter(from, sa.isCrew() ? CardPredicates.CAN_CREW : CardPredicates.CAN_TAP);
      if (power) {
        CardCollection crew =
            give(
                sa,
                "tap creatures with total power " + need,
                from,
                1,
                need,
                c -> CardLists.getTotalPower(List.of(c), sa));
        // Not for mana as well: that would tap them for nothing.
        for (Card c : crew) c.setUsedToPay(true);
        return PaymentDecision.card(crew);
      }
      what = "tap " + counted(n, "untapped " + noun(part)) + " you control";
    } else if (part instanceof CostUntapType untap) {
      from = valid(getGame().getCardsIn(ZoneType.Battlefield), sa, type);
      if (!untap.canUntapSource) from.remove(sa.getHostCard());
      from = CardLists.filter(from, c -> c.canUntap(null, false));
      what = "untap " + counted(n, "tapped " + noun(part)) + " you control";
    } else if (part instanceof CostReturn) {
      from = valid(field, sa, type);
      what = "return " + counted(n, noun(part)) + " you control to your hand";
    } else if (part instanceof CostPutCardToLib lib) {
      if (lib.isSameZone()) return null;
      from = valid(player.getCardsIn(lib.getFrom()), sa, type);
      String zone = lib.getFrom().name().toLowerCase(Locale.ROOT);
      what = "put " + counted(n, cardNoun(part)) + " from your " + zone + " into your library";
    } else if (part instanceof CostReveal reveal) {
      if (type.equals("Hand") || type.equals("SameColor")) return null;
      from = valid(player.getCardsIn(reveal.getRevealFrom()), sa, type);
      what = (part instanceof CostBehold ? "behold " : "reveal ") + counted(n, noun(part));
    } else if (part instanceof CostCollectEvidence) {
      from =
          CardLists.filter(
              player.getCardsIn(ZoneType.Graveyard), CardPredicates.canExiledBy(sa, effect));
      return PaymentDecision.card(give(sa, "collect evidence " + n, from, 1, n, Card::getCMC));
    } else if (part instanceof CostRemoveCounter out) {
      if (out.counter == null) return null;
      from = valid(player.getCardsIn(out.zone), sa, type);
      from =
          CardLists.filter(
              from, c -> c.getCounters(out.counter) >= n && c.canRemoveCounters(out.counter));
      String name = out.counter.getName() + " counter";
      Card one = give(sa, "remove " + counted(n, name), from, 1, 0, null).get(0);
      GameEntityCounterTable table = new GameEntityCounterTable();
      table.put(null, one, out.counter, n);
      return PaymentDecision.counters(table);
    } else if (part instanceof CostRemoveAnyCounter any) {
      return counters(sa, any, valid(field, sa, type), n);
    } else return null;
    CardCollection picked = give(sa, what, from, n, 0, null);
    // One that could make mana by being used up must not, or the cost has nothing to take.
    for (Card c : picked)
      if (part instanceof CostTapType || sacrificesForMana(c)) c.setUsedToPay(true);
    if (part instanceof CostTapType) payment.tapping.addAll(picked);
    return PaymentDecision.card(picked);
  }

  private CardCollection valid(CardCollectionView cards, SpellAbility sa, String type) {
    return CardLists.getValidCards(cards, type.split(";"), player, sa.getHostCard(), sa);
  }

  /** One counter at a time, each from a permanent that is picked. */
  private PaymentDecision counters(
      SpellAbility sa, CostRemoveAnyCounter part, CardCollection from, int n) {
    Map<Card, Map<CounterType, Integer>> taken = new LinkedHashMap<>();
    // The counters of this kind that the card has left, by the name of their kind.
    Function<Card, Optional<CounterType>> left =
        c ->
            c.getCounters().elementSet().stream()
                .filter(k -> part.counter == null || k.equals(part.counter))
                .filter(c::canRemoveCounters)
                .filter(k -> c.getCounters(k) > taken.getOrDefault(c, Map.of()).getOrDefault(k, 0))
                .min(Comparator.comparing(CounterType::getName));
    String name = part.counter == null ? "counter" : part.counter.getName() + " counter";
    for (int i = 0; i < n; i++) {
      List<Card> has = from.stream().filter(c -> left.apply(c).isPresent()).toList();
      if (has.isEmpty()) throw new TakenBack(true);
      Card one = has.size() == 1 ? has.get(0) : ask(sa, "remove 1 " + name, has, 1, 0, null).get(0);
      taken
          .computeIfAbsent(one, c -> new LinkedHashMap<>())
          .merge(left.apply(one).orElseThrow(), 1, Integer::sum);
    }
    GameEntityCounterTable table = new GameEntityCounterTable();
    taken.forEach((c, kinds) -> kinds.forEach((k, x) -> table.put(null, c, k, x)));
    return PaymentDecision.counters(table);
  }

  /**
   * The cards for one part: n of them, or with a total any number that reaches it. Asked only where
   * there is something to choose. None that an earlier part has taken.
   */
  private CardCollection give(
      SpellAbility sa,
      String what,
      CardCollection from,
      int n,
      int need,
      ToIntFunction<Card> worth) {
    CardCollection left = new CardCollection(from);
    left.removeAll(payment.given);
    int sum = need == 0 ? 0 : left.stream().mapToInt(worth).sum();
    boolean all = need == 0 ? left.size() == n : true;
    if (need == 0 ? left.size() < n : sum < need) throw new TakenBack(true);
    for (Card c : left) if (need > 0 && sum - worth.applyAsInt(c) >= need) all = false;
    CardCollection r = all ? left : new CardCollection(ask(sa, what, left, n, need, worth));
    payment.given.addAll(r);
    return r;
  }

  private List<Card> ask(
      SpellAbility sa, String what, List<Card> from, int n, int need, ToIntFunction<Card> worth) {
    String title = "COST for " + sa.getHostCard().getName() + ": " + what;
    List<String> names = from.stream().map(this::desc).toList();
    IntFunction<SeatView.Choice> choice =
        i ->
            new SeatView.Choice(
                "#" + i,
                "card",
                names.get(i),
                SeatView.shown(from.get(i), player, true),
                0,
                "",
                need == 0 ? "" : String.valueOf(worth.applyAsInt(from.get(i))),
                "",
                0);
    while (true) {
      payment.asked = true;
      takesBack = !payment.must;
      total = need;
      List<Integer> r;
      try {
        int most = need == 0 ? n : from.size();
        r = about(sa, () -> ask("choose", title, names, n, most, choice));
      } finally {
        takesBack = false;
        total = 0;
      }
      List<Card> picked = r.stream().distinct().map(from::get).toList();
      if (picked.size() < r.size()) err("need each one once");
      else if (need > 0 && picked.stream().mapToInt(worth).sum() < need)
        err("need a total of " + need);
      else return picked;
    }
  }

  /** What the cost allows, in Forge's words. */
  private static String noun(CostPart part) {
    String words = part.getDescriptiveType();
    // A script's own filter is put into words.
    if (words.equals(part.getType()))
      words = Lang.getInstance().describeValidList(part.getType().replace(';', ','));
    return words
        .replaceFirst("^(an?|another) ", "")
        .replace("other ", "")
        .replace(" you control", "");
  }

  /** The same for what is not on the battlefield. */
  private static String cardNoun(CostPart part) {
    String words = noun(part);
    return words.toLowerCase(Locale.ROOT).contains("card") ? words : words + " card";
  }

  private static String counted(int n, String noun) {
    // Not Lang.nounWithNumeral, which spells the number out.
    return n + " " + (n == 1 ? noun : Lang.getPlural(noun));
  }

  // ---- paying for a card that counts colors
  /** So much of one kind of mana, spent on a card, turns on what the text says. */
  record Spent(String symbol, int n, String text) {}

  private static final Pattern ADAMANT = Pattern.compile("Count\\$Adamant(?:_(\\d+))?\\.(\\w+)\\.");

  static List<Spent> conditions(SpellAbility sa) {
    Map<String, Spent> r = new LinkedHashMap<>();
    var state = sa.getHostCard().getCurrentState();
    // The triggers go first: they have the words of the effect.
    Stream<String[]> all =
        Stream.concat(
            StreamSupport.stream(state.getTriggers().spliterator(), false)
                .map(
                    t ->
                        new String[] {
                          t.getParamOrDefault("CheckSVar", ""),
                          t.getParamOrDefault("TriggerDescription", "")
                        }),
            state.getSVars().values().stream().map(v -> new String[] {v, ""}));
    all.forEach(
        x -> {
          var m = ADAMANT.matcher(x[0]);
          if (!m.find()) return;
          int n = m.group(1) == null ? 3 : Integer.parseInt(m.group(1));
          String symbol = forge.card.MagicColor.toShortString(m.group(2));
          r.putIfAbsent(symbol + n, new Spent(symbol, n, x[1]));
        });
    return List.copyOf(r.values());
  }

  /**
   * The ways to pay that turn on as much as can be turned on together, by their words. Each is the
   * spell with the colors written into its cost.
   */
  private Map<String, SpellAbility> ways(SpellAbility sa, List<Spent> all) {
    Map<List<Spent>, SpellAbility> can = new LinkedHashMap<>();
    for (List<Spent> set : sets(all)) {
      SpellAbility w = set.isEmpty() ? null : written(sa, set);
      if (w != null) can.put(set, w);
    }
    Map<String, SpellAbility> r = new TreeMap<>();
    can.forEach(
        (set, w) -> {
          if (can.keySet().stream().anyMatch(o -> o.size() > set.size() && o.containsAll(set)))
            return;
          r.put(
              set.stream()
                  .map(c -> ("{" + c.symbol() + "}").repeat(c.n()) + ": " + c.text())
                  .collect(Collectors.joining(" ")),
              w);
        });
    return r;
  }

  /** The spell with what these need written into its cost, or null if it cannot be paid so. */
  private SpellAbility written(SpellAbility sa, List<Spent> set) {
    Map<String, Integer> need = new LinkedHashMap<>();
    for (Spent c : set) need.merge(c.symbol(), c.n(), Math::max);
    ManaCost mana = sa.getPayCosts().getCostMana().getManaCostFor(sa);
    List<String> cost = new ArrayList<>();
    for (ManaCostShard shard : mana) {
      String own = shard.toString().replaceAll("[{}/]", "");
      // A hybrid symbol takes the color that is needed most.
      String color =
          Arrays.stream(own.split(""))
              .filter(x -> need.getOrDefault(x, 0) > 0)
              .max(Comparator.comparing(need::get))
              .orElse(null);
      if (color != null) need.merge(color, -1, Integer::sum);
      cost.add(color == null ? own : color);
    }
    int generic = mana.getGenericCost(), left = 0;
    for (int n : need.values()) left += n;
    if (left > generic) return null;
    need.forEach((color, n) -> cost.addAll(Collections.nCopies(n, color)));
    if (generic > left) cost.add(0, String.valueOf(generic - left));
    SpellAbility w = sa.copyWithManaCostReplaced(player, new Cost(String.join(" ", cost), false));
    // Reductions, of colored mana too, must leave as much to pay as before, the colors included.
    ManaCostBeingPaid after = unpaid(w);
    if (after.getConvertedManaCost() != unpaid(sa).getConvertedManaCost()) return null;
    for (Spent c : set)
      if (StreamSupport.stream(after.toManaCost().spliterator(), false)
              .filter(x -> x.toString().equals("{" + c.symbol() + "}"))
              .count()
          < c.n()) return null;
    return ComputerUtilCost.canPayCost(w, player, false) ? w : null;
  }

  private ManaCostBeingPaid unpaid(SpellAbility sa) {
    return ComputerUtilMana.calculateManaCost(sa.getPayCosts(), sa, player, true, 0, false);
  }

  /** Whether a spell with another cost than the printed one can turn on none of its effects. */
  private boolean idle(SpellAbility sa) {
    if (alternative(sa).isEmpty()) return false;
    try {
      List<Spent> all = conditions(sa);
      return !all.isEmpty() && ways(sa, all).isEmpty();
    } catch (RuntimeException e) {
      note("(no ways to pay for " + sa.getHostCard() + ": " + e + ")");
      return false;
    }
  }

  /**
   * The spell as it is to be paid: with colors in its cost where a card counts them, and as it is
   * where nothing is to be chosen. null if the person does not cast it after all.
   */
  SpellAbility colored(SpellAbility sa) {
    if (!sa.isSpell()) return sa;
    Map<String, SpellAbility> ways;
    try {
      List<Spent> all = conditions(sa);
      if (all.isEmpty()) return sa;
      ways = ways(sa, all);
    } catch (RuntimeException e) {
      note("(no ways to pay for " + sa.getHostCard() + ": " + e + ")");
      return sa;
    }
    if (ways.isEmpty()) return sa;
    List<String> words = List.copyOf(ways.keySet());
    if (words.size() == 1) return ways.get(words.get(0));
    String title = "PAY for " + sa.getHostCard().getName() + ": which effect?";
    List<Integer> i = about(sa, () -> ask(title, words, seat.person ? 0 : 1, 1));
    return i.isEmpty() ? null : ways.get(words.get(i.get(0)));
  }

  @Override
  protected boolean triggerTargets(SpellAbility sa, boolean mandatory) {
    return askTargets(sa instanceof WrappedAbility w ? w.getWrappedAbility() : sa);
  }

  @Override
  public boolean chooseTargetsFor(SpellAbility sa) {
    return askTargets(sa);
  }

  @Override
  public boolean confirmTrigger(WrappedAbility w) {
    if (w.isMandatory()) return true;
    SpellAbility a = w.getWrappedAbility();
    // A person is not asked to pay what they cannot: a yes would do nothing.
    if (seat.person
        && a.hasParam("Cost")
        && a.getActivatingPlayer() == player
        && !ComputerUtilCost.canPayCost(a, player, true)) return false;
    return about(w, () -> yesNo("Use trigger? " + src(w) + says(w)));
  }

  @Override
  public boolean confirmAction(
      SpellAbility sa,
      PlayerActionConfirmMode m,
      String msg,
      List<String> o,
      Card c,
      Map<String, Object> pa) {
    if (msg != null && msg.startsWith("Do you want to play")) return true;
    return about(sa, () -> yesNo(src(sa) + msg));
  }

  @Override
  public boolean confirmReplacementEffect(
      ReplacementEffect re, SpellAbility e, GameEntity a, String q) {
    if (q != null && q.contains("Superior Spider-Man")) {
      if (getGame().getPlayers().stream()
          .allMatch(
              p ->
                  CardLists.filter(p.getCardsIn(ZoneType.Graveyard), CardPredicates.CREATURES)
                      .isEmpty())) return false;
      q = "copy a creature with Spider-Man";
    }
    // Forge's words name neither the card nor the place, which matters to the commander's owner.
    if (re != null
        && re.hasParam("CommanderMoveReplacement")
        && e != null
        && e.getReplacingObject(AbilityKey.Card) instanceof Card c
        && c.getOwner() == player
        && e.getReplacingObject(AbilityKey.OriginalParams) instanceof Map<?, ?> replaced
        && replaced.get(AbilityKey.Destination) instanceof ZoneType to
        // The hand or the library: the effect replaces no other move.
        && to.isHidden()) {
      String where =
          SeatView.commanderName(c) + " would go to your " + to.name().toLowerCase(Locale.ROOT);
      return about(c, () -> yesNo(where + ". Put it into the command zone instead?"));
    }
    String title = "Apply? " + q;
    // The title does not always name the card, so it may be one that this seat must not know.
    Card host = re == null ? null : re.getHostCard();
    if (host != null && !host.getView().canBeShownTo(player.getView())) host = null;
    return about(host, () -> yesNo(title));
  }

  @Override
  public boolean payCostToPreventEffect(
      Cost cost, SpellAbility sa, boolean paid, FCollectionView<Player> payers) {
    if (!ComputerUtilCost.canPayCost(cost, sa, player, true)) return false;
    String title = "Pay " + cost + " for " + src(sa) + "?";
    // A face-down card has no name to put there.
    if (seat.person && sa.getHostCard().isFaceDown())
      title = "Pay " + cost + " for a face-down card: ?";
    if (seat.person) title += unpaidCounters(sa);
    String asked = title;
    if (!about(sa, () -> yesNo(asked))) return false;
    return Boolean.TRUE.equals(
        asking(
            sa,
            cost,
            false,
            () -> new CostPayment(cost, sa).payComputerCosts(new AiCostDecision(player, sa, true)),
            null));
  }

  /** For a counter unless it is paid, as ward is: what of yours is countered if you do not. */
  private String unpaidCounters(SpellAbility sa) {
    // Switched, as on Dash Hopes: it is countered if somebody does pay.
    if (sa.getApi() != ApiType.Counter || sa.hasParam("UnlessSwitched")) return "";
    for (SpellAbility x :
        sa.usesTargeting()
            ? sa.getTargets().getTargetSpells()
            : AbilityUtils.getDefinedSpellAbilities(
                sa.getHostCard(), sa.getParam("Defined"), sa))
      if (x.getActivatingPlayer() == player && (!x.isSpell() || x.isCounterableBy(sa))) {
        Card c = x.getHostCard();
        String name = c.isFaceDown() ? "face-down card" : c.getName();
        return " If not, your " + (x.isSpell() ? "" : "ability of ") + name + " is countered.";
      }
    return "";
  }

  @Override
  public List<AbilitySub> chooseModeForAbility(
      SpellAbility sa, List<AbilitySub> possible, int min, int num, boolean rep) {
    List<AbilitySub> ok = new ArrayList<>();
    for (AbilitySub s : possible) if (targetsExist(s)) ok.add(s);
    List<String> n = new ArrayList<>();
    for (AbilitySub s : ok) n.add(s.getDescription());
    List<AbilitySub> r = new ArrayList<>();
    for (int i : about(sa, () -> ask("MODE for " + src(sa), n, min, num))) r.add(ok.get(i));
    return r;
  }

  @Override
  public String chooseSomeType(
      String kind, SpellAbility sa, Collection<String> valid, boolean opt) {
    List<String> l = new ArrayList<>(valid);
    return l.get(about(sa, () -> ask(src(sa) + "choose " + kind, l, 1, 1)).get(0));
  }

  @Override
  public int chooseNumber(SpellAbility sa, String t, int min, int max) {
    // Forge asks for these numbers before it asks whether the cost is paid.
    if (seat.person && t.equals("Choose X for Casualty")) return casualtyX = casualtyX(sa, max);
    if (seat.person && t.equals("Choose power of creature to tap")) return harmonize(sa);
    List<String> l = new ArrayList<>();
    for (int i = min; i <= max; i++) l.add("" + i);
    return min + about(sa, () -> ask(src(sa) + t, l, 1, 1)).get(0);
  }

  @Override
  public int chooseNumber(SpellAbility sa, String t, int min, int max, Map<String, Object> p) {
    return chooseNumber(sa, t, min, max);
  }

  // ---- a person decides about an extra cost (spec 114)
  /** The creature that a person picked to tap for harmonize, or null. */
  private Card harmonizer;

  private int casualtyX;

  @Override
  public int chooseNumberForKeywordCost(
      SpellAbility sa, Cost cost, KeywordInterface keyword, String prompt, int max) {
    if (!seat.person) return super.chooseNumberForKeywordCost(sa, cost, keyword, prompt, max);
    // These two were asked with their number.
    if (sa.isHarmonize() && keyword == sa.getKeyword())
      return paid(cost, harmonizer == null ? 0 : 1);
    if (keyword.getOriginal().startsWith("Casualty:X")) return paid(cost, casualtyX > 0 ? 1 : 0);
    List<String> words = new ArrayList<>(), sums = new ArrayList<>();
    String why;
    try {
      int n = 0;
      // A cost that is free could be paid for ever.
      while (n < Math.min(max, 99) && payable(sa, with(sa, cost, n + 1), null)) n++;
      if (n == 0) return 0;
      // The choice at each place is that many times.
      why = max == 1 ? keyword.getReminderText() : "";
      if (max == 1) words.addAll(List.of("no", cost.toSimpleString()));
      else
        for (int i = 0; i <= n; i++) {
          words.add(String.valueOf(i));
          sums.add(times(cost, i));
        }
    } catch (RuntimeException e) {
      note("(no question about " + keyword.getTitle() + " of " + sa.getHostCard().getName() + ")");
      return 0;
    }
    return paid(cost, extra(sa, keyword, words, sums, why));
  }

  /** Asks and returns the place of the answer. none takes the spell back. */
  private int extra(
      SpellAbility sa,
      KeywordInterface keyword,
      List<String> words,
      List<String> costs,
      String why) {
    // A card's own sentence has no name of a keyword, as on Chorus of the Conclave.
    String what = keyword.getTitle().isEmpty() ? "Extra mana" : keyword.getTitle();
    String title = "EXTRA for " + sa.getHostCard().getName() + ": " + what;
    IntFunction<SeatView.Choice> choice =
        i ->
            new SeatView.Choice(
                "#" + i,
                "text",
                words.get(i),
                null,
                0,
                costs.isEmpty() ? "" : costs.get(i),
                why,
                "",
                0);
    if (payment != null) payment.asked = true;
    takesBack = payment != null && !payment.must;
    try {
      return about(sa, () -> ask("choose", title, words, 1, 1, choice)).get(0);
    } finally {
      takesBack = false;
    }
  }

  /** Counts the cost that was said yes to with what is to be paid. */
  private int paid(Cost cost, int times) {
    if (payment != null)
      for (int i = 0; i < times; i++) payment.cost = payment.cost.copy().add(cost);
    return times;
  }

  /** All that is to be paid, with this cost added so many times. */
  private Cost with(SpellAbility sa, Cost cost, int times) {
    Cost all = (payment == null ? sa.getPayCosts() : payment.cost).copy();
    for (int i = 0; i < times; i++) all = all.copy().add(cost);
    return all;
  }

  /**
   * Whether all of it can be paid together. Forge looks at one part at a time. kept: a creature
   * that is picked already, or null.
   */
  private boolean payable(SpellAbility sa, Cost all, Card kept) {
    SpellAbility with = sa.copyWithDefinedCost(all);
    if (!ComputerUtilCost.canPayCost(with, player, sa.isTrigger())) return false;
    int energy = 0;
    // One list for each card that is used up: what it may be.
    List<CardCollection> slots = new ArrayList<>();
    int taps = 0;
    for (CostPart part : all.getCostParts()) {
      if (part instanceof CostPayEnergy) energy += part.getAbilityAmount(with);
      if (part.payCostFromSource()) continue;
      CardCollection can = usable(with, part);
      if (can == null) continue;
      can.remove(kept);
      // The taps stand first, so that a card that makes no mana goes to them.
      for (int i = part.getAbilityAmount(with); i > 0; i--)
        if (part instanceof CostTapType) slots.add(taps++, can);
        else slots.add(can);
    }
    if (energy > player.getCounters(CounterEnumType.ENERGY)) return false;
    // Those that make no mana are taken first, so that as few mana sources as can be are used up.
    Card[] in = new Card[slots.size()];
    // Those that make the least mana now are given up first, so that the most is left to pay with.
    slots.stream()
        .flatMap(CardCollection::stream)
        .distinct()
        .sorted(Comparator.comparingInt(this::manaNow))
        .forEach(c -> place(c, slots, in, new boolean[in.length]));
    if (Arrays.asList(in).contains(null)) return false;
    CardCollection aside = new CardCollection();
    for (int i = 0; i < in.length; i++) if (i < taps || sacrificesForMana(in[i])) aside.add(in[i]);
    // It cannot pay mana as well.
    if (kept != null) aside.add(kept);
    if (aside.isEmpty()) return true;
    List<Card> down = aside.stream().filter(c -> !c.isTapped()).toList();
    down.forEach(c -> c.setTapped(true));
    try {
      return manaFor(all, with, aside, false);
    } finally {
      down.forEach(c -> c.setTapped(false));
    }
  }

  /** The cards that may pay this part, or null if it uses up none. */
  private CardCollection usable(SpellAbility sa, CostPart part) {
    String type = part.getType();
    CardCollectionView cards = player.getCardsIn(ZoneType.Battlefield);
    // Teamwork counts power, not cards.
    if (part instanceof CostTeamwork || "All".equals(part.getAmount())) return null;
    if (part instanceof CostExile exile) {
      CardCollection pool = new CardCollection();
      for (ZoneType z : exile.getFrom())
        pool.addAll(
            exile.zoneRestriction == 1 || z.isHidden()
                ? player.getCardsIn(z)
                : getGame().getCardsIn(z));
      cards = pool;
    } else if (part instanceof CostDiscard) cards = player.getCardsIn(ZoneType.Hand);
    else if (!(part instanceof CostSacrifice || part instanceof CostTapType)) return null;
    // Forge's words for these are no filter. It has looked at them by itself.
    if (type.equals("All")
        || type.equals("Hand")
        || type.equals("Random")
        || type.contains("+with")) return null;
    CardCollection can = valid(cards, sa, type);
    if (part instanceof CostTapType) return CardLists.filter(can, CardPredicates.CAN_TAP);
    if (part instanceof CostSacrifice)
      return CardLists.filter(can, CardPredicates.canBeSacrificedBy(sa, false));
    return can;
  }

  /** Gives the card a place, moving others on if they have another one. */
  private static boolean place(Card c, List<CardCollection> slots, Card[] in, boolean[] seen) {
    for (int i = 0; i < in.length; i++) {
      if (seen[i] || !slots.get(i).contains(c)) continue;
      seen[i] = true;
      if (in[i] == null || place(in[i], slots, in, seen)) {
        in[i] = c;
        return true;
      }
    }
    return false;
  }

  /** The most mana the card can make as it is now: none if it is tapped or too new. */
  private int manaNow(Card c) {
    int most = 0;
    for (SpellAbility m : c.getManaAbilities()) {
      m.setActivatingPlayer(player);
      if (m.canPlay()) most = Math.max(most, m.amountOfManaGenerated(true));
    }
    return most;
  }

  private static boolean sacrificesForMana(Card c) {
    return c.getManaAbilities().stream()
        .anyMatch(m -> m.getPayCosts().hasSpecificCostType(CostSacrifice.class));
  }

  /** Whether the mana of this cost can be paid without these. */
  private boolean manaFor(Cost cost, SpellAbility sa, CardCollection aside, boolean effect) {
    return ComputerUtilMana.getManaAbilitiesToPayCost(
            ComputerUtilMana.calculateManaCost(cost, sa, player, true, 0, effect),
            sa,
            player,
            effect,
            aside,
            null,
            aside,
            aside,
            0)
        != null;
  }

  /** What paying this so many times costs. */
  private static String times(Cost cost, int times) {
    if (!cost.isOnlyManaCost()) return times + " x " + cost.toSimpleString();
    ManaCostBeingPaid sum = new ManaCostBeingPaid(ManaCost.ZERO);
    for (int i = 0; i < times; i++) sum.addManaCost(cost.getTotalMana());
    return times == 0 ? "{0}" : sum.toString();
  }

  /** The X of casualty that a person picks. 0 is to cast the spell without. */
  private int casualtyX(SpellAbility sa, int max) {
    List<Integer> numbers = new ArrayList<>(List.of(0));
    List<String> words = new ArrayList<>(List.of("0")),
        costs = new ArrayList<>(List.of("Cast it without"));
    for (KeywordInterface keyword : sa.getHostCard().getKeywords()) {
      if (!keyword.getOriginal().startsWith("Casualty:X")) continue;
      try {
        for (int n = 1; n <= max; n++) {
          Cost cost =
              new Cost(
                  "Sac<1/Creature.powerGE" + n + "/creature with power " + n + " or greater>",
                  false);
          if (!payable(sa, with(sa, cost, 1), null)) continue;
          numbers.add(n);
          words.add(String.valueOf(n));
          costs.add(cost.toSimpleString());
        }
      } catch (RuntimeException e) {
        note("(no question about Casualty X of " + sa.getHostCard().getName() + ")");
        return 0;
      }
      if (numbers.size() == 1) return 0;
      return numbers.get(extra(sa, keyword, words, costs, ""));
    }
    return 0;
  }

  /** Asks which creature to tap for harmonize, if any, and returns its power. */
  private int harmonize(SpellAbility sa) {
    harmonizer = null;
    List<Card> creatures = new ArrayList<>();
    List<String> words = new ArrayList<>(List.of("no")), costs = new ArrayList<>();
    String why;
    try {
      KeywordInterface keyword = sa.getKeyword();
      why = keyword.getReminderText();
      costs.add(left(sa, 0));
      for (Card c : CardLists.filter(player.getCreaturesInPlay(), CardPredicates.CAN_TAP)) {
        int power = c.getNetPower();
        if (power < 0) continue;
        if (!tapping(sa, power, with -> payable(with, with.getPayCosts(), c))) continue;
        creatures.add(c);
        words.add(
            "tap %s %d/%d id%d"
                .formatted(c.getName(), power, c.getNetToughness(), SeatView.number(c)));
        costs.add(left(sa, power));
      }
    } catch (RuntimeException e) {
      note("(no question about harmonize of " + sa.getHostCard().getName() + ")");
      return 0;
    }
    if (creatures.isEmpty()) return 0;
    int picked = extra(sa, sa.getKeyword(), words, costs, why);
    if (picked == 0) return 0;
    harmonizer = creatures.get(picked - 1);
    return harmonizer.getNetPower();
  }

  /**
   * Asks this about the spell as it is cast with a creature of this power tapped. Forge reads the
   * power from the card's cast spell.
   */
  private <T> T tapping(SpellAbility sa, int power, Function<SpellAbility, T> question) {
    SpellAbility with = sa.copyWithDefinedCost(with(sa, Cost.Zero, 0));
    with.setOptionalKeywordAmount(sa.getKeyword(), power);
    Card card = sa.getHostCard();
    SpellAbility was = card.getCastSA();
    card.setCastSA(with);
    try {
      return question.apply(with);
    } finally {
      card.setCastSA(was);
    }
  }

  /** The mana that is left to pay with a creature of this power tapped. */
  private String left(SpellAbility sa, int power) {
    return tapping(
        sa,
        power,
        with ->
            ComputerUtilMana.calculateManaCost(with.getPayCosts(), with, player, true, 0, false)
                .toString());
  }

  // ---- cards
  @Override
  public void reveal(CardCollectionView cards, ZoneType zone, Player owner, String m, boolean s) {
    if (owner != player && !cards.isEmpty()) {
      out.println("  REVEALED (their " + zone + "): " + cards);
      List<SeatView.Shown> shown = new ArrayList<>();
      for (Card c : cards) shown.add(SeatView.revealed(c.getView()));
      said.add(new SeatView.Said("revealed", "", String.valueOf(zone), shown, 0));
    }
    super.reveal(cards, zone, owner, m, s);
  }

  public CardCollection askDiscard(int min, int max, CardCollection valid, SpellAbility sa) {
    return new CardCollection(about(sa, () -> pick("DISCARD " + src(sa), valid, min, max)));
  }

  @Override
  public CardCollection chooseCardsToDiscardFrom(
      Player p,
      SpellAbility sa,
      CardCollection valid,
      int min,
      int max,
      forge.game.player.DelayedReveal dr) {
    // only what the card reveals: the rest of their hand stays hidden
    if (p != player && dr != null) {
      List<String> names = new ArrayList<>();
      List<SeatView.Shown> shown = new ArrayList<>();
      for (CardView c : dr.getCards()) {
        names.add(c.getName());
        shown.add(SeatView.revealed(c));
      }
      said.add(
          new SeatView.Said("revealed", "", "Hand", shown, p.getCardsIn(ZoneType.Hand).size()));
      out.println(
          "  REVEALED (their Hand, "
              + names.size()
              + " of "
              + p.getCardsIn(ZoneType.Hand).size()
              + "): "
              + String.join(", ", names));
    }
    String title = "DISCARD from " + p + " - " + src(sa);
    return new CardCollection(about(sa, () -> pick(title, valid, min, max)));
  }

  @Override
  public CardCollectionView chooseCardsToDiscardUnlessType(
      int num, CardCollectionView hand, String[] u, SpellAbility sa) {
    while (true) {
      List<Card> r = pick("DISCARD " + num + ", or 1 of type " + String.join("/", u), hand, 1, num);
      if (r.size() == num
          || r.size() >= hand.size()
          || r.get(0).isValid(u, player, sa.getHostCard(), sa)) return new CardCollection(r);
      err("illegal discard");
    }
  }

  @Override
  public CardCollectionView chooseCardsToDiscardToMaximumHandSize(int n) {
    return new CardCollection(pick("DISCARD to hand size", player.getCardsIn(ZoneType.Hand), n, n));
  }

  @Override
  public CardCollectionView chooseCardsForEffect(
      CardCollectionView l,
      SpellAbility sa,
      String t,
      int min,
      int max,
      boolean opt,
      Map<String, Object> p) {
    return new CardCollection(about(sa, () -> pick(src(sa) + t, l, opt ? 0 : min, max)));
  }

  @Override
  public <T extends GameEntity> T chooseSingleEntityForEffect(
      FCollectionView<T> l,
      forge.game.player.DelayedReveal dr,
      SpellAbility sa,
      String t,
      boolean opt,
      Player tp,
      Map<String, Object> p) {
    if (dr != null) reveal(dr);
    // Paying by itself taps for the seat, so only a tap of the seat's own asks for whom.
    if (sa.getApi() == ApiType.ChoosePlayer && sa.isManaAbility() && sa != tapped)
      return (T) player;
    List<T> r = about(sa, () -> pick(src(sa) + t, l, opt ? 0 : 1, 1));
    return r.isEmpty() ? null : r.get(0);
  }

  @Override
  public <T extends GameEntity> List<T> chooseEntitiesForEffect(
      FCollectionView<T> l,
      int min,
      int max,
      forge.game.player.DelayedReveal dr,
      SpellAbility sa,
      String t,
      Player tp,
      Map<String, Object> p) {
    if (dr != null) reveal(dr);
    return about(sa, () -> pick(src(sa) + t, l, min, max));
  }

  @Override
  public SpellAbility chooseSingleSpellForEffect(
      List<SpellAbility> l, SpellAbility sa, String t, Map<String, Object> p) {
    return l.size() == 1 ? l.get(0) : about(sa, () -> pick(src(sa) + t, l, 1, 1)).get(0);
  }

  @Override
  public Card chooseSingleCardForZoneChange(
      ZoneType d,
      List<ZoneType> o,
      SpellAbility sa,
      CardCollection l,
      forge.game.player.DelayedReveal dr,
      String t,
      boolean opt,
      Player dec) {
    List<Card> r = about(sa, () -> pick(src(sa) + t, l, opt ? 0 : 1, 1));
    return r.isEmpty() ? null : r.get(0);
  }

  @Override
  public CardCollectionView choosePermanentsToSacrifice(
      SpellAbility sa, int min, int max, CardCollectionView v, String m) {
    return new CardCollection(about(sa, () -> pick("SACRIFICE " + src(sa) + m, v, min, max)));
  }

  @Override
  public ImmutablePair<CardCollection, CardCollection> arrangeForScry(CardCollection top) {
    return split(top, "BOTTOM (rest stays on top)");
  }

  @Override
  public ImmutablePair<CardCollection, CardCollection> arrangeForSurveil(CardCollection top) {
    return split(top, "GRAVEYARD (rest stays on top)");
  }

  /** The order in which a person has what stays on top, as places in the question, or null. */
  private List<Integer> onTop;

  ImmutablePair<CardCollection, CardCollection> split(CardCollection top, String w) {
    onTop = null;
    seat.ordering = seat.person;
    CardCollection b;
    try {
      b = new CardCollection(pick("Put into " + w, top, 0, top.size()));
    } finally {
      seat.ordering = false;
    }
    CardCollection t = new CardCollection(top);
    t.removeAll(b);
    if (onTop != null) t = new CardCollection(onTop.stream().map(top::get).toList());
    return ImmutablePair.of(t, b);
  }

  @Override
  public boolean playSaFromPlayEffect(SpellAbility sa) {
    if (!allowed(sa)) return false;
    List<OptionalCostValue> o = GameActionUtil.getOptionalCostValues(sa);
    if (!o.isEmpty() && seat.person) sa = askOptionalCosts(sa, o);
    else if (!o.isEmpty()) {
      SpellAbility w = GameActionUtil.addOptionalCosts(sa, o);
      w.setActivatingPlayer(player);
      String title = "Pay optional cost " + o + " for " + sa.getHostCard() + "?";
      if (ComputerUtilCost.canPayCost(w, player, true) && about(w, () -> yesNo(title))) sa = w;
    }
    sa = colored(sa);
    if (sa == null || !askTargets(sa)) return false;
    SpellAbility spell = sa;
    Runnable back = seat.person ? back(spell) : null;
    paying = true;
    try {
      return Boolean.TRUE.equals(
          asking(
              spell,
              spell.getPayCosts(),
              spell.getPayCosts().isMandatory(),
              () -> ComputerUtil.playStack(spell, player, getGame()),
              back));
    } finally {
      paying = false;
    }
  }

  /** The spell with the optional costs a person picks for it. Nothing is asked if none can be. */
  private SpellAbility askOptionalCosts(SpellAbility sa, List<OptionalCostValue> costs) {
    List<SpellAbility> spells = new ArrayList<>(List.of(sa));
    List<String> names = new ArrayList<>(List.of("none"));
    for (List<OptionalCostValue> set : sets(costs)) {
      if (set.isEmpty()) continue;
      try {
        SpellAbility w = with(sa, set);
        if (ComputerUtilCost.canPayCost(w, player, true)) {
          spells.add(w);
          names.add(set.stream().map(String::valueOf).collect(Collectors.joining(", ")));
        }
      } catch (RuntimeException e) {
        note("(skipped " + sa.getHostCard() + ": " + e + ")");
      }
    }
    if (spells.size() == 1) return sa;
    String title = "Pay optional costs for " + sa.getHostCard() + "?";
    return spells.get(about(sa, () -> ask(title, names, 1, 1)).get(0));
  }

  // ---- mulligan and combat
  /** How many cards a person still has to put on the bottom, if they keep this hand. */
  private int owed;

  @Override
  public boolean mulliganKeepHand(Player first, int ret) {
    CardCollectionView hand = player.getCardsIn(ZoneType.Hand);
    // Forge does nothing for a mulligan of no cards, so there is nothing to choose.
    if (seat.person && hand.isEmpty()) return true;
    StringBuilder h = new StringBuilder();
    for (Card c : hand) h.append(c.getName()).append(", ");
    boolean keep =
        yesNo(
            "KEEP? "
                + (first == player ? "(on the play) " : "(on the draw) ")
                + "bottom "
                + (ret + owed)
                + " | "
                + h);
    if (keep && owed > 0) {
      for (Card c : bottom(hand, owed)) getGame().getAction().moveToLibrary(c, -1, null);
      owed = 0;
    }
    return keep;
  }

  @Override
  public CardCollectionView tuckCardsViaMulligan(CardCollectionView hand, int n) {
    // A person keeps or mulligans first, and picks after "keep". Not when the whole hand goes:
    // Forge would allow one more mulligan from seven cards, and then keep them without asking.
    owed = seat.person && n < hand.size() ? n : 0;
    if (owed > 0 || n == 0) return CardCollection.EMPTY;
    return seat.person ? new CardCollection(hand) : bottom(hand, n);
  }

  private CardCollection bottom(CardCollectionView hand, int n) {
    while (true) {
      CardCollection picked = new CardCollection(pick("BOTTOM after mulligan", hand, n, n));
      // A card named twice is one card. A person would keep a card too many.
      if (!seat.person || picked.size() == n) return picked;
      err("need each one once");
    }
  }

  @Override
  public void declareAttackers(Player attacker, Combat combat) {
    while (true) {
      List<Card> cs = new ArrayList<>();
      List<GameEntity> ds = new ArrayList<>();
      List<String> n = new ArrayList<>();
      for (Card c : player.getCreaturesInPlay())
        for (GameEntity d : combat.getDefenders())
          if (CombatUtil.canAttack(c, d)) {
            cs.add(c);
            ds.add(d);
            n.add(desc(c) + " -> " + (d instanceof Card x ? desc(x) : "player"));
          }
      if (cs.isEmpty()) return;
      state();
      combat.clearAttackers();
      IntFunction<SeatView.Choice> what =
          i ->
              new SeatView.Choice(
                  "#" + i,
                  "attack",
                  n.get(i),
                  SeatView.shown(cs.get(i), player, true),
                  ds.get(i) instanceof Card x ? SeatView.number(x) : 0,
                  "",
                  "",
                  "",
                  0);
      for (int i : ask("attack", "ATTACK with", n, 0, cs.size(), what))
        if (!combat.isAttacking(cs.get(i))) combat.addAttacker(cs.get(i), ds.get(i));
      if (CombatUtil.validateAttackers(combat)) return;
      err("illegal attack");
      combat.clearAttackers();
    }
  }

  @Override
  public void declareBlockers(Player defender, Combat combat) {
    while (true) {
      List<Card> bs = new ArrayList<>(), as = new ArrayList<>();
      List<String> n = new ArrayList<>();
      List<Integer> needs = new ArrayList<>();
      for (Card b : player.getCreaturesInPlay())
        for (Card a : combat.getAttackers())
          if (CombatUtil.canBlock(a, b, combat)) {
            int need = CombatUtil.getMinNumBlockersForAttacker(a, player);
            long can =
                player.getCreaturesInPlay().stream()
                    .filter(x -> CombatUtil.canBlock(a, x, combat))
                    .count();
            if (need > can) continue; // e.g. menace and we have one blocker
            bs.add(b);
            as.add(a);
            needs.add(need > 1 ? need : 0);
            n.add(
                desc(b)
                    + " blocks "
                    + desc(a)
                    + (need > 1 ? " (needs " + need + " blockers)" : ""));
          }
      if (bs.isEmpty()) return;
      state();
      out.println(
          "  ATTACKERS: "
              + combat.getAttackers().stream()
                  .map(a -> desc(a) + " -> " + combat.getDefenderByAttacker(a))
                  .toList());
      IntFunction<SeatView.Choice> what =
          i ->
              new SeatView.Choice(
                  "#" + i,
                  "block",
                  n.get(i),
                  SeatView.shown(bs.get(i), player, true),
                  SeatView.number(as.get(i)),
                  "",
                  "",
                  "",
                  needs.get(i));
      List<Integer> r = ask("block", "BLOCKS", n, 0, bs.size(), what);
      for (int i : r) combat.addBlocker(as.get(i), bs.get(i));
      String v = CombatUtil.validateBlocks(combat, defender);
      if (v == null) return;
      err("illegal block: " + v);
      for (int i : r) combat.undoBlockingAssignment(bs.get(i));
    }
  }

  public static class Lobby extends LobbyPlayerAi {
    final Seat st;
    boolean made = false;

    public Lobby(Seat s) {
      super(s.name, null);
      st = s;
    }

    @Override
    public Player createIngamePlayer(Game g, int id) {
      if (made) return super.createIngamePlayer(g, id);
      made = true;
      Player p = new Player(getName(), g, id);
      p.setFirstController(new ClaudeController(g, p, this, st));
      return p;
    }
  }
}
