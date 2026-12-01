# Changelog

## 2026-12-01
- "test" no longer runs tools (Screenshot-20261201-085427). Three causes, all fixed: the memory hint matched "test" to the bash topic
  and told the model to read it "before working", so the message read as work; it now needs two shared words (`SCORE_HINT`) and says
  to read topics only if the message asks for work. A call beside an answer was only dropped when the answer ended in "?"; now any
  question in the answer drops it, code in backticks left out (`question_asks`), calls written in the text too. An empty `<tool_call>`
  left after an answer asked the model to resend a call; it is now dropped and the answer stands (`PATTERN_TAG_TRAILING`).
- Fast first start after an update: the installer reloads the user services and starts `ada-preload.service` without waiting
  (`service_start`), so Ollama reads the new instructions once in the background. Before, the cache only held the old layout until the
  next login, and the first start read about 2,855 tokens again (61.5 s). Uninstall reloads the user services too (`service_reload`).
  Installs under `ADA_INSTALL_HOME` leave the services alone.
- Tool calls are labelled: each call shows as `[  ▷  ] Tool · shell · pwd` (`LABEL_TOOL` in `COLOR_LABEL`, tan; the tool name bold,
  `PATTERN_SUMMARY` splits a summary into name with flags and argument). The Done line names the tools called
  (`3 tools (shell, read, project)`, `Statistics.tool_names` filled by `tool_add`).
- Blank lines everywhere: a result preview sits apart from its call (blank line above and below), the approval diff and the Allow prompt
  sit apart from the question, a full diff from the prompt, question options and the Answer prompt from the question, and `/statistics`
  and `/configuration` part their blocks.
- `cd` no longer reloads the model for a minute: `Workspace: <path>` sat at the end of the system prompt, which Ollama's template places
  before the tool definitions, so a new folder changed the cached start at about token 811 and made Ollama read about 2,845 tokens again
  (60 s at 47 tokens a second). The line is now a head message after the tools (`TEMPLATE_WORKSPACE`, `Agent._messages_head`, marked
  `_head`, kept by trimming through `context.head_count`, never a turn); `instructions_build` and `instructions_load` lose their root.
- `pwd` names the folder: `_root_shorten` turned the workspace path itself into ".", so the model reported "." as the folder. The path
  stays whole now and only paths inside it are shortened.
- A folder of repositories is named as one: the project overview called /media/internal/Git a git repository holding StudWorx. The first
  line now gives the full path and "a folder, not a git repository", and lists the separate repositories inside (`repositories_find`,
  up to `REPOSITORIES_LISTED`); cache version 4.
- Quieter Done line: the summary after each request is indented without a marker and drawn in the faded color, the same as the empty part of the panel bars
- Questions wait for you: an answer that ends in a question to you ends the request, and nothing runs beside it
- Faster start: ADA no longer maps the folder when it opens, and a plain chat leaves more room in the context

## 2026-11-30
- Conversation first, project context on demand. "teest" and "test" in the home folder still answered and called project, list and read.
  The cause was the routing, not missing small talk words: the base prompt called ADA a coding agent and said to call project first, the
  project tool said the same, and the project file and repository map went into the instructions at start, so every message read as work.
  `system.md` (and `BUILTIN_SYSTEM`) now puts conversation first, says an open workspace or earlier work is not a request, and asks when a
  message is unclear; the project tool is for a task that needs a workspace not looked at yet. The project file and repository map wait
  for the first successful workspace call (any tool but `TOOLS_CONVERSATION`: plan, ask, fetch, search, memory) and join as one note
  marked `_workspace` (`workspace_context_load`, `memory.workspace_context_build`, `Agent._workspace_context_add`), built once per
  conversation, given again from that copy if pruning drops it, read again after `/reset` and `/cd`. Conversation reads no project file
  and indexes nothing. The strict small talk match (`WORDS_SMALL_TALK`, `PATTERN_SMALL_TALK`, `NOTE_SMALL_TALK`) and the strict rule
  (`INSTRUCTIONS_STRICT`) are gone; strict and lenient differ only in paths and mapping. An answer ending in a question back to the user
  ends the request in both modes and drops any call beside it. The start prompt is about 180 tokens longer and about 1,650 shorter
  with a 4000 character project file and the default map.
