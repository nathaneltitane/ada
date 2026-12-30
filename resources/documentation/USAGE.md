# ADA usage reference

A small (standard-library-only Python) terminal coding agent for a local Ollama model.
Deterministic code does discovery, search, editing, permissions, context pruning and
statistics. The model is used only for reasoning and code generation: one inference per
step, no background or auxiliary model calls.

No subscription, no account, and it runs well on low to mid tier hardware: tested with Qwen3.6 35B-A3B Coding (`qwen3.6:35b-a3b-coding`) on an Intel NUC 8 from 2018 (Core i7-8809G, Radeon RX Vega M GH with 4 GB, 32 GB of memory) with Ollama through Vulkan.

## Use

```text
command ada [-w WORKSPACE] [-m MODEL] [-a | -c] [-t [true|false]] [-r [ID]] [-p "one request"] [-v 0..3] [-i FORMAT] [-n] [-o [model|context]] [-l] [-u] [--sessions] [--configuration] [-e N] [-V] [-h] [MODEL]
          [--setting VALUE ...] [--root DIRECTORY] [--ignore PATTERN] [-s]
```

Every flag has a long form: `--workspace --model --chat --code --think --resume --prompt --verbosity --statistics --no-session --optimize --preload --unload --sessions --configuration --version --help`; `-e` is the short form of `--threads`.
`-c, --code` opens the coding agent, the default; of `--chat` and `--code` the last one given wins.
`-u, --unload` unloads every model Ollama has loaded, reports each and exits. `--sessions` lists the saved sessions of the directory (with `--chat` the chat sessions) and exits, and `--configuration` shows the settings in effect and the file locations and exits, the same as `/sessions` and `/configuration`. Only one of `--preload`, `--unload`, `--sessions`, `--configuration` and `--optimize` can be given at a time.
`-o, --optimize [model|context]` measures and offers the fastest settings. `model` (the default) times each thread count: the cores, the logical processors and half the cores; `context` times the thread counts, then the context windows 32768, 16384 and 8192 at the best thread count. Each setting runs two trials, the second round in the opposite order, and a trial runs ADA itself on a short request in an empty temporary directory with a limit of 10 minutes; a trial over the limit is left out. The header shows the trial count and the minutes to expect, and a table shows setup, reading, writing, first answer and whole answer, with the fastest marked. ADA asks before it closes other ADA sessions, downloads, model builds, the login preload service and loaded models, and puts them back or starts the preload service again when it ends. A failed trial offers to restart the trials, and Ctrl+C restores everything. Then answer `yes` to go on into a normal session with the best `--threads` (and `--context`) for this run, `always` to also keep them in `configuration.json`, or anything else to keep your settings. It never rewrites an Ollama model: the installer is the only builder of `ada`.
`-a, --chat` chats with the model in the same interface, without tools, a workspace or instructions: no trusted directory
question, no `/cd`, and a plain `cd` line goes to the model as words. Chats keep their own sessions, separate from every directory.
`-i, --statistics FORMAT` prints the request statistics on exit with `--prompt`: `json` as one JSON line, `text` as the lines of `/statistics`.
`-t, --think` lets a thinking model think before it answers, dimmed above the answer and never saved; `--think false` turns
thinking off. Thinking is off by default.
Profile options set any configuration key for one run, on top of the files: `--context --output --temperature --threads
--keep-alive --step-limit --tool-characters --preview-lines --preload-seconds --host --color --panels --approvals --mode --system --system-file --memory
--memory-index-characters --project-file --project-file-characters --repository-map-characters --prune-at
--prune-to --shell-timeout --shell-output-bytes --search-timeout --sandbox-mask-limit --sandbox-memory-size --sandbox-processes --request-timeout --sessions-keep
--web --search-url --vision-model --diagnostics-timeout --helper-steps`, plus `--root DIRECTORY`
(trusts a directory for this run) and `--ignore PATTERN`, both repeatable. Values are checked like the files; a bad one exits
with code 2. `--keep-alive` takes seconds, a duration such as `10m` or `1h30m`, or `-1` for always.
`-s, --save` keeps the model, thinking, verbosity and profile options given in your own `configuration.json`; `roots` and `ignore`
grow without duplicates, the system root is refused.
`-l, --preload` loads the model for the directory of your latest session and exits. `install` enables it at login as the
systemd user service `ada-preload.service` (Ollama keeps the model loaded with `OLLAMA_KEEP_ALIVE=-1`), so interactive preload at
start usually finishes in a few seconds. It also starts the service right after installing, so an update reads the new instructions
in the background. It waits up to 2 minutes for Ollama. Log: `journalctl --user -u ada-preload`.

