// SPDX-License-Identifier: GPL-3.0-only
package com.dnabusleyllc.magictable.app;

import java.io.BufferedReader;
import java.io.File;
import java.io.IOException;
import java.io.InputStreamReader;
import java.nio.charset.StandardCharsets;
import java.nio.file.Files;
import java.nio.file.Path;
import java.util.List;
import java.util.Map;
import java.util.Objects;
import java.util.Optional;
import java.util.concurrent.BlockingQueue;
import java.util.concurrent.CountDownLatch;
import java.util.concurrent.LinkedBlockingQueue;
import java.util.concurrent.TimeUnit;
import java.util.function.BooleanSupplier;
import java.util.function.Consumer;
import java.util.function.Predicate;
import java.util.regex.Pattern;
import java.util.stream.Stream;
import tools.jackson.databind.JsonNode;
import tools.jackson.databind.node.ObjectNode;

/** Python's side of the app: which models there are, loading one, and the pilots. */
final class Pilots {
  /** A model as `pilot.py load` found it. */
  record Model(String name, String url) {}

  private static final String NO_PYTHON =
      "Local models need Python 3.9 or newer, and none was found. Install it from python.org and"
          + " start Magic Table again. Forge's AI plays without it.";
  private static final String NO_ANSWER =
      "Python could not look for local models. The window that Magic Table runs in says why.";
  private static final String NOT_LOADED =
      "Python could not load the model. The window that Magic Table runs in says why.";
  private static final String NOT_ON_WINDOWS =
      "Local models do not work on Windows yet. Forge's AI plays without them.";

  private final Path folder;
  private final String url;
  private final Map<String, String> environment;
  private final String os;
  // Read and written under the lock of this.
  private boolean looked;
  private String python;
  // The `models` process. All but close() uses it under the lock of `asking`.
  private final Object asking = new Object();
  private volatile Process lister;
  private BlockingQueue<Optional<String>> said;
  private List<String> list = List.of();
  private volatile int answers;
  private volatile boolean broken;
  private volatile boolean closed;

  /** `url` is a model server, or null for LM Studio and Ollama on this computer. */
  Pilots(Path folder, String url) {
    this(folder, url, System.getenv());
  }

  /** The same, looking for PYTHON and PATH in `environment` and not in that of the app. */
  Pilots(Path folder, String url, Map<String, String> environment) {
    this(folder, url, environment, System.getProperty("os.name"));
  }

  /** The same, on the system that `os` names. */
  Pilots(Path folder, String url, Map<String, String> environment, String os) {
    this.os = os;
    this.folder = folder.toAbsolutePath();
    this.url = url;
    this.environment = Map.copyOf(environment);
  }

  /**
   * The Python to use, or null. `works` says whether a command ends with exit code 0 within 5
   * seconds.
   */
  static String python(
      Map<String, String> environment, boolean mac, Predicate<List<String>> works) {
    String path = environment.getOrDefault("PATH", "");
    String set = environment.getOrDefault("PYTHON", "");
    Stream<String> programs =
        set.isEmpty()
            ? Stream.of("python3", "python").map(name -> onPath(path, name))
            : Stream.of(set.contains(File.separator) ? set : onPath(path, set));
    return programs
        .filter(p -> p != null)
        // Without Apple's developer tools this one opens a window that offers to install them.
        .filter(
            p ->
                !(mac && p.equals("/usr/bin/python3")) || works.test(List.of("xcode-select", "-p")))
        .filter(
            p -> works.test(List.of(p, "-c", "import sys; sys.exit(sys.version_info < (3, 9))")))
        .findFirst()
        .orElse(null);
  }

  private static String onPath(String path, String name) {
    return Stream.of(path.split(Pattern.quote(File.pathSeparator)))
        .filter(folder -> !folder.isEmpty())
        .map(folder -> Path.of(folder, name))
        .filter(file -> Files.isRegularFile(file) && Files.isExecutable(file))
        .map(Path::toString)
        .findFirst()
        .orElse(null);
  }