- A resize keeps the conversation and the prompt: the wrapper clears only the rows above the session line and redraws its panel, instead
  of pushing the screen into the history, and ADA redraws a waiting prompt with what was typed (`input_read`, `input_redraw`).
- Grep: a pattern with regex characters that finds nothing, or is no valid regex, is searched again as plain text with a note (the model
  searched `mode_run="${mode_code}"` and got 0 matches). A type also takes scripts without an extension by their first line's interpreter
  (`TYPES_SHEBANG`, `shebang_find`), so `type: "sh"` finds `bash-function-ada`. The scan loop is `_grep_scan`.
- The session line comes back after a window move or resize: the wrapper passes its row as `ADA_ROW_SESSION` and sends USR1 once it has
  cleared the screen (`SIGNAL_SESSION_REDRAW`, `session_redraw_setup`). A running countdown goes on drawing on that row.
- Colors by name in `messages.py` (`COLOR_LAVENDER`, `COLOR_TAN`, `COLOR_GREEN`, `COLOR_GREY`, `STYLE_BOLD`), with the use constants
  (`COLOR_MARKER`, `COLOR_FADED`, the `STYLE_*` of `render.py`) built from them. The Done line values are grey (`COLOR_FADED`) instead of
  teal, and the unused `COLOR_VALUE` is gone.
- Mode, `"mode"` and `--mode`: `strict` (default) or `lenient` (`MODE_STRICT`, `MODE_LENIENT`), also settable per project. Strict adds a
  rule to the instructions that a greeting, thanks or a question naming no work gets a short answer without tools (a "hi" in the home folder
  ran 9 tool passes in 117 seconds: project, verify with no change, a read of `/local/share/...` with the dot of `.local` dropped), reads
  only exact paths (a near miss is named in the error, not read) and maps only projects (`.git` or a build manifest, `map_check`). Lenient
  leaves tools to the model, reads the one match of a path off by its leading folders or a dropped dot, and maps any folder. The wrapper
  takes `--mode` too. Instructions alone did not hold with qwen3-coder 30b ("hello there", "how are you?" and "what can you do?" answered
  and then called project in every probe, wherever the rule stood), so strict mode also matches a whole message of small talk
  (`WORDS_SMALL_TALK`, `PATTERN_SMALL_TALK`), adds the rule to it as a note and drops any tool call beside the answer. The tools stay in the
  request so the cached prompt holds. The rule itself follows the first line of the instructions, where it weighed most. The CI smoke
  check runs lenient, since its small model asks for `/tmp/token.txt`.
- Mapping shown as it happens: from 1 second on, `Mapping <folder> · <files> files · <seconds> seconds` is redrawn on one line
  (`MapProgress`, every `SECONDS_PROGRESS` 0.25 seconds) and stays as `Mapped …` once done. A missing path with a dropped leading dot
  (`/local/share` for `.local/share`) is named in the hint.
- The preload countdown stands in the session line in place of the path and the line is redrawn with the path when ready, instead of a
  separate information line. Typing is hidden while it is redrawn (it went into the line and wrapped it) and kept for the prompt.
- Chat preload sends one token instead of an empty message list: the empty list returned at once, so "Ready: 0.0 seconds" showed while the
  login preload was still warming the model and the first answer then queued for 47 seconds. The preload now waits its turn and times it.
- Statistics: "Waiting for the model" (elapsed time outside inference, tools and approvals) and "Bytes per token" (prompt bytes over measured
  prompt tokens, new field `prompt_bytes`). The Done line is dot separated with values in the launcher panel's teal (`COLOR_VALUE`), names
  the wait from 1 second on and adds bytes per token. The dot is `SEPARATOR_VALUES`, used by the header too.
