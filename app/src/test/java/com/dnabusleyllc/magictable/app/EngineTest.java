// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import static com.dnabusleyllc.magictable.app.TableTest.standIn;
import static org.junit.jupiter.api.Assertions.assertArrayEquals;
import static org.junit.jupiter.api.Assertions.assertEquals;
import static org.junit.jupiter.api.Assertions.assertFalse;
import static org.junit.jupiter.api.Assertions.assertThrows;
import static org.junit.jupiter.api.Assertions.assertTrue;

import java.io.IOException;
import java.net.URISyntaxException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.List;
import java.util.Map;
import java.util.TreeMap;
import java.util.concurrent.TimeUnit;
import java.util.stream.Stream;
import org.junit.jupiter.api.Test;
import org.junit.jupiter.api.io.TempDir;

class EngineTest {
  @TempDir Path temp;

  /** What Guard starts: it says what it was given, and then stays or returns. */
  public static final class Echo {
    public static void main(String[] args) throws Exception {
      // halt() does not wait for this. exit() would, for good.
      Runtime.getRuntime().addShutdownHook(new Thread(() -> sleep(args[0].equals("stay"))));
      byte[] given = System.in.readAllBytes();
      System.out.write((String.join(",", args) + "\n").getBytes(StandardCharsets.UTF_8));
      System.out.write(given);
      System.out.write('.');
      System.out.flush();
      sleep(args[0].equals("stay"));
    }

    private static void sleep(boolean long_) {
      try {
        Thread.sleep(long_ ? 30_000 : 0);
      } catch (InterruptedException e) {
        throw new AssertionError(e);
      }
    }
  }

  private static String location(Class<?> c) {
    try {
      return Path.of(c.getProtectionDomain().getCodeSource().getLocation().toURI()).toString();
    } catch (URISyntaxException e) {
      throw new AssertionError(e);
    }
  }

  private static Process guard(String... args) throws IOException {
    List<String> command =
        new ArrayList<>(
            List.of(
                Path.of(System.getProperty("java.home"), "bin", "java").toString(),
                "-cp",
                System.getProperty("java.class.path"),
                "com.dnabusleyllc.magictable.app.Engine$Guard"));
    command.addAll(List.of(args));
    return new ProcessBuilder(command).redirectError(ProcessBuilder.Redirect.INHERIT).start();
  }

  private static void write(Process process, String text) throws IOException {
    process.getOutputStream().write(text.getBytes(StandardCharsets.UTF_8));
    process.getOutputStream().flush();
  }

  @Test
  void guard() throws Exception {
    String three = "Ada AI /a b/café/red.txt\nBen AI /a b/é/auras.txt\n0123456789abcdef\n";
    String expected = "stay,more\n" + three + ".";
    Process process = guard(Echo.class.getName(), "stay", "more");
    try {
      write(process, three + "a fourth line\n");
      byte[] bytes = expected.getBytes(StandardCharsets.UTF_8);
      assertArrayEquals(bytes, process.getInputStream().readNBytes(bytes.length));
      assertTrue(process.isAlive());
      process.getOutputStream().close();
      assertTrue(process.waitFor(20, TimeUnit.SECONDS), "it did not end when stdin closed");
    } finally {
      process.destroyForcibly();
    }
    // Stdin closes before the third line: the class is never started.
    for (String part : List.of("", "one\n", "one\ntwo\n", "one\ntwo\nthree")) {
      Process early = guard(Echo.class.getName(), "stay");
      try {
        write(early, part);
        early.getOutputStream().close();
        assertTrue(early.waitFor(20, TimeUnit.SECONDS), "still there after: " + part);
        assertEquals(0, early.getInputStream().readAllBytes().length, part);
      } finally {
        early.destroyForcibly();
      }
    }
    // A class that returns ends the process, although stdin is still open.
    Process returns = guard(Echo.class.getName(), "return");
    try {
      write(returns, three);
      assertTrue(returns.waitFor(20, TimeUnit.SECONDS), "the watching thread keeps it up");
      assertEquals(0, returns.exitValue());
    } finally {
      returns.destroyForcibly();
    }
    startsTheTable();
  }

