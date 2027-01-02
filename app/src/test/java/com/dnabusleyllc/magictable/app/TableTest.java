// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.WebTest.get;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertNotNull;
import static org.junit.jupiter.api.Assertions.assertNull;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import com.dnabusleyllc.magictable.Duel;
import java.io.BufferedReader;
import java.io.IOException;
import java.io.UncheckedIOException;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.time.Duration;
import java.time.LocalDateTime;
import java.time.OffsetDateTime;
import java.time.ZoneOffset;
import java.time.format.DateTimeFormatter;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.HashMap;
import java.util.HexFormat;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Set;
import java.util.TimeZone;
import java.util.concurrent.Callable;
import java.util.concurrent.CompletionService;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.ExecutorCompletionService;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Supplier;
import java.util.stream.Stream;
import java.util.zip.GZIPInputStream;
import java.util.zip.GZIPOutputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.Execution;
import org.junit.jupiter.api.parallel.ExecutionMode;
import org.springframework.boot.web.server.context.WebServerApplicationContext;
import org.springframework.context.ConfigurableApplicationContext;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

class TableTest {
  static final Duration LONG = Duration.ofMinutes(30);

  @TempDir Path temp;

  /** A repository with the stand-in in place of the engine, and no games. */
  static Path standIn(Path folder) throws IOException {
    Files.createDirectories(folder.resolve("decks"));
    for (String deck : List.of("red", "auras", "control", "my_deck")) {
      Files.writeString(folder.resolve("decks/" + deck + ".txt"), "60 Mountain\n");
    }
    for (String name : List.of("viewer.html", "ada.svg", "ben.svg")) {
      Files.copy(WebTest.REPOSITORY.resolve(name), folder.resolve(name));
    }
    Path classes =
        Files.createDirectories(folder.resolve("runtime/app/com/dnabusleyllc/magictable"));
    try (Stream<Path> built = Files.list(standInClasses())) {
      for (Path file : built.filter(Files::isRegularFile).toList()) {
        Files.copy(file, classes.resolve(file.getFileName().toString()));
      }
    }
    Files.createDirectories(folder.resolve("runtime/lib"));
    // Made in the wrong order. An empty jar on the classpath is passed over.
    for (String jar : List.of("b.jar", "a.jar", "note.txt")) {
      Files.writeString(folder.resolve("runtime/lib/" + jar), "");
    }
    Files.writeString(folder.resolve("runtime.zip"), "a small archive");
    Files.writeString(folder.resolve("runtime/.stamp"), sha256("a small archive") + "\n");
    PilotsTest.guard(folder);
    return folder;
  }

  private static Path standInClasses() {
    try {
      return Path.of(Duel.class.getProtectionDomain().getCodeSource().getLocation().toURI())
          .resolve("com/dnabusleyllc/magictable");
    } catch (URISyntaxException e) {
      throw new AssertionError(e);
    }
  }

