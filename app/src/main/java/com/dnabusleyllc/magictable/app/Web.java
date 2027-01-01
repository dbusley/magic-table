// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import jakarta.servlet.Filter;
import jakarta.servlet.FilterChain;
import jakarta.servlet.ServletException;
import jakarta.servlet.ServletRequest;
import jakarta.servlet.ServletResponse;
import jakarta.servlet.http.HttpServlet;
import jakarta.servlet.http.HttpServletRequest;
import jakarta.servlet.http.HttpServletResponse;
import java.io.ByteArrayOutputStream;
import java.io.IOException;
import java.net.URLDecoder;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.security.MessageDigest;
import java.security.NoSuchAlgorithmException;
import java.util.Base64;
import java.util.Collections;
import java.util.List;
import java.util.Locale;
import java.util.Map;
import java.util.regex.Matcher;
import java.util.regex.Pattern;
import java.util.zip.GZIPOutputStream;
import org.apache.catalina.AccessLog;
import org.apache.catalina.connector.Connector;
import org.apache.catalina.connector.Request;
import org.apache.catalina.connector.Response;
import org.apache.catalina.valves.ErrorReportValve;
import org.apache.catalina.valves.ValveBase;
import org.springframework.boot.tomcat.servlet.TomcatServletWebServerFactory;
import org.springframework.boot.web.server.WebServer;
import org.springframework.boot.web.servlet.ServletContextInitializer;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

/** The routes, the checks and the headers. */
final class Web implements Filter {
  private static final String NO_LINK = "This link does not work.";
  private static final Pattern SCRIPT = Pattern.compile("(?s)<script>(.*?)</script>");
  // A weight above 0, as it stands after the name of a coding.
  private static final Pattern WANTED =
      Pattern.compile("(?i)\\s*q\\s*=\\s*(1(\\.0{0,3})?|0\\.(?=\\d{1,3}\\s*$)0*[1-9]\\d*)\\s*");

  private final Path folder;
  private final Games games;
  private final Table table;
  private final Launcher launcher;
  // Null when pictures are off.
  private final Pictures pictures;
  // The setting, or null without --friends.
  private final String friends;
  // The ports of the server, from server(). The friends' port is 0 if there is none.
  private int port;
  private int friendsPort;
  private final byte[] page;
  private final Map<String, String> headers;

  /** `table` is the game of the command line, `launcher` the menu. At most one of them is there. */
  Web(Path folder, Table table, Launcher launcher) {
    this(folder, table, launcher, null);
  }

  /** The same, with the pictures of cards. */
  Web(Path folder, Table table, Launcher launcher, Pictures pictures) {
    this(folder, table, launcher, pictures, null);
  }

  /** The same, with a port for friends if `friends` is the setting. */
  Web(Path folder, Table table, Launcher launcher, Pictures pictures, String friends) {
    this.friends = friends;
    this.pictures = pictures;
    this.folder = folder;
    this.table = table;
    this.launcher = launcher;
    games = new Games(folder);
    String unusable = "There is no usable viewer.html in " + folder + ".";
    try {
      // Read once, so that the policy pins the script that is served.
      page = Files.readAllBytes(folder.resolve("viewer.html"));
    } catch (IOException e) {
      throw new IllegalStateException(unusable);
    }
    // One char for each byte, so the script's bytes come back unchanged.
    Matcher script = SCRIPT.matcher(new String(page, StandardCharsets.ISO_8859_1));
    if (!script.find()) {
      throw new IllegalStateException(unusable);
    }
    String hash = hash(script.group(1).getBytes(StandardCharsets.ISO_8859_1));
    headers =
        Map.of(
            "Cache-Control", "no-store",
            "X-Content-Type-Options", "nosniff",
            "Cross-Origin-Resource-Policy", "same-origin",
            "Referrer-Policy", "no-referrer",
            "X-Frame-Options", "DENY",
            "Content-Security-Policy",
                "default-src 'none'; script-src 'sha256-"
                    + hash
                    + "'; style-src 'unsafe-inline';"
                    + " img-src 'self' data:; connect-src 'self'; base-uri 'none';"
                    + " form-action 'none'; frame-ancestors 'none'");
  }

