// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.charset.StandardCharsets;
import java.nio.file.AccessDeniedException;
import java.nio.file.FileSystemException;
import java.nio.file.Files;
import java.nio.file.LinkOption;
import java.nio.file.NoSuchFileException;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.Comparator;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Set;
import java.util.UUID;
import java.util.concurrent.TimeUnit;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.stream.Collectors;
import java.util.stream.Stream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** The decks in decks/, and a player's own in decks/mine/. */
final class Decks {
  // The formats of a player's own decks. The first five are Constructed.
  private static final List<String> FORMATS =
      List.of("standard", "pioneer", "modern", "historic", "any", "brawl", "commander");
  // So that a name is never a path, a hidden file or an option.
  private static final Pattern NAME =
      Pattern.compile("[A-Za-z0-9](?:[A-Za-z0-9 '-]{0,38}[A-Za-z0-9])?");
  private static final String NONE = "There is no such deck.";
  // A line of a deck, as DeckCheck reads it: a count, a name, and maybe a set with a number.
  private static final Pattern CARD =
      Pattern.compile("\\d{1,4}x? (.+?)(?: \\([A-Za-z0-9]+\\)(?: \\S+)?)?");
  private static final String UNCHECKED =
      "The deck could not be checked. The window that Magic Table runs in says why.";
  private static final Duration WAIT = Duration.ofSeconds(5);
  private static final String UNSAVED = "The deck could not be saved: ";
  // More than any answer takes. What is cut in keep() has passed it.
  private static final int ANSWERS = 8 << 20;

  private final Path folder;
  // Held while the program runs, so that one check runs at a time. Nothing else takes it.
  private final Object checking = new Object();
  // How long the program may take. A test makes it shorter.
  Duration limit = Duration.ofSeconds(30);

  Decks(Path folder) {
    this.folder = folder;
  }

  /** What GET /decks answers. */
  ObjectNode list() {
    ObjectNode answer = Games.JSON.createObjectNode();
    ArrayNode formats = answer.putArray("formats");
    FORMATS.forEach(f -> formats.addObject().put("id", f).put("name", shown(f)));
    Comparator<ObjectNode> order =
        Comparator.<ObjectNode, Boolean>comparing(e -> !e.get("mine").asBoolean())
            // all() has decks of one name in the order of the formats.
            .thenComparing(e -> e.get("name").asString(), String.CASE_INSENSITIVE_ORDER);
    all().stream().map(Decks::entry).sorted(order).forEach(answer.putArray("list")::add);
    return answer;
  }

  /** What GET /deck answers. */
  ObjectNode read(String id) {
    // Only compared with what is there: an id from a request is never made into a path before.
    if (!all().contains(id)) {
      return error(NONE);
    }
    try {
      return entry(id).put("text", text(file(folder, "", id)));
    } catch (IOException e) {
      return error(NONE);
    }
  }

  /** What POST /check answers. */
  ObjectNode check(String format, String text) {
    try {
      Path runtime = Engine.ready(folder);
      if (!FORMATS.contains(format)) {
        return error("Pick a format.");
      }
      if (text.isBlank()) {
        return error("Paste a deck first.");
      }
      return error("").setAll(answers(runtime, List.of(block(format, text))).get(0));
    } catch (IllegalStateException e) {
      return error(e.getMessage());
    }
  }

  /** What POST /save answers. */
  ObjectNode save(String format, String name, String text, String was) {
    if (!NAME.matcher(name).matches()) {
      return error("A deck's name can have up to 40 letters, digits, spaces, - and '.");
    }
    String taken = taken(format, name, was);
    if (!taken.isEmpty()) {
      return error(taken);
    }
    ObjectNode answer = check(format, text);
    if (!answer.path("usable").asBoolean(false)) {
      return answer;
    }
    synchronized (this) {
      // Again: another save may have come while this one was checked.
      taken = taken(format, name, was);
      if (!taken.isEmpty()) {
        return error(taken);
      }
      // The deck that was opened, if only upper and lower case of its name change.
      String mine = "mine/" + format + "/";
      String old =
          was.startsWith(mine) && was.substring(mine.length()).equalsIgnoreCase(name)
              ? was.substring(mine.length())
              : name;
      try {
        write(
            folder.resolve("decks/mine").resolve(format), old, name, answer.get("text").asString());
      } catch (IOException e) {
        return error(UNSAVED + reason(e));
      }
    }
    return answer.put("id", "mine/" + format + "/" + name);
  }