  static String sha256(String text) {
    try {
      return HexFormat.of()
          .formatHex(
              MessageDigest.getInstance("SHA-256").digest(text.getBytes(StandardCharsets.UTF_8)));
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e);
    }
  }

  /** Tells the stand-in what to do. */
  static void tell(Path folder, String name, String text) throws IOException {
    Files.writeString(folder.resolve("decks").resolve(name), text);
  }

  static Table table(Path folder, Duration limit) {
    return new Table(
        folder,
        1,
        new Table.Player("Ada", "ai", "red"),
        new Table.Player("Ben", "ai", "auras"),
        limit);
  }

  /**
   * Whether a table did not start because another process took its port, between being found free
   * and being bound. Tests run side by side, so that can happen.
   */
  static boolean portTaken(String said) {
    return said.contains("java.net.BindException: Address already in use");
  }

  /** table.play(), and again on another port if that one was taken. */
  static ObjectNode play(Table table, Path folder) throws IOException, InterruptedException {
    for (int again = 3; ; again--) {
      List<Path> before = games(folder);
      try {
        return table.play();
      } catch (IOException e) {
        if (again == 0 || !portTaken(e.getMessage())) {
          throw e;
        }
        deleteNewGames(folder, before);
      }
    }
  }

  /** A part of a test that has a folder and a launcher or table of its own. */
  interface Part {
    void run() throws Exception;
  }

  /**
   * Runs the parts of a test at the same time, at most four at once. The first that fails gives the
   * test its message, with its name before it, and the others are ended.
   */
  static void parts(Map<String, Part> parts) throws Exception {
    ExecutorService pool = Executors.newFixedThreadPool(4);
    CompletionService<Void> done = new ExecutorCompletionService<>(pool);
    Map<Future<Void>, String> names = new HashMap<>();
    try {
      parts.forEach(
          (name, part) ->
              names.put(
                  done.submit(
                      () -> {
                        part.run();
                        return null;
                      }),
                  name));
      for (int left = names.size(); left > 0; left--) {
        Future<Void> next = done.take();
        try {
          next.get();
        } catch (ExecutionException e) {
          Throwable why = e.getCause();
          String said = why instanceof AssertionError ? why.getMessage() : why.toString();
          throw new AssertionError("part " + names.get(next) + ": " + said, why);
        }
      }
    } finally {
      // An interrupt ends a part, which then ends its programs. The test waits for that.
      pool.shutdownNow();
      pool.awaitTermination(30, TimeUnit.SECONDS);
    }
  }

  static List<Path> games(Path folder) throws IOException {
    Path games = folder.resolve("games");
    if (!Files.isDirectory(games)) {
      return List.of();
    }
    try (Stream<Path> all = Files.list(games)) {
      return all.toList();
    }
  }

  /** So that nothing of a try that did not start is left to be compared or counted. */
  static void deleteNewGames(Path folder, List<Path> before) throws IOException {
    for (Path game : games(folder)) {
      if (!before.contains(game)) {
        try (Stream<Path> all = Files.walk(game)) {
          for (Path file : all.sorted(Comparator.reverseOrder()).toList()) {
            Files.delete(file);
          }
        }
      }
    }
  }

  /** For what another process or thread has to do first. */
  static void until(String what, BooleanSupplier done) throws InterruptedException {
    long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(30);
    while (!done.getAsBoolean()) {
      assertTrue(System.nanoTime() < end, "never happened: " + what);
      Thread.sleep(20);
    }
  }

  static void untilFile(Path folder, String name) throws InterruptedException {
    until(name, () -> Files.exists(folder.resolve("decks").resolve(name)));
  }

  static long pid(Path folder) throws IOException {
    return Long.parseLong(Files.readString(folder.resolve("decks/pid")));
  }

  static boolean alive(long pid) {
    return ProcessHandle.of(pid).map(ProcessHandle::isAlive).orElse(false);
  }

  /** The one game folder. */
  static Path game(Path folder) throws IOException {
    try (Stream<Path> all = Files.list(folder.resolve("games"))) {
      List<Path> games = all.toList();
      assertEquals(1, games.size(), games.toString());
      return games.get(0);
    }
  }

  static JsonNode summary(Path game) throws IOException {
    return Games.JSON.readTree(Files.readString(game.resolve("summary.json")));
  }

  static JsonNode replayOf(Path game) throws IOException {
    try (var in = new GZIPInputStream(Files.newInputStream(game.resolve("replay.json.gz")))) {
      return Games.JSON.readTree(in.readAllBytes());
    }
  }

  private static <T> T done(Future<T> future) throws Exception {
    return future.get(30, TimeUnit.SECONDS);
  }

  /** The message of the IOException that play() ends with. */
  private static String failure(Future<ObjectNode> future) throws Exception {
    ExecutionException e = assertThrows(ExecutionException.class, () -> done(future));
    assertEquals(IOException.class, e.getCause().getClass(), e.getCause().toString());
    return e.getCause().getMessage();
  }

  private static void assertNoRecord(Path folder) throws IOException {
    Path game = game(folder);
    assertFalse(Files.exists(game.resolve("replay.json.gz")));
    assertFalse(Files.exists(game.resolve("summary.json")));
  }

  private static void assertEnded(ObjectNode summary, Path folder, String winner, String detail)
      throws IOException {
    assertEquals(winner, summary.get("winner").asString(), summary.toString());
    assertEquals(detail, summary.get("detail").asString(), summary.toString());
    assertEquals(summary, summary(game(folder)));
    assertFalse(alive(pid(folder)), "the game's process is still there");
  }

  @Test
  void keyStaysSecret() throws Exception {
    Path folder = standIn(temp.resolve("folder"));
    tell(folder, "wait", "2");
    // A second game beside it, for its key.
    Path other = standIn(temp.resolve("other"));
    Table second = table(other, LONG);
    ExecutorService pool = Executors.newSingleThreadExecutor();
    Future<ObjectNode> beside = pool.submit(() -> play(second, other));
    Process app = ViewerAppTest.playing(folder, Map.of());
    try (BufferedReader out = ViewerAppTest.lines(app)) {
      StringBuilder said = new StringBuilder();
      int port = ViewerAppTest.port(out, said);
      untilFile(folder, "waiting");
      String[] lines = Files.readString(folder.resolve("decks/stdin")).split("\n");
      String key = lines[2];
      assertTrue(key.matches("[0-9a-f]{16}"), "not 8 bytes in hex");
      assertTrue(lines[0].startsWith("Ada AI "), lines[0]);
      // As the system shows it, and as the process sees it.
      Process ps =
          new ProcessBuilder("ps", "-ww", "-o", "command=", "-p", "" + pid(folder)).start();
      String command = new String(ps.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
      // The Java that runs the app, when JAVA is not set.
      String java = Path.of(System.getProperty("java.home"), "bin", "java").toString();
      assertTrue(command.startsWith(java + " "), "not the app's own Java");
      assertTrue(command.contains("Engine$Guard"), "not the guard");
      Map<String, String> seen = new LinkedHashMap<>();
      seen.put("the command line", command);
      for (String name : List.of("env", "args", "command", "classpath")) {
        seen.put("the process's " + name, Files.readString(folder.resolve("decks").resolve(name)));
      }
      for (String path : List.of("/game?id=live", "/games", "/game", "/options")) {
        seen.put("the answer to " + path, WebTest.ask(port, get(path)).text());
      }
      tell(folder, "go", "");
      said.append(out.readLine());
      seen.put("the last live answer", WebTest.ask(port, get("/game?id=live")).text());
      seen.put(
          "the saved game's answer",
          WebTest.ask(port, get("/game?id=" + game(folder).getFileName())).text());
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      said.append(new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
      seen.put("what the app printed", said.toString());
      try (Stream<Path> files = Files.list(game(folder))) {
        for (Path file : files.toList()) {
          seen.put(
              file.getFileName().toString(),
              file.toString().endsWith(".gz")
                  ? replayOf(game(folder)).toString()
                  : Files.readString(file));
        }
      }
      // out.txt, err.txt, result.txt, replay.json.gz and summary.json.
      assertTrue(seen.size() >= 15, "" + seen.keySet());
      seen.forEach((source, text) -> assertFalse(text.contains(key), "the key is in " + source));
      // A new one for each game.
      done(beside);
      assertFalse(
          key.equals(Files.readString(other.resolve("decks/stdin")).split("\n")[2]),
          "two games had one key");
    } finally {
      app.destroyForcibly();
      second.stop();
      pool.shutdown();
    }
  }

  @Test
  void eachSeatGetsItsDeckAndTheFolderTheLocalTime() throws Exception {
    Path folder = standIn(temp.resolve("folder"));
    // A zone of its own, where it is about three in the afternoon: a 12 hour clock and UTC both
    // show on any computer, and neither midnight nor a change of the clocks can come.
    int ahead = 15 - OffsetDateTime.now(ZoneOffset.UTC).getHour();
    TimeZone usual = TimeZone.getDefault();
    TimeZone.setDefault(TimeZone.getTimeZone(ZoneOffset.ofHours(ahead == 0 ? 1 : ahead)));
    try {
      LocalDateTime before = LocalDateTime.now().withNano(0);
      play(table(folder, LONG), folder);
      LocalDateTime made =
          LocalDateTime.parse(
              game(folder).getFileName().toString().substring(0, 15),
              DateTimeFormatter.ofPattern("yyyyMMdd-HHmmss"));
      assertFalse(made.isBefore(before) || made.isAfter(LocalDateTime.now()), made.toString());
    } finally {
      TimeZone.setDefault(usual);
    }
    List<String> lines = Files.readAllLines(folder.resolve("decks/stdin"));
    assertEquals("Ada AI " + folder.resolve("decks/red.txt"), lines.get(0));
    assertEquals("Ben AI " + folder.resolve("decks/auras.txt"), lines.get(1));
  }

  @Test
  void whenThingsGoWrong() throws Exception {
    // Most cases wait a second for Java's files, so they run side by side.
    ExecutorService pool = Executors.newCachedThreadPool();
    try {
      List<Future<Void>> cases = new ArrayList<>();
      for (Callable<Void> each :
          List.<Callable<Void>>of(
              () -> didNotStart(pool),
              () -> stoppedBeforeReady(pool),
              () -> stoppedDuringTheGame(pool),
              () -> stoppedWhileAPictureHangs(pool),
              () -> stoppedWhileTheTableIsFrozen(pool),
              () -> stoppedWhileNoAnswerComes(pool),
              () -> noAnswerToOnePicture(pool),
              () -> stoppedButAlreadyWon(pool),
              () -> timeLimit(),
              () -> noResult(),
              () -> results(),
              () -> cannotBeWritten(pool),
              () -> fromTheApp())) {
        cases.add(pool.submit(each));
      }
      for (Future<Void> each : cases) {
        each.get(50, TimeUnit.SECONDS);
      }
    } finally {
      pool.shutdownNow();
    }
    assertThrows(IllegalArgumentException.class, () -> new Table.Player("Ada", "local:", "red"));
    assertThrows(IllegalArgumentException.class, () -> new Table.Player("Ada", "AI", "red"));
    assertTrue(
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/ViewerApp.java"))
            .contains("Duration.ofMinutes(30)"),
        "a game has 30 minutes");
    assertTrue(
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/Table.java"))
            .contains("new SecureRandom().nextBytes(secret)"),
        "the key is from SecureRandom");
    assertTrue(
        Files.readString(Path.of("src/main/java/com/dnabusleyllc/magictable/app/Table.java"))
            .contains(
                "snap(port, key, false);\n        fresh.forEach(this::publish);\n"
                    + "        wake.tryAcquire(200, TimeUnit.MILLISECONDS);"),
        "a picture every 0.2 seconds");
  }

  private Void didNotStart(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("early"));
    String said = "x".repeat(600) + "é".repeat(1490) + "the end\n";
    tell(folder, "early", said);
    Table table = table(folder, LONG);
    assertEquals(
        "The table did not start:\n" + said.substring(said.length() - 1500),
        failure(pool.submit(table::play)));
    assertNoRecord(folder);
    assertNull(table.shown("live", 0, 0));
    assertFalse(alive(pid(folder)));
    return null;
  }

  private Void stoppedBeforeReady(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("silent"));
    tell(folder, "silent", "");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(table::play);
    untilFile(folder, "pid");
    assertTrue(alive(pid(folder)));
    assertNull(table.shown("live", 0, 0));
    table.stop();
    assertNull(done(playing));
    assertNoRecord(folder);
    assertFalse(alive(pid(folder)));
    stoppedJustAfterItDied(pool);
    // Stopped before it began: nothing is made.
    Path early = standIn(temp.resolve("never"));
    Table never = table(early, LONG);
    never.stop();
    assertNull(never.play());
    assertFalse(Files.exists(early.resolve("games")));
    return null;
  }

  /** Ctrl+C reaches the game's process too, and may end it just before the app is told. */
  private void stoppedJustAfterItDied(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("died-first"));
    tell(folder, "silent", "");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(table::play);
    untilFile(folder, "pid");
    ProcessHandle process = ProcessHandle.of(pid(folder)).orElseThrow();
    long killed = System.nanoTime();
    process.destroyForcibly();
    process.onExit().get(20, TimeUnit.SECONDS);
    Thread.sleep(200); // Long enough for play() to see that it has gone.
    table.stop();
    // play() gives the stop half a second. A computer too slow to send it in that time may be
    // told that the table did not start, so only a stop that was in time is held to it.
    if (System.nanoTime() - killed < TimeUnit.MILLISECONDS.toNanos(500)) {
      assertNull(done(playing));
    } else {
      try {
        assertNull(done(playing));
      } catch (ExecutionException e) {
        assertTrue(e.getCause().getMessage().startsWith("The table did not start:"));
      }
    }
    assertNoRecord(folder);
  }

  /** A folder with a deck of each format beside the Constructed ones. */
  private static Path withFormats(Path folder) throws IOException {
    standIn(folder);
    for (String deck : List.of("brawl/torbran", "brawl/krenko", "commander/danitha")) {
      Files.createDirectories(folder.resolve("decks/" + deck).getParent());
      Files.writeString(folder.resolve("decks/" + deck + ".txt"), "Commander\n1 A card\n");
    }
    return folder;
  }

  private static List<String> stdin(Path decks) throws IOException {
    return Files.readAllLines(decks.resolve("stdin"));
  }

  /** Runs the app until its game is saved. */
  private static void playInTheApp(Path folder, String... args) throws Exception {
    Process app = ViewerAppTest.playing(folder, Map.of(), args);
    try {
      until(
          "the summary",
          () -> {
            try {
              return !games(folder).isEmpty()
                  && Files.exists(game(folder).resolve("summary.json"))
                  && Files.size(game(folder).resolve("summary.json")) > 2;
            } catch (IOException e) {
              return false;
            }
          });
      app.getOutputStream().close();
      assertTrue(app.waitFor(20, TimeUnit.SECONDS), "still running");
    } finally {
      app.destroyForcibly();
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void constructedIsAsBefore() throws Exception {
    Path folder = withFormats(temp.resolve("folder"));
    playInTheApp(folder, "--deck-a=red", "--deck-b=auras");
    List<String> lines = stdin(folder.resolve("decks"));
    assertEquals(3, lines.size(), lines.toString());
    assertEquals("Ada AI " + folder.resolve("decks/red.txt"), lines.get(0));
    assertEquals("Ben AI " + folder.resolve("decks/auras.txt"), lines.get(1));
    assertTrue(lines.get(2).matches("[0-9a-f]{16}"), "more than the key");
    assertFalse(replayOf(game(folder)).has("format"));
    assertEquals(
        List.of("label", "game", "winner", "turns", "detail", "folder", "seats"),
        List.copyOf(((ObjectNode) summary(game(folder))).propertyNames()));
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void refusedGameSaysWhy() throws Exception {
    Path folder = withFormats(temp.resolve("folder"));
    Files.writeString(folder.resolve("decks/brawl/.hidden.txt"), "");
    assertEquals(List.of("krenko", "torbran"), Table.decks(folder, "brawl"));
    assertEquals(List.of("danitha"), Table.decks(folder, "commander"));
    assertEquals(Table.decks(folder), Table.decks(folder, ""));
    assertEquals(List.of("auras", "control", "my_deck", "red"), Table.decks(folder, ""));
    String unknown = "There is no format \"modern\". There are: brawl, commander.";
    String decks =
        "Pick a deck for both players, with --deck-a=NAME and --deck-b=NAME. There are: krenko,"
            + " torbran.";
    Table.Player ada = new Table.Player("Ada", "ai", "torbran");
    for (String format : List.of("modern", "Brawl", "../decks")) {
      var e =
          assertThrows(
              IllegalStateException.class, () -> new Table(folder, 1, format, ada, ada, LONG));
      assertEquals(unknown.replace("modern", format), e.getMessage());
    }
    Table.Player red = new Table.Player("Ben", "ai", "red");
    var e =
        assertThrows(
            IllegalStateException.class, () -> new Table(folder, 1, "brawl", ada, red, LONG));
    assertEquals(decks, e.getMessage());
    // The same in the app, which makes nothing. Side by side, because each is a Java of its own.
    Map<String, List<String>> wrong =
        Map.of(
            unknown,
            List.of("--format=modern", "--deck-a=red"),
            decks,
            List.of("--format=brawl", "--deck-a=torbran", "--deck-b=red"),
            // A format alone does not open the menu.
            decks + " ",
            List.of("--format=brawl"));
    ExecutorService pool = Executors.newFixedThreadPool(wrong.size());
    try {
      List<Future<?>> all = new ArrayList<>();
      for (var each : wrong.entrySet()) {
        List<String> args = new ArrayList<>(List.of("--folder=" + folder));
        args.addAll(each.getValue());
        all.add(
            pool.submit(
                () -> {
                  ViewerAppTest.assertStops(
                      ViewerAppTest.child(folder, Map.of(), args.toArray(String[]::new)),
                      each.getKey().strip());
                  return null;
                }));
      }
      for (Future<?> each : all) {
        done(each);
      }
    } finally {
      pool.shutdownNow();
    }
    assertFalse(Files.exists(folder.resolve("games")));

    String why = "torbran.txt does not fit Brawl: there is no card \"Jötun\"";
    Path brawl = folder.resolve("decks/brawl");
    Files.writeString(brawl.resolve("early"), "noise\nRefused: " + why + "\n");
    ViewerAppTest.assertEndsWith(
        ViewerAppTest.playing(
            folder, Map.of(), "--format=brawl", "--deck-a=torbran", "--deck-b=torbran"),
        "The table did not start: " + why);
    assertNoRecord(folder);
    // Only the last line counts.
    Path other = standIn(temp.resolve("other"));
    String said = "Refused: nothing\nat Somewhere\n";
    tell(other, "early", said);
    Table table = table(other, LONG);
    assertEquals(
        "The table did not start:\n" + said,
        assertThrows(IOException.class, table::play).getMessage());
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void formatIsSaved() throws Exception {
    Path folder = withFormats(temp.resolve("folder"));
    String picture =
        "{\"turn\":1,\"phase\":\"MAIN1\",\"active\":\"Ada\",\"players\":[{\"name\":\"Ada\",\"cz\":[{\"i\":1,\"n\":\"A"
            + " card\"}],\"cmd\":[{\"n\":\"A"
            + " card\",\"cast\":0,\"cost\":\"{R}\"}],\"cd\":%s}],\"stack\":[],\"nlog\":0,\"log\":[],\"cards\":{\"A"
            + " card\":{}}}";
    String first = picture.formatted("[]");
    String second = picture.formatted("[{\"by\":\"Ben\",\"n\":\"A card\",\"d\":3}]");
    Path decks = folder.resolve("decks/commander");
    Files.writeString(decks.resolve("pictures"), first + "\n" + second + "\n");
    playInTheApp(folder, "--format=commander", "--deck-a=danitha", "--deck-b=danitha");
    List<String> lines = stdin(decks);
    assertEquals("Ada AI " + decks.resolve("danitha.txt"), lines.get(0));
    assertEquals("Ben AI " + decks.resolve("danitha.txt"), lines.get(1));
    assertTrue(lines.get(2).matches("[0-9a-f]{16} commander"), "the format is after the key");
    JsonNode replay = replayOf(game(folder));
    assertEquals("commander", replay.get("format").asString());
    assertEquals("commander", summary(game(folder)).get("format").asString());
    assertEquals("danitha vs danitha", summary(game(folder)).get("label").asString());
    assertEquals(2, replay.get("frames").size());
    for (int i = 0; i < 2; i++) {
      JsonNode saved = replay.get("frames").get(i).get("players").get(0);
      JsonNode sent = Games.JSON.readTree(i == 0 ? first : second).get("players").get(0);
      for (String key : List.of("cz", "cmd", "cd")) {
        assertEquals(sent.get(key), saved.get(key), key);
      }
    }
    assertTrue(replay.get("cards").has("A card"));
  }

  private Void stoppedDuringTheGame(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("stop"));
    tell(folder, "wait", "2");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    untilFile(folder, "waiting");
    table.stop();
    assertEnded(done(playing), folder, "void", "stopped");
    assertEquals("Game not finished", replayOf(game(folder)).get("result").asString());
    assertEquals(2, replayOf(game(folder)).get("frames").size());
    assertEquals("Ada 0, Ben 0", table.shown("live", 0, 0).get("record").asString());
    assertEquals("", table.shown("live", 0, 0).get("over").asString());
    // Ctrl+C reaches the game's process too, and may end it first.
    Path both = standIn(temp.resolve("both"));
    tell(both, "wait", "2");
    Table other = table(both, LONG);
    Future<ObjectNode> second = pool.submit(() -> play(other, both));
    untilFile(both, "waiting");
    ProcessHandle process = ProcessHandle.of(pid(both)).orElseThrow();
    process.destroy();
    process.onExit().get(20, TimeUnit.SECONDS);
    Thread.sleep(300); // Long enough, as a rule, for play() to see it before it is told.
    other.stop();
    assertEnded(done(second), both, "void", "stopped");
    return null;
  }

  private Void stoppedWhileAPictureHangs(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("hang"));
    // The third picture is there for the last one taken, after the stop.
    tell(folder, "pictures", picture(1) + "\nHANG\n" + picture(3) + "\n");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    untilFile(folder, "hanging");
    long from = System.nanoTime();
    table.stop();
    assertEnded(done(playing), folder, "void", "stopped");
    // The app gives it 5 seconds. A picture alone may take that long.
    assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(4));
    assertEquals(2, replayOf(game(folder)).get("frames").size());
    return null;
  }

  /** Nobody can connect. The loop is in the middle of trying when it is told to stop. */
  private Void stoppedWhileTheTableIsFrozen(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("frozen"));
    tell(folder, "freeze", "");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    untilFile(folder, "frozen");
    Thread.sleep(500); // The next picture is asked for 0.2 seconds after the first.
    long from = System.nanoTime();
    table.stop();
    assertEnded(done(playing), folder, "void", "stopped");
    assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(4), "too slow for the app");
    assertEquals(1, replayOf(game(folder)).get("frames").size());
    return null;
  }

  /** The table takes the connection and says nothing, also for the last picture. */
  private Void stoppedWhileNoAnswerComes(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("mute"));
    tell(folder, "pictures", picture(1) + "\nHANG\n");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    untilFile(folder, "hanging");
    long from = System.nanoTime();
    table.stop();
    assertEnded(done(playing), folder, "void", "stopped");
    assertTrue(System.nanoTime() - from < TimeUnit.SECONDS.toNanos(4), "too slow for the app");
    return null;
  }

  /** Without a stop, a picture is given up after a while and the next one is asked for. */
  private Void noAnswerToOnePicture(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("once"));
    tell(folder, "pictures", picture(1) + "\nHANG\n" + picture(3) + "\n");
    Table table = table(folder, LONG);
    try {
      Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
      assertEnded(done(playing), folder, "Ada", "Ada life 20 | Ben life -2");
    } finally {
      table.stop();
    }
    assertEquals(2, replayOf(game(folder)).get("frames").size());
    return null;
  }

  private static String picture(int turn) {
    return "{\"turn\":%d,\"phase\":\"MAIN1\",\"active\":\"Ada\",\"players\":[],\"stack\":[],"
            .formatted(turn)
        + "\"nlog\":0,\"log\":[],\"cards\":{}}";
  }

  private Void stoppedButAlreadyWon(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("won"));
    tell(folder, "wait", "2");
    tell(folder, "first", "");
    tell(folder, "result", "GAME OVER. Winner: Ben on turn 4 | Ada life 0 | Ben life 3 |\n");
    Table table = table(folder, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    untilFile(folder, "waiting");
    table.stop();
    ObjectNode summary = done(playing);
    assertEnded(summary, folder, "Ben", "Ada life 0 | Ben life 3");
    assertEquals(4, summary.get("turns").asInt());
    assertEquals("Ben wins on turn 4", replayOf(game(folder)).get("result").asString());
    assertEquals("Ada 0, Ben 1", table.shown("live", 0, 0).get("record").asString());
    assertEquals(
        "Finished: 1 of 1 games. Final score: Ada 0, Ben 1.",
        table.shown("live", 0, 0).get("over").asString());
    return null;
  }

  private Void timeLimit() throws Exception {
    Path folder = standIn(temp.resolve("late"));
    tell(folder, "forever", "");
    ObjectNode summary = play(table(folder, Duration.ofMillis(600)), folder);
    assertEnded(summary, folder, "void", "time limit of 0 minutes");
    assertTrue(replayOf(game(folder)).get("frames").size() >= 1);
    // The time is counted from "ready".
    Path slow = standIn(temp.resolve("slow"));
    tell(slow, "slow", "1500");
    tell(slow, "pictures", picture(1) + "\n");
    assertEnded(
        play(table(slow, Duration.ofMillis(1200)), slow), slow, "Ada", "Ada life 20 | Ben life -2");
    return null;
  }

  private Void noResult() throws Exception {
    Path folder = standIn(temp.resolve("gone"));
    tell(folder, "noresult", "");
    ObjectNode summary = play(table(folder, LONG), folder);
    assertEnded(summary, folder, "void", "the table stopped");
    assertEquals(0, summary.get("turns").asInt());
    return null;
  }

  private Void results() throws Exception {
    Path folder = standIn(temp.resolve("crash"));
    String crash = "seed 1\nGAME CRASHED: " + "é".repeat(300) + "\n";
    tell(folder, "result", crash);
    Table table = table(folder, LONG);
    // The first line has the seed, which is never shown.
    assertEnded(play(table, folder), folder, "void", crash.substring(7, 207));
    assertEquals("", table.shown("live", 0, 0).get("over").asString());
    // A draw, in a result that is found half written.
    Path draw = standIn(temp.resolve("draw"));
    tell(draw, "half", "");
    // The table as it is once the result is written: only the last picture can show it.
    tell(draw, "after", picture(99));
    tell(draw, "result", "seed 1\nGAME OVER. Winner: draw on turn 30 | Ada life 1\nseconds 2\n");
    Table other =
        new Table(
            draw,
            3,
            new Table.Player("Ada", "ai", "my_deck"),
            new Table.Player("Ben", "ai", "control"),
            LONG);
    ObjectNode summary = play(other, draw);
    assertEnded(summary, draw, "draw", "Ada life 1");
    assertEquals(
        List.of("label", "game", "winner", "turns", "detail", "folder", "seats"),
        List.copyOf(summary.propertyNames()));
    assertEquals("my deck vs Dimir Control", summary.get("label").asString());
    assertEquals(3, summary.get("game").asInt());
    assertEquals("{}", summary.get("seats").toString());
    String name = game(draw).getFileName().toString();
    assertEquals(name, summary.get("folder").asString());
    assertTrue(name.matches("\\d{8}-\\d{6}-3-\\d+"), name);
    assertTrue(
        Files.readString(draw.resolve("decks/args"))
            .contains("-Dport=" + name.substring(name.lastIndexOf('-') + 1) + "\n"),
        name);
    assertEquals("draw wins on turn 30", replayOf(game(draw)).get("result").asString());
    JsonNode frames = replayOf(game(draw)).get("frames");
    assertEquals(99, frames.get(frames.size() - 1).get("turn").asInt(), frames.toString());
    assertEquals("Ada 0, Ben 0", other.shown("live", 0, 0).get("record").asString());
    assertEquals(
        "Finished: 1 of 1 games. Final score: Ada 0, Ben 0, draws 1.",
        other.shown("live", 0, 0).get("over").asString());
    // After the end its own id means the saved file.
    assertNull(other.shown(name, 0, 0));
    assertNotNull(other.shown("live", 0, 0));
    assertNull(other.shown("nothing", 0, 0));
    return null;
  }

  private Void cannotBeWritten(ExecutorService pool) throws Exception {
    Path folder = standIn(temp.resolve("nogames"));
    Files.writeString(folder.resolve("games"), "a file where the folder should be");
    String message = failure(pool.submit(table(folder, LONG)::play));
    assertTrue(message.startsWith("Something went wrong: "), message);
    assertFalse(Files.exists(folder.resolve("decks/pid")), "a process was started");
    // At the end of a game.
    Path late = standIn(temp.resolve("noreplay"));
    tell(late, "wait", "2");
    Table table = table(late, LONG);
    Future<ObjectNode> playing = pool.submit(() -> play(table, late));
    untilFile(late, "waiting");
    Files.createDirectories(game(late).resolve("replay.json.gz"));
    tell(late, "go", "");
    message = failure(playing);
    assertTrue(message.startsWith("Something went wrong: "), message);
    assertTrue(message.contains("replay.json.gz"), message);
    assertFalse(alive(pid(late)));
    // There is no replay on disk, so the game has not ended for the page.
    assertTrue(table.shown("live", 0, 0).get("live").asBoolean());
    assertEquals("", table.shown("live", 0, 0).get("result").asString());
    // The summary alone cannot be written: the replay stays.
    Path half = standIn(temp.resolve("nosummary"));
    tell(half, "wait", "2");
    Process app = ViewerAppTest.playing(half, Map.of());
    try {
      untilFile(half, "waiting");
      Files.createDirectories(game(half).resolve("summary.json"));
      tell(half, "go", "");
      assertTrue(app.waitFor(30, TimeUnit.SECONDS), "still running");
      String said = new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8);
      assertTrue(said.startsWith("Something went wrong: "), said);
      assertTrue(said.contains("summary.json"), said);
      assertEquals(1, app.exitValue());
      assertEquals("Ada wins on turn 9", replayOf(game(half)).get("result").asString());
      assertFalse(alive(pid(half)));
    } finally {
      app.destroyForcibly();
    }
    return null;
  }

  /** The picture that the table gives once the result is written, with these lines of the log. */
  private static String over(String... lines) {
    ObjectNode picture = PersonTest.object(picture(9));
    picture.put("nlog", 100);
    Arrays.stream(lines).forEach(picture.withArray("log")::add);
    return Games.JSON.writeValueAsString(picture);
  }

  /** `ended` after a game with this result and these lines, in the answer and in the replay. */
  private String endedAfter(String name, String result, String... lines) throws Exception {
    Path folder = standIn(temp.resolve(name));
    tell(folder, "after", over(lines));
    tell(folder, "result", "seed 1\nGAME OVER. Winner: " + result + "\n");
    Table table = table(folder, LONG);
    play(table, folder);
    String ended = table.shown("live", 0, 0).get("ended").asString();
    assertEquals(ended, replayOf(game(folder)).get("ended").asString(), name);
    return ended;
  }

  @Test
  void saysHowAGameEnded() throws Exception {
    String lost = "Game Outcome: Ben has lost ";
    String zero = lost + "because life total reached 0";
    Map<String, Part> parts = new LinkedHashMap<>();
    parts.put(
        "life",
        () -> {
          assertEquals(
              "life", endedAfter("life", "Ada on turn 9 | Ada life 20 | Ben life -2", zero));
        });
    parts.put(
        "library",
        () -> {
          assertEquals(
              "library",
              endedAfter(
                  "library",
                  "Ada on turn 9 | Ada life 20 | Ben life 12",
                  lost + "trying to draw cards from empty library"));
        });
    parts.put(
        "poison",
        () -> {
          // Forge's line counts, whatever the life is.
          assertEquals(
              "",
              endedAfter(
                  "poison",
                  "Ada on turn 9 | Ada life 20 | Ben life 0",
                  lost + "because of obtaining 10 poison counters"));
        });
    parts.put(
        "other",
        () -> {
          assertEquals("", endedAfter("other", "Ada on turn 9 | Ada life 20 | Ben life 5"));
        });
    parts.put(
        "noline",
        () -> {
          // Without a line, as when the last picture is lost, the life at the end says it.
          assertEquals("life", endedAfter("noline", "Ben on turn 8 | Ada life 0 | Ben life 5"));
        });
    parts.put(
        "winner",
        () -> {
          // The winner's life says nothing.
          assertEquals("", endedAfter("winner", "Ben on turn 8 | Ada life 3 | Ben life 0"));
        });
    parts.put(
        "draw",
        () -> {
          assertEquals("", endedAfter("draw", "draw on turn 30 | Ada life 0 | Ben life 0", zero));
        });
    parts.put(
        "void",
        () -> {
          Path gone = standIn(temp.resolve("void"));
          tell(gone, "noresult", "");
          Table none = table(gone, LONG);
          play(none, gone);
          assertEquals("", none.shown("live", 0, 0).get("ended").asString());
          assertEquals("", replayOf(game(gone)).get("ended").asString());
        });
    parts.put(
        "conceded",
        () -> {
          Path quit = PersonTest.asks(temp.resolve("conceded"), PersonTest.KEEP);
          try (PersonTest.Game game = PersonTest.play(quit)) {
            game.waitFor(1);
            assertEquals("", game.shown().get("ended").asString(), "while the game goes on");
            assertEquals("", game.table().concede("Ada", game.id()));
            game.playing().get(30, TimeUnit.SECONDS);
            assertEquals("conceded", game.shown().get("ended").asString());
            assertEquals("conceded", replayOf(game(quit)).get("ended").asString());
          }
        });
    parts.put(
        "stopped",
        () -> {
          Path stop = PersonTest.asks(temp.resolve("stopped"), PersonTest.KEEP);
          try (PersonTest.Game game = PersonTest.play(stop)) {
            game.waitFor(1);
            game.table().stop();
            game.playing().get(30, TimeUnit.SECONDS);
            assertEquals("stopped", game.shown().get("ended").asString());
            assertEquals("stopped", replayOf(game(stop)).get("ended").asString());
          }
        });
    parts.put(
        "won",
        () -> {
          // A game that had its result before it was stopped keeps its reason.
          Path won = standIn(temp.resolve("won"));
          tell(won, "wait", "2");
          tell(won, "first", "");
          tell(won, "after", over("Game Outcome: Ada has lost because life total reached 0"));
          tell(won, "result", "GAME OVER. Winner: Ben on turn 4 | Ada life 0 | Ben life 3 |\n");
          Table table = table(won, LONG);
          ExecutorService pool = Executors.newSingleThreadExecutor();
          try {
            Future<ObjectNode> playing = pool.submit(() -> play(table, won));
            untilFile(won, "waiting");
            table.stop();
            done(playing);
          } finally {
            table.stop(); // Also when the part is ended while it waits.
            pool.shutdown();
          }
          assertEquals("life", replayOf(game(won)).get("ended").asString());
        });
    parts(parts);

    // A replay from before has no such field, and opens as it did.
    Path old = temp.resolve("old/games/20260101-000000-1-1");
    Files.createDirectories(old);
    try (var out = new GZIPOutputStream(Files.newOutputStream(old.resolve("replay.json.gz")))) {
      String replay = "{\"result\":\"Ada wins on turn 9\",\"frames\":[],\"feed\":[]}";
      out.write(replay.getBytes(StandardCharsets.UTF_8));
    }
    ObjectNode opened = new Games(temp.resolve("old")).game("20260101-000000-1-1", 0, 0);
    assertEquals("Ada wins on turn 9", opened.get("result").asString());
    assertFalse(opened.has("ended"));
  }

  // Names, ids and texts of hidden things.
  private static final String HIDDEN =
      "{\"turn\":6,\"phase\":\"MAIN1\",\"active\":\"Ben\",\"at\":2.5,\"nlog\":9,"
          + "\"players\":[{\"name\":\"Ada\",\"life\":19,\"lib\":51,"
          + "\"hand\":[{\"i\":%1$s,\"n\":\"%2$s\",\"secretly\":\"%3$s\"}],"
          + "\"gy\":[{\"i\":18,\"n\":\"Hired Claw\"}],"
          + "\"ex\":[{\"i\":%1$s,\"n\":\"\",\"pt\":\"%3$s\"},{\"i\":5,\"n\":\"Duress\"}],"
          + "\"bf\":[{\"i\":47,\"n\":\"Rockface Village\",\"pt\":\"1/1\",\"l\":1,\"k\":1,"
          + "\"t\":1,\"s\":1,\"lo\":3,\"d\":2,\"c\":\"P1P1\",\"a\":\"Ben\",\"b\":[1],"
          + "\"secretly\":\"%3$s\"}],\"cz\":[{\"i\":1,\"n\":\"Torbran\",\"secretly\":\"%3$s\"}],"
          + "\"cmd\":[{\"n\":\"Torbran\",\"cast\":1,\"cost\":\"{R}\"}],"
          + "\"cd\":[{\"by\":\"Ben\",\"n\":\"Torbran\",\"d\":3}]},"
          + "{\"name\":\"Ben\",\"life\":17,\"lib\":50,"
          + "\"hand\":[{\"i\":%4$s,\"n\":\"%5$s\"},{\"i\":%1$s,\"n\":\"%2$s\"}],"
          + "\"gy\":[],\"ex\":[],\"bf\":[]}],"
          + "\"stack\":[{\"n\":\"Hired Claw\",\"by\":\"Ben\",\"d\":\"deals 1 damage\"}],"
          + "\"log\":[\"Turn: Turn 6 (Ben)\",\"Add To Stack: %5$s (%4$s) - returned to Hand\"]}";

  private static ObjectNode hidden(Object... of) {
    return (ObjectNode) Games.JSON.readTree(HIDDEN.formatted(of));
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void seenHidesTheRest() {
    ObjectNode one = hidden(111, "Alpha", "Goblin", 222, "Beta");
    ObjectNode two = hidden(333, "Gamma", "Elf", 444, "Delta");
    // For nobody and for a name that is not there, every hand is hidden.
    for (String viewer : List.of("", "Nobody", "ada")) {
      assertEquals(Table.seen(one, viewer).toString(), Table.seen(two, viewer).toString(), viewer);
    }
    // For Ben, Ada's hand, the card in exile and what is chosen in secret are.
    ObjectNode other = hidden(333, "Gamma", "Elf", 222, "Beta");
    other.withArray("players").get(1).withArray("hand").remove(1);
    other.withArray("players").get(1).withArray("hand").addObject().put("i", 111).put("n", "Alpha");
    assertEquals(Table.seen(one, "Ben").toString(), Table.seen(other, "Ben").toString());
    String base =
        "{\"turn\":6,\"phase\":\"MAIN1\",\"active\":\"Ben\",\"at\":2.5,\"nlog\":9,"
            + "\"players\":[{\"name\":\"Ada\",\"life\":19,\"lib\":51,\"hand\":[%s],"
            + "\"gy\":[{\"i\":18,\"n\":\"Hired Claw\"}],"
            + "\"ex\":[{\"i\":0,\"n\":\"\"},{\"i\":5,\"n\":\"Duress\"}],"
            + "\"bf\":[{\"i\":47,\"n\":\"Rockface Village\",\"pt\":\"1/1\",\"l\":1,\"k\":1,"
            + "\"t\":1,\"s\":1,\"lo\":3,\"d\":2,\"c\":\"P1P1\",\"a\":\"Ben\",\"b\":[1]}],"
            + "\"cz\":[{\"i\":1,\"n\":\"Torbran\"}],"
            + "\"cmd\":[{\"n\":\"Torbran\",\"cast\":1,\"cost\":\"{R}\"}],"
            + "\"cd\":[{\"by\":\"Ben\",\"n\":\"Torbran\",\"d\":3}]},"
            + "{\"name\":\"Ben\",\"life\":17,\"lib\":50,\"hand\":[%s],"
            + "\"gy\":[],\"ex\":[],\"bf\":[]}],"
            + "\"stack\":[{\"n\":\"Hired Claw\",\"by\":\"Ben\",\"d\":\"deals 1 damage\"}],"
            + "\"log\":[\"Turn: Turn 6 (Ben)\"]}";
    String back = "{\"i\":0,\"n\":\"\"}";
    String two0 = back + "," + back;
    assertEquals(base.formatted(back, two0), Table.seen(one, "").toString());
    // The viewer's own hand, without what was chosen in secret.
    assertEquals(
        base.formatted("{\"i\":111,\"n\":\"Alpha\"}", two0), Table.seen(one, "Ada").toString());
    assertEquals(
        base.formatted(back, "{\"i\":222,\"n\":\"Beta\"},{\"i\":111,\"n\":\"Alpha\"}"),
        Table.seen(one, "Ben").toString());
    // A field that is not on the list is left out, on a picture, a player and a card.
    ObjectNode more = hidden(111, "Alpha", "Goblin", 222, "Beta");
    more.put("why", "SECRET").put("feed", "SECRET").putObject("cards").put("SECRET", 1);
    for (JsonNode player : more.get("players")) {
      ((ObjectNode) player).put("library", "SECRET");
      for (String zone : List.of("hand", "gy", "ex", "bf", "cz")) {
        for (JsonNode card : player.path(zone)) {
          ((ObjectNode) card).put("top", "SECRET");
        }
      }
    }
    for (String viewer : List.of("", "Ada", "Ben")) {
      assertEquals(Table.seen(one, viewer), Table.seen(more, viewer), viewer);
    }
    // What has another shape than a card or a player is not copied.
    ObjectNode odd =
        (ObjectNode)
            Games.JSON.readTree(
                "{\"players\":[\"SECRET\",{\"name\":\"Ben\",\"hand\":\"SECRET\","
                    + "\"gy\":[\"SECRET\"],\"cz\":{\"n\":\"SECRET\"}}],"
                    + "\"log\":[{\"x\":\"SECRET\"}]}");
    assertEquals(
        "{\"players\":[{\"name\":\"Ben\",\"gy\":[]}],\"log\":[]}",
        Table.seen(odd, "Ada").toString());
    assertEquals(
        "{}",
        Table.seen(
                (ObjectNode) Games.JSON.readTree("{\"players\":\"SECRET\",\"log\":\"SECRET\"}"), "")
            .toString());
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void manaOfALandIsPassedOn() {
    // A picture that says it of a card in every zone, which Duel never does off the battlefield.
    String cards = "[{\"i\":%d,\"n\":\"Gloomlake Verge\",\"m\":\"U\",\"mo\":\"B\"}]";
    StringBuilder players = new StringBuilder();
    int i = 0;
    for (String name : List.of("Ada", "Ben")) {
      players.append(i == 0 ? "" : ",").append("{\"name\":\"").append(name).append('"');
      for (String zone : List.of("hand", "gy", "ex", "bf", "cz")) {
        players.append(",\"").append(zone).append("\":").append(cards.formatted(++i));
      }
      players.append('}');
    }
    ObjectNode picture =
        (ObjectNode) Games.JSON.readTree("{\"players\":[" + players + "]}");
    for (String viewer : List.of("Ada", "Ben", "")) {
      for (JsonNode player : Table.seen(picture, viewer).path("players")) {
        JsonNode field = player.path("bf").get(0);
        assertEquals("U", field.path("m").asString(""), viewer);
        assertEquals("B", field.path("mo").asString(""), viewer);
        for (String zone : List.of("hand", "gy", "ex", "cz")) {
          JsonNode card = player.path(zone).get(0);
          assertFalse(card.has("m") || card.has("mo"), viewer + " " + zone + " " + card);
        }
      }
    }
  }

  /** What was chosen for a card (spec 095): of a permanent all may see it, elsewhere nobody. */
  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void chosenThingsReachThePage() {
    String card =
        "{\"i\":%d,\"n\":\"%s\",\"ct\":\"%<sType\",\"cn\":\"%<sName\",\"cc\":\"WU\","
            + "\"other\":\"SECRET\"}";
    String player =
        "{\"name\":\"%s\",\"hand\":[%s],\"gy\":[%s],\"ex\":[%s],\"bf\":[%s],\"cz\":[%s]}";
    List<String> players = new ArrayList<>();
    for (String name : List.of("Ada", "Ben")) {
      List<String> zones =
          Stream.of("hand", "gy", "ex", "bf", "cz")
              .map(zone -> card.formatted(1, name + zone))
              .toList();
      players.add(player.formatted(Stream.concat(Stream.of(name), zones.stream()).toArray()));
    }
    ObjectNode picture =
        (ObjectNode) Games.JSON.readTree("{\"players\":[%s]}".formatted(String.join(",", players)));
    for (String viewer : List.of("Ada", "Ben", "")) {
      ObjectNode seen = Table.seen(picture, viewer);
      for (int seat = 0; seat < 2; seat++) {
        String name = seat == 0 ? "Ada" : "Ben";
        JsonNode field = seen.get("players").get(seat).at("/bf/0");
        assertEquals(name + "bfType", field.path("ct").asString(""), viewer);
        assertEquals(name + "bfName", field.path("cn").asString(""), viewer);
        assertEquals("WU", field.path("cc").asString(""), viewer);
        for (String zone : List.of("hand", "gy", "ex", "cz")) {
          for (String chosen : List.of("ct", "cn", "cc")) {
            assertFalse(
                seen.get("players").get(seat).at("/" + zone + "/0").has(chosen), viewer + zone);
          }
        }
      }
      assertFalse(seen.toString().contains("SECRET"), viewer);
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void whatWasCounteredIsPassedOn() throws Exception {
    String countered = "[{\"n\":\"Shock\",\"by\":\"Ben\",\"ability\":true,\"top\":\"SECRET\"}]";
    String chose = "[{\"n\":\"\",\"by\":\"Ada\",\"mo\":[\"Draw a card.\"],\"top\":\"SECRET\"}]";
    ObjectNode picture = PersonTest.object(PersonTest.EARLY);
    picture.set("countered", Games.JSON.readTree(countered));
    picture.set("chose", Games.JSON.readTree(chose));
    picture.put("feed", "SECRET");
    String told = "[{\"n\":\"Shock\",\"by\":\"Ben\",\"ability\":true}]";
    String modes = "[{\"n\":\"\",\"by\":\"Ada\",\"mo\":[\"Draw a card.\"]}]";
    for (String viewer : List.of("", "Ada", "Ben")) {
      ObjectNode seen = Table.seen(picture, viewer);
      assertEquals(Games.JSON.readTree(told), seen.get("countered"), viewer);
      assertEquals(Games.JSON.readTree(modes), seen.get("chose"), viewer);
      assertFalse(seen.toString().contains("SECRET"), viewer);
    }
    // In a game: both kinds reach the seat and who watches. The coach is asked without them.
    ObjectNode view = PersonTest.object(PersonTest.PRIORITY);
    // A question with something to choose, so that the coach is asked.
    ObjectNode question = view.putObject("question").put("kind", "priority").put("title", "Act");
    question.put("min", 1).put("max", 1);
    for (String id : List.of("#0", "pass", "next")) {
      question.withArray("choices").addObject().put("id", id).put("kind", "cast").put("label", id);
    }
    ArrayNode said = view.putArray("said");
    for (String kind : List.of("log", "countered", "chose")) {
      said.addObject().put("kind", kind).put("text", kind.equals("log") ? "Turn: x" : "Ben Shock");
    }
    Path folder = PersonTest.asks(temp.resolve("news"), view.toString());
    CoachTest.standIn(folder);
    // A picture that differs from the one before only in one of these is kept too.
    ObjectNode same = picture.deepCopy();
    same.remove("countered");
    same.remove("chose");
    ObjectNode one = picture.deepCopy();
    one.remove("chose");
    ObjectNode other = picture.deepCopy();
    other.remove("countered");
    tell(folder, "pictures", same + "\n" + one + "\n" + other + "\n");
    Table table =
        PersonTest.table(folder, "me", "ai")
            .with(new Pilots(folder, "http://127.0.0.1:9"), Map.of(), 1, true)
            .coach(CoachTest.LOCAL);
    ExecutorService pool = Executors.newCachedThreadPool();
    try (PersonTest.Game game =
        new PersonTest.Game(folder, table, pool, pool.submit(() -> play(table, folder)))) {
      game.waitFor(1);
      for (String as : List.of("Ada", "")) {
        until(
            "the three pictures for " + as,
            () -> table.shown("live", 0, 0, as, 0).get("frames").size() == 3);
        JsonNode frames = table.shown("live", 0, 0, as, 0).get("frames");
        assertEquals(Games.JSON.readTree(told), frames.get(1).get("countered"), as);
        assertEquals(Games.JSON.readTree(modes), frames.get(2).get("chose"), as);
      }
      assertEquals(said, game.seat().get("view").get("said"));
      until(
          "the coach is asked",
          () -> {
            try {
              return CoachTest.runs(folder).stream()
                  .anyMatch(r -> r.get("what").asString().equals("ask"));
            } catch (IOException e) {
              throw new UncheckedIOException(e);
            }
          });
      for (JsonNode run : CoachTest.runs(folder)) {
        if (run.get("what").asString().equals("ask")) {
          JsonNode asked = Games.JSON.readTree(run.get("stdin").asString()).path("view");
          assertEquals(1, asked.path("said").size(), asked.toString());
          assertEquals("log", asked.path("said").get(0).path("kind").asString(""));
        }
      }
    }
  }

  @Test
  void aCounteredAbilityIsPlacedByAFixedText() {
    String cast = "Add To Stack: Ben cast Disallow targeting [Ada's ability]";
    String disallow = "Resolve Stack: Disallow (5) - Counter Sedgemoor Witch (164)'s ability.";
    String ward =
        "Resolve Stack: Ward\u2014Pay 3 life. (Whenever this permanent becomes the target of a"
            + " spell or ability an opponent controls, counter it unless that player pays 3 life.)"
            + " [Source: Cryptic Command (19), Target: Sedgemoor Witch (151)]";
    String spell = "Resolve Stack: Counterspell (9) - Counter Llanowar Elves (153).";
    String draw = "Resolve Stack: Opt (3) - Scry 1. Draw a card.";
    String attack = "Combat: Ben assigned Bear (1) to attack Ada.";
    ObjectNode picture = PersonTest.object(PersonTest.EARLY);
    ArrayNode log = picture.putArray("log");
    List.of(cast, disallow, ward, spell, draw, attack).forEach(log::add);
    String text = "Resolve Stack: An ability is countered.";
    // Ada, Ben, who may be a friend, and who watches.
    for (String viewer : List.of("Ada", "Ben", "")) {
      picture.remove("countered");
      assertEquals(List.of(cast, attack), lines(Table.seen(picture, viewer)), viewer);
      // A countered spell has its line from Forge.
      picture.putArray("countered").addObject().put("n", "Llanowar Elves").put("by", "Ada");
      assertEquals(List.of(cast, attack), lines(Table.seen(picture, viewer)), viewer);
      picture
          .withArray("countered")
          .addObject()
          .put("n", "Witch")
          .put("by", "Ada")
          .put("ability", true);
      ObjectNode seen = Table.seen(picture, viewer);
      assertEquals(List.of(cast, text, text, attack), lines(seen), viewer);
      assertFalse(seen.toString().contains("Disallow (5)"), viewer);
      assertFalse(seen.toString().contains("Cryptic Command (19)"), viewer);
    }
  }

  private static List<String> lines(ObjectNode seen) {
    return seen.get("log").valueStream().map(JsonNode::asString).toList();
  }

  @Test
  void theCoachReadsWhatItReadBefore() {
    String unblocked = "{\"kind\":\"log\",\"text\":\"Combat: x\",\"zone\":\"unblocked\"}";
    String log = "{\"kind\":\"log\",\"text\":\"Turn: x\",\"zone\":\"\"}";
    String view = "{\"question\":{\"title\":\"%s\"},\"said\":[%s]}";
    String news =
        "{\"kind\":\"countered\",\"text\":\"Ben Shock\"},{\"kind\":\"chose\",\"text\":\"x\"}";
    for (List<String> title :
        List.of(
            List.of(
                "Pay {2} for Tolarian Terror: ? If not, your Shock is countered.",
                "Pay {2} for Tolarian Terror: ?"),
            List.of(
                "Pay Pay 3 life for Sedgemoor Witch: ? If not, your ability of Deceit is"
                    + " countered.",
                "Pay Pay 3 life for Sedgemoor Witch: ?"),
            List.of(
                "Pay {2} for a face-down card: ? If not, your Shock is countered.",
                "Pay {2} for : ?"),
            List.of("Pay {1} for Rhystic Study: ?", "Pay {1} for Rhystic Study: ?"))) {
      ObjectNode shown =
          PersonTest.object(
              view.formatted(title.get(0), String.join(",", log, unblocked, news)));
      ObjectNode before = PersonTest.object(view.formatted(title.get(1), log));
      assertEquals(before, Table.forCoach(shown));
      // The person's own view keeps all of it.
      assertEquals(4, shown.get("said").size());
    }
  }

  /** A question with these cards of a library to choose from, as SeatView writes them. */
  private static String offers(String... names) {
    ObjectNode view = PersonTest.object(PersonTest.KEEP);
    ObjectNode question = view.putObject("question");
    question.put("kind", "choose").put("title", "Put into GRAVEYARD (rest stays on top)");
    question.put("min", 0).put("max", names.length);
    ArrayNode choices = question.putArray("choices");
    ObjectNode cards = view.putObject("cards");
    for (String name : names) {
      String id = "#" + choices.size();
      ObjectNode choice = choices.addObject().put("id", id).put("kind", "card");
      choice.put("label", name).putObject("card").put("id", 900).put("name", name);
      cards.putObject(name).put("type", "Land").put("text", "Text of " + name).put("colors", "C");
    }
    return view.toString();
  }

  /**
   * Two people, of whom `asked` is asked to choose from these cards and then something else: what
   * each of the three is told before, during and after, with what the app names its pictures by.
   */
  private Map<String, List<ObjectNode>> choosing(String into, int friend, int asked, String card)
      throws Exception {
    List<String> names = List.of("Ada", "Ben");
    String picture = referees(1, "", "", "", "", "", "Plains", "", "", "", "");
    String later = referees(2, "", "", "", "", "", "Plains", "", "", "", "");
    Path folder = PersonTest.asks(temp.resolve(into), offers(card));
    tell(folder, "views-" + names.get(asked), offers(card) + "\n" + knows("Plains") + "\n");
    tell(folder, "views-" + names.get(1 - asked), "HANG\n");
    tell(folder, "pictures", picture + "\n");
    Table table =
        new Table(
            folder,
            1,
            new Table.Player("Ada", friend == 0 ? "friend" : "me", "red"),
            new Table.Player("Ben", friend == 1 ? "friend" : "me", "auras"),
            null);
    Map<String, List<ObjectNode>> all = new LinkedHashMap<>();
    ExecutorService pool = Executors.newCachedThreadPool();
    var net = new PicturesTest.Scryfall();
    try (var game =
            new PersonTest.Game(folder, table, pool, pool.submit(() -> play(table, folder)));
        Pictures pictures = new Pictures(folder, net, net.time, 0)) {
      Runnable take =
          () -> {
            Map<String, ObjectNode> answers = new LinkedHashMap<>();
            answers.put("friend", table.shownToFriend(0, 0));
            answers.put("own", table.shown("live", 0, 0, names.get(1 - friend), 0));
            answers.put("nobody", table.shown("live", 0, 0, "", 0));
            answers.forEach(
                (who, answer) -> {
                  pictures.name(answer);
                  all.computeIfAbsent(who, k -> new ArrayList<>()).add(answer);
                });
          };
      Supplier<ObjectNode> mine =
          () ->
              asked == friend
                  ? table.shownToFriend(0, 0)
                  : table.shown("live", 0, 0, names.get(asked), 0);
      for (int question = 1; question <= 2; question++) {
        int number = question;
        until(
            "question " + question,
            () -> mine.get() != null && mine.get().at("/seat/decision").asInt() == number);
        take.run();
        if (question == 1) {
          assertEquals(
              "",
              asked == friend
                  ? table.answerFriend(1, "#0")
                  : table.answer(names.get(asked), game.id(), 1, "#0"));
          tell(folder, "now", later);
        }
      }
    }
    return all;
  }

  /** What the page sends for surveil and scry: the cards that go away, none, some or all. */
  @Test
  void theAnswersOfTwoPilesAreTaken() {
    JsonNode question = PersonTest.object(offers("Opt", "Shock")).get("question");
    for (String answer : List.of("none", "#0", "#1", "#0;#1", "#1;#0")) {
      assertTrue(Person.fits(question, answer), answer);
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void onlyTheAskedPlayerGetsTheCards() throws Exception {
    // The other player's card texts, and nobody's, are not there before the question either.
    for (int friend = 0; friend < 2; friend++) {
      for (int asked = 0; asked < 2; asked++) {
        String card = "Zyzzyva Secret " + friend + asked;
        Map<String, List<ObjectNode>> all =
            choosing("choosing" + friend + asked, friend, asked, card);
        String mine = asked == friend ? "friend" : "own";
        for (var each : all.entrySet()) {
          for (ObjectNode answer : each.getValue()) {
            if (each.getKey().equals(mine)) {
              assertEquals(
                  "Text of " + card, answer.get("cards").path(card).path("text").asString(""));
            } else {
              // Neither the name nor the text, and so no address of a picture either.
              assertFalse(answer.toString().contains(card), each.getKey() + " " + answer);
              assertFalse(answer.get("cards").has(card), each.getKey());
              assertFalse(answer.path("pictures").has(card), each.getKey());
            }
          }
        }
        assertTrue(all.get(mine).get(0).path("pictures").has(card) || asked == friend);
      }
    }
  }

  /** `on` and `now` as Duel writes them, on the cards of the picture of a game. */
  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void whatACardIsReachesThePage() {
    String now =
        "{\"as\":\"Emeritus of Ideation\",\"type\":\"Creature - Human Wizard Spider Hero\","
            + "\"text\":\"Flying, ward {2}\\nThis creature enters prepared.\"}";
    String spell =
        "{\"as\":\"\",\"type\":\"Instant\",\"text\":\"Target player draws three cards.\"}";
    String picture =
        "{\"players\":[{\"name\":\"Ada\",\"hand\":[{\"i\":2,\"n\":\"Alpha\",\"now\":%1$s}],"
            + "\"gy\":[],\"ex\":[{\"i\":7,\"n\":\"Superior Spider-Man\",\"now\":%2$s},"
            + "{\"i\":8,\"n\":\"\",\"now\":%2$s}],"
            + "\"bf\":[{\"i\":6,\"n\":\"Superior Spider-Man\",\"pt\":\"4/4\",\"now\":%1$s},"
            + "{\"i\":9,\"n\":\"Ethereal Armor\",\"on\":6,\"onPlayer\":\"Ben\"}]},"
            + "{\"name\":\"Ben\",\"hand\":[{\"i\":3,\"n\":\"Beta\",\"on\":6,\"now\":%1$s}],"
            + "\"gy\":[],\"ex\":[],\"bf\":[]}]}";
    ObjectNode one = (ObjectNode) Games.JSON.readTree(picture.formatted(now, spell));
    // What is not on the list does not reach the page from inside `now` either.
    // Every name that a card has anywhere: none of them may come with it.
    StringBuilder more = new StringBuilder(now.substring(0, now.length() - 1));
    for (String field :
        List.of(
            "i", "id", "n", "name", "h", "ct", "under", "faceDown", "printed", "from", "of", "cost",
            "col", "pt", "on", "now", "owner", "hand", "attachedTo")) {
      more.append(",\"").append(field).append("\":\"SECRET\"");
    }
    more.append('}');
    ObjectNode other = (ObjectNode) Games.JSON.readTree(picture.formatted(more, spell));
    // The owner's page, the friend's, and nobody's.
    for (String viewer : List.of("Ada", "Ben", "")) {
      ObjectNode seen = Table.seen(one, viewer);
      assertEquals(seen, Table.seen(other, viewer), viewer);
      JsonNode ada = seen.get("players").get(0);
      assertEquals(Games.JSON.readTree(now), ada.at("/bf/0/now"), viewer);
      assertEquals(
          "{\"i\":9,\"n\":\"Ethereal Armor\",\"on\":6}", ada.at("/bf/1").toString(), viewer);
      assertEquals(Games.JSON.readTree(spell), ada.at("/ex/0/now"), viewer);
      // A card that lies face down, and a hand that is not the viewer's, say nothing.
      assertEquals("{\"i\":0,\"n\":\"\"}", ada.at("/ex/1").toString(), viewer);
      String hand = viewer.equals("Ada") ? "Beta" : "Alpha";
      assertFalse(seen.toString().contains("\"" + hand + "\""), viewer);
      assertEquals(
          viewer.equals("Ada") ? 1 : 0, ada.get("hand").findValues("now").size(), viewer);
      assertEquals(
          viewer.equals("Ben") ? 1 : 0,
          seen.get("players").get(1).get("hand").findValues("now").size(),
          viewer);
    }
    // A `now` that is no object does not get through at all.
    for (String odd : List.of("\"SECRET\"", "[\"SECRET\"]")) {
      ObjectNode strange = (ObjectNode) Games.JSON.readTree(picture.formatted(odd, odd));
      assertFalse(Table.seen(strange, "Ada").toString().contains("SECRET"), odd);
    }
  }

  /** One line of each open kind and each form of Zone Change. */
  private static final List<String> OPEN =
      List.of(
          "Turn: Turn 1 (Ada)",
          "Mulligan: Ada has kept a hand of 7 cards",
          "Land: Ada played Rockface Village (47)",
          "Combat: Ben didn't block Hired Claw (18).",
          "Discard: Ben discards Duress (5).",
          "Life: Life: Ben 20 > 19",
          "Damage: Hired Claw (18) deals 2 combat damage to Ben.",
          "Add To Stack: Ada cast Hired Claw",
          "Add To Stack: Ben activated Rockface Village targeting [Hired Claw (18)]",
          "Add To Stack: Ben triggered Hired Claw targeting [Ada]",
          "Add To Stack: Ben cast Three Steps Ahead\n• Counter target spell.",
          "Zone Change: Hired Claw (18) was put into Graveyard from Battlefield.",
          "Zone Change: Spider Token (124) was put into Exile from Battlefield.",
          "Zone Change: Ada milled Mountain (8), Duress (9) and Opt (10).",
          "Zone Change: Ben milled Chandra, Torch of Defiance (6).",
          "Zone Change: Send countered spell to Graveyard",
          "Zone Change: Send countered spell to Exile",
          "Zone Change: Torbran (1) has moved from Command Zone to Ada's hand.");

  private static final List<String> SHUT =
      List.of(
          "Zone Change: Duress (9) was put into Hand from Battlefield.",
          "Zone Change: Duress (9) was put into Library from Battlefield.",
          "Zone Change: Duress (9) was put into Hand from Library.",
          "Zone Change: Duress (9) was put into Library from Hand.",
          "Zone Change: Duress (9) was put into Graveyard from Hand.",
          "Zone Change: Ada milled Mountain (8) and Duress (9) (to Exile).",
          "Zone Change: Ada milled Mountain (8) and Duress (9) (Exile).",
          "Zone Change: Ada milled Mountain (8) and Duress (9). (Exile)",
          "Zone Change: Duress (9) has moved from Library to Ada's hand.",
          "Zone Change: Duress (9) has moved from Command Zone to Ada's library.",
          "Zone Change: Send countered spell to Ben's hand, Duress (9)",
          "Zone Change: Ben draws Duress (9).",
          "Zone Change: Duress (9) was put into Graveyard from Battlefield. Ben draws Opt (10).",
          "Zone Change: Duress (9) was put into Graveyard from Battlefield.\nBen draws Opt (10).",
          "Add To Stack: Three Steps Ahead (55) - returned to Hand (could not be put on the stack)",
          "Add To Stack: Duress (9) - [AI did not cast, no legal targets] - x",
          "Add To Stack: Duress (9) cast",
          "Add To Stack: Duress cast",
          "Resolve Stack: Hired Claw - Creature 1 / 2",
          "Turns: x",
          "Ada didn't block Duress (9).",
          "");

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void logNamesNoHiddenCard() throws Exception {
    for (String line : OPEN) {
      assertTrue(Table.open(line), line);
    }
    for (String line : SHUT) {
      assertFalse(Table.open(line), line);
    }
    // The words of a card's text are not a player who casts.
    assertFalse(
        Table.open(
            "Add To Stack: Shock (5) - [AI did not cast, no legal targets] - Whenever you cast a"
                + " spell"));
    assertFalse(Table.open("Add To Stack: cast Duress"));
    // An entry of more than one line is not one of the forms because its last line is.
    assertFalse(
        Table.open(
            "Zone Change: Duress (9) was put into Hand from Library.\n"
                + "Opt (3) was put into Graveyard from Battlefield."));
    // The same for the pictures of /game and for what the seat was told.
    List<String> all = new ArrayList<>(OPEN);
    all.addAll(SHUT);
    ObjectNode view = PersonTest.object(PersonTest.PRIORITY);
    ArrayNode said = view.putArray("said");
    ObjectNode picture = PersonTest.object(PersonTest.EARLY);
    ArrayNode log = picture.putArray("log");
    for (String line : all) {
      said.addObject().put("kind", "log").put("text", line);
      log.add(line);
    }
    picture.put("nlog", all.size());
    Path folder = PersonTest.asks(temp.resolve("log"), view.toString());
    tell(folder, "pictures", picture + "\n");
    try (PersonTest.Game game = PersonTest.play(folder)) {
      game.waitFor(1);
      for (String as : List.of("Ada", "")) {
        ObjectNode shown = game.table().shown("live", 0, 0, as, 0);
        assertEquals(Games.JSON.valueToTree(OPEN), shown.get("frames").get(0).get("log"), as);
      }
      List<String> told = new ArrayList<>();
      for (JsonNode each : game.seat().get("view").get("said")) {
        told.add(each.get("text").asString());
      }
      assertEquals(OPEN, told);
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void cardTextsAreThoseOfTheSeatsView() throws Exception {
    String picture =
        "{\"turn\":%d,\"phase\":\"MAIN1\",\"active\":\"Ben\",\"nlog\":0,\"log\":[],"
            + "\"stack\":[{\"n\":\"Fire // Ice\",\"by\":\"Ben\",\"d\":\"\"}],"
            + "\"players\":[{\"name\":\"Ada\",\"hand\":[],\"gy\":[{\"i\":5,\"n\":\"Jace\"}],"
            + "\"ex\":[],\"bf\":[{\"i\":1,\"n\":\"Passage\"},{\"i\":2,\"n\":\"Goblin Token\"}]},"
            + "{\"name\":\"Ben\",\"hand\":[],\"gy\":[],\"ex\":[{\"i\":3,\"n\":\"\"}],"
            + "\"bf\":[{\"i\":4,\"n\":\"Bear\"}]}],"
            // None of what the referee says is used.
            + "\"cards\":{\"Passage\":{\"type\":\"%s\"},\"Jace\":{},\"Bear\":{},\"\":{}}}";
    // As SeatView writes them: what is empty is left out.
    ObjectNode view = PersonTest.object(PersonTest.KEEP);
    view.set(
        "cards",
        PersonTest.object(
            "{\"Passage\":{\"type\":\"Land\",\"text\":\"As this enters.\",\"colors\":\"C\"},"
                + "\"Goblin Token\":{\"type\":\"Creature - Goblin\",\"colors\":\"R\"},"
                + "\"Bear\":{\"cost\":\"{1}{G}\",\"type\":\"Creature - Bear\",\"colors\":\"G\"},"
                + "\"Jace\":{\"cost\":\"{2}{U}{U}\",\"type\":\"Legendary Planeswalker - Jace\","
                + "\"text\":\"[+2]: Look.\",\"colors\":\"U\"},"
                + "\"Fire // Ice\":{\"cost\":\"{1}{R} // {1}{U}\",\"type\":\"Instant\","
                + "\"text\":\"Two.\",\"colors\":\"UR\"},"
                + "\"Unseen\":{\"type\":\"Instant\",\"colors\":\"U\"}}"));
    Path folder = PersonTest.asks(temp.resolve("texts"), view.toString());
    tell(folder, "pictures", picture.formatted(1, "Land - Island") + "\n");
    try (PersonTest.Game game = PersonTest.play(folder)) {
      game.waitFor(1);
      JsonNode cards =
          Games.JSON.readTree(
              "{\"Jace\":{\"cost\":\"{2}{U}{U}\",\"type\":\"Legendary Planeswalker - Jace\","
                  + "\"text\":\"[+2]: Look.\",\"col\":\"U\"},"
                  + "\"Passage\":{\"cost\":\"\",\"type\":\"Land\",\"text\":\"As this enters.\","
                  + "\"col\":\"C\"},"
                  + "\"Goblin Token\":{\"cost\":\"\",\"type\":\"Creature - Goblin\",\"text\":\"\","
                  + "\"col\":\"R\"},"
                  + "\"Bear\":{\"cost\":\"{1}{G}\",\"type\":\"Creature - Bear\",\"text\":\"\","
                  + "\"col\":\"G\"},"
                  + "\"Fire // Ice\":{\"cost\":\"{1}{R} // {1}{U}\",\"type\":\"Instant\","
                  + "\"text\":\"Two.\",\"col\":\"UR\"}}");
      assertEquals(cards, game.shown().get("cards"));
      // The fields come in the referee's order.
      assertEquals(
          "[cost, type, text, col]",
          List.copyOf(game.shown().get("cards").get("Bear").propertyNames()).toString());
      // What is handed out is a copy.
      ((ObjectNode) game.shown().get("cards").get("Bear")).removeAll();
      ((ObjectNode) game.shown().get("cards")).remove("Jace");
      assertEquals(cards, game.shown().get("cards"));
      // A later picture, without a question, changes nothing.
      tell(folder, "now", picture.formatted(2, "Land - Swamp"));
      until("the second picture", () -> game.shown().get("frames").size() == 2);
      assertEquals(cards, game.shown().get("cards"));
    }
  }

  /**
   * A picture as the referee's: its card texts are those of the cards in the zones, the hidden
   * hands too, and never of the stack. There is one for each name, of the first card with it, with
   * the type it has there: a Passage on the battlefield has taken a type. `zones` are the cards of
   * the hand, graveyard, exile and battlefield, of Ada and then of Ben.
   */
  private static String referees(int turn, String secret, String stack, String... zones) {
    ObjectNode picture = Games.JSON.createObjectNode().put("turn", turn).put("phase", "MAIN1");
    picture.put("active", "Ben").put("nlog", turn);
    picture
        .putArray("log")
        .add("Zone Change: " + secret + " was put into Hand from Library.")
        .add("Turn: Turn " + turn + " (Ben)");
    ObjectNode texts = Games.JSON.createObjectNode();
    ArrayNode players = picture.putArray("players");
    List<String> where = List.of("hand", "gy", "ex", "bf");
    for (int seat = 0; seat < 2; seat++) {
      ObjectNode player = players.addObject().put("name", seat == 0 ? "Ada" : "Ben");
      player.put("life", 20).put("lib", 40);
      for (int z = 0; z < where.size(); z++) {
        ArrayNode zone = player.putArray(where.get(z));
        for (String card : zones[seat * 4 + z].split(",")) {
          if (card.isEmpty()) {
            continue;
          }
          ObjectNode one = zone.addObject().put("i", card.length()).put("n", card);
          boolean entered = where.get(z).equals("bf");
          if (entered) {
            one.put("secretly", secret);
          }
          if (!texts.has(card)) {
            texts
                .putObject(card)
                .put("cost", "")
                .put("type", entered && card.equals("Passage") ? "Land - Island" : "Land")
                .put("text", "Text of " + card)
                .put("col", "C");
          }
        }
      }
    }
    ArrayNode spells = picture.putArray("stack");
    if (!stack.isEmpty()) {
      spells.addObject().put("n", stack).put("by", "Ben").put("d", stack);
    }
    picture.set("cards", texts);
    return picture.toString();
  }

  /** The zones of referees(), with those of the seat that the person has first. */
  private static String[] seats(boolean adaSits, String[] mine, String[] theirs) {
    return Stream.concat(
            Arrays.stream(adaSits ? mine : theirs), Arrays.stream(adaSits ? theirs : mine))
        .toArray(String[]::new);
  }

  /** A question, with the printed texts of these cards. */
  private static String knows(String... names) {
    ObjectNode view = PersonTest.object(PersonTest.KEEP);
    ObjectNode cards = view.putObject("cards");
    for (String name : names) {
      cards.putObject(name).put("type", "Land").put("text", "Text of " + name).put("colors", "C");
    }
    return view.toString();
  }

  /**
   * Everything /game says during a game, to each seat and to nobody, picture for picture. Picture i
   * comes with the question views.get(i), or without one if that is null.
   */
  private Map<String, List<String>> answers(
      String folder, boolean adaSits, List<String> views, List<String> pictures) throws Exception {
    String[] asked = views.stream().filter(Objects::nonNull).toArray(String[]::new);
    Path made = PersonTest.asks(temp.resolve(folder), asked);
    tell(made, "pictures", pictures.get(0) + "\n");
    String me = adaSits ? "Ada" : "Ben";
    Map<String, List<String>> all = new LinkedHashMap<>();
    try (PersonTest.Game game =
        PersonTest.play(made, adaSits ? "me" : "ai", adaSits ? "ai" : "me")) {
      int questions = 0;
      for (int i = 0; i < pictures.size(); i++) {
        if (i > 0) {
          tell(made, "now", pictures.get(i));
        }
        int count = i + 1;
        until("picture " + count, () -> frames(game) == count);
        if (views.get(i) != null) {
          if (questions > 0) {
            assertEquals("", game.table().answer(me, game.id(), questions, "#0"));
          }
          int question = ++questions;
          until(
              "question " + question,
              () ->
                  game.table().shown("live", 0, 0, me, 0).path("seat").path("decision").asInt()
                      == question);
        }
        for (String as : List.of("Ada", "Ben", "")) {
          String answer = Games.JSON.writeValueAsString(game.table().shown("live", 0, 0, as, 0));
          all.computeIfAbsent(as, k -> new ArrayList<>())
              .add(answer.replace(game.id(), "ID").replaceAll("\"at\":[0-9.]+", "\"at\":0"));
        }
      }
    }
    return all;
  }

  private static int frames(PersonTest.Game game) {
    ObjectNode shown = game.table().shown("live", 0, 0);
    return shown == null ? 0 : shown.get("frames").size();
  }

  private static JsonNode cards(String answer) {
    return Games.JSON.readTree(answer).get("cards");
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void cardTextsSayNothingOfAHiddenHand() throws Exception {
    for (boolean adaSits : new boolean[] {true, false}) {
      String hidden = adaSits ? "Ben" : "Ada";
      String me = adaSits ? "Ada" : "Ben";
      String question = knows("Mountain", "Plains", "Island", "Bolt", "Passage", "Dragon");
      List<String> views = List.of(question, question, question, question);
      List<Map<String, List<String>>> runs = new ArrayList<>();
      // In the first run the hidden hand holds what is cast and copied later, and a second Passage.
      // In the second it holds none of them: the spell is drawn and cast between two pictures.
      for (String[] held :
          new String[][] {{"Bolt", "Dragon", "Passage"}, {"Opt", "Duress", "Shock"}}) {
        String secret = hidden + " " + held[0];
        String[] mine = {"Mountain", "", "", "Plains"};
        String two = held[1] + "," + held[2];
        String[] last = {"Mountain", "", "", "Plains,Dragon"};
        runs.add(
            answers(
                hidden + held[0],
                adaSits,
                views,
                List.of(
                    referees(
                        1,
                        secret,
                        "",
                        seats(
                            adaSits,
                            mine,
                            new String[] {String.join(",", held), "", "", "Island"})),
                    referees(
                        2,
                        secret,
                        "Bolt",
                        seats(adaSits, mine, new String[] {two, "", "", "Island"})),
                    // A Passage enters and takes a type.
                    referees(
                        3,
                        secret,
                        "",
                        seats(adaSits, mine, new String[] {two, "Bolt", "", "Island,Passage"})),
                    // A card of the person comes in as a copy of one that may be held.
                    referees(
                        4,
                        secret,
                        "",
                        seats(adaSits, last, new String[] {two, "Bolt", "", "Island,Passage"})))));
      }
      assertEquals(runs.get(0), runs.get(1), hidden);
      for (String as : List.of(me, "")) {
        // On the stack, and never seen before.
        assertEquals(
            "{\"cost\":\"\",\"type\":\"Land\",\"text\":\"Text of Bolt\",\"col\":\"C\"}",
            cards(runs.get(1).get(as).get(1)).path("Bolt").toString(),
            as);
        assertEquals(
            "Land", cards(runs.get(1).get(as).get(2)).path("Passage").path("type").asString());
      }
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void cardTextsForNobodySayNothingOfThePersonsHand() throws Exception {
    for (boolean adaSits : new boolean[] {true, false}) {
      String me = adaSits ? "Ada" : "Ben";
      List<Map<String, List<String>>> runs = new ArrayList<>();
      for (String held : new String[] {"Bolt", "Shock"}) {
        String[] mine = {held, "", "", ""};
        String[] none = {"", "", "", ""};
        String[] shown = {"", "Bolt", "", ""};
        String question = knows(held, "Bolt");
        // The person has the text of Bolt in their view only while they hold it, or it is public.
        String own = knows(held);
        runs.add(
            answers(
                me + held,
                adaSits,
                Arrays.asList(own, null, own, question),
                List.of(
                    referees(1, "", "", seats(adaSits, mine, none)),
                    // Bolt comes and goes between two questions.
                    referees(2, "", "", seats(adaSits, mine, shown)),
                    referees(3, "", "", seats(adaSits, mine, none)),
                    referees(4, "", "", seats(adaSits, mine, shown)))));
      }
      assertEquals(runs.get(0).get(""), runs.get(1).get(""), me);
      assertEquals("{}", cards(runs.get(0).get("").get(2)).toString());
      assertTrue(cards(runs.get(0).get("").get(3)).has("Bolt"));
      // The person has the text of the card they held.
      assertTrue(cards(runs.get(0).get(me).get(0)).has("Bolt"));
    }
  }

  /** The referee may take the text of a name from a hidden card, which is as printed. */
  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void aPictureDoesNotDescribeWhatAHiddenCardCouldChange() throws Exception {
    for (boolean adaSits : new boolean[] {true, false}) {
      String me = adaSits ? "Ada" : "Ben";
      List<Map<String, List<String>>> runs = new ArrayList<>();
      for (String held : new String[] {"Passage", "Opt"}) {
        // The Passage of the person has taken a type, and one in the other hand has not.
        String[] mine = {"Mountain,Passage", "Duress", "", "Passage,Plains"};
        String[] theirs = {held, "", "", ""};
        String picture = referees(1, "", "", seats(adaSits, mine, theirs));
        runs.add(answers(me + "on" + held, adaSits, List.of(knows()), List.of(picture)));
      }
      assertEquals(runs.get(0), runs.get(1), me);
      JsonNode cards = cards(runs.get(0).get(me).get(0));
      // Passage and Plains are on a battlefield, which leaves them to a question.
      String told = List.copyOf(((ObjectNode) cards).propertyNames()).toString();
      assertEquals("[Mountain, Duress]", told, me);
      assertEquals("{}", cards(runs.get(0).get("").get(0)).toString());
    }
  }

  /**
   * Before a question that describes them, a player has no text of the other side's cards, and none
   * of an own card whose name is on the other side's battlefield.
   */
  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void aPictureBringsNothingFromTheOtherSide() throws Exception {
    for (boolean adaSits : new boolean[] {true, false}) {
      String me = adaSits ? "Ada" : "Ben";
      String[] mine = {"Mountain,Passage", "Duress", "", ""};
      String[] theirs = {"Bolt", "Opt", "Shock", "Dragon,Passage"};
      String picture = referees(1, "", "", seats(adaSits, mine, theirs));
      Map<String, List<String>> run =
          answers("side" + me, adaSits, List.of(knows()), List.of(picture));
      ObjectNode cards = (ObjectNode) cards(run.get(me).get(0));
      assertEquals("[Mountain, Duress]", List.copyOf(cards.propertyNames()).toString(), me);
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void cardTextsStayWithTheSeatThatKnows() throws Exception {
    for (int friend = 0; friend < 2; friend++) {
      for (int asked = 0; asked < 2; asked++) {
        String name = friend + "-" + asked;
        // Bolt is in both hands. Duress is revealed to the asked seat only. Dragon is drawn later.
        Map<String, List<String>> with =
            twoPeople("with" + name, friend, asked, "Bolt", "Dragon", "Duress", true);
        Map<String, List<String>> without =
            twoPeople("without" + name, friend, asked, "Opt", "Shock", "Ponder", true);
        int viewer = 1 - asked;
        // Nor on whether the other seat was shown anything, or asked at all.
        Map<String, List<String>> nothing =
            twoPeople("nothing" + name, friend, asked, "Bolt", "Dragon", "", true);
        Map<String, List<String>> never =
            twoPeople("never" + name, friend, asked, "Bolt", "Dragon", "", false);
        // The owner's answers never depend on a friend's hand, nor a friend's on the owner's.
        for (String as : viewer == friend ? List.of("friend") : List.of("own", "nobody")) {
          assertEquals(with.get(as), without.get(as), name + " " + as);
          assertEquals(with.get(as), nothing.get(as), name + " shown nothing, " + as);
          assertEquals(with.get(as), never.get(as), name + " not asked, " + as);
          // Not even the public card: when it would come is the other seat's to know. A player has
          // their own cards at once (spec 085), and nobody has none.
          Set<String> own = as.equals("nobody") ? Set.of() : Set.of("Bolt", "Duress", "Dragon");
          for (String answer : with.get(as)) {
            Set<String> told = Set.copyOf(((ObjectNode) cards(answer)).propertyNames());
            assertTrue(own.containsAll(told), name + " " + as + " " + told);
          }
        }
        // The owner's question also describes what nobody's sight has, which is public.
        if (asked != friend) {
          assertEquals(
              List.of("Plains"),
              List.copyOf(cards(with.get("nobody").get(0)).propertyNames()),
              name);
        }
        // The seat that was asked has the texts of its own cards.
        String mine = asked == friend ? "friend" : "own";
        assertEquals(
            "Text of Bolt",
            cards(with.get(mine).get(0)).path("Bolt").path("text").asString(),
            name);
      }
    }
  }

  /**
   * A game of two people in which only `asked` is asked, twice: what each is told, picture for
   * picture. A Plains is on the battlefield. Both hold a Bolt, but for the asked seat's, which
   * holds `held`. The viewer also holds a Duress and draws a Dragon; the asked seat holds `drawn`
   * and is shown `revealed`.
   */
  private Map<String, List<String>> twoPeople(
      String into, int friend, int asked, String held, String drawn, String revealed, boolean asks)
      throws Exception {
    List<String> names = List.of("Ada", "Ben");
    String[] hands = new String[2];
    hands[asked] = held + "," + drawn;
    hands[1 - asked] = "Bolt,Duress";
    List<String> pictures = new ArrayList<>();
    pictures.add(referees(1, "", "", hands[0], "", "", "Plains", hands[1], "", "", ""));
    hands[1 - asked] = "Bolt,Duress,Dragon";
    pictures.add(referees(2, "", "", hands[0], "", "", "Plains", hands[1], "", "", ""));
    ObjectNode view = PersonTest.object(knows(held, drawn, "Plains"));
    if (!revealed.isEmpty()) {
      view = PersonTest.object(knows(held, drawn, revealed, "Plains"));
      view.putArray("said")
          .addObject()
          .put("kind", "revealed")
          .put("zone", "Library")
          .put("of", 1)
          .putArray("cards")
          .addObject()
          .put("name", revealed);
    }
    Path folder = PersonTest.asks(temp.resolve(into), view.toString());
    tell(folder, "views-" + names.get(asked), asks ? view + "\n" + view + "\n" : "HANG\n");
    // One request that is held, not twenty a second that are told to wait.
    tell(folder, "views-" + names.get(1 - asked), "HANG\n");
    tell(folder, "pictures", pictures.get(0) + "\n");
    Table table =
        new Table(
            folder,
            1,
            new Table.Player("Ada", friend == 0 ? "friend" : "me", "red"),
            new Table.Player("Ben", friend == 1 ? "friend" : "me", "auras"),
            null);
    Map<String, List<String>> all = new LinkedHashMap<>();
    ExecutorService pool = Executors.newCachedThreadPool();
    try (var game =
        new PersonTest.Game(folder, table, pool, pool.submit(() -> play(table, folder)))) {
      for (int question = 1; question <= 2; question++) {
        if (question == 2 && asks) {
          String told =
              asked == friend
                  ? table.answerFriend(1, "#0")
                  : table.answer(names.get(asked), game.id(), 1, "#0");
          assertEquals("", told);
        }
        if (question == 2) {
          tell(folder, "now", pictures.get(1));
        }
        int number = question;
        until(
            "question " + question,
            () -> {
              ObjectNode seen =
                  asked == friend
                      ? table.shownToFriend(0, 0)
                      : table.shown("live", 0, 0, names.get(asked), 0);
              return seen != null
                  && (!asks || seen.path("seat").path("decision").asInt() == number)
                  && seen.path("frames").size() == number;
            });
        Map<String, ObjectNode> answers = new LinkedHashMap<>();
        answers.put("friend", table.shownToFriend(0, 0));
        answers.put("own", table.shown("live", 0, 0, names.get(1 - friend), 0));
        answers.put("nobody", table.shown("live", 0, 0, "", 0));
        for (var each : answers.entrySet()) {
          all.computeIfAbsent(each.getKey(), k -> new ArrayList<>())
              .add(
                  Games.JSON
                      .writeValueAsString(each.getValue())
                      .replace(game.id(), "ID")
                      .replaceAll("\"at\":[0-9.]+", "\"at\":0"));
        }
      }
    }
    return all;
  }

  /** What the person sees, and the exit code. */
  private Void fromTheApp() throws Exception {
    Path folder = standIn(temp.resolve("nojava"));
    String java = temp.resolve("no/java").toString();
    Process app = ViewerAppTest.playing(folder, Map.of("JAVA", java));
    ViewerAppTest.assertEndsWith(app, "Could not start Java: " + java);
    assertNoRecord(folder);
    Path early = standIn(temp.resolve("died"));
    tell(early, "early", "no cards\n");
    ViewerAppTest.assertEndsWith(
        ViewerAppTest.playing(early, Map.of()), "The table did not start:\nno cards\n");
    assertNoRecord(early);
    assertFalse(alive(pid(early)));
    return null;
  }

  private static final String LOCAL = "local:" + PilotsTest.MODEL;

  /** A game in which "local" seats have the stand-in's model, with 1 vote and help. */
  private static Table modelled(
      Path folder,
      PilotsTest.ModelServer server,
      Pilots pilots,
      String ada,
      String ben,
      Duration limit) {
    Table table =
        new Table(
            folder,
            1,
            new Table.Player("Ada", ada, "red"),
            new Table.Player("Ben", ben, "auras"),
            limit);
    return table.with(
        pilots, Map.of(LOCAL, new Pilots.Model(PilotsTest.MODEL, server.url())), 1, true);
  }

  private static List<String> texts(JsonNode feed, String field) {
    List<String> texts = new ArrayList<>();
    feed.forEach(each -> texts.add(each.path(field).asString("")));
    return texts;
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void reasonsShowLive() throws Exception {
    Path folder = standIn(temp.resolve("folder"));
    PilotsTest.asks(folder, "Ada", "Ben");
    ExecutorService pool = Executors.newSingleThreadExecutor();
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      server.hold = 8;
      Pilots pilots = new Pilots(folder, server.url());
      // A model that with() was not told about is refused before anything is made.
      Table untold =
          new Table(
              folder,
              1,
              new Table.Player("Ada", LOCAL, "red"),
              new Table.Player("Ben", "ai", "auras"),
              LONG);
      assertThrows(IllegalStateException.class, untold::play);
      assertThrows(
          IllegalStateException.class, () -> untold.with(pilots, Map.of(), 1, true).play());
      assertFalse(Files.exists(folder.resolve("games")));
      Table table = modelled(folder, server, pilots, LOCAL, LOCAL, LONG);
      Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
      try {
        // The model has not given its next reply, and the reasons of those before are there.
        until("the model is asked and waits", () -> server.calls.get() > 8);
        until(
            "two reasons",
            () -> {
              ObjectNode shown = table.shown("live", 0, 0);
              return shown != null && shown.get("feed").size() >= 2;
            });
        ObjectNode shown = table.shown("live", 0, 0);
        assertTrue(shown.get("live").asBoolean());
        assertEquals(
            "[\"" + PilotsTest.MODEL + "\",\"" + PilotsTest.MODEL + "\"]",
            shown.get("pilots").toString());
        JsonNode feed = shown.get("feed");
        assertTrue(texts(feed, "why").contains("reason 0"), feed.toString());
        for (JsonNode each : feed) {
          assertEquals(List.of("who", "q", "pick", "why", "at"), List.copyOf(each.propertyNames()));
          assertTrue(each.get("at").asDouble() >= 0 && each.get("at").asDouble() < 60);
        }
        assertTrue(texts(feed, "who").containsAll(List.of("Ada", "Ben")), feed.toString());
        List<String> all = texts(feed, "why");
        // As viewer.py cuts its list: from the middle, at the end and past it.
        for (int from : List.of(1, all.size(), all.size() + 1, Integer.MAX_VALUE)) {
          assertEquals(
              all.subList(Math.min(from, all.size()), all.size()),
              texts(table.shown("live", 0, from).get("feed"), "why"),
              "from " + from);
        }
        // The game's clock is put 100 seconds back, and the reasons that follow say so.
        var began = Table.class.getDeclaredField("began");
        began.setAccessible(true);
        synchronized (table) {
          began.setLong(table, began.getLong(table) - TimeUnit.SECONDS.toNanos(100));
        }
      } finally {
        server.hold = Integer.MAX_VALUE;
      }
      done(playing);
      JsonNode replay = replayOf(game(folder));
      assertEquals(table.shown("live", 0, 0).get("feed"), replay.get("feed"));
      JsonNode last = replay.get("feed").get(replay.get("feed").size() - 1);
      assertTrue(last.get("at").asDouble() >= 100, last.toString());
    } finally {
      pool.shutdownNow();
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void reasonsStayHiddenFromAPerson() throws Exception {
    ArrayNode all = Games.JSON.createArrayNode().add("one").add("two");
    for (int from = 0; from <= 3; from++) {
      ArrayNode rest = Games.JSON.createArrayNode();
      for (int i = from; i < all.size(); i++) {
        rest.add(all.get(i));
      }
      assertEquals(0, Table.feed(all, from, true, false).size(), "from " + from);
      assertEquals(rest, Table.feed(all, from, true, true), "from " + from);
      assertEquals(rest, Table.feed(all, from, false, false), "from " + from);
      assertEquals(rest, Table.feed(all, from, false, true), "from " + from);
    }

    // The person in either seat.
    ExecutorService both = Executors.newFixedThreadPool(2);
    try {
      Future<Void> ada = both.submit(() -> hiddenFrom("Ada", "Ben"));
      Future<Void> ben = both.submit(() -> hiddenFrom("Ben", "Ada"));
      ada.get(90, TimeUnit.SECONDS);
      ben.get(90, TimeUnit.SECONDS);
    } finally {
      both.shutdownNow();
    }
  }

  /** A game of the person `mine` against a model. No reason is told until its files are whole. */
  private Void hiddenFrom(String mine, String theirs) throws Exception {
    Path folder = PersonTest.asks(temp.resolve(mine), PersonTest.KEEP);
    PilotsTest.asks(folder, theirs);
    ExecutorService pool = Executors.newSingleThreadExecutor();
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      Pilots pilots = new Pilots(folder, server.url());
      Table table =
          modelled(
              folder,
              server,
              pilots,
              mine.equals("Ada") ? "me" : LOCAL,
              mine.equals("Ada") ? LOCAL : "me",
              null);
      Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
      try {
        ArrayNode feed = (ArrayNode) PersonTest.field(table, "feed");
        until("a reason has come", () -> size(table, feed) > 0);
        until(
            "the question",
            () -> table.shown("live", 0, 0, mine, 0).path("seat").path("decision").asInt() == 1);
        String id = table.shown("live", 0, 0).get("id").asString();
        for (String as : List.of("Ada", "Ben", "")) {
          for (String which : List.of("live", id)) {
            ObjectNode shown = table.shown(which, 0, 0, as, 0);
            assertEquals("[]", shown.get("feed").toString());
            assertFalse(shown.toString().contains("reason "), shown.toString());
          }
        }
        // A pipe in the place of Ben's log holds the writing of the files up until it is read.
        Path log = game(folder).resolve("decisions-" + theirs + ".txt");
        assertEquals(0, new ProcessBuilder("mkfifo", log.toString()).start().waitFor());
        Callable<String> read = () -> Files.readString(log);
        ExecutorService reader = Executors.newSingleThreadExecutor();
        boolean released = false;
        try {
          assertEquals("", table.answer(mine, id, 1, "#0"));
          until(
              "the files are being written",
              () -> Files.exists(log.resolveSibling("replay.json.gz")));
          assertFalse(playing.isDone(), "the writing was not held up");
          for (String which : List.of("live", id)) {
            JsonNode shown = table.shown(which, 0, 0, mine, 0);
            assertTrue(shown.get("live").asBoolean(), shown.toString());
            assertEquals("[]", shown.get("feed").toString());
            assertFalse(shown.toString().contains("reason "), shown.toString());
          }
          released = true;
          assertFalse(reader.submit(read).get(30, TimeUnit.SECONDS).isEmpty());
          done(playing);
        } finally {
          if (!released) {
            reader.submit(read);
          }
          reader.shutdown();
        }
      } finally {
        table.stop();
      }
      JsonNode after = table.shown("live", 0, 0, mine, 0);
      assertFalse(after.get("live").asBoolean());
      assertTrue(after.get("feed").size() > 0);
      assertEquals(replayOf(game(folder)).get("feed"), after.get("feed"));
      // A line that a pilot sent too late for the files is not shown either.
      var say = Table.class.getDeclaredMethod("say", String.class, JsonNode.class);
      say.setAccessible(true);
      say.invoke(table, theirs, Games.JSON.createObjectNode().put("why", "late"));
      assertEquals(after.get("feed"), table.shown("live", 0, 0).get("feed"));
    } finally {
      pool.shutdownNow();
    }
    return null;
  }

  private static int size(Table table, ArrayNode feed) {
    synchronized (table) {
      return feed.size();
    }
  }

  private interface Trouble {
    void run(Path folder, PilotsTest.ModelServer server, ExecutorService pool) throws Exception;
  }

  private static void assertFiles(Path folder, ObjectNode summary, String... seats)
      throws IOException {
    Path game = game(folder);
    assertEquals(summary, summary(game));
    assertEquals(List.of(seats), List.copyOf(summary.get("seats").propertyNames()));
    for (String seat : List.of("Ada", "Ben")) {
      assertEquals(
          List.of(seats).contains(seat),
          Files.exists(game.resolve("decisions-" + seat + ".txt")),
          seat);
    }
    replayOf(game);
  }

  private static void assertDetail(ObjectNode summary, String winner, String detail) {
    assertEquals(winner, summary.get("winner").asString(), summary.toString());
    assertEquals(detail, summary.get("detail").asString(), summary.toString());
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void whenPilotsGoWrong() throws Exception {
    Map<String, Trouble> cases = new LinkedHashMap<>();
    cases.put(
        "server-gone",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          server.gone = true;
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertEquals("void", summary.get("winner").asString());
          String detail = summary.get("detail").asString();
          assertTrue(detail.startsWith("Ada: the model server stopped answering ("), detail);
          assertFiles(folder, summary, "Ada");
          assertEquals(PilotsTest.MODEL, summary.at("/seats/Ada/model").asString());
          assertEquals(
              List.of("decisions", "asked", "bad", "fallback", "helped", "model", "seconds"),
              List.copyOf(summary.at("/seats/Ada").propertyNames()));
        });
    cases.put(
        "two-problems",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada", "Ben");
          for (String seat : List.of("Ada", "Ben")) {
            tell(
                folder,
                "noise-" + seat,
                "{\"end\": {\"problem\": \"stuck: "
                    + seat
                    + "\", \"seat\": {\"model\": \"m\"}, \"log\": [\"é\", \"two\"]}}\n");
          }
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, LOCAL, LONG), folder);
          assertDetail(summary, "void", "Ada: stuck: Ada; Ben: stuck: Ben");
          assertFiles(folder, summary, "Ada", "Ben");
          assertEquals("é\ntwo\n", Files.readString(game(folder).resolve("decisions-Ada.txt")));
        });
    cases.put(
        "dies",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "die-Ada", "");
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "void", "Ada: the pilot stopped");
          assertFiles(folder, summary);
        });
    cases.put(
        "cannot-start",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ben");
          Path python = PilotsTest.program(folder.resolve("bin/python"), "exec python3 \"$@\"");
          Pilots pilots = new Pilots(folder, server.url(), Map.of("PYTHON", python.toString()));
          assertEquals("", pilots.missing());
          Files.delete(python);
          ObjectNode summary = play(modelled(folder, server, pilots, "ai", LOCAL, LONG), folder);
          assertDetail(summary, "void", "Ben: the pilot stopped");
          assertFiles(folder, summary);
        });
    cases.put(
        "stopped",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "late-Ada", "stuck: late");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, "ai", LONG);
          Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
          until("the model is asked", () -> server.calls.get() > 0);
          table.stop();
          ObjectNode summary = done(playing);
          assertDetail(summary, "void", "stopped");
          assertFiles(folder, summary, "Ada");
        });
    cases.put(
        "hangs-when-stopped",
        (folder, server, pool) -> {
          // Both sleep, and do not see that their stdin is closed.
          tell(folder, "mute-Ada", "");
          tell(folder, "mute-Ben", "");
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, LOCAL, LONG);
          tell(folder, "wait", "1");
          Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
          until(
              "the pilots have their lines",
              () -> {
                try {
                  return PilotsTest.notes(folder, "stdin-").size() == 2;
                } catch (IOException e) {
                  return false;
                }
              });
          List<Long> hanging = PilotsTest.pids(folder, "seat");
          long from = System.nanoTime();
          table.stop();
          until("one is killed", () -> !hanging.stream().allMatch(TableTest::alive));
          long first = System.nanoTime();
          until("both are killed", () -> hanging.stream().noneMatch(TableTest::alive));
          long apart = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - first);
          ObjectNode summary = done(playing);
          long waited = TimeUnit.NANOSECONDS.toMillis(System.nanoTime() - from);
          // The 2 seconds are for both together. Each with its own would put 2 between them.
          assertTrue(apart < 1500, "killed " + apart + " ms apart");
          // A slow computer has 6 seconds more, and 10 seconds is too long.
          assertTrue(waited < 8000, "Stop took " + waited + " ms");
          assertDetail(summary, "void", "stopped");
          assertFiles(folder, summary);
        });
    cases.put(
        "time-limit",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "late-Ada", "stuck: late");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, "ai", LONG);
          Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
          until("the model is asked", () -> server.calls.get() > 0);
          // The time is up only now, however long the pilot took to start.
          var limit = Table.class.getDeclaredField("limit");
          limit.setAccessible(true);
          limit.set(table, Duration.ofMillis(1));
          ObjectNode summary = done(playing);
          assertDetail(summary, "void", "time limit of 0 minutes; Ada: stuck: late");
          assertFiles(folder, summary, "Ada");
        });
    cases.put(
        "table-stopped",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "wait", "1");
          tell(folder, "noresult", "");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, "ai", LONG);
          Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
          until("the model is asked", () -> server.calls.get() > 0);
          tell(folder, "go", "");
          ObjectNode summary = done(playing);
          assertDetail(summary, "void", "the table stopped");
          assertFiles(folder, summary, "Ada");
        });
    cases.put(
        "lost-table",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada", "Ben");
          tell(folder, "wait", "1");
          tell(folder, "noresult", "");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, LOCAL, LONG);
          Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
          // Ada's model thinks, and Ben's pilot waits for the table.
          until("the model is asked", () -> server.calls.get() > 0);
          untilSent(folder, "Ben");
          tell(folder, "go", "");
          ObjectNode summary = done(playing);
          String detail = summary.get("detail").asString();
          assertEquals("void", summary.get("winner").asString());
          assertTrue(detail.startsWith("Ben: lost the table ("), detail);
        });
    cases.put(
        "won-all-the-same",
        (folder, server, pool) -> {
          // The table has its result while Ada's model thinks, and the pilot ends with a problem.
          PilotsTest.asks(folder, "Ada");
          tell(folder, "late-Ada", "stuck: late");
          tell(folder, "wait", "1");
          tell(folder, "first", "");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "Ada", "Ada life 20 | Ben life -2");
          assertFiles(folder, summary, "Ada");
        });
    cases.put(
        "no-last-line",
        (folder, server, pool) -> {
          tell(folder, "mute-Ada", "");
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "Ada", "Ada life 20 | Ben life -2");
          assertFiles(folder, summary);
        });
    cases.put(
        "no-last-line-and-no-winner",
        (folder, server, pool) -> {
          // Killed by the app, which is not the same as stopped by itself.
          tell(folder, "mute-Ada", "");
          tell(folder, "result", "no winner here");
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "void", "no winner here");
        });
    cases.put(
        "no-json",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "noise-Ada", "not json\n[1]\n\"x\"\n\n{\"say\": 5}\n{\"end\": []}\n");
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "Ada", "Ada life 20 | Ben life -2");
          assertFiles(folder, summary, "Ada");
          assertTrue(summary.at("/seats/Ada/decisions").asInt() > 0, summary.toString());
          for (JsonNode each : replayOf(game(folder)).get("feed")) {
            assertTrue(each.has("why"), each.toString());
          }
        });
    cases.put(
        "lost-table-after-the-result",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          tell(folder, "late-Ada", "lost the table (gone)");
          tell(folder, "after-result-Ada", ""); // And only after the table has its result.
          tell(folder, "result", "no winner here");
          Pilots pilots = new Pilots(folder, server.url());
          ObjectNode summary = play(modelled(folder, server, pilots, LOCAL, "ai", LONG), folder);
          assertDetail(summary, "void", "no winner here");
        });
    cases.put(
        "interrupted",
        (folder, server, pool) -> {
          PilotsTest.asks(folder, "Ada");
          server.hold = 0;
          Pilots pilots = new Pilots(folder, server.url());
          Table table = modelled(folder, server, pilots, LOCAL, "ai", LONG);
          Thread playing =
              new Thread(
                  () -> {
                    try {
                      table.play();
                    } catch (IOException | InterruptedException e) {
                      // What it is here for.
                    }
                  });
          playing.start();
          until("the model is asked", () -> server.calls.get() > 0);
          playing.interrupt();
          assertTrue(playing.join(Duration.ofSeconds(20)));
        });
    ExecutorService pool = Executors.newCachedThreadPool();
    try {
      List<Future<Void>> all = new ArrayList<>();
      for (var each : cases.entrySet()) {
        all.add(
            pool.submit(
                () -> {
                  Path folder = standIn(temp.resolve(each.getKey()));
                  try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
                    each.getValue().run(folder, server, pool);
                    assertFalse(alive(pid(folder)), "the table is left behind");
                    PilotsTest.assertNoPilot(folder);
                  } catch (Throwable e) {
                    throw new AssertionError(each.getKey() + ": " + e, e);
                  }
                  return null;
                }));
      }
      for (Future<Void> each : all) {
        each.get(90, TimeUnit.SECONDS);
      }
    } finally {
      pool.shutdownNow();
    }
  }

  @Test
  void friendsFieldsAreAList() throws Exception {
    Path folder = standIn(temp.resolve("friend"));
    Files.createDirectories(folder.resolve("decks/brawl"));
    Files.writeString(folder.resolve("decks/brawl/red.txt"), "60 Mountain\n");
    // The stand-in looks beside the decks.
    Files.writeString(folder.resolve("decks/brawl/views"), PersonTest.KEEP + "\n");
    Table table =
        new Table(
            folder,
            1,
            "brawl",
            new Table.Player("Ada", "me", "red"),
            new Table.Player("Ben", "friend", "red"),
            null);
    assertEquals(
        List.of("cards", "ended", "feed", "frames", "id", "live", "pilots", "result"),
        sorted(table.shownToFriend(0, 0)));
    ExecutorService pool = Executors.newSingleThreadExecutor();
    Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
    try {
      until(
          "the friend's question",
          () -> table.shownToFriend(0, 0).path("seat").path("decision").asInt() == 1);
      // What a later spec adds to /game or to the seat does not reach a friend by itself.
      ((ObjectNode) PersonTest.field(table, "meta")).put("coach", "ai").put("odds", 1);
      ObjectNode shown = table.shownToFriend(0, 0);
      assertEquals(
          List.of(
              "cards",
              "ended",
              "feed",
              "format",
              "frames",
              "id",
              "live",
              "pilots",
              "result",
              "seat"),
          sorted(shown));
      assertEquals("friend", shown.get("id").asString());
      assertEquals("[\"a friend\",\"you\"]", shown.get("pilots").toString());
      assertEquals(
          List.of("decision", "fullControl", "name", "pictures", "problem", "revealed", "view"),
          sorted(shown.get("seat")));
      assertEquals("Ben", shown.at("/seat/name").asString());
      // Without a new question there is no view.
      assertFalse(table.shownToFriend(0, 1).get("seat").has("view"));
      // What is kept for a seat is all told to its own page, and to a friend only what is named.
      var sitters = (Map<?, ?>) PersonTest.field(table, "sitters");
      for (Object sitter : sitters.values()) {
        ((ObjectNode) PersonTest.field(sitter, "told")).put("coach", "ai").put("odds", 1);
      }
      assertTrue(table.shown("live", 0, 0, "Ada", 0).get("seat").has("coach"));
      ((ArrayNode) PersonTest.field(table, "feed")).addObject().put("who", "Ada");
      assertEquals("[]", table.shownToFriend(0, 0).get("feed").toString());
      assertEquals(
          List.of("decision", "fullControl", "name", "pictures", "problem", "revealed", "view"),
          sorted(table.shownToFriend(0, 0).get("seat")));
    } finally {
      table.stop();
      pool.shutdown();
      assertTrue(pool.awaitTermination(30, TimeUnit.SECONDS));
    }
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void helpIsTold() throws Exception {
    Path folder = standIn(temp.resolve("help"));
    Pilots.Model model = new Pilots.Model(PilotsTest.MODEL, "http://127.0.0.1:1/v1");
    // the players, whether the models have help, and what the page is told of Ada and Ben
    record Case(String ada, String ben, boolean help, String told) {}
    for (Case each :
        List.of(
            new Case(LOCAL, "ai", true, "[true,null]"),
            new Case("me", LOCAL, false, "[null,false]"),
            new Case(LOCAL, LOCAL, true, "[true,true]"))) {
      Table table =
          new Table(
              folder,
              1,
              new Table.Player("Ada", each.ada(), "red"),
              new Table.Player("Ben", each.ben(), "auras"),
              LONG);
      table.with(new Pilots(folder, null), Map.of(LOCAL, model), 1, each.help());
      // What play() does when the game's process is ready. No pilot is started.
      var begin = Table.class.getDeclaredMethod("begin", String.class);
      begin.setAccessible(true);
      begin.invoke(table, "a-game");
      assertEquals(each.told(), ((ObjectNode) PersonTest.field(table, "meta")).get("help") + "");
    }
    // The answer to a friend is built field by field, and does not get it.
    Files.writeString(folder.resolve("decks/views"), PersonTest.KEEP + "\n");
    Table table =
        new Table(
            folder,
            1,
            new Table.Player("Ada", "me", "red"),
            new Table.Player("Ben", "friend", "auras"),
            null);
    ExecutorService pool = Executors.newSingleThreadExecutor();
    try {
      Future<ObjectNode> playing = pool.submit(() -> play(table, folder));
      until(
          "the friend's question",
          () -> table.shownToFriend(0, 0).path("seat").path("decision").asInt() == 1);
      assertFalse(table.shownToFriend(0, 0).has("help"));
      assertEquals("[null,null]", table.shown("live", 0, 0, "Ada", 0).get("help") + "");
      table.stop();
      done(playing);
    } finally {
      pool.shutdownNow();
    }
  }

  private static List<String> sorted(JsonNode object) {
    return object.properties().stream().map(Map.Entry::getKey).sorted().toList();
  }

  /** Waits until the seat of this name has asked the stand-in's table. */
  static void untilSent(Path folder, String name) throws InterruptedException {
    until(
        name + " has asked",
        () -> {
          try {
            String key =
                Files.readAllLines(folder.resolve("decks/stdin")).stream()
                    .filter(line -> line.startsWith(name + " "))
                    .findFirst()
                    .orElseThrow()
                    .split(" ")[1];
            return Files.readString(folder.resolve("decks/sent")).contains(key);
          } catch (IOException e) {
            return false;
          }
        });
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void pilotsKnowOnlyTheirOwnKey() throws Exception {
    Path folder = standIn(temp.resolve("folder"));
    PilotsTest.asks(folder, "Ada", "Ben");
    tell(folder, "noise-Ada", "{\"say\": {\"who\": \"Ben\", \"why\": \"as Ben\", \"pick\": 5}}\n");
    tell(folder, "shout", "");
    try (var server = new PilotsTest.ModelServer(folder, PilotsTest.MODEL)) {
      server.hold = 8;
      Process app = ViewerAppTest.listening(folder, Map.of(), "--folder=" + folder);
      try (BufferedReader out = ViewerAppTest.lines(app)) {
        StringBuilder said = new StringBuilder();
        int port = ViewerAppTest.port(out, said);
        String set =
            LauncherTest.asked(1).put("ada", LOCAL).put("ben", LOCAL).put("votes", 1).toString();
        assertEquals("{\"error\":\"\"}", WebTest.ask(port, WebTest.post("/start", set)).text());
        until("the model is asked and waits", () -> server.calls.get() > 8);
        until(
            "the reasons",
            () -> {
              try {
                return WebTest.ask(port, get("/game?id=live")).text().contains("reason 0");
              } catch (IOException e) {
                return false;
              }
            });
        String[] lines = Files.readString(folder.resolve("decks/stdin")).split("\n");
        Map<String, String> keys = new LinkedHashMap<>();
        keys.put("Ada", lines[0].split(" ")[1]);
        keys.put("Ben", lines[1].split(" ")[1]);
        keys.put("the referee", lines[2].split(" ")[0]);
        assertEquals(3, keys.values().stream().distinct().count());
        keys.values().forEach(key -> assertTrue(key.matches("[0-9a-f]{16}"), key));

        List<Path> asked = PilotsTest.notes(folder, "stdin-");
        List<String> names = new ArrayList<>();
        for (Path note : asked) {
          String line = Files.readString(note);
          if (!Games.JSON.readTree(line).has("name")) {
            continue; // Of the process that loads the model.
          }
          String name = Games.JSON.readTree(line).get("name").asString();
          names.add(name);
          keys.forEach(
              (whose, key) ->
                  assertEquals(whose.equals(name), line.contains(key), name + " told " + whose));
        }
        assertEquals(List.of("Ada", "Ben"), names.stream().sorted().toList());

        Map<String, String> seen = new LinkedHashMap<>();
        for (long pilot : PilotsTest.pids(folder, "seat")) {
          Process ps = new ProcessBuilder("ps", "-ww", "-o", "command=", "-p", "" + pilot).start();
          String command = new String(ps.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
          assertTrue(command.contains("pilot.py seat"), command);
          seen.put("the command line of " + pilot, command);
        }
        PilotsTest.processes(folder)
            .forEach(process -> seen.put("argv and env " + process.get("pid"), process.toString()));
        String live = WebTest.ask(port, get("/game?id=live")).text();
        seen.put("the live answer", live);
        for (String path : List.of("/games", "/options", "/game")) {
          seen.put("the answer to " + path, WebTest.ask(port, get(path)).text());
        }
        // What a pilot says of another seat stands under its own, and only texts are taken.
        JsonNode claim = null;
        for (JsonNode each : Games.JSON.readTree(live).get("feed")) {
          if (each.path("why").asString("").equals("as Ben")) {
            claim = each;
          }
        }
        assertNotNull(claim, live);
        assertEquals("Ada", claim.get("who").asString());
        assertEquals(List.of("who", "why", "at"), List.copyOf(claim.propertyNames()));

        server.hold = Integer.MAX_VALUE;
        said.append(out.readLine());
        app.getOutputStream().close();
        assertTrue(app.waitFor(20, TimeUnit.SECONDS));
        said.append(new String(app.getErrorStream().readAllBytes(), StandardCharsets.UTF_8));
        seen.put("what the app printed", said.toString());
        // What a pilot says on stderr is in the window that the app runs in.
        assertTrue(said.toString().contains("pilot of Ben says why"), said.toString());
        try (Stream<Path> files = Files.list(game(folder))) {
          for (Path file : files.toList()) {
            seen.put(
                file.getFileName().toString(),
                file.toString().endsWith(".gz")
                    ? replayOf(game(folder)).toString()
                    : Files.readString(file));
          }
        }
        assertTrue(seen.containsKey("decisions-Ada.txt"), "" + seen.keySet());
        seen.forEach(
            (source, text) ->
                keys.forEach(
                    (whose, key) ->
                        assertFalse(
                            text.contains(key), "the key of " + whose + " is in " + source)));
      } finally {
        app.destroyForcibly();
      }
    }
  }

  private static void own(Path folder, String path, String text) throws IOException {
    Path file = folder.resolve("decks/mine/" + path + ".txt");
    Files.createDirectories(file.getParent());
    Files.writeString(file, text);
  }

  @Test
  @Execution(ExecutionMode.CONCURRENT)
  void playsAnOwnDeck() throws Exception {
    Map<String, Part> parts = new LinkedHashMap<>();
    parts.put("from the page", this::playsAnOwnDeckFromThePage);
    for (String[] each :
        new String[][] {
          {"", "standard/My Deck", "red", "My Deck vs Mono-Red"},
          {"brawl", "brawl/Mice", "torbran", "Mice vs torbran"},
          {"commander", "commander/Ben's", "danitha", "Ben's vs danitha"}
        }) {
      parts.put(
          "from the command line, " + each[1],
          () -> {
            Path other = standIn(temp.resolve("cli" + each[0]));
            own(other, each[1], "Commander\n1 A card\n");
            if (!each[0].isEmpty()) {
              Files.createDirectories(other.resolve("decks/" + each[0]));
              Files.writeString(
                  other.resolve("decks/" + each[0] + "/" + each[2] + ".txt"), "1 A\n");
            }
            List<String> args =
                new ArrayList<>(List.of("--deck-a=mine/" + each[1], "--deck-b=" + each[2]));
            if (!each[0].isEmpty()) {
              args.add("--format=" + each[0]);
            }
            playInTheApp(other, args.toArray(String[]::new));
            assertEquals(each[3], summary(game(other)).get("label").asString());
            List<String> lines =
                Files.readAllLines(other.resolve("decks/mine/" + each[1]).resolveSibling("stdin"));
            assertEquals("Ada AI " + other.resolve("decks/mine/" + each[1] + ".txt"), lines.get(0));
            assertEquals(
                "Ben AI " + other.resolve("decks/" + each[0]).resolve(each[2] + ".txt"),
                lines.get(1));
          });
    }
    parts(parts);
  }

  private void playsAnOwnDeckFromThePage() throws Exception {
    // Again, if another process took the game's port, as LauncherTest.with does.
    for (int again = 3; ; again--) {
      Path folder = standIn(temp.resolve("folder" + again));
      own(folder, "standard/Burn", "Deck\n60 Mountain\n");
      Path mine = folder.resolve("decks/mine/standard");
      int first = WebTest.freePorts(3);
      Launcher launcher = new Launcher(folder);
      try (ConfigurableApplicationContext app =
          ViewerApp.start(folder, launcher, first, first + 2)) {
        int port = ((WebServerApplicationContext) app).getWebServer().getPort();
        String set =
            LauncherTest.asked(1)
                .put("deck_a", "mine/standard/Burn")
                .put("deck_b", "red")
                .toString();
        assertEquals("{\"error\":\"\"}", WebTest.ask(port, WebTest.post("/start", set)).text());
        until("the game", () -> !launcher.options().get("running").asBoolean());
        JsonNode listed = Games.JSON.readTree(WebTest.ask(port, get("/games")).text());
        assertEquals("Burn vs Mono-Red", summary(game(folder)).get("label").asString());
        assertTrue(listed.toString().contains("\"Burn vs Mono-Red\""), listed.toString());
      } catch (Exception | AssertionError e) {
        if (again == 0 || !portTaken(launcher.options().get("error").asString())) {
          throw e;
        }
        continue;
      } finally {
        launcher.close();
      }
      // The stand-in looks for its files beside Ada's deck.
      assertEquals(
          "Ada AI " + mine.resolve("Burn.txt"), Files.readAllLines(mine.resolve("stdin")).get(0));
      return;
    }
  }

  @Test
  void noCoachBetweenPeople() throws Exception {
    String refused = "A coach is only for a game against Forge's AI or a model.";
    // Two people at this computer.
    Path two = PersonTest.asks(temp.resolve("two"), PersonTest.KEEP);
    CoachTest.standIn(two);
    Table table = PersonTest.table(two, "me", "me");
    assertEquals(
        refused,
        assertThrows(IllegalStateException.class, () -> table.coach(CoachTest.LOCAL)).getMessage());
    table.with(new Pilots(two, "http://127.0.0.1:9"), Map.of(), 1, true);
    assertThrows(IllegalStateException.class, () -> table.coach(CoachTest.LOCAL));
    ExecutorService pool = Executors.newSingleThreadExecutor();
    try {
      Future<ObjectNode> playing = pool.submit(() -> play(table, two));
      until(
          "the question",
          () -> {
            ObjectNode shown = table.shown("live", 0, 0, "Ada", 0);
            return shown != null && shown.path("seat").path("decision").asInt() == 1;
          });
      String id = table.shown("live", 0, 0).get("id").asString();
      for (String as : List.of("Ada", "Ben")) {
        assertEquals(refused, table.coach(as, id, CoachTest.LOCAL), as);
        assertEquals(refused, table.coach(as, id, ""), as);
        assertFalse(table.shown("live", 0, 0, as, 0).get("seat").has("coach"));
      }
      table.stop();
      playing.get(30, TimeUnit.SECONDS);
    } finally {
      table.stop();
      pool.shutdownNow();
    }
    assertEquals(List.of(), CoachTest.runs(two));

    // A person and a friend, asked as the routes are, without the page.
    Path friend = temp.resolve("friend");
    FriendTest.friendly(friend);
    CoachTest.standIn(friend);
    try (FriendTest.Servers servers = FriendTest.serve(friend)) {
      FriendTest.startFriend(servers, 1);
      String id = servers.launcher().shown("live", 0, 0).get("id").asString();
      for (String as : List.of("Ada", "Ben")) {
        String body =
            Games.JSON
                .createObjectNode()
                .put("as", as)
                .put("game", id)
                .put("model", CoachTest.LOCAL)
                .toString();
        assertEquals(
            FriendTest.error(refused), servers.ask(WebTest.post("/coach", body)).text(), as);
        ObjectNode shown = servers.launcher().shown("live", 0, 0, as, 0);
        assertFalse(shown.path("seat").has("coach"), shown.toString());
        String theirs = FriendTest.fpost("/coach", body, servers.secret());
        assertEquals(404, servers.friend(theirs).status());
      }
      String set = FriendTest.set("me", "friend", "zzada_deck", "zzben_deck");
      String asked = set.replace("}", ",\"coach\":\"" + CoachTest.LOCAL + "\"}");
      assertEquals(FriendTest.error(refused), servers.ask(WebTest.post("/start", asked)).text());
      JsonNode told = servers.launcher().shownToFriend(servers.secret(), 0, 0);
      assertFalse(told.toString().contains("coach"), told.toString());
    }
    assertEquals(List.of(), CoachTest.runs(friend));
  }
}