- `/stats` and `/info` run `/statistics`, `/config` runs `/configuration`, and any unique start of a command runs it.
- `--preload` short letter is now `-l` (load), was `-P`.
- A missing path names what the model likely meant: the same path with leading folders dropped (`workspace/token.txt`, `/token.txt` give
  `token.txt`), or else up to 3 files with the same name in the workspace, skipping ignored folders and never naming protected files. A small
  model in the CI smoke check had stopped at a bare "not found". `read` goes one step further: when the path with leading folders (or its
  leading slash) dropped is a file in the workspace, it reads that file with a note saying so, since a small model asked for
  `/tmp/<parent>/token.txt` three times and stopped even with the hint. Only missing paths are corrected; paths outside the workspace and
  protected paths are refused as before, and changing tools keep the hint only. The smoke report now lists each call's arguments and the start
  of its result.
- Answers are styled as they stream when color is on (`render.py`): headings without their marks, bold, inline code, bullets as `•`, quotes as `│`,
  and fenced code blocks highlighted by language (keywords, strings, numbers, comments with `#`, `//` or `--`); code lines are not wrapped and
  markers left open end with the line. Reasoning and color off stay plain. `--color always` styles, indents and wraps piped answers too.
- Approval prompt: `d` shows the whole diff when the 30 lines shown leave some out (plans now carry `diff_full`); `e` opens the proposed file
  of an `edit` or `write` in `VISUAL` or `EDITOR` through `cache/approval-draft<extension>`. An unchanged draft is a yes, a changed one is written
  instead of the proposal (still checked against the approved digest) with a result note telling the model to read the file again, and a failed
  editor asks again. Neither is ever kept as always. Line counts in `edit` and `write` results now come from the whole diff, not the first 40 lines.
- `/model` checks the name against Ollama's `/api/tags` (a missing tag means `latest`) and lists the installed models; an unknown one is refused
  with the installed names and `ollama pull`. When Ollama does not answer it is set with a warning. `--model` is checked the same way at start.
- Sessions: `sessions/index.json` keeps a summary per session (updated, workspace, preview, modification time, size), so `/sessions` and
  `--resume latest` read only files that changed; files that vanished drop out. New setting `sessions_keep` (100, `0` keeps all,
  `--sessions-keep`): saving a new session past it sends the oldest to the Trash through gio, never the current one; without gio all are kept.
  `index` is no longer a valid session name.
