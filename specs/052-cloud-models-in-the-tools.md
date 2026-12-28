---
id: "052-cloud-models-in-the-tools"
title: "Cloud models in the tools that ask saved decisions"
version: 1
status: draft
depends_on:
  - "000-baseline"
  - "051-cloud-models-with-your-own-key"
produces: []
touches:
  - "tools/formats.py"
  - "tools/several.py"
  - "tools/advice.py"
  - "tools/attacks.py"
  - "tools/steps.py"
  - "tests/test_cloud.py"
  - "README.md"
  - "docs/ARCHITECTURE.md"
  - "specs/README.md"
---

# Spec 052: Cloud models in the tools that ask saved decisions

## 1. Purpose

Five tools ask a model saved decisions without playing a game. With a cloud model they show whether a mistake comes from the question or from the small model. This is the second half of spec 051, which has the key, the calls, the errors and the limit. It serves "making small models play better, and measuring every step" in `INTENT.md`.

## 2. Non-goals

- `tools/measure.py`. Its jobs are for Gemma 3 4B in LM Studio.
- Any change to the cases, formats, marks or prompts, or to `play.py`.
- Merging the five `main` functions, which are nearly the same.

## 3. Interfaces

    python3 tools/formats.py --model NAME --url https://api.example.com/v1 --key-file PATH --max-calls 2500

Each of the five tools gets `--key-env`, `--key-file` and `--max-calls` from `play.cloud_options`. With one of the two key options, the model is a `play.Cloud`. Without them it is a `play.Model`, as today. There is no `cloud:` in `--model`.

With a cloud model, each line of the `--out` file gets one more field, last: `temperature`, `"sent"` or `"left out"`, as it was after that decision. Under `Model:` the report has one more line: `Temperature: sent` or `Temperature: left out, the service refuses it`.

## 4. Behavior

- A key without `--model` or `--url`, both key options, or `--max-calls` without a key ends the tool with a message. The rules for the key and the address are those of spec 051.
- Every decision takes at least one call. If a run has more decisions than `--max-calls`, it could never finish, so it ends before the first call: `This run needs at least 2100 calls, and the limit is 300. Give a higher --max-calls or fewer --samples.`
- All of this is checked before the `--out` file is made.
- Before the first call it prints: `NAME: the saved decisions leave this computer and go to HOST. At most 2500 calls in this run.`
- `Lost` ends the run as today: the answers so far are reported, and the exit code is 1. The message is that of spec 051.
- `Bill.line` is the last line, also after Ctrl+C and after `Lost`.

`README.md` and `docs/ARCHITECTURE.md` say that these tools take a cloud model. Expect about 60 lines of code in five files. That is an estimate.

## 5. Acceptance criteria

The tests run each of the five tools against a stand-in server on this computer.

- **AC-1** With a key, each tool asks the named model, with the key, the same messages as a local one. It prints what leaves the computer before the first request, and the calls and tokens as its last line.
  Check: tests/test_cloud.py::Tools.test_each_tool_asks
- **AC-2** Wrong options and a run that is larger than the limit end with a message, without a request and without an `--out` file.
  Check: tests/test_cloud.py::Tools.test_refusals
- **AC-3** When the service refuses the temperature, the `--out` lines and the report say `left out`.
  Check: tests/test_cloud.py::Tools.test_temperature
- **AC-4** After a wrong key, and after the limit, the answers so far are reported and the exit code is 1. A repeated key is not in the output or the file.
  Check: tests/test_cloud.py::Tools.test_lost
- **AC-5** Without a key, requests, output and `--out` lines are the same as before, but for times.
  Check: tests/test_cloud.py::Tools.test_local_is_unchanged
- **AC-6** No committed prompt changes.
  Check: tests/test_prompts.py::Prompts.test_saved_prompts

## 6. Context files

- `specs/051-cloud-models-with-your-own-key.md` and what it built in `play.py`.
- `main` of the five tools. `_Says` in `tools/several.py` wraps the model. `tools/steps.py` asks more than one question for some decisions.
- `tools/measure.py`: `_format_test` reads the `--out` file and must still be able to.

## 7. Open questions

1. **Should a run that cannot fit in the limit be refused at the start?** `play.py` cannot know this, but these tools can. The other way is to use up the limit and report a part. Suggestion: refuse, because a part gives no verdict and still costs money.
