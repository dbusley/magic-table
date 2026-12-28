# Agent protocol

Rules for any coding agent working in this repository. They are short on purpose. Follow them exactly.

1. **Work from a spec.** A change in behaviour needs a spec in `specs/` with `status: approved`. Typos, comments, and docs do not. A bug fix that restores what an implemented spec already says does not need a new spec, but it does need a test that fails first.
2. **Never approve your own spec.** Only the owner changes `status` to `approved`. A spec is implemented when the owner merges its pull request: that is the owner's decision. After that, an agent may run `make finish` for that spec, which sets `implemented`. Check on GitHub first that the owner merged the pull request. Never run it for one that the owner has not merged.
3. **Stay inside the spec.** Change only the files it lists in `produces` and `touches`, plus tests. If something else has to change, stop and follow rule 8.
4. **Build the interfaces as written.** Do not rename, add public names, or change types.
5. **Every acceptance criterion gets a check.** Put the test's name in the spec's `Check:` line. Use `manual:` only when a test is not possible, and say what to do by hand.
6. **Add no dependencies.** Python uses the standard library only, except `training/model.py`, which may use the packages in `training/requirements.txt`. Java uses the libraries listed in the Gradle build files, at those versions. Adding or upgrading one needs an approved spec, Spring Boot included. Playing without a model must work with Java 21 alone. `make verify` may use Gradle and a JDK 21.
7. **`make verify` defines done.** Run it until it passes, at most five full attempts. Do not weaken a test or a check to get there.
8. **When blocked, stop.** If the spec is unclear, contradicts itself or the code, or you are out of attempts, do not guess. Write `specs/blocked/SPEC-ID.md` with the exact sentence that is the problem, the ways it could be read, what you need to continue, and what you have already changed. Then tell the owner.
9. **Report honestly.** Say what you tested with a real model, what with a stand-in, and what not at all. Never present a stand-in's win rate as a result.
10. **Work on a branch** named `spec/SPEC-ID`. When the owner asks, push that branch and open a pull request against `main`. Name the spec in it, and give each criterion with how it was checked. After `make finish`, you may push the one status commit it made to `main`, and nothing else with it. Do not merge, push anything else to `main`, or change the public repository in any other way unless the owner asks.
11. **Never run `make approve` or `make drop`.** Only the owner runs them, because approving and dropping a spec are the owner's decisions. Do not set `dropped` by hand either.
