// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import static org.junit.jupiter.api.Assertions.assertEquals;

import java.util.*;

/** Writes the text a seat was given from the JSON of its views, taken in order. */
final class SeatText {
  private Map<String, Object> view, last = Map.of();

  /**
   * Checks each view against the lines of the transcript that are new with it, answers left out.
   * Returns the number of lines that the last view reaches to.
   */
  static int check(String transcript, List<String> views, String where) {
    List<String> text = List.of(transcript.split("\n", -1));
    SeatText writer = new SeatText();
    int from = 0;
    for (String view : views) {
      Map<String, Object> v = map(Json.read(view));
      String at = where + " line " + v.get("line");
      if (v.containsKey("error")) throw new AssertionError(at + ": " + v.get("error"));
      int to = num(v, "line");
      StringBuilder printed = new StringBuilder();
      for (String line : text.subList(from, to))
        if (!line.startsWith("  > ")) printed.append(line).append('\n');
      String written;
      try {
        written = writer.write(view);
      } catch (RuntimeException | AssertionError e) {
        throw new AssertionError(at + ": " + e + "\nprinted:\n" + printed + "view:\n" + view, e);
      }
      assertEquals(printed.toString(), written, at + "\n" + view);
      from = to;
    }
    return from;
  }

  /** The text between the view before this one and this one, without answers and replies. */
  String write(String json) {
    view = map(Json.read(json));
    StringBuilder b = new StringBuilder();
    boolean table = false;
    for (Object o : list(view, "said")) {
      Map<String, Object> s = map(o);
      String text = str(s, "text");
      switch (str(s, "kind")) {
        case "log" -> {
          table = true;
          line(b, "  | " + text);
        }
        case "error" -> {
          table |= text.startsWith("illegal ");
          line(b, "!! " + text);
        }
        case "note" -> line(b, text);
        case "revealed" -> line(b, revealed(s));
        // Only a person is told these, and the text has no line for them (spec 105).
        case "countered", "chose" -> {}
        default -> throw new AssertionError("said " + s);
      }
    }
    Map<String, Object> q = map(view.get("question"));
    String kind = str(q, "kind");
    // An attack or block that is only asked again does not show the table again. Nothing has
    // happened in between, unless the whole choice was illegal.
    boolean again =
        !table
            && (kind.equals("attack") || kind.equals("block"))
            && kind.equals(str(map(last.getOrDefault("question", Map.of())), "kind"))
            && num(view, "turn") == num(last, "turn");
    last = view;
    switch (kind) {
      case "priority" -> {
        table(b);
        for (Object o : list(q, "choices")) {
          Map<String, Object> c = map(o);
          if (List.of("play", "cast", "activate").contains(str(c, "kind")))
            line(b, "    " + str(c, "id") + " " + label(c));
        }
      }
      case "attack", "block", "choose", "order" -> {
        if (!again && !kind.equals("choose") && !kind.equals("order")) {
          table(b);
          if (kind.equals("block")) attackers(b);
        }
        int min = num(q, "min"), max = num(q, "max");
        line(b, "? " + str(q, "title") + "  [choose " + min + (max != min ? ".." + max : "") + "]");
        List<Object> choices = list(q, "choices");
        if (choices.size() > 45) line(b, "    (" + choices.size() + " options; type the name)");
        else for (Object o : choices) line(b, "    " + str(map(o), "id") + " " + label(map(o)));
      }
      case "name" -> line(b, "? " + str(q, "title"));
      default -> throw new AssertionError("question " + q);
    }
    return b.toString();
  }

  private static void line(StringBuilder b, String x) {
    b.append(x).append('\n');
  }

  private static String revealed(Map<String, Object> s) {
    List<String> names = new ArrayList<>();
    int of = num(s, "of");
    for (Object o : list(s, "cards")) {
      Map<String, Object> c = map(o);
      String name = str(c, "name");
      if (of > 0) names.add(name);
      else
        names.add(
            name.isEmpty()
                // The text has Forge's hidden number without what number(Card) adds.
                ? "Face-down card (H" + (num(c, "id") - 1_000_000) + ")"
                : name + " (" + num(c, "id") + ")");
    }
    String zone = str(s, "zone");
    return of > 0 || names.isEmpty()
        ? "  REVEALED (their "
            + zone
            + ", "
            + names.size()
            + " of "
            + of
            + "): "
            + String.join(", ", names)
        : "  REVEALED (their " + zone + "): [" + String.join(", ", names) + "]";
  }

