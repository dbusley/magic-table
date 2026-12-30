// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.channels.OverlappingFileLockException;
import java.nio.file.AccessDeniedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.nio.file.StandardOpenOption;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Collections;
import java.util.Comparator;
import java.util.HexFormat;
import java.util.List;
import java.util.function.Consumer;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** The files that come with the download, brought into the folder that the app works in. */
final class Shipped {
  private static final String RUNNING =
      "Magic Table is still running. Close its window and start it again.";

  /** Every app that runs holds it shared. Unpacking needs it alone. */
  private static final String LOCK = ".running";

  /** Brings the shipped files of `from` into `folder`. What a player made there stays. */
  static void into(Path from, Path folder, Consumer<String> say) throws IOException {
    Files.createDirectories(folder);
    Path zip = from.resolve("runtime.zip");
    String mark = mark(zip);
    Path stamp = folder.resolve("runtime/.stamp");
    if (!Files.isRegularFile(stamp) || !Files.readString(stamp).equals(mark)) {
      unpack(zip, mark, folder, say);
    }
    // Only these are ever written, so games, pictures and decks/mine are never touched.
    for (String file : List.of("viewer.html", "ada.svg", "ben.svg")) {
      copy(from.resolve(file), folder.resolve(file));
    }
    for (String decks : List.of("decks", "decks/brawl", "decks/commander")) {
      try (Stream<Path> all = Files.list(from.resolve(decks))) {
        for (Path deck : all.filter(f -> f.toString().endsWith(".txt")).toList()) {
          copy(deck, folder.resolve(decks).resolve(deck.getFileName()));
        }
      }
    }
  }

  /** Says that this app uses the folder, until it ends or the lock is closed. */
  static FileLock hold(Path folder) throws IOException {
    FileChannel channel =
        FileChannel.open(folder.resolve(LOCK), StandardOpenOption.CREATE, StandardOpenOption.READ);
    return channel.lock(0, Long.MAX_VALUE, true);
  }

  private static String mark(Path zip) throws IOException {
    try (var in =
        new DigestInputStream(Files.newInputStream(zip), MessageDigest.getInstance("SHA-256"))) {
      in.transferTo(OutputStream.nullOutputStream());
      return HexFormat.of().formatHex(in.getMessageDigest().digest());
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e); // Every Java has it.
    }
  }

  private static void unpack(Path zip, String mark, Path folder, Consumer<String> say)
      throws IOException {
    try (FileChannel channel =
        FileChannel.open(
            folder.resolve(LOCK), StandardOpenOption.CREATE, StandardOpenOption.WRITE)) {
      if (!alone(channel)) {
        throw new IOException(RUNNING);
      }
      say.accept("Unpacking the cards. This takes about a minute, and only after installing.");
      Path runtime = folder.resolve("runtime");
      Path next = folder.resolve("runtime.new");
      Path old = folder.resolve("runtime.old");
      delete(next);
      delete(old);
      extract(zip, next);
      Files.writeString(next.resolve(".stamp"), mark);
      if (Files.exists(runtime)) {
        try {
          move(runtime, old);
        } catch (AccessDeniedException e) {
          throw new IOException(RUNNING); // Windows: a game still has its files open.
        }
      }
      move(next, runtime);
      delete(old);
    }
  }

  private static boolean alone(FileChannel channel) throws IOException {
    try {
      return channel.tryLock() != null;
    } catch (OverlappingFileLockException e) {
      return false; // This Java holds it.
    }
  }

  private static void extract(Path zip, Path to) throws IOException {
    try (ZipFile archive = new ZipFile(zip.toFile())) {
      for (ZipEntry entry : Collections.list(archive.entries())) {
        String name = entry.getName();
        // The first two are asked before resolve, which throws for some of these on Windows.
        if (name.contains("\\")
            || name.contains(":")
            || name.startsWith("/")
            || !to.resolve(name).normalize().startsWith(to)) {
          throw new IOException("runtime.zip has a name that leads out of its folder: " + name);
        }
        Path file = to.resolve(name);
        Files.createDirectories(entry.isDirectory() ? file : file.getParent());
        if (!entry.isDirectory()) {
          try (InputStream in = archive.getInputStream(entry)) {
            Files.copy(in, file);
          }
        }
      }
    }
  }

  /** Windows refuses for a moment while a virus scanner reads new files, so it is tried again. */
  private static void move(Path from, Path to) throws IOException {
    for (int again = 20; ; again--) {
      try {
        Files.move(from, to, StandardCopyOption.ATOMIC_MOVE);
        return;
      } catch (AccessDeniedException e) {
        if (again == 0) {
          throw e;
        }
        try {
          Thread.sleep(500);
        } catch (InterruptedException stop) {
          Thread.currentThread().interrupt();
          throw e;
        }
      }
    }
  }

  private static void delete(Path folder) throws IOException {
    if (Files.notExists(folder)) {
      return;
    }
    try (Stream<Path> all = Files.walk(folder)) {
      for (Path file : all.sorted(Comparator.reverseOrder()).toList()) {
        Files.delete(file);
      }
    }
  }

  private static void copy(Path from, Path to) throws IOException {
    if (!Files.isRegularFile(to) || Files.mismatch(from, to) != -1) {
      Files.createDirectories(to.getParent());
      Files.copy(from, to, StandardCopyOption.REPLACE_EXISTING);
    }
  }
}