  /**
   * Why a game cannot start with these decks, for the person, or "". Checks only a player's own.
   */
  String problem(List<String> ids) {
    List<String> mine = ids.stream().filter(Decks::own).distinct().toList();
    if (mine.isEmpty()) {
      return "";
    }
    try {
      List<String> blocks = new ArrayList<>();
      for (String id : mine) {
        blocks.add(block(id.split("/")[1], text(file(folder, "", id))));
      }
      List<ObjectNode> answers = answers(Engine.ready(folder), blocks);
      for (int i = 0; i < mine.size(); i++) {
        JsonNode problems = answers.get(i).get("problems");
        if (!problems.isEmpty()) {
          return refusal(mine.get(i), problems);
        }
      }
      return "";
    } catch (IOException e) {
      return NONE;
    } catch (IllegalStateException e) {
      return e.getMessage();
    }
  }

  /**
   * The ids for a format of the table: "", "brawl" or "commander". Those of the repository first.
   */
  static List<String> ids(Path folder, String format) {
    Path decks = folder.resolve("decks");
    List<String> own = format.isEmpty() ? FORMATS.subList(0, 5) : List.of(format);
    Stream<String> mine =
        own.stream()
            .flatMap(
                f -> {
                  Path dir = decks.resolve("mine").resolve(f);
                  return Files.isSymbolicLink(dir)
                      ? Stream.empty()
                      : names(dir, LinkOption.NOFOLLOW_LINKS)
                          .filter(n -> NAME.matcher(n).matches())
                          .map(n -> "mine/" + f + "/" + n);
                })
            .sorted(Comparator.comparing(Table::title, String.CASE_INSENSITIVE_ORDER));
    return Stream.concat(names(decks.resolve(format)), mine).toList();
  }

  /** The file of an id that ids() gave. */
  static Path file(Path folder, String format, String id) {
    return folder.resolve("decks").resolve(own(id) ? "" : format).resolve(id + ".txt");
  }

  /**
   * The names of the cards in this deck file, with the commander and the sideboard, each once. A
   * name with " // " is there as a whole and as each of its two sides.
   */
  static Set<String> cards(Path file) throws IOException {
    Set<String> names = new LinkedHashSet<>();
    // Only a card's line starts with a count, so headings and the deck's name are left out.
    for (String line : text(file).replaceFirst("^\\uFEFF", "").lines().toList()) {
      Matcher card = CARD.matcher(line.split("\\|", 2)[0].strip());
      if (card.matches()) {
        String name = card.group(1).replace(" /// ", " // ");
        names.add(name);
        names.addAll(List.of(name.split(" // ")));
      }
    }
    return names;
  }

  /** What a menu shows: a player's own deck has its format behind it. */
  static String label(String id) {
    String title = Table.title(id);
    return own(id) ? title + " (" + shown(id.split("/")[1]) + ")" : title;
  }

  static boolean own(String id) {
    return id.startsWith("mine/");
  }

  private static String shown(String format) {
    return format.equals("any")
        ? "Any cards"
        : Character.toUpperCase(format.charAt(0)) + format.substring(1);
  }

  /** The names of the decks in this folder, sorted. */
  private static Stream<String> names(Path dir, LinkOption... links) {
    try (Stream<Path> all = Files.list(dir)) {
      return all
          .filter(f -> Files.isRegularFile(f, links))
          .map(f -> f.getFileName().toString())
          .filter(f -> f.endsWith(".txt") && !f.startsWith("."))
          .map(f -> f.substring(0, f.length() - 4))
          .sorted()
          .toList()
          .stream();
    } catch (IOException e) {
      return Stream.empty();
    }
  }

  /** Every id that /decks lists. */
  private List<String> all() {
    return Stream.of("", "brawl", "commander")
        .flatMap(f -> ids(folder, f).stream().map(id -> f.isEmpty() || own(id) ? id : f + "/" + id))
        .toList();
  }

