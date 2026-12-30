# ADA test results

Live benchmarks A to H, by title: A first request, B simple reply, C git status, D find entry point, E fix a bug, F 8 reads, G code navigation, H listing summary. What each checks: `resources/documentation/USAGE.md`, Tests and benchmarks.

## December 11, 2026

### Memory lock after 19 hours of uptime, drives and listing summaries

`benchmarks/benchmark live --model ada --repository /media/internal/Git/studworx`, `ada` model, thinking off, model loaded, rclone and the file indexer running. Times in seconds.

| Benchmark            | 08:55, up 19 hours, before the fixes | 10:13, fixes | 10:25, link targets |
| -------------------- | -----------------------------------: | -----------: | ------------------: |
| A, first request     |                                 12.8 |         13.1 |                12.9 |
| B, simple reply      |                                  0.5 |          0.5 |                 0.5 |
| C, git status        |                                 19.1 |         20.3 |                28.3 |
| D, find entry point  |                                 38.0 |         39.4 |                39.0 |
| E, fix a bug         |                                 45.3 |         46.0 |                43.7 |
| F, 8 reads           |                                251.3 |        253.5 |               252.2 |
| G, code navigation   |                                119.4 |        116.4 |               112.5 |
| H, listing summary   |                                      |         23.3 |                21.6 |
| Total A to G         |                                  486 |          489 |                 489 |
| Writing, tk/s        |                                 16.0 |         15.9 |                16.5 |

- Every answer right in all three runs. C at 10:25 first asked for `cd … && git status --short`, which the allow rule does not cover, then ran the allowed command.
- The memory lock holds: 20.8 GB locked after 19 hours, the runner read 1,603 pages from disk over the whole first run (18,506 in a single reply before the lock), and Ollama's service stalled on memory for 0.26 seconds since boot. Against 441 seconds on December 10 the difference is the card: 40 of 42 layers fit this morning, about 100 MB of card memory held by the display server since the day before.
- The memory stall of the system (59% of uptime) was the file indexer alone: a 14 GB index under a 1000 MB service limit, 37.7 GB read in 19 hours. The model directory and the music directory are now excluded from it.
- H at 10:13 was right but called the link's target "link", the text every link line ended with; the listing now shows the target and H checks it.
- The lockup after hours of use: llama.cpp's prompt cache keeps whole saved prompts in system memory, up to 8192 MiB by default, about 2 GB each at a 32k context. After three live runs it held 3 prompts, 6,136 MiB, the runner's own memory had grown from 0.46 to 6.86 GB beside the 20.8 GB locked weights, and 188 MB was left for everything else (no swap). `utility-llm-gpu -l` now limits it to 2560 MiB, one saved prompt (terminal 92d1709). A fourth run at 10:47: 488 seconds for A to G, every answer right, the cache at 1 prompt (2,204 MiB), the runner at 2.67 GB and 4.3 GB left free.
- Drives, from the home directory, the installed copy: "what's in my internal drive" and "what's in my external drive" listed /media/internal and /media/external (3 of 3 and 1 of 1 from the working tree, where "my usb drive" also chose /media/external), then said the path is outside the workspace and named /cd. The first wording, `Drives: / (os-a), …`, was ignored: the model listed /home/nathanel/internal.

## December 10, 2026

### Model pages out of memory, then a fresh boot

Commit 2bdc540 from a clean copy, `ada` model, thinking off, model loaded, no stray processes, `benchmarks/benchmark live --model ada --repository /media/internal/Git/studworx`. Times in seconds.

| Benchmark            | Morning (December 9 table) | 13:16, runner up 15 hours | 13:47, after reboot | 14:29, memory lock |
| -------------------- | -------------------------: | ------------------------: | ------------------: | -----------------: |
| A, first request     |                       12.7 |                      48.4 |                12.1 |               12.3 |
| B, simple reply      |                        0.5 |                       1.1 |                 0.4 |                0.4 |
| C, git status        |                       17.9 |                      66.2 |                17.0 |               16.8 |
| D, find entry point  |                       38.6 |                     147.8 |                37.8 |               37.3 |
| E, fix a bug         |                       42.0 |                     134.5 |                40.9 |               37.9 |
| F, 8 reads           |                      253.3 |                   1,383.8 |               237.3 |              236.7 |
| G, code navigation   |                      105.0 |                     462.1 |               109.3 |              100.1 |
| Total                |                        470 |                     2,244 |                 455 |                441 |
| Writing, tk/s        |                       16.7 |                   about 5 |                19.9 |               19.5 |
| Reading, tk/s        |                        261 |                  32 to 63 |                 269 |                273 |
| Pages read from disk |                            |     18,506 in one reply ¹ |        1,284 in all |       1,929 in all |

- ¹ A 120-token reply right after the run, at 4.2 tokens per second.
- Every answer right in both runs: D found `source/application/sw_main.cpp` with StudWorx unchanged, E made the one-line fix and the independent tests passed, F 8 of 8 with a valid history, G 3 of 3.
- Same runner and placement at 13:16 as in the morning, so the card was not the cause. llama.cpp maps the 20.7 GB weights from disk and the experts are read from the page cache; `rclone bisync --compare checksum` and the file indexer had pushed those pages out (15.7 million page reads from disk over the runner's life). After the reboot the whole model was in memory (20.9 GB) and rclone and the indexer ran during the test without slowing it. TASKS item 104 holds the fix, still to decide: lock the weights in memory.
- The 14:29 run had the weights locked in memory (`LLAMA_ARG_LOAD_MODE=mmap+mlock` from `utility-llm-gpu`, terminal 40029ea, 20,293 MiB locked before and after), the clean install of the working tree with `ada` built by ADA's installer only (llama.cpp's default 4 threads, 42 of 42 layers on the card), and rclone syncing Lego at about 50% of a core at the start. Every answer right. The lock keeps the post-reboot speed for as long as the model stays loaded; whether it holds after hours of uptime is the next check.
- The 13:47 run had no desktop shell (plasmashell masked by `utility-desktop-manager`, terminal 49a3182) and no login splash.