  private static boolean ends(List<String> command) {
    try {
      Process process =
          new ProcessBuilder(command)
              .redirectOutput(ProcessBuilder.Redirect.DISCARD)
              .redirectError(ProcessBuilder.Redirect.DISCARD)
              .start();
      try {
        process.getOutputStream().close();
        return process.waitFor(5, TimeUnit.SECONDS) && process.exitValue() == 0;
      } finally {
        process.destroyForcibly();
      }
    } catch (IOException e) {
      return false;
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      return false;
    }
  }

  private synchronized String found() {
    if (!looked) {
      python = python(environment, os.startsWith("Mac"), Pilots::ends);
      looked = true;
    }
    return python;
  }

  /**
   * Why models cannot play on this computer, for the person, or "". Looks for Python the first
   * time.
   */
  String missing() {
    if (os.startsWith("Windows")) {
      return NOT_ON_WINDOWS;
    }
    if (found() == null) {
      return NO_PYTHON;
    }
    if (!Files.isRegularFile(folder.resolve("pilot.py"))) {
      return "Local models need pilot.py, and it is not in "
          + folder
          + ". Forge's AI plays without it.";
    }
    return broken ? NO_ANSWER : "";
  }

  /** The models that can be used right now. Empty if there are none, or if missing() is not "". */
  List<String> models() {
    if (!missing().isEmpty()) {
      return List.of();
    }
    int before = answers;
    synchronized (asking) {
      // Whoever waited for an answer takes it, so that a slow one is not waited for twice.
      if (answers == before && !broken) {
        list = ask();
        answers++;
      }
      return broken ? List.of() : list;
    }
  }

  private List<String> ask() {
    try {
      if (lister == null) {
        lister = start("models");
        said = lines(lister);
      }
      if (closed) {
        lister.destroyForcibly();
        return List.of();
      }
      write(lister, Games.JSON.createObjectNode().put("url", url));
      long end = System.nanoTime() + TimeUnit.SECONDS.toNanos(12);
      while (true) {
        Optional<String> line = said.poll(end - System.nanoTime(), TimeUnit.NANOSECONDS);
        if (line == null) { // It hangs, so the next request starts a new one.
          lister.destroyForcibly();
          lister = null;
          return List.of();
        }
        if (line.isEmpty()) {
          break;
        }
        JsonNode names = read(line.get()).path("models");
        if (names.isArray()) {
          return names.valueStream().map(n -> n.asString("")).toList();
        }
      }
    } catch (IOException e) {
      // It is gone, or could not be started.
    } catch (InterruptedException e) {
      Thread.currentThread().interrupt();
      return List.of();
    }
    broken = !closed;
    if (lister != null) {
      lister.destroyForcibly();
    }
    return List.of();
  }

  /**
   * Finds and loads a model. It asks `stopped` every 0.1 seconds, and returns null once that is
   * true. IOException, with the text for the person, if loading fails.
   */
  Model load(String name, BooleanSupplier stopped) throws IOException, InterruptedException {
    Process process;
    try {
      process = start("load");
    } catch (IOException e) {
      throw new IOException(NOT_LOADED);
    }
    try {
      BlockingQueue<Optional<String>> lines = lines(process);
      write(process, Games.JSON.createObjectNode().put("url", url).put("model", name));
      while (!stopped.getAsBoolean()) {
        Optional<String> line = lines.poll(100, TimeUnit.MILLISECONDS);
        if (line == null) {
          continue;
        }
        if (line.isEmpty()) {
          throw new IOException(NOT_LOADED);
        }
        JsonNode read = read(line.get());
        if (read.path("problem").isString()) {
          throw new IOException(read.get("problem").asString());
        }
        if (read.path("model").isString() && read.path("url").isString()) {
          return new Model(read.get("model").asString(), read.get("url").asString());
        }
      }
      return null;
    } finally {
      process.destroyForcibly().waitFor();
    }
  }

  /** Starts a pilot. `said` gets each `say`, on a thread of its own. */
  Pilot start(
      Model model,
      int port,
      String key,
      String seat,
      int votes,
      boolean help,
      Consumer<JsonNode> said)
      throws IOException {
    Process process = start("seat");
    write(
        process,
        Games.JSON
            .createObjectNode()
            .put("port", port)
            .put("key", key)
            .put("name", seat)
            .put("url", model.url())
            .put("model", model.name())
            .put("votes", votes)
            .put("help", help));
    return new Pilot(process, said);
  }

