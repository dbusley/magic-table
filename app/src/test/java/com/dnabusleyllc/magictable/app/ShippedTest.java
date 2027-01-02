// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.concurrent.CopyOnWriteArrayList;
import java.util.concurrent.ExecutorService;
import java.util.concurrent.Executors;
import java.util.concurrent.Future;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.condition.EnabledOnOs;
import org.junit.jupiter.api.condition.OS;
import org.junit.jupiter.api.io.TempDir;

class ShippedTest {
  private static final String UNPACKING =
      "Unpacking the cards. This takes about a minute, and only after installing.";
  private static final List<String> COPIED =
      List.of(
          "viewer.html",
          "ada.svg",
          "ben.svg",
          "decks/red.txt",
          "decks/brawl/torbran.txt",
          "decks/commander/danitha.txt");

  @TempDir Path temp;

  private static void write(Path file, String text) throws IOException {
    Files.createDirectories(file.getParent());
    Files.writeString(file, text);
  }

  /** A name that ends with a slash is a folder. */
  private static void zip(Path file, Map<String, String> entries) throws IOException {
    Files.createDirectories(file.getParent());
    try (ZipOutputStream out = new ZipOutputStream(Files.newOutputStream(file))) {
      for (var entry : entries.entrySet()) {
        out.putNextEntry(new ZipEntry(entry.getKey()));
        out.write(entry.getValue().getBytes());
        out.closeEntry();
      }
    }
  }

  private static Map<String, String> entries(String card) {
    Map<String, String> entries = new LinkedHashMap<>();
    entries.put("app/Duel.class", "duel");
    entries.put("res/cardsfolder/a/" + card + ".txt", card);
    entries.put("empty/custom/editions/", "");
    return entries;
  }

  /** The folder with the shipped files, as the installer leaves it. */
  static Path shipped(Path folder) throws IOException {
    for (String file : COPIED) {
      write(folder.resolve(file), "shipped " + file);
    }
    zip(folder.resolve("runtime.zip"), entries("shock"));
    return folder;
  }

  /** Every file below `folder`, with its text and the time it was written. */
  private static Map<String, String> files(Path folder) throws IOException {
    Map<String, String> files = new LinkedHashMap<>();
    try (Stream<Path> all = Files.walk(folder)) {
      for (Path file : all.filter(Files::isRegularFile).sorted().toList()) {
        files.put(
            folder.relativize(file).toString().replace('\\', '/'),
            Files.readString(file) + " @" + Files.getLastModifiedTime(file));
      }
    }
    return files;
  }

  private static List<Path> old(Path folder) throws IOException {
    try (Stream<Path> all = Files.list(folder)) {
      return all.filter(p -> p.getFileName().toString().startsWith("runtime.old")).toList();
    }
  }

  @Test
  void keepsWhatThePlayerMade() throws Exception {
    Path from = shipped(temp.resolve("from"));
    Path folder = temp.resolve("Magic Table Files");
    List<String> said = new ArrayList<>();

    Shipped.into(from, folder, said::add);
    assertEquals(List.of(UNPACKING), said);
    for (String file : COPIED) {
      assertEquals("shipped " + file, Files.readString(folder.resolve(file)));
    }
    assertEquals("shock", Files.readString(folder.resolve("runtime/res/cardsfolder/a/shock.txt")));
    assertTrue(Files.isDirectory(folder.resolve("runtime/empty/custom/editions")));
    assertTrue(Files.notExists(folder.resolve("runtime.new")));
    assertEquals(folder.resolve("runtime"), Engine.ready(folder));

    // The player's files, one of them under the name of a shipped deck.
    List<String> own =
        List.of(
            "games/1/summary.json",
            "pictures/off",
            "decks/mine/any/red.txt",
            "decks/mine.txt",
            "friends.txt");
    for (String file : own) {
      write(folder.resolve(file), "own " + file);
    }
    write(from.resolve("decks/mine/any/red.txt"), "not for the player");
    write(from.resolve("games/1/summary.json"), "not for the player");
    write(from.resolve("friends.txt"), "not for the player");
    Map<String, String> before = files(folder);
    for (String file : before.keySet()) {
      Files.setLastModifiedTime(folder.resolve(file), FileTime.fromMillis(1000));
    }
    before = files(folder);
    said.clear();
    Shipped.into(from, folder, said::add);
    assertEquals(List.of(), said);
    before.remove(".running");
    Map<String, String> after = files(folder);
    after.remove(".running");
    assertEquals(before, after);

    zip(from.resolve("runtime.zip"), entries("bolt"));
    write(from.resolve("decks/red.txt"), "newer");
    write(folder.resolve("decks/brawl/torbran.txt"), "changed by the player");
    Shipped.into(from, folder, said::add);
    assertEquals(List.of(UNPACKING), said);
    assertEquals("newer", Files.readString(folder.resolve("decks/red.txt")));
    assertEquals(
        "shipped decks/brawl/torbran.txt",
        Files.readString(folder.resolve("decks/brawl/torbran.txt")));
    assertTrue(Files.exists(folder.resolve("runtime/res/cardsfolder/a/bolt.txt")));
    assertFalse(Files.exists(folder.resolve("runtime/res/cardsfolder/a/shock.txt")));
    assertEquals(List.of(), old(folder));
    for (String file : own) {
      assertEquals("own " + file + " @" + FileTime.fromMillis(1000), files(folder).get(file));
    }

    // Another Magic Table that runs holds the folder, so its cards are not taken away.
    zip(from.resolve("runtime.zip"), entries("newest"));
    said.clear();
    Process running = holder(folder, true);
    try {
      String problem =
          assertThrows(IOException.class, () -> Shipped.into(from, folder, said::add)).getMessage();
      assertEquals("Magic Table is still running. Close its window and start it again.", problem);
      assertEquals(List.of(), said);
      assertTrue(Files.exists(folder.resolve("runtime/res/cardsfolder/a/bolt.txt")));
    } finally {
      running.destroyForcibly().waitFor();
    }
  }