- `Terminal` no longer takes the unused `approve` argument.
- Python 3.10 is the stated and checked minimum (was 3.9, which GitHub's Ubuntu 26.04 runners no longer offer, so it could not be tested): the
  launcher refuses older versions, `install.sh` checks 3.10, and tests check that the launcher, `install.sh`, README and USAGE agree and that
  every source parses with the 3.10 grammar.
- CI runs the tests on Python 3.10 to 3.14, and a smoke job installs Ollama, pulls `qwen2.5:1.5b` and runs `benchmark.py smoke`: a missing model is
  refused, and a real `read` tool call returns a file's token (up to 3 attempts, each reported). Releases wait for both.
- Benchmark session readers skip `index.json`. Stale bytecode of removed modules was cleared from the repository.
- `grep`: `context`, `before` and `after` (0 to 10) show lines around matches as `path-N- text` beside `path:N: text`, with `--` between groups;
  `mode` `files` lists matching files and `count` counts matches per file; `type` takes file types such as `py,c,js` (with aliases such as
  `python`, `markdown`); the 10-matches-per-file cap is now said in the footer. With `rg` on the path, ripgrep picks the matching files first
  (`--no-config --no-ignore --hidden`, in batches of 500), and ADA reads the lines; a pattern ripgrep cannot read falls back to Python.
- `read` and `fetch` end with "more available, continue with start=N".
- `git`: `show` (a commit, default `HEAD`), `blame` (`path`, `start`, `lines`), `branch` (all branches), `ref` on `diff`, `log`, `show` and `blame`
  (a commit, branch, tag or range; spaces, colons and a leading dash refused), `patch` on `log` for changes with the history. New defaults
  `git.show`, `git.blame`, `git.branch`: allow.
- `shell`: `command` runs one bash line as `bash -c` and always asks; each word is checked for refused programs, `git push` and paths outside the
  workspace. `directory` and `environment` (a null value removes a variable) are kept for later calls; a command run in a subfolder says so.
  Standard error comes after the output under `[standard error]`. `background` starts the command as a job (at most 4, `timeout` up to 3600 seconds,
  default 1800) and returns its number.
- New tools: `job` (new output, exit code, stop, list), `plan` (task list, the latest kept whole when the context is trimmed), `ask` (a question at
  the prompt with numbered answers; unattended runs tell the model to choose and say so), `task` (a helper `Agent` with read-only tools, its own
  prompt and context, `helper_steps` steps, statistics merged), `diagnostics` (language server in the read-only sandbox), `image` (Ollama vision
  model, `keep_alive` 0), `fetch` and `search` (public http and https only, every resolved address and redirect checked, always ask).
- Tools offered depend on the settings: `fetch` and `search` with `web`, `image` with `vision_model`, `diagnostics` when a language server is
  installed or set in `language_servers`. 15 tools by default, about 1,830 tokens estimated, after shortening every description.
- Settings `web` (false), `search_url`, `vision_model`, `language_servers`, `diagnostics_timeout` (30), `helper_steps` (20), with options.
- Permissions: `job`, `plan`, `ask`, `task`, `diagnostics`, `image` allow; `fetch` and `search` ask and are never loosened to allow.
- The instructions add one line on `plan`, `task` and `ask`.
- New tool `symbol` (allow): `definition` of a name or `owner.name`, with similar names when none is found; `references` with the definition
  marked and each use's enclosing function or class (`[in sandbox_prepare]`); `outline` of a file with line ranges and nesting; `map` of the most used files, narrowed by a folder. Python is read with `ast`
  (a pattern fallback for files that do not parse); C and C++, JavaScript and TypeScript, Rust, Go, Java, Kotlin, C#, Swift, shell, Lua,
  Ruby and PHP by patterns, C and C++ with brace scopes so statements inside bodies are not definitions. The index is saved under the data
  folder and each file is read again only when its modification time or size changes; links, protected, ignored and binary files and files
  over 1 MB are skipped. 16 tools by default, about 2,025 tokens estimated.
- The instructions say to find definitions, callers and outlines with `symbol` before `grep`, the `symbol` and `grep` descriptions say which
  is for what, and a `grep` for a plain name (`name`, `\bname\b`, `def name`, `class\s+Name`) that matches code ends with the `symbol` call
  that answers it exactly. Benchmark G asks three code navigation questions on a copy of ADA's source and counts the `symbol` calls:
  `symbol` was used in 1 of 3 answers before and 3 of 3 after, correct answers went from 1 to 3 once uses name their enclosing function.
- Repository map: the most used files with their top-level symbols, ranked by how many other files use their names, entry points and roles,
  joins the instructions at start, on `/cd` and on `/reset`, up to `repository_map_characters` (2000, `0` turns it off, option
  `--repository-map-characters`). It is not rebuilt between requests, so the cached start stays the same.
- Ignore rules follow gitignore: last match wins, `!` brings a path back, a leading or middle `/` anchors, a trailing `/` matches folders only,
  `**`, `[!x]` and backslash escapes; a path inside an ignored folder stays ignored. Outside Git, `.gitignore` files in the root and every folder
  apply to `list`, `glob`, `grep` and `project`; ADA's own `ignore` patterns win over them. `glob` no longer drops the dot of `.github`.
- The sandbox's protected-file scan keeps each folder's modification time and reads again only folders that changed (changes from the last
  2 seconds are never trusted); the limit still refuses to run when a workspace is too large.
- Token counts start from the exact prompt size Ollama measured on the last answer (cached tokens included; Ollama has no tokenize endpoint)
  and estimate only the messages added since. The preload measures the instructions with the tool schemas, which stay exact after pruning.
  The characters-per-token ratio is learned from how much the prompt grew between answers, over the whole session, instead of from the whole
  prompt, which the JSON schemas skewed; `/model` starts the calibration again and helpers start from their parent's.
- Pruned tool results keep their facts in one line instead of the first line of output: `read calc.py: lines 1-200 of 500`,
  `verify: PASS py_syntax, FAIL unit; AssertionError: -1 != 3; FAILED (failures=1); at test_calc.py:5`, `git diff: 2 files (+5 -3): a.py, b.py`.
  The digest of dropped requests now lists, under each request, the facts of its results and the first line of its answer, within 2000 characters.
- Command, job and check output shows paths inside the workspace relative to it, so a traceback names `inventory/test_stock.py` instead of a long
  absolute path the model misread in a live run.
- Sandbox home: commands see the real home path, empty, with the folders in the new `sandbox_paths` setting (default `~/.local/bin`,
  `~/.local/lib`, `~/.cargo`, `~/.rustup`, `~/.nvm`, `~/go`) mounted read only when they exist. Their `bin` folders, and the newest nvm Node,
  come first in `PATH`; language servers are found there too. Protected names directly inside them are hidden. The home folder, a folder
  above it, ADA's own folders and private folders such as `~/.ssh` are refused; a project cannot set it.
- Commands get an `/etc/passwd` and `/etc/group` holding only the user and `nobody`, so Git, ssh and build tools find the user's name.
- Network: `network` on `shell` and `"network": true` on a verify check share the machine's network and its name lookup and certificate
  files. New permission `network`: always asks, even over an allow rule, is never saved as always and is refused in unattended runs;
  `deny` turns it off. Refused programs stay refused. The approval reads `shell[network]` or `shell[write network]`.
- A failed command without network or write ends with a note naming the switch it needed, when the output shows a lookup failure, a
  package tool timing out or a file it could not create (in a live run npm waited 60 seconds and the model never learned why).
- An `ask` question asking leave to turn on network or write is not put to the user; the model is told to make the call, whose approval asks,
  so an install asks once instead of twice. A package tool or git download that failed without network is told to use network and write together. The instructions say the same: never use ask for permission.
- 254 tests (1 skipped when Bubblewrap is installed): grep modes and ripgrep, git operations, command line checks, kept shell settings, background jobs,
  plan pruning, ask, helpers, web parsing and address checks, a scripted vision model and a scripted language server, kept reasoning,
  check reminders, empty answers, nested and fallback project instructions, per-line indentation, refusal summaries, closed plans, note edits, edits without a change, checks after a change,
  measured counts, small growth, counts after pruning, result facts, kept facts and digests, relative paths in command output, mounted tool folders, user lookup, the search path and newest Node, sandbox path refusals, network approvals, notes naming the network or write switch a failure needed, permission questions turned back into the call.
- Warm-up renamed preload everywhere: `--preload`/`-P` (was `--warm-up`/`-W`), setting `preload_seconds`, login service `ada-preload.service`.
- Removed the ADA 0.1 carry-over: `--migrate`/`-M`, the installer's session step and older `lib` folder handling, the `stats` session field.
- Instructions rewritten around a work method (explore, plan, edit, check, report), reasoning rules (know what a call should show, base claims
  on tool output, change approach after a failure, ask when blocked) and a worked example of a call sequence; about 2,650 tokens with the
  default tools, up from about 2,250.
- The model's reasoning (`thinking`) is kept on its messages and sent back for the rest of the request, then dropped when the next request
  starts; pruning drops all but the latest reasoning first.
- A request that changed files (`edit`, `write`, a writable `shell` call) and ends with no `verify` run after the last change gets one reminder
  naming the project's checks; when the answer still comes without a check, ADA warns "Not checked" and `--json-statistics` gives `"checked": false`.
- An empty answer is sent back once with a request to call a tool or answer; an answer cut by the length limit now stops at once.
- Nested project instructions: the first time a call works under a subfolder with its own `AGENTS.md`, it is added to the conversation, outermost
  folder first, each file once per conversation. `CLAUDE.md` is read in any folder, the top one included, that has no `AGENTS.md` (the `project_file` name).
- `read` separates line numbers with `→` (`6→\tfor …`) instead of a tab, which in tab-indented files read as one more indentation level.
- `edit` matched ignoring whitespace maps each indentation width of `old` to the file's width at the same line, so a block whose first line
  has the right indentation and the others one level too many is written as the file has it.
- A refused call in an unattended run names the refused step and says not to run it another way, such as through `shell`; when refusals stop
  the run, the model reports without tools what is done and what is left, naming a refused step only if the work still needs it.
- An answer sent with `plan` calls that mark every item done is the final answer: the plan is saved and the request ends, where before the
  model could repeat the same plan update and answer for several passes.
- Edits to notes (`.md`, `.markdown`, `.txt`, `.rst`, `.adoc`), such as a change log entry, need no check and send no reminder.
- An `edit` whose result is the text already in the file is refused with "nothing to change" instead of reporting `+0 -0 lines` as a change.
- A change after a check resets the identical call guard for `verify`, so the same check can run again on the changed files.
- A passing `verify` after a change ends with "Checks pass. Do what the project instructions still ask for this change, then give the final
  answer; no more checks are needed.", so the model finishes folder rules such as a change log entry instead of checking again.

## 2026-11-29
- Tool arguments that are not a JSON object come back to the model as an error quoting them, instead of running the tool with none.
- Tool calls written in the answer text are read and run: `<tool_call>` JSON, `<function=…>` blocks with `<parameter=…>`, or a bare
  JSON call; an unreadable one is sent back up to two times with a request to try again.
- Ollama requests are tried again up to three times (after 1, 3 and 8 seconds) when the service cannot be reached, answers 500 to 504
  while a model loads, or drops before any output. A full `request_timeout` and a 404 are not repeated.
- A run with no one to approve (`-p`, piped input) stops after two refused calls with "needs approval for …" instead of looping.
- A tool that failed three times on the same target (path, pattern or command) is refused for the rest of the request.
- Context pruning puts the digest of dropped requests at the top of the kept request instead of a separate user message, and
  `prune_at`/`prune_to` are shares of the prompt budget (context minus `output`), the same limit as the hard stop.
- Defaults: `output` 4096 (cut to half of the context), `step_limit` 50, and `context` 0, which reads `num_ctx` from the model file through
  `/api/show` at start and on `/model` (16384 when the model sets none). At the step limit the model writes a short report without tools.
- `project` lists the checks configured under `verify`, marked "(configured)", and detects `pytest` from `test_*.py` and `*_test.py` files anywhere.
- Tool descriptions say when to use each tool and give an example call; plain parameters stay bare to keep the schema near 1,400 tokens.
- `edit` needs the file read first in the request. A match differing only in leading tabs or spaces is applied, with the replacement
  re-indented in the file's own style. `replace_all` changes every occurrence, and `edits` takes several replacements, all or none.
- `write` may replace a file read first: it always asks, shows the diff, writes exactly what was approved, keeps the file mode, and is
  marked destructive when it removes most of the file.
- The memory cap's systemd scope also sets `MemorySwapMax=0`, so swap does not count as room under the cap. The live benchmark reads commented settings.
- `benchmarks/bench.py` is now `benchmarks/benchmark.py`, and its `--repo` option is `--repository`.
- Sandbox masks (`.git/config`, `.env` and other protected files) are an empty read-only file instead of `/dev/null`: Bubblewrap mounts binds
  without devices, so `/dev/null` read as "Permission denied" and every `git` command in the sandbox failed. Found by the live benchmark C.
- In a run with no one to approve, a refused call tells the model so and points it to the `verify` tool, instead of "user declined".
- The live benchmark F reads its session from the right folder, so `history_valid` is reported.
- 193 tests (1 skipped when Bubblewrap is installed); benchmarks A to F run live, results in `resources/documentation/RESULTS.md`.
- Documentation: ADA's `temperature` wins over the model file's own; `top_p`, `top_k` and the rest still come from the model file.
- Date versions like StudWorx: the version is the release date (`__version__`, `ada.1`), moved with `tools/ada-version --date` and bumped by the same
  script as the pre-push hook; CI publishes one GitHub release per date with `ada-<date>.tar.gz` and the `NOTICE.md` entry as notes (`RELEASES.md`).
- Full-word names, renamed outright (old names are no longer read; edit existing files):
  - settings file `config.json` is now `configuration.json`, also in `<workspace>/.ada/`
  - settings `max_steps` -> `step_limit`, `tool_chars` -> `tool_characters`, `preview_chars` -> `preview_characters`,
    `memory_index_chars` -> `memory_index_characters`, `project_file_chars` -> `project_file_characters`,
    `sandbox_memory_mb` -> `sandbox_memory_megabytes`, with the matching command line options
  - option `--json-stats` -> `--json-statistics`; slash commands `/stats` -> `/statistics`, `/config` -> `/configuration`
  - environment variables `ADA_CONFIG_DIR` -> `ADA_CONFIGURATION_DIRECTORY`, `ADA_DATA_DIR` -> `ADA_DATA_DIRECTORY`, `ADA_LIB` -> `ADA_LIBRARY`
  - tool parameters `op` -> `operation` (git, memory) and `n` -> `count` (git log)
  - statistics keys `*_s` -> `*_seconds`, `stats` -> `statistics` in sessions and `--json-statistics` output; older sessions still load
  - modules `cli.py`, `config.py`, `stats.py` -> `command_line.py`, `configuration.py`, `statistics.py`

## 0.2.1
- Protected locations: ADA's settings and data folders and the new `protected_paths` list (shell startup files, `~/.config/autostart`,
  `~/.config/systemd`, `~/.config/claude`, `~/.config/ollama`, `~/.gitconfig`) stay readable but are refused by `edit`, `write`
  and `trash`, and are mounted read-only in writable sandbox runs. Before, a trusted home folder let ADA edit its own `permissions.json`.