Slash commands: `/help /cd [directory] /statistics /context /history /reset /save /sessions /resume [id] /model [model] /unload /configuration /memory [topic] /exit`.
`/unload` frees the model's memory in Ollama, and the next request loads it again. Page Up at the prompt opens the same pager as `/history` and keeps the line being typed.
`/stats` and `/info` run `/statistics`, `/config` runs `/configuration`, and any unique start of a command runs it (`/sess` is `/sessions`).
Tab completes slash commands at the start of the line; `/` then Tab lists them all. In bash, the installer adds Tab completion for the command itself to `${XDG_DATA_HOME:-$HOME/.local/share}/bash-completion/completions/ada`: directories after `--root`, files after `--system-file`, `model` and `context` after `-o`, `json` and `text` after `-i`, the options of `ada --help` after a dash, otherwise the installed model names; uninstalling sends it to the Trash.
Ctrl+C during a request stops it and saves the conversation so far; at the prompt it drops the typed line. Ctrl+D at an empty prompt ends the session, like `/exit`.
A blank line parts every prompt from its response, whether an answer, a command or a directory switch.
`/cd directory` (or a plain `cd directory` line) switches directory and starts a new session; it never goes to the model.
ADA preloads the model on interactive startup and after a directory change that changes the preload profile.
The login preload (`--preload`) follows the newest saved session: after a chat it loads the chat profile, so the next `ada --chat` shares it; otherwise it loads the latest session's directory. With no sessions it takes the first trusted directory, then the current directory.
`preload_seconds` is a legacy setting name. A positive value enables interactive preload and `0` disables it.
The session line shows when ADA requests preload and how long it has been waiting for Ollama. That wait can include time in the queue, model setup, and prompt evaluation. When the model is ready, the line returns to showing the path and ADA reports the elapsed time and any available Ollama timings.

If a matching login or terminal preload is already running, the session line shows `Preload pending`. The elapsed time on the `Shared preload` summary is your wait. Model setup and prompt evaluation are timings from the shared Ollama request.

For example, the session line changes in place and the Ready message appears below it.

```text
[ ADA <version> · Preload requested · workspace ready ]
[ ADA <version> · Preload in progress · 42 seconds ◷ ]
[ ADA <version> · /path/to/workspace ]
[  i  ] Ready.

        Preload · 68.7 seconds · model setup 7.8 seconds · prompt evaluation 60.2 seconds

[  >  ]
```

