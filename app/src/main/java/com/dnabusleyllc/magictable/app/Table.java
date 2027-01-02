// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import com.dnabusleyllc.magictable.OpenLog;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.SecureRandom;
import java.time.Duration;
import java.time.LocalDateTime;
import java.time.format.DateTimeFormatter;
import java.util.Arrays;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import java.util.zip.GZIPOutputStream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** One game, from its process to the files it leaves. It does not import Spring. */
final class Table {
  /**
   * `pilot` is "ai", "me" for a person, "friend" for the person with the link, or "local:" and a
   * name. Anything else is an IllegalArgumentException, for now.
   */
  record Player(String name, String pilot, String deck) {
    Player {
      if (!"ai".equals(pilot) && !"me".equals(pilot) && !"friend".equals(pilot) && !local(pilot)) {
        throw new IllegalArgumentException("There is no pilot \"" + pilot + "\" yet.");
      }
    }

    static boolean local(String pilot) {
      return pilot != null && pilot.startsWith("local:") && pilot.length() > "local:".length();
    }
  }

  static final String NO_SEAT = "You have no seat in a game that is on.";
  static final String NO_COACH = "A coach is only for a game against Forge's AI or a model.";
  static final String NO_FORMAT = "There is no coach in this format yet.";

  /** A seat that a person plays, and what the page is told of it. */
  private static final class Sitter {
    Person person;
    String key;
    // The question that came and has no picture yet.
    final AtomicReference<Person.Question> asked = new AtomicReference<>();
    // The question that the page is told. Read and written under the lock of the table.
    int decision;
    ObjectNode view;
    // The card names of that question, or null.
    JsonNode names;
    int pictures;
    // What the table has taken. Written under the lock of the table.
    boolean fullControl;
    final ArrayNode revealed = Games.JSON.createArrayNode();
    int revealedUpTo;
    // What is kept for the seat besides. Its own page is told all of it.
    final ObjectNode told = Games.JSON.createObjectNode();
  }

  /** What one viewer may see while a person plays. */
  private static final class Sight {
    final ArrayNode frames = Games.JSON.createArrayNode();
    final ObjectNode cards = Games.JSON.createObjectNode();
  }

  // What Table.seen copies, beside the hands, the exiled cards, the log and the players.
  private static final Set<String> PICTURE =
      Set.of("turn", "phase", "active", "nlog", "at", "stack");
  private static final Set<String> PLAYER = Set.of("name", "life", "lib", "cmd", "cd");
  private static final Set<String> ZONES = Set.of("hand", "gy", "ex", "bf", "cz");
  private static final Set<String> CARD =
      Set.of("i", "n", "pt", "l", "k", "t", "s", "lo", "d", "c", "a", "b", "on", "now");
  // And what was chosen for a card on the battlefield, which Duel takes from Forge's public view,
  // and the mana of a land there, which is public too.
  private static final Set<String> PERMANENT =
      Stream.concat(CARD.stream(), Stream.of("ct", "cn", "cc", "m", "mo"))
          .collect(Collectors.toUnmodifiableSet());
  private static final Set<String> NOW = Set.of("as", "type", "text");
  // What was countered, and which modes were chosen (spec 105).
  private static final Set<String> NEWS = Set.of("n", "by", "ability", "mo");
  // Forge's line of something that counters, which OpenLog does not open. The page puts a countered
  // ability there, so it gets this in its place, which says no more than `countered` does.
  private static final Pattern COUNTERS =
      Pattern.compile("(?s)Resolve Stack: .*( - Counter [^\\n]*ability|\\bcounter (it|that)\\b).*");
  private static final String COUNTERED = "Resolve Stack: An ability is countered.";
  // The sentence of spec 105 after the question whether to pay.
  private static final Pattern WARD =
      Pattern.compile("^(Pay .*: \\?) If not, your .* is countered\\.$");

  // viewer.NAMES.
  private static final Map<String, String> NAMES =
      Map.of(
          "control", "Dimir Control",
          "control_lantern", "Dimir Control with Lanterns",
          "dimir", "Dimir Deceit",
          "red", "Mono-Red",
          "azorius", "Azorius Control",
          "reanimator", "4-Color Reanimator",
          "auras", "Mono-White Auras");
  // As in play.py, where \w knows every alphabet and only \n ends a line.
  private static final Pattern WON = Pattern.compile("(?U)Winner: (\\w+) on turn (\\d+)");
  private static final Pattern GAME_OVER =
      Pattern.compile("(?Ud)GAME OVER\\. Winner: (\\w+) on turn (\\d+)(.*)");
  private static final List<String> FORMATS = List.of("brawl", "commander");
  private static final List<String> WATCHED =
      List.of("turn", "phase", "active", "players", "stack");

  private final Path folder;
  private final Path runtime;
  private final int number;
  private final String format;
  private final Player ada;
  private final Player ben;
  // The seat of the friend, or "".
  private final String friend;
  private final Duration limit;
  private final CountDownLatch stopped = new CountDownLatch(1);
  private volatile Socket asking;
  private volatile Process process;
  private volatile int port;
  // Ends the wait between two pictures: a question has come, or a stop.
  private final Semaphore wake = new Semaphore(0);
  private final Map<String, Sitter> sitters = new LinkedHashMap<>();

  // What the page sees. Written by play(), under the lock that shown() takes.
  private final ArrayNode frames = Games.JSON.createArrayNode();
  private final ObjectNode cards = Games.JSON.createObjectNode();
  private final ObjectNode meta = Games.JSON.createObjectNode();
  private volatile String id;
  private boolean done;
  private String record = "";
  private String over = "";
  private long began;
  // For each person, and "" for nobody in particular. Empty without a person.
  private final Map<String, Sight> sights = new HashMap<>();
  private String conceded;
  // Set when nothing more can change the result.
  private boolean ending;
  // What the models of this game need, from with().
  private Pilots pilots;
  private Map<String, Pilots.Model> models = Map.of();
  private int votes;
  private boolean help;
  // The reasons of the models. Under the lock of the table, and closed once they are saved.
  private final ArrayNode feed = Games.JSON.createArrayNode();
  private boolean saved;
  // Null if this game may have none. The rest is used under the lock of the table.
  private Coach coach;
  private String firstCoach = "";
  private String coaching = ""; // the name of its model
  private final ArrayNode changes = Games.JSON.createArrayNode();
  private final ArrayNode coached = Games.JSON.createArrayNode();
  // The field `coach` of the replay, once the game is over.
  private ObjectNode coachSaved;