- Removal detection: `truncate`, `dd of=` and `mv`/`cp`/`install` to a target outside the workspace are refused; `git checkout -- …`,
  work-tree `git restore`, `git reset --hard`, `git stash drop`/`clear` and `git switch -f` always ask and are never saved as "always";
  `sed -i`, `perl -i` and interpreter commands with a `>` redirect ask with a reason that says so.
- Git commands are judged by their subcommand only: `git log --grep push` is no longer refused as a push.
- Edits apply the plan that was approved, checked against a SHA-256 of the file taken at approval.
- `read`, `edit` and `write` open files through held parent directories with `O_NOFOLLOW`; reading a hard-linked file asks first.
- Resource caps: sandboxed commands run in a systemd user scope with `sandbox_memory_mb` (4096) and `sandbox_processes` (256),
  falling back to a per-process memory limit; new options `--sandbox-memory-mb` and `--sandbox-processes`.
- Directories use full words: the package is in `source/ada_agent/`, tests in `source/testing/`, documentation in `resources/documentation/`,
  default settings in `resources/configuration/`. ADA installs into `~/.local/share/ada/library/`; the installer moves an older `lib/` into the backup.
- Memory: `~/.config/ada/memory/` keeps rules and facts between sessions, one topic per file with a header (`name`, `description`,
  `kind`, optional `keywords`) and the index `MEMORY.md`, read into the instructions at start up to `memory_index_chars`. The new
  `memory` tool lists, reads, saves (asks, shows the diff, rewrites the index line in the same step) and forgets (asks, moves the file
  to the trash) topics. Matching topics are noted on each request, not in the instructions, so the prompt cache holds. `/memory`
  shows the index, `/memory <topic>` edits or starts a topic in `VISUAL`/`EDITOR`; `install.sh` starts an empty index once.
