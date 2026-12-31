# Spec 094 is blocked: `make verify` cannot pass

**The sentence.** AC-6, `Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::fullControlForAFriend, app/src/test/java/com/dnabusleyllc/magictable/app/WebTest.java::fullControl`

**The problem.** It names two tests on one line. `tools/speccheck.py` reads all that follows `Check:` as one test name. So on the branch `spec/094-respond-at-any-time`, and once the spec is marked implemented, `make verify` stops with `AC-6: no such test`. Both tests exist and pass.

**Two ways out.**

1. The owner changes the spec so that each test has a `Check:` line of its own. The checker already allows that. This is the suggestion.
2. `tools/speccheck.py` learns to read a list with commas. That is outside this spec.

**Needed to go on:** the owner's choice. Then delete this file.

**Changed already:** all of the spec is built on the branch. The other parts of `make verify` (`compile`, `shell`, `test`, `java-test`) were run by themselves.
