---
id: "107-smaller-answers-for-a-friend"
title: "Big answers reach a friend faster"
version: 1
status: implemented
depends_on:
  - "086-find-a-card-by-part-of-its-name"
  - "097-commanders-with-a-friend"
produces: []
touches:
  - "app/src/main/java/com/dnabusleyllc/magictable/app/Web.java"
  - "app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 107: Big answers reach a friend faster

## 1. Purpose

When a card asks a friend to name any card, the page gets a list of about 35,000 names with what is printed on each. That is 7.5 MB. In a test on 2027-01-01 it took 32 seconds on a line of 2 Mbit/s, and the game waits meanwhile. Packed with gzip the same list is 1.7 MB, which takes about 7 seconds. Every browser can read that by itself. This serves "two players, one real game" in `INTENT.md`.

## 2. Non-goals

- The owner's own page. It runs on the same computer, where packing only costs time.
- Another list, or less in it.
- Any other address than a friend's `/game`, such as the page, pictures and invitations.
- A word on the page while a long answer arrives.

## 3. Interfaces

No new options, names or fields. An answer to a friend's `/game` may have the headers `Content-Encoding: gzip` and `Vary: Accept-Encoding`.

## 4. Behavior

- An answer to a friend's `/game` is packed if the request's `Accept-Encoding` allows gzip and the answer is larger than 100,000 bytes. `gzip;q=0` does not allow it. Otherwise it is sent as today.
- `Content-Length` is the length of what is sent. Unpacked it is the same answer, byte for byte.
- Java's own classes do it. There is no new library and no setting of the server.
- If packing fails, the answer is sent as today.

**Hidden information and safety.** What a friend gets does not change. The link's secret stands in no answer of `/game`, so the length of a packed answer tells nobody anything about it. All headers that a page is protected by stay as they are. Refusals such as 403 are never packed.

## 5. Acceptance criteria

- **AC-1** A friend's answer with a long list of names is packed if the request allows gzip, has the right length, and is the same as without packing. This test fails before the change.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::aBigAnswerIsPacked
- **AC-2** A small answer, a request without `Accept-Encoding`, one with `gzip;q=0`, a 403, and every answer on the owner's port are sent as today.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::otherAnswersAreNotPacked
- **AC-3** The security headers are the same with and without packing.
  Check: app/src/test/java/com/dnabusleyllc/magictable/app/FriendTest.java::aPackedAnswerKeepsItsHeaders
- **AC-4** It is faster on a slow line.
  Check: manual: an agent measures in the headless browser, with the list for any card at 2 Mbit/s, how long it takes until the question is there, before and after. The builder writes both into the pull request

## 6. Context files

- `Web.java`: `handle`, the case `friend /game`, `json` and `send`.
- `viewer.html`: `heardOut`, which reads the answer piece by piece and gives up after 10 seconds of silence. It does not change.
- `docs/adr/0008-friends-through-tailscale-serve.md`.

About 30 lines of code are expected.

## 7. Open questions

None
