// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import com.google.common.eventbus.Subscribe;
import forge.*;
import forge.ai.*;
import forge.card.*;
import forge.deck.*;
import forge.game.*;
import forge.game.card.*;
import forge.game.ability.effects.CounterEffect;
import forge.game.event.GameEvent;
import forge.game.event.GameEventPlayerPriority;
import forge.game.event.GameEventSpellAbilityCast;
import forge.game.event.GameEventSpellRemovedFromStack;
import forge.game.player.*;
import forge.game.spellability.SpellAbility;
import forge.game.spellability.SpellAbilityView;
import forge.game.zone.MagicStack;
import forge.util.*;
import java.io.*;
import java.nio.charset.CharacterCodingException;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
import java.util.concurrent.ConcurrentLinkedQueue;
import java.util.function.Consumer;
import java.util.zip.GZIPOutputStream;

public class Duel {
  static final String R = need("res") + "/", E = need("empty") + "/";

  static String need(String k) {
    String v = System.getProperty(k);
    if (v == null || v.isEmpty())
      throw new IllegalArgumentException(
          "start this through play.py or table.py: -D" + k + " is not set");
    return v;
  }

  /** How long a seat's request waits for a question, in milliseconds. */
  static final long WAIT = 560_000;

  /**
   * A seat played by the built-in AI has nobody to talk to, so its channel gets a key that nobody
   * knows.
   */
  static String key(String k) {
    return k.equals("AI") ? UUID.randomUUID().toString() : k;
  }

  /** The format on the third line of stdin: Constructed, Brawl or Commander. */
  static GameType format(String line) {
    people(line); // It refuses whatever else is on the line.
    String[] words = line.trim().split(" ");
    return words.length > 1 ? named(words[1]) : GameType.Constructed;
  }

  static GameType named(String word) {
    return word.equals("brawl")
        ? GameType.Brawl
        : word.equals("commander") ? GameType.Commander : GameType.Constructed;
  }

  /** Whether seat 1 and seat 2 are played by people, from the third line on stdin. */
  static boolean[] people(String line) {
    String[] words = line.trim().split(" ");
    boolean[] r = new boolean[2];
    int first = words.length > 1 && named(words[1]) != GameType.Constructed ? 2 : 1;
    for (int i = first; i < words.length; i++) {
      if (!words[i].equals("1") && !words[i].equals("2"))
        throw new IllegalArgumentException("a person's seat is 1 or 2, not '" + words[i] + "'");
      r[words[i].equals("1") ? 0 : 1] = true;
    }
    return r;
  }

  /** A game that must not start. The message is for the person. */
  static final class Refused extends Exception {
    Refused(String message) {
      super(message);
    }
  }

  /**
   * A deck of this format, checked. Refused, with the reason for the person, if it does not fit.
   */
  static Deck load(String f, GameType type) throws Exception {
    String file = new File(f).getName(), no = file + " does not fit " + type.name() + ": ";
    DeckCheck.Read read = DeckCheck.read(text(f, file), type);
    if (!read.problems().isEmpty()) throw new Refused(no + said(read.problems().get(0)));
    Deck d = read.deck(file.replace(".txt", ""));
    String why = DeckCheck.rules(d, type);
    if (why != null) throw new Refused(no + why);
    return d;
  }

  private static String said(DeckCheck.Problem p) {
    return (p.text().startsWith("is not understood") ? "line " + p.line() + " " : "") + p.text();
  }

  /** The text of a deck's file. */
  private static String text(String f, String file) throws Refused {
    try {
      String all = Files.readString(Paths.get(f));
      // Binary files and UTF-16 can pass for UTF-8, but not without these.
      if (all.indexOf(0) >= 0) throw new Refused(file + " is not a text file in UTF-8.");
      return all;
    } catch (CharacterCodingException e) {
      throw new Refused(file + " is not a text file in UTF-8.");
    } catch (IOException e) {
      // What Java says here has the path of a folder of this computer in it.
      throw new Refused(file + " cannot be read.");
    }
  }

