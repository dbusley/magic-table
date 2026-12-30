// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.alive;
import static com.dnabusleyllc.magictable.app.TableTest.standIn;
import static com.dnabusleyllc.magictable.app.TableTest.until;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;
import static org.junit.jupiter.api.Assumptions.assumeFalse;

import java.io.ByteArrayOutputStream;
import java.io.File;
import java.io.IOException;
import java.io.PrintStream;
import java.io.UncheckedIOException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.attribute.PosixFilePermissions;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.Set;
import java.util.TreeMap;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;
import org.junit.jupiter.api.parallel.ResourceLock;
import org.junit.jupiter.api.parallel.Resources;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

class DecksTest {
  private static final String GOOD = "Deck\n4 Lightning Strike\n56 Mountain\n";
  private static final String UNCHECKED =
      "The deck could not be checked. The window that Magic Table runs in says why.";
  private static final String SLOW = "The check took too long. Try again.";
  private static final String NAME =
      "A deck's name can have up to 40 letters, digits, spaces, - and '.";

  @TempDir Path temp;

  private Path folder;
  private Decks decks;

  private void make() throws IOException {
    folder = standIn(temp.resolve("folder"));
    decks = new Decks(folder);
  }

  private static String error(String text) {
    return Games.JSON.createObjectNode().put("error", text).toString();
  }

  private static void write(Path folder, String path, String text) throws IOException {
    Path file = folder.resolve("decks").resolve(path);
    Files.createDirectories(file.getParent());
    Files.writeString(file, text);
  }

  /** The files of the stand-in's runs whose name begins so, by process id. */
  static Map<Long, String> runs(Path folder, String kind) {
    Map<Long, String> found = new TreeMap<>();
    Path checks = folder.resolve("runtime/checks");
    if (Files.isDirectory(checks)) {
      try (Stream<Path> all = Files.list(checks)) {
        for (Path file : all.toList()) {
          String name = file.getFileName().toString();
          if (name.startsWith(kind + "-") && !name.endsWith(".part")) {
            found.put(Long.parseLong(name.substring(kind.length() + 1)), Files.readString(file));
          }
        }
      } catch (IOException e) {
        throw new UncheckedIOException(e);
      }
    }
    return found;
  }

  /**
   * Lets the held checks go on and waits for those who asked, also after a failure, so that nothing
   * runs when the folder is deleted.
   */
  static void release(Path folder, List<? extends Future<?>> held) throws Exception {
    Files.deleteIfExists(folder.resolve("runtime/busy"));
    for (Future<?> each : held) {
      try {
        each.get(90, TimeUnit.SECONDS);
      } catch (ExecutionException e) {
        // The test says what went wrong.
      }
    }
  }

  private static void assertNoneLeft(Path folder) {
    for (long pid : runs(folder, "pid").keySet()) {
      assertFalse(alive(pid), "a check is still there: " + pid);
    }
  }

  /** Every file and link below, with what is in it. */
  private static Map<String, String> files(Path root) throws IOException {
    Map<String, String> found = new TreeMap<>();
    try (Stream<Path> all = Files.walk(root)) {
      for (Path file : all.toList()) {
        found.put(
            root.relativize(file).toString(),
            Files.isSymbolicLink(file)
                ? "-> " + Files.readSymbolicLink(file)
                // Byte for byte, as the classes of the stand-in are no text.
                : Files.isRegularFile(file)
                    ? Files.readString(file, StandardCharsets.ISO_8859_1)
                    : "");
      }
    }
    return found;
  }