- Project instructions: `AGENTS.md` (`project_file`, empty turns it off) is read from the top of the workspace at start, on `/cd` and
  `/reset`, up to `project_file_chars`; links are not followed. `/config` lists every instructions source read.
- New keys and options `memory`, `memory_index_chars`, `project_file`, `project_file_chars`; `/reset` reads memory and the project file again.
- Manual page `resources/documentation/ada.1`: the installer puts it in `~/.local/share/man/man1/` for `man ada`, and uninstalling moves it to the trash; `source/testing/test_manual.py` fails when an option, slash command or the version is missing from it.
- Removal is hard-denied (`rm`, `rmdir`, `unlink`, `shred`, `find -delete`, `git rm`, `git clean`, `rsync --delete` and removals inside
  interpreter, `find -exec` and `xargs` commands); the new `trash` tool moves paths to the trash with `gio trash` and asks by default.
- `--chat` (`-c`): the same interface without tools, workspace or system prompt; chat sessions are stored under their own `chat` key,
  the help, completion and statistics leave out the folder and tool parts.
- `--think` (`-t`) sends Ollama's `think` option and streams the thinking dimmed before the answer; it is never stored.
- A blank line (on stderr) before and after every response, and after the loading message; inside a response every block
  (approval, action, answer, summary) sits under its own blank line.
