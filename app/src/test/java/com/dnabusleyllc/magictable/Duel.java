// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import java.io.BufferedReader;
import java.io.IOException;
import java.io.InputStreamReader;
import java.lang.management.ManagementFactory;
import java.net.InetAddress;
import java.net.InetSocketAddress;
import java.net.ServerSocket;
import java.net.Socket;
import java.net.SocketTimeoutException;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.util.ArrayList;
import java.util.List;
import java.util.concurrent.CountDownLatch;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/**
 * A stand-in with the name of the real class. It plays no Magic: it answers spectate with prepared
 * pictures. Files in the folder of Ada's deck tell it what to do. NAME-2 tells only the second game
 * of a set. It leaves a gamelog.txt that fits its result, or a copy of the file gamelog. One that a
 * test has put in the game's folder stays.
 *
 * <p>A person's seat is asked with json requests. The file views has a view on each line, and the
 * answers go into the file answers. A line may also be WAIT, DROP, DROPPING, HANG, EXIT, RAW text
 * or, after a view, REJECT why, which refuses its first answer. While the file think is there, no
 * question comes. The pictures wait while the file block holds the number of a question that has
 * been asked, and are dropped while the file blind does. The file now is the picture, if it is
 * there.
 */
public class Duel {
  private static final String SMALL =
      "{\"turn\":%d,\"phase\":\"MAIN1\",\"active\":\"Ada\",\"players\":[],\"stack\":[],"
          + "\"nlog\":%d,\"log\":[\"Turn: %d\"],\"cards\":{}}";

  private static Path decks;
  private static List<String> pictures;
  private static String number;
  private static final List<Socket> HELD = new ArrayList<>();
  // Of the person's seat. All that follows is used by the serving thread only.
  private static final List<String> PEOPLE = new ArrayList<>();
  private static final StringBuilder ANSWERS = new StringBuilder();
  private static List<String> views = List.of();
  private static int line;
  private static int decision;
  private static boolean over;
  private static String view = "";