  /** A Constructed deck, of which only the cards are checked. */
  static Deck load(String f) throws Exception {
    String file = new File(f).getName();
    DeckCheck.Read read = DeckCheck.read(text(f, file), GameType.Constructed);
    if (!read.problems().isEmpty()) {
      DeckCheck.Problem first = read.problems().get(0);
      if (first.text().replace("\uFEFF", "").equals("is not understood: Commander"))
        throw new Refused(file + " has a commander. It needs the format brawl or commander.");
      throw new Refused(file + ": " + said(first));
    }
    // The sideboard and the companion are left out of the game.
    var main = read.entries().stream().filter(e -> e.section().equals("Deck")).toList();
    return new DeckCheck.Read(read.name(), main, List.of()).deck(file.replace(".txt", ""));
  }

  /** The seed from -Dseed, or a random one without it. */
  static long seed() {
    String s = System.getProperty("seed");
    return s == null ? System.nanoTime() : Long.parseLong(s);
  }

  /** The last word of a process that does not start a game. */
  private static void refuse(Refused why) throws IOException {
    // As bytes, so that a card's name arrives whatever the computer's own encoding is.
    System.err.write(("Refused: " + why.getMessage() + "\n").getBytes(StandardCharsets.UTF_8));
    System.err.flush();
    System.exit(1);
  }

  /** The commanders of both players as they were at the last priority, with their costs. */
  private static final Map<Player, List<SeatView.Commander>> COSTS =
      Collections.synchronizedMap(new IdentityHashMap<>());

  /** Keeps the costs, which only the game's own thread may work out. */
  static void watch(Game g) {
    g.subscribeToEvents(
        new Object() {
          @Subscribe
          void priority(GameEventPlayerPriority event) {
            for (Player p : g.getRegisteredPlayers()) COSTS.put(p, SeatView.commanders(p));
          }
        });
  }

  /** Something countered, or the modes of a spell put on the stack. Both are public (spec 105). */
  record News(boolean countered, String name, String by, boolean ability, List<String> modes) {}

  static void tell(Game g, Consumer<News> to) {
    g.subscribeToEvents(
        new Object() {
          private final Map<SpellAbilityView, News> stacked = new HashMap<>();

          // Not the events' own classes: Forge's log listens for GameEvent, and what is subscribed
          // for it later hears after the log has its line.
          @Subscribe
          void event(GameEvent event) {
            if (event instanceof GameEventSpellAbilityCast cast) {
              for (var on : g.getStack()) {
                SpellAbility sa = on.getSpellAbility();
                if (!sa.getView().equals(cast.sa())) continue;
                var host = sa.getHostCard();
                String name = host.isFaceDown() ? "" : host.getName();
                String by = sa.getActivatingPlayer().getName();
                List<String> modes = sa.isSpell() ? SeatView.modes(sa) : List.of();
                stacked.put(cast.sa(), new News(true, name, by, !sa.isSpell(), List.of()));
                if (!modes.isEmpty()) to.accept(new News(false, name, by, false, modes));
              }
            } else if (event instanceof GameEventSpellRemovedFromStack gone
                && gone.sa() != null
                && countering()) {
              News was = stacked.get(gone.sa());
              if (was != null) to.accept(was);
            }
          }
        });
  }

  /**
   * Whether it is CounterEffect that takes something off the stack. Forge's event does not say so,
   * its log names no card, and it says nothing of an ability.
   */
  private static boolean countering() {
    String stack = MagicStack.class.getName();
    return StackWalker.getInstance()
        .walk(
            frames ->
                frames
                    .dropWhile(f -> !f.getClassName().equals(stack))
                    .dropWhile(f -> f.getClassName().equals(stack))
                    .findFirst()
                    .filter(f -> f.getClassName().equals(CounterEffect.class.getName()))
                    .isPresent());
  }

  /** What the pictures have still to tell, for each game. */
  private static final Map<Game, Queue<News>> NEWS =
      Collections.synchronizedMap(new WeakHashMap<>());