- `a`lways approvals are kept in `approvals.json` in the settings folder, so later sessions stop asking; key `approvals`
  (`--approvals`): `general` (default) counts them in every directory, `directory` only in the one they were given in;
  path checks (outside the trusted directory, protected files) still run first.
- Profile options: one long option per configuration key (`--context`, `--threads`, `--keep-alive` and the rest), `--root` and
  `--ignore` for one run, checked like the files (exit code 2 when refused); `--save` (`-s`) keeps them in `config.json`.
- New keys `threads` (Ollama `num_thread`, 0 keeps the model's own) and `think`.
- `config.json` and `permissions.json` ship commented: every setting with its default, option and accepted range as a `//` comment,
  grouped under section frames; comments and trailing commas are read in every settings file, and `--save` or trusting a
  directory keeps them. `approvals.json` carries a short header that ADA keeps on every rewrite.
- `output`, `shell_timeout`, `request_timeout` and `search_timeout` refuse 0.

## 0.2.0
Rewrite as a modular package (`src/ada_agent/`, stdlib only). Key changes from the 0.1 prototype:
- New tools: project, list, glob, grep, git, verify; read gained ranges and line numbers; edit gained unique-match, atomic write,
  mode/CRLF preservation and destructive-change detection; write never overwrites; shell takes an argv array.
- Deterministic repository intelligence (qmake, CMake, Meson, Cargo, Python, Node, Go manifests) with ranked, evidence-backed entry points and a disk cache.
- Bounded output everywhere; shell output keeps head and tail and reports omissions instead of discarding results.
- Permission engine (allow/ask/deny with deterministic precedence and non-overridable hard denies); protected paths enforced in every tool and masked in the sandbox.
- Bubblewrap hardening: cleared environment, no network, no home mount, read-only workspace by default, `.git` always read-only, secrets masked, fail closed.
- Deterministic context pruning (stub old tool results, then digest old turns) that never breaks tool-call/result pairing; explicit exhaustion.
- Cumulative per-request and session statistics; complete request timing; measured vs estimated labelling; cache metrics reported unavailable.
- Workspace-aware atomic sessions, interrupted-request repair, legacy `session.json` migration.
- External `system.md`, `permissions.json`, `ignore`; project config with restricted keys; concise errors instead of tracebacks.
- Installer with backup, non-destructive config handling and migration; test suite (106 tests) and benchmark utility.

Preserved from 0.1: native `/api/chat` streaming and structured tool calls, config keys, slash commands, `command ada` invocation, approvals, tool output limits.