  @Test
  void checksADeck() throws Exception {
    make();
    String answer = decks.check("standard", "Deck\r\n4 Lightning Strike\r56 Mountain").toString();
    assertEquals(
        "{\"error\":\"\",\"usable\":true,\"name\":\"\",\"text\":\"Deck\\n4 Lightning Strike\\n56"
            + " Mountain\\n\",\"deck\":60,\"sideboard\":0,\"commander\":0,\"problems\":[]}",
        answer);
    assertEquals(
        List.of("standard 3\nDeck\n4 Lightning Strike\n56 Mountain\n"),
        List.copyOf(runs(folder, "in").values()));
    String started = runs(folder, "args").values().iterator().next();
    assertEquals(
        List.of(
            "-Xmx512m",
            "-Dstdout.encoding=UTF-8",
            "-Dres=" + folder.resolve("runtime/res"),
            "-Dempty=" + folder.resolve("runtime/empty")),
        started.lines().filter(a -> a.startsWith("-X") || a.startsWith("-D")).toList());
    List<String> last = started.lines().toList();
    assertEquals(
        String.join(
            File.pathSeparator,
            folder.resolve("runtime/app").toString(),
            folder.resolve("runtime/lib/a.jar").toString(),
            folder.resolve("runtime/lib/b.jar").toString()),
        last.get(last.size() - 2));
    assertEquals("com.dnabusleyllc.magictable.DeckCheck", last.get(last.size() - 1));

    // With problems, and as the program says them.
    JsonNode bad = decks.check("modern", "1 Black Lotus\n\n\"é\\ 2\n");
    assertEquals(
        "{\"error\":\"\",\"usable\":false,\"name\":\"\",\"text\":\"\",\"deck\":1,\"sideboard\":0,"
            + "\"commander\":0,\"problems\":[{\"line\":2,\"text\":\"Black Lotus is not legal in"
            + " Modern\"},{\"line\":3,\"text\":\"is not understood: \\\"é\\\\ 2\"}]}",
        bad.toString());
    // Every kind of line end is one, and a line with a NUL is never a card or empty.
    decks.check("any", "a\u000Bb\u000Cc\u0085d\u2028e\u2029f\r\ng\n\nh");
    assertTrue(
        runs(folder, "in").containsValue("any 9\na\nb\nc\nd\ne\nf\ng\n\nh\n"),
        runs(folder, "in").toString());
    for (String nul : List.of("\0", "4 Mountain\0", "\u000060 Mountain")) {
      JsonNode answered = decks.check("any", "60 Mountain\n" + nul);
      assertFalse(answered.get("usable").asBoolean(), answered.toString());
      JsonNode problem = answered.get("problems").get(0);
      assertEquals(2, problem.get("line").asInt());
      assertTrue(problem.get("text").asString().startsWith("is not understood: "), "" + problem);
    }
    assertNoneLeft(folder);
  }

  @Test
  @ResourceLock(Resources.SYSTEM_ERR)
  void whenACheckFails() throws Exception {
    make();
    assertEquals(Duration.ofSeconds(30), decks.limit);
    for (String format : List.of("", "vintage", "../..", "Standard", "standard 1", "brawl\n")) {
      assertEquals(error("Pick a format."), decks.check(format, GOOD).toString(), format);
    }
    for (String text : List.of("", "   ", "\n\r\n \t")) {
      assertEquals(error("Paste a deck first."), decks.check("any", text).toString(), text);
    }
    assertEquals(Map.of(), runs(folder, "pid"));

    PrintStream err = System.err;
    ByteArrayOutputStream said = new ByteArrayOutputStream();
    System.setErr(new PrintStream(said, true, StandardCharsets.UTF_8));
    try {
      // Words on stderr alone are no failure, however many.
      JsonNode flood = decks.check("any", GOOD + "FLOOD");
      assertEquals("", flood.get("error").asString());
      assertTrue(flood.get("usable").asBoolean(), flood.toString());
      assertEquals("", said.toString(StandardCharsets.UTF_8));

      for (String how : List.of("FAIL", "QUIET", "NOISE", "HALF", "DIES", "HUGE", "PADDED")) {
        assertEquals(error(UNCHECKED), decks.check("any", GOOD + how).toString(), how);
        assertNoneLeft(folder);
      }
      said.reset();
      decks.check("any", GOOD + "Test Secret Name\nFAIL");
      String told = said.toString(StandardCharsets.UTF_8);
      assertTrue(told.contains("the last words"), told);
      assertTrue(told.lines().count() <= 30, "only the last lines: " + told.lines().count());
      assertFalse(told.contains("Test Secret Name"), told);

      decks.limit = Duration.ofSeconds(2);
      long from = System.nanoTime();
      assertEquals(error(SLOW), decks.check("any", GOOD + "HANG").toString());
      long took = System.nanoTime() - from;
      assertTrue(took >= 2e9 && took < 20e9, "" + took);
      assertNoneLeft(folder);
      // A program that never reads must not hold the writer for good.
      Files.writeString(folder.resolve("runtime/deaf"), "");
      from = System.nanoTime();
      assertEquals(error(SLOW), decks.check("any", "1 Mountain\n".repeat(20_000)).toString());
      assertTrue(System.nanoTime() - from < 20e9);
      Files.delete(folder.resolve("runtime/deaf"));
      assertNoneLeft(folder);

      // It cannot be started.
      said.reset();
      Path lib = folder.resolve("runtime/lib");
      Files.move(lib, folder.resolve("runtime/gone"));
      assertEquals(error(UNCHECKED), decks.check("any", GOOD).toString());
      assertFalse(said.toString(StandardCharsets.UTF_8).isEmpty());
      Files.move(folder.resolve("runtime/gone"), lib);
    } finally {
      System.setErr(err);
    }

    Files.writeString(folder.resolve("runtime.zip"), "a newer archive");
    int before = runs(folder, "pid").size();
    String unpacked =
        error(
            "The card data is not unpacked, or does not match runtime.zip. In "
                + folder
                + ", run: python3 -c \"import runtime; runtime.ready()\"");
    assertEquals(unpacked, decks.check("any", GOOD).toString());
    assertEquals(unpacked, decks.check("nothing", "").toString());
    assertEquals(before, runs(folder, "pid").size());
  }

