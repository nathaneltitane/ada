# Results: what was run, and what it showed

Measured on 2026-11-29 on the machine ADA is built for: Intel Core i7-8809G (4 cores, 8 threads), 31 GB of memory, no swap,
Radeon RX Vega M, Debian with Python 3.11, Bubblewrap 0.8.0 and Ollama. The model is `ada`: qwen3-coder 30B (Q4_K_M) with a 32,768 token context.
Raw files stay on the machine that ran them (`benchmarks/results/` is not in the repository): `live-20261129-233526.json` and `offline-20261129-233555.json`.

## Automated tests (`python3 -W ignore -m unittest discover -s source/testing`)
193 tests: all pass, 1 skipped (the test for a machine without Bubblewrap; since 2026-12-04 Bubblewrap is required and that test runs everywhere). The real-Bubblewrap tests run here: start-up and read-only
workspace, network isolation, hidden secrets, home and environment, `git` working with its configuration masked, `.git` read-only even with
write access, timeouts and output caps, and the memory and process caps in a systemd scope.

## Live benchmarks (`benchmarks/benchmark live --model ada --repository /media/internal/Git/studworx`)
Every request is a real `ada -p … --statistics json` run. Seconds are wall clock for the complete request.

| Benchmark                                            | Result                                                 | Seconds                     | Passes / tool calls | Prompt tokens          |
| ---------------------------------------------------- | ------------------------------------------------------ | --------------------------- | ------------------- | ---------------------- |
| A: first request, model in memory, prompt not cached | "OK"                                                   | 342.5                       | 1 / 0               | 2,188                  |
| B: same request again                                | "OK"                                                   | 1.2                         | 1 / 0               | 2,188                  |
| C: `git status --short` through the shell tool       | correct, clean repository                              | 66.8                        | 2 / 1               | 4,445                  |
| D: StudWorx entry point, no hints, read only         | `source/application/sw_main.cpp`, repository unchanged | 632.5                       | 2 / 1               | 6,369                  |
| E: fix a bug in `average()`, run the `unit` check    | fix correct, check not run                             | 876.1                       | 9 / 9               | 23,891                 |
| F: 8 resumed requests in one session                 | 8 of 8 correct, history valid, no pruning              | 250 to 290 each (first 553) | 2 / 1 each          | context grew to 10,865 |

- **Prompt overhead:** 2,188 real tokens for the system prompt, instructions and 12 tool schemas, against 1,643 estimated at 3.5 characters per token.
  The estimate is calibrated on the first answer, so pruning works from the real figure.
- **Prompt cache works:** B answered in 1.2 seconds after A's 342. In E, 20,778 of 23,891 prompt tokens came from the cache.
- **The model's speed is the limit, not ADA:** tool time was at most 0.23 seconds per request. This machine evaluates prompts at about
  5 to 6 tokens a second (most of the model runs on the processor), so every new 1,000 tokens of tool results costs about 3 minutes.
- **E, the development task:** the model found the bug and made the right one-line edit (the test suite passes independently afterwards), but called
  `verify` with the detected `pytest` check instead of the configured `unit` check the request named. `pytest` needed approval, and with
  no one to approve, the run stopped after two refusals with "needs approval for shell python3 test_calculator.py, verify pytest".

## Found by the live runs and fixed
An earlier run the same day, before these fixes, failed C and E:
- **C:** every `git` command in the sandbox failed with "Permission denied" on `.git/config`. Bubblewrap mounts binds without devices, so a file
  masked with `/dev/null` cannot be opened. Masks are now an empty read-only file; `.env` files and other masked files read as empty too.
- **E:** the model ran the tests through `shell`, was told "user declined" twice and the run stopped without an edit. A refused call in a run
  with no one to approve now says so and points to the `verify` tool; in the second run the model made the fix.
- **F:** the benchmark looked for its session in the wrong directory, so `history_valid` was never reported. It is now, and the history is valid.

## Measured without the model (`benchmarks/benchmark offline`, 20,000-file synthetic Git repository)
Start-up 0.12 seconds. `project` cold 1.13 seconds, cached 0.001 seconds. `list` 0.006 seconds. `glob **/*.cpp` 0.15 seconds. `grep` over every file 1.6 seconds.

## Live regression on 2026-12-01

Checkout `e5a87c1` ran the bundled prompt with the local `ada` model, an isolated configuration, and a throwaway calculator repository. Each conversation probe started a new session. A standalone `test` and “What can you do?” both invoked `project`. A standalone `teest` asked for clarification without a tool call.

Benchmark E took 110.43 seconds. ADA read the implementation and its tests and diagnosed the off-by-one error. It then tried two shell test commands that required approval and stopped with the fixture unchanged. It never invoked the requested `verify unit`. A direct diagnostic through the same permission policy and Bubblewrap allowed the named check, caught the bug, and passed both tests on a separately corrected copy.

### Results after the fixes

- `test`, `teest`, and “What can you do?” each returned a one-sentence reply with zero tool calls in both live runs. Each took 0.13 seconds or less from the launcher.
- Benchmark E passed twice, in 94.75 and 93.53 seconds. Each run made the one-line edit, called `verify unit`, and reported success after six model passes and five tool calls. An independent run passed both fixture tests each time.

### Installed launcher and smoke follow-up

- The installed launcher passed all three standalone conversation probes. It also completed benchmark E in 175.65 seconds with the previous bundled prompt active. ADA rejected an attempted shell test in favor of the requested `unit` check, fixed the one-line defect, and reran the named check successfully. Both independent tests passed.
- With `qwen2.5:1.5b`, four of five single-attempt smoke runs guessed file contents without calling `read`. Adding a smoke-specific system prompt alone produced five further guesses. With the same focused prompt and `qwen3.5:4b`, all five runs made a real `read` call, returned the new token, and refused the unknown model. The workflow now uses that model.

### Preload and directory changes

The Ollama journal for the cold-start window records 7.78 seconds to start the runner and 64.93 seconds to evaluate 3,299 uncached prompt tokens. The terminal measured 68.7 seconds to Ready. The server and terminal timings use different intervals.

One directory change took 55.1 seconds while another preload evaluated 2,992 tokens. The directory-change request itself reused 3,293 of 3,299 tokens and evaluated the remaining six in 0.38 seconds. A directory change now skips inference when the model, shared instructions, tool schemas, and runner settings match. If they change, ADA still preloads the new profile. Interactive startup and the installer still preload the model.

## Still open
- Named-check selection has been verified on benchmark E. Other project configurations and check runners still need broader live coverage.
- Speed on this machine is set by prompt evaluation. Shorter tool output and fewer re-reads matter more than any change to ADA's own code.