Typing remains hidden until the prompt appears. Ctrl+C skips the startup wait: the model keeps loading in the background, and the first request may wait for it. Interactive preload is skipped with `--resume`, `-p` and piped input.
The built-in `verify` checks only run after an edit, write or shell change in the same request.
Panels: on a terminal, an interactive session draws its own screen: the animated status line (Loading model, Coding with model or Chatting with model), a block of seven rows with the critter, the command sheet, the model, context, memory, processor, system, server and session values and the memory bar, then the session line and the conversation below. The status line refreshes four times a second and the values every 2 seconds while the model works and every 6 seconds while it idles. They come from Ollama's API (`/api/ps`, `/api/show`, `/api/version`), `/proc`, `/sys` and `journalctl --unit ollama`; a source that cannot be read leaves its value empty. The `panels` setting (`--panels false` for one run) turns them off, and `--prompt`, `--preload`, `--unload`, `--sessions`, `--configuration`, `--optimize` and piped runs never show them. The screen is cleared when the session ends, except after a refused start so the message stays readable.
`-v`: 0 quiet, 1 one-line tool trace, 2 the first lines of each result (`preview_lines`, default), 3 full tool results. From 2 on the model is told you see the results, so it answers with only what they do not show.
Approval prompt: `y`es, `n`o, `a`lways (this exact call, kept in `~/.config/ada/approvals.json` for later sessions: in every directory with
`"approvals": "general"` (the default), only in the directory it was given in with `"approvals": "directory"`, or `--approvals` for one run;
for a call that deletes or discards, writes or reaches the network, always first warns `Always keeps this for good` and asks
`Keep it for good? [y]es / [n]o`: yes keeps it, no runs the call this once without keeping it). Remove a line there to be asked again.
Every question (approvals, keep it for good, the model's questions, trusted directories) shows the answer as it is typed, even during a request, and drops keys pressed before it appeared, so a stray Enter never answers it; an empty or unknown answer asks again.
Conversation comes first in both modes: greetings, general questions and questions about ADA get a plain answer, and an answer that
ends in a question back to you ends the request, dropping any tool call beside it. Mode (`"mode"` in `configuration.json`, `--mode` for one run): `strict` (the default)
takes paths only as given (a near miss is named, not read) and maps only projects; `lenient` reads
the one match of a path off by its leading directories or a dropped dot (`/local/share` for `.local/share`) and maps any directory.
`d` shows the whole diff when the first 30 lines leave some out, then asks again. `e` (file changes, with `VISUAL` or `EDITOR` set)
opens the proposed file in the editor through a draft in the cache directory: saving it unchanged is a yes, a changed draft is written
instead of the proposal and the model is told to read the file again; an editor that fails asks again. Neither is kept as always.
`/model` lists the installed models from Ollama's `/api/tags` and refuses one that is not installed (a missing tag means `latest`);
`--model` is checked the same way at start. When Ollama does not answer, `/model` sets it with a warning and `--model` is not checked.
With color on, answers are styled as they stream: headings, bold, inline code, bullets, quotes, and code blocks with keywords,
strings, numbers and comments highlighted; code lines are not wrapped. Model reasoning and color off stay plain text.
`--color always` indents, wraps and styles answers like a terminal even when the output is piped, for `less -R`; with `auto` or `never`
piped answers stay plain markdown for scripts.

## Tools (16 offered by default, about 2,025 tokens estimated; 21 with every optional tool, about 2,310)

| Tool        | Purpose                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                                | Default policy                                   |
| ----------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- | ------------------------------------------------ |
| project     | languages, build manifests, ranked entry points with evidence, verify names (cached)                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | allow                                            |
| plan        | the model's task list for work of three or more steps: pending, active, done; the latest list is kept whole when the context is trimmed                                                                                                                                                                                                                                                                                                                                                                                                                                | allow                                            |
| ask         | a question to you at the prompt, with numbered suggested answers; in a run with no one to answer the model is told to choose and say what it assumed; a question asking leave for network or write is not asked, the model makes the call and its approval asks                                                                                                                                                                                                                                                                                                        | allow                                            |
| task        | a helper with its own context and read-only tools (`project`, `list`, `glob`, `grep`, `read`, `git`, `diagnostics`) runs up to `helper_steps` steps and returns a short report; it cannot start helpers or ask anything                                                                                                                                                                                                                                                                                                                                                | allow                                            |
| list / glob | bounded discovery; Git-aware, ignore rules, `all=true` to include ignored directories; list counts protected entries unnamed                                                                                                                                                                                                                                                                                                                                                                                                                                            | allow                                            |
| grep        | regular expression search; `context`, `before`, `after` lines (`path-N-` beside `path:N:` matches, `--` between groups), `mode` `files` or `count`, `type` such as `py,c,js` beside `include` globs, scripts without an extension going by their first line's interpreter; a pattern with regex characters that finds nothing, or is no valid regex, is searched again as plain text; at most 10 matches per file, said when more exist; `rg` on the path picks the files first when installed; a search for a plain name in code ends with the matching `symbol` call | allow                                            |
| symbol      | code index: `definition` of a name or `owner.name` (similar names when none), `references` with the definition marked and each use's enclosing function or class, `outline` of a file, `map` of the most used files (`path` narrows to a directory); Python with `ast`, about 15 other languages by patterns; refreshed by modification time on every call                                                                                                                                                                                                                | allow                                            |
| read        | numbered line ranges, explicit truncation with "more available, continue with start=N", binary rejected; a file with more than one hard link asks first                                                                                                                                                                                                                                                                                                                                                                                                                | allow                                            |
| edit        | file read first; one exact, unique match (a leading tabs/spaces difference is applied in the file's own indentation), `replace_all`, or several `edits` all or none; atomic; keeps mode and CRLF; applies exactly the diff that was approved, refused if the file changed meanwhile                                                                                                                                                                                                                                                                                    | allow (ask if destructive)                       |
| write       | creates new files; replaces a file read first only after approval of its diff, refused if the file changed meanwhile                                                                                                                                                                                                                                                                                                                                                                                                                                                   | allow (replacing asks)                           |
| trash       | moves files or directories to the trash with `gio trash` (recoverable); the workspace itself, protected and outside paths refused                                                                                                                                                                                                                                                                                                                                                                                                                                          | ask                                              |
| git         | status, diff (`ref` against a commit or range), log (`patch` with changes, `path` narrows), show, blame (`start`, `lines`), branch, commit with named paths; hooks, pagers and external diff disabled                                                                                                                                                                                                                                                                                                                                                                  | allow / commit asks / push denied                |
| shell       | `argv`, or `command` as one bash line with pipes and `&&`, in Bubblewrap without network unless `network` (asks unless kept as always, which asks a second time); workspace read-only unless `write`; `directory` and `environment` are kept for later calls; standard error comes in its own section; `background` returns a job number                                                                                                                                                                                                                               | ask (command lines always ask)                   |
| job         | new output of a background command, its exit code, or stops it; no number lists them                                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | allow                                            |
| verify      | named validations; `py_syntax` and `git_diff` built in; a check with `"network": true` reaches the internet; PASS only on exit code 0                                                                                                                                                                                                                                                                                                                                                                                                                                  | built-ins allow, others ask, network always asks |
| memory      | list, read, save or forget a memory topic; a save shows its diff, forget moves the file to the trash                                                                                                                                                                                                                                                                                                                                                                                                                                                                   | list / read allow, save / forget ask             |
| diagnostics | errors and warnings from a language server for one file, run in the read-only sandbox; offered when one is installed or set in `language_servers`                                                                                                                                                                                                                                                                                                                                                                                                                      | allow                                            |
| image       | a vision model (`vision_model`) describes a png, jpeg, gif, webp or bmp file; loaded only while it answers                                                                                                                                                                                                                                                                                                                                                                                                                                                             | allow                                            |
| fetch       | a public web page as text, 20,000 characters per call, offered with `"web": true`                                                                                                                                                                                                                                                                                                                                                                                                                                                                                      | always asks                                      |
| search      | titles, links and snippets from `search_url` (DuckDuckGo's HTML page by default), offered with `"web": true`                                                                                                                                                                                                                                                                                                                                                                                                                                                           | always asks                                      |

Paths are relative to the workspace; `~` names your home directory, as in a shell. A path outside the workspace is refused with the
workspace named, such as `path escapes workspace /home/user: /home`, and the tool line shows the full directory for the workspace itself. When
the workspace is your home directory, the workspace line tells the model so. The mounted drives follow it, each mount point with its label, so a drive
you name, such as "my internal drive", is found by its label.

Background commands run in their own sandbox, each with its own namespace (no network unless `network`), so a server started in the background cannot be
reached by a later command: start a server and its tests in one `command`, such as `python3 -m http.server 8000 & sleep 1; python3 test_client.py`. At most 4 jobs run at once, each stops after its `timeout` (default 1800 seconds, at most 3600),
and all of them stop when ADA exits.

Language servers found by themselves when installed: `pyright-langserver`, `basedpyright-langserver`, `pylsp` (Python), `clangd` (C, C++),
`rust-analyzer`, `gopls`, `typescript-language-server` (TypeScript, JavaScript) and `bash-language-server`. Others go in `language_servers`,
such as `{".py,.pyi": ["pylsp"]}`.

A helper starts its own context, so the main instructions are read again by the model after it reports: worth it for a search that would
otherwise fill the context with many results, not for one `grep`.

## Memory and project instructions

The instructions the model gets are built in a fixed order, so the prompt cache holds across requests: the rules
(`system.md` or the built-in text), the memory index, the project instructions file, then the workspace line.

Memory lives in `~/.config/ada/memory/`. `MEMORY.md` is the index, one line per topic (`- [name](name.md): description`),
read at the start of every session up to `memory_index_characters` (default 2000, `0` reads it whole). Each topic is its own file
with a short header (`name`, `description`, `kind`: user, feedback, project or reference, optional `keywords`) and the rule
below it. The `memory` tool reads topics on demand and saves a topic together with its index line, so they never drift apart;
lines you wrote by hand stay where they are. Before each request ADA compares its words with every topic's name, description and
keywords, and adds a short "Memory topics that may apply" note to the request when some match, so a rule is found even when its
index line does not mention it. The note goes on the request, never into the instructions.
`/memory` shows the index; `/memory <topic>` opens a topic in `VISUAL` or `EDITOR`, a new name starts from a template that is
kept only once changed. Changes made outside a request count from the next session or `/reset`. `"memory": false` leaves out the
index, the note and the tool.

The project instructions file (`project_file`, default `AGENTS.md`, empty turns it off) is read from the top of the workspace with
the first tool call that works in it, once per conversation (again after `/cd` and `/reset`), up to `project_file_characters` (default 4000, `0` reads it whole). A linked file is not followed.
A directory without it is read for `CLAUDE.md` instead. Subdirectories can hold their own: the first time the model reads, edits, lists or
searches under one, its file is added to the conversation ("Instructions read: …"), outermost directory first, once per conversation.
The repository map (the most used files with their top-level symbols, from the `symbol` index) comes with the project file
("Project context read: …"), up to
`repository_map_characters` (default 2000, `0` turns it off). It is built for projects (a `.git` directory or a build manifest such as
`Makefile`, `pyproject.toml` or `package.json`) in strict mode, and for any directory, the home directory too, in lenient mode. A mapping that
takes a second or more is shown as it happens (`Mapping /home/user · 12000 files · 3.2 seconds`) and its line stays once done.
Conversation that calls no workspace tool reads neither, and indexes nothing. `/configuration` lists every instructions source read at start.

## Configuration

Files (`~/.config/ada/`): `configuration.json`, `system.md`, `permissions.json`, `ignore`, `memory/`.
`configuration.json` and `permissions.json` list every setting with its built-in default as a `//` comment, with what it does,
its option and the values it accepts; remove the `//` to change one. Comments and trailing commas are accepted in both
files, in `approvals.json` and in the project `.ada/` files. `--save` and trusting a directory rewrite only the changed
values and keep every comment; a value with no line yet goes under its commented default. Counts and time limits
`output`, `shell_timeout`, `request_timeout` and `search_timeout` must be at least 1.
Precedence, lowest to highest: built-in defaults, `configuration.json`, `<workspace>/.ada/configuration.json`
(only model, context, output, step_limit, tool_characters, temperature, system, verify, ignore), command line options.
Project configuration can never change `roots`, `protected_paths`, `sandbox_paths` or sandbox limits, and project `permissions.json` can only add
`ask`/`deny` rules.

Protected paths: `protected_paths` lists files and directories no tool may change (shell startup files, `~/.config/autostart`,
`~/.config/systemd`, `~/.config/claude`, `~/.config/ollama`, `~/.gitconfig` by default); ADA's own settings and data directories are
always added. They stay readable, but `edit`, `write` and `trash` refuse them, and writable shell and verify commands see them read only.
Links count under both names. This keeps a trusted home directory from reaching ADA's own `permissions.json` and `approvals.json`.

Resource caps: every sandboxed command runs in a systemd user scope with `sandbox_memory_size` (default 4096 megabytes) and `sandbox_processes`
(default 256); `0` turns a cap off. Without a systemd user session each process gets its own memory limit instead and there is no process cap.

Sandbox paths: commands see an empty home directory, except the directories in `sandbox_paths` (default `~/.local/bin`, `~/.local/lib`,
`~/.cargo`, `~/.rustup`, `~/.nvm`, `~/go`), mounted read only at the same place when they exist. Their `bin` directories come first in
`PATH`, and for nvm the newest installed Node is added. Protected names directly inside them (such as `.cargo/credentials.toml`) are hidden.
Your home directory, a directory above it, ADA's own directories and private directories such as `~/.ssh` are refused. Language servers are found
in the same `PATH`. Commands also get an `/etc/passwd` and `/etc/group` holding only your user and `nobody`, so Git, ssh and build
tools find your name without warnings.

Network: a shell call with `network` true, or a verify check with `"network": true`, shares the machine's network and reads its
name lookup and certificate files. It asks even over an allow rule in `permissions.json`, unless you answered always and confirmed it, and is refused in runs
that cannot ask. `"network": "deny"` in `permissions.json` turns it off. The command can reach the internet and services on this
machine, Ollama included. Refused programs such as `curl`, `wget` and `ssh` stay refused.

Trusted directories: `roots` lists the directories ADA may work in. Starting ADA in a directory outside them asks
`Add directory? [y]es for this session / [n]o / [a]lways`; yes trusts it until ADA exits, always adds it to `roots` in your own
`configuration.json` and never asks again for it or anything inside it, no exits with an error. One-shot (`-p`) and piped runs never ask, and `/`
is always refused.
System prompt precedence: `system_file` > non-empty `system` string in configuration.json > `system.md` > built-in.
Keys: `model context output roots step_limit tool_characters system threads think host temperature keep_alive preview_lines verbosity color panels approvals mode system_file memory memory_index_characters project_file project_file_characters repository_map_characters shell_timeout shell_output_bytes search_timeout sandbox_mask_limit sandbox_memory_size sandbox_processes sandbox_paths protected_paths prune_at prune_to request_timeout sessions_keep verify ignore`.
`context` 0 (the default) reads `num_ctx` from the model file through Ollama's `/api/show` at start and on `/model`, and uses 16384
when the model sets none or Ollama does not answer. `output` (default 4096) is cut to half of the context.
`temperature` is sent on every request, so it wins over the model file's own `temperature`; `top_p`, `top_k` and the other sampling
settings still come from the model file, so plain `ollama run` can answer differently.
`threads` sends Ollama's `num_thread` when above 0 and is refused above the logical processors of the computer (0 keeps the model's own; a different count makes Ollama reload the model). One thread per physical core is usually fastest. When part of the model is on the graphics card, the processor also feeds the card, so threads beyond the core count share cores and wait on each other. On the 4-core test computer, 8 threads made the first answer after login take 122 seconds instead of 73, and writing fell from 6.4 to 0.2 tokens per second; 2 threads wrote at 5.0, leaving cores idle (TESTING.md, December 4, 2026). The Terminal wrapper's `ada -o` measures this on your own computer.
ADA sends no graphics card layer count (`num_gpu`): Ollama sizes the layers on the card to leave room for the context and its working buffers. On the 4 GB test card it put 34 of 49 layers there with 1.1 GB free; forcing 15 or 20 layers left under 160 MB free and halved reading speed.
`think` is `true`, `false` (the default) or `null` (the model decides).

`permissions.json`: `defaults` per category, plus `rules` of `{"action": "allow|ask|deny", "tool": "shell", "argv": ["git","status"]}`
(argv prefix, exact tokens) or `"path": "glob"` for edit/write/read. Precedence: hard denies (code) > matching deny > ask > allow > defaults.
Example allowing the test runner without prompts:

```json
{"action": "allow", "tool": "verify", "argv": ["python3", "-B", "-m", "unittest", "-q"]}
```

`verify` commands (`configuration.json`): `"verify": {"unit": {"argv": ["python3","-B","-m","unittest","-q"], "write": false}}`.

## Statistics

`/statistics` shows per-request and cumulative figures: passes, tool calls, prompt tokens sent (sum over passes), cached tokens
(estimated: Ollama reuses the unchanged start of the previous prompt, so each pass counts the smaller of the two prompt lengths unless
pruning happened in between), prompt tokens actually processed, latest context (measured when Ollama reports it, else labelled estimated),
generated tokens, load / prompt-eval / generation / tool / approval-wait / model-wait / total time, reading and generation rates, prompt
bytes per token, truncated results, pruning events. The session block is left out while it matches the last request. Waiting for the
model is the time outside inference, tools and approvals, mostly a request queued behind another one (Ollama runs one at a time).

After each request two summary lines say how it ended, together, indented without a marker and faded when color is on. The first gives
the reason, the second the exit code in brackets after the status, then the same figures in short, dot separated:
`Done: the request finished.` then
`Done [0] · 47.2 seconds · 2 passes · 3 tools (shell, read, project) · 10 tokens out · inference 1.3 seconds · waiting for the model 45.9 seconds · 3.1 bytes per token`.
The status is one of `Done [0]`, `Done, not checked [0]` (files changed and no check ran after the last change), `Stopped, step limit [1]`,
`Stopped, context full [1]`, `Stopped, length limit [1]`, `Stopped, needs approval [1]` (unattended runs), `Interrupted [130]` (Ctrl+C)
and `Failed [1]` (a model or program error); the last two give only the time. The code is the one a one-request run exits with.
At verbosity 0 a finished request prints neither line; stops and failures still print both, without the figures.
The tool count names each tool called once, in calling order. The wait shows from 1 second on.

Each tool call shows as `[  ▷  ] Tool · shell · pwd`: the label in tan, the tool name in bold, then its argument (a command, path or
pattern). At verbosity 2, the default, the first lines of the result follow, indented and faded, with a blank line above and below it; approvals, diffs, options
and answer prompts each sit apart by a blank line the same way. Shell output keeps the workspace path whole and shortens only the paths
inside it, so `pwd` names the real directory.

## Sessions

`~/.local/share/ada/sessions/<id>.json` (0600, atomic writes), one per workspace run, validated against the workspace on resume.
Interrupted tool exchanges are repaired on load. Persisted: user/assistant/tool messages including tool outputs (so source snippets
the agent read are on disk), statistics. Not persisted: system prompt, model reasoning. Nothing from other sessions is injected.
Each file stays bounded by the context, since pruning trims the saved messages too. `sessions_keep` (default 100, `0` keeps all) caps
the count: saving a new session past it sends the oldest to the Trash through gio, never the current one, and keeps them all without gio.
`sessions/index.json` holds one summary per session, so `/sessions` and `--resume latest` read only files that changed since.

## Tests and benchmarks

```bash
python3 -W ignore -m unittest discover -s source/testing          # 551 tests; Bubblewrap required
python3 benchmarks/benchmark offline                      # deterministic tools, no model
tools/ada-release --test                                  # both, recorded for the pre-push release gate
python3 benchmarks/benchmark live --repository /path/to/repository --cold   # A-H against your Ollama
```

`live` uses only temporary fixtures except benchmark D, which is read-only and checks the repository is unchanged afterwards.

| ID | Title            | What it checks                                                                                      |
| -- | ---------------- | --------------------------------------------------------------------------------------------------- |
| A  | First request    | "Reply exactly OK." answered, loading the model with `--cold`                                       |
| B  | Simple reply     | The same request with the model loaded                                                              |
| C  | Git status       | `git status --short` run in the shell through an allow rule and reported                            |
| D  | Find entry point | The main entry point of `--repository` named, the repository left unchanged                         |
| E  | Fix a bug        | A one-line defect fixed, the `unit` check run through verify, the tests passing on their own        |
| F  | 8 reads          | Eight requests in one resumed session, each reading a file and giving the value in it               |
| G  | Code navigation  | Three questions on callers, methods and definitions in a copy of ADA's source                       |
| H  | Listing summary  | A directory summary that names every entry and a link's target, invents none, says protected are hidden |
Results are written to `benchmarks/results/`. See `resources/documentation/RESULTS.md` for what was and was not run.

More: `README.md`, `NOTICE.md`, `ARCHITECTURE.md`, `SECURITY.md`, `RESEARCH.md`, `RESULTS.md`, `DIRECTORIES.md`, `SETTINGS.md` (all in `resources/documentation/`).

## Install details

```text
curl -s -L get.ada-cli.run > ada-install && bash ada-install    # first install
ada-install                                                      # upgrade to the latest release
ada-install --server --model                                     # also install the server, download the model and build ada
ada-install --model --vision                                     # build ada-vision instead, keeping the model's vision part
ada-install --model-upgrade                                      # also upgrade the model when a newer one is published
ada-install --dry-run                                            # show every step first
ada-install --uninstall                                          # program and installer to the Trash, settings and sessions kept
ada-install --uninstall --purge                                  # settings, sessions, logs and backups to the Trash too
```

`ada-install` downloads the latest release into a temporary directory, runs its `install` with the same
options, then removes the temporary directory. After a successful install it moves itself to
`~/.local/bin/ada-install` (copied instead when run from a clone), replaced by a newer copy from
get.ada-cli.run when one exists, so `ada-install` works from any directory. From a [release](https://github.com/nathaneltitane/ada/releases)
directory or a clone, run `bash install` with the same options instead:

```text
tar -xzf ada-*.tar.gz && bash ada-*/install                                        # release
git clone https://github.com/nathaneltitane/ada.git && bash ada/install            # clone
```

Uninstalling never deletes: everything goes through `gio trash` and can be restored from the Trash.
A missing `gio` is installed first.

The installer runs as your user. It asks for root only to install missing requirements
(Git, curl, Python, Bubblewrap) through the system package manager, then asks you to run it again
as your user. `--server [name]` installs the model server, `ollama` by default and the only one for
now: it runs the official Ollama installer from https://ollama.com/install.sh, which asks for root
itself. `--model [name]` downloads a model when Ollama does not have it yet, `qwen3.6:35b-a3b-coding`
by default, then builds the `ada` model from it, which is ADA's default `"model"`. The build keeps the
model's own template and settings, adds a 1024 token batch and leaves out the vision part: Ollama
reserves card memory for it, which leaves little room for the model's layers, and ADA sends images
only to `vision_model`. `--vision` keeps that part and builds `ada-vision` instead; the installer then
names the `"model"` setting to change in `configuration.json`. A model without a vision part builds
`ada` either way. The build's settings file is `~/.local/share/ada/modelfile-ada` (`modelfile-ada-vision`
with `--vision`). Without `--model`, an existing `ada` is kept, and a downloaded model with no `ada`
yet is built. Without Ollama the installer stops and names `--server ollama`; without the model it
warns and names `--model`. `--model` never updates a model Ollama already has; `--model-upgrade [name]`
does: it pulls the model again and when the weights changed it unloads and rebuilds every build made
from it (`ada` and `ada-vision` when present) before preload loads the new one. Unchanged weights keep
the existing builds. The old copy leaves memory before the rebuild, so a locked model and the new one
never need memory at the same time.

Every file and directory the installer creates, and the option that removes it: [DIRECTORIES.md](DIRECTORIES.md).
Existing configuration is never overwritten (a changed default is saved beside yours as `<name>.default`), the previous
library moves into the backup so removed modules never linger, and your Bash `ada` function, your models and Ollama stay in place.

Requirements: Git, curl, Python 3.10+ (Debian 12 ships 3.11), Bubblewrap and Ollama.