  /** Holds the lock of `folder`, shared or alone, in a Java of its own until its stdin closes. */
  static final class Holder {
    public static void main(String[] args) throws Exception {
      try (FileChannel channel =
          FileChannel.open(
              Path.of(args[0], ".running"), StandardOpenOption.READ, StandardOpenOption.WRITE)) {
        channel.lock(0, Long.MAX_VALUE, Boolean.parseBoolean(args[1]));
        System.out.println("held");
        System.in.readAllBytes();
      }
    }
  }

  private static Process holder(Path folder, boolean shared) throws IOException {
    Process process = java(Holder.class, folder.toString(), "" + shared);
    assertEquals("held", process.inputReader().readLine());
    return process;
  }

  /** One start, in a Java of its own. It begins when a line comes in. */
  static final class Start {
    public static void main(String[] args) throws Exception {
      System.out.println("ready");
      System.in.read();
      Shipped.into(Path.of(args[0]), Path.of(args[1]), line -> {});
    }
  }

  @Test
  void startsAtOnceAllSucceed() throws Exception {
    Path from = shipped(temp.resolve("from"));
    // Many files, so that starts that copy at the same time do meet.
    for (int i = 0; i < 300; i++) {
      write(from.resolve("decks/deck" + i + ".txt"), "deck " + i);
    }
    Path folder = temp.resolve("folder");
    List<Process> starts = new ArrayList<>();
    try {
      for (int i = 0; i < 4; i++) {
        starts.add(java(Start.class, from.toString(), folder.toString()));
      }
      for (Process start : starts) {
        assertEquals("ready", start.inputReader().readLine());
      }
      for (Process start : starts) {
        start.getOutputStream().write('\n');
        start.getOutputStream().flush();
      }
      for (Process start : starts) {
        assertTrue(start.waitFor(60, TimeUnit.SECONDS), "still running");
        assertEquals(0, start.exitValue());
      }
    } finally {
      starts.forEach(Process::destroyForcibly);
    }
    assertEquals("deck 299", Files.readString(folder.resolve("decks/deck299.txt")));
  }

