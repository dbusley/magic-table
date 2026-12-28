// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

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
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.Semaphore;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.atomic.AtomicReference;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import java.util.zip.GZIPOutputStream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** One game, from its process to the files it leaves. It does not import Spring. */
final class Table {
  /**
   * `pilot` is "ai", or "me" for a person. Anything else is an IllegalArgumentException, for now.
   */
  record Player(String name, String pilot, String deck) {
    Player {
      if (!"ai".equals(pilot) && !"me".equals(pilot)) {
        throw new IllegalArgumentException("There is no pilot \"" + pilot + "\" yet.");
      }
    }
  }

  static final String NO_SEAT = "You have no seat in a game that is on.";

  /** A seat that a person plays, and what the page is told of it. */
  private static final class Sitter {
    Person person;
    String key;
    // The question that came and has no picture yet.
    final AtomicReference<Person.Question> asked = new AtomicReference<>();
    // The question that the page is told. Read and written under the lock of the table.
    int decision;
    ObjectNode view;
    int pictures;
    final ArrayNode revealed = Games.JSON.createArrayNode();
    int revealedUpTo;
  }

  /** What one viewer may see while a person plays. */
  private static final class Sight {
    final ArrayNode frames = Games.JSON.createArrayNode();
    // Sorted, so that their order says nothing about when a card was first in a hidden hand.
    final Set<String> names = new TreeSet<>();
  }

  // What Table.seen copies, beside the hands, the exiled cards, the log and the players.
  private static final Set<String> PICTURE =
      Set.of("turn", "phase", "active", "nlog", "at", "stack");
  private static final Set<String> PLAYER = Set.of("name", "life", "lib", "cmd", "cd");
  private static final Set<String> ZONES = Set.of("hand", "gy", "ex", "bf", "cz");
  private static final Set<String> CARD =
      Set.of("i", "n", "pt", "l", "k", "t", "s", "lo", "d", "c", "a", "b");

  // The lines of Forge's log that name no card that is hidden, or hidden again.
  private static final List<String> OPEN =
      List.of("Turn: ", "Mulligan: ", "Land: ", "Combat: ", "Discard: ", "Life: ", "Damage: ");
  // Forge puts other lines under Add To Stack too, which name a card in a hand.
  private static final Pattern ADDED =
      Pattern.compile("(?s)Add To Stack: (Ada|Ben) (cast|activated|triggered) .*");
  private static final List<Pattern> MOVED =
      Stream.of(
              ".+ was put into (Graveyard|Exile) from Battlefield\\.",
              // With another zone in brackets, the sentence does not end with a card's number.
              "(Ada|Ben) milled .+\\(\\d+\\)\\.",
              "Send countered spell to [A-Za-z]+",
              ".+ has moved from Command Zone to (Ada|Ben)'s hand\\.")
          .map(form -> Pattern.compile("Zone Change: " + form))
          .toList();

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
  private final Duration limit;
  private final CountDownLatch stopped = new CountDownLatch(1);
  private volatile Socket asking;
  private volatile Process process;
  // Ends the wait between two pictures: a question has come, or a stop.
  private final Semaphore wake = new Semaphore(0);
  private final Map<String, Sitter> sitters = new LinkedHashMap<>();

  // What the page sees. Written by play(), under the lock that shown() takes.
  private final ArrayNode frames = Games.JSON.createArrayNode();
  private final ObjectNode cards = Games.JSON.createObjectNode();
  private final ObjectNode meta = Games.JSON.createObjectNode();
  private String id;
  private boolean done;
  private String record = "";
  private String over = "";
  private long began;
  // For each person, and "" for nobody in particular. Empty without a person.
  private final Map<String, Sight> sights = new HashMap<>();
  private String conceded;
  // Set when nothing more can change the result.
  private boolean ending;

  /** The names of the decks in folder/decks, sorted. */
  static List<String> decks(Path folder) {
    return decks(folder, "");
  }

  /** The names of the decks for this format, sorted. "" is Constructed. */
  static List<String> decks(Path folder, String format) {
    try (Stream<Path> all = Files.list(folder.resolve("decks").resolve(format))) {
      return all.filter(Files::isRegularFile)
          .map(f -> f.getFileName().toString())
          .filter(f -> f.endsWith(".txt") && !f.startsWith("."))
          .map(f -> f.substring(0, f.length() - 4))
          .sorted()
          .toList();
    } catch (IOException e) {
      return List.of();
    }
  }

  /** A deck's display name, as viewer.title has it. */
  static String title(String deck) {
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
    for (Player player : List.of(ada, ben)) {
      if (player.pilot().equals("me")) {
        sitters.put(player.name(), new Sitter());
      }
    }
    if (!sitters.isEmpty()) {
      sights.put("", new Sight());
      sitters.keySet().forEach(name -> sights.put(name, new Sight()));
    }
  }

