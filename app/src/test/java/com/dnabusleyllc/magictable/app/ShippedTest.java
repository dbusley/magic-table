// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardOpenOption;
import java.nio.file.attribute.FileTime;
import java.util.ArrayList;
import java.util.LinkedHashMap;
import java.util.List;
import java.util.Map;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipOutputStream;
import org.junit.jupiter.api.Test;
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
        List.of("games/1/summary.json", "pictures/off", "decks/mine/any/red.txt", "decks/mine.txt");
    for (String file : own) {
      write(folder.resolve(file), "own " + file);
    }
    write(from.resolve("decks/mine/any/red.txt"), "not for the player");
    write(from.resolve("games/1/summary.json"), "not for the player");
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
    assertTrue(Files.notExists(folder.resolve("runtime.old")));
    for (String file : own) {
      assertEquals("own " + file + " @" + FileTime.fromMillis(1000), files(folder).get(file));
    }

    // Another Magic Table that runs holds the folder, so its cards are not taken away.
    zip(from.resolve("runtime.zip"), entries("newest"));
    try (FileChannel channel =
            FileChannel.open(folder.resolve(".running"), StandardOpenOption.READ);
        FileLock lock = channel.lock(0, Long.MAX_VALUE, true)) {
      said.clear();
      String problem =
          assertThrows(IOException.class, () -> Shipped.into(from, folder, said::add)).getMessage();
      assertEquals("Magic Table is still running. Close its window and start it again.", problem);
      assertEquals(List.of(), said);
      assertTrue(Files.exists(folder.resolve("runtime/res/cardsfolder/a/bolt.txt")));
    }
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
    assertTrue(Files.notExists(folder.resolve("runtime.old")));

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
