// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URI;
import java.net.URLEncoder;
import java.net.http.HttpClient;
import java.net.http.HttpRequest;
import java.net.http.HttpResponse.BodySubscriber;
import java.nio.ByteBuffer;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.nio.file.StandardCopyOption;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.security.SecureRandom;
import java.text.Normalizer;
import java.time.Clock;
import java.time.Duration;
import java.util.ArrayList;
import java.util.HashMap;
import java.util.HashSet;
import java.util.HexFormat;
import java.util.LinkedHashSet;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.Set;
import java.util.TreeSet;
import java.util.concurrent.CompletableFuture;
import java.util.concurrent.CompletionStage;
import java.util.concurrent.ExecutionException;
import java.util.concurrent.Flow;
import java.util.concurrent.TimeUnit;
import java.util.concurrent.TimeoutException;
import java.util.stream.Collectors;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

/**
 * The pictures of cards, from Scryfall (spec 056). One thread asks, one request at a time, for a
 * card that the page has asked for by its key, and in a game with a friend for all cards of both
 * decks. It does not import Spring.
 */
final class Pictures implements AutoCloseable {
  /** What one request brings. The tests have one of their own that needs no network. */
  interface Net {
    Answer send(URI to, String json) throws IOException, InterruptedException;
  }

  record Answer(int status, byte[] body) {}

  private static final String API = "api.scryfall.com";
  private static final int LARGEST = 5_000_000;
  private static final long AFTER_A_FAILURE = 60_000;
  // What the app itself uses. The tests have their own.
  static final long PAUSE = 1000;
  static final Duration LIMIT = Duration.ofSeconds(10);
  // How long a friend's page waits for the pictures of both decks, at the most.
  private static final long FOR_A_FRIEND = 120_000;

  /** A card that has a key. Its fields are read and written under the lock of the class. */
  private static final class Card {
    final String name;
    // For a token, what it has to fit. Null for a card.
    final Set<String> colors;
    final Set<String> types;
    final String text;
    // A card of prepare() has its name as a person wrote it, until Scryfall says how it is spelled.
    String file;
    boolean written;
    URI address;
    boolean none;
    // Only if the folder cannot be written.
    byte[] picture;

    Card(String name, Set<String> colors, Set<String> types, String text) {
      this.name = name;
      this.colors = colors;
      this.types = types;
      this.text = text;
      String all = colors == null ? name : name + "\n" + colors + "\n" + types + "\n" + text;
      file = sha256(all) + ".webp";
    }
  }

  private final Path folder;
  private final Net net;
  private final Clock clock;
  private final long pause;
  private final SecureRandom random = new SecureRandom();
  // One key for each file, so one for each card and each kind of token.
  private final Map<String, String> keys = new HashMap<>();
  private final Map<String, Card> cards = new HashMap<>();
  private final LinkedHashSet<Card> queue = new LinkedHashSet<>();
  // For a game with a friend (spec 074). The cards of both decks, or null without such a game.
  private List<Card> wanted;
  // Those of them still to be fetched. Nothing else is asked before they are done, or time is up,
  // so that what a page asks for, which may be in a hand, changes nothing of what a friend gets.
  private final LinkedHashSet<Card> first = new LinkedHashSet<>();
  private long until;
  // The ones that had a picture then, or null before. It does not change after.
  private Set<Card> ready;
  // The key of each of them, by its name without case and accents.
  private final Map<String, String> spellings = new HashMap<>();
  // The keys that the friend has been told.
  private final Set<String> given = new HashSet<>();
  private final Thread thread = new Thread(this::fetch, "pictures");
  // Nothing is asked before the first, and the API not before the second.
  private long notBefore;
  private long apiNotBefore;
  private boolean stopped;
  private boolean closed;

  Pictures(Path folder) {
    this(folder, net(HttpClient.newBuilder(), LIMIT), Clock.systemUTC(), PAUSE);
  }