  /** The command line and the classpath of the game's process. */
  private void startsTheTable() throws Exception {
    Path folder = standIn(temp.resolve("a é folder"));
    TableTest.tell(folder, "silent", "");
    Path out = Files.createDirectories(folder.resolve("games/out"));
    Path runtime = folder.resolve("runtime");
    String lines =
        "Ada AI " + folder.resolve("decks/red.txt") + "\nBen AI /b c.txt\n00ff00ff00ff00ff\n";
    Process process = Engine.start(runtime, out, 4567, lines);
    try {
      TableTest.untilFile(folder, "pid");
      assertEquals(lines, Files.readString(folder.resolve("decks/stdin")));
      // Stdin stays open, so the game goes on.
      assertTrue(process.isAlive());
      assertEquals(
          List.of(
              "-Xmx3g",
              "-Dstdout.encoding=UTF-8",
              "-Dport=4567",
              "-Ddir=" + out,
              "-Dres=" + runtime.resolve("res"),
              "-Dempty=" + runtime.resolve("empty"),
              "-Dlinger=5"),
          Files.readAllLines(folder.resolve("decks/args")).stream()
              .filter(a -> a.startsWith("-X") || a.startsWith("-D"))
              .toList());
      assertEquals(
          String.join(
              ":",
              runtime.resolve("app").toString(),
              runtime.resolve("lib/a.jar").toString(),
              runtime.resolve("lib/b.jar").toString(),
              location(Engine.class)),
          Files.readString(folder.resolve("decks/classpath")));
      assertFalse(Files.readString(folder.resolve("decks/classpath")).contains("spring"));
      assertEquals(
          "com.dnabusleyllc.magictable.app.Engine$Guard com.dnabusleyllc.magictable.Duel",
          Files.readString(folder.resolve("decks/command")));
      process.getOutputStream().close();
      assertTrue(process.waitFor(20, TimeUnit.SECONDS));
      assertTrue(Files.exists(out.resolve("out.txt")) && Files.exists(out.resolve("err.txt")));
    } finally {
      process.destroyForcibly();
    }
  }

  private static Map<String, String> files(Path folder) throws IOException {
    Map<String, String> files = new TreeMap<>();
    if (Files.exists(folder)) {
      try (Stream<Path> all = Files.walk(folder)) {
        for (Path file : all.toList()) {
          files.put(
              file.toString(),
              Files.getLastModifiedTime(file)
                  + (Files.isRegularFile(file) ? Files.readString(file) : ""));
        }
      }
    }
    return files;
  }

  private static void assertNotReady(Path folder) throws IOException {
    Map<String, String> before = files(folder.resolve("runtime"));
    assertEquals(
        "The card data is not unpacked, or does not match runtime.zip. In "
            + folder
            + ", run: python3 -c \"import runtime; runtime.ready()\"",
        assertThrows(IllegalStateException.class, () -> Engine.ready(folder)).getMessage());
    assertEquals(before, files(folder.resolve("runtime")));
  }

  private static void assertReady(Path folder) throws IOException {
    Map<String, String> before = files(folder.resolve("runtime"));
    assertEquals(folder.resolve("runtime"), Engine.ready(folder));
    assertEquals(before, files(folder.resolve("runtime")));
  }

  @Test
  void runtimeMustMatch() throws IOException {
    Path folder = Files.createDirectories(temp.resolve("folder"));
    assertNotReady(folder);
    Files.writeString(folder.resolve("runtime.zip"), "a small archive");
    assertNotReady(folder);
    Files.createDirectories(folder.resolve("runtime/app"));
    // No stamp, although there is an app.
    assertNotReady(folder);
    Path stamp = folder.resolve("runtime/.stamp");
    String mark = TableTest.sha256("a small archive");
    for (String wrong :
        List.of("", TableTest.sha256("another"), mark.substring(1), mark + "0", "x" + mark)) {
      Files.writeString(stamp, wrong);
      assertNotReady(folder);
    }
    for (String right : List.of(mark, mark + "\n")) {
      Files.writeString(stamp, right);
      assertReady(folder);
    }
    Files.writeString(folder.resolve("runtime.zip"), "a newer archive");
    assertNotReady(folder);
    // Without the archive, what is there is used, as in runtime.py.
    Files.delete(folder.resolve("runtime.zip"));
    assertReady(folder);
    Files.delete(stamp);
    assertReady(folder);
    Files.delete(folder.resolve("runtime/app"));
    assertNotReady(folder);
  }
}
