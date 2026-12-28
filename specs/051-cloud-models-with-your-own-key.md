---
id: "051-cloud-models-with-your-own-key"
title: "Play with a cloud model, using your own API key"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "001-benchmark-records"
  - "029-same-deals"
produces:
  - "tests/test_cloud.py"
touches:
  - "play.py"
  - "bench.py"
  - "tests/test_bench.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 051: Play with a cloud model, using your own API key

## 1. Purpose

A player with an API key can put a cloud model in a seat of `play.py`. It shows what a stronger pilot makes of a deck, and gives the small models something to be measured against. Principle 5 of `INTENT.md` allows it: nothing leaves the computer unless you point it at another server. Local stays the default. It is Python only (ADR 0007).

`play.py`, `bench.py` and the five tools that make a `Model` are seven code files, and the limit is five. So this spec has `play.py` and all the shared code, and spec 052 has the tools.

## 2. Non-goals

- `app.py`, `pilot.py` (spec 042) and the Java app. The app's menu gets its own spec after 043.
- Any API but OpenAI's chat format, streaming, prompt caching, thinking settings, and two services in one run.
- Prices, or a limit in money. Prices change and differ by service.
- Listing the models of a service, storing keys, and checking who may read the key file.
- Any change to prompts, menus, help, votes, or to `Model` and `fetch`.

## 3. Interfaces

    python3 play.py DECK DECK --ada cloud:NAME --ben ai --url https://api.example.com/v1 --key-env EXAMPLE_KEY

| Option | Meaning |
| --- | --- |
| `--ada`, `--ben` | `cloud:NAME` is new: the model with exactly that name at `--url` |
| `--url URL` | With a `cloud:` seat it is that service's address, and a `local` seat looks on this computer. Otherwise as today. |
| `--key-env NAME` | the environment variable that holds the key |
| `--key-file PATH` | a file outside this folder that holds only the key |
| `--max-calls N` | at most N calls to the service in this run, 1 or more (default 300) |

In `play.py`, for `main` and for spec 052:

    def cloud_options(parser) -> None:
        """Adds --key-env, --key-file and --max-calls."""

    def cloud_key(env, path) -> str:
        """The key, from a variable or a file. Leaves with a message that never quotes env, path or the key."""

    class Bill:
        """What the cloud calls of one run may use, and have used. Both seats share it."""
        def __init__(self, limit: int)
        calls: int        # requests sent, also refused and repeated ones
        def take(self) -> None    # counts one request before it is sent. Lost if the limit is reached.
        def add(self, usage, cut: bool) -> None    # the `usage` of an answer, and whether --max-tokens cut it off
        def line(self, host: str) -> str    # for the end of a run

    class Cloud:
        """A model behind an API key. Used in place of a Model."""
        def __init__(self, url: str, name: str, key: str, max_tokens: int, bill: Bill)
        name: str
        host: str           # for people: the host name, or 'a server on this computer'
        ollama = False
        temperature: bool   # False once the service has refused one
        problem: str        # why it gave up, or ''
        def ask(self, messages, temp=0.3) -> str

Making a `Cloud` calls nobody. There is no `warm`.

`line` gives this. The second and third sentences are left out when their number is 0:

    Cloud: 143 calls to api.example.com, at most 300. 512,340 tokens sent, 21,900 received. 2 replies were cut off by --max-tokens. 1 answer did not say how many tokens it used.

**Results.** The entry of a cloud seat in `summary.json` gets one more field, last: `temperature`, `"sent"` or `"left out"`. A file in `benchmarks/` gets `cloud`, only when a cloud model played:

    "cloud": {"calls": 143, "sent": 512340, "received": 21900, "unknown": 1, "cut": 2, "no_temperature": ["NAME"]}

`pilots` has `cloud:NAME`. `schema` stays 1. Records and summaries of other runs do not change.

## 4. Behavior

### Before the first game

These end the run with a message, before Java starts or anything is sent:

- `cloud:` without a name: `Name the model, for example --ada cloud:NAME. The service's website lists them.`
- A `cloud:` seat without `--url`, or without exactly one of `--key-env` and `--key-file`. Also one of these two or `--max-calls` without a `cloud:` seat, so that nobody thinks a key is in use when it is not.
- `--url` is not `https`, unless the host is this computer: `localhost`, or an address for which `ipaddress` says `is_loopback`. The test in `fetch` is not good enough here, because `127.evil.example` passes it.
- `--url` has a user name, a password, a `?` or a `#`. A key could be in there.
- The variable is not set. The file cannot be read, or is in this folder, also through a link. `os.path.samefile` compares the folders, because macOS ignores case.
- The key, without white space around it, is shorter than 8 characters or has anything but printable ASCII without spaces.

No message quotes the option's value: someone may have put the key itself there.

Then `play.py` prints for each cloud seat, before the first call:

    Ada: NAME. Every prompt of this seat leaves this computer and goes to HOST: the board, Ada's hand and Ada's deck. At most 300 calls in this run.

For a server on this computer it says `goes to a server on this computer, which may pass it on`.

### A call

- The address is `--url` with `/chat/completions` behind it. If `--url` has no path, `/v1` comes in between. So the base address in a service's own manual works.
- The body is what `Model` sends to LM Studio. The key goes in `Authorization: Bearer`. `User-Agent` is `magic-table`, because some services block Python's own.
- **No redirect is followed**, not even on the same host.
- A server on this computer is called directly, never through a proxy. Certificates are checked, as Python does by default.
- A call may take 300 seconds.

### Keeping the key

- It is in memory only. Once read, its variable is taken out of `os.environ`, so that Java and git, which `play.py` starts, do not get it.
- **Hiding.** In every text from the service, a stretch of 8 or more characters that is also in the key becomes `[key]`. That goes for error texts and for replies, because replies go into the decisions file, the replay and the next prompt. It happens before a text is cut or logged.
- Text of an exception is shown only for a failed connection, and hidden the same way. Python's own `Invalid header value` quotes the header.
- An error text is the `message` in the service's JSON, one line, at most 200 characters. If there is none, only the HTTP number is shown.

### A field that is refused

A 400 or 422 whose error text names `temperature`, when one was sent: the same question is asked again at once without it, and so is every later one of this run. It prints once:

    NAME does not take a temperature, so it is left out. Its answers may vary more or less than those of other models.

Votes still work, because the service then uses its own temperature. A 400 or 422 that names `max_completion_tokens`, when `max_tokens` was sent, is handled the same way: the number goes in the field it asks for, with nothing printed.

Claude is one such service: from Claude 4.7 on, a temperature below 1 gives a 400 through the OpenAI format.

### When things go wrong

The first row that fits decides. `NAME` is the model.

| What the service says | Message | Again? |
| --- | --- | --- |
| 402. Or `type`, `code` or `details.error_code` of the error contains `quota`, `billing`, `credit`, `spend_limit` or `usage_limit`. Or 400 with `credit balance` or `spend limit` in the text | `HOST says that this key has no credit left, or has reached its spending limit` | no |
| 401 or 403 | `HOST refused the key (HTTP 401)` | no |
| 404, or a code `model_not_found` | `HOST has no model named NAME, or --url is not its address (HTTP 404)` | no |
| 429 | `HOST limits how fast this key may ask, and waiting did not help` | yes |
| 3xx | `HOST sent the call to another address, which is never followed. Check --url` | no |
| Any other 4xx but 408 | `HOST refused the call (HTTP 400): TEXT` | no |
| A certificate that cannot be checked | `the certificate of HOST could not be checked. With Python from python.org, run "Install Certificates.command" once` | no |
| 408, 5xx, no connection, no answer in time, an answer that is not in the format | `the model server stopped answering (WHY)` | yes |
| Nothing was sent, the limit is reached | `the limit of 300 calls is reached. --max-calls allows more` | no |