  static void gather(Game g) {
    Queue<News> news = new ConcurrentLinkedQueue<>();
    NEWS.put(g, news);
    tell(g, news::add);
  }

  /** Loads Forge's card data. For main and for DeckCheck. */
  static void cards() {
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
  }

  public static void main(String[] a) throws Exception {
    cards();
    AiProfileUtil.loadAllProfiles(R + "ai/");
    long seed = seed();
    MyRandom.setRandom(new Random(seed));
    // stdin: nameA keyA deckfileA / nameB keyB deckfileB / adminkey, then the numbers of the seats
    // that people play ; nothing secret on the command line
    Scanner in = new Scanner(System.in);
    String[] A = in.nextLine().split(" ", 3), B = in.nextLine().split(" ", 3);
    String third = in.nextLine(), dir = need("dir");
    GameType type = format(third);
    boolean[] person = people(third);
    String admin = third.trim().split(" ")[0];
    ClaudeController.Seat s1 = new ClaudeController.Seat(A[0], key(A[1]), person[0]),
        s2 = new ClaudeController.Seat(B[0], key(B[1]), person[1]);
    GameRules rules = rules(type);
    rules.setGamesPerMatch(1);
    boolean ai1 = A[1].equals("AI"), ai2 = B[1].equals("AI");
    boolean commanders = type != GameType.Constructed;
    RegisteredPlayer p1 = null, p2 = null;
    try {
      if (commanders && (!ai1 && !person[0] || !ai2 && !person[1]))
        throw new Refused("Only Forge's AI and people can play " + type.name() + " for now.");
      p1 = player(A[2], type);
      p2 = player(B[2], type);
    } catch (Refused e) {
      refuse(e);
    }
    LobbyPlayerAi l1 = ai1 ? new LobbyPlayerAi(A[0], null) : new ClaudeController.Lobby(s1),
        l2 = ai2 ? new LobbyPlayerAi(B[0], null) : new ClaudeController.Lobby(s2);
    l1.setAiProfile("Hardest");
    l2.setAiProfile("Hardest");
    p1.setPlayer(l1);
    p2.setPlayer(l2);
    Match m = new Match(rules, List.of(p1, p2), "Duel");
    Game g = m.createGame();
    g.setNoGUIUser();
    if (commanders) watch(g);
    gather(g);
    if (ai1 || ai2) {
      g.AI_FLAT_MONTE_CARLO = true;
      g.AI_FLAT_MONTE_CARLO_MAX = true;
    }
    long t0 = System.currentTimeMillis();
    java.net.ServerSocket ss =
        new java.net.ServerSocket(
            Integer.getInteger("port", 7788), 50, java.net.InetAddress.getLoopbackAddress());
    Thread srv =
        new Thread(
            () -> {
              while (true)
                try {
                  java.net.Socket k = ss.accept();
                  Thread h =
                      new Thread(
                          () -> {
                            try (k) {
                              BufferedReader r =
                                  new BufferedReader(
                                      new InputStreamReader(k.getInputStream(), "UTF-8"));
                              String key = r.readLine();
                              List<String> c = new ArrayList<>();
                              for (String x; (x = r.readLine()) != null && !x.equals("\u0004"); )
                                if (!x.isBlank()) c.add(x);
                              String rep;
                              ClaudeController.Seat seat =
                                  key.equals(s1.key) ? s1 : key.equals(s2.key) ? s2 : null;
                              if (seat != null)
                                rep =
                                    !c.isEmpty() && c.get(0).equals("json")
                                        ? seat.requestView(c.subList(1, c.size()), WAIT)
                                        : seat.request(c, WAIT);
                              else if (key.equals(admin))
                                rep =
                                    c.contains("spectate")
                                        ? picture(g)
                                        : c.contains("full")
                                            ? log(g)
                                                + "\n=====SEAT1\n"
                                                + s1.all
                                                + "\n=====SEAT2\n"
                                                + s2.all
                                            : "turn "
                                                + g.getPhaseHandler().getTurn()
                                                + " "
                                                + g.getPhaseHandler().getPhase()
                                                + " elapsed "
                                                + (System.currentTimeMillis() - t0) / 1000
                                                + "s | "
                                                + st(s1)
                                                + " | "
                                                + st(s2);
                              else rep = "bad key\n";
                              k.getOutputStream().write(rep.getBytes("UTF-8"));
                              k.getOutputStream().flush();
                            } catch (Exception e) {
                              System.err.println("conn " + e);
                            }
                          });
                  h.setDaemon(true);
                  h.start();
                } catch (Exception e) {
                  System.err.println(e);
                }
            });
    srv.setDaemon(true);
    srv.start();
    System.out.println("ready");
    String res;
    try {
      m.startGame(g);
      res =
          "GAME OVER. Winner: "
              + (g.getOutcome().isDraw()
                  ? "draw"
                  : g.getOutcome().getWinningLobbyPlayer().getName())
              + " on turn "
              + g.getPhaseHandler().getTurn();
    } catch (Throwable e) {
      e.printStackTrace();
      res = "GAME CRASHED: " + e;
    }
    StringBuilder f = new StringBuilder(res);
    for (Player q : g.getRegisteredPlayers())
      f.append(" | ").append(q).append(" life ").append(q.getLife());
    s1.finish(f.toString());
    s2.finish(f.toString());
    StringBuilder x =
        new StringBuilder(
            "seed "
                + seed
                + "\n"
                + f
                + "\nseconds "
                + (System.currentTimeMillis() - t0) / 1000
                + "\n"
                + st(s1)
                + "\n"
                + st(s2)
                + "\n");
    for (Player q : g.getRegisteredPlayers())
      x.append("HAND ")
          .append(q)
          .append(" ")
          .append(q.getCardsIn(forge.game.zone.ZoneType.Hand))
          .append("\n");
    // Before result.txt: whoever waits for that may stop this program a second later.
    writeViews(Paths.get(dir, "seat1.jsonl.gz"), ai1, s1.views);
    writeViews(Paths.get(dir, "seat2.jsonl.gz"), ai2, s2.views);
    Files.writeString(Paths.get(dir, "result.txt"), x.toString());
    Files.writeString(Paths.get(dir, "gamelog.txt"), log(g));
    Files.writeString(Paths.get(dir, "seat1.txt"), s1.all.toString());
    Files.writeString(Paths.get(dir, "seat2.txt"), s2.all.toString());
    System.out.println(f);
    if (!Boolean.getBoolean("fuzz")) Thread.sleep(Long.getLong("linger", 1200) * 1000);
    System.exit(0);
  }