  /** The names of the decks in folder/decks, sorted. */
  static List<String> decks(Path folder) {
    return decks(folder, "");
  }

  /** The names of the decks for this format, sorted. "" is Constructed. */
  static List<String> decks(Path folder, String format) {
    return Decks.ids(folder, format);
  }

  /** A deck's display name, as viewer.title has it. */
  static String title(String deck) {
    // A player's own deck is called as its file.
    if (Decks.own(deck)) {
      return deck.substring(deck.lastIndexOf('/') + 1);
    }
    return NAMES.getOrDefault(deck, deck.replace('_', ' '));
  }

  /**
   * Checks the decks and calls Engine.ready. IllegalStateException, with the text for the person.
   * It makes no file and starts nothing. `limit` null means that there is no time limit.
   */
  Table(Path folder, int number, Player ada, Player ben, Duration limit) {
    this(folder, number, "", ada, ben, limit);
  }

  Table(Path folder, int number, String format, Player ada, Player ben, Duration limit) {
    if (!format.isEmpty() && !FORMATS.contains(format)) {
      throw new IllegalStateException(
          "There is no format \"" + format + "\". There are: " + String.join(", ", FORMATS) + ".");
    }
    List<String> decks = decks(folder, format);
    if (!decks.contains(ada.deck()) || !decks.contains(ben.deck())) {
      throw new IllegalStateException(
          "Pick a deck for both players, with --deck-a=NAME and --deck-b=NAME. There are: "
              + String.join(", ", decks)
              + ".");
    }
    this.folder = folder.toAbsolutePath();
    this.runtime = Engine.ready(this.folder);
    this.number = number;
    this.format = format;
    this.ada = ada;
    this.ben = ben;
    this.limit = limit;
    this.friend =
        ada.pilot().equals("friend") ? ada.name() : ben.pilot().equals("friend") ? ben.name() : "";
    for (Player player : List.of(ada, ben)) {
      if (player.pilot().equals("me") || player.name().equals(friend)) {
        sitters.put(player.name(), new Sitter());
      }
    }
    if (!sitters.isEmpty()) {
      sights.put("", new Sight());
      sitters.keySet().forEach(name -> sights.put(name, new Sight()));
    }
  }

  /**
   * What the models of this game need. Called before play(). `models` has the key "local:NAME" for
   * each. Returns this.
   */
  Table with(Pilots pilots, Map<String, Pilots.Model> models, int votes, boolean help) {
    this.pilots = pilots;
    this.models = Map.copyOf(models);
    this.votes = votes;
    this.help = help;
    if (mayCoach()) {
      coach = new Coach(pilots, Duration.ofSeconds(60));
    }
    return this;
  }

  private boolean mayCoach() {
    return format.isEmpty() && Coach.allowed(ada, ben);
  }

  /**
   * The coach that this person starts with. Called before play(). IllegalStateException with
   * NO_COACH if there may be none. Returns this.
   */
  Table coach(String model) {
    if (!mayCoach()) {
      throw new IllegalStateException(NO_COACH);
    }
    firstCoach = model;
    return this;
  }

  /** Why this model cannot coach, or "". `models` is what models() of `pilots` gave just now. */
  static String unoffered(Pilots pilots, List<String> models, String model) {
    if (Player.local(model) && models.contains(model.substring("local:".length()))) {
      return "";
    }
    String missing = pilots.missing();
    return missing.isEmpty()
        ? "That coach is not available. Check that its model server is running."
        : missing;
  }

  /** The answer to POST /coach. */
  String coach(String as, String game, String model) {
    String refused = uncoached(as, game);
    if (!refused.isEmpty()) {
      return refused;
    }
    // Asked without the lock: Python may take long.
    if (model == null || !model.isEmpty()) {
      refused = unoffered(pilots, pilots.models(), model);
    }
    synchronized (this) {
      // Asked again: the game may have ended meanwhile.
      if (refused.isEmpty()) {
        refused = uncoached(as, game);
      }
      if (refused.isEmpty()) {
        use(model);
      }
      return refused;
    }
  }

  private synchronized String uncoached(String as, String game) {
    if (!on(game)) {
      return NO_SEAT;
    }
    if (!Coach.allowed(ada, ben)) {
      return NO_COACH;
    }
    if (as == null || !sitters.containsKey(as)) {
      return NO_SEAT;
    }
    // Null without with(), and then there is no Python to ask.
    return !format.isEmpty() ? NO_FORMAT : coach == null ? NO_COACH : "";
  }

  private void use(String model) {
    String name = model.isEmpty() ? "" : model.substring("local:".length());
    if (!name.equals(coaching)) {
      changes.addObject().put("at", now()).put("pictures", frames.size()).put("model", name);
      coaching = name;
    }
    coach.use(model);
  }

  /** The part of the feed that the page may see, from `from` on. */
  static ArrayNode feed(ArrayNode all, int from, boolean person, boolean over) {
    ArrayNode seen = Games.JSON.createArrayNode();
    // A reason names cards of its hand, and their number would tell when the model was thinking.
    for (int i = person && !over ? all.size() : from; i < all.size(); i++) {
      seen.add(all.get(i));
    }
    return seen;
  }

  /** Asks play() to end the game. It does not wait. */
  void stop() {
    stopped.countDown();
    wake.release();
    if (coach != null) {
      coach.close();
    }
    Socket socket = asking;
    if (socket != null) {
      try {
        socket.close(); // A picture on its way is not waited for.
      } catch (IOException e) {
        // Closed.
      }
    }
  }

  /** For an app that cannot wait for play() any longer. Guard cannot end a suspended process. */
  void kill() throws InterruptedException {
    Process game = process;
    if (game != null) {
      game.destroyForcibly().waitFor(1, TimeUnit.SECONDS);
    }
  }

  private boolean stopping() {
    return stopped.getCount() == 0;
  }

