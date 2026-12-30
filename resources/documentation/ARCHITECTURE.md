# Architecture

```
ada (launcher) -> command_line.py ──> agent.py ──> ollama.py (standard library http.client, NDJSON stream)
                    │                    ├──> context.py      (estimate, calibrate, prune, validate and repair)
                    │                    ├──> permissions.py  (policy: hard denies, rules, defaults)
                    │                    └──> tools.py  (registry, shared state, preflight and run dispatch)
                    │                           └──> tool_<name>.py  (one module per tool; tools_shared.py holds common helpers)
                    │                                 ├─> filesystem.py  (workspace, protected paths, ignore, Git-aware enumeration)
                    │                                 ├─> project.py     (manifest parsing, entry-point ranking, cache)
                    │                                 ├─> symbols.py     (symbol index, references, outlines, repository map)
                    │                                 ├─> sandbox.py     (Bubblewrap command, masks, bounded runner, background jobs)
                    │                                 ├─> language.py    (language server diagnostics over JSON-RPC)
                    │                                 ├─> web.py         (public page fetch, search results, html to text)
                    │                                 └─> memory.py      (memory topics, index, project file)
                    ├──> commands.py       (slash commands: help, completion, one handler per command)
                    ├──> terminal.py       (session line and the interface the agent talks to)
                    ├──> terminal_input.py (line reading, paging, editor, trust and resize-safe questions)
                    ├──> instructions.py   (base instructions, project context and repository map loading)
                    ├──> render.py         (markdown and code styling of streamed answers)
                    ├──> configuration.py  (defaults, precedence, validation)
                    ├──> session.py        (atomic JSON sessions, index, rotation to the Trash)
                    └──> statistics.py     (cumulative statistics)
```
About 9,000 lines of source (plus about 5,000 of tests and benchmark code), no third-party dependencies, no classes beyond data holders and the few stateful objects above.
Startup measured at about 0.12 seconds (`ada --version`).

## Tool modules
Each tool lives in `source/ada_agent/tool_<name>.py` and holds everything about it: `NAME`, `SCHEMA` (the definition sent to the model),
`call_run(tools, arguments)`, and when it needs them `call_preflight(tools, arguments, result_preflight)` (summary, policy arguments, destructive
flag, diff) and `tool_available(tools)` (offered only when turned on or installed). `tools.py` lists the modules in `MODULES_TOOL`, whose order is
the schema order and stays fixed for the prompt cache, and holds the state the tools share (`Tools`: workspace, configuration, read paths,
approved plans, the user's edited proposals, the task list, shell directory and variables, background jobs). `tools_shared.py` keeps the helpers several
tools use (argument parsing, diffs, atomic file replace, process result formatting). `test_tool_modules.py` checks that every module file is
registered, every tool has its module, the schema order and the helper's reading-only set.

## Command line modules
`command_line.py` holds the options and `CommandLine`, one run of ADA: it opens the chat or the first directory that opens (`place_open`,
`workspace_build` asks to trust a directory outside the roots, `workspace_open` builds the policy, tools and agent), starts or resumes the session
(`session_start`), then answers the one prompt (`prompt_run`) or reads lines (`loop_run`, `line_handle`). `request_run` runs one request:
`status_start` and `status_stop` follow it in the session line, `summary_report` and `figures_build` say how it ended. `commands.py` holds the
help text, tab completion and `HANDLERS`, one function per slash command given the `CommandLine` and the text after the command; `command_run`
expands short names and refuses commands the session does not offer. `terminal.py` is the `Terminal` interface and the session line,
`terminal_input.py` the line reader, Page Up pager, editor and questions, `panels.py` the status line, critter and panel block that a thread draws above the conversation (every write goes through the lock in `screen.py`), `instructions.py` the instructions and project context loading.

## Request flow
The whole run, from the launcher to the exit code, is drawn in [DIAGRAM.md](DIAGRAM.md).

1. `turn_run` keeps one request's state in `TurnState` and runs steps (`_request_open`, then `_step_run` until it stops: `_context_fit`, `_calls_read`,
   `_answer_settle` for an answer without calls, `_calls_run`, `_refusals_stop`; `_step_limit_reach` after the last). `_call_run` runs one call:
   `_action_decide`, `_approval_get`, `_tool_dispatch`, `_change_track`. The user message goes first. Each step: prune if the count (last measured prompt plus an estimate of what was added) exceeds `prune_at`; one streaming `/api/chat` call;
   append the assistant message; for each structured tool call: `call_preflight` (summary, destructive flag, policy arguments) -> `Policy.action_decide` ->
   (ask) -> run -> clip for the model -> append the tool message. Arguments that are not a JSON object come back as an error quoting them.
   Tool calls written in the answer text (`<tool_call>` JSON, `<function=…>` blocks, or a bare JSON call) are read and run; an unreadable one
   gets up to two requests to send it again. The model's `thinking` stays on its messages for the rest of the request and is dropped
   when the next request starts. After the tool messages of the first step with a successful workspace call (any tool but `plan`, `ask`,
   `fetch`, `search` and `memory`), the top `AGENTS.md` (or `CLAUDE.md`) and the repository map join as one user message marked `_note` and
   `_workspace`, built once per conversation and given again from that copy if pruning dropped it. Then the `AGENTS.md` of each subdirectory a successful
   path call entered joins as a user message marked `_note` and `_instructions` (outermost first, each file once, the seen set read back
   from the messages so it survives sessions and pruning).