  /** Asks play() to end the game. It does not wait. */
  void stop() {
    stopped.countDown();
    wake.release();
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
    process = Engine.start(runtime, out, port, line(ada) + line(ben) + third + "\n");
    String reason = "";
    String result;
    List<Thread> talking = new ArrayList<>();
    try {
      if (!ready(process, out)) {
        return null;
      }
      begin(out.getFileName().toString());
      sitters.forEach(
          (name, sitter) -> talking.add(talk(name, out.getFileName().toString(), sitter)));
      Path written = out.resolve("result.txt");
      long from = System.nanoTime();
      while (!Files.exists(written) && process.isAlive() && !stopping()) {
        if (limit != null && System.nanoTime() - from >= limit.toNanos()) {
          reason = "time limit of " + limit.toMinutes() + " minutes";
          break;
        }
        reason = lost();
        if (!reason.isEmpty()) {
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
      if (!stopping()) {
        Thread.sleep(1000); // So that Java can finish its files.
      }
      // Asked again: Ctrl+C reaches the game's process too, and may end it before we are told.
      if (reason.isEmpty() && unfinished && stopping()) {
        reason = loser == null ? "stopped" : loser + " conceded";
      }
      snap(port, key, true);
      result = read(written);
    } finally {
      sitters.values().forEach(s -> s.person.close());
      process.destroyForcibly();
      process.waitFor();
      for (Thread thread : talking) {
        thread.join();
      }
    }
    return save(out, result, reason);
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
    sitter.view = view;
    sitter.pictures = frames.size();
    sitter.decision = question.decision();
  }

  private String line(Player player) {
    Path deck = folder.resolve("decks").resolve(format).resolve(player.deck() + ".txt");
    Sitter sitter = sitters.get(player.name());
    return player.name() + " " + (sitter == null ? "AI" : sitter.key) + " " + deck + "\n";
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
      pilots.add(player.pilot().equals("me") ? "you" : "Forge's AI");
    }
    if (!sitters.isEmpty()) {
      sitters.keySet().forEach(meta.putArray("people")::add);
    }
    meta.put("result", "");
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
        && WATCHED.stream().allMatch(k -> old.path(k).equals(picture.path(k)))) {
      return;
    }
    picture.put("at", Math.round((System.nanoTime() - began) / 1e8) / 10.0);
    if (sitters.isEmpty()) {
      cards.setAll(texts);
    } else {
      // The first text stays. A later one may be taken from a card in a hidden hand.
      texts.propertyNames().stream()
          .filter(name -> !cards.has(name))
          .forEach(name -> cards.set(name, texts.get(name)));
    }
    frames.add(picture);
    sights.forEach(
        (viewer, sight) -> {
          ObjectNode seen = seen(picture, viewer);
          sight.frames.add(seen);
          names(seen, sight.names);
        });
  }

  /** The names of the cards in a picture as a viewer gets it. */
  private static void names(ObjectNode seen, Set<String> names) {
    for (JsonNode player : seen.path("players")) {
      for (String zone : ZONES) {
        player.path(zone).forEach(card -> names.add(card.path("n").asString("")));
      }
    }
    seen.path("stack").forEach(spell -> names.add(spell.path("n").asString("")));
    names.remove("");
  }

  /** What this viewer may see of a picture. `viewer` is a person's seat, or "" for nobody. */
  static ObjectNode seen(ObjectNode picture, String viewer) {
    ObjectNode seen = Games.JSON.createObjectNode();
    for (var field : picture.properties()) {
      String name = field.getKey();
      if (PICTURE.contains(name)) {
        seen.set(name, field.getValue());
      } else if (name.equals("log") && field.getValue() instanceof ArrayNode log) {
        ArrayNode lines = seen.putArray(name);
        for (JsonNode line : log) {
          if (line.isString() && open(line.asString())) {
            lines.add(line);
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
            ObjectNode copy = zone.addObject();
            one.properties().stream()
                .filter(f -> CARD.contains(f.getKey()))
                .forEach(f -> copy.set(f.getKey(), f.getValue()));
          }
        }
      }
    }
    return seen;
  }

  /** Whether this line of Forge's log may be shown while a person plays. */
  static boolean open(String line) {
    return OPEN.stream().anyMatch(line::startsWith)
        || ADDED.matcher(line).matches()
        || MOVED.stream().anyMatch(form -> form.matcher(line).matches());
  }