  @Test
  void oneCheckRunsAtATime() throws Exception {
    make();
    List<Future<?>> held = new ArrayList<>();
    try {
      Files.writeString(folder.resolve("runtime/busy"), "");
      var first = CompletableFuture.supplyAsync(() -> decks.check("any", GOOD));
      held.add(first);
      until("the first", () -> runs(folder, "in").size() == 1);
      var second = CompletableFuture.supplyAsync(() -> decks.check("any", GOOD));
      held.add(second);
      Thread.sleep(1500);
      assertEquals(1, runs(folder, "pid").size());
      Files.delete(folder.resolve("runtime/busy"));
      for (var each : List.of(first, second)) {
        assertEquals("", each.get(30, TimeUnit.SECONDS).get("error").asString());
      }
    } finally {
      release(folder, held);
    }
    assertEquals(2, runs(folder, "pid").size());
  }

  /** An app that ends while it checks. */
  public static final class Ends {
    public static void main(String[] args) throws Exception {
      Path folder = Path.of(args[0]);
      Thread check = new Thread(() -> new Decks(folder).check("any", "60 Mountain\nHANG"));
      check.setDaemon(true);
      check.start();
      until("the check", () -> !runs(folder, "in").isEmpty());
      System.exit(0);
    }
  }

  @Test
  void aCheckEndsWithTheApp() throws Exception {
    make();
    Process app =
        new ProcessBuilder(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-cp",
                System.getProperty("java.class.path"),
                Ends.class.getName(),
                folder.toString())
            .inheritIO()
            .start();
    try {
      assertTrue(app.waitFor(20, TimeUnit.SECONDS));
      assertEquals(0, app.exitValue());
      long pid = runs(folder, "pid").keySet().iterator().next();
      until("the end of the check", () -> !alive(pid));
    } finally {
      app.destroyForcibly();
      runs(folder, "pid").keySet().forEach(p -> ProcessHandle.of(p).ifPresent(h -> h.destroy()));
    }
  }

