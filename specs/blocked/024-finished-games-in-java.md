# 024: differences from viewer.py that the table does not name

**Settled on 2026-12-26.** The owner chose option 1 below. Version 2 of the spec has one row for "other requests that no browser sends, and files that no recorder writes". It names the six cases where the app gives more than `viewer.py`, and the owner accepts them. The code stays as it is. The rest of this note is as it was when the question was open.

The app is built and its tests pass. This note is about one sentence in section 4:

> These are the only differences. The comparison in AC-1 allows them and nothing else.

It is not true of the app. The browser page sends none of the requests below, and no recorder writes any of the files.

## The question for the owner

How should the table cover them?

1. **One row** for "other requests that no browser sends, and files that no recorder writes", with the cases where the app gives more accepted by name. The reviewer recommends this.
2. **A row for each case.** Name every one below in the table, or say which of them have to be matched first.

## The app gives more than viewer.py

| Request or file | `viewer.py` | App | Can it be matched? |
| --- | --- | --- | --- |
| `Host: 127.0.0.1` with a space or a tab after it | 403 | 200 | No way found. Tomcat strips it before our code runs, as HTTP allows. |
| `GET http://127.0.0.1:PORT`, with no path | 404 | 200, the page | No way found. Tomcat makes it `/` before our code runs. |
| Exactly 100 header lines | 431 | 200 | Yes, with one Tomcat setting, `maxHeaderCount` at 99. Both then refuse, with 431 and 400. Not done. |
| An empty line before the request | Closes without an answer | 200 | Not tried. |
| `Sec-Fetch-Site: cross-site` written over two lines, on `/games` or `/game`. No browser writes it so. | 403 | 200 | Not tried. |
| A replay with other bytes after the compressed data | The empty answer | The game | Yes, with about 30 lines that read gzip by hand. Not done. |

The list cannot be proved complete. Two reviewers each found cases that were missing. A row that names the kind of request, and not each one, would cover the next one too.

## Other statuses

| Request | `viewer.py` | App |
| --- | --- | --- |
| `/WEB-INF/...` or `/META-INF/...` with a wrong `Host`, in any case of letters | 403 | 404 |
| The same paths with a method other than `GET` and `POST` | 501 | 404 |
| `Expect:` with anything but `100-continue` | 200 | 417 |
| `Transfer-Encoding:` with an unknown value | 200 | 501 |
| A header line without a colon | 200 | 400 |
| `ftp://` and a host in the request line | 200 | 400 |
| More than 100 header lines, or a header over 64 KiB | 431 | 400 |
| Several headers that are over 64 KiB together | 200 | 400 |
| An unknown HTTP version such as `HTTP/1.2` | 200 | 505 |
| `Sec-Fetch-Site: cross-site` with a space after it, on `/games` | 200 | 403 |
| A method with a character that no method may hold | 501 | 400 |

All of these have the six headers. Tomcat answers `/WEB-INF` and `/META-INF` with its own 404 before our checks.

## One extra header

Tomcat's own pages have `Content-Language`. It can only be dropped by writing our own page. The table says "its own small HTML page", so Tomcat's page is kept.

## Files where the app gives less

"Empty" is the empty answer for `/game`. "Defaults" are the three values in `/games`.

| File | `viewer.py` | App |
| --- | --- | --- |
| `Infinity` or `-Infinity` in a replay or `summary.json`. The table names only `NaN`. | Passes it on | Empty, or defaults |
| A number of more than 1000 digits | Passes it on, up to 4300 digits | Empty, or defaults |
| Lists or objects more than 500 deep | Passes them on | Empty, or defaults |
| A field name of more than 50,000 characters | Passes it on | Empty, or defaults |
| Half an emoji in the name of a field, in a replay or `summary.json` | Passes it on, or reads the three values | Empty, or defaults |
| `frames` or `feed` that is a text | Cuts the text and passes it on | Empty |
| `frames` or `feed` that is a number, an object or `null` | Drops the connection | Empty |

The limits on numbers, depth and names are Jackson's.

## What is already changed

Everything in the spec's `produces` and `touches` lists, on the branch `spec/024-finished-games-in-java`. The spec is not changed.
