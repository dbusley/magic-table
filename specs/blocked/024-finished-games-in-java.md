# 024: differences from viewer.py that the table does not name

The app is built and its tests pass. This note is about one sentence in section 4:

> These are the only differences. The comparison in AC-1 allows them and nothing else.

It is not true of the app. A trial found the differences below. The browser page sends none of these requests, and no recorder writes any of these files.

## The app answers with more than viewer.py

| Request | `viewer.py` | App | Can it be matched? |
| --- | --- | --- | --- |
| `Host: 127.0.0.1` followed by a space or a tab | 403 | 200 | Not found how. Tomcat strips it before any of our code, as HTTP allows. |
| `GET http://127.0.0.1:PORT`, with no path | 404 | 200, the page | Not found how. Tomcat makes it `/` before any of our code. |

## Refusals the table does not name

| Request | `viewer.py` | App |
| --- | --- | --- |
| `Expect:` with anything but `100-continue` | 200 | 417 |
| `Transfer-Encoding:` with an unknown value | 200 | 501 |
| Over 100 headers, or a header over 64 KiB | 431 | 400 |
| `Sec-Fetch-Site: cross-site` with a space after it, on `/games` | 200 | 403 |
| A method with a character that no method may hold | 501 | 400 |

All are stricter, come from Tomcat or from how it reads headers, and have the six headers.

## One extra header

Tomcat's own pages have `Content-Language`. It can only be dropped by writing our own page. The table says "its own small HTML page", so Tomcat's page is kept.

## Damaged files that nobody writes

| File | `viewer.py` | App | Can it be matched? |
| --- | --- | --- | --- |
| A replay with other bytes after the compressed data | The empty answer | The game | Yes, with about 30 lines that read gzip by hand. Not done, because the code is already over the spec's estimate. |
| A replay with half an emoji in the name of a field, such as a card name | Passes it on | The empty answer | Not with Jackson's reader. |
| A replay with a number too large for a double, such as `1e400` | Passes on `Infinity` | Sends the text `"Infinity"` | Yes, with a walk through the replay. Not done. |

## Ways to read the sentence

1. The table is about requests and files that can really happen. Then add one row for "other requests that no browser sends, and files that no recorder writes", and nothing needs to change.
2. Every difference has to be named. Then add the rows above to the table.
3. Every difference has to go. The first two tables cannot, as far as this trial found.

## What is needed to continue

The owner's choice of 1 or 2, or other rows for the table.

## What is already changed

Everything in the spec's `produces` and `touches` lists, on the branch `spec/024-finished-games-in-java`.