  /**
   * Plays the game to its end. Returns what is in summary.json, or null if it was stopped before
   * the table was ready. IOException, with the text for the person, if the table does not start.
   */
  ObjectNode play() throws IOException, InterruptedException {
    // Ada's first, as their problems are told.
    List<Player> playing = Stream.of(ada, ben).filter(p -> Player.local(p.pilot())).toList();
    if (playing.stream().anyMatch(p -> pilots == null || !models.containsKey(p.pilot()))) {
      throw new IllegalStateException("A model plays, and with() was not told about it.");
    }
    if (stopping()) {
      return null;
    }
    int port;
    Path out;
    try {
      try (ServerSocket any = new ServerSocket(0, 1, ViewerApp.here())) {
        port = any.getLocalPort();
      }
      String now = DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss").format(LocalDateTime.now());
      out =
          Files.createDirectories(folder.resolve("games")).resolve(now + "-" + number + "-" + port);
      Files.createDirectory(out);
    } catch (IOException e) {
      throw new IOException("Something went wrong: " + e);
    }
    String key = key();
    String third = format.isEmpty() ? key : key + " " + format;
    if (sitters.containsKey(ada.name())) {
      third += " 1";
    }
    if (sitters.containsKey(ben.name())) {
      third += " 2";
    }
    for (var each : sitters.entrySet()) {
      Sitter sitter = each.getValue();
      sitter.key = key();
      sitter.person = new Person(each.getKey(), port, sitter.key);
    }
    Map<String, String> keys = new LinkedHashMap<>();
    playing.forEach(p -> keys.put(p.name(), key()));
    this.port = port;
    process = Engine.start(runtime, out, port, line(ada, keys) + line(ben, keys) + third + "\n");
    String reason = "";
    String result;
    String gaveUp = null;
    List<Thread> talking = new ArrayList<>();
    // null for one that could not be started.
    Map<String, Pilots.Pilot> started = new LinkedHashMap<>();
    Map<String, JsonNode> ends = new LinkedHashMap<>();
    try {
      if (!ready(process, out)) {
        return null;
      }
      begin(out.getFileName().toString());
      sitters.forEach(
          (name, sitter) -> talking.add(talk(name, out.getFileName().toString(), sitter)));
      for (Player player : playing) {
        String name = player.name();
        try {
          Pilots.Model model = models.get(player.pilot());
          started.put(
              name,
              pilots.start(model, port, keys.get(name), name, votes, help, say -> say(name, say)));
        } catch (IOException e) {
          started.put(name, null);
        }
      }
      Path written = out.resolve("result.txt");
      long from = System.nanoTime();
      while (!Files.exists(written) && process.isAlive() && !stopping()) {
        if (limit != null && System.nanoTime() - from >= limit.toNanos()) {
          reason = "time limit of " + limit.toMinutes() + " minutes";
          break;
        }
        reason = lost();
        if (!reason.isEmpty() || !troubles(started, written).isEmpty()) {
          break;
        }
        // Taken before the picture, so that the picture is of the board of the question.
        Map<Sitter, Person.Question> fresh = new LinkedHashMap<>();
        for (Sitter sitter : sitters.values()) {
          Person.Question question = sitter.asked.getAndSet(null);
          if (question != null) {
            fresh.put(sitter, question);
          }
        }
        snap(port, key, false);
        fresh.forEach(this::publish);
        wake.tryAcquire(200, TimeUnit.MILLISECONDS);
        wake.drainPermits();
      }
      boolean unfinished = !Files.exists(written);
      String loser;
      synchronized (this) {
        ending = true;
        loser = conceded;
      }
      // So that Java can finish its files. A stop does not wait for that.
      stopped.await(1, TimeUnit.SECONDS);
      // Asked again: Ctrl+C reaches the game's process too, and may end it before we are told.
      boolean cut = reason.isEmpty() && unfinished && stopping();
      if (cut) {
        reason = loser == null ? "stopped" : loser + " conceded";
        // A concession is a loss, unless the game had its result or had ended another way.
        gaveUp = loser;
      }
      started.values().stream().filter(p -> p != null).forEach(Pilots.Pilot::close);
      long last = System.nanoTime() + TimeUnit.SECONDS.toNanos(2);
      snap(port, key, true);
      for (var each : started.entrySet()) {
        if (each.getValue() != null) {
          JsonNode end = each.getValue().end(last);
          if (end != null) {
            ends.put(each.getKey(), end);
          }
        }
      }
      result = read(written);
      if (!cut) {
        String troubles = troubles(started, written);
        reason =
            reason.isEmpty() || troubles.isEmpty() ? reason + troubles : reason + "; " + troubles;
      }
    } finally {
      // Before the files are written.
      if (coach != null) {
        coach.close();
      }
      // Nothing to do after a game that ended. Otherwise this kills what is left.
      for (Pilots.Pilot pilot : started.values()) {
        if (pilot != null) {
          pilot.end(System.nanoTime());
        }
      }
      sitters.values().forEach(s -> s.person.close());
      process.destroyForcibly();
      process.waitFor();
      for (Thread thread : talking) {
        thread.join();
      }
    }
    return save(out, result, reason, gaveUp, ends);
  }

  /** Why the pilots cannot go on, or "". */
  private static String troubles(Map<String, Pilots.Pilot> started, Path result) {
    List<String> troubles = new ArrayList<>();
    for (var each : started.entrySet()) {
      String problem = each.getValue() == null ? "the pilot stopped" : each.getValue().problem();
      // When a game is over, the table may close while a pilot is still asking.
      if (problem != null
          && !problem.isEmpty()
          && !(problem.startsWith("lost the table") && Files.exists(result))) {
        troubles.add(each.getKey() + ": " + problem);
      }
    }
    return String.join("; ", troubles);
  }

  /** A reason from a model, under the name of its seat and not what the pilot says. */
  private synchronized void say(String name, JsonNode say) {
    if (saved) {
      return;
    }
    ObjectNode entry = feed.addObject().put("who", name);
    for (String field : List.of("q", "pick", "why")) {
      if (say.path(field).isString()) {
        entry.set(field, say.get(field));
      }
    }
    entry.put("at", now());
  }

  /** The seconds since the game began, to a tenth. */
  private double now() {
    return Math.round((System.nanoTime() - began) / 1e8) / 10.0;
  }

