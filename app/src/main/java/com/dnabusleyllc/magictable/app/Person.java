// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.net.InetSocketAddress;
import java.net.Socket;
import java.nio.charset.StandardCharsets;
import java.time.Duration;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.HashSet;
import java.util.Set;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * One seat that a person plays: gets its questions from the table and passes on the answers. It
 * does not import Spring.
 */
final class Person {
  /**
   * An open question. `view` is a SeatView as JSON. `names` are the card names for a question that
   * asks for one, or null.
   */
  record Question(int decision, ObjectNode view, JsonNode names) {}

  private static final Duration PATIENCE = Duration.ofSeconds(10);

  private final String name;
  private final int port;
  private final String key;
  private volatile String problem = "";

  // Read and written under the lock of this, which is never held while the table is talked to.
  private Question open;
  private String answer;
  private String refused = "";
  private Socket socket;
  private boolean closed;
  // When the table was first not reached, or 0. Used by the thread of run() alone.
  private long broken;

  Person(String name, int port, String key) {
    this.name = name;
    this.port = port;
    this.key = key;
  }

  /**
   * Talks to the table until the game is over or close() is called. `asked` runs when a question
   * has come.
   */
  void run(Runnable asked) {
    try {
      talk(asked);
    } catch (InterruptedException e) {
      // As if closed.
    } catch (RuntimeException e) {
      // Not the exception's text: it may quote what the table said.
      unreadable();
    }
  }

  private void talk(Runnable asked) throws InterruptedException {
    String send = ""; // An answer and its number, or nothing: then only the question is asked for.
    while (!isClosed()) {
      String said = ask(send);
      if (said == null) {
        if (broken == 0) {
          broken = System.nanoTime();
        } else if (System.nanoTime() - broken >= PATIENCE.toNanos()) {
          problem = name + ": lost the table";
          return;
        }
        pause(100);
        continue;
      }
      broken = 0;
      JsonNode read = Games.JSON.readTree(said);
      if (read.has("over")) {
        return;
      }
      boolean rejected = read.has("rejected");
      if (read.path("waiting").asBoolean(false) || rejected && !read.has("view")) {
        send = "";
        pause(50);
        continue;
      }
      if (!(read.get("view") instanceof ObjectNode view
          && read.path("decision").isIntegralNumber())) {
        unreadable();
        return;
      }
      int decision = read.get("decision").intValue();
      // A reason is kept only if it was the answer to this question that was refused.
      String why =
          rejected && send.startsWith("D" + decision + "\n")
              ? read.get("rejected").asString("")
              : "";
      synchronized (this) {
        if (closed) {
          return;
        }
        open = new Question(decision, view, read.get("names"));
        refused = why;
      }
      asked.run();
      synchronized (this) {
        while (answer == null && !closed) {
          wait();
        }
        send = "D" + decision + "\n" + answer + "\n";
        answer = null;
      }
    }
  }

  private void unreadable() {
    problem =
        name + ": the table cannot show its questions. Its archive may be older than the app.";
  }

  /** One request. null if the connection broke, or close() ended it. */
  private String ask(String send) {
    try (Socket table = new Socket()) {
      synchronized (this) {
        if (closed) {
          return null;
        }
        socket = table;
      }
      table.connect(new InetSocketAddress(ViewerApp.here(), port), 5000);
      table
          .getOutputStream()
          .write((key + "\njson\n" + send + "\u0004\n").getBytes(StandardCharsets.UTF_8));
      // No time limit: the table answers when there is a question, and close() ends the wait.
      String said = new String(table.getInputStream().readAllBytes(), StandardCharsets.UTF_8);
      // Every answer ends its line. One that does not was cut off.
      return said.endsWith("\n") ? said : null;
    } catch (IOException e) {
      return null;
    }
  }

  private synchronized boolean isClosed() {
    return closed;
  }

  private synchronized void pause(long millis) throws InterruptedException {
    if (!closed) {
      wait(millis);
    }
  }

  /** The question that waits for an answer, or null. */
  synchronized Question open() {
    return open;
  }

  /** Why the table refused the last answer without asking again, or "". */
  synchronized String refused() {
    return refused;
  }

  /** Sends an answer. Returns the reason why not, for the person, or "". It does not wait. */
  synchronized String answer(int decision, String answer) {
    if (open == null || open.decision() != decision) {
      return "That question is no longer open.";
    }
    JsonNode question = open.view().path("question");
    // A cost has a minimum and can still be taken back. The table says if this one cannot.
    String title = question.path("title").asString("");
    boolean back =
        "none".equals(answer) && (title.startsWith("COST for ") || title.startsWith("EXTRA for "));
    if (!back && !fits(question, answer)) {
      return "That is not an answer to this question.";
    }
    this.answer = answer;
    open = null;
    refused = "";
    notifyAll();
    return "";
  }

  /** Whether this answers the question: known ids, each once, and as many as it takes. */
  static boolean fits(JsonNode question, String answer) {
    if (question == null || !question.isObject() || answer == null) {
      return false;
    }
    if (question.path("kind").asString("").equals("name")) {
      int length = answer.codePointCount(0, answer.length());
      return length >= 1 && length <= 200 && answer.chars().noneMatch(Character::isISOControl);
    }
    // A view leaves out a number that is 0.
    int min = question.path("min").asInt(0);
    if (answer.equals("none") && min == 0) {
      return true;
    }
    Set<String> ids = new HashSet<>();
    question.path("choices").forEach(c -> ids.add(c.path("id").asString("")));
    List<String> picked = new ArrayList<>(Arrays.asList(answer.split(";", -1)));
    // The order of what stays on top follows `top` (spec 116). The table says if it is complete.
    int top = picked.indexOf("top");
    if (piles(question) && top >= 0 && top < picked.size() - 1) {
      picked.remove(top);
    }
    return picked.size() >= min
        && picked.size() <= question.path("max").asInt(0)
        // Each at most once: what is taken out is not there a second time.
        && picked.stream().allMatch(ids::remove);
  }

  /** Whether this is the question of scry or of surveil. */
  static boolean piles(JsonNode question) {
    String title = question.path("title").asString("");
    return title.startsWith("Put into GRAVEYARD (rest stays on top)")
        || title.startsWith("Put into BOTTOM (rest stays on top)");
  }

  /** Why this seat cannot go on, or "". */
  String problem() {
    return problem;
  }

  /** Ends run(). It does not wait. */
  synchronized void close() {
    closed = true;
    open = null;
    if (socket != null) {
      try {
        socket.close();
      } catch (IOException e) {
        // Closed.
      }
    }
    notifyAll();
  }
}
