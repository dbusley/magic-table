// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import java.io.IOException;
import java.lang.management.ManagementFactory;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A stand-in with the name of the real class. It speaks its protocol and knows a handful of names.
 *
 * <p>A line of a deck can tell it what to do: HANG stays for good, FAIL ends with 1 after words on
 * stderr, NOISE prints to stdout before the answer, QUIET ends with 0 and no answer, DIES ends with
 * 1 after the answer, HALF gives half an answer, FLOOD fills stderr first, HUGE fills stdout, and
 * PADDED puts so much space before a right answer that its front cannot be kept.
 *
 * <p>It leaves files in runtime/checks, each with its process id: pid-N as it starts, in-N with all
 * of stdin, and args-N. While runtime/deaf is there it does not read, and while runtime/busy is, it
 * does not answer.
 */
public class DeckCheck {
  private static final List<String> CARDS =
      List.of("Mountain", "Island", "Lightning Strike", "Black Lotus", "Test Bear");
  private static final Pattern CARD = Pattern.compile("(\\d{1,4}) (.+)");

  public static void main(String[] args) throws Exception {
    // A test that fails must not leave this behind.
    Thread cap = new Thread(DeckCheck::end);
    cap.setDaemon(true);
    cap.start();
    Path runtime = Path.of(System.getProperty("res")).getParent();
    Path checks = Files.createDirectories(runtime.resolve("checks"));
    long pid = ProcessHandle.current().pid();
    put(
        checks.resolve("args-" + pid),
        String.join("\n", ManagementFactory.getRuntimeMXBean().getInputArguments())
            + "\n"
            + System.getProperty("java.class.path")
            + "\n"
            + System.getProperty("sun.java.command"));
    put(checks.resolve("pid-" + pid), "");
    while (Files.exists(runtime.resolve("deaf"))) {
      Thread.sleep(20);
    }
    String in = new String(System.in.readAllBytes(), StandardCharsets.UTF_8);
    put(checks.resolve("in-" + pid), in);
    while (Files.exists(runtime.resolve("busy"))) {
      Thread.sleep(20);
    }
    List<String> all = new ArrayList<>(Arrays.asList(in.split("\n", -1)));
    for (int at = 0; at < all.size() - 1; ) {
      String[] first = all.get(at++).split(" ");
      List<String> lines = all.subList(at, at += Integer.parseInt(first[1]));
      if (lines.contains("HANG")) {
        Thread.sleep(60_000);
      }
      if (lines.contains("FAIL")) {
        System.err.print("early words\n".repeat(2000) + "the last words\n");
        System.exit(1);
      }
      if (lines.contains("QUIET")) {
        // What was answered before is heard.
        System.out.flush();
        System.exit(0);
      }
      if (lines.contains("FLOOD")) {
        System.err.print("many words\n".repeat(200_000));
      }
      if (lines.contains("HUGE")) {
        System.out.print("much noise\n".repeat(3_000_000));
        System.exit(0);
      }
      if (lines.contains("PADDED")) {
        System.out.print(" ".repeat(20 << 20));
      }
      if (lines.contains("NOISE")) {
        System.out.println("Read cards in 2 seconds");
      }
      String answer = answer(first[0], lines);
      if (lines.contains("HALF")) {
        System.out.print(answer.substring(0, answer.length() / 2));
        System.exit(0);
      }
      System.out.print(answer);
      if (lines.contains("DIES")) {
        System.exit(1);
      }
    }
    System.out.flush();
  }

  /** One line of JSON, with the keys in the order of the real program. */
  private static String answer(String format, List<String> lines) {
    List<String> problems = new ArrayList<>();
    StringBuilder tidy = new StringBuilder("Deck\n");
    boolean usable = true;
    int count = 0;
    int at = 1;
    String legal = Character.toUpperCase(format.charAt(0)) + format.substring(1);
    for (int i = 0; i < lines.size(); i++) {
      String line = lines.get(i).strip();
      if (line.isEmpty()
          || line.equals("Deck")
          || List.of("FLOOD", "DIES", "NOISE", "PADDED").contains(line)) {
        continue;
      }
      Matcher m = CARD.matcher(line);
      if (!m.matches() || !CARDS.contains(m.group(2))) {
        usable = false;
        String why =
            m.matches() ? "there is no card \"" + m.group(2) + "\"" : "is not understood: " + line;
        problems.add(problem(i + 1, why));
        continue;
      }
      tidy.append(line).append('\n');
      count += Integer.parseInt(m.group(1));
      at++;
      if (m.group(2).equals("Black Lotus") && !format.equals("any")) {
        problems.add(problem(at, "Black Lotus is not legal in " + legal));
      }
    }
    if (usable && count < 60) {
      problems.add(0, problem(0, "should have at least 60 cards"));
    }
    return "{\"usable\":"
        + usable
        + ",\"name\":\"\",\"text\":"
        + q(usable ? tidy.toString() : "")
        + ",\"deck\":"
        + count
        + ",\"sideboard\":0,\"commander\":0,\"problems\":["
        + String.join(",", problems)
        + "]}\n";
  }

  private static String problem(int line, String text) {
    return "{\"line\":" + line + ",\"text\":" + q(text) + "}";
  }

  private static String q(String text) {
    StringBuilder b = new StringBuilder("\"");
    for (char c : text.toCharArray()) {
      if (c == '"' || c == '\\') {
        b.append('\\').append(c);
      } else if (c < 0x20) {
        b.append(String.format("\\u%04x", (int) c));
      } else {
        b.append(c);
      }
    }
    return b.append('"').toString();
  }

  private static void put(Path file, String text) throws IOException {
    Path part = file.resolveSibling(file.getFileName() + ".part");
    Files.writeString(part, text);
    Files.move(part, file, StandardCopyOption.ATOMIC_MOVE);
  }

  private static void end() {
    try {
      Thread.sleep(40_000);
    } catch (InterruptedException e) {
      return;
    }
    Runtime.getRuntime().halt(3);
  }
}