  private static String hash(byte[] script) {
    try {
      return Base64.getEncoder()
          .encodeToString(MessageDigest.getInstance("SHA-256").digest(script));
    } catch (NoSuchAlgorithmException e) {
      throw new AssertionError(e); // Every Java has it.
    }
  }

  /** A server that listens on 127.0.0.1 only, whatever the settings say. */
  TomcatServletWebServerFactory server(int port) {
    return server(port, 0);
  }

  /** `friendsPort` 0 means that there is none. */
  TomcatServletWebServerFactory server(int port, int friendsPort) {
    this.port = port;
    this.friendsPort = friendsPort;
    TomcatServletWebServerFactory server =
        new TomcatServletWebServerFactory(port) {
          @Override
          public WebServer getWebServer(ServletContextInitializer... initializers) {
            if (friendsPort != 0) {
              // Spring sets up its first connector only, so this one is set up in the same way.
              Connector other = new Connector(getProtocol());
              customizeConnector(other);
              // So that a port taken meanwhile is an error that ViewerApp knows.
              other.setThrowOnFailure(true);
              other.setPort(friendsPort);
              addAdditionalConnectors(other);
            }
            return super.getWebServer(initializers);
          }
        };
    server.setAddress(ViewerApp.here());
    server.addEngineValves(new Headers());
    server.addConnectorCustomizers(
        connector -> {
          connector.setAllowTrace(true); // So that our check answers it.
          connector.setProperty("useKeepAliveResponseHeader", "false");
          // viewer.py never asks for a body before it refuses, so neither do we.
          connector.setProperty("continueResponseTiming", "onRead");
          // viewer.py takes long header lines, such as the cookies of other local pages.
          connector.setProperty("maxHttpRequestHeaderSize", "65536");
        });
    server.addInitializers(
        context -> {
          context.addFilter("web", this).addMappingForUrlPatterns(null, false, "/*");
          // Tomcat runs a filter only on the way to a servlet. This one is never reached.
          context.addServlet("none", new HttpServlet() {}).addMapping("/");
        });
    // Tomcat's page for its own refusals would otherwise repeat the request and show exceptions.
    server.addContextCustomizers(
        context -> {
          ErrorReportValve report = new ErrorReportValve();
          report.setShowReport(false);
          report.setShowServerInfo(false);
          context.getParent().getPipeline().addValve(report);
        });
    return server;
  }