  @Test
  void savesADeck() throws Exception {
    make();
    Path file = folder.resolve("decks/mine/standard/Burn.txt");
    ObjectNode saved =
        decks.save("standard", "Burn", "  4 Lightning Strike\r\n\n56 Mountain  ", "");
    assertEquals(
        "{\"error\":\"\",\"usable\":true,\"name\":\"\",\"text\":\"Deck\\n4 Lightning Strike\\n56"
            + " Mountain\\n\",\"deck\":60,\"sideboard\":0,\"commander\":0,\"problems\":[],"
            + "\"id\":\"mine/standard/Burn\"}",
        saved.toString());
    assertEquals(GOOD, Files.readString(file));
    JsonNode read = decks.read("mine/standard/Burn");
    assertEquals(
        "{\"id\":\"mine/standard/Burn\",\"name\":\"Burn\",\"format\":\"standard\",\"mine\":true,"
            + "\"text\":\"Deck\\n4 Lightning Strike\\n56 Mountain\\n\"}",
        read.toString());
    decks.save("standard", "Burn", read.get("text").asString(), "mine/standard/Burn");
    assertEquals(GOOD, Files.readString(file));

    // A deck that breaks the format's rules is kept.
    ObjectNode few = decks.save("modern", "Few", "1 Black Lotus\n39 Mountain\n", "");
    assertEquals("mine/modern/Few", few.get("id").asString(), few.toString());
    assertEquals(2, few.get("problems").size());
    assertTrue(Files.exists(folder.resolve("decks/mine/modern/Few.txt")));
    // One that is not usable is not.
    ObjectNode unknown = decks.save("brawl", "Unknown", "60 Mountain\n1 Nothing\n", "");
    assertFalse(unknown.has("id"), unknown.toString());
    assertEquals("", unknown.get("error").asString());
    assertEquals(1, unknown.get("problems").size());
    assertFalse(Files.exists(folder.resolve("decks/mine/brawl")));
    // Nor one that could not be checked.
    assertEquals(error("Paste a deck first."), decks.save("any", "Empty", " ", "").toString());
    // decks/mine/../.. is the folder itself, which no name is looked for in.
    Files.writeString(folder.resolve("Nowhere.txt"), "");
    for (String format : List.of("", "..", "../..", "mine", "standard/x", "Standard")) {
      assertEquals(
          error("Pick a format."), decks.save(format, "Nowhere", GOOD, "").toString(), format);
    }
    assertFalse(Files.exists(folder.resolve("decks/mine/any")));
    assertFalse(Files.exists(folder.resolve("decks/Nowhere.txt")));
  }

  @Test
  void refusesNames() throws Exception {
    make();
    write(folder, "mine/standard/Burn.txt", GOOD);
    Map<String, String> before = files(temp);
    for (String name :
        List.of(
            "..",
            "../red",
            "../../red",
            "a/b",
            "a\\b",
            ".hidden",
            "",
            " ",
            "a".repeat(41),
            "a\nb",
            "a\n",
            "a\r",
            "a\0b",
            "a\tb",
            "é",
            "Bürn",
            "a.txt",
            "a_b",
            "-a",
            "a-",
            " a",
            "a ",
            "'a",
            "a'",
            "C:a",
            "%2e%2e",
            "/tmp/a",
            "\u212A")) {
      for (String format : List.of("standard", "nothing")) {
        assertEquals(error(NAME), decks.save(format, name, GOOD, "").toString(), name);
      }
    }
    assertEquals(before, files(temp));
    assertEquals(Map.of(), runs(folder, "pid"));
    for (String name : List.of("a", "Z", "7", "a".repeat(40), "Ben's 4-Color deck")) {
      assertEquals(
          "mine/any/" + name, decks.save("any", name, GOOD, "").path("id").asString(), name);
    }
  }