  Pictures(Path folder, Net net, Clock clock, long pauseMillis) {
    this.folder = folder.resolve("pictures");
    this.net = net;
    this.clock = clock;
    pause = pauseMillis;
    thread.setDaemon(true);
    thread.start();
  }

  /** Adds `pictures` to an answer of /game. */
  synchronized void name(ObjectNode game) {
    boolean withFriend = false;
    for (JsonNode pilot : game.path("pilots")) {
      withFriend |= pilot.asString("").equals("a friend");
    }
    ObjectNode pictures = game.putObject("pictures");
    for (var each : game.path("cards").properties()) {
      Card card = card(each.getKey(), each.getValue());
      String key = withFriend ? prepared(card) : null;
      // What is saved under this very name stays the owner's picture.
      if (key == null || !cards.get(key).file.equals(card.file) && saved(card) != null) {
        key = register(card);
      }
      pictures.put(each.getKey(), key);
    }
  }

  /**
   * The key of the card of prepare() that this one is, however the deck writes it, or null. So it
   * is one card, fetched at the start, and not another one that a page asks for.
   */
  private String prepared(Card card) {
    if (card.colors != null) {
      return null;
    }
    String key = spellings.get(plain(card.name));
    for (String side : card.name.split(" // ")) {
      key = key != null ? key : spellings.get(plain(side));
    }
    // Where Scryfall did not know the name as written, the owner's page asks by Forge's.
    return key == null || cards.get(key).none ? null : key;
  }

  /** The name without case and accents. */
  private static String plain(String name) {
    return Normalizer.normalize(name, Normalizer.Form.NFD)
        .replaceAll("\\p{M}", "")
        .toLowerCase(Locale.ROOT);
  }

  /** The key of this card. The first card of a file is the one that the key stands for. */
  private String register(Card card) {
    String key = keys.computeIfAbsent(card.file, file -> key());
    cards.putIfAbsent(key, card);
    return key;
  }

  /** Starts to fetch the pictures of these cards, for a game with a friend. Ends the one before. */
  synchronized void prepare(Set<String> names) {
    // By name, so that the order says nothing about a hand or a deck.
    spellings.clear();
    wanted = new ArrayList<>();
    for (String name : new TreeSet<>(names)) {
      if (!spellings.containsKey(plain(name))) {
        String key = register(new Card(name, null, null, null));
        spellings.put(plain(name), key);
        cards.get(key).written = true;
        wanted.add(cards.get(key));
      }
    }
    ready = null;
    given.clear();
    // Only tokens stay in line. A card from before may be in a hand now, see get().
    first.clear();
    queue.removeIf(c -> c.colors == null);
    for (Card card : wanted) {
      if (!card.none && !stopped && saved(card) == null) {
        first.add(card);
      }
    }
    // Long enough for each to be fetched: a deck of 100 cards has more than two minutes' worth.
    until = clock.millis() + Math.max(FOR_A_FRIEND, 2 * PAUSE * first.size());
    settle();
    notifyAll();
  }

  /** Once they are all done, or time is up, fixes which of them a friend gets. */
  private void settle() {
    // After a refusal the line is empty.
    if (wanted != null && ready == null && (first.isEmpty() || clock.millis() >= until)) {
      ready = wanted.stream().filter(c -> saved(c) != null).collect(Collectors.toSet());
      // What is left goes on, ahead of the rest.
      first.addAll(queue);
      queue.clear();
      queue.addAll(first);
      first.clear();
    }
  }

  /** Adds `pictures` to the answer for a friend, once what prepare() started is over. */
  synchronized void nameForFriend(ObjectNode answer) {
    settle();
    if (ready == null) {
      return;
    }
    ObjectNode pictures = answer.putObject("pictures");
    for (var each : answer.path("cards").properties()) {
      Card shown = card(each.getKey(), each.getValue());
      String key = prepared(shown);
      key = key != null ? key : register(shown);
      Card card = cards.get(key);
      // A token is on the battlefield, where both see it.
      if (card.colors != null || ready.contains(card)) {
        given.add(key);
        pictures.put(each.getKey(), key);
      }
    }
  }