  private static ObjectNode entry(String id) {
    String[] parts = id.split("/");
    String format = own(id) ? parts[1] : parts.length > 1 ? parts[0] : "any";
    return Games.JSON
        .createObjectNode()
        .put("id", id)
        .put("name", Table.title(own(id) ? id : parts[parts.length - 1]))
        .put("format", format)
        .put("mine", own(id));
  }

  private static String text(Path file) throws IOException {
    return new String(Files.readAllBytes(file), StandardCharsets.UTF_8);
  }

  private static ObjectNode error(String text) {
    return Games.JSON.createObjectNode().put("error", text);
  }

  /** Why the name is not free, or "". */
  private String taken(String format, String name, String was) {
    if (!FORMATS.contains(format)) {
      return "";
    }
    try (Stream<Path> all = Files.list(folder.resolve("decks/mine").resolve(format))) {
      // Every file, also NAME.TXT: a Mac would write over it.
      return all.filter(f -> Files.isRegularFile(f, LinkOption.NOFOLLOW_LINKS))
          .map(f -> f.getFileName().toString())
          .filter(f -> f.equalsIgnoreCase(name + ".txt"))
          .filter(f -> !("mine/" + format + "/" + f).equals(was + ".txt"))
          .findFirst()
          .map(
              f ->
                  "There is already a deck called "
                      + f.substring(0, f.length() - 4)
                      + " for "
                      + shown(format)
                      + ". Pick another name.")
          .orElse("");
    } catch (NoSuchFileException e) {
      return "";
    } catch (IOException e) {
      // A folder that cannot be listed can still be written to, over a deck that is not seen.
      return UNSAVED + reason(e);
    }
  }

  /** As a .part file beside it that is then renamed, so that a deck is never half written. */
  private static void write(Path dir, String old, String name, String text) throws IOException {
    Files.createDirectories(dir);
    // A new name each time, which no link can have taken and no other save writes to.
    Path part = dir.resolve("." + UUID.randomUUID() + ".part");
    // Right before the write: createDirectories accepts a link to a folder, which may lead
    // anywhere.
    if (Files.isSymbolicLink(dir)) {
      throw new FileSystemException(null, null, "its folder is a link");
    }
    try {
      Files.writeString(part, text, StandardOpenOption.CREATE_NEW);
      Path file = dir.resolve(name + ".txt");
      Path before = dir.resolve(old + ".txt");
      // Renamed first: a Mac would keep the old name of a file that is written over.
      if (!old.equals(name) && Files.isRegularFile(before, LinkOption.NOFOLLOW_LINKS)) {
        Files.move(before, file, StandardCopyOption.ATOMIC_MOVE);
      }
      Files.move(part, file, StandardCopyOption.ATOMIC_MOVE);
    } finally {
      Files.deleteIfExists(part);
    }
  }

  /** Why a write failed, without a path. */
  private static String reason(IOException e) {
    if (!(e instanceof FileSystemException failed)) {
      return e.getMessage();
    }
    if (failed instanceof AccessDeniedException) {
      return "permission denied";
    }
    return failed.getReason() == null ? "something is in the way" : failed.getReason();
  }

  /** A block of the program's input: the format, the number of lines, and the lines. */
  private static String block(String format, String text) {
    // \R is a line end of any kind. A NUL would be trimmed away, so its line is marked with the
    // sign for it, in front, where no card can have it.
    List<String> lines =
        Arrays.stream(text.split("\\R"))
            .map(l -> l.indexOf(0) < 0 ? l : "\u2400" + l.replace('\0', '\u2400'))
            .toList();
    return format
        + " "
        + lines.size()
        + "\n"
        + lines.stream().map(l -> l + "\n").collect(Collectors.joining());
  }

  private static String refusal(String id, JsonNode problems) {
    String format = id.split("/")[1];
    JsonNode first = problems.get(0);
    int line = first.path("line").asInt(0);
    String why = first.path("text").asString("");
    int more = problems.size() - 1;
    return Table.title(id)
        + (format.equals("any") ? " cannot be played: " : " does not fit " + shown(format) + ": ")
        + (line > 0 ? "line " + line + ": " : "")
        + why
        + (why.endsWith(".") ? "" : ".")
        + (more == 0
            ? ""
            : more == 1 ? " There is 1 more problem." : " There are " + more + " more problems.");
  }

