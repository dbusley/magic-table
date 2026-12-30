// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static java.nio.file.StandardOpenOption.CREATE;
import static java.nio.file.StandardOpenOption.READ;
import static java.nio.file.StandardOpenOption.WRITE;

import java.io.File;
import java.io.IOException;
import java.io.InputStream;
import java.io.OutputStream;
import java.nio.channels.FileChannel;
import java.nio.channels.FileLock;
import java.nio.file.AccessDeniedException;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.DigestInputStream;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Collections;
import java.util.HexFormat;
import java.util.List;
import java.util.concurrent.locks.LockSupport;
import java.util.function.Consumer;
import java.util.stream.Stream;
import java.util.zip.ZipEntry;
import java.util.zip.ZipFile;

/** The files that come with the download, brought into the folder that the app works in. */
final class Shipped {
  private static final String RUNNING =
      "Magic Table is still running. Close its window and start it again.";

  /** Brings the shipped files of `from` into `folder`. What a player made there stays. */
  static void into(Path from, Path folder, Consumer<String> say) throws IOException {
    Files.createDirectories(folder);
    Path zip = from.resolve("runtime.zip");
    String mark = mark(zip);
    Path stamp = folder.resolve("runtime/.stamp");
    while (!has(stamp, mark)) {
      try (FileChannel lock = lockFile(folder, ".running")) {
        if (lock.tryLock() != null) {
          if (!has(stamp, mark)) {
            unpack(zip, mark, folder, say);
          }
        } else if (lock.tryLock(0, Long.MAX_VALUE, true) == null) {
          lock.lock(0, Long.MAX_VALUE, true); // Another start unpacks. It is waited for.
        } else if (!has(stamp, mark)) {
          throw new IOException(RUNNING); // An app that runs holds it, with other cards.
        }
      }
    }
    // Starts copy one at a time. Not under .running, which a running app holds.
    try (FileChannel copying = lockFile(folder, ".copying")) {
      copying.lock();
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
  }

  /** Says that this app uses the folder, until it ends or the lock is closed. */
  static FileLock hold(Path folder) throws IOException {
    return lockFile(folder, ".running").lock(0, Long.MAX_VALUE, true);
  }

  /** Every app that runs holds .running shared, and unpacking needs it alone. */
  private static FileChannel lockFile(Path folder, String name) throws IOException {
    // Without WRITE, Java does not make a file that is missing.
    return FileChannel.open(folder.resolve(name), CREATE, READ, WRITE);
  }

  private static boolean has(Path stamp, String mark) {
    try {
      return Files.readString(stamp).equals(mark);
    } catch (IOException e) {
      return false; // Not there, or just being moved away.
    }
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
    say.accept("Unpacking the cards. This takes about a minute, and only after installing.");
    Path runtime = folder.resolve("runtime");
    Path next = folder.resolve("runtime.new");
    delete(next.toFile());
    deleteOld(folder);
    extract(zip, next);
    Files.writeString(next.resolve(".stamp"), mark);
    if (Files.exists(runtime)) {
      try {
        // A name of its own, so that one that could not be deleted is not in the way.
        move(runtime, folder.resolve("runtime.old-" + System.nanoTime()));
      } catch (AccessDeniedException e) {
        throw new IOException(RUNNING); // Windows: a game still has its files open.
      }
    }
    move(next, runtime);
    deleteOld(folder);
  }

  private static void deleteOld(Path folder) throws IOException {
    try (var all = Files.newDirectoryStream(folder, "runtime.old*")) {
      for (Path old : all) {
        delete(old.toFile());
      }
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
      }
      LockSupport.parkNanos(500_000_000);
    }
  }

  /** What cannot be read or deleted stays for the next update, and does not stop this start. */
  private static void delete(File file) {
    File[] inside = Files.isSymbolicLink(file.toPath()) ? null : file.listFiles();
    if (inside != null) {
      for (File each : inside) {
        delete(each);
      }
    }
    file.delete();
  }

  private static void copy(Path from, Path to) throws IOException {
    if (!Files.isRegularFile(to) || Files.mismatch(from, to) != -1) {
      Files.createDirectories(to.getParent());
      Files.copy(from, to, StandardCopyOption.REPLACE_EXISTING);
    }
  }
}