"Yes" means three more tries, after 5, 20 and 60 seconds. If a 429 has a `Retry-After` of 0 to 60 seconds, that is the wait. If it asks for more, there is no other try. Each try counts towards the limit.

Then `ask` sets `problem` and raises `Lost` with the message. The game is `void` (principle 4 of `INTENT.md`). **The set ends**, because the next game would meet the same problem: `play.py` prints `Stopping: ` and the message, and a saved record has `finished` false. This is decided by `problem`, not by words in the detail. For a local model it stays as it is.

### The end of a run

After the score, and before the record is saved, `play.py` prints `Bill.line`. It does so after Ctrl+C and after a lost model too. `sent` and `received` add up `prompt_tokens` and `completion_tokens`. An answer without two such whole numbers of 0 or more counts as `unknown`. A thinking model can spend all of `--max-tokens` before it answers. That gives an unusable reply, as today, and `finish_reason` `length` counts it as cut off.

`--save` and `--compare` accept a cloud model where they need a local one. The record is about Ada's seat if a model has it, otherwise about Ben's. In `bench.py`, a line about a model in `no_temperature` has `, no temperature` after the votes. File names and lines have the name without `cloud:`.

### Other files

The help text of `play.py` has the new options, and names `cloud:` where it says that everything stays on this computer. `README.md` gets a section: an example, where to keep the key, what leaves the computer, that calls cost money, the limit, and that some thinking models need a higher `--max-tokens`. `docs/ARCHITECTURE.md` gets the fields above, and the key under "Trust boundaries". Expect about 170 lines of code in two files. That is an estimate.

## 5. Acceptance criteria

The tests use stand-in servers on free ports of this computer. None calls a real service.

- **AC-1** Each case of "Before the first game" ends the run with its message. No server was called, no game folder made, and neither the key nor the option's value is in the output. `http://127.evil.example` is refused, `http://127.0.0.1`, `http://[::1]` and `http://localhost` are not.
  Check: tests/test_cloud.py::Start.test_refusals
- **AC-2** A key file in this folder is refused, also through a link, and with other capitals where the disk ignores them.
  Check: tests/test_cloud.py::Start.test_key_file_outside
- **AC-3** The line about what leaves the computer is printed before the first request, for each cloud seat, with the host and the limit.
  Check: tests/test_cloud.py::Start.test_says_what_leaves
- **AC-4** Only questions are sent: nothing when a `Cloud` is made, and never `/models`. The address is right with no path, `/v1`, `/v1/` and `/v1beta/openai`. The body has the exact name, and the header the key.
  Check: tests/test_cloud.py::Calls.test_request
- **AC-5** After 301, 302, 303, 307 and 308 to another server, that server got no request.
  Check: tests/test_cloud.py::Calls.test_no_redirect
- **AC-6** A server repeats the key in an error, in a reply and in a plan, whole and as a part of 8 characters. The key and that part are in no output, no file of the game, no later prompt and no record.
  Check: tests/test_cloud.py::Key.test_repeated_key_is_hidden
- **AC-7** The variable is gone from the environment of the game's process, and the key is in no command line.
  Check: tests/test_cloud.py::Key.test_children_do_not_get_it
- **AC-8** After a refused temperature, the same question comes again without it, later ones have none, and the note is printed once. The summary, the record and the line of `bench.py` say so. A model that takes one gets `sent`.
  Check: tests/test_cloud.py::Fields.test_temperature_left_out
- **AC-9** A server that wants `max_completion_tokens` gets it, also when it refuses the temperature as well.
  Check: tests/test_cloud.py::Fields.test_max_completion_tokens
- **AC-10** Each row of "When things go wrong" gives its message after the right number of requests and the right waits. The clock is a stand-in.
  Check: tests/test_cloud.py::Wrong.test_each_row