  @Test
  void neverOverwritesAnotherDeck() throws Exception {
    make();
    Path burn = folder.resolve("decks/mine/standard/Burn.txt");
    write(folder, "mine/standard/Burn.txt", "as it was\n");
    String taken = error("There is already a deck called Burn for Standard. Pick another name.");
    for (String name : List.of("Burn", "burn", "BURN")) {
      for (String was :
          List.of("", "mine/standard/Other", "mine/modern/Burn", "Burn", "mine/standard/burn")) {
        assertEquals(taken, decks.save("standard", name, GOOD, was).toString(), name + " " + was);
      }
    }
    assertEquals("as it was\n", Files.readString(burn));
    assertEquals(Map.of(), runs(folder, "pid"));
    // Also a file that the list does not show, which a Mac would write over.
    write(folder, "mine/pioneer/Loud.TXT", "kept\n");
    assertEquals(
        error("There is already a deck called Loud for Pioneer. Pick another name."),
        decks.save("pioneer", "loud", GOOD, "").toString());
    // The same name for another format is free, and the old one stays.
    assertEquals(
        "mine/any/burn",
        decks.save("any", "burn", GOOD, "mine/standard/Burn").path("id").asString());
    assertEquals("as it was\n", Files.readString(burn));
    // Accepted when it is the deck that was opened.
    assertEquals(
        "mine/standard/Burn",
        decks.save("standard", "Burn", GOOD, "mine/standard/Burn").path("id").asString());
    assertEquals(GOOD, Files.readString(burn));
    // A change of upper and lower case alone renames the deck, on every system.
    assertEquals(
        "mine/standard/burn",
        decks.save("standard", "burn", "60 Island", "mine/standard/Burn").path("id").asString());
    assertEquals(
        List.of("mine/standard/burn"),
        Decks.ids(folder, "").stream().filter(id -> id.startsWith("mine/standard/")).toList());
    assertEquals("Deck\n60 Island\n", decks.read("mine/standard/burn").get("text").asString());
    assertEquals(
        "mine/standard/Burn",
        decks.save("standard", "Burn", GOOD, "mine/standard/burn").path("id").asString());
    assertEquals(GOOD, decks.read("mine/standard/Burn").path("text").asString());

    // Two at once with one name: one of them is told.
    List<CompletableFuture<ObjectNode>> both = new ArrayList<>();
    try {
      Files.writeString(folder.resolve("runtime/busy"), "");
      int runs = runs(folder, "pid").size();
      for (String name : List.of("Twice", "twice")) {
        both.add(CompletableFuture.supplyAsync(() -> decks.save("any", name, GOOD, "")));
      }
      until("the first", () -> runs(folder, "pid").size() > runs);
      Thread.sleep(500);
    } finally {
      release(folder, both);
    }
    List<String> said = new ArrayList<>();
    for (var each : both) {
      said.add(
          each.get(30, TimeUnit.SECONDS).path("error").asString().replaceFirst("called \\w+", ""));
    }
    said.sort(null);
    assertEquals(List.of("", "There is already a deck  for Any cards. Pick another name."), said);

    // A deck of that name that comes while this one is checked: asked again before the write, under
    // the lock that every save takes.
    CompletableFuture<ObjectNode> late;
    List<Future<?>> held = new ArrayList<>();
    try {
      synchronized (decks) {
        int before = runs(folder, "in").size();
        late = CompletableFuture.supplyAsync(() -> decks.save("any", "Late", GOOD, ""));
        held.add(late);
        until("the check", () -> runs(folder, "in").size() > before);
        until("its end", () -> runs(folder, "pid").keySet().stream().noneMatch(TableTest::alive));
        Thread.sleep(500);
        assertFalse(late.isDone(), "a save does not wait for the other");
        write(folder, "mine/any/late.txt", "first\n");
      }
    } finally {
      release(folder, held);
    }
    assertEquals(
        error("There is already a deck called late for Any cards. Pick another name."),
        late.get(30, TimeUnit.SECONDS).toString());

    // A write that fails leaves the old file, and no part of the new one.
    Path mine = burn.getParent();
    write(folder, "mine/standard/Burn.txt", "as it was\n");
    Files.setPosixFilePermissions(mine, PosixFilePermissions.fromString("r-xr-xr-x"));
    try {
      assertEquals(
          error("The deck could not be saved: permission denied"),
          decks.save("standard", "Burn", GOOD, "mine/standard/Burn").toString());
      assertEquals("as it was\n", Files.readString(burn));
    } finally {
      Files.setPosixFilePermissions(mine, PosixFilePermissions.fromString("rwxr-xr-x"));
    }
    // It fails after the part is written: a folder is where the file would go.
    Files.createDirectories(folder.resolve("decks/mine/historic/Stuck.txt/in"));
    Map<String, String> before = files(folder.resolve("decks/mine"));
    String why = decks.save("historic", "Stuck", GOOD, "").path("error").asString();
    assertTrue(why.startsWith("The deck could not be saved: "), why);
    assertFalse(why.contains(folder.toString()) || why.contains("/"), why);
    assertEquals(before, files(folder.resolve("decks/mine")));

    // A link in a folder is replaced, and what it led to stays as it is.
    Path outside = Files.createDirectories(temp.resolve("outside"));
    Files.writeString(outside.resolve("Secret.txt"), "not a deck of yours\n");
    Files.createSymbolicLink(
        folder.resolve("decks/mine/any/Linked.txt"), outside.resolve("Secret.txt"));
    Files.createSymbolicLink(
        folder.resolve("decks/mine/any/Dangling.txt"), outside.resolve("Made.txt"));
    for (String name : List.of("Linked", "Dangling")) {
      assertEquals("", decks.save("any", name, GOOD, "").path("error").asString());
    }
    assertEquals(Map.of("", "", "Secret.txt", "not a deck of yours\n"), files(outside));
    // A file that is made as any other, not for its owner alone.
    write(folder, "mine/any/usual", "");
    // Either of the two saves at once may have won.
    Path won = folder.resolve("decks/mine/any/Twice.txt");
    assertEquals(
        Files.getPosixFilePermissions(folder.resolve("decks/mine/any/usual")),
        Files.getPosixFilePermissions(Files.exists(won) ? won : won.resolveSibling("twice.txt")));
  }