  /** As get(), but only for a key that nameForFriend() may give in this game. Otherwise null. */
  synchronized byte[] getForFriend(String key) {
    if (!given.contains(key)) {
      return null;
    }
    Card card = cards.get(key);
    // Only a token is fetched at a friend's request.
    return card.colors != null ? get(key) : saved(card);
  }

  private static Card card(String name, JsonNode info) {
    if (!name.endsWith(" Token")) {
      return new Card(name, null, null, null);
    }
    Set<String> colors = new TreeSet<>();
    for (char c : info.path("col").asString("").toCharArray()) {
      if ("WUBRG".indexOf(c) >= 0) {
        colors.add("" + c);
      }
    }
    String base = name.substring(0, name.length() - " Token".length());
    return new Card(
        base,
        colors,
        types(info.path("type").asString("")),
        text(info.path("text").asString(""), base));
  }

  private String key() {
    byte[] bytes = new byte[16];
    random.nextBytes(bytes);
    return HexFormat.of().formatHex(bytes);
  }

  /** The picture, an empty array while it is on its way, or null if there is none. */
  synchronized byte[] get(String key) {
    return get(key, false);
  }

  /** The same for the owner's page, which has less fetched while a game with a friend is on. */
  synchronized byte[] get(String key, boolean friendGame) {
    Card card = cards.get(key);
    if (card == null || closed || card.name.isEmpty()) {
      return null;
    }
    byte[] picture = saved(card);
    if (picture != null) {
      return picture;
    }
    if (card.none || stopped) {
      return null;
    }
    // A card of neither deck may be in the owner's hand, and a friend's token must not wait behind
    // it, whoever else has seen it. It is not put in line, and the page asks again.
    if (friendGame && card.colors == null && !wanted.contains(card)) {
      return new byte[0];
    }
    if (!first.contains(card)) {
      queue.add(card);
      notifyAll();
    }
    return new byte[0];
  }

  /** The picture that is here already, or null. */
  private byte[] saved(Card card) {
    if (card.picture != null) {
      return card.picture;
    }
    try {
      byte[] saved = Files.readAllBytes(folder.resolve(card.file));
      return webp(saved) ? saved : null;
    } catch (IOException e) {
      return null; // Not fetched yet.
    }
  }

  @Override
  public void close() {
    synchronized (this) {
      closed = true;
      notifyAll();
    }
    thread.interrupt();
    try {
      thread.join(2000);
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
    }
  }

  private void fetch() {
    try {
      while (true) {
        List<Card> next = next();
        if (next.isEmpty()) {
          return;
        }
        try {
          Card first = next.get(0);
          if (first.address != null) {
            download(first);
          } else if (first.colors == null) {
            collection(next);
          } else {
            search(first);
          }
        } catch (IOException | RuntimeException e) {
          later(next);
        }
      }
    } catch (InterruptedException e) {
      // close()
    }
  }

  /**
   * Waits until something may be asked, and returns what the next request is for. The first in line
   * decides: its picture, or a lookup of up to 75 cards, or of one token. Empty when closed.
   */
  private synchronized List<Card> next() throws InterruptedException {
    while (!closed && !stopped) {
      settle();
      LinkedHashSet<Card> line = first.isEmpty() ? queue : first;
      if (line.isEmpty()) {
        wait();
        continue;
      }
      Card head = line.getFirst();
      List<Card> next =
          head.address == null && head.colors == null
              ? line.stream().filter(c -> c.address == null && c.colors == null).limit(75).toList()
              : List.of(head);
      URI to = head.address;
      boolean api = to == null || API.equalsIgnoreCase(to.getHost());
      long left = Math.max(notBefore, api ? apiNotBefore : 0) - clock.millis();
      if (left <= 0) {
        return next;
      }
      wait(Math.min(left, 50)); // The clock of a test moves by itself.
    }
    return List.of();
  }

