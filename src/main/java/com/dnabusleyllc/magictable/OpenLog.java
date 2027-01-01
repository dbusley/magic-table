// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable;

import java.util.List;
import java.util.regex.Pattern;
import java.util.stream.Stream;

/** Which lines of Forge's log every player may see. */
public final class OpenLog {
  // The lines of Forge's log that name no card that is hidden, or hidden again.
  private static final List<String> OPEN =
      List.of("Turn: ", "Mulligan: ", "Land: ", "Combat: ", "Discard: ", "Life: ", "Damage: ");
  // Forge puts other lines under Add To Stack too, which name a card in a hand.
  private static final Pattern ADDED =
      Pattern.compile("(?s)Add To Stack: (Ada|Ben) (cast|activated|triggered) .*");
  // The spell stood on the stack for all to see. The other lines of this type may name a hidden
  // card.
  private static final Pattern FIZZLED =
      Pattern.compile("Resolve Stack: [^()\\n]+ ability fizzles\\.");
  private static final List<Pattern> MOVED =
      Stream.of(
              ".+ was put into (Graveyard|Exile) from Battlefield\\.",
              // With another zone in brackets, the sentence does not end with a card's number.
              "(Ada|Ben) milled .+\\(\\d+\\)\\.",
              "Send countered spell to [A-Za-z]+",
              ".+ has moved from Command Zone to (Ada|Ben)'s hand\\.")
          .map(form -> Pattern.compile("Zone Change: " + form))
          .toList();

  private OpenLog() {}

  /**
   * Whether this entry may be shown. `line` is the whole entry, such as "Land: Ada played Mountain
   * (85)".
   */
  public static boolean open(String line) {
    return OPEN.stream().anyMatch(line::startsWith)
        || ADDED.matcher(line).matches()
        || FIZZLED.matcher(line).matches()
        || MOVED.stream().anyMatch(form -> form.matcher(line).matches());
  }
}
