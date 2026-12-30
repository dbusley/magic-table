// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.time.Duration;
import java.util.ArrayList;
import java.util.List;
import java.util.Optional;
import java.util.Set;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.TimeUnit;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** A model's advice to one person's seat. It is given questions, and has no way to answer one. */
final class Coach {
  private static final Set<String> NO_CHOICE = Set.of("pass", "next", "turn", "ok");
  private static final String STOPPED = "The coach stopped.";

  private final Pilots pilots;
  private final Duration limit;
  // All that follows is read and written under the lock of this.
  private String model = ""; // "" is off
  // The name and server that `load` gave. Both are null while the model is not loaded.
  private String found;
  private String url;
  private String measured = "";
  // Why the model could not be loaded, or "".
  private String trouble = "";
  // The `load` while nothing is found, and after that the `ask`.
  private Process running;
  private boolean closed;
  // The open question, or a null view if there is nothing to advise on.
  private int decision;
  private ObjectNode view;
  private long asked;
  // The line about it, {"picks", "why"} or {"problem"}, and when it came.
  private JsonNode advice;
  private long told;
  private boolean seen;

  /** `limit` is how long one piece of advice may take. The app gives 60 seconds. */
  Coach(Pilots pilots, Duration limit) {
    this.pilots = pilots;
    this.limit = limit;
  }

  /** Whether this game may have a coach: one seat is a person and the other an AI. */
  static boolean allowed(Table.Player ada, Table.Player ben) {
    boolean first = "me".equals(ada.pilot());
    if (first == "me".equals(ben.pilot())) {
      return false;
    }
    String other = first ? ben.pilot() : ada.pilot();
    return "ai".equals(other) || Table.Player.local(other);
  }

  /** Whether the person really chooses here. */
  static boolean real(JsonNode question) {
    String kind = question == null ? "" : question.path("kind").asString("");
    if (kind.isEmpty() || kind.equals("name")) {
      return false;
    }
    List<JsonNode> choices = new ArrayList<>();
    for (JsonNode choice : question.path("choices")) {
      if (!choice.path("kind").asString("").equals("tap")) {
        choices.add(choice);
      }
    }
    int min = question.path("min").asInt(0);
    if (choices.size() < 2
        || kind.equals("priority")
            && choices.stream().allMatch(c -> NO_CHOICE.contains(c.path("kind").asString("")))
        || min >= choices.size() && !kind.equals("order")) {
      return false;
    }
    return min != question.path("max").asInt(0)
        || choices.stream().map(c -> withoutId(c.path("label").asString(""))).distinct().count()
            > 1;
  }

  static String withoutId(String label) {
    return label.replaceAll(" id\\d+", "");
  }

  /** Coaches with this model from now on, "local:NAME", or with none for "". It does not wait. */
  synchronized void use(String chosen) {
    String name = chosen.isEmpty() ? "" : chosen.substring("local:".length());
    // The same model is loaded again only if it could not be.
    if (closed || name.equals(model) && trouble.isEmpty()) {
      return;
    }
    kill();
    model = name;
    found = url = null;
    measured = trouble = "";
    advice = null;
    seen = false;
    if (!name.isEmpty()) {
      start("load", Games.JSON.createObjectNode().put("model", name));
    }
  }

  /** The open question and its view, as the page is told them. An older one is dropped. */
  synchronized void ask(int number, ObjectNode shown) {
    answered();
    decision = number;
    asked = System.nanoTime();
    if (!shown.has("error") && real(shown.get("question"))) {
      view = shown;
      advise();
    }
  }

  /** The question has been answered. What the coach would still say of it is dropped. */
  synchronized void answered() {
    // A model that is loading goes on.
    if (found != null) {
      kill();
    }
    view = null;
    advice = null;
    seen = false;
  }

  /** The field `coach` for the page, for this open question or 0. */
  synchronized ObjectNode shown(int open) {
    boolean of = view != null && open == decision;
    String state =
        model.isEmpty()
            ? "off"
            : !trouble.isEmpty() ? "failed" : found == null ? "loading" : of ? state() : "idle";
    boolean one = of && found != null;
    ObjectNode shown =
        Games.JSON
            .createObjectNode()
            .put("state", state)
            .put("model", model)
            .put("measured", measured)
            .put("decision", one ? decision : 0);
    JsonNode said = one && advice != null ? advice : Games.JSON.createObjectNode();
    shown.set("picks", said.has("picks") ? said.get("picks") : Games.JSON.createArrayNode());
    shown.put("why", said.path("why").asString(""));
    shown.put("problem", trouble.isEmpty() ? said.path("problem").asString("") : trouble);
    seen |= one && state.equals("ready");
    return shown;
  }

