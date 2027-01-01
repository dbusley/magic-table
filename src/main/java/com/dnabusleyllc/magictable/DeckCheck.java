// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import forge.StaticData;
import forge.deck.Deck;
import forge.deck.DeckFormat;
import forge.deck.DeckSection;
import forge.game.GameFormat;
import forge.game.GameType;
import forge.item.PaperCard;
import java.io.*;
import java.nio.charset.StandardCharsets;
import java.util.*;
import java.util.regex.Matcher;
import java.util.regex.Pattern;

/** The text of a deck: reading it, and checking it against a format. */
public final class DeckCheck {
  /** `line` counts from 1. It is 0 for a problem of the whole deck. */
  record Problem(int line, String text) {}

  /**
   * `section` is a heading. `name` and `printing` are as written, `printing` maybe "". `card` is
   * Forge's name.
   */
  record Entry(int line, String section, int count, String name, String printing, String card) {}

  /** `name` is the one below About, or "". */
  record Read(String name, List<Entry> entries, List<Problem> problems) {
    /** The deck in Arena's format, tidied up. */
    String text() {
      StringBuilder b = new StringBuilder();
      for (Line l : tidy(entries)) b.append(l.text()).append('\n');
      return b.toString();
    }

    /** The deck for Forge, without its companion. */
    Deck deck(String called) {
      Deck d = new Deck(called);
      for (Entry e : entries)
        if (!e.section().equals("Companion"))
          d.getOrCreate(
                  e.section().equals("Deck") ? DeckSection.Main : DeckSection.valueOf(e.section()))
              .add(e.card(), e.count());
      return d;
    }
  }

  static final List<String> FORMATS =
      List.of("standard", "pioneer", "modern", "historic", "any", "brawl", "commander");

  /** The headings of the sections, in the order of the tidy text. */
  private static final List<String> SECTIONS =
      List.of("Commander", "Companion", "Deck", "Sideboard");

  // A count, a name, and then maybe a set in brackets with a number.
  private static final Pattern CARD =
      Pattern.compile("(\\d{1,4})x? (.+?)(?: (\\([A-Za-z0-9]+\\)(?: \\S+)?))?");

  private static final Pattern FIRST =
      Pattern.compile("(" + String.join("|", FORMATS) + ") (\\d{1,6})");

  /** More characters than any deck has. What is sent to the program must not fill the memory. */
  private static final int ROOM = 100_000;

  private static Map<String, GameFormat> lists;

  /** A line of the tidy text, and the card on it, if there is one. */
  private record Line(String text, Entry entry) {}

  private static List<Line> tidy(List<Entry> entries) {
    List<Line> all = new ArrayList<>();
    for (String section : SECTIONS) {
      List<Entry> in = entries.stream().filter(e -> e.section().equals(section)).toList();
      if (in.isEmpty() && !section.equals("Deck")) continue;
      if (!all.isEmpty()) all.add(new Line("", null));
      all.add(new Line(section, null));
      for (Entry e : in) {
        String printing = e.printing().isEmpty() ? "" : " " + e.printing();
        all.add(new Line(e.count() + " " + e.name() + printing, e));
      }
    }
    return all;
  }

  static Read read(String text, GameType type) {
    boolean commander = type.getDeckFormat().hasCommander();
    List<Entry> entries = new ArrayList<>();
    List<Problem> problems = new ArrayList<>();
    String section = "Deck", name = "";
    boolean about = false;
    int at = 0;
    // Without the byte order mark that some editors write.
    for (String l : text.replaceFirst("^\\uFEFF", "").lines().toList()) {
      l = l.trim();
      at++;
      if (l.equals("About") || SECTIONS.contains(l)) {
        about = l.equals("About");
        if (!about) section = l;
        boolean refused =
            commander ? l.equals("Sideboard") || l.equals("Companion") : l.equals("Commander");
        if (refused) problems.add(new Problem(at, "is not understood: " + l));
        continue;
      }
      if (about && l.startsWith("Name ")) name = l.substring(5).trim();
      if (about || l.isEmpty()) continue;
      Matcher m = CARD.matcher(l);
      if (!m.matches()) {
        problems.add(new Problem(at, "is not understood: " + l));
        continue;
      }
      String written = m.group(2), card = card(written);
      if (card == null) problems.add(new Problem(at, "there is no card \"" + written + "\""));
      else
        entries.add(
            new Entry(
                at,
                section,
                Integer.parseInt(m.group(1)),
                written,
                Objects.requireNonNullElse(m.group(3), ""),
                card));
    }
    return new Read(name, entries, problems);
  }