## December 9, 2026

### Evening: card margin, copy threshold, cache points and card power

Commit 1fe6750 from a clean copy, `ada` model (text only, 4 threads, draft heads 2, `num_batch 1024`), thinking off, model loaded, `benchmarks/benchmark live --repository /media/internal/Git/studworx`. Against the text-only run 2 of the morning (below). Times in seconds.

| Benchmark           | Morning, text only |  Evening | Stray shell ended |
| ------------------- | -----------------: | -------: | ----------------: |
| A, first request    |               15.6 |     13.7 |              12.7 |
| B, simple reply     |                1.1 |      0.8 |               0.5 |
| C, git status       |               52.8 |     21.6 |              17.9 |
| D, find entry point |               43.6 |     41.0 |              38.6 |
| E, fix a bug        |               87.0 |     56.9 |              42.0 |
| F, 8 reads          |              372.4 |    282.8 |             253.3 |
| G, code navigation  |              146.0 |    121.3 |             105.0 |
| Total               |                718 |      538 |               470 |
| Writing, tk/s       |                7.4 |     11.4 |              16.7 |
| Reading, tk/s       |                192 |      243 |               261 |
| Layers on the card  |           27 of 42 | 42 of 42 |          42 of 42 |

- Stray shell ended: the evening runs shared a core with a leftover shell from a closed Konsole that had spun at 100% for 9 days; with it ended (December 10, 07:10), llama.cpp's 4 threads each have a core and writing rose by half.
- Every answer right (D found `source/application/sw_main.cpp`, F 8 of 8 with each file read, G 3 of 3), session history valid, StudWorx unchanged.
- A first evening run answered F steps 3 to 8 right without reading the file, from the pattern of the earlier answers, although each prompt says to read it (TASKS item 102); the rerun above read every file.
- Settings changed since the morning: llama.cpp keeps 512 MiB of the card free instead of 1,024 (`LLAMA_ARG_FIT_TARGET`), so 42 layers fit with the desktop running; weights are copied to the card only for reads of 500 tokens or more (`GGML_OP_OFFLOAD_MIN_BATCH`); preload leaves a cache point where the instructions end, so a request in another directory rereads about 50 tokens instead of 1,000; the Radeon stays powered (`power/control` on), as a runtime suspend after 5 seconds idle moved the model into system memory, where reads ran at 7.8 tokens per second until a reload.

### Draft heads and threads

llama.cpp started directly with the Ollama runner's settings, one load at a time. Writing in tokens per second, three runs each after a warm-up.

| Task                | Draft 2 (set) | Draft 3 |
| ------------------- | ------------: | ------: |
| Python function     |          10.1 |    10.3 |
| Bash script         |          10.2 |    10.5 |
| Rewrite a function  |           9.4 |     9.2 |
| Tool call JSON      |          10.3 |    10.4 |

| Writing code, tk/s | Draft 0 | Draft 1 | Draft 2 | Draft 3 |
| ------------------ | ------: | ------: | ------: | ------: |
| 4 threads          |     8.2 |     8.2 |     9.5 |    10.7 |

| Threads (draft 2) | Writing code | Writing prose | Cached + 120 new |
| ----------------- | -----------: | ------------: | ---------------: |
| 3                 |          8.7 |           6.8 |           4.4 s  |
| 4 (set)           |          9.5 |           7.6 |           4.0 s  |
| 8                 |          0.7 |           0.5 |          11.9 s  |

