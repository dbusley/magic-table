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
import java.util.HexFormat;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import java.util.zip.GZIPOutputStream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** One game, from its process to the files it leaves. It does not import Spring. */
final class Table {
  /** `pilot` is "ai". Anything else is an IllegalArgumentException, for now. */
  record Player(String name, String pilot, String deck) {
    Player {
      if (!"ai".equals(pilot)) {
        throw new IllegalArgumentException("There is no pilot \"" + pilot + "\" yet.");
      }
    }
  }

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

  // What the page sees. Written by play(), under the lock that shown() takes.
  private final ArrayNode frames = Games.JSON.createArrayNode();
  private final ObjectNode cards = Games.JSON.createObjectNode();
  private final ObjectNode meta = Games.JSON.createObjectNode();
  private String id;
  private boolean done;
  private String record = "";
  private String over = "";
  private long began;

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
   * It makes no file and starts nothing.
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
  }

  /** Asks play() to end the game. It does not wait. */
  void stop() {
    stopped.countDown();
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
    byte[] secret = new byte[8];
    new SecureRandom().nextBytes(secret);
    String key = HexFormat.of().formatHex(secret);
    String third = format.isEmpty() ? key : key + " " + format;
    process = Engine.start(runtime, out, port, line(ada) + line(ben) + third + "\n");
    String reason = "";
    String result;
    try {
      if (!ready(process, out)) {
        return null;
      }
      begin(out.getFileName().toString());
      Path written = out.resolve("result.txt");
      long from = System.nanoTime();
      while (!Files.exists(written) && process.isAlive() && !stopping()) {
        if (System.nanoTime() - from >= limit.toNanos()) {
          reason = "time limit of " + limit.toMinutes() + " minutes";
          break;
        }
        snap(port, key, false);
        stopped.await(200, TimeUnit.MILLISECONDS);
      }
      boolean unfinished = !Files.exists(written);
      if (!stopping()) {
        Thread.sleep(1000); // So that Java can finish its files.
      }
      // Asked again: Ctrl+C reaches the game's process too, and may end it before we are told.
      if (reason.isEmpty() && unfinished && stopping()) {
        reason = "stopped";
      }
      snap(port, key, true);
      result = read(written);
    } finally {
      process.destroyForcibly();
      process.waitFor();
    }
    return save(out, result, reason);
  }

  private String line(Player player) {
    Path deck = folder.resolve("decks").resolve(format).resolve(player.deck() + ".txt");
    return player.name() + " AI " + deck + "\n";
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
    meta.putArray("pilots").add("Forge's AI").add("Forge's AI");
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
        && picture.get("cards") instanceof ObjectNode seen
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
    cards.setAll(seen);
    frames.add(picture);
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
    String detail = finished ? end.group(3).replaceAll("^[ |]+|[ |]+$", "") : reason;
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
            .put("turns", finished ? Integer.parseInt(end.group(2)) : 0)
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
  synchronized ObjectNode shown(String id, int from, int feed) {
    if (this.id == null || !(id.equals("live") || id.equals(this.id) && !done)) {
      return null;
    }
    ObjectNode answer = meta.deepCopy().put("id", this.id).put("live", !done);
    ArrayNode rest = answer.putArray("frames");
    for (int i = from; i < frames.size(); i++) {
      rest.add(frames.get(i));
    }
    answer.putArray("feed"); // Forge's AI gives no reasons.
    answer.set("cards", cards.deepCopy());
    return answer.put("record", record).put("over", over);
  }
}