  public static void main(String[] args) throws Exception {
    // A test that fails must not leave this behind.
    Thread cap = new Thread(() -> end(40_000));
    cap.setDaemon(true);
    cap.start();
    BufferedReader in =
        new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8));
    String ada = in.readLine();
    String ben = in.readLine();
    String admin = in.readLine();
    for (String seat : List.of(ada, ben)) {
      if (!seat.split(" ", 3)[1].equals("AI")) {
        PEOPLE.add(seat.split(" ", 3)[1]);
      }
    }
    decks = Path.of(ada.split(" ", 3)[2]).getParent();
    Path out = Path.of(System.getProperty("dir"));
    String[] name = out.getFileName().toString().split("-");
    number = name.length > 2 ? name[2] : "";
    put("stdin", ada + "\n" + ben + "\n" + admin + "\n");
    put("env", System.getenv().toString());
    put("args", String.join("\n", ManagementFactory.getRuntimeMXBean().getInputArguments()));
    put("classpath", System.getProperty("java.class.path"));
    put("command", System.getProperty("sun.java.command"));
    put("pid-" + number, "" + ProcessHandle.current().pid());
    put("pid", "" + ProcessHandle.current().pid());
    if (has("early")) {
      // Bytes, so that the locale has no say.
      System.err.write(read("early").getBytes(StandardCharsets.UTF_8));
      System.err.flush();
      System.exit(1);
    }
    if (has("silent")) {
      Thread.sleep(60_000);
    }
    if (has("slow")) {
      Thread.sleep(Long.parseLong(read("slow").strip()));
    }
    // A short queue for a table that is going to freeze, so that it is soon full.
    ServerSocket server =
        new ServerSocket(
            Integer.getInteger("port"), has("freeze") ? 1 : 50, InetAddress.getLoopbackAddress());
    while (has("hold")) {
      Thread.sleep(20);
    }
    pictures =
        has("pictures")
            ? Files.readAllLines(decks.resolve("pictures"))
            : List.of(SMALL.formatted(1, 1, 1), SMALL.formatted(2, 2, 2));
    if (has("views")) {
      views = Files.readAllLines(decks.resolve(own("views")));
    }
    CountDownLatch shown = new CountDownLatch(1);
    // The key is the first word, as in the real class.
    String key = admin.split(" ")[0];
    Thread serving = new Thread(() -> serve(server, key, shown, out));
    serving.setDaemon(true);
    serving.start();
    // In two halves, as a reader may find it.
    System.out.print("rea");
    System.out.flush();
    Thread.sleep(50);
    System.out.println("dy");
    System.out.flush();
    shown.await();
    Thread.sleep(300);
    if (has("noresult")) {
      System.exit(1);
    }
    result(out);
    Thread.sleep(Long.getLong("linger") * 1000);
  }

  private static void end(long after) {
    try {
      Thread.sleep(after);
    } catch (InterruptedException e) {
      return;
    }
    Runtime.getRuntime().halt(3);
  }

  private static void result(Path out) throws IOException, InterruptedException {
    String text =
        has("result")
            ? read("result")
            : "seed 1\nGAME OVER. Winner: Ada on turn 9 | Ada life 20 | Ben life -2\nseconds 1\n";
    // Forge writes it after the result. Before it here, so that no test depends on the wait.
    log(out, text);
    if (has("half")) {
      Files.writeString(out.resolve("result.txt"), text.substring(0, 12));
      Thread.sleep(400);
    }
    Files.writeString(out.resolve("result.txt"), text);
  }

  /**
   * The winner has the last turn, and Ada that of a draw. The players take turns before it, so
   * Forge's number is not the player's own.
   */
  private static void log(Path out, String result) throws IOException {
    Path file = out.resolve("gamelog.txt");
    if (Files.exists(file)) {
      return;
    }
    if (has("gamelog")) {
      Files.copy(decks.resolve(own("gamelog")), file);
      return;
    }
    Matcher end = Pattern.compile("Winner: (\\w+) on turn (\\d{1,4})\\b").matcher(result);
    if (!end.find()) {
      return;
    }
    String last = end.group(1).equals("Ben") ? "Ben" : "Ada";
    String other = last.equals("Ben") ? "Ada" : "Ben";
    int turns = Integer.parseInt(end.group(2));
    StringBuilder log = new StringBuilder();
    for (int n = 1; n <= turns; n++) {
      String owner = (turns - n) % 2 == 0 ? last : other;
      log.append("Turn: Turn " + n + " (" + owner + ")\n");
      log.append("Phase: " + owner + "'s Untap step\n");
    }
    Files.writeString(file, log);
  }

  private static void serve(ServerSocket server, String admin, CountDownLatch shown, Path out) {
    int next = 0;
    int held = 0;
    while (true) {
      try {
        Socket socket = server.accept();
        BufferedReader in =
            new BufferedReader(
                new InputStreamReader(socket.getInputStream(), StandardCharsets.UTF_8));
        String key = in.readLine();
        List<String> commands = new ArrayList<>();
        for (String x; (x = in.readLine()) != null && !x.equals("\u0004"); ) {
          commands.add(x);
        }
        String answer = "bad key\n";
        if (PEOPLE.contains(key) && !commands.isEmpty() && commands.get(0).equals("json")) {
          answer = json(commands.subList(1, commands.size()));
        } else if (admin.equals(key) && commands.equals(List.of("spectate")) && blind()) {
          answer = "DROP";
        } else if (admin.equals(key) && has("after") && Files.exists(out.resolve("result.txt"))) {
          answer = read("after").strip();
        } else if (admin.equals(key) && commands.equals(List.of("spectate"))) {
          while (asked("block")) {
            put("blocked", "");
            Thread.sleep(20);
          }
          if (has("now")) {
            answer = read("now").strip();
          } else if (has("forever")) {
            answer = SMALL.formatted(++next, next, next);
          } else if (waiting(next)) {
            answer = pictures.get(waitsAt() - 1);
            if (++held == 1) {
              if (has("first")) {
                result(out);
              }
              put("waiting", "");
              put("waiting-" + number, "");
            }
          } else {
            answer = pictures.get(Math.min(next++, pictures.size() - 1));
          }
        }
        if (answer.equals("HANG")) {
          HELD.add(socket);
          put("hanging", "");
          continue;
        }
        if (admin.equals(key) && has("late")) {
          // As it is now, and sent when the test says. Others are served meanwhile.
          sendLater(socket, answer);
          continue;
        }
        if (!answer.equals("DROP")) {
          socket.getOutputStream().write(answer.getBytes(StandardCharsets.UTF_8));
        }
        socket.close();
        if (has("freeze")) {
          freeze(server.getLocalPort());
        }
        // While it waits, the game is not over, although the picture it shows may be the last.
        if (!has("forever") && !waiting(next) && next >= pictures.size() && answered()) {
          shown.countDown();
        }
      } catch (IOException | InterruptedException e) {
        System.err.println(e);
      }
    }
  }

  private static void sendLater(Socket socket, String answer) throws IOException {
    put("held", "");
    new Thread(
            () -> {
              try (socket) {
                while (has("late")) {
                  Thread.sleep(20);
                }
                socket.getOutputStream().write(answer.getBytes(StandardCharsets.UTF_8));
              } catch (IOException | InterruptedException e) {
                System.err.println(e);
              }
            })
        .start();
  }

  /** What the table answers a json request. A line that is no JSON ends with a line break too. */
  private static String json(List<String> commands) throws IOException {
    if (over) {
      put("again", "");
    }
    if (line < views.size()) {
      String next = views.get(line);
      if (next.equals("EXIT")) {
        System.exit(1);
      }
      if (next.equals("HANG")) {
        put("hanging", "");
        return "HANG";
      }
      if (next.equals("DROPPING")) {
        put("dropping", "");
        return "DROP";
      }
      if (next.equals("DROP")) {
        line++;
        return "DROP";
      }
    }
    String refused = "";
    if (!commands.isEmpty()) {
      if (!commands.get(0).equals("D" + decision) || view.isEmpty() || commands.size() != 2) {
        refused = "not the current decision";
      } else if (line < views.size() && views.get(line).startsWith("REJECT ")) {
        refused = views.get(line++).substring(7);
      } else {
        ANSWERS.append(decision).append(' ').append(commands.get(1)).append('\n');
        put("answers", ANSWERS.toString());
        view = "";
      }
    }
    if (view.isEmpty() && !has("think")) {
      if (line < views.size() && views.get(line).equals("WAIT")) {
        line++;
        put("waited", "");
        return "{\"waiting\":true}\n";
      }
      if (line < views.size() && views.get(line).startsWith("CUT ")) {
        // Without the line break, as of a connection that ends too soon.
        return views.get(line++).substring(4);
      }
      if (line < views.size() && views.get(line).startsWith("RAW ")) {
        return views.get(line++).substring(4) + "\n";
      }
      if (line < views.size()) {
        view = views.get(line++);
        put("asked-" + ++decision, "");
      }
    }
    String open = view.isEmpty() ? "" : "\"decision\":" + decision + ",\"view\":" + view;
    if (!refused.isEmpty()) {
      return "{\"rejected\":\"" + refused + "\"" + (open.isEmpty() ? "" : "," + open) + "}\n";
    }
    if (!open.isEmpty()) {
      return "{" + open + "}\n";
    }
    if (has("think") || line < views.size() || views.isEmpty()) {
      return "{\"waiting\":true}\n";
    }
    over = true;
    return "{\"over\":\"GAME OVER. Winner: Ada on turn 9\"}\n";
  }

  /** Whether the person's last question has had its answer. */
  private static boolean answered() {
    return views.isEmpty() || PEOPLE.isEmpty() || line >= views.size() && view.isEmpty();
  }

  private static boolean asked(String name) {
    return has(name) && decision >= Integer.parseInt(read(name).strip());
  }

  private static boolean blind() {
    return asked("blind");
  }

  /** Takes no more questions, and fills its own queue, so that nobody else can even connect. */
  private static void freeze(int port) throws IOException, InterruptedException {
    while (HELD.size() < 100) {
      Socket socket = new Socket();
      try {
        socket.connect(new InetSocketAddress(InetAddress.getLoopbackAddress(), port), 200);
      } catch (SocketTimeoutException e) {
        put("frozen", "");
        Thread.sleep(60_000);
      }
      HELD.add(socket);
    }
  }

  /** The number of the picture to stay at, or 0. */
  private static int waitsAt() {
    return has("wait") ? Integer.parseInt(read("wait").strip()) : 0;
  }

  private static boolean waiting(int shown) {
    return waitsAt() > 0 && shown >= waitsAt() && !has("go");
  }

  private static boolean has(String name) {
    return Files.exists(decks.resolve(own(name)));
  }

  private static String own(String name) {
    String mine = name + "-" + number;
    return Files.exists(decks.resolve(mine)) ? mine : name;
  }

  private static String read(String name) {
    try {
      return Files.readString(decks.resolve(own(name)));
    } catch (IOException e) {
      throw new AssertionError(e);
    }
  }

  /** Whole or not at all, for a test that waits for the file. */
  private static void put(String name, String text) throws IOException {
    Path part = decks.resolve(name + ".part");
    Files.writeString(part, text);
    Files.move(part, decks.resolve(name), StandardCopyOption.ATOMIC_MOVE);
  }
}