  private static RegisteredPlayer player(String file, GameType type) throws Exception {
    if (type == GameType.Constructed) return new RegisteredPlayer(load(file));
    // Two players. Forge sets the life and the commanders.
    return RegisteredPlayer.forVariants(2, Set.of(type), load(file, type), null, false, null, null);
  }

  static GameRules rules(GameType type) {
    GameRules rules = new GameRules(type);
    if (type != GameType.Constructed) rules.addAppliedVariant(type);
    return rules;
  }

  /** One view on each line, packed. A seat of Forge's AI gets no file. */
  static void writeViews(Path file, boolean ai, List<String> views) {
    if (ai) return;
    try (Writer w =
        new OutputStreamWriter(
            new GZIPOutputStream(Files.newOutputStream(file)), StandardCharsets.UTF_8)) {
      for (String v : views) w.write(v + "\n");
    } catch (IOException e) {
      // The rest of the game's files matter more.
      System.err.println("views " + e);
    }
  }

  static String q(String x) {
    StringBuilder b = new StringBuilder("\"");
    for (char ch : (x == null ? "" : x).toCharArray()) {
      if (ch == '"' || ch == '\\') b.append('\\').append(ch);
      else if (ch == '\n') b.append("\\n");
      else if (ch < 32) b.append(' ');
      else b.append(ch);
    }
    return b.append('"').toString();
  }