  /** Every request ends here. Nothing is passed on, so Tomcat serves no file of its own. */
  @Override
  public void doFilter(ServletRequest request, ServletResponse response, FilterChain chain)
      throws IOException, ServletException {
    HttpServletRequest asked = (HttpServletRequest) request;
    HttpServletResponse answer = (HttpServletResponse) response;
    String method = asked.getMethod();
    String path = asked.getRequestURI(); // Not decoded, so only the exact path matches.
    String host = asked.getHeader("Host");
    String name = host == null ? "" : host.split(":", -1)[0];
    // By the socket. getServerPort() is from the Host header, which the sender writes. Whatever
    // did not arrive on the owner's port is a friend's.
    boolean friend = friendsPort != 0 && asked.getLocalPort() != port;
    if (!method.equals("GET") && !method.equals("POST")) {
      refuse(answer, 501, "Not supported.");
    } else if (friend
        ? !friends.substring("https://".length()).equals(host)
            || asked.getHeader("Tailscale-Funnel-Request") != null
        : !name.equals("127.0.0.1") && !name.equals("localhost")) {
      refuse(answer, 403, "Forbidden.");
    } else if (method.equals("POST")) {
      post(asked, answer, host, friend);
    } else if ("cross-site".equals(asked.getHeader("Sec-Fetch-Site")) && !path.equals("/")) {
      refuse(answer, 403, "Forbidden.");
    } else {
      try {
        switch (friend && !path.equals("/") && !path.endsWith(".svg") ? "friend " + path : path) {
          case "/" -> send(answer, "text/html; charset=utf-8", page);
          case "/ada.svg", "/ben.svg" ->
              send(answer, "image/svg+xml", Files.readAllBytes(folder.resolve(path.substring(1))));
          case "friend /game" -> {
            String query = asked.getQueryString();
            // Built by the table for this friend, and the launcher adds the pictures.
            ObjectNode game =
                launcher.shownToFriend(
                    secret(asked),
                    number(value(query, "from", "0")),
                    number(value(query, "decision", "0")));
            if (game == null) {
              refuse(answer, 403, NO_LINK);
            } else {
              friendsGame(asked, answer, game);
            }
          }
          case "/options" ->
              json(
                  answer,
                  launcher == null
                      ? Games.JSON.createObjectNode().put("launch", false)
                      : launcher.options());
          case "/games" -> json(answer, games.list());
          case "/decks", "/deck" -> {
            if (launcher == null) {
              refuse(answer, 404, "Not found.");
            } else {
              json(
                  answer,
                  path.equals("/decks")
                      ? launcher.decks.list()
                      : launcher.decks.read(value(asked.getQueryString(), "id", "")));
            }
          }
          case "/game" -> {
            String query = asked.getQueryString();
            String id = value(query, "id", "live");
            int from = number(value(query, "from", "0"));
            int feed = number(value(query, "feed", "0"));
            String as = value(query, "as", "");
            int decision = number(value(query, "decision", "0"));
            ObjectNode live =
                launcher != null
                    ? launcher.shown(id, from, feed, as, decision)
                    : table != null ? table.shown(id, from, feed) : null;
            ObjectNode game = live != null ? live : games.game(id, from, feed);
            if (pictures != null) {
              pictures.name(game);
            }
            json(answer, game);
          }
          default -> {
            if (!path.startsWith("/picture/")) {
              refuse(answer, 404, "Not found.");
            } else if (friend) {
              friendsPicture(asked, answer, path.substring("/picture/".length()));
            } else {
              byte[] picture = ownersPicture(path.substring("/picture/".length()));
              picture(answer, picture, "private, max-age=86400");
            }
          }
        }
      } catch (IOException | RuntimeException e) {
        refuse(answer, 500, "Something went wrong.");
      }
    }
  }

  /** The one link of the request, or "", which opens nothing. */
  private static String secret(HttpServletRequest asked) {
    List<String> all = Collections.list(asked.getHeaders("X-Magic-Seat"));
    return all.size() == 1 ? all.get(0) : "";
  }

  private byte[] ownersPicture(String key) {
    if (pictures == null) {
      return null;
    }
    if (launcher == null) {
      return pictures.get(key);
    }
    // Under the launcher's lock, so that no game with a friend starts in between.
    synchronized (launcher) {
      return pictures.get(key, launcher.friendGame());
    }
  }

  private void friendsPicture(HttpServletRequest asked, HttpServletResponse answer, String key)
      throws IOException {
    boolean invited;
    byte[] picture = null;
    // Both under the launcher's lock, so that no new game comes between them.
    synchronized (launcher) {
      invited = launcher.invited(secret(asked));
      if (invited && pictures != null && launcher.friendGame()) {
        picture = pictures.getForFriend(key);
      }
    }
    if (!invited) {
      refuse(answer, 403, NO_LINK);
    } else {
      picture(answer, picture, null);
    }
  }

  /**
   * 200 with the picture, 202 while it is on its way, else 404. Only a picture of the owner's may
   * be kept by the browser, so `cache` is null for a friend's.
   */
  private static void picture(HttpServletResponse answer, byte[] picture, String cache)
      throws IOException {
    if (picture == null) {
      refuse(answer, 404, "Not found.");
    } else if (picture.length == 0) {
      answer.setStatus(202);
      answer.setContentLength(0);
    } else {
      if (cache != null) {
        answer.setHeader("Cache-Control", cache);
      }
      send(answer, "image/webp", picture);
    }
  }