  /** Forge's name for a card as Arena or a person writes it, or null if there is none. */
  static String card(String name) {
    String other =
        name.contains(" /// ") ? name.replace(" /// ", " // ") : name.replace(" // ", " /// ");
    var cards = StaticData.instance().getCommonCards();
    for (String n : new String[] {name, other, name.split(" ///? ", 2)[0]})
      // Forge would make an empty card of a name it does not know.
      if (cards.contains(n)) {
        // It would of a card's second name too, such as Count Dracula, so the card is looked up.
        PaperCard card = cards.getCard(n);
        return (card != null ? card : cards.getAllCards(n).get(0)).getName();
      }
    return null;
  }

  /** What Forge's deck rules say against a deck, in one line, or null. */
  static String rules(Deck d, GameType type) {
    String problem = type.getDeckFormat().getDeckConformanceProblem(d);
    if (problem == null) return null;
    // Forge lists cards one below the other.
    String[] lines = problem.strip().split("\n+");
    String why = lines[0];
    if (lines.length > 1)
      why += " " + String.join(", ", Arrays.copyOfRange(lines, 1, lines.length));
    if (type != GameType.Constructed && why.startsWith("should have"))
      why += " besides the commander";
    return why;
  }

  /** An entry for each card of which there are more than the format allows, at its first copy. */
  private static List<Problem> copies(Read read, GameType type) {
    var cards = StaticData.instance().getCommonCards();
    Map<String, Integer> all = new LinkedHashMap<>(), main = new HashMap<>(), first = new HashMap<>();
    List<Line> lines = tidy(read.entries());
    for (int i = 0; i < lines.size(); i++) {
      Entry e = lines.get(i).entry();
      if (e == null || e.section().equals("Companion")) continue;
      String name = cards.getNormalizedName(e.card());
      all.merge(name, e.count(), Integer::sum);
      if (e.section().equals("Deck")) main.merge(name, e.count(), Integer::sum);
      first.putIfAbsent(name, i + 1);
    }
    List<Problem> problems = new ArrayList<>();
    all.forEach(
        (name, count) -> {
          PaperCard card = cards.getCard(name);
          int allowed = type.getDeckFormat().getMaxCardCopies(card);
          // Forge counts a card with a number of its own in the deck alone.
          int has =
              DeckFormat.canHaveSpecificNumberInDeck(card) == null
                  ? count
                  : main.getOrDefault(name, 0);
          if (has > allowed)
            problems.add(
                new Problem(
                    first.get(name),
                    has
                        + " copies of "
                        + name
                        + ", and "
                        + allowed
                        + (allowed == 1 ? " is allowed" : " are allowed")));
        });
    return problems;
  }

  /** What is wrong with a deck that was read without problems. `format` is one of FORMATS. */
  static List<Problem> check(Read read, String format) {
    if (!FORMATS.contains(format))
      throw new IllegalArgumentException("there is no format " + format);
    List<Problem> problems = new ArrayList<>();
    String whole = rules(read.deck("deck"), Duel.named(format));
    List<Problem> copies = copies(read, Duel.named(format));
    // Forge names one such card. Each has its own entry here (spec 105).
    if (whole != null && !(whole.startsWith("must not contain more than") && !copies.isEmpty()))
      problems.add(new Problem(0, whole));
    problems.addAll(copies);
    if (format.equals("any")) return problems;
    GameFormat legal = lists().get(format);
    var cards = StaticData.instance().getCommonCards();
    List<Line> lines = tidy(read.entries());
    for (int i = 0; i < lines.size(); i++) {
      Entry e = lines.get(i).entry();
      if (e == null || e.section().equals("Companion")) continue;
      PaperCard card = cards.getCard(e.card());
      if (legal.getFilterRules().test(card)) continue;
      String why = legal.getBannedCardNames().contains(card.getName()) ? "banned" : "not legal";
      problems.add(new Problem(i + 1, e.card() + " is " + why + " in " + legal.getName()));
    }
    return problems;
  }

