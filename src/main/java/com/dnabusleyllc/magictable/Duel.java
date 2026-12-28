// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import forge.*;
import forge.ai.*;
import forge.card.*;
import forge.deck.*;
import forge.game.*;
import forge.game.card.*;
import forge.game.player.*;
import forge.util.*;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;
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

  /** Whether seat 1 and seat 2 are played by people, from the third line on stdin. */
  static boolean[] people(String line) {
    String[] words = line.trim().split(" ");
    boolean[] r = new boolean[2];
    for (int i = 1; i < words.length; i++) {
      if (!words[i].equals("1") && !words[i].equals("2"))
        throw new IllegalArgumentException("a person's seat is 1 or 2, not '" + words[i] + "'");
      r[words[i].equals("1") ? 0 : 1] = true;
    }
    return r;
  }

  static Deck load(String f) throws Exception {
    Deck d = new Deck(new File(f).getName().replace(".txt", ""));
    int n = 0;
    for (String l : Files.readAllLines(Paths.get(f))) {
      l = l.trim();
      if (l.isEmpty()) continue;
      int k = l.indexOf(' ');
      int c = Integer.parseInt(l.substring(0, k));
      d.getMain().add(l.substring(k + 1), c);
      n += c;
    }
    if (d.getMain().countAll() != n)
      throw new RuntimeException(f + ": loaded " + d.getMain().countAll() + " of " + n);
    return d;
  }

  /** The seed from -Dseed, or a random one without it. */
  static long seed() {
    String s = System.getProperty("seed");
    return s == null ? System.nanoTime() : Long.parseLong(s);
  }

  public static void main(String[] a) throws Exception {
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
    AiProfileUtil.loadAllProfiles(R + "ai/");
    long seed = seed();
    MyRandom.setRandom(new Random(seed));
    // stdin: nameA keyA deckfileA / nameB keyB deckfileB / adminkey, then the numbers of the seats
    // that people play ; nothing secret on the command line
    Scanner in = new Scanner(System.in);
    String[] A = in.nextLine().split(" ", 3), B = in.nextLine().split(" ", 3);
    String third = in.nextLine(), dir = need("dir");
    boolean[] person = people(third);
    String admin = third.trim().split(" ")[0];
    ClaudeController.Seat s1 = new ClaudeController.Seat(A[0], key(A[1]), person[0]),
        s2 = new ClaudeController.Seat(B[0], key(B[1]), person[1]);
    GameRules rules = new GameRules(GameType.Constructed);
    rules.setGamesPerMatch(1);
    RegisteredPlayer p1 = new RegisteredPlayer(load(A[2])), p2 = new RegisteredPlayer(load(B[2]));
    boolean ai1 = A[1].equals("AI"), ai2 = B[1].equals("AI");
    LobbyPlayerAi l1 = ai1 ? new LobbyPlayerAi(A[0], null) : new ClaudeController.Lobby(s1),
        l2 = ai2 ? new LobbyPlayerAi(B[0], null) : new ClaudeController.Lobby(s2);
    l1.setAiProfile("Hardest");
    l2.setAiProfile("Hardest");
    p1.setPlayer(l1);
    p2.setPlayer(l2);
    Match m = new Match(rules, List.of(p1, p2), "Duel");
    Game g = m.createGame();
    g.setNoGUIUser();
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
                                        ? spectate(g)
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
    if (!info.containsKey(n)) {
      forge.card.ICardFace f =
          c.isToken() ? null : forge.StaticData.instance().getCommonCards().getFaceByName(n);
      info.put(
          n,
          "{\"cost\":"
              + q(f == null ? "" : String.valueOf(f.getManaCost()).replace("no cost", ""))
              + ",\"type\":"
              + q(String.valueOf(c.getType()))
              + ",\"text\":"
              + q(f == null ? c.getOracleText() : f.getOracleText())
              + ",\"col\":"
              + q(c.getColor().toString())
              + "}");
    }
    StringBuilder b = new StringBuilder("{\"i\":" + c.getId() + ",\"n\":" + q(n));
    if (c.isInPlay()) {
      if (c.isCreature())
        b.append(",\"pt\":\"")
            .append(c.getNetPower())
            .append('/')
            .append(c.getNetToughness())
            .append('"');
      if (c.isLand()) b.append(",\"l\":1");
      if (c.isToken()) b.append(",\"k\":1");
      if (c.isTapped()) b.append(",\"t\":1");
      if (c.isCreature() && c.isSick()) b.append(",\"s\":1");
      if (c.isPlaneswalker()) b.append(",\"lo\":").append(c.getCurrentLoyalty());
      if (c.getDamage() > 0) b.append(",\"d\":").append(c.getDamage());
      if (c.hasChosenType()) b.append(",\"ct\":").append(q(c.getChosenType()));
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
          z.append(z.length() > 0 ? "," : "").append(x.getId());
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

  /**
   * The whole table as JSON, for the viewer. Reads a live game from another thread, so a torn read
   * is simply retried.
   */
  static String spectate(Game g) {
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
                      + "}");
        b.append("],\"stack\":[");
        boolean f = true;
        for (var si : g.getStack()) {
          b.append(f ? "" : ",")
              .append(
                  "{\"n\":"
                      + q(si.getSpellAbility().getHostCard().getName())
                      + ",\"by\":"
                      + q(String.valueOf(si.getActivatingPlayer()))
                      + ",\"d\":"
                      + q(si.getStackDescription())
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