  @Test
  void twoDecksThatDifferInCaseAlone() throws Exception {
    make();
    write(folder, "mine/standard/Burn.txt", "as it was\n");
    Path other = folder.resolve("decks/mine/standard/burn.txt");
    assumeFalse(Files.exists(other), "this file system takes them for one");
    Files.writeString(other, "the other\n");
    assertEquals(
        error("There is already a deck called Burn for Standard. Pick another name."),
        decks.save("standard", "Burn", GOOD, "mine/standard/burn").toString());
    assertEquals("as it was\n", Files.readString(other.resolveSibling("Burn.txt")));
  }

  @Test
  void aDeckThatIsGoneStartsNoGame() throws Exception {
    make();
    assertEquals("There is no such deck.", decks.problem(List.of("mine/any/Gone")));
    assertEquals(Map.of(), runs(folder, "pid"));
  }

  @Test
  void listsDecks() throws Exception {
    make();
    String formats =
        "[{\"id\":\"standard\",\"name\":\"Standard\"},{\"id\":\"pioneer\",\"name\":\"Pioneer\"},"
            + "{\"id\":\"modern\",\"name\":\"Modern\"},{\"id\":\"historic\",\"name\":\"Historic\"},"
            + "{\"id\":\"any\",\"name\":\"Any cards\"},{\"id\":\"brawl\",\"name\":\"Brawl\"},"
            + "{\"id\":\"commander\",\"name\":\"Commander\"}]";
    assertEquals(formats, decks.list().get("formats").toString());
    write(folder, "brawl/torbran.txt", GOOD);
    write(folder, "commander/danitha.txt", GOOD);
    write(folder, "mine/standard/Zoo.txt", GOOD);
    write(folder, "mine/any/apes.txt", GOOD);
    write(folder, "mine/modern/Zoo.txt", GOOD);
    write(folder, "mine/brawl/Mice.txt", GOOD);
    write(folder, "mine/commander/My Deck.txt", GOOD);
    // None of these is a deck.
    for (String path :
        List.of(
            "mine/standard/.hidden.txt",
            "mine/standard/.x.part",
            "mine/standard/my_deck.txt",
            "mine/standard/Bürn.txt",
            "mine/standard/" + "a".repeat(41) + ".txt",
            "mine/standard/notes.md",
            "mine/standard/Loud.TXT",
            "mine/standard/folder.txt/in.txt",
            "mine/standard/deeper/Deep.txt",
            "mine/vintage/Old.txt",
            "mine/Loose.txt",
            ".hidden.txt",
            "brawl/.hidden.txt",
            "mine/brawl/_.txt")) {
      write(folder, path, GOOD);
    }
    Path outside = Files.createDirectories(temp.resolve("outside"));
    Files.writeString(outside.resolve("Secret.txt"), GOOD);
    Files.createSymbolicLink(
        folder.resolve("decks/mine/standard/Linked.txt"), outside.resolve("Secret.txt"));
    Files.createSymbolicLink(folder.resolve("decks/mine/pioneer"), outside);
    Files.createSymbolicLink(folder.resolve("decks/mine/historic"), folder.resolve("decks"));

    List<String> listed = new ArrayList<>();
    for (JsonNode each : decks.list().get("list")) {
      listed.add(
          each.get("id").asString()
              + "|"
              + each.get("name").asString()
              + "|"
              + each.get("format").asString()
              + "|"
              + each.get("mine").asBoolean());
      assertEquals(4, each.size());
    }
    assertEquals(
        List.of(
            "mine/any/apes|apes|any|true",
            "mine/brawl/Mice|Mice|brawl|true",
            "mine/commander/My Deck|My Deck|commander|true",
            "mine/standard/Zoo|Zoo|standard|true",
            "mine/modern/Zoo|Zoo|modern|true",
            "commander/danitha|danitha|commander|false",
            "control|Dimir Control|any|false",
            "red|Mono-Red|any|false",
            "auras|Mono-White Auras|any|false",
            "my_deck|my deck|any|false",
            "brawl/torbran|torbran|brawl|false"),
        listed);
    // The ids for the table: those of the repository first.
    assertEquals(
        List.of(
            "auras",
            "control",
            "my_deck",
            "red",
            "mine/any/apes",
            "mine/standard/Zoo",
            "mine/modern/Zoo"),
        Decks.ids(folder, ""));
    assertEquals(List.of("torbran", "mine/brawl/Mice"), Decks.ids(folder, "brawl"));
    assertEquals(List.of("danitha", "mine/commander/My Deck"), Decks.ids(folder, "commander"));
    assertEquals(Decks.ids(folder, "brawl"), Table.decks(folder, "brawl"));
    assertEquals(Decks.ids(folder, ""), Table.decks(folder));
    Path own = folder.resolve("decks/mine/brawl/Mice.txt");
    assertEquals(own, Decks.file(folder, "brawl", "mine/brawl/Mice"));
    assertEquals(folder.resolve("decks/brawl/torbran.txt"), Decks.file(folder, "brawl", "torbran"));
    assertEquals(folder.resolve("decks/red.txt"), Decks.file(folder, "", "red"));
    // Every entry can be read.
    for (JsonNode each : decks.list().get("list")) {
      JsonNode read = decks.read(each.get("id").asString());
      assertTrue(read.has("text"), read.toString());
    }
    // A file that is not UTF-8 is still read.
    Files.write(folder.resolve("decks/mine/any/apes.txt"), new byte[] {'4', ' ', (byte) 0xE9});
    assertEquals("4 \uFFFD", decks.read("mine/any/apes").get("text").asString());
  }