  /** Which sets are legal and which cards are banned, by the names in FORMATS. */
  private static Map<String, GameFormat> lists() {
    if (lists != null) return lists;
    Map<String, GameFormat> found = new HashMap<>();
    File folder = new File(Duel.R, "formats");
    // The reader would make a folder that is not there.
    if (folder.isDirectory())
      for (GameFormat f :
          new GameFormat.Reader(folder, new File(Duel.E, "custom/formats"), false)
              .readAll()
              .values()) found.put(f.getName().toLowerCase(Locale.ROOT), f);
    for (String format : FORMATS)
      if (!format.equals("any") && !found.containsKey(format))
        quit("there is no list for " + format + " in res/formats");
    return lists = found;
  }

  private static void quit(String why) {
    System.err.println("DeckCheck: " + why);
    System.exit(1);
  }

  /** Input that the program cannot go on with. */
  static final class Unreadable extends Exception {
    Unreadable(String why) {
      super(why);
    }
  }

  /** The next line, or null at the end of the input. */
  private static String line(Reader in, int room) throws IOException, Unreadable {
    StringBuilder b = new StringBuilder();
    int c;
    while ((c = in.read()) >= 0 && c != '\n') {
      if (b.length() >= room) throw new Unreadable("the deck is too long");
      b.append((char) c);
    }
    return c < 0 && b.isEmpty() ? null : b.toString();
  }

  /** Answers each block of the input, until it ends. */
  static void answers(Reader in, OutputStream out) throws IOException, Unreadable {
    for (String first; (first = line(in, ROOM)) != null; ) {
      Matcher m = FIRST.matcher(first.trim());
      if (!m.matches())
        throw new Unreadable("this first line is not a format and a number of lines");
      StringBuilder text = new StringBuilder();
      for (int left = Integer.parseInt(m.group(2)); left > 0; left--) {
        String l = line(in, ROOM - text.length());
        if (l == null) throw new Unreadable("the input ended inside a deck");
        text.append(l).append('\n');
        // Empty lines take room too.
        if (text.length() > ROOM) throw new Unreadable("the deck is too long");
      }
      out.write(answer(text.toString(), m.group(1)).getBytes(StandardCharsets.UTF_8));
      out.flush();
    }
  }

  /** One line of JSON for a deck. */
  private static String answer(String text, String format) {
    Read read = read(text, Duel.named(format));
    boolean usable = read.problems().isEmpty();
    StringJoiner problems = new StringJoiner(",", "[", "]");
    for (Problem p : usable ? check(read, format) : read.problems())
      problems.add("{\"line\":" + p.line() + ",\"text\":" + Duel.q(p.text()) + "}");
    Map<String, Integer> counts = new HashMap<>();
    for (Entry e : read.entries()) counts.merge(e.section(), e.count(), Integer::sum);
    return "{\"usable\":"
        + usable
        + ",\"name\":"
        + Duel.q(read.name())
        + ",\"text\":"
        + Duel.q(usable ? read.text() : "")
        + ",\"deck\":"
        + counts.getOrDefault("Deck", 0)
        + ",\"sideboard\":"
        + counts.getOrDefault("Sideboard", 0)
        + ",\"commander\":"
        + counts.getOrDefault("Commander", 0)
        + ",\"problems\":"
        + problems
        + "}\n";
  }

  public static void main(String[] args) throws Exception {
    // Forge prints while it works. Only the answers may reach stdout.
    PrintStream out = System.out;
    System.setOut(System.err);
    Duel.cards();
    lists();
    try {
      answers(new BufferedReader(new InputStreamReader(System.in, StandardCharsets.UTF_8)), out);
    } catch (Unreadable e) {
      quit(e.getMessage());
    }
    // Whatever threads Forge has started must not keep the program.
    System.exit(0);
  }
}