  private static String key() {
    byte[] secret = new byte[8];
    new SecureRandom().nextBytes(secret);
    return HexFormat.of().formatHex(secret);
  }

  private Thread talk(String name, String game, Sitter sitter) {
    Runnable asked =
        () -> {
          sitter.asked.set(sitter.person.open());
          wake.release();
        };
    Thread thread = new Thread(() -> sitter.person.run(asked), "seat " + name + " " + game);
    thread.setDaemon(true);
    thread.start();
    return thread;
  }

  /** Why a person's seat cannot go on, or "". */
  private String lost() {
    return sitters.values().stream()
        .map(s -> s.person.problem())
        .filter(p -> !p.isEmpty())
        .findFirst()
        .orElse("");
  }

  /** Lets the page see a question, now that there is a picture of its board. */
  private synchronized void publish(Sitter sitter, Person.Question question) {
    ObjectNode view = question.view().deepCopy();
    if (view.get("said") instanceof ArrayNode said) {
      ArrayNode told = view.putArray("said");
      for (JsonNode each : said) {
        if (!each.path("kind").asString("").equals("log") || open(each.path("text").asString(""))) {
          told.add(each);
        }
      }
      // The table may ask a question again, and what it showed is kept once.
      if (question.decision() > sitter.revealedUpTo) {
        sitter.revealedUpTo = question.decision();
        for (JsonNode each : said) {
          if (each.path("kind").asString("").equals("revealed")) {
            ObjectNode shown = sitter.revealed.addObject().put("pictures", frames.size());
            shown.put("zone", each.path("zone").asString(""));
            ArrayNode names = shown.putArray("cards");
            each.path("cards").forEach(c -> names.add(c.path("name").asString("")));
            shown.put("of", each.path("of").asInt(0));
          }
        }
      }
    }
    // A view has its seat's hand, and when it comes may say something of that hand. So it describes
    // the cards of that seat's sight, and of nobody's only if the seat is not the friend's.
    sights.forEach(
        (viewer, sight) -> {
          boolean asked = sitters.get(viewer) == sitter;
          if (asked || viewer.isEmpty() && sitter != sitters.get(friend)) {
            // What the question offers, such as cards of the library, is the asked player's alone.
            List<String> offered = new ArrayList<>();
            if (asked) {
              for (JsonNode choice : question.view().path("question").path("choices")) {
                offered.add(choice.path("card").path("name").asString(""));
              }
            }
            describe(sight, question.view().path("cards"), offered);
          }
        });
    sitter.view = view;
    sitter.names = question.names();
    sitter.pictures = frames.size();
    sitter.decision = question.decision();
    if (coach != null) {
      coach.ask(sitter.decision, forCoach(view));
    }
  }

  /** The view as the coach reads it: as it was before spec 105, whose words it does not know. */
  static ObjectNode forCoach(ObjectNode view) {
    ObjectNode some = view.deepCopy();
    if (some.get("said") instanceof ArrayNode said) {
      for (int i = said.size() - 1; i >= 0; i--) {
        String kind = said.get(i).path("kind").asString("");
        // "unblocked": the blocks of an entry that was left out whole before.
        if (kind.equals("countered")
            || kind.equals("chose")
            || said.get(i).path("zone").asString("").equals("unblocked")) {
          said.remove(i);
        }
      }
    }
    if (some.get("question") instanceof ObjectNode question && question.has("title")) {
      String title = question.get("title").asString("");
      question.put(
          "title",
          WARD.matcher(title)
              .replaceFirst("$1")
              .replaceFirst(" for a face-down card: \\?$", " for : ?"));
    }
    return some;
  }

  private String line(Player player, Map<String, String> keys) {
    Path deck = Decks.file(folder, format, player.deck());
    Sitter sitter = sitters.get(player.name());
    String key = sitter == null ? keys.getOrDefault(player.name(), "AI") : sitter.key;
    return player.name() + " " + key + " " + deck + "\n";
  }

  private static String read(Path file) {
    try {
      return new String(Files.readAllBytes(file), StandardCharsets.UTF_8);
    } catch (IOException e) {
      return "";
    }
  }

  /** false if it was told to stop first. */
  private boolean ready(Process process, Path out) throws IOException, InterruptedException {
    while (!stopping()) {
      boolean alive = process.isAlive(); // Asked first, so that its last words are read.
      if (read(out.resolve("out.txt")).contains("ready")) {
        return true;
      }
      if (!alive) {
        // Ctrl+C may have ended it just before we are told.
        if (stopped.await(500, TimeUnit.MILLISECONDS)) {
          break;
        }
        String said = read(out.resolve("err.txt"));
        String why = said.strip();
        why = why.substring(why.lastIndexOf('\n') + 1);
        if (why.startsWith("Refused: ")) {
          throw new IOException("The table did not start: " + why.substring("Refused: ".length()));
        }
        int last = Math.min(1500, said.codePointCount(0, said.length()));
        throw new IOException(
            "The table did not start:\n"
                + said.substring(said.offsetByCodePoints(said.length(), -last)));
      }
      stopped.await(100, TimeUnit.MILLISECONDS);
    }
    return false;
  }

  private synchronized void begin(String name) {
    id = name;
    began = System.nanoTime();
    List<String> decks = List.of(title(ada.deck()), title(ben.deck()));
    meta.put("label", String.join(" vs ", decks));
    if (!format.isEmpty()) {
      meta.put("format", format);
    }
    decks.forEach(meta.putArray("decks")::add);
    ArrayNode pilots = meta.putArray("pilots");
    for (Player player : List.of(ada, ben)) {
      pilots.add(
          player.pilot().equals("me")
              ? "you"
              : player.pilot().equals("friend")
                  ? "a friend"
                  : player.pilot().equals("ai") ? "Forge's AI" : models.get(player.pilot()).name());
    }
    // Whether a model has help, for the chance to win on the page (spec 072).
    ArrayNode helped = meta.putArray("help");
    for (Player player : List.of(ada, ben)) {
      if (Player.local(player.pilot())) {
        helped.add(help);
      } else {
        helped.addNull();
      }
    }
    if (!sitters.isEmpty()) {
      // The owner's page knows of the owner's seat only.
      sitters.keySet().stream()
          .filter(n -> !n.equals(friend))
          .forEach(meta.putArray("people")::add);
    }
    meta.put("result", "").put("ended", "");
    // Loaded beside the game, which does not wait for it.
    if (!firstCoach.isEmpty()) {
      use(firstCoach);
    }
  }

