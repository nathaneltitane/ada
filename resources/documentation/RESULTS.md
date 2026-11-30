# Results: what was run, and what was not

Built and tested in a cloud sandbox: Linux x86_64, 2 vCPU, Python 3.13, git present, **no Bubblewrap, no Ollama, no network, no StudWorx checkout,
and no copy of the 0.1 `ada` source**. Anything needing those was not run. Nothing below is a model-quality or NUC-speed measurement.

## Automated tests (`python3 -W ignore -m unittest discover -s source/testing`)
106 tests: 101 passed, 0 failed, 5 skipped (the real-Bubblewrap tests). Re-run on your machine, where the skips should execute.

| Spec item | Status |
|---|---|
| Python syntax, configuration validation, 0.1 configuration compatibility | Passed |
| Deterministic project identification; mixed-language; primary against auxiliary application | Passed (synthetic fixtures, including a Qt/qmake repository shaped like the StudWorx description) |
| Bounded list / glob / grep; ignore rules; Git-aware; non-Git | Passed |
| Protected paths; symlink escape; filesystem boundary | Passed |
| Sandbox initialization; network isolation; secret masking; `.git` read-only | **Not run** (needs Bubblewrap). Argv construction and fail-closed refusal: passed |
| Safe command authorization; destructive-operation approval | Passed (policy and agent-loop tests) |
| File creation; targeted edit; atomic writes; truncation | Passed |
| Command timeout; subprocess cleanup (including background children) | Passed (bounded runner exercised without Bubblewrap) |
| Context pruning; valid tool-call sequences; session persistence/recovery/migration | Passed |
| Ollama streaming; structured tool calls; multiple calls; tool error recovery | Passed **against a scripted mock server**, not a real Ollama |
| Complete request timing; cumulative statistics | Passed (mock) |
| Installer: backup, no overwrite, migration, Bash function untouched | Passed |
| Cold / warm inference benchmarks (A, B); Git inspection (C) | **Not run** (needs Ollama + bubblewrap) |
| StudWorx entry-point benchmark without hints (D) | **Not run.** Deterministic `project` ranking passes on a synthetic repository; whether the model then reports the right file is unmeasured |
| Controlled development task (E), context endurance (F) | Plumbing passed with a scripted model; **not run with the real model** |

## Measured here (`benchmarks/benchmark.py offline`, 2 vCPU sandbox, 20,000-file synthetic Git repository)
Startup 0.06 s. `project` cold 0.38 s, cached ~0 s. `list` 1 millisecond. `glob **/*.cpp` 0.06 s. `grep` over all 20,000 files 0.5 s.
Raw file: `benchmarks/results/offline-*.json`.

## Estimated, not measured
Initial prompt overhead: about 1,640 tokens by a characters/3.5 estimate (system 209 + tools 1,434), against the 1,000 target and ADA 0.1's measured 603 (4 tools).
The real number depends on Qwen's tokenizer and chat template; benchmark A reports it as `prompt_tokens_sum`. If it exceeds 1,000, shorten `system.md` or tool descriptions.
ADA 0.2 is expected to be above 0.1's 603 because it exposes 12 tools instead of 4.

## To produce the real numbers
`python3 benchmarks/benchmark.py live --repository /path/to/repository --cold` (needs Ollama and Bubblewrap). Compare complete-request `wall_seconds`
(not final-pass timings) against the 0.1 and OpenCode figures in the spec, which only cover the final pass or are not strictly comparable.