2. Notes ADA adds mid request (`_note`: retry requests, nested instructions, check reminders) are never turn starts for pruning.
   A reply without tool calls is sent back once when empty, and once when files changed (`edit`, `write`, writable `shell`; notes such as
   `.md` and `.txt` excepted) with no `verify` run since the last change; the turn result's `checked` says whether that was fixed.
3. Stops on: a reply without tool calls, a reply whose only calls mark every `plan` item done, `step_limit` (followed by one pass without tools that reports what is done and left), output limit,
   context exhaustion, two refusals in a run with no one to approve (also followed by one pass without tools that reports), or interrupt. Each stop reason is reported.
4. Loop guards: the third identical tool call in a turn is refused (a change after a check lets `verify` calls run again), and a tool that failed three times on the same target (path, pattern,
   command) is refused for the rest of the request.
5. `ask` and `task` run in the agent rather than in their tool modules: `ask` goes to the interface's `question_answer`, and `task` builds a second
   `Agent` with its own `Tools`, a short helper prompt, read-only definitions, a quiet interface that refuses every approval, and
   `helper_steps` as its step limit. Its statistics count toward the turn, and the next main pass reads the whole prompt again.
6. Ollama requests are tried again up to three times (after 1, 3 and 8 seconds) when the service cannot be reached, answers 500 to 504, or
   drops before any output; a full `request_timeout` is not repeated.

## Prompt and cache design
Rules + memory instructions and index (up to `memory_index_characters`, about 600 tokens at the default 2000) + 16 tool schemas by default (about 2,025 tokens estimated; `fetch`, `search`, `image` and `diagnostics` are offered only when
turned on or installed, about 280 more). The project file (up to `project_file_characters`, about 1,150 tokens at the default 4000) and
the repository map (up to `repository_map_characters`, about 570 tokens at the default 2000) wait for the first workspace call, so
conversation pays for neither and the start stays cached.
The workspace line (`Workspace: <path>`) is the first user message, marked `_head`, after the system prompt and tool schemas: Ollama's
template puts the tools after the system text, so a path inside the system prompt made every `cd` read about 2,800 tokens again. Trimming
keeps it with the system prompt (`context.head_count`) and it never counts as a turn.
The mounted drives follow on the same message (`filesystem.drives_list`: real disks from `/proc/mounts`, one per device, labels from
`/dev/disk/by-label`, `/boot` and snaps left out).
Built once per session (again on `/reset`; `cd` changes only the workspace line) and ordered identically on every request; a memory saved mid-session counts from the next one.
Memory topic hints ride on the user message, so they never change the cached start. Otherwise static,
no date, no per-turn metadata; the repository map is not rebuilt between requests. History is append-only until pruning triggers; pruning is deterministic and hysteretic
(prune at 80%, down to 55%) so cache invalidation happens rarely rather than every step.
Models with recurrent layers (Qwen3.6) resume only from saved cache checkpoints, and the server saves one at the end of each prompt.
So preload asks the server to render the prompt with a marker message (`_debug_render_only`), cuts it after the last special token before
the marker and reads that text raw: its checkpoint sits where every request still matches, and the first request reads only its new
tokens (16.7 seconds for "hi" became 2.4). With a workspace it reads the instructions alone first, so a request in another workspace
(`/cd`) resumes where they end instead of a checkpoint about 1,000 tokens earlier. A server that cannot render gets the plain chat preload.
Initial overhead without memory is an estimate (characters/3.5): about 2,900 tokens. Measure the real figure with `benchmarks/benchmark live` (benchmark A, `prompt_tokens_sum`).