  /** Writes the replay and the summary, and only then says that the game has ended. */
  private ObjectNode save(Path out, String text, String reason) throws IOException {
    Matcher won = WON.matcher(text);
    String result =
        won.find() ? won.group(1) + " wins on turn " + won.group(2) : "Game not finished";
    ObjectNode replay = meta.deepCopy().put("result", result).put("id", id);
    replay.set("frames", frames);
    replay.putArray("feed");
    replay.set("cards", cards);

    Matcher end = GAME_OVER.matcher(text);
    boolean finished = end.find();
    String winner = finished ? end.group(1) : "void";
    int turns = finished ? Integer.parseInt(end.group(2)) : 0;
    String detail = finished ? end.group(3).replaceAll("^[ |]+|[ |]+$", "") : reason;
    // A concession is a loss, unless the game had its result already.
    if (!finished && reason.endsWith(" conceded")) {
      winner = reason.equals(ada.name() + " conceded") ? ben.name() : ada.name();
      turns = frames.isEmpty() ? 0 : frames.get(frames.size() - 1).path("turn").asInt(0);
      result = winner + " wins on turn " + turns;
      replay.put("result", result);
    }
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
    summary.putObject("seats");
    if (!format.isEmpty()) {
      summary.put("format", format);
    }
    try {
      try (OutputStream file =
          new GZIPOutputStream(Files.newOutputStream(out.resolve("replay.json.gz")))) {
        file.write(Games.JSON.writeValueAsBytes(replay));
      }
      Files.write(out.resolve("summary.json"), Games.JSON.writeValueAsBytes(summary));
    } catch (IOException | RuntimeException e) {
      throw new IOException("Something went wrong: " + e);
    }
    synchronized (this) {
      meta.put("result", result);
      done = true;
      int a = winner.equals("Ada") ? 1 : 0;
      int b = winner.equals("Ben") ? 1 : 0;
      record = "Ada " + a + ", Ben " + b;
      over = Launcher.over(Map.of(winner, 1), 1);
    }
    return summary;
  }

  /** What the page may see of this game, or null if `id` does not mean this game. */
  ObjectNode shown(String id, int from, int feed) {
    return shown(id, from, feed, "", 0);
  }

  /** The same, for the seat `as`. `decision` is the question that the page has already. */
  synchronized ObjectNode shown(String id, int from, int feed, String as, int decision) {
    if (this.id == null || !(id.equals("live") || id.equals(this.id) && !done)) {
      return null;
    }
    // Once the game is over and its files are written, there is nothing left to hide.
    boolean hide = !sitters.isEmpty() && !done;
    String viewer = hide && sitters.containsKey(as) ? as : "";
    Sight sight = hide ? sights.get(viewer) : null;
    ObjectNode answer = meta.deepCopy().put("id", this.id).put("live", !done);
    ArrayNode all = hide ? sight.frames : frames;
    ArrayNode rest = answer.putArray("frames");
    for (int i = from; i < all.size(); i++) {
      rest.add(all.get(i));
    }
    answer.putArray("feed"); // Forge's AI gives no reasons.
    if (hide) {
      ObjectNode texts = answer.putObject("cards");
      sight.names.stream()
          .filter(cards::has)
          .forEach(name -> texts.set(name, cards.get(name).deepCopy()));
    } else {
      answer.set("cards", cards.deepCopy());
    }
    answer.put("record", record).put("over", over);
    if (!viewer.isEmpty()) {
      answer.set("seat", seat(viewer, decision));
    }
    return answer;
  }

  private ObjectNode seat(String name, int have) {
    Sitter sitter = sitters.get(name);
    Person.Question open = sitter.person.open();
    // A question that has no picture yet is not told.
    int now = open != null && open.decision() == sitter.decision ? sitter.decision : 0;
    ObjectNode seat =
        Games.JSON
            .createObjectNode()
            .put("name", name)
            .put("decision", now)
            .put("pictures", sitter.pictures)
            .put("problem", sitter.person.refused());
    seat.set("revealed", sitter.revealed.deepCopy());
    if (now != 0 && now != have) {
      seat.set("view", sitter.view);
    }
    return seat;
  }

  /** The seat of this person, if `game` is this one and it is on. Otherwise null. */
  private Sitter sitting(String as, String game) {
    boolean on = id != null && id.equals(game) && !ending && !stopping() && process.isAlive();
    return on && as != null ? sitters.get(as) : null;
  }

  /** The answer to POST /answer. */
  String answer(String as, String game, int decision, String answer) {
    Person person;
    synchronized (this) {
      Sitter sitter = sitting(as, game);
      if (sitter == null) {
        return NO_SEAT;
      }
      // Not one that the page has not been told. Person says why.
      person = sitter.person;
      decision = decision == sitter.decision ? decision : 0;
    }
    return person.answer(decision, answer);
  }

  /** Ends the game as lost for this person. It does not wait. The answer to POST /concede. */
  String concede(String as, String game) {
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