  /** Recorder.snap in viewer.py. A picture that fails is skipped: the next one will do. */
  private void snap(int port, String key, boolean last) {
    // The last one of a stopped game has less time, because the app waits 5 seconds in all.
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(stopping() ? 2 : 5);
    try (Socket socket = new Socket()) {
      if (!last) {
        asking = socket;
        if (stopping()) {
          return;
        }
      }
      // A stop closes the socket, which ends a connect that had begun before it.
      socket.connect(new InetSocketAddress(ViewerApp.here(), port), stopping() ? 2000 : 5000);
      socket
          .getOutputStream()
          .write((key + "\nspectate\n\u0004\n").getBytes(StandardCharsets.UTF_8));
      InputStream in = socket.getInputStream();
      var answer = new java.io.ByteArrayOutputStream();
      byte[] part = new byte[65536];
      for (int got = 0; got >= 0; got = in.read(part)) {
        answer.write(part, 0, got);
        long left = TimeUnit.NANOSECONDS.toMillis(end - System.nanoTime());
        if (left <= 0) {
          return;
        }
        socket.setSoTimeout((int) left);
      }
      keep(Games.JSON.readTree(answer.toString(StandardCharsets.UTF_8)));
    } catch (IOException | RuntimeException e) {
      // Not there, cut off or not JSON.
    } finally {
      asking = null;
    }
  }

  /** Keeps a picture if the table has changed. */
  private synchronized void keep(JsonNode read) {
    if (!(read instanceof ObjectNode picture
        && picture.has("players")
        && picture.get("cards") instanceof ObjectNode texts
        && picture.get("log") instanceof ArrayNode log
        && picture.path("nlog").isNumber())) {
      return;
    }
    picture.remove("cards");
    JsonNode old = frames.isEmpty() ? null : frames.get(frames.size() - 1);
    int added = picture.get("nlog").asInt() - (old == null ? 0 : old.get("nlog").asInt());
    ArrayNode lines = Games.JSON.createArrayNode();
    for (int i = Math.max(0, log.size() - Math.min(added, 40)); added > 0 && i < log.size(); i++) {
      String line = log.get(i).asString();
      if (!line.startsWith("Phase:") && !line.startsWith("Mana:")) {
        lines.add(line);
      }
    }
    picture.set("log", lines);
    if (old != null
        && lines.isEmpty()
        && !picture.has("countered")
        && !picture.has("chose")
        && WATCHED.stream().allMatch(k -> old.path(k).equals(picture.path(k)))) {
      return;
    }
    picture.put("at", now());
    cards.setAll(texts);
    frames.add(picture);
    sights.forEach(
        (viewer, sight) -> {
          ObjectNode seen = seen(picture, viewer);
          sight.frames.add(seen);
          if (!viewer.isEmpty()) {
            ownCards(sight, seen, viewer, texts);
          }
        });
  }

  /**
   * Gives a player the texts of the cards in their own hand and on their own side as soon as a
   * picture has them, from the referee's texts. The referee has one text for each name, from the
   * first card of it, which may be in a hidden hand. Off the battlefield that text is what is
   * printed (Duel.js). A name that is on a battlefield is told as that permanent is now, so it is
   * left to the player's question, unless it is a token's, which no hand holds.
   */
  private static void ownCards(Sight sight, ObjectNode seen, String viewer, ObjectNode texts) {
    Set<String> changeable = new HashSet<>();
    List<String> mine = new ArrayList<>();
    for (JsonNode player : seen.path("players")) {
      for (JsonNode card : player.path("bf")) {
        String name = card.path("n").asString("");
        if (card.path("k").asInt(0) == 0 || !name.endsWith(" Token")) {
          changeable.add(name);
        }
      }
      if (viewer.equals(player.path("name").asString(""))) {
        for (String zone : List.of("hand", "gy", "ex", "bf", "cz")) {
          player.path(zone).forEach(card -> mine.add(card.path("n").asString("")));
        }
      }
    }
    for (String name : mine) {
      // A text that a question has brought stays.
      if (!changeable.contains(name)
          && !sight.cards.has(name)
          && texts.get(name) instanceof ObjectNode info) {
        ObjectNode card = sight.cards.putObject(name);
        for (String field : List.of("cost", "type", "text", "col")) {
          card.put(field, info.path(field).asString(""));
        }
      }
    }
  }

  /**
   * Takes texts from a person's view, which has the printed cards, and only those of the cards that
   * this viewer sees now: the view has the person's hand too. The referee's texts would not do: one
   * of theirs may be of a card in a hidden hand.
   */
  private static void describe(Sight sight, JsonNode texts, List<String> offered) {
    for (String name :
        Stream.concat(
                sight.frames.path(sight.frames.size() - 1).findValuesAsString("n").stream(),
                offered.stream())
            .toList()) {
      JsonNode info = texts.get(name);
      if (info != null) {
        ObjectNode card = sight.cards.putObject(name);
        for (String field : List.of("cost", "type", "text")) {
          card.put(field, info.path(field).asString(""));
        }
        card.put("col", info.path("colors").asString(""));
      }
    }
  }

  /** What this viewer may see of a picture. `viewer` is a person's seat, or "" for nobody. */
  static ObjectNode seen(ObjectNode picture, String viewer) {
    ObjectNode seen = Games.JSON.createObjectNode();
    for (var field : picture.properties()) {
      String name = field.getKey();
      if (PICTURE.contains(name)) {
        seen.set(name, field.getValue());
      } else if ((name.equals("countered") || name.equals("chose"))
          && field.getValue() instanceof ArrayNode news) {
        ArrayNode all = seen.putArray(name);
        for (JsonNode each : news) {
          if (each instanceof ObjectNode one) {
            all.add(only(one, NEWS));
          }
        }
      } else if (name.equals("log") && field.getValue() instanceof ArrayNode log) {
        ArrayNode lines = seen.putArray(name);
        boolean ability =
            picture.path("countered").valueStream().anyMatch(x -> x.path("ability").asBoolean());
        for (JsonNode line : log) {
          if (line.isString() && open(line.asString())) {
            lines.add(line);
          } else if (ability && COUNTERS.matcher(line.asString("")).matches()) {
            lines.add(COUNTERED);
          }
        }
      } else if (name.equals("players") && field.getValue() instanceof ArrayNode players) {
        ArrayNode all = seen.putArray(name);
        for (JsonNode player : players) {
          if (player instanceof ObjectNode one) {
            all.add(player(one, viewer));
          }
        }
      }
    }
    return seen;
  }