  /** `main` in a Java of its own, with the classes of the tests. */
  private static Process java(Class<?> main, String... args) throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-cp",
                System.getProperty("java.class.path"),
                main.getName()));
    command.addAll(List.of(args));
    return new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start();
  }

  @Test
  void waitsForAStartThatUnpacks() throws Exception {
    Path from = shipped(temp.resolve("from"));
    Path folder = temp.resolve("folder");
    Shipped.into(from, folder, line -> {});
    zip(from.resolve("runtime.zip"), entries("bolt"));
    Shipped.into(from, temp.resolve("other"), line -> {});
    String newStamp = Files.readString(temp.resolve("other/runtime/.stamp"));
    List<String> said = new CopyOnWriteArrayList<>();
    ExecutorService second = Executors.newSingleThreadExecutor();
    try {
      // The first one finishes: the second unpacks nothing and goes on.
      Process first = holder(folder, false);
      try {
        Future<?> start = second.submit(() -> into(from, folder, said));
        assertThrows(TimeoutException.class, () -> start.get(1, TimeUnit.SECONDS));
        write(folder.resolve("runtime/.stamp"), newStamp);
        first.getOutputStream().close();
        start.get(20, TimeUnit.SECONDS);
        assertEquals(List.of(), said);
      } finally {
        first.destroyForcibly().waitFor();
      }
      // The first one is broken off: the second unpacks itself.
      write(folder.resolve("runtime/.stamp"), "old");
      first = holder(folder, false);
      try {
        Future<?> start = second.submit(() -> into(from, folder, said));
        assertThrows(TimeoutException.class, () -> start.get(1, TimeUnit.SECONDS));
        first.destroyForcibly().waitFor();
        start.get(20, TimeUnit.SECONDS);
        assertEquals(List.of(UNPACKING), said);
        assertTrue(Files.exists(folder.resolve("runtime/res/cardsfolder/a/bolt.txt")));
      } finally {
        first.destroyForcibly();
      }
    } finally {
      second.shutdownNow();
    }
  }

  private static Void into(Path from, Path folder, List<String> said) throws IOException {
    Shipped.into(from, folder, said::add);
    return null;
  }

  @Test
  @EnabledOnOs({OS.MAC, OS.LINUX})
  void anOldRuntimeThatStaysStopsNothing() throws Exception {
    Path from = shipped(temp.resolve("from"));
    Path folder = temp.resolve("folder");
    Shipped.into(from, folder, line -> {});
    // An older one that cannot even be read.
    Path closed = Files.createDirectories(folder.resolve("runtime.old-1/x"));
    write(closed.resolve("file"), "old");
    assertTrue(closed.toFile().setReadable(false) && closed.toFile().setExecutable(false));
    // Nothing in this folder can be deleted, as with a file that Windows holds open.
    Path stuck = folder.resolve("runtime/app");
    assertTrue(stuck.toFile().setWritable(false));
    try {
      for (String card : List.of("bolt", "newest")) {
        zip(from.resolve("runtime.zip"), entries(card));
        Shipped.into(from, folder, line -> {});
        assertTrue(Files.exists(folder.resolve("runtime/res/cardsfolder/a/" + card + ".txt")));
      }
    } finally {
      closed.toFile().setReadable(true);
      closed.toFile().setExecutable(true);
      try (Stream<Path> all = Files.walk(folder)) {
        all.filter(Files::isDirectory).forEach(d -> d.toFile().setWritable(true));
      }
    }
    // Once it can be deleted, the next update takes it away.
    zip(from.resolve("runtime.zip"), entries("shock"));
    Shipped.into(from, folder, line -> {});
    assertEquals(List.of(), old(folder));
  }

  @Test
  void neverLeavesHalfARuntime() throws Exception {
    Path from = shipped(temp.resolve("from"));
    Path folder = temp.resolve("folder");
    Shipped.into(from, folder, line -> {});
    Map<String, String> old = files(folder.resolve("runtime"));

    // An archive that ends in the middle: the old runtime stays as it was.
    Map<String, String> bad = entries("bolt");
    bad.put("../outside.txt", "out");
    zip(from.resolve("runtime.zip"), bad);
    assertThrows(IOException.class, () -> Shipped.into(from, folder, line -> {}));
    assertEquals(old, files(folder.resolve("runtime")));
    assertTrue(Files.exists(folder.resolve("runtime.new/app/Duel.class")));

    // What a start that was broken off leaves, also between the two moves.
    write(folder.resolve("runtime.new/res/half.txt"), "half");
    write(folder.resolve("runtime.old/app/old.class"), "old");
    zip(from.resolve("runtime.zip"), entries("bolt"));
    Shipped.into(from, folder, line -> {});
    assertEquals(
        List.of(".stamp", "app/Duel.class", "res/cardsfolder/a/bolt.txt"),
        List.copyOf(files(folder.resolve("runtime")).keySet()));
    assertTrue(Files.notExists(folder.resolve("runtime.new")));
    assertEquals(List.of(), old(folder));

    Path absolute = temp.resolve("absolute.txt").toAbsolutePath();
    int i = 0;
    for (String name :
        List.of(
            "../outside.txt",
            "app/../../outside.txt",
            "..\\outside.txt",
            "app\\..\\..\\outside.txt",
            "C:/outside.txt",
            "C:outside.txt",
            "/outside.txt",
            absolute.toString())) {
      Path empty = temp.resolve("empty" + i++);
      zip(from.resolve("runtime.zip"), Map.of(name, "out"));
      String problem =
          assertThrows(IOException.class, () -> Shipped.into(from, empty, line -> {}), name)
              .getMessage();
      assertEquals("runtime.zip has a name that leads out of its folder: " + name, problem);
      assertTrue(Files.notExists(empty.resolve("runtime")), name);
      try (Stream<Path> all = Files.walk(temp)) {
        assertEquals(
            List.of(),
            all.filter(p -> p.getFileName().toString().endsWith("outside.txt")).toList(),
            name);
      }
      assertTrue(Files.notExists(absolute), name);
      // Nothing came out of the archive at all, under any name.
      try (Stream<Path> all = Files.walk(empty)) {
        assertEquals(
            List.of(empty.resolve(".running")), all.filter(Files::isRegularFile).toList(), name);
      }
    }
  }
}