  /**
   * Start, Stop, a new link, and a person's answer and concession, with the checks of do_POST in
   * viewer.py, in its order.
   */
  private void post(
      HttpServletRequest asked, HttpServletResponse answer, String host, boolean friend)
      throws IOException {
    String origin = asked.getHeader("Origin");
    String site = asked.getHeader("Sec-Fetch-Site");
    // Other sites cannot send X-Magic-Table without a permission that nobody gives them.
    if (launcher == null
        || !"1".equals(asked.getHeader("X-Magic-Table"))
        || origin != null && !origin.equals((friend ? "https://" : "http://") + host)
        || site != null && !site.equals("same-origin")) {
      refuse(answer, 403, "Forbidden.");
      return;
    }
    String path = asked.getRequestURI();
    String secret = null;
    if (friend) {
      // The path and then the link, both before anything of the body.
      if (!List.of("/answer", "/concede", "/control").contains(path)) {
        refuse(answer, 404, "Not found.");
        return;
      }
      secret = secret(asked);
      if (!launcher.invited(secret)) {
        refuse(answer, 403, NO_LINK);
        return;
      }
    }
    // A deck's text is longer than anything else that is sent. A friend has been refused above.
    boolean deck = path.equals("/check") || path.equals("/save");
    String size = asked.getHeader("Content-Length");
    if (size == null || !size.matches("[0-9]+") || number(size) > (deck ? 65_536 : 4096)) {
      refuse(answer, 413, "Too large.");
      return;
    }
    try {
      JsonNode body;
      try {
        byte[] raw = asked.getInputStream().readNBytes(number(size));
        body = raw.length == 0 ? Games.JSON.createObjectNode() : Games.JSON.readTree(raw);
      } catch (RuntimeException e) {
        body = null;
      }
      // Only spaces is read as no value.
      if (body == null || body.isMissingNode()) {
        refuse(answer, 400, "Bad request.");
        return;
      }
      // viewer.py compares the path with its query. A friend's query is not read.
      boolean plain = asked.getQueryString() == null;
      if (path.equals("/control") && (friend || plain) && !body.path("on").isBoolean()) {
        refuse(answer, 400, "Bad request.");
        return;
      }
      if (deck && plain) {
        String format = body.path("format").stringValue("");
        String text = body.path("text").stringValue("");
        json(
            answer,
            path.equals("/check")
                ? launcher.decks.check(format, text)
                : launcher.decks.save(
                    format,
                    body.path("name").stringValue(""),
                    text,
                    body.path("was").stringValue("")));
        return;
      }
      String error =
          friend
              ? path.equals("/concede")
                  ? launcher.concedeFriend(secret, body.path("game").stringValue(""))
                  : path.equals("/control")
                      ? launcher.controlFriend(
                          secret,
                          body.path("game").stringValue(""),
                          body.path("on").booleanValue(false))
                      : launcher.answerFriend(
                          secret,
                          body.path("game").stringValue(""),
                          Launcher.whole(body.path("decision")),
                          body.path("answer").stringValue(null))
              : switch (plain ? path : "") {
                case "/start" -> launcher.start(body);
                case "/stop" -> launcher.stop();
                case "/link" -> friends == null ? null : launcher.newLink();
                case "/answer" ->
                    launcher.answer(
                        body.path("as").stringValue(""),
                        body.path("game").stringValue(""),
                        Launcher.whole(body.path("decision")),
                        body.path("answer").stringValue(null));
                case "/coach" ->
                    launcher.coach(
                        body.path("as").stringValue(""),
                        body.path("game").stringValue(""),
                        body.path("model").stringValue(null));
                case "/control" ->
                    launcher.control(
                        body.path("as").stringValue(""),
                        body.path("game").stringValue(""),
                        body.path("on").booleanValue(false));
                case "/concede" ->
                    launcher.concede(
                        body.path("as").stringValue(""), body.path("game").stringValue(""));
                default -> null;
              };
      if (error == null) {
        // For a friend: the link ended while the body came.
        refuse(answer, friend ? 403 : 404, friend ? NO_LINK : "Not found.");
      } else {
        json(answer, Games.JSON.createObjectNode().put("error", error));
      }
    } catch (RuntimeException e) {
      refuse(answer, 500, "Something went wrong.");
    }
  }

  private static void json(HttpServletResponse answer, Object value) throws IOException {
    send(answer, "application/json", Games.JSON.writeValueAsBytes(value));
  }

