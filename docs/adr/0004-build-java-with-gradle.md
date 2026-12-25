# ADR 0004: Build the Java side with Gradle

Date: 2026-12-24
Status: accepted

## Context

`make java` called `javac` by hand. The four jars were Ubuntu builds that could only be found inside `runtime.zip`. IntelliJ needed a hand-written module file.

## Decision

Gradle compiles our Java and fetches the jars from Maven Central. Forge's classes still come from `runtime.zip`, and its source is fetched only to rebuild that archive.

## Consequences

The first build needs a network and a JDK 21. The first rebuild of the archive downloads about 260 MB. A wrapper jar is in the repository. Players are not affected. ADR 0003 stays in force.