  static String js(forge.game.card.Card c, forge.game.combat.Combat cb, Map<String, String> info) {
    String n = c.getName();
    SeatView.Now now = SeatView.now(c, null);
    if (!info.containsKey(n)) {
      var db = forge.StaticData.instance().getCommonCards();
      // A copy and a prepared spell say in `now` what they are, and leave the name its printed
      // card.
      boolean made = c.isToken() && now == null;
      forge.card.ICardFace f = made ? null : db.getFaceByName(n);
      // Off the battlefield a card is told as it is printed (spec 085). The text is for every card
      // of the name, so what an effect changes on a hidden one would tell that it is there.
      boolean printed = !made && !c.isInPlay();
      // A card with two names has no face of its own, so its rules say what is printed.
      var two = printed && f == null && !n.isEmpty() ? db.getCard(n) : null;
      var rules = two == null ? null : two.getRules();
      Object cost = f != null ? f.getManaCost() : rules != null ? rules.getManaCost() : "";
      Object type, text, col;
      if (f != null && (printed || now != null)) {
        type = f.getType();
        text = f.getOracleText();
        col = f.getColor();
      } else if (printed) {
        type = rules == null ? "" : rules.getType();
        text = rules == null ? "" : rules.getOracleText();
        col = rules == null ? "" : rules.getColor();
      } else {
        type = c.getType();
        text = f == null ? c.getOracleText() : f.getOracleText();
        col = c.getColor();
      }
      info.put(
          n,
          "{\"cost\":"
              + q(String.valueOf(cost).replace("no cost", ""))
              + ",\"type\":"
              + q(String.valueOf(type))
              + ",\"text\":"
              + q(String.valueOf(text))
              + ",\"col\":"
              + q(String.valueOf(col))
              + "}");
    }
    StringBuilder b = new StringBuilder("{\"i\":" + SeatView.number(c) + ",\"n\":" + q(n));
    if (now != null)
      b.append(",\"now\":{\"as\":" + q(now.as()) + ",\"type\":" + q(now.type()))
          .append(",\"text\":" + q(now.text()) + "}");
    if (c.isInPlay()) {
      if (c.isCreature())
        b.append(",\"pt\":\"")
            .append(c.getNetPower())
            .append('/')
            .append(c.getNetToughness())
            .append('"');
      if (c.isLand()) b.append(",\"l\":1");
      SeatView.Mana mana = SeatView.mana(c);
      if (!mana.makes().isEmpty()) b.append(",\"m\":").append(q(mana.makes()));
      if (!mana.couldMake().isEmpty()) b.append(",\"mo\":").append(q(mana.couldMake()));
      if (c.isToken()) b.append(",\"k\":1");
      forge.game.card.Card on = c.getAttachedTo();
      if (on != null && on.isInPlay()) b.append(",\"on\":").append(SeatView.number(on));
      if (c.isTapped()) b.append(",\"t\":1");
      if (c.isCreature() && c.isSick()) b.append(",\"s\":1");
      if (c.isPlaneswalker()) b.append(",\"lo\":").append(c.getCurrentLoyalty());
      if (c.getDamage() > 0) b.append(",\"d\":").append(c.getDamage());
      List<String> chosen = SeatView.chosen(c);
      if (!chosen.get(0).isEmpty()) b.append(",\"ct\":").append(q(chosen.get(0)));
      if (!chosen.get(1).isEmpty()) b.append(",\"cn\":").append(q(chosen.get(1)));
      if (!chosen.get(2).isEmpty()) b.append(",\"cc\":").append(q(chosen.get(2)));
      StringBuilder k = new StringBuilder();
      c.getCounters()
          .forEach(
              e -> {
                String x = String.valueOf(e);
                if (!x.contains("LOYALTY")) k.append(k.length() > 0 ? ", " : "").append(x);
              });
      if (k.length() > 0) b.append(",\"c\":").append(q(k.toString()));
      if (cb != null && cb.isAttacking(c))
        b.append(",\"a\":").append(q(String.valueOf(cb.getDefenderByAttacker(c))));
      if (cb != null && cb.isBlocking(c)) {
        StringBuilder z = new StringBuilder();
        for (forge.game.card.Card x : cb.getAttackersBlockedBy(c))
          z.append(z.length() > 0 ? "," : "").append(SeatView.number(x));
        b.append(",\"b\":[" + z + "]");
      }
    }
    return b.append('}').toString();
  }