  /** After a failure nothing is asked for a while, and these go to the end of the line. */
  private synchronized void later(List<Card> failed) {
    notBefore = clock.millis() + AFTER_A_FAILURE;
    // Only what is still in line: a new game may have taken one out meanwhile.
    for (LinkedHashSet<Card> line : List.of(first, queue)) {
      List<Card> still = failed.stream().filter(line::remove).toList();
      line.addAll(still);
    }
  }

  private void done(Card card) {
    first.remove(card);
    queue.remove(card);
  }

  /**
   * One request. A refusal ends all asking, and anything but 200 is a failure. Null for the status
   * `nothing`, which means that there is nothing to find.
   */
  private byte[] ask(URI to, String json, int nothing) throws IOException, InterruptedException {
    Answer answer;
    try {
      answer = net.send(to, json);
    } finally {
      if (API.equalsIgnoreCase(to.getHost())) {
        synchronized (this) {
          apiNotBefore = clock.millis() + pause;
        }
      }
    }
    if (answer.status() == 401 || answer.status() == 403) {
      synchronized (this) {
        stopped = true;
        queue.clear();
        first.clear();
      }
      System.err.println(
          "Scryfall refused (" + answer.status() + "). No more card pictures until the next start.");
    }
    if (answer.status() == nothing) {
      return null;
    }
    if (answer.status() != 200 || answer.body().length > LARGEST) {
      throw new IOException("status " + answer.status());
    }
    return answer.body();
  }

  private void collection(List<Card> wanted) throws IOException, InterruptedException {
    ObjectNode question = Games.JSON.createObjectNode();
    var identifiers = question.putArray("identifiers");
    wanted.forEach(c -> identifiers.addObject().put("name", c.name));
    URI to = URI.create("https://" + API + "/cards/collection");
    JsonNode found = list(ask(to, Games.JSON.writeValueAsString(question), 0));
    synchronized (this) {
      for (Card card : wanted) {
        JsonNode match = null;
        JsonNode face = null;
        // The card of this name, else one with a face of this name. The order says nothing.
        for (JsonNode each : found.path("data")) {
          JsonNode side = face(each, card.name, card.written);
          String name = each.path("name").asString("");
          boolean whole =
              card.written
                  ? plain(name).equals(plain(card.name))
                  : name.equalsIgnoreCase(card.name);
          if (whole || match == null && side != null) {
            match = each;
            face = side;
          }
        }
        if (card.written && match != null) {
          spell(card, match, face);
        }
        found(card, match, face);
      }
    }
  }

  /**
   * Keeps a picture of prepare() under Scryfall's spelling of the name, which is Forge's too, so
   * that there is one file for the card. Forge calls a split card by both halves.
   */
  private static void spell(Card card, JsonNode match, JsonNode face) {
    boolean both = face == null || match.path("layout").asString("").equals("split");
    String name = (both ? match : face).path("name").asString("");
    card.file = sha256(name) + ".webp";
  }

  private void search(Card token) throws IOException, InterruptedException {
    String query = "!\"" + token.name.replace("\"", "") + "\" is:token";
    URI to =
        URI.create(
            "https://"
                + API
                + "/cards/search?include_extras=true&q="
                + URLEncoder.encode(query, StandardCharsets.UTF_8));
    // 404 is Scryfall's answer when no card matches.
    byte[] body = ask(to, null, 404);
    JsonNode found = body == null ? Games.JSON.createObjectNode() : list(body);
    JsonNode match = null;
    JsonNode face = null;
    Set<String> sizes = new TreeSet<>();
    for (JsonNode each : found.path("data")) {
      JsonNode side = face(each, token.name, false);
      JsonNode one = side != null ? side : each;
      if (one.path("name").asString("").equalsIgnoreCase(token.name) && fits(token, each, one)) {
        sizes.add(one.path("power").asString("") + "/" + one.path("toughness").asString(""));
        if (match == null || address(match, face) == null) {
          match = each;
          face = side;
        }
      }
    }
    // Where they differ in size, or there are more pages, it is not known which this one is.
    boolean sure = sizes.size() == 1 && !found.path("has_more").asBoolean(false);
    synchronized (this) {
      found(token, sure ? match : null, face);
    }
  }