- **AC-11** After each kind of problem the game is void, no second game starts, and the saved record is not finished.
  Check: tests/test_cloud.py::Wrong.test_ends_the_set
- **AC-12** With two cloud seats and a limit of 5, the server gets exactly 5 requests, repeated ones included.
  Check: tests/test_cloud.py::Limit.test_shared_by_both_seats
- **AC-13** `line` gives the example exactly, leaves out what is 0, and is printed after a full set, Ctrl+C and a lost model.
  Check: tests/test_cloud.py::Limit.test_tokens_at_the_end
- **AC-14** A `cloud:` seat plays against a `local` one: only the cloud server gets the key, and `--url` is not used for the local one.
  Check: tests/test_cloud.py::Calls.test_cloud_against_local
- **AC-15** `bench.py` lists and compares records with `cloud`, and old ones as before.
  Check: tests/test_bench.py::Cloud.test_listed_and_compared
- **AC-16** Without a `cloud:` seat, the requests to a stand-in for LM Studio and for Ollama, the summary and the record are as before this spec, but for times and folders.
  Check: tests/test_cloud.py::Local.test_nothing_changes
- **AC-17** No committed prompt changes.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts
- **AC-18** Real services work.
  Check: manual: with a small limit, play one game with a Claude model at `https://api.anthropic.com/v1` and one with a model of another service. Read the decisions file, the summary and the last lines. The Claude game says that the temperature was left out. Then try a wrong key and a wrong model name. Search `games/` and `benchmarks/` for the key with `grep -r -F -f KEYFILE`: nothing. It costs money, so the owner does it or gives an agent a key for it.

## 6. Context files

- `play.py`: `fetch`, `Model`, `Lost`, `Seat.decide`, `one_game` and `main`.
- `bench.py`: `_model`, `_arm` and `record`. `tests/test_bench.py`: `test_line`, and the test that no address is saved.
- `specs/042-a-pilot-of-its-own.md` also changes `Model`. Neither waits for the other.
- Claude through the OpenAI format: `https://platform.claude.com/docs/en/cli-sdks-libraries/libraries/openai-sdk`. Error codes: `https://platform.claude.com/docs/en/api/errors` and `https://developers.openai.com/api/docs/guides/error-codes`.

**Tried on 2026-12-27** with throwaway code on Python 3.9, 3.13 and 3.14: `urllib` follows a 301, 302 or 303 of a POST to another host **and sends the key along**. A handler whose `redirect_request` returns `None` stops all five kinds. A key with a line break in it is quoted by Python's error.

**Not tried:** no real service was called. That Claude refuses a temperature, and the codes for no credit, are from the services' own pages. That newer OpenAI models want `max_completion_tokens` is from users' reports. That some services block Python's `User-Agent`, and the advice about certificates, are from memory.

## 7. Open questions

1. **Is `cloud:NAME` the right way to ask for it?** The other way is `local:NAME` with a key, but then results would call a cloud model local. With `cloud:`, a cloud model can also play against a local one. Suggestion: `cloud:NAME`.
2. **How many calls by default?** A game took 19 to 38 calls with 1 vote in the saved runs, so 5 votes may take up to about 190. A prompt has up to about 14,000 characters. Suggestion: 300, which is one game with 5 votes or about 8 to 15 with 1. A set that needs more has to say so.
3. **What happens at the limit?** The game that reaches it is void, so its calls are lost. The other way is to finish that game and go over. Suggestion: stop at once, so that the limit is a real one.
4. **Should it ask before the first call?** A question would stop runs that nobody watches. `cloud:` and the key option already say what is wanted. Suggestion: only say it, do not ask.
5. **Should a benchmark record name the service?** The same model may differ between services. But spec 001 promises no server addresses in these public files, and a private address could end up there. Suggestion: do not save it.
6. **Also handle `max_completion_tokens`?** You did not ask for it. Without it, newer OpenAI models would refuse every call. Suggestion: yes, it is a few lines.