  private void table(StringBuilder b) {
    Map<String, Object> you = map(view.get("you")), them = map(view.get("them"));
    int pool = 0;
    for (Object n : map(view.getOrDefault("pool", Map.of())).values()) pool += (Integer) n;
    String phase = str(view, "phase");
    line(
        b,
        "== Turn "
            + num(view, "turn")
            + " ("
            + (flag(view, "yourTurn") ? "MINE" : "THEIRS")
            + ") "
            + (phase.isEmpty() ? "null" : phase)
            + " | me "
            + num(you, "life")
            + " life, lib "
            + num(you, "library")
            + " | them "
            + num(them, "life")
            + " life, hand "
            + num(them, "handSize")
            + " | pool "
            + pool);
    for (Map<String, Object> side : List.of(them, you)) {
      Map<String, Integer> lands = new TreeMap<>();
      StringBuilder other = new StringBuilder();
      for (Object o : list(side, "battlefield")) {
        Map<String, Object> c = map(o);
        if (flag(c, "land") && !flag(c, "creature")) {
          String type = str(c, "chosenType");
          lands.merge(
              str(c, "name")
                  + (type.isEmpty() ? "" : "<" + type + ">")
                  + (flag(c, "tapped") ? "(T)" : ""),
              1,
              Integer::sum);
        } else other.append(" | ").append(desc(c));
      }
      line(b, "  " + (side == you ? "MINE " : "THEIRS ") + lands + other);
    }
    line(b, "  MY GY " + names(list(you, "graveyard")));
    line(b, "  THEIR GY " + names(list(them, "graveyard")));
    StringBuilder hand = new StringBuilder();
    for (Object o : list(view, "hand")) hand.append(str(map(o), "name")).append(", ");
    line(b, "  MY HAND: " + hand);
    for (Object o : list(view, "stack")) {
      Map<String, Object> s = map(o);
      line(b, "  STACK: " + str(s, "name") + " by " + str(s, "by") + " - " + str(s, "text"));
    }
  }

  private static Map<String, Integer> names(List<Object> cards) {
    Map<String, Integer> r = new TreeMap<>();
    for (Object o : cards) r.merge(str(map(o), "name"), 1, Integer::sum);
    return r;
  }

  private void attackers(StringBuilder b) {
    List<String> l = new ArrayList<>();
    for (Object o : list(view, "combat")) {
      Map<String, Object> f = map(o);
      int attacked = num(f, "attacked");
      String whom =
          attacked == 0
              ? str(map(view.get("you")), "name")
              : attacked < 0 ? "<Nothing>" : str(find(attacked), "name") + " (" + attacked + ")";
      l.add(desc(find(num(f, "attacker"))) + " -> " + whom);
    }
    line(b, "  ATTACKERS: [" + String.join(", ", l) + "]");
  }

  private Map<String, Object> find(int id) {
    for (String side : List.of("you", "them"))
      for (Object o : list(map(view.get(side)), "battlefield"))
        if (num(map(o), "id") == id) return map(o);
    throw new AssertionError("no card " + id + " on the battlefield");
  }

  /** Built from the other fields for every kind but player and text, so those are tested too. */
  private String label(Map<String, Object> c) {
    String kind = str(c, "kind");
    if (kind.equals("player") || kind.equals("text")) return str(c, "label");
    Map<String, Object> card = map(c.get("card"));
    String name = str(card, "name");
    int id = num(card, "id"), other = num(c, "other"), needs = num(c, "needs");
    return switch (kind) {
      case "play" -> "play " + name + "  id" + id;
      case "cast" -> "cast " + name + " {" + str(c, "cost") + "}  id" + id;
      case "activate" ->
          "activate " + name + " {" + str(c, "cost") + "} " + str(c, "text") + " id" + id;
      case "card" -> desc(card);
      case "trigger" -> name + ": " + str(c, "text");
      case "attack" -> desc(card) + " -> " + (other == 0 ? "player" : desc(find(other)));
      case "block" ->
          desc(card)
              + " blocks "
              + desc(find(other))
              + (needs > 1 ? " (needs " + needs + " blockers)" : "");
      default -> throw new AssertionError("choice " + c);
    };
  }

  private static String desc(Map<String, Object> c) {
    StringBuilder b = new StringBuilder(str(c, "name"));
    if (flag(c, "creature"))
      b.append(" ")
          .append(num(c, "power"))
          .append("/")
          .append(num(c, "toughness"))
          .append(num(c, "damage") > 0 ? " (dmg " + num(c, "damage") + ")" : "");
    if (flag(c, "planeswalker")) b.append(" loyalty ").append(num(c, "loyalty"));
    String zone = str(c, "zone");
    if (zone.equals("Battlefield")) {
      b.append(flag(c, "mine") ? " [mine" : " [theirs");
      if (flag(c, "tapped")) b.append(",tapped");
      if (flag(c, "creature") && flag(c, "sick")) b.append(",sick");
      Map<String, Object> counters = map(c.getOrDefault("counters", Map.of()));
      if (!counters.isEmpty()) {
        List<String> l = new ArrayList<>();
        counters.forEach((k, n) -> l.add((Integer) n > 1 ? k + " x " + n : k));
        b.append(",[").append(String.join(", ", l)).append("]");
      }
      b.append("]");
    } else if (!zone.isEmpty()) b.append(" (").append(zone).append(")");
    return b.append(" id").append(num(c, "id")).toString();
  }

  @SuppressWarnings("unchecked")
  static Map<String, Object> map(Object o) {
    return (Map<String, Object>) o;
  }

  @SuppressWarnings("unchecked")
  static List<Object> list(Map<String, Object> m, String key) {
    return (List<Object>) m.getOrDefault(key, List.of());
  }

  static String str(Map<String, Object> m, String key) {
    return (String) m.getOrDefault(key, "");
  }

  static int num(Map<String, Object> m, String key) {
    return (Integer) m.getOrDefault(key, 0);
  }

  static boolean flag(Map<String, Object> m, String key) {
    return (Boolean) m.getOrDefault(key, false);
  }
}