  private static boolean fits(Card token, JsonNode card, JsonNode face) {
    Set<String> colors = new TreeSet<>();
    (face.has("colors") ? face : card).path("colors").forEach(c -> colors.add(c.asString("")));
    return colors.equals(token.colors)
        && types(face.path("type_line").asString("")).equals(token.types)
        && text(face.path("oracle_text").asString(""), token.name).equals(token.text);
  }

  private static JsonNode list(byte[] body) throws IOException {
    JsonNode list = Games.JSON.readTree(body);
    if (!list.path("data").isArray()) {
      throw new IOException("not a list");
    }
    return list;
  }

  private static JsonNode face(JsonNode card, String name, boolean written) {
    for (JsonNode face : card.path("card_faces")) {
      String other = face.path("name").asString("");
      if (written ? plain(other).equals(plain(name)) : other.equalsIgnoreCase(name)) {
        return face;
      }
    }
    return null;
  }

  /** The address of the picture that may be asked, or null. */
  private static URI address(JsonNode card, JsonNode face) {
    String status = card.path("image_status").asString("");
    JsonNode uris = face != null && face.has("image_uris") ? face : card;
    try {
      URI to = URI.create(uris.path("image_uris").path("grid").asString(""));
      String host = to.getHost() == null ? "" : to.getHost().toLowerCase(Locale.ROOT);
      return "https".equals(to.getScheme())
              && (host.equals(API) || host.endsWith(".scryfall.io"))
              && !status.equals("missing")
              && !status.equals("placeholder")
          ? to
          : null;
    } catch (IllegalArgumentException e) {
      return null;
    }
  }

  private void found(Card card, JsonNode match, JsonNode face) {
    card.address = match == null ? null : address(match, face);
    if (card.address == null) {
      card.none = true;
      done(card);
    }
  }

  private void download(Card card) throws IOException, InterruptedException {
    synchronized (this) {
      // Saved already, under the name that Scryfall gave.
      if (card.written && saved(card) != null) {
        card.address = null;
        done(card);
        return;
      }
    }
    byte[] picture = ask(card.address, null, 0);
    if (!webp(picture)) {
      throw new IOException("not WebP");
    }
    synchronized (this) {
      settle(); // Before the picture is there: one that comes too late is not a friend's.
      try {
        save(card.file, picture);
      } catch (IOException e) {
        card.picture = picture;
      }
      card.address = null;
      done(card);
    }
  }

  private void save(String name, byte[] picture) throws IOException {
    Files.createDirectories(folder);
    Path part = Files.createTempFile(folder, name, ".part");
    try {
      Files.write(part, picture);
      Files.move(part, folder.resolve(name), StandardCopyOption.ATOMIC_MOVE);
    } finally {
      Files.deleteIfExists(part);
    }
  }

  private static boolean webp(byte[] bytes) {
    return bytes.length > 12
        && new String(bytes, 0, 4, StandardCharsets.ISO_8859_1).equals("RIFF")
        && new String(bytes, 8, 4, StandardCharsets.ISO_8859_1).equals("WEBP");
  }

  private static Set<String> types(String line) {
    Set<String> types = new TreeSet<>();
    for (String word : line.toLowerCase(Locale.ROOT).split("[^\\p{L}\\p{N}']+")) {
      if (!word.isEmpty() && !word.equals("token")) {
        types.add(word);
      }
    }
    return types;
  }