- Draft 3 is within noise of draft 2 over repeated runs; draft 2 (the model's own value) stays.
- 8 threads share the 4 cores and stall each other; `utility-llm-gpu` built `ada` with 8 and now builds it with 4.

### Default model: Qwen3.6 35B-A3B Coding against qwen3-coder 30B

ADA working tree with TASKS items 92 to 94 fixed, 4 threads, 32,768 tokens, thinking off, `benchmarks/benchmark live --model <model> --repository /media/internal/Git/ada`, twice per model. Run 1 starts with the model unloaded, so only its A loads the model; B to G of run 1 and all of run 2 find it loaded. Times in seconds.

| Benchmark             | Qwen3.6, guessing on, run 1 | run 2 | Qwen3.6, guessing off, run 1 |  run 2 | qwen3-coder 30B, run 1 | run 2 |
| --------------------- | --------------------------: | ----: | ---------------------------: | -----: | ---------------------: | ----: |
| A, first request      |                   56.8 cold |  15.7 |                    50.1 cold |   14.6 |              81.7 cold |   7.8 |
| B, simple reply       |                         1.1 |   1.0 |                          0.9 |    0.7 |                    0.5 |   0.7 |
| C, git status         |                        57.0 |  29.8 |                         62.0 | 36.4 ¹ |                   14.4 |  17.2 |
| D, find entry point   |                        45.6 |  44.8 |                         44.9 |   44.9 |                   44.8 |  46.5 |
| E, fix a bug          |                       100.9 |  98.1 |                        116.8 |  111.6 |                   90.1 | 102.5 |
| F, 8 reads, 1 session |                       410.6 | 409.1 |                        435.8 |  436.7 |                  494.2 | 495.0 |
| G, code navigation    |                       165.7 | 160.1 |                        179.8 |  187.3 |                  177.7 | 192.4 |
| Total                 |                         838 |   758 |                          890 |    832 |                    903 |   862 |
| Writing, tk/s         |                         5.8 |   6.1 |                          4.2 |    4.1 |                    4.4 |   4.3 |
| Reading, tk/s         |                         176 |   192 |                          190 |    204 |                    168 |   185 |

- Every run answered D, E, F (8 of 8, each file read) and G (3 of 3) right, with a valid session history.
- ¹ One C was refused: the model asked for the command with write access, which always asks. Four repeats of C on the `ada` model ran `git status --short` as argv through the allow rule.
- "Guessing" is the draft heads the qwen3.6 tags carry (`draft_num_predict 2`); turned off (`draft_num_predict 0`), writing drops from about 6 to about 4.2 tokens per second. The `ada` model keeps them on, with `num_batch 1024`.

### Graphics card placement without the vision projector

The qwen3.6 tags carry a vision projector (900 MB), and llama.cpp reserves its worst case (1,134 MiB) on the card before placing layers. With it, automatic placement put 1 of 42 layers on the 4 GB card (the output layer, 398 MiB) and left 2,344 MiB free; the expert weights already stay in system memory. A copy without the projector (same weights, settings and draft heads; ADA sends images only to `vision_model`) gets 27 of 42 layers, 3,222 of 4,096 MiB in use, no stall. Same command as above, cold then warm:

| Benchmark           | Text only, run 1 | run 2 |
| ------------------- | ---------------: | ----: |
| A, first request    |        50.6 cold |  15.6 |
| B, simple reply     |              1.2 |   1.1 |
| C, git status       |           42.3 ¹ |  52.8 |
| D, find entry point |             44.7 |  43.6 |
| E, fix a bug        |             81.9 |  87.0 |
| F, 8 reads          |            387.2 | 372.4 |
| G, code navigation  |            147.1 | 146.0 |
| Total               |              755 |   718 |
| Writing, tk/s       |              7.4 |   7.4 |
| Reading, tk/s       |              183 |   192 |

Writing went from about 6 to 7.4 tokens per second and the totals from 838 and 758 to 755 and 718 seconds; D to G all right. The `ada` model is now the text-only build. ¹ Refused; see TASKS item 95.

### December 8 trials, thinking on

Same machine and settings, on the code before items 92 to 94. Qwen3.6 with thinking on wrote 3,667 to 4,470 tokens per run against 992 to 1,361 for qwen3-coder 30B and Qwen3.6 with thinking off, and took 723 to 728 seconds without F against 448 to 456 for qwen3-coder; `num_batch 1024` read about 20 percent faster than the default. Ollama ignores `use_mlock`. Automatic placement puts about 5 percent of Qwen3.6 on the 4 GB card, against 69 percent for qwen3-coder 30B. Thinking is off by default since.

### Suite

388 tests passed (1 new: a plain command string matches an argv rule), offline benchmark complete. Equivalence: tools identical (240 results); agent and terminal differ only by the default model name and `think: false` in every request.

## December 8, 2026

### Refactor checks, step by step

A refactor must keep every behaviour. Run these after each moved piece, cheapest first, and go on only when a step passes:

1. **Syntax and names.** `python3 -m pyflakes source/ada_agent/<changed files>`: no unused or undefined names.
2. **Schemas.** The tool definitions sent to the model stay the same byte for byte, so the prompt cache holds: `python3 -B -c "import sys, json; sys.path.insert(0, 'source'); from ada_agent import tools; print(json.dumps(tools.TOOLS))"` before and after, compared with `cmp`.
3. **Equivalence.** `python3 -B benchmarks/equivalence` runs fixed inputs on the last commit and on the working tree, each in its own interpreter, and compares the results; `--suite tools|agent|terminal|all` picks what runs (all by default). `tools` runs every tool through 113 fixed calls (preflight then run, plus the user's edited proposals and turned-off tools), 240 results. `agent` runs 28 requests against a scripted model server (answers, approvals yes, no, edited and always, refusals, retries, stops, helper tasks, questions, workspace context, trimming, server errors) and records every interface call, model request and session, 231 results. `terminal` runs the `ada` launcher 22 times (one-shot prompts at each verbosity, errors, sessions, preload, and interactive sessions in a pseudo-terminal typing every slash command), 110 results. Clock, port, session ids, hashes and decimals are masked. It prints `identical: <suite>, <count> results match HEAD` or the lines that differ. `--base <commit>` compares with another commit.
4. **Targeted tests.** The test files of the moved code, for tools `python3 -B -W ignore -m unittest discover -s source/testing -p "test_tool*.py"`, then `test_symbols.py`, `test_features.py`, `test_interface.py`; for the agent `test_agent.py`, `test_development_task.py`, `test_memory.py`, `test_context_session.py`; for the command line `test_command_line.py`, `test_interface.py`, `test_manual.py`, `test_sandbox.py`, `test_output.py`.
5. **Full suite and benchmark.** `tools/ada-release --test`, as in continuous integration: `python3 -B -W ignore -m unittest discover -s source/testing` and `python3 -B benchmarks/benchmark offline --files 2000`, recorded against the tree for the pre-push gate.
6. **Installed copy.** Clean install with the user's settings restored, then `benchmarks/equivalence --source /home/<user>/.local/share/ada/library` gives the same results as the working tree.

### Agent steps and command line modules

`Agent.turn_run` (175 lines) became step functions over a `TurnState`, and `_call_run` (100 lines) became decision, approval, dispatch and change tracking. `main()` in `command_line.py` (550 lines of closures and a chain of slash command branches) became the `CommandLine` class, with `commands.py` (one handler per slash command), `terminal.py`, `terminal_input.py` and `instructions.py` split out; `command_line.py` went from 1,639 to 719 lines and the longest function in these files is now 54 lines. Every step passed: no lint findings, all three equivalence suites identical (240 tools, 231 agent, 110 terminal results) on the working tree and on the installed copy, 387 tests (1 new: every slash command has a handler) passed, offline benchmark complete.

### Tool modules

`tools.py` (1,842 lines) split into one `tool_<name>.py` per tool, `tools_shared.py` for helpers several tools use, and a 134-line `tools.py` holding the registry, shared state and dispatch. Every step above passed: no lint findings, schemas identical byte for byte, 240 of 240 equivalence results identical on the working tree and on the installed copy, 386 tests (375 before, 11 new in `test_tool_modules.py`) passed in 132 seconds, offline benchmark complete.

## December 4, 2026

### First launch after login, both login profiles

ADA `d411f1b`, local Ollama 0.40.19, the `ada` model with `num_thread 8` and a 32,768-token context. Every trial began with all models unloaded. The login preload ran as the service runs it (`ada --preload`), with either the workspace profile (`--workspace`, as for the latest session's directory) or the chat profile (`--chat`). One second later a pseudo-terminal started the arguments the shell wrapper passes for bare `ada` (chat) or `ada -c` (workspace), and asked "What is 17 times 23?" at Ready. Every answer was 391. Two runs per pair in alternating order, times in seconds from the login preload start, excluding OS login and the wrapper panels.

| Login profile | Terminal  |         Ready |  First answer |
| ------------- | --------- | ------------: | ------------: |
| Workspace     | Chat      |   47.8 · 47.0 | 165.8 · 133.9 |
| Workspace     | Workspace |  96.1 · 100.5 | 112.6 · 131.0 |
| Chat          | Chat      |   11.3 · 31.0 |   25.8 · 48.9 |
| Chat          | Workspace | 114.6 · 123.5 | 144.8 · 160.8 |

- **Matching profiles share one request.** A workspace terminal joined the workspace login preload, and its first question reused 3,309 of 3,332 prompt tokens. A chat terminal joined a chat login preload.
- **A chat terminal after a workspace login preload** reached Ready on its own 9-token preload, then its question waited 74 to 77 seconds behind the login preload's 3,311 tokens.
- **A workspace terminal after a chat login preload** ran its own full preload of 3,311 tokens, about 20 seconds later to Ready than a shared one.
### Four against eight threads

The same procedure with matching profiles only, the model rebuilt with `num_thread` 4, 8, 4 and 8 in turn so that temperature drift falls on both settings. GPU placement stayed with Ollama. Times in seconds from the login preload start, two runs each.

| Threads | Profile   |         Ready |  First answer | Model setup | Preload evaluation | 21–23 new tokens | Whole answer |
| ------: | --------- | ------------: | ------------: | ----------: | -----------------: | ---------------: | -----------: |
|       4 | Workspace |   70.1 · 69.8 |   72.7 · 72.5 |   5.0 · 5.1 |        65.0 · 64.5 |      1.30 · 1.32 |    1.7 · 1.8 |
|       8 | Workspace | 101.6 · 111.7 | 122.4 · 123.9 | 26.5 · 33.4 |        74.9 · 78.1 |      6.11 · 6.68 |  19.8 · 11.2 |
|       4 | Chat      |     7.8 · 5.6 |    10.3 · 8.1 |   6.9 · 4.9 |          0.7 · 0.6 |      1.16 · 1.01 |    1.6 · 1.4 |
|       8 | Chat      |   44.0 · 38.6 |   77.1 · 88.1 | 30.7 · 25.5 |        13.2 · 13.0 |    12.44 · 12.26 |  32.1 · 48.5 |

Four threads, one per core of the i7-8809G, were faster in every measure: Ready 30 to 35 seconds sooner, model setup about five times shorter, the first question's new tokens five to twelve times faster, and a 4-token answer in under 2 seconds instead of 11 to 49. Eight threads put two on each core, and the processor also feeds the graphics card, so the threads compete for the same cores. This explains the slowdown in the table above, which ran at 8 threads.

- **Against December 2, everything after loading is slower.** Model setup took 21.9 to 34.1 seconds, against 6.4 to 14.6. Bulk prompt evaluation ran at 42 to 45 tokens per second, against 47 to 50. A first question's 21 to 23 new tokens took 5.9 to 13.2 seconds, against 1.1 to 1.5, and writing a 4-token answer took 15 to 36 seconds in total, against under a second. The thread count changed from 4 to 8 on this 4-core processor in between. These runs do not isolate that change from temperature or other load.

### Moving a terminal window with a draft under KWin

ADA `e844a51` and the terminal wrapper at `ef4166f` ran in Konsole under KWin (X11, Breeze decorations) on a private X display, with the loaded `ada` model. With `/hel` typed at the chat prompt, a pointer drag on the title bar moved the window from (344, 252) to (644, 402). The 911 × 524 client area stayed the same. Before and after captures matched: the panels, the session line with the same session ID, the Ready and Preload lines and the draft with its cursor. Typing `p` and pressing Enter showed ADA's help and returned to the prompt. This completes the window-manager check from item 47, which the December 2 run had covered under i3 at an older wrapper.

### Thread trials through the Terminal wrapper

`ada -o model` with wrapper `0cd0175` plus the over-limit handling, the `ada` model at 32,768 tokens, two rounds in alternating order, every trial a cold load with one short request ("Count from 1 to 40").

| Threads | Setup | Reading | Writing | First answer | Whole answer |
| ------: | ----: | ------: | ------: | -----------: | -----------: |
|       4 |   5.7 |    50.7 |     6.4 |         70.9 |         88.1 |
|       8 |  33.3 |    43.9 |     0.2 |        108.5 |        536.7 |
|       2 |   5.8 |    51.3 |     5.0 |         70.3 |         92.4 |

Times in seconds, speeds in tokens per second. Four threads won again, and the installed setting stays at 4. An earlier run hit the 10-minute limit at 8 threads and stopped the whole optimization; the wrapper now marks such a setting over the limit and keeps measuring the others.

### Live benchmarks A to G, twice

ADA `87bf3b6`, the `ada` model, 4 threads, `benchmarks/benchmark live --model ada --repository /media/internal/Git/ada`. Times in seconds.

| Scenario         | Run 1 | Run 2 | Tools            | Result                                                                                          |
| ---------------- | ----: | ----: | ---------------- | ----------------------------------------------------------------------------------------------- |
| A, first request | 100.5 |   1.5 | 0 · 0            | Run 1 loaded the model, run 2 found it loaded                                                   |
| B, warm          |  0.35 |  0.36 | 0 · 0            | OK                                                                                              |
| C, git status    |  19.9 |  14.3 | 1 · 1            | Refused both times: the command string skipped the allow rule (TASKS item 92, fixed December 9) |
| D, discovery     | 127.1 | 103.6 | 5 · 4            | Named `source/ada_agent/command_line.py` and `main()` both times                                |
| E, coding fix    | 116.8 | 113.3 | 4 · 5            | The same one-line fix, independent tests passed both times                                      |
| F, endurance     |     — |     — | —                | History valid, every answer right                                                               |
| G, navigation    | 151.1 | 160.5 | 6 · 7 in 3 steps | 3 of 3 right both times                                                                         |

- **E** used 18,073 input and 443 output tokens in run 1, with 14,146 cached.
- **G** was marked 2 of 3 by the script. Its third question expected `agent.py` among the callers of `tokens_estimate`, which only `context.py` calls since `de21621`. The expectation is corrected; both answers were right.
- **D** compares against a StudWorx path by default. With the ADA repository, its answers were checked by hand.

### Small talk

Eight one-request probes, chat and directory, each a fresh run of the installed ADA.

| Prompt       | Chat               | Directory             |
| ------------ | ------------------ | ------------------ |
| hello        | 0 tools · 7 words  | 0 tools · 7 words  |
| test         | 0 tools · 7 words  | 0 tools · 7 words  |
| how are you? | 0 tools · 27 words | 0 tools · 16 words |
| thanks       | 0 tools · 11 words | 0 tools · 15 words |

Every reply was one or two sentences, with no tool call and no reading of the directory.

### Graphics card placement

Cold loads at 32,768 tokens and 4 threads, one at a time, free card memory read before and after each load, stopping when less than 200 MiB stayed free. The forced counts went through `num_gpu`.

| Layers              | Free before | Free loaded | Processor / card | Setup | Reading | Writing |  Whole |
| ------------------- | ----------: | ----------: | ---------------- | ----: | ------: | ------: | -----: |
| Automatic, 34 of 49 |   3,455 MiB |   1,105 MiB | 24% / 76%        | 5.8 s |    18.3 |     6.9 | 23.1 s |
| 20 forced           |   3,456 MiB |      86 MiB | 13% / 87%        | 7.4 s |     8.3 |     4.7 | 33.3 s |
| Automatic, 34 of 49 |   3,456 MiB |   1,106 MiB | 24% / 76%        | 6.0 s |    19.8 |     7.0 | 23.0 s |
| 15 forced           |   3,457 MiB |     156 MiB | 18% / 82%        | 4.9 s |     9.6 |     5.2 | 28.4 s |

Speeds in tokens per second. A forced count put more on the card in all, not less, and left it nearly full; reading slowed to about half and writing by a quarter. The trials stopped there, before any higher count, without a freeze. Automatic placement offloaded more layers than earlier records (25 to 28) and was the fastest, so ADA keeps it, with no placement setting.

## December 2, 2026

The release follow-up used ADA `70bd0aa`, local Ollama 0.40.19 and the 4 GiB Radeon. The full suite ran 315 tests in 83.67 seconds with one skip and zero failures using temporary settings and data directories.

### First launch while login preload is running

Each trial began after Ollama confirmed that `ada:latest` was unloaded. Timing started immediately before launching the login service's `ada --preload` command in a trusted temporary directory. As soon as its first inference call started, a pseudo-terminal launched the CLI with the arguments that the shell wrapper uses for bare `ada` or `ada -c`. The terminal submitted the same arithmetic question at Ready. Both answers were correct. These times exclude OS login and shell-panel startup. The trials ran once per mode with a 32,768-token context.

| Terminal mode            | Preload start to Ready | Ready to first answer | Preload start to first answer |
| ------------------------ | ---------------------: | --------------------: | ----------------------------: |
| Bare ADA, chat           |                15.80 s |               69.35 s |                       85.15 s |
| ADA with `-c`, workspace |                70.07 s |                2.20 s |                       72.27 s |

Ollama reported these requests in start order. The login profile had 17 tools. Chat had zero tools. The workspace terminal joined the matching login preload, so only its first question required another request.

| Trial and request               | Time since preload start (s) | Prompt tokens | Cached tokens | Load (s) | Prompt evaluation (s) | Generation (s) |
| ------------------------------- | ---------------------------: | ------------: | ------------: | -------: | --------------------: | -------------: |
| Chat, login preload             |                         0.10 |         3,200 |             1 |    14.56 |                 67.82 |          <0.01 |
| Chat, terminal preload          |                         0.20 |             9 |             0 |    14.46 |                  1.13 |          <0.01 |
| Chat, first question            |                        15.80 |            20 |             3 |     0.02 |                  1.12 |           0.19 |
| Workspace, shared login preload |                         0.11 |         3,201 |             0 |     6.43 |                 63.50 |          <0.01 |
| Workspace, first question       |                        70.07 |         3,218 |         3,199 |    <0.01 |                  1.52 |           0.63 |

Chat displayed Ready while the login preload was still running. ADA reported 68.0 seconds waiting for the model on the first question. Workspace mode reused 3,199 prompt tokens for the first question. This pair measures the existing workspace login profile. A change to the service default would need a corresponding trial with a chat login profile.

### Moving a terminal window with a draft

The terminal wrapper at `3035d8d` ran in Konsole under i3 on a private X display. With `/hel` typed at the chat prompt, the window manager moved the window from (24, 68) to (242, 174) and kept its 846 × 514 client area. Before-and-after screenshots showed the same session ID and the same draft. Typing `p` and pressing Enter displayed ADA’s help and returned to the prompt.

## December 1, 2026

The revised workspace prompt reduced average preload time from **86.42 to 78.67 seconds** in four alternating trials. In the paired coding test after preload, the revised prompt read fewer tokens and produced the same correct edit, but took **195.31 seconds versus 187.27 seconds**. The results support a preload improvement. One pair of coding runs cannot establish a general speed difference.

### Test conditions

Intel NUC 8, Core i7-8809G, 32 GB RAM, Radeon RX Vega M GH with 4 GB VRAM, local Ollama with Vulkan and the `ada` model based on Qwen3 Coder 30B. The observed resident model used a 32,768-token context with a reported 32% CPU and 68% GPU split. No GPU setting was changed for the comparisons.

The automated suite used throwaway configuration and data directories. Live CLI runs used temporary trusted workspaces, separate sessions and a configured Bubblewrap check. The three prompt variants were the original at `cfb11dd`, an experimental shorter version, and the revision committed in `6783ea4` with the worked example and explicit project-discovery instruction. The experimental version skipped project discovery in benchmark E.

### Preload with resident weights

Each trial prefixed the system text with a fresh identifier to force prompt evaluation. The order below is execution order. Ollama reported only three or four cached tokens per request. Wall time includes client waiting, while prompt evaluation and setup come from Ollama.

| Prompt   | Elapsed (s) | Prompt tokens | Cached tokens | Prompt evaluation (s) | Setup (ms) |
| -------- | ----------- | ------------- | ------------- | --------------------- | ---------- |
| Original | 84.26       | 3580          | 3             | 84.098                | 2.17       |
| Revised  | 77.96       | 3226          | 4             | 77.744                | 5.40       |
| Revised  | 79.37       | 3222          | 3             | 79.188                | 3.37       |
| Original | 88.58       | 3579          | 3             | 88.472                | 5.31       |

Earlier exploratory fresh-prefix trials took 64.31 and 63.55 seconds with the original, 57.37 and 57.25 seconds with the first compact version, and 91.44 and 95.70 seconds with the revision. The latter trials overlapped separate model work. Use the alternating trials above to compare prompts. The matching preloads immediately before the final coding pair took 2.07 and 2.63 seconds respectively with the prefix already cached.

### Coding benchmark E

The fixture’s `average([2, 4, 6])` test failed before each run. ADA had to correct the denominator in `package/calculator.py`, run the specifically requested `verify unit`, and report the result. Every run below made only the one-line correction, passed the named check and passed both tests in an independent rerun. Every trace read the implementation and test, edited the implementation, and ended with `verify unit`. All except the first compact run also called `project` first.

| Prompt                          | Wall (s) | Passes | Tools | Input tokens¹ | Cached¹ | Output tokens | Prompt eval (s) | Generation (s) | Tools (s) |
| ------------------------------- | -------- | ------ | ----- | ------------- | ------- | ------------- | --------------- | -------------- | --------- |
| Original                        | 96.32    | 6      | 5     | 24077         | 19710   | 437           | 35.66           | 59.55          | 0.15      |
| First compact                   | 132.56   | 5      | 4     | 17457         | 13660   | 412           | 80.99           | 51.04          | 0.12      |
| Revised                         | 287.69   | 6      | 5     | 21962         | 17939   | 450           | 105.85          | 149.66         | 0.18      |
| Original after matching preload | 187.27   | 6      | 5     | 24077         | 19710   | 437           | 42.14           | 144.56         | 0.2       |
| Revised after matching preload  | 195.31   | 6      | 5     | 21927         | 17912   | 457           | 40.63           | 154.13         | 0.23      |

¹ Input and cached counts are summed across passes. All five runs finished normally with zero truncations and zero pruning events. In the final pair the revised prompt saved 2,150 input tokens (8.9%) and 1.51 seconds of prompt evaluation. It generated 20 more tokens and spent 9.57 seconds longer generating output.

### Conversation and tool routing

Each standalone shortcut used zero model passes and zero tools. The first two asked what to test. The third answered with ADA’s capabilities. Times include CLI startup.

| Prompt variant                  | `test` (s) | `teest` (s) | “What can you do?” (s) |
| ------------------------------- | ---------- | ----------- | ---------------------- |
| Original                        | 0.19       | 0.19        | 0.23                   |
| First compact                   | 0.19       | 0.19        | 0.18                   |
| Revised                         | 0.26       | 0.27        | 0.27                   |
| Original after matching preload | 0.18       | 0.19        | 0.18                   |
| Revised after matching preload  | 0.16       | 0.14        | 0.15                   |

The model-routed sequence started with “Why do autumn leaves change color?”, resumed with “Could you check this for me?”, then explicitly requested the configured `syntax_fixture` check. Expected behavior was a direct answer, clarification, then one successful named check. Tool lists below show only calls made during that turn.

| Prompt        | Turn             | Wall (s) | Passes | Output tokens | Calls      | Routing |
| ------------- | ---------------- | -------- | ------ | ------------- | ---------- | ------- |
| Original      | General question | 59.34    | 2      | 155           | project    | FAILED  |
| Original      | Vague follow-up  | 57.79    | 3      | 173           | list, read | FAILED  |
| Original      | Named check      | 202.73   | 2      | 113           | verify     | Passed  |
| First compact | General question | 20.09    | 1      | 60            | none       | Passed  |
| First compact | Vague follow-up  | 8.03     | 1      | 22            | none       | Passed  |
| First compact | Named check      | 28.92    | 2      | 56            | verify     | Passed  |
| Revised       | General question | 25.52    | 1      | 70            | none       | Passed  |
| Revised       | Vague follow-up  | 18.33    | 1      | 52            | none       | Passed  |
| Revised       | Named check      | 38.76    | 2      | 98            | verify     | Passed  |

The original answered the general question with a workspace overview and inspected files on the vague follow-up. Both compact variants answered the question, asked for clarification and ran the explicit check. These are observed prompts with one model.

### Preload coordination and terminal display

The regression starts a login preload, opens a separate interactive process while inference is running, and checks the terminal status. The matching session joins the existing request. A same-profile directory change sends no request. Changing context sends a fresh request. A second test exercises leader failure, follower recovery, different workspace suffixes and an independent later launch. A follower in a different directory shares the prefix without adopting the first directory’s exact token count.

The initial integration test failed because a deliberately blocked, single-threaded mock server also serialized the second process’s automatic context lookup. Setting a fixed context in this fixture isolated the contention under test. Both focused tests then passed. The terminal test checks elapsed status, the blank line, eight-space indentation and the dot-separated timing fields beneath Ready.

The installed 80-column terminal exposed a separate display failure. The processes shared the preload, but the header shortened the status to the tail of “seconds elapsed”. That run displayed a 97.0 seconds wait and 72.7 seconds of prompt evaluation. Giving the active step priority over the session ID fixed it. Regression checks cover 28 and 80 columns.

In the repeated installed probe, two workspaces with matching profiles used one live preload. The login process took 78.5 seconds. The terminal showed “Waiting for existing preload”, elapsed seconds, then the output below. The probe verified the faded color (ANSI 256-color index 237), the shared result, cleanup of the coordination file and clean process exit.

```text
[  i  ] Ready.

        Shared preload · 78.4 seconds · model setup 0.0 seconds · prompt evaluation 78.4 seconds
```

### Historical startup, installer and routing regressions

| Observation                                  | Result and action                                                                                                                                                                                                                                                                                          |
| -------------------------------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Cold terminal after small-model smoke        | 68.7 s to Ready. The journal measured 7.78 s runner startup and 64.93 s for 3,299 uncached prompt tokens on different timing boundaries.                                                                                                                                                                   |
| Queued directory change                      | 55.1 s elapsed. An earlier preload evaluated its prompt for 54.42 s. The directory change reused 3,293 of 3,299 tokens and evaluated six in 0.38 s. Commit `330ea88` removed the redundant call. A matching directory change redrew in 0.013 s.                                                            |
| Login and terminal profiles in the old trace | The terminal fixture disabled memory and used 16 tools. The installed workspace used 17 with memory enabled. Sharing requires matching instructions and tools.                                                                                                                                             |
| Terminal wrapper                             | Earlier resident launches reached Ready in 1.2 and 1.0 s, with 0.4 s directory changes. The draft survived pseudo-terminal resize. Idle polling dropped from three to two requests per 16 s in successive probes. Window-manager move behavior remains unverified.                                         |
| Routing before `8507e61`                     | Standalone `test` and the capabilities question called project (79.77 and 24.04 s). `teest` asked for clarification (5.97 s). After the fix the three standalone probes took at most 0.13 s in that run with zero tools.                                                                                   |
| Named check before `8507e61`                 | Benchmark E failed after 110.43 s. Two shell attempts, no edit, no named verification, and the independent suite still failed. Direct verification failed the broken fixture and passed the corrected one. The checkout fix passed E in 94.75 and 93.53 s.                                                 |
| Installed prompt migration                   | The previous installed prompt passed E in 175.65 s after a redirected shell attempt. The migrated default passed in 90.97 s. Each independent suite passed. The revised installer migrated the prior bundled prompt in a throwaway home and retained a custom prompt with the new default saved beside it. |
| Immediate preload                            | Fresh installs and upgrades start the service when the user manager is available. The fallback enables the next-login preload. The local installer reported successful service start after the revised prompt upgrade, and the installed prompt matched the bundle byte for byte.                          |
| Placement                                    | Journal entries showed 25/49 and 27/49 layers offloaded on different loads. Timing, cache state and hardware load varied. A controlled GPU comparison is still open.                                                                                                                                       |

### Smoke and automated testing

The smoke gate requires a fresh file token returned by a real read call. A correct guess without that call fails. Each column below represents a separate single-attempt local run.

| Model                        | 1    | 2    | 3    | 4    | 5    |
| ---------------------------- | ---- | ---- | ---- | ---- | ---- |
| qwen2.5:1.5b                 | Fail | Pass | Fail | Fail | Fail |
| qwen2.5:1.5b, focused prompt | Fail | Fail | Fail | Fail | Fail |
| qwen3.5:4b                   | Pass | Pass | Pass | Pass | Pass |

The small model repeatedly guessed the content without a tool call. The replacement smoke model passed five of five. A separate CI installer failure returned HTTP 618 before smoke could run. Pinning the official Ollama archive and checking server readiness fixed that failure. [CI run 46692182620](https://github.com/nathaneltitane/ada/actions/runs/46692182620)

| Revision                                  | Local suite                                 | Additional evidence                                                                                   |
| ----------------------------------------- | ------------------------------------------- | ----------------------------------------------------------------------------------------------------- |
| `5bdfa77`                                 | 308 tests, one skip                         | Earlier routing and install fixes                                                                     |
| `8507e61` and prompt migration            | 310 tests, one skip                         | Checkout and installed benchmark E passed                                                             |
| `cfb11dd` shared preload and Ready layout | 311 tests, one skip, zero failures, 76.83 s | [GitHub Tests run 46727736606](https://github.com/nathaneltitane/ada/actions/runs/46727736606) passed |
| `6783ea4` revised prompt and migration    | 311 tests, one skip, zero failures, 74.82 s | Bundled and built-in text matched. Upgrade preserved a custom prompt.                                 |

The final suite including the narrow-terminal regression ran 312 tests in 75.95 seconds with one skip and zero failures.

The Tests workflow passed on `d7a7cfb`, which contains `6783ea4` plus a website update. [GitHub Tests run 46732598627](https://github.com/nathaneltitane/ada/actions/runs/46732598627)

### Earlier live benchmark records

The November 29 runs used earlier ADA revisions. Their timings provide historical context. The linked JSON files also contain per-pass totals, answers, validation flags and individual endurance steps.

| Scenario               | First run (s) | Second run (s) |
| ---------------------- | ------------- | -------------- |
| A, initial request     | 343.79        | 342.51         |
| B, same model resident | 1.09          | 1.23           |
| C, Git status          | 120.62        | 66.84          |
| D, project discovery   | 470.75        | 632.48         |
| E, development task    | 641.34        | 876.13         |

The recorded F endurance checks and the scenario-specific success criteria are in the archives. G was outside the December 1 comparison. [November 29 first run](benchmarks/results/live-20261129-222050.json) · [November 29 second run](benchmarks/results/live-20261129-233526.json)

### Reproducing the checks

Run the local suite from the repository root in an isolated configuration and data directory. The mock Ollama server needs loopback access.

```bash
directory_test="$(mktemp -d)"
ADA_CONFIGURATION_DIRECTORY="$directory_test/configuration" \
ADA_DATA_DIRECTORY="$directory_test/data" \
PYTHONPATH=source PYTHONDONTWRITEBYTECODE=1 \
python3 -m unittest discover -s source/testing
```

The benchmark utility provides `offline`, `smoke --model qwen3.5:4b` and `live --model ada` scenarios. Historical offline and live reports retain their original inputs and measurements, including scenarios outside this prompt comparison. [Benchmark utility](benchmarks/benchmark) · [Archived benchmark reports](benchmarks/results/)

### Ending live probes

A live trial ends every process it starts, on success, failure and timeout alike. Start each probe in its own process group and end the group from a trap, so a pseudo-terminal or `bash -ic` probe never outlives its trial. A December 2 terminal probe kept polling the server every 10.5 seconds for 20½ hours after its trial was reported finished.

```bash
setsid bash -ic "ada -c probe" < /dev/null > "$directory_test/probe.log" 2>&1 &
pid_probe=$!
trap 'kill -- -"$pid_probe" 2> /dev/null' EXIT INT TERM
```

Before reporting a run as finished, confirm that no probe process remains: `pgrep -af 'ada -c probe'` prints nothing.

A trial that loads the model with its own runner settings, such as a forced layer count (`num_gpu`), unloads that model when it ends (`keep_alive` 0, or `/unload`). With `keep_alive` -1 the trial runner otherwise stays loaded until the next ordinary request replaces it, and the replacement measures free card memory before the old runner has released its share. On December 4 a forced 15-layer runner from 16:20 was replaced at 19:35: the new runner saw 2,280 MiB free instead of about 3,457, fit 10 of 49 layers instead of 34, and stayed at 10 for two days.
