# What is in runtime.zip and in the download, and under which licence

This repository is licensed under GPL-3.0 (see `LICENSE`), because it contains and builds on Forge.

| Part | Version | Licence | Source |
| --- | --- | --- | --- |
| `app/forge/**`, the Forge engine (modules forge-core, forge-game, forge-ai), modified | commit `49801847bf95ebd80bab5fb749c935770ac73bbe` | GPL-3.0 | https://github.com/Card-Forge/forge/tree/49801847bf95ebd80bab5fb749c935770ac73bbe plus `src/forge-changes.patch` |
| `app/com/dnabusleyllc/magictable/**`, the table and the seat controller | this repository | GPL-3.0 | `src/main/java` and `src/forge-changes.patch` |
| `app/io/sentry`, `app/org/tinylog`, `app/org/jgrapht`, `app/forge/util/RSSReader.class` | this repository | GPL-3.0 | `stubs/` |
| `res/**`, card scripts and set lists from Forge, unmodified | same commit | GPL-3.0 as distributed by Forge; see the note on card text below | `forge-gui/res` in Forge |
| `lib/guava.jar` | `com.google.guava:guava:32.0.1-jre` | Apache-2.0 | https://github.com/google/guava/tree/v32.0.1 |
| `lib/failureaccess.jar` | `com.google.guava:failureaccess:1.0.1` | Apache-2.0 | https://github.com/google/guava/tree/v32.0.1/futures/failureaccess |
| `lib/commons-lang3.jar` | `org.apache.commons:commons-lang3:3.18.0` | Apache-2.0 | https://github.com/apache/commons-lang/tree/rel/commons-lang-3.18.0 |
| `lib/commons-text.jar` | `org.apache.commons:commons-text:1.11.0` | Apache-2.0 | https://github.com/apache/commons-text/tree/rel/commons-text-1.11.0 |
| `lib/commons-math3.jar` | `org.apache.commons:commons-math3:3.6.1` | Apache-2.0, with parts under BSD-style terms | https://github.com/apache/commons-math/tree/MATH_3_6_1 |

The jars are the ones on Maven Central, unmodified.

The licence texts and notices are in `licenses/`, both here and inside `runtime.zip`. `Apache-2.0.txt` is the licence in the Guava, commons-lang3 and commons-text jars. Guava's jar has no notice, and the failureaccess jar has neither file. commons-math3 has its own licence and notice. Guava's public suffix table is generated from the Public Suffix List (https://publicsuffix.org), which is under MPL-2.0 (https://www.mozilla.org/MPL/2.0/).

## What the download for Windows holds as well

The installer for Windows holds everything above, the app itself (`app/src`, GPL-3.0), Java, and the libraries that the app runs on. They lie in the program's folder as the unmodified jars from Maven Central.

| Files | Version | Licence | Source |
| --- | --- | --- | --- |
| `spring-boot*.jar` | 4.2.1 | Apache-2.0 | https://github.com/spring-projects/spring-boot |
| `spring-aop`, `spring-beans`, `spring-context`, `spring-core`, `spring-expression`, `spring-web`, `spring-webmvc` | 7.1.1 | Apache-2.0; `spring-core` holds ASM, under a BSD licence | https://github.com/spring-projects/spring-framework |
| `tomcat-embed-core`, `tomcat-embed-el`, `tomcat-embed-websocket` | 11.0.30 | Apache-2.0, with some XML schemas under other terms, named in its licence file | https://github.com/apache/tomcat |
| `jackson-core`, `jackson-databind` | 3.1.9 | Apache-2.0; `jackson-core` holds FastDoubleParser and Schubfach, under MIT licences | https://github.com/FasterXML/jackson |
| `jackson-annotations` | 2.21 | Apache-2.0 | https://github.com/FasterXML/jackson-annotations |
| `logback-classic`, `logback-core` | 1.6.8 | EPL-2.0 or LGPL-2.1; used here under LGPL-2.1 | https://github.com/qos-ch/logback |
| `slf4j-api`, `jul-to-slf4j` | 2.0.20 | MIT | https://github.com/qos-ch/slf4j |
| `log4j-api`, `log4j-to-slf4j` | 2.26.1 | Apache-2.0 | https://github.com/apache/logging-log4j2 |
| `commons-logging` | 1.4.0 | Apache-2.0 | https://github.com/apache/commons-logging |
| `micrometer-commons`, `micrometer-observation` | 1.18.1 | Apache-2.0 | https://github.com/micrometer-metrics/micrometer |
| `jakarta.annotation-api` | 3.0.0 | EPL-2.0 or GPL-2.0 with the Classpath Exception; used here under the second | https://github.com/jakartaee/common-annotations-api |
| `snakeyaml` | 2.7 | Apache-2.0 | https://bitbucket.org/snakeyaml/snakeyaml |
| `jspecify` | 1.0.1 | Apache-2.0 | https://github.com/jspecify/jspecify |
| `runtime/`, Java 21 from Eclipse Temurin | the newest 21 on the day of the build | GPL-2.0 with the Classpath Exception | https://github.com/adoptium/jdk21u |

Most of these jars hold their own licence and notice, in `META-INF`. Those of Logback, SnakeYAML and JSpecify do not: their licences are `LGPL-2.1.txt` and `Apache-2.0.txt` in `licenses/`. The licences of Java and its parts are in `runtime/legal`.

## The stubs

The classes under `io.sentry`, `org.tinylog` and `org.jgrapht` are **not** those libraries. They are small stand-ins written for this project, with just the methods the engine calls. The Sentry and tinylog ones do nothing, so no crash reports or logs leave the computer. The jgrapht one finds cycles with a simple search. `RSSReader` replaces a Forge class so that it never goes online.

## Changes to Forge

`src/forge-changes.patch` holds every change, made in December 2026. It edits four files in forge-ai so that a player can make its own choices, and three in forge-game so that Forge's texts do not give a face-down card away. It also adds `ClaudeController.java`. It applies to the commit above with `git apply`.

## Building it yourself

    make runtime

This fetches Forge's source at the commit above into `build/forge`, about 260 MB, and runs `tools/build_runtime.py`, the script that made the `runtime.zip` in this repository. It needs git and a JDK 21, as `javac` on PATH and in `JAVA_HOME`. If you have a checkout of Forge already, use `make runtime FORGE=/path/to/forge`.

## Card names and text

Magic: The Gathering card names and rules text belong to Wizards of the Coast. Forge's licence does not cover them. The set lists also credit card artists by name. There are no card images, set symbols, fonts or flavour text here.

The Java app can show the pictures of cards (spec 056). Each computer fetches them from Scryfall (https://scryfall.com) for itself, into `pictures/`. The exception is a game with a friend: the friend's page gets them from the owner's computer during the game and does not save them. No picture file of a card is part of this repository. The screenshot in the README, `docs/viewer.png`, shows a few of them, small, as the app does. The cards and their art belong to Wizards of the Coast and their artists.
