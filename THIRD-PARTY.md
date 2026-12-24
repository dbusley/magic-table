# What is in runtime.zip, and under which licence

This repository is licensed under GPL-3.0 (see `LICENSE`), because it contains and builds on Forge.

| Part | Version | Licence | Source |
| --- | --- | --- | --- |
| `app/forge/**`, the Forge engine (modules forge-core, forge-game, forge-ai), modified | commit `49801847bf95ebd80bab5fb749c935770ac73bbe` | GPL-3.0 | https://github.com/Card-Forge/forge/tree/49801847bf95ebd80bab5fb749c935770ac73bbe plus `src/forge-changes.patch` |
| `app/Duel.class` and `app/forge/ai/ClaudeController*.class` | this repository | GPL-3.0 | `src/` |
| `app/io/sentry`, `app/org/tinylog`, `app/org/jgrapht`, `app/org/apache/commons/lang3/Strings.class`, `app/forge/util/RSSReader.class` | this repository | GPL-3.0 | `stubs/` |
| `res/**`, card scripts and set lists from Forge, unmodified | same commit | GPL-3.0 as distributed by Forge; see the note on card text below | `forge-gui/res` in Forge |
| `lib/guava.jar` | 32.0.1-jre, Ubuntu build | Apache-2.0 | https://github.com/google/guava/tree/v32.0.1 |
| `lib/commons-lang3.jar` | 3.14.0, Ubuntu build | Apache-2.0 | https://github.com/apache/commons-lang/tree/rel/commons-lang-3.14.0 |
| `lib/commons-text.jar` | 1.11.0, Ubuntu build | Apache-2.0 | https://github.com/apache/commons-text/tree/rel/commons-text-1.11.0 |
| `lib/commons-math3.jar` | 3.6.1, Ubuntu build | Apache-2.0, with parts under BSD-style terms | https://github.com/apache/commons-math/tree/MATH_3_6_1 |

The licence texts and notices are in `licenses/`, both here and inside `runtime.zip`. Guava's public suffix table is generated from the Public Suffix List (https://publicsuffix.org), which is under MPL-2.0 (https://www.mozilla.org/MPL/2.0/).

## The stubs

The classes under `io.sentry`, `org.tinylog` and `org.jgrapht` are **not** those libraries. They are small stand-ins written for this project, with just the methods the engine calls. The Sentry and tinylog ones do nothing, so no crash reports or logs leave the computer. The jgrapht one finds cycles with a simple search. `Strings` fills in a class that commons-lang3 added after 3.14. `RSSReader` replaces a Forge class so that it never goes online.

## Changes to Forge

`src/forge-changes.patch` holds every change, made in December 2026. It edits four files in forge-ai so that a player can make its own choices, and adds `ClaudeController.java`. It applies to the commit above with `git apply`.

## Building it yourself

    git clone https://github.com/Card-Forge/forge /path/to/forge
    python3 tools/build_runtime.py /path/to/forge

That script is the one that made the `runtime.zip` in this repository.

## Card names and text

Magic: The Gathering card names and rules text belong to Wizards of the Coast. Forge's licence does not cover them. The set lists also credit card artists by name. There are no card images, set symbols, fonts or flavour text here.