  /**
   * What is saved of the open question, or null if the coach is off or it is a forced one. The spec
   * does not list it: the table saves this, and `shown` has no seconds.
   */
  synchronized ObjectNode known() {
    if (model.isEmpty() || view == null) {
      return null;
    }
    long end = advice != null || !trouble.isEmpty() ? told : System.nanoTime();
    JsonNode said = advice == null ? Games.JSON.createObjectNode() : advice;
    ObjectNode known =
        Games.JSON
            .createObjectNode()
            .put("model", model)
            .put("state", !trouble.isEmpty() ? "failed" : found == null ? "loading" : state())
            .put("seen", seen)
            .put("seconds", Math.round(Math.max(0, end - asked) / 1e8) / 10.0);
    known.set("picks", said.has("picks") ? said.get("picks") : Games.JSON.createArrayNode());
    known.put("why", said.path("why").asString(""));
    known.put("problem", trouble.isEmpty() ? said.path("problem").asString("") : trouble);
    return known;
  }

  /** Ends what runs. It does not wait. */
  synchronized void close() {
    closed = true;
    kill();
  }

  private String state() {
    return advice == null ? "thinking" : advice.has("picks") ? "ready" : "failed";
  }

  private void kill() {
    if (running != null) {
      // Also what it started, such as the `lms` of a load. That has to come first.
      running.descendants().forEach(ProcessHandle::destroyForcibly);
      running.destroyForcibly();
      running = null;
    }
  }

  private void advise() {
    if (!closed && found != null && view != null) {
      ObjectNode line = Games.JSON.createObjectNode().put("url", url).put("model", found);
      line.set("view", view);
      start("ask", line);
    }
  }

  private void start(String what, ObjectNode line) {
    Process process;
    try {
      process = pilots.coach(what, line);
    } catch (IOException e) {
      read(what, Optional.empty());
      return;
    }
    running = process;
    BlockingQueue<Optional<String>> lines = Pilots.lines(process);
    long patience = what.equals("ask") ? limit.toNanos() : Long.MAX_VALUE;
    Thread waiting =
        new Thread(
            () -> {
              try {
                Optional<String> said = lines.poll(patience, TimeUnit.NANOSECONDS);
                synchronized (this) {
                  // Not one that was killed: what it says is of nothing that is open.
                  if (running == process) {
                    running = null;
                    read(what, said);
                  }
                }
              } catch (InterruptedException e) {
                // Nobody interrupts it.
              } finally {
                process.destroyForcibly();
              }
            },
            "coach.py " + what);
    waiting.setDaemon(true);
    waiting.start();
  }

  /** The line of a process. null if it took too long, and empty if it ended without one. */
  private void read(String what, Optional<String> said) {
    JsonNode line = Pilots.read(said == null ? "" : said.orElse(""));
    String problem =
        line.path("problem").isString()
            ? line.get("problem").asString()
            : said == null ? "The coach took too long." : said.isEmpty() ? STOPPED : "";
    told = System.nanoTime();
    if (what.equals("load")) {
      if (problem.isEmpty() && line.path("model").isString() && line.path("url").isString()) {
        found = line.get("model").asString();
        url = line.get("url").asString();
        measured = line.path("measured").asString("");
        advise();
      } else {
        trouble = problem.isEmpty() ? STOPPED : problem;
      }
    } else if (problem.isEmpty() && usable(line.path("picks"))) {
      advice =
          Games.JSON
              .createObjectNode()
              .<ObjectNode>set("picks", line.get("picks"))
              .put("why", line.path("why").asString(""));
    } else {
      problem = problem.isEmpty() ? "The coach gave no usable answer." : problem;
      advice = Games.JSON.createObjectNode().put("problem", problem);
    }
  }

  private boolean usable(JsonNode picks) {
    if (!(picks instanceof ArrayNode all)) {
      return false;
    }
    // "none" and ";" are how an answer is written, not ids.
    if (all.valueStream().anyMatch(p -> !p.isString() || p.asString().matches("none|.*;.*"))) {
      return false;
    }
    String answer = String.join(";", all.valueStream().map(JsonNode::asString).toList());
    return Person.fits(view.get("question"), all.isEmpty() ? "none" : answer);
  }
}