  private static ObjectNode player(ObjectNode player, String viewer) {
    ObjectNode seen = Games.JSON.createObjectNode();
    boolean own = !viewer.isEmpty() && viewer.equals(player.path("name").asString(""));
    for (var field : player.properties()) {
      String name = field.getKey();
      if (PLAYER.contains(name)) {
        seen.set(name, field.getValue());
      } else if (ZONES.contains(name) && field.getValue() instanceof ArrayNode cards) {
        ArrayNode zone = seen.putArray(name);
        for (JsonNode card : cards) {
          if (name.equals("hand") && !own
              || name.equals("ex") && card.path("n").asString("").isEmpty()) {
            zone.addObject().put("i", 0).put("n", "");
          } else if (card instanceof ObjectNode one) {
            ObjectNode copy = only(one, name.equals("bf") ? PERMANENT : CARD);
            if (copy.get("now") instanceof ObjectNode now) {
              copy.set("now", only(now, NOW));
            } else {
              copy.remove("now");
            }
            zone.add(copy);
          }
        }
      }
    }
    return seen;
  }

  private static ObjectNode only(ObjectNode all, Set<String> fields) {
    ObjectNode some = Games.JSON.createObjectNode();
    all.properties().stream()
        .filter(f -> fields.contains(f.getKey()))
        .forEach(f -> some.set(f.getKey(), f.getValue()));
    return some;
  }

  /** Whether this line of Forge's log may be shown while a person plays. */
  static boolean open(String line) {
    return OpenLog.open(line);
  }

  /**
   * Writes the replay, the summary and the decisions of the models, and only then says that the
   * game has ended. `ends` has the last line of each pilot that gave one.
   */
  private ObjectNode save(
      Path out, String text, String reason, String loser, Map<String, JsonNode> ends)
      throws IOException {
    Matcher won = WON.matcher(text);
    String result =
        won.find() ? won.group(1) + " wins on turn " + won.group(2) : "Game not finished";
    ObjectNode replay = meta.deepCopy().put("result", result).put("id", id);
    replay.set("frames", frames);
    synchronized (this) {
      saved = true;
    }
    replay.set("feed", feed);
    replay.set("cards", cards);
    ObjectNode seatsCoached = changes.isEmpty() ? null : coachReplay();
    if (seatsCoached != null) {
      replay.set("coach", seatsCoached);
    }

    Matcher end = GAME_OVER.matcher(text);
    boolean finished = end.find();
    String winner = finished ? end.group(1) : "void";
    int turns = finished ? Integer.parseInt(end.group(2)) : 0;
    String detail = finished ? end.group(3).replaceAll("^[ |]+|[ |]+$", "") : reason;
    if (!finished && loser != null) {
      winner = loser.equals(ada.name()) ? ben.name() : ada.name();
      turns = frames.isEmpty() ? 0 : frames.get(frames.size() - 1).path("turn").asInt(0);
      result = winner + " wins on turn " + turns;
      replay.put("result", result);
    }
    // A game that had its result before it was stopped keeps its reason.
    String ended =
        finished
            ? lostBy(winner, end.group(3))
            : loser != null ? "conceded" : reason.equals("stopped") ? "stopped" : "";
    replay.put("ended", ended);
    if (!finished && detail.isEmpty()) {
      // result.txt starts with the seed, which is never shown.
      text = text.replaceFirst("^seed [^\n]*\n", "");
      int first = Math.min(200, text.codePointCount(0, text.length()));
      detail =
          text.isEmpty()
              ? "the table stopped"
              : text.substring(0, text.offsetByCodePoints(0, first));
    }
    ObjectNode summary =
        Games.JSON
            .createObjectNode()
            .put("label", meta.get("label").asString())
            .put("game", number)
            .put("winner", winner)
            .put("turns", turns)
            .put("detail", detail)
            .put("folder", id);
    ObjectNode seats = summary.putObject("seats");
    if (!format.isEmpty()) {
      summary.put("format", format);
    }
    if (seatsCoached != null) {
      summary.set("coach", coachSummary());
    }
    try {
      try (OutputStream file =
          new GZIPOutputStream(Files.newOutputStream(out.resolve("replay.json.gz")))) {
        file.write(Games.JSON.writeValueAsBytes(replay));
      }
      for (var last : ends.entrySet()) {
        if (last.getValue().get("seat") instanceof ObjectNode seat) {
          seats.set(last.getKey(), seat);
        }
        if (last.getValue().get("log") instanceof ArrayNode log) {
          String lines = String.join("\n", log.valueStream().map(l -> l.asString("")).toList());
          Files.writeString(out.resolve("decisions-" + last.getKey() + ".txt"), lines + "\n");
        }
      }
      Files.write(out.resolve("summary.json"), Games.JSON.writeValueAsBytes(summary));
    } catch (IOException | RuntimeException e) {
      throw new IOException("Something went wrong: " + e);
    }
    synchronized (this) {
      meta.put("result", result).put("ended", ended);
      coachSaved = seatsCoached;
      done = true;
      int a = winner.equals("Ada") ? 1 : 0;
      int b = winner.equals("Ben") ? 1 : 0;
      record = "Ada " + a + ", Ben " + b;
      over = Launcher.over(Map.of(winner, 1), 1);
    }
    return summary;
  }