  private static String unsaved(String why) {
    return error("The deck could not be saved: " + why);
  }

  @Test
  void neverSavesOutsideDecks() throws Exception {
    make();
    Path mine = Files.createDirectories(folder.resolve("decks/mine"));
    Path outside = Files.createDirectories(temp.resolve("outside"));
    Files.writeString(outside.resolve("Burn.txt"), "not a deck of yours\n");
    Map<String, String> before = files(outside);
    // In the place of a format's folder: a link to a folder, one to nothing, one to a file, a file.
    Files.createSymbolicLink(mine.resolve("standard"), outside);
    Files.createSymbolicLink(mine.resolve("pioneer"), temp.resolve("nowhere"));
    Files.createSymbolicLink(mine.resolve("modern"), outside.resolve("Burn.txt"));
    Files.writeString(mine.resolve("historic"), "a file\n");
    assertEquals(
        unsaved("its folder is a link"), decks.save("standard", "New", GOOD, "").toString());
    for (String format : List.of("pioneer", "modern", "historic")) {
      String said = decks.save(format, "New", GOOD, "").toString();
      assertTrue(said.startsWith("{\"error\":\"The deck could not be saved: "), said);
      assertFalse(said.contains("/"), said);
    }
    assertEquals(before, files(outside));
    assertFalse(Files.exists(temp.resolve("nowhere")));
    // A folder that becomes a link while the deck is checked.
    Path any = Files.createDirectories(mine.resolve("any"));
    List<Future<?>> held = new ArrayList<>();
    try {
      Files.writeString(folder.resolve("runtime/busy"), "");
      var save = CompletableFuture.supplyAsync(() -> decks.save("any", "New", GOOD, ""));
      held.add(save);
      until("the check", () -> !runs(folder, "in").isEmpty());
      Files.delete(any);
      Files.createSymbolicLink(any, outside);
      release(folder, held);
      assertEquals(unsaved("its folder is a link"), save.get(30, TimeUnit.SECONDS).toString());
    } finally {
      release(folder, held);
    }
    assertEquals(before, files(outside));

    // decks/mine itself may be a link: only links below it are left out.
    Path kept = Files.createDirectories(temp.resolve("kept"));
    Path other = standIn(temp.resolve("other"));
    Files.createSymbolicLink(other.resolve("decks/mine"), kept);
    Decks synced = new Decks(other);
    assertEquals("mine/any/Away", synced.save("any", "Away", GOOD, "").path("id").asString());
    assertEquals(GOOD, Files.readString(kept.resolve("any/Away.txt")));
    assertTrue(Decks.ids(other, "").contains("mine/any/Away"));
  }

