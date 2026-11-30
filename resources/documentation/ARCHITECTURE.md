# Architecture

```
ada (launcher) -> command_line.py ──> agent.py ──> ollama.py (standard library http.client, NDJSON stream)
                    │                    ├──> context.py      (estimate, calibrate, prune, validate and repair)
                    │                    ├──> permissions.py  (policy: hard denies, rules, defaults)
                    │                    └──> tools.py ──> filesystem.py  (workspace, protected paths, ignore, Git-aware enumeration)
                    │                                  ├─> project.py     (manifest parsing, entry-point ranking, cache)
                    │                                  ├─> symbols.py     (symbol index, references, outlines, repository map)
                    │                                  ├─> sandbox.py     (Bubblewrap command, masks, bounded runner, background jobs)
                    │                                  ├─> language.py    (language server diagnostics over JSON-RPC)
                    │                                  ├─> web.py         (public page fetch, search results, html to text)
                    │                                  └─> memory.py      (memory topics, index, project file)
                    ├──> configuration.py  (defaults, precedence, validation)
                    ├──> session.py        (atomic JSON sessions)
                    └──> statistics.py     (cumulative statistics)
```
About 8,200 lines of source (plus about 4,500 of tests and benchmark code), no third-party dependencies, no classes beyond data holders and the few stateful objects above.
Startup measured at about 0.12 s (`ada --version`).

## Request flow
1. `turn_run` appends the user message. Each step: prune if the calibrated estimate exceeds `prune_at`; one streaming `/api/chat` call;
   append the assistant message; for each structured tool call: `call_preflight` (summary, destructive flag, policy arguments) -> `Policy.action_decide` ->
   (ask) -> run -> clip for the model -> append the tool message. Arguments that are not a JSON object come back as an error quoting them.
   Tool calls written in the answer text (`<tool_call>` JSON, `<function=…>` blocks, or a bare JSON call) are read and run; an unreadable one
   gets up to two requests to send it again. The model's `thinking` stays on its messages for the rest of the request and is dropped
   when the next request starts. After the tool messages of a step, the `AGENTS.md` (or `CLAUDE.md`) of each subfolder a successful
   path call entered joins as a user message marked `_note` and `_instructions` (outermost first, each file once, the seen set read back
   from the messages so it survives sessions and pruning).
2. Notes ADA adds mid request (`_note`: retry requests, nested instructions, check reminders) are never turn starts for pruning.
   A reply without tool calls is sent back once when empty, and once when files changed (`edit`, `write`, writable `shell`; notes such as
   `.md` and `.txt` excepted) with no `verify` run since the last change; the turn result's `checked` says whether that was fixed.
3. Stops on: a reply without tool calls, a reply whose only calls mark every `plan` item done, `step_limit` (followed by one pass without tools that reports what is done and left), output limit,
   context exhaustion, two refusals in a run with no one to approve (also followed by one pass without tools that reports), or interrupt. Each stop reason is reported.
4. Loop guards: the third identical tool call in a turn is refused (a change after a check lets `verify` calls run again), and a tool that failed three times on the same target (path, pattern,
   command) is refused for the rest of the request.
5. `ask` and `task` run in the agent rather than in `tools.py`: `ask` goes to the interface's `question_answer`, and `task` builds a second
   `Agent` with its own `Tools`, a short helper prompt, read-only definitions, a quiet interface that refuses every approval, and
   `helper_steps` as its step limit. Its statistics count toward the turn, and the next main pass reads the whole prompt again.
6. Ollama requests are tried again up to three times (after 1, 3 and 8 seconds) when the service cannot be reached, answers 500 to 504, or
   drops before any output; a full `request_timeout` is not repeated.

## Prompt and cache design
Rules + memory instructions and index (up to `memory_index_characters`, about 600 tokens at the default 2000) + project file (up to
`project_file_characters`, about 1,150 tokens at the default 4000) + workspace line + repository map (up to `repository_map_characters`, about 570 tokens at the default 2000) + 16 tool schemas by default (about 2,025 tokens estimated; `fetch`, `search`, `image` and `diagnostics` are offered only when
turned on or installed, about 280 more).
Built once per session (again on `/cd` and `/reset`) and ordered identically on every request; a memory saved mid-session counts from the next one.
Memory topic hints ride on the user message, so they never change the cached start. Otherwise static,
no date, no per-turn metadata; the repository map is not rebuilt between requests. History is append-only until pruning triggers; pruning is deterministic and hysteretic
(prune at 80%, down to 55%) so cache invalidation happens rarely rather than every step.
Initial overhead without memory or project file is an estimate (characters/3.5): about 2,650 tokens. Measure the real figure with `benchmark.py live` (benchmark A, `prompt_tokens_sum`).

## Context management
`tokens_estimate` (characters/3.5) is calibrated by the measured `prompt_eval_count` when it is plausible. `prune_at` and `prune_to` are shares
of the prompt budget (context minus `output`), the same limit the hard stop uses. Pruning order: (1) replace old tool
results (all but the last two, and the latest `plan`) with a one-line stub, (2) drop whole old turns, putting a digest of earlier user requests at the top of the kept request, so user and assistant messages keep alternating, (3) stub more of
the current turn's results. The current user request is never touched. Assistant tool-call messages are never separated from their results.
If it still does not fit, the turn stops with an explicit "context exhausted" message.
Note: if Ollama's `prompt_eval_count` excludes cached prompt tokens, measured counts can be lower than the true prompt size; ADA then
reports the figure as estimated instead of trusting it.

## Repository intelligence
`project` enumerates files (Git index when available, else a bounded walk honoring ignore rules), parses root and nested manifests, scans source
files for `main`-style entry points, and ranks candidates: listed in a root app target (+45), in a nested target (+22), target name matches the
repository name (+15), primary language of the repository (+15), role penalties for test / vendored / generated / website / integration / example paths.
Evidence strings are returned with each candidate, plus a confidence level. Nothing is specific to any repository. Cache key: manifest modification times/sizes, root modification time, `.git/index` modification time.

`symbols.py` indexes definitions per file (Python with `ast`, other languages by patterns, C and C++ with brace scopes) and the identifiers each
file uses, saved as JSON under the data folder and read again per file only when its modification time or size changes. `references` reads only
files whose identifiers include the name. The map ranks files by how many other files use their distinctive names (defined in at most 3 files,
4 characters or more), plus entry points and the `project` role weights, and lists each file's top-level symbols within a character budget.