  /**
   * Why the other player than the winner lost: "life", "library" or "". Forge's line about the
   * loser says it. Without that line, the life at the end of the GAME OVER line can.
   */
  private synchronized String lostBy(String winner, String lives) {
    if (!winner.equals(ada.name()) && !winner.equals(ben.name())) {
      return "";
    }
    String loser = winner.equals(ada.name()) ? ben.name() : ada.name();
    String outcome = "Game Outcome: " + loser + " has lost ";
    for (int i = frames.size() - 1; i >= 0; i--) {
      for (JsonNode line : frames.get(i).path("log")) {
        String said = line.asString("");
        if (said.startsWith(outcome)) {
          String why = said.substring(outcome.length()).strip();
          return why.equals("because life total reached 0")
              ? "life"
              : why.equals("trying to draw cards from empty library") ? "library" : "";
        }
      }
    }
    Matcher life = Pattern.compile("\\b" + loser + " life (-?\\d+)").matcher(lives);
    return life.find() && Integer.parseInt(life.group(1)) <= 0 ? "life" : "";
  }

  /** The person in the one seat that may have a coach. */
  private String coachedSeat() {
    return sitters.keySet().iterator().next();
  }

  private synchronized ObjectNode coachReplay() {
    ObjectNode seats = Games.JSON.createObjectNode();
    ObjectNode seat = seats.putObject(coachedSeat());
    seat.set("changes", changes);
    seat.set("decisions", coached);
    return seats;
  }

  private synchronized ObjectNode coachSummary() {
    ObjectNode seats = Games.JSON.createObjectNode();
    ObjectNode seat = seats.putObject(coachedSeat());
    ArrayNode models = seat.putArray("models");
    changes.findValuesAsString("model").stream()
        .filter(m -> !m.isEmpty())
        .distinct()
        .forEach(models::add);
    seat.put("decisions", coached.size());
    seat.put(
        "advised",
        coached
            .valueStream()
            .filter(d -> d.get("state").asString().equals("ready") && d.get("seen").asBoolean())
            .count());
    seat.put("followed", coached.valueStream().filter(d -> d.get("followed").asBoolean()).count());
    return seats;
  }

  /** The entry of `decisions` for a question that is about to be answered, or null. */
  private ObjectNode coaching(Sitter sitter, String answer) {
    ObjectNode known = coach == null ? null : coach.known();
    Person.Question open = sitter.person.open();
    if (known == null || open == null) {
      return null;
    }
    JsonNode view = sitter.view;
    JsonNode question = view.path("question");
    Map<String, JsonNode> choices = new HashMap<>();
    question.path("choices").forEach(c -> choices.put(c.path("id").asString(""), c));
    List<String> picks = known.get("picks").valueStream().map(JsonNode::asString).toList();
    // Of scry and surveil no order is written down.
    String written = Person.piles(question) ? gone(question, answer) : answer;
    List<String> did =
        written == null || written.equals("none") ? List.of() : List.of(written.split(";"));
    ObjectNode entry =
        Games.JSON
            .createObjectNode()
            .put("decision", sitter.decision)
            .put("turn", view.path("turn").asInt(0))
            .put("phase", view.path("phase").asString(""))
            .put("pictures", sitter.pictures)
            .put("question", question.path("title").asString(""));
    for (String field : List.of("model", "state", "seen", "seconds", "picks")) {
      entry.set(field, known.get(field));
    }
    picks.forEach(p -> entry.withArray("suggested").add(label(choices, p)));
    entry.withArray("suggested");
    entry.set("why", known.get("why"));
    entry.set("problem", known.get("problem"));
    entry.put("answer", written);
    did.forEach(p -> entry.withArray("did").add(label(choices, p)));
    entry.withArray("did");
    boolean told = known.get("state").asString().equals("ready") && known.get("seen").asBoolean();
    String kind = question.path("kind").asString("");
    boolean same =
        kind.equals("order")
            ? picks.equals(did)
            : picks.stream().sorted().toList().equals(did.stream().sorted().toList());
    if (!same && kind.equals("priority") && picks.size() == 1 && did.size() == 1) {
      // Two Mountains are the same move, and so are these two in the person's own turn and in the
      // other player's end step, where the page has only Pass (spec 088).
      String one = Coach.withoutId(label(choices, picks.get(0)));
      String other = Coach.withoutId(label(choices, did.get(0)));
      same =
          one.equals(other)
              || (view.path("yourTurn").asBoolean(false)
                      || view.path("phase").asString("").equals("END_OF_TURN"))
                  && Set.of(picks.get(0), did.get(0)).equals(Set.of("pass", "next"));
    }
    return entry.put("followed", told && same);
  }

  /** The cards of an answer to scry or surveil that go away, as they lay, or "none". */
  private static String gone(JsonNode question, String answer) {
    if (answer == null) {
      return null;
    }
    List<String> parts = Arrays.asList(answer.split(";"));
    int top = parts.indexOf("top");
    List<String> away = top < 0 ? parts : parts.subList(0, top);
    String gone =
        question
            .path("choices")
            .valueStream()
            .map(c -> c.path("id").asString(""))
            .filter(away::contains)
            .collect(Collectors.joining(";"));
    return gone.isEmpty() ? "none" : gone;
  }

  private static String label(Map<String, JsonNode> choices, String id) {
    JsonNode choice = choices.get(id);
    return choice == null ? id : choice.path("label").asString("");
  }

  /** What the page may see of this game, or null if `id` does not mean this game. */
  ObjectNode shown(String id, int from, int feed) {
    return shown(id, from, feed, "", 0);
  }

  /** The same, for the seat `as`. `decision` is the question that the page has already. */
  synchronized ObjectNode shown(String id, int from, int feedFrom, String as, int decision) {
    if (this.id == null || !(id.equals("live") || id.equals(this.id) && !done)) {
      return null;
    }
    // Once the game is over and its files are written, there is nothing left to hide.
    boolean hide = !sitters.isEmpty() && !done;
    // The friend's seat is nobody here: it is reached by its link, on the other port.
    String viewer = hide && sitters.containsKey(as) && !as.equals(friend) ? as : "";
    Sight sight = hide ? sights.get(viewer) : null;
    ObjectNode answer = meta.deepCopy().put("id", this.id).put("live", !done);
    if (!friend.isEmpty() && !done) {
      answer.remove(List.of("label", "decks"));
    }
    ArrayNode all = hide ? sight.frames : frames;
    ArrayNode rest = answer.putArray("frames");
    for (int i = from; i < all.size(); i++) {
      rest.add(all.get(i));
    }
    answer.set("feed", feed(feed, feedFrom, !sitters.isEmpty(), done));
    answer.set("cards", (hide ? sight.cards : cards).deepCopy());
    answer.put("record", record).put("over", over);
    if (!viewer.isEmpty()) {
      answer.set("seat", seat(viewer, decision));
    }
    if (done && coachSaved != null) {
      answer.set("coach", coachSaved);
    }
    return answer;
  }