## Context management
Ollama has no tokenize endpoint, but every answer reports the exact size of the prompt it read (`prompt_eval_count`, cached tokens
included). `ContextManager.measure_record` keeps the latest measured prompt and, from the preload, the instructions with the tool schemas;
`tokens_count` takes the longest of the two that still starts the conversation and estimates only the messages added since
(characters/3.5 times a learned ratio). The ratio is seeded from the first measured prompt and then learned from how much the prompt grew
between two measures, weighed over the session (`SEED_WEIGHT`, growth under 100 estimated tokens ignored, kept within 0.5 to 2), so it
follows the conversation's text rather than the JSON schemas. `/model` forgets the calibration; helpers start from their parent's ratios.
With no measure left (pruning changed an older message and no preload ran), the instructions use the first ratio and the conversation the
learned one. `prune_at` and `prune_to` are shares
of the prompt budget (context minus `output`), the same limit the hard stop uses. Pruning order: (1) replace old tool
results (all but the last two, and the latest `plan`) with a one-line stub, (2) drop whole old turns, putting a digest of earlier user requests at the top of the kept request, so user and assistant messages keep alternating, (3) stub more of
the current turn's results. Each stub keeps the facts of its result in one line (`result_fact`, kept as `_fact`): the tool and its target,
the verdict (the `read` range, grep and test counts, `PASS`/`FAIL` of every check, the changed files of a diff, the exit code), the cause of a
failure (an exception, compiler or pytest `E` line), the test tally and up to four `file:line` places, made relative to the workspace.
The digest of dropped turns lists each request with the facts of its results and the first line of its answer, newest lines first within
2000 characters. The current user request is never touched. Assistant tool-call messages are never separated from their results.
If it still does not fit, the turn stops with an explicit "context exhausted" message.
Note: an Ollama whose `prompt_eval_count` leaves out cached prompt tokens reports far less than the prompt; a count under 60% of the
expected one is not learned from, and the figure is reported as estimated.

## Repository intelligence
`project` enumerates files (Git index when available, else a bounded walk honoring ignore rules), parses root and nested manifests, scans source
files for `main`-style entry points, and ranks candidates: listed in a root app target (+45), in a nested target (+22), target name matches the
repository name (+15), primary language of the repository (+15), role penalties for test / vendored / generated / website / integration / example paths.
Evidence strings are returned with each candidate, plus a confidence level. Nothing is specific to any repository. Cache key: manifest modification times/sizes, root modification time, `.git/index` modification time.

`symbols.py` indexes definitions per file (Python with `ast`, other languages by patterns, C and C++ with brace scopes) and the identifiers each
file uses, saved as JSON under the data directory and read again per file only when its modification time or size changes. `references` reads only
files whose identifiers include the name. The map ranks files by how many other files use their distinctive names (defined in at most 3 files,
4 characters or more), plus entry points and the `project` role weights, and lists each file's top-level symbols within a character budget.
