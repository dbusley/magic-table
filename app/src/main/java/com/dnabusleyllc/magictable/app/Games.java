// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.IOException;
import java.io.InputStream;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.InvalidPathException;
import java.nio.file.LinkOption;
import java.nio.file.Path;
import java.util.ArrayList;
import java.util.Arrays;
import java.util.List;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import java.util.zip.GZIPInputStream;
import tools.jackson.core.JacksonException;
import tools.jackson.core.json.JsonWriteFeature;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.json.JsonMapper;
import tools.jackson.databind.node.ArrayNode;
import tools.jackson.databind.node.ObjectNode;

/** The finished games on disk. It does not import Spring. */
final class Games {
  /**
   * Writes ASCII, as Python does: a reason can hold half of an emoji, which UTF-8 cannot. A number
   * too large for a double goes out as Infinity, as Python sends it, and not as a text.
   */
  static final JsonMapper JSON =
      JsonMapper.builder()
          .enable(JsonWriteFeature.ESCAPE_NON_ASCII)
          .disable(JsonWriteFeature.WRITE_NAN_AS_STRINGS)
          .build();

  // What Python's [\w-]+ matches. It keeps dots and slashes out of a path.
  private static final Pattern ID = Pattern.compile("[\\p{L}\\p{N}_-]+");

  private final Path games;

  Games(Path folder) {
    games = folder.resolve("games");
  }

  /** What /games answers. */
  ArrayNode list() {
    List<String> names = new ArrayList<>();
    try (Stream<Path> all = Files.list(games)) {
      all.filter(d -> Files.exists(d.resolve("replay.json.gz"), LinkOption.NOFOLLOW_LINKS))
          .map(d -> d.getFileName().toString())
          .filter(name -> !name.startsWith("."))
          .forEach(names::add);
    } catch (IOException e) {
      // No games folder, so no games.
    }
    // By code point, as Python sorts, and with the slash that follows the name in a path.
    names.sort(
        (a, b) ->
            Arrays.compare((b + "/").codePoints().toArray(), (a + "/").codePoints().toArray()));
    ArrayNode list = JSON.createArrayNode();
    for (String name : names.subList(0, Math.min(200, names.size()))) {
      JsonNode summary = JSON.createObjectNode();
      try {
        JsonNode read =
            JSON.readTree(utf8(Files.readAllBytes(games.resolve(name).resolve("summary.json"))));
        if (read.isObject()) {
          summary = read;
        }
      } catch (IOException | JacksonException e) {
        // Missing or unreadable: the defaults.
      }
      ObjectNode game = list.addObject().put("id", name);
      game.set("winner", or(summary, "winner", JSON.getNodeFactory().stringNode("?")));
      game.set("turns", or(summary, "turns", JSON.getNodeFactory().numberNode(0)));
      game.set("label", or(summary, "label", JSON.getNodeFactory().stringNode("")));
    }
    return list;
  }

  private static JsonNode or(JsonNode summary, String field, JsonNode otherwise) {
    return summary.has(field) ? summary.get(field) : otherwise;
  }

  /** What /game answers. */
  ObjectNode game(String id, int from, int feed) {
    if (ID.matcher(id).matches() && !id.equals("live")) {
      try (InputStream in =
          new GZIPInputStream(Files.newInputStream(games.resolve(id).resolve("replay.json.gz")))) {
        if (JSON.readTree(utf8(in.readAllBytes())) instanceof ObjectNode game
            && game.get("frames") instanceof ArrayNode frames
            && game.get("feed") instanceof ArrayNode said) {
          game.set("frames", after(frames, from));
          game.set("feed", after(said, feed));
          return game.put("live", false);
        }
      } catch (IOException | InvalidPathException | JacksonException e) {
        // Not there, damaged, cut off or still being written.
      }
    }
    ObjectNode none = JSON.createObjectNode().put("id", "");
    none.putArray("frames");
    none.putArray("feed");
    none.putObject("cards");
    return none.put("live", false);
  }

  /** Strict, as Python reads: bytes that are not UTF-8 are damage. */
  private static String utf8(byte[] bytes) throws IOException {
    return StandardCharsets.UTF_8.newDecoder().decode(ByteBuffer.wrap(bytes)).toString();
  }

  private static ArrayNode after(ArrayNode all, int from) {
    ArrayNode rest = JSON.createArrayNode();
    for (int i = from; i < all.size(); i++) {
      rest.add(all.get(i));
    }
    return rest;
  }
}