  /** Starts `coach.py WHAT` with this line on its stdin, which stays open. */
  Process coach(String what, ObjectNode line) throws IOException {
    if (what.equals("load")) {
      line.put("url", url);
    }
    Process process = start("coach.py", what);
    // A view is large, and one that does not read it must not hold anything up.
    Thread writing = new Thread(() -> write(process, line), "coach.py stdin");
    writing.setDaemon(true);
    writing.start();
    return process;
  }

  /** Ends the `models` process. For the end of the app. */
  void close() {
    closed = true;
    Process process = lister;
    if (process != null) {
      process.destroyForcibly();
    }
  }

  private Process start(String what) throws IOException {
    return start("pilot.py", what);
  }

  private Process start(String script, String what) throws IOException {
    // Without a Python there is nothing to start, and that fails like any other that cannot be.
    String program = Objects.requireNonNullElse(found(), "");
    return new ProcessBuilder(program, folder.resolve(script).toString(), what)
        .redirectError(ProcessBuilder.Redirect.INHERIT)
        .start();
  }

  private static void write(Process process, ObjectNode line) {
    try {
      process.getOutputStream().write((line + "\n").getBytes(StandardCharsets.UTF_8));
      process.getOutputStream().flush();
    } catch (IOException e) {
      // It has ended, and the end of its lines says so.
    }
  }

  /** The lines of the process, and then an empty value. */
  static BlockingQueue<Optional<String>> lines(Process process) {
    BlockingQueue<Optional<String>> lines = new LinkedBlockingQueue<>();
    follow(process, line -> lines.add(Optional.of(line)), () -> lines.add(Optional.empty()));
    return lines;
  }

  private static void follow(Process process, Consumer<String> each, Runnable over) {
    Thread thread =
        new Thread(
            () -> {
              try (BufferedReader out =
                  new BufferedReader(
                      new InputStreamReader(process.getInputStream(), StandardCharsets.UTF_8))) {
                out.lines().forEach(each);
              } catch (IOException | RuntimeException e) {
                // Cut off.
              } finally {
                over.run();
              }
            },
            "pilot.py " + process.pid());
    thread.setDaemon(true);
    thread.start();
  }

  /** An empty object for a line that is no JSON. */
  static JsonNode read(String line) {
    try {
      return Games.JSON.readTree(line);
    } catch (RuntimeException e) {
      return Games.JSON.createObjectNode();
    }
  }

  /** One seat's process. */
  static final class Pilot {
    private final Process process;
    private final CountDownLatch over = new CountDownLatch(1);
    private volatile JsonNode end;
    private volatile String problem;
    private volatile boolean killed;

    private Pilot(Process process, Consumer<JsonNode> said) {
      this.process = process;
      follow(
          process,
          line -> {
            JsonNode read = read(line);
            if (end != null) {
              return;
            }
            if (read.path("say").isObject()) {
              said.accept(read.get("say"));
            } else if (read.path("end").isObject()) {
              end = read.get("end");
              problem = end.path("problem").asString("");
              over.countDown();
            }
          },
          () -> {
            if (end == null && !killed) {
              problem = "the pilot stopped";
            }
            over.countDown();
          });
    }

    /** Why it cannot go on, "" if it ended well, or null while it plays. */
    String problem() {
      return problem;
    }

    /** Closes its stdin. It does not wait. */
    void close() {
      try {
        process.getOutputStream().close();
      } catch (IOException e) {
        // It is gone.
      }
    }

    /**
     * Waits for the last line until `nanoTime` and then kills the process. The `end` object, or
     * null if none came.
     */
    JsonNode end(long nanoTime) throws InterruptedException {
      try {
        if (!over.await(nanoTime - System.nanoTime(), TimeUnit.NANOSECONDS)) {
          killed = true;
        }
      } finally {
        process.destroyForcibly();
      }
      process.waitFor();
      return end;
    }
  }
}