  static String zone(
      Player p, forge.game.zone.ZoneType z, forge.game.combat.Combat cb, Map<String, String> info) {
    StringBuilder b = new StringBuilder("[");
    for (forge.game.card.Card c : new ArrayList<>(p.getCardsIn(z)))
      b.append(b.length() > 1 ? "," : "").append(js(c, cb, info));
    return b.append(']').toString();
  }

  /** The picture that is asked for, with what was countered or chosen since the one before. */
  static String picture(Game g) {
    Queue<News> news = NEWS.get(g);
    // While a cost is asked the board is an old one, so what is new waits.
    boolean held =
        g.getPlayers().stream()
            .anyMatch(p -> p.getController() instanceof ClaudeController c && c.held != null);
    // Counted first, so that the log of the picture has all that led to them.
    int n = news == null || held ? 0 : news.size();
    String picture = spectate(g);
    if (n == 0 || picture.equals("{}")) return picture;
    StringJoiner countered = new StringJoiner(",", ",\"countered\":[", "]").setEmptyValue("");
    StringJoiner chose = new StringJoiner(",", ",\"chose\":[", "]").setEmptyValue("");
    for (; n > 0; n--) {
      News x = news.remove();
      String who = "{\"n\":" + q(x.name()) + ",\"by\":" + q(x.by());
      if (x.countered()) countered.add(who + (x.ability() ? ",\"ability\":true}" : "}"));
      else {
        StringJoiner modes = new StringJoiner(",", ",\"mo\":[", "]}");
        x.modes().forEach(m -> modes.add(q(m)));
        chose.add(who + modes);
      }
    }
    return picture.substring(0, picture.length() - 1) + countered + chose + "}";
  }