  /**
   * A friend's game. A list of every card's name takes a slow line half a minute, so a big answer
   * is packed if the browser takes that (spec 107).
   */
  private static void friendsGame(
      HttpServletRequest asked, HttpServletResponse answer, ObjectNode game) throws IOException {
    byte[] body = Games.JSON.writeValueAsBytes(game);
    if (body.length > 100_000) {
      answer.setHeader("Vary", "Accept-Encoding");
      if (takesGzip(Collections.list(asked.getHeaders("Accept-Encoding")))) {
        try {
          body = gzip(body);
          answer.setHeader("Content-Encoding", "gzip");
        } catch (IOException | RuntimeException e) {
          // As it is, then.
        }
      }
    }
    send(answer, "application/json", body);
  }

  /** Whether Accept-Encoding allows gzip. What cannot be read counts as a no. */
  private static boolean takesGzip(List<String> headers) {
    boolean named = false;
    boolean all = false;
    boolean none = false;
    for (String part : String.join(",", headers).split(",")) {
      String[] coding = part.split(";", 2);
      String name = coding[0].strip().toLowerCase(Locale.ROOT);
      boolean yes = coding.length == 1 || WANTED.matcher(coding[1]).matches();
      if (name.equals("gzip") || name.equals("x-gzip")) {
        if (!yes) {
          return false;
        }
        named = true;
      } else if (name.equals("*")) {
        all |= yes;
        none |= !yes;
      }
    }
    // What is said of gzip itself counts before what is said of all others.
    return named || all && !none;
  }

  private static byte[] gzip(byte[] body) throws IOException {
    ByteArrayOutputStream packed = new ByteArrayOutputStream();
    try (GZIPOutputStream out = new GZIPOutputStream(packed)) {
      out.write(body);
    }
    return packed.toByteArray();
  }

  private static void send(HttpServletResponse answer, String type, byte[] body)
      throws IOException {
    answer.setContentType(type);
    answer.setContentLength(body.length);
    answer.getOutputStream().write(body);
  }

  private static void refuse(HttpServletResponse answer, int status, String text)
      throws IOException {
    answer.setStatus(status);
    send(answer, "text/plain;charset=utf-8", text.getBytes(StandardCharsets.UTF_8));
  }

  /**
   * The first value that is not empty, as Python's parse_qs has it. getParameter throws for %zz.
   */
  private static String value(String query, String key, String otherwise) {
    for (String part : query == null ? new String[0] : query.split("&")) {
      String[] pair = part.split("=", 2);
      if (pair.length == 2 && !pair[1].isEmpty() && decode(pair[0]).equals(key)) {
        return decode(pair[1]);
      }
    }
    return otherwise;
  }

  /** A + is a space, and a % without two hex digits stays as it is. */
  private static String decode(String text) {
    String legal = text.replaceAll("%(?![0-9A-Fa-f]{2})", "%25");
    return URLDecoder.decode(legal, StandardCharsets.UTF_8);
  }

  /** 0 unless all are decimal digits, of any alphabet. A huge number stays past every end. */
  private static int number(String text) {
    long number = 0;
    for (int c : text.codePoints().toArray()) {
      if (!Character.isDigit(c)) {
        return 0;
      }
      number = Math.min(number * 10 + Character.digit(c, 10), Integer.MAX_VALUE);
    }
    return (int) number;
  }

  /**
   * A valve on the engine, because Tomcat refuses a malformed request before any filter runs (ADR
   * 0006). OPTIONS * gets no further than the access log, so this is one too and answers it there.
   */
  private final class Headers extends ValveBase implements AccessLog {
    Headers() {
      super(true);
    }

    @Override
    public void invoke(Request request, Response response) throws IOException, ServletException {
      headers.forEach(response::setHeader);
      getNext().invoke(request, response);
    }

    @Override
    public void log(Request request, Response response, long time) {
      if ("OPTIONS".equals(request.getMethod()) && "*".equals(request.getRequestURI())) {
        response.reset();
        headers.forEach(response::setHeader);
        try {
          refuse(response, 501, "Not supported.");
        } catch (IOException e) {
          // The other side has gone.
        }
      }
    }

    @Override
    public void setRequestAttributesEnabled(boolean enabled) {}

    @Override
    public boolean getRequestAttributesEnabled() {
      return false;
    }
  }
}