  /** Rules text without reminder text. Forge writes a new line as a backslash and an n. */
  private static String text(String text, String name) {
    return text.replace("\\n", " ")
        .replace("CARDNAME", name)
        .replaceAll("\\([^)]*\\)", " ")
        .replaceAll("\\s+", " ")
        .strip()
        .toLowerCase(Locale.ROOT);
  }

  private static String sha256(String text) {
    try {
      return HexFormat.of()
          .formatHex(
              MessageDigest.getInstance("SHA-256")
                  .digest(text.getBytes(StandardCharsets.UTF_8)));
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e); // Every Java has it.
    }
  }

  /** The real network: no redirects, and an end after `limit` and 5 MB. */
  static Net net(HttpClient.Builder builder, Duration limit) {
    // HTTP/1.1: over HTTP/2, giving up the body of a refusal fails the whole answer, status and all.
    HttpClient client =
        builder
            .version(HttpClient.Version.HTTP_1_1)
            .followRedirects(HttpClient.Redirect.NEVER)
            .connectTimeout(limit)
            .build();
    return (to, json) -> {
      boolean image = to.getHost().endsWith(".scryfall.io");
      HttpRequest.Builder request =
          HttpRequest.newBuilder(to)
              .header("User-Agent", "MagicTable/1.0")
              .header("Accept", image ? "image/webp" : "application/json");
      if (json != null) {
        request
            .header("Content-Type", "application/json")
            .POST(HttpRequest.BodyPublishers.ofString(json));
      }
      // The status is enough for these. A body that drips or is too large must not hide a refusal.
      var answer =
          client.sendAsync(
              request.build(),
              info ->
                  switch (info.statusCode()) {
                    case 401, 403, 429 -> new Unread();
                    default -> new Limited();
                  });
      try {
        var got = answer.get(limit.toMillis(), TimeUnit.MILLISECONDS);
        return new Answer(got.statusCode(), got.body());
      } catch (ExecutionException | TimeoutException e) {
        throw new IOException(e);
      } finally {
        answer.cancel(true); // Ends the request if it is still on.
      }
    };
  }

  /** A body that is given up before any of it is read. */
  private static final class Unread implements BodySubscriber<byte[]> {
    @Override
    public CompletionStage<byte[]> getBody() {
      return CompletableFuture.completedFuture(new byte[0]);
    }

    @Override
    public void onSubscribe(Flow.Subscription subscription) {
      subscription.cancel();
    }

    @Override
    public void onNext(List<ByteBuffer> buffers) {}

    @Override
    public void onError(Throwable problem) {}

    @Override
    public void onComplete() {}
  }

  /** A body that is given up when it grows past the limit. */
  private static final class Limited implements BodySubscriber<byte[]> {
    private final CompletableFuture<byte[]> body = new CompletableFuture<>();
    private final ByteArrayOutputStream read = new ByteArrayOutputStream();
    private Flow.Subscription subscription;

    @Override
    public CompletionStage<byte[]> getBody() {
      return body;
    }

    @Override
    public void onSubscribe(Flow.Subscription subscription) {
      this.subscription = subscription;
      subscription.request(Long.MAX_VALUE);
    }

    @Override
    public void onNext(List<ByteBuffer> buffers) {
      for (ByteBuffer buffer : buffers) {
        byte[] bytes = new byte[buffer.remaining()];
        buffer.get(bytes);
        read.writeBytes(bytes);
        if (read.size() > LARGEST) {
          subscription.cancel();
          body.completeExceptionally(new IOException("too large"));
          return;
        }
      }
    }

    @Override
    public void onError(Throwable problem) {
      body.completeExceptionally(problem);
    }

    @Override
    public void onComplete() {
      body.complete(read.toByteArray());
    }
  }
}