  /**
   * The whole table as JSON, for the viewer. Reads a live game from another thread, so a torn read
   * is simply retried.
   */
  static String spectate(Game g) {
    // While a cost of a spell is asked, the board is shown as before the card left its place.
    for (Player p : g.getPlayers())
      if (p.getController() instanceof ClaudeController c) {
        // Read once: the game's thread may let go of it meanwhile.
        ClaudeController.Held held = c.held;
        if (held != null) return held.picture();
      }
    for (int t = 0; t < 6; t++)
      try {
        Map<String, String> info = new TreeMap<>();
        var ph = g.getPhaseHandler();
        var cb = g.getCombat();
        StringBuilder b =
            new StringBuilder(
                "{\"turn\":"
                    + ph.getTurn()
                    + ",\"phase\":"
                    + q(String.valueOf(ph.getPhase()))
                    + ",\"active\":"
                    + q(ph.getPlayerTurn() == null ? "" : ph.getPlayerTurn().getName())
                    + ",\"players\":[");
        // A name on a battlefield is told as that card is now, also when a hand comes first.
        for (Player p : g.getRegisteredPlayers())
          zone(p, forge.game.zone.ZoneType.Battlefield, cb, info);
        for (Player p : g.getRegisteredPlayers())
          b.append(b.charAt(b.length() - 1) == '[' ? "" : ",")
              .append(
                  "{\"name\":"
                      + q(p.getName())
                      + ",\"life\":"
                      + p.getLife()
                      + ",\"lib\":"
                      + p.getCardsIn(forge.game.zone.ZoneType.Library).size()
                      + ",\"hand\":"
                      + zone(p, forge.game.zone.ZoneType.Hand, null, info)
                      + ",\"gy\":"
                      + zone(p, forge.game.zone.ZoneType.Graveyard, null, info)
                      + ",\"ex\":"
                      + zone(p, forge.game.zone.ZoneType.Exile, null, info)
                      + ",\"bf\":"
                      + zone(p, forge.game.zone.ZoneType.Battlefield, cb, info)
                      + commanders(g, p, info)
                      + "}");
        b.append("],\"stack\":[");
        boolean f = true;
        for (var si : g.getStack()) {
          var modes = new StringJoiner(",", ",\"mo\":[", "]").setEmptyValue("");
          SeatView.modes(si.getSpellAbility()).forEach(m -> modes.add(q(m)));
          b.append(f ? "" : ",")
              .append(
                  "{\"n\":"
                      + q(si.getSpellAbility().getHostCard().getName())
                      + ",\"by\":"
                      + q(String.valueOf(si.getActivatingPlayer()))
                      + ",\"d\":"
                      + q(si.getStackDescription())
                      + ",\"kd\":"
                      + q(SeatView.kind(si.getSpellAbility()))
                      + modes
                      + "}");
          f = false;
        }
        List<GameLogEntry> l = new ArrayList<>(g.getGameLog().getLogEntries(null));
        b.append("],\"nlog\":" + l.size() + ",\"log\":[");
        f = true;
        for (int i = Math.min(39, l.size() - 1); i >= 0; i--) {
          b.append(f ? "" : ",").append(q(String.valueOf(l.get(i))));
          f = false;
        }
        b.append("],\"cards\":{");
        f = true;
        for (var e : info.entrySet()) {
          b.append(f ? "" : ",").append(q(e.getKey()) + ":" + e.getValue());
          f = false;
        }
        return b.append("}}").toString();
      } catch (RuntimeException e) {
        try {
          Thread.sleep(15);
        } catch (InterruptedException x) {
        }
      }
    return "{}";
  }

  /** A player's three more keys in the formats with a commander, and nothing in Constructed. */
  private static String commanders(Game g, Player p, Map<String, String> info) {
    if (!SeatView.commanderGame(g)) return "";
    StringJoiner cz = new StringJoiner(",", ",\"cz\":[", "]");
    for (forge.game.card.Card c : SeatView.command(p)) cz.add(js(c, null, info));
    // This is not the game's thread, so the costs are those that were kept.
    List<SeatView.Commander> kept = COSTS.getOrDefault(p, List.of());
    StringJoiner cmd = new StringJoiner(",", ",\"cmd\":[", "]");
    for (SeatView.Commander now :
        SeatView.commanders(
            p,
            c ->
                kept.stream()
                    .filter(k -> k.name().equals(SeatView.commanderName(c)))
                    .map(SeatView.Commander::cost)
                    .findFirst()
                    .orElse("")))
      cmd.add(
          "{\"n\":"
              + q(now.name())
              + ",\"cast\":"
              + now.cast()
              + ",\"cost\":"
              + q(now.cost())
              + "}");
    StringJoiner cd = new StringJoiner(",", ",\"cd\":[", "]");
    for (SeatView.Struck s : SeatView.commanderDamage(p))
      cd.add("{\"by\":" + q(s.by()) + ",\"n\":" + q(s.name()) + ",\"d\":" + s.damage() + "}");
    return cz.toString() + cmd + cd;
  }

  static String st(ClaudeController.Seat s) {
    return s.name
        + " prompts "
        + s.prompts
        + " rejected "
        + s.rejected
        + " calls "
        + s.calls
        + " think "
        + s.think / 1000
        + "s "
        + (s.waiting ? "DECIDING" : "waiting");
  }

  static String log(Game g) {
    List<GameLogEntry> l = new ArrayList<>(g.getGameLog().getLogEntries(null));
    Collections.reverse(l);
    StringBuilder b = new StringBuilder();
    for (GameLogEntry x : l) b.append(x).append("\n");
    return b.toString();
  }
}