  private ObjectNode seat(String name, int have) {
    Sitter sitter = sitters.get(name);
    Person.Question open = sitter.person.open();
    // A question that has no picture yet is not told.
    int now = open != null && open.decision() == sitter.decision ? sitter.decision : 0;
    ObjectNode seat =
        sitter
            .told
            .deepCopy()
            .put("name", name)
            .put("decision", now)
            .put("pictures", sitter.pictures)
            .put("problem", sitter.person.refused())
            .put("fullControl", sitter.fullControl);
    seat.set("revealed", sitter.revealed.deepCopy());
    if (now != 0 && now != have) {
      seat.set("view", sitter.view);
      if (sitter.names != null) {
        seat.set("names", sitter.names);
      }
    }
    if (coach != null) {
      seat.set("coach", coach.shown(now));
    }
    return seat;
  }

  /**
   * What the friend may see before the table is ready. `seat` is theirs. All that is there later is
   * added here, field by field, so that nothing new in /game reaches a friend by itself.
   */
  static ObjectNode friendsAnswer(String seat) {
    ObjectNode answer =
        Games.JSON
            .createObjectNode()
            .put("id", "")
            .put("live", true)
            .put("result", "")
            .put("ended", "");
    ArrayNode pilots = answer.putArray("pilots");
    for (String name : List.of("Ada", "Ben")) {
      pilots.add(name.equals(seat) ? "you" : "a friend");
    }
    answer.putArray("frames");
    answer.putArray("feed");
    answer.putObject("cards");
    return answer;
  }

  /** Whether there is a picture of the table. Until then the friend is told of the game before. */
  synchronized boolean pictured() {
    return !frames.isEmpty();
  }

  /** What the friend may see of this game. */
  synchronized ObjectNode shownToFriend(int from, int decision) {
    ObjectNode answer = friendsAnswer(friend);
    if (id == null) {
      return answer;
    }
    answer.put("id", "friend").put("live", !done).put("result", meta.path("result").asString());
    answer.put("ended", meta.path("ended").asString());
    // Their own view of the game, also when it is over and nothing is hidden from the owner.
    Sight sight = sights.get(friend);
    ArrayNode frames = answer.withArray("frames");
    for (int i = from; i < sight.frames.size(); i++) {
      frames.add(sight.frames.get(i));
    }
    answer.set("cards", sight.cards.deepCopy());
    if (!format.isEmpty()) {
      answer.put("format", format);
    }
    answer.set("seat", friendsSeat(seat(friend, decision)));
    return answer;
  }

  private static ObjectNode friendsSeat(ObjectNode all) {
    ObjectNode seat = Games.JSON.createObjectNode();
    for (String field :
        List.of(
            "name",
            "decision",
            "pictures",
            "problem",
            "fullControl",
            "revealed",
            "view",
            "names")) {
      if (all.has(field)) {
        seat.set(field, all.get(field));
      }
    }
    return seat;
  }

  /** The seat of this person, if `game` is this one and it is on. Otherwise null. */
  private Sitter sitting(String as, String game) {
    return on(game) && as != null ? sitters.get(as) : null;
  }

  private boolean on(String game) {
    return id != null && id.equals(game) && !ending && !stopping() && process.isAlive();
  }

  /** The answer to POST /answer. */
  String answer(String as, String game, int decision, String answer) {
    return friend.equals(as) ? NO_SEAT : take(as, game, decision, answer);
  }

  /** The answer to the friend's POST /answer. */
  String answerFriend(int decision, String answer) {
    return take(friend, id, decision, answer);
  }

  private String take(String as, String game, int decision, String answer) {
    synchronized (this) {
      Sitter sitter = sitting(as, game);
      if (sitter == null) {
        return NO_SEAT;
      }
      ObjectNode entry = coaching(sitter, answer);
      // Not one that the page has not been told. Person says why, and it does not wait.
      String error = sitter.person.answer(decision == sitter.decision ? decision : 0, answer);
      if (error.isEmpty() && coach != null) {
        if (entry != null) {
          coached.add(entry);
        }
        coach.answered();
      }
      return error;
    }
  }

  /** Full control for this person, or not. The answer to POST /control. */
  String control(String as, String game, boolean on) {
    return friend.equals(as) ? NO_SEAT : hold(as, game, on);
  }

  /** The answer to the friend's POST /control, if `game` is this one. */
  String controlFriend(boolean on) {
    return hold(friend, id, on);
  }

  private String hold(String as, String game, boolean on) {
    Sitter sitter;
    synchronized (this) {
      sitter = sitting(as, game);
    }
    if (sitter == null) {
      return NO_SEAT;
    }
    // One line after the other, so that what is kept is what the table has last. Not under the
    // lock of the table, which every page waits for.
    synchronized (sitter) {
      if (!send(sitter.key, on ? "control on" : "control off")) {
        return "The table did not take it. Try again.";
      }
      synchronized (this) {
        sitter.fullControl = on;
      }
    }
    return "";
  }

  /** Whether the table has taken this line, which is no answer and gets one at once. */
  private boolean send(String key, String line) {
    try (Socket socket = new Socket()) {
      socket.connect(new InetSocketAddress(ViewerApp.here(), port), 2000);
      socket.setSoTimeout(2000);
      socket
          .getOutputStream()
          .write((key + "\njson\n" + line + "\n\u0004\n").getBytes(StandardCharsets.UTF_8));
      String said = new String(socket.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
      return said.startsWith("{\"fullControl\"");
    } catch (IOException e) {
      return false;
    }
  }

  /** Ends the game as lost for this person. It does not wait. The answer to POST /concede. */
  String concede(String as, String game) {
    return friend.equals(as) ? NO_SEAT : giveUp(as, game);
  }

  /** The answer to the friend's POST /concede. */
  String concedeFriend() {
    return giveUp(friend, id);
  }

  private String giveUp(String as, String game) {
    synchronized (this) {
      if (sitting(as, game) == null) {
        return NO_SEAT;
      }
      conceded = as;
    }
    stop();
    return "";
  }
}