  @Test
  void refusesWhenTheNamesCannotBeSeen() throws Exception {
    make();
    Path burn = folder.resolve("decks/mine/standard/Burn.txt");
    write(folder, "mine/standard/Burn.txt", "as it was\n");
    // Files can be written and renamed here, but not listed.
    Files.setPosixFilePermissions(burn.getParent(), PosixFilePermissions.fromString("-wx------"));
    try {
      for (String was : List.of("", "mine/standard/Burn")) {
        assertEquals(
            unsaved("permission denied"), decks.save("standard", "Burn", GOOD, was).toString());
      }
      assertEquals(Map.of(), runs(folder, "pid"));
    } finally {
      Files.setPosixFilePermissions(burn.getParent(), PosixFilePermissions.fromString("rwxr-xr-x"));
    }
    assertEquals("as it was\n", Files.readString(burn));
  }

  // AC-1 of spec 074
  @Test
  void theCardsOfADeck() throws Exception {
    Path deck = temp.resolve("deck.txt");
    Files.writeString(deck, "4 Lightning Strike\n2 Shock\n\n3x Mountain\n2 Shock\n");
    assertEquals(Set.of("Lightning Strike", "Shock", "Mountain"), Decks.cards(deck));
    Files.writeString(
        deck, "Commander\n1 Danitha Capashen, Paragon\n\nDeck\n1 Sun Titan\n98 Plains\n");
    assertEquals(Set.of("Danitha Capashen, Paragon", "Sun Titan", "Plains"), Decks.cards(deck));
    Files.writeString(
        deck,
        "\uFEFFAbout\nName 4 Colour Soup\n\nDeck\r\n4 Opt (M21) 59\n2 Duress|M19|2\n"
            + "1 Negate (DMU)\n1 Fire // Ice\n1 Wear /// Tear\n  56 Island  \n\nSideboard\n"
            + "2 Duress\nnot a card\n\n[metadata]\n1 Cut Down | SET\n");
    assertEquals(
        Set.of(
            "Opt",
            "Duress",
            "Negate",
            "Fire // Ice",
            "Fire",
            "Ice",
            "Wear // Tear",
            "Wear",
            "Tear",
            "Island",
            "Cut Down"),
        Decks.cards(deck));
    // A byte order mark right before a card.
    Files.writeString(deck, "\uFEFF4 Shock\n56 Mountain\n");
    assertEquals(Set.of("Shock", "Mountain"), Decks.cards(deck));
    assertThrows(IOException.class, () -> Decks.cards(temp.resolve("none.txt")));
  }
}