  /**
   * Starts DeckCheck once and reads its answer for each block. IllegalStateException, with the text
   * for the person. No process is left, however it ends.
   */
  private List<ObjectNode> answers(Path runtime, List<String> blocks) {
    synchronized (checking) {
      Process program;
      try {
        program = Engine.run(runtime, "com.dnabusleyllc.magictable.DeckCheck");
      } catch (IOException e) {
        System.err.println(e.getMessage());
        throw new IllegalStateException(UNCHECKED);
      }
      // For an app that ends meanwhile.
      Thread kill = new Thread(program::destroyForcibly);
      ByteArrayOutputStream said = new ByteArrayOutputStream();
      ByteArrayOutputStream complained = new ByteArrayOutputStream();
      try {
        Runtime.getRuntime().addShutdownHook(kill);
        // Each in a thread of its own, so that no full pipe holds another up.
        Thread out = start(() -> keep(program.getInputStream(), ANSWERS, said));
        Thread err = start(() -> keep(program.getErrorStream(), 4096, complained));
        start(
            () -> {
              try (OutputStream in = program.getOutputStream()) {
                in.write(String.join("", blocks).getBytes(StandardCharsets.UTF_8));
              } catch (IOException e) {
                // It has ended. What it answered says how.
              }
            });
        boolean done = program.waitFor(limit.toMillis(), TimeUnit.MILLISECONDS);
        if (!done) {
          end(program);
        }
        // Before end(), which closes the pipes, and with a limit, for one that stays open.
        boolean read = out.join(WAIT) && err.join(WAIT);
        List<ObjectNode> answers =
            done && read && program.exitValue() == 0 && said.size() < ANSWERS
                ? parse(said)
                : List.of();
        if (answers.size() == blocks.size()) {
          return answers;
        }
        System.err.println(
            done
                ? "The deck check ended with exit code " + program.exitValue() + "."
                : "The deck check was stopped: it took too long.");
        List<String> lines = complained.toString(StandardCharsets.UTF_8).lines().toList();
        lines.subList(Math.max(0, lines.size() - 20), lines.size()).forEach(System.err::println);
        throw new IllegalStateException(done ? UNCHECKED : "The check took too long. Try again.");
      } catch (InterruptedException e) {
        Thread.currentThread().interrupt();
        throw new IllegalStateException(UNCHECKED);
      } finally {
        end(program);
        try {
          Runtime.getRuntime().removeShutdownHook(kill);
        } catch (IllegalStateException e) {
          // The app is ending, and the hook runs.
        }
      }
    }
  }

  /** Kills the program and waits until it is gone, so that no answer is given while it is there. */
  private static void end(Process program) {
    program.destroyForcibly();
    program.onExit().completeOnTimeout(program, 5, TimeUnit.SECONDS).join();
  }

  private static Thread start(Runnable work) {
    Thread thread = new Thread(work);
    thread.setDaemon(true);
    thread.start();
    return thread;
  }

  /** Reads to the end, and keeps at least the last `room` bytes and at most twice as many. */
  private static void keep(InputStream from, int room, ByteArrayOutputStream kept) {
    byte[] some = new byte[4096];
    try {
      for (int n; (n = from.read(some)) >= 0; ) {
        kept.write(some, 0, n);
        if (kept.size() > 2 * room) {
          byte[] all = kept.toByteArray();
          kept.reset();
          kept.write(all, all.length - room, room);
        }
      }
    } catch (IOException e) {
      // Closed, as when the program is killed.
    }
  }

  /** The answers, one object on each line, or none if any line is something else. */
  private static List<ObjectNode> parse(ByteArrayOutputStream said) {
    try {
      return said.toString(StandardCharsets.UTF_8)
          .lines()
          .map(Games.JSON::readTree)
          .map(
              answer -> {
                if (!answer.path("usable").isBoolean() || !answer.path("problems").isArray()) {
                  throw new IllegalArgumentException("not an answer");
                }
                return (ObjectNode) answer;
              })
          .toList();
    } catch (RuntimeException e) {
      return List.of();
    }
  }
}
