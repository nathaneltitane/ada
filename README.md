<p align="center"><img src="https://raw.githubusercontent.com/nathaneltitane/ada/main/resources/logo/logo-github.svg" alt="ADA"><br><b>Local Autonomous Development Agent</b><br>YOUR CODE, YOUR MACHINE.</p>

---

[![Donate](https://img.shields.io/badge/Paypal-2f343f.svg?style=for-the-badge&logo=paypal&label=Donate)](https://www.paypal.com/donate?hosted_button_id=ZW3CDCANHJCWJ)<br>
Show your appreciation with a PayPal donation!

---

[![Star](https://img.shields.io/github/stars/nathaneltitane/ada.svg?style=for-the-badge&logo=github&label=Star&color=2f343f)](https://github.com/nathaneltitane/ada)<br>
Useful? Star the repository - it helps others find it.

---

### Welcome to [ADA](https://ada-cli.run)

ADA is a coding agent for the terminal on a local [Ollama](https://ollama.com) model: your code never leaves your machine. No subscription, no account, made for low to mid tier hardware.
It plans, searches, edits, runs and checks your project in a sandbox, and asks before anything risky. More on [ada-cli.run](https://ada-cli.run), news in 'NOTICE.md'.

---

### TL:DR

**Install ↴**

Needs Git, Python 3.10 or newer, [Bubblewrap](https://github.com/containers/bubblewrap) and [Ollama](https://ollama.com); the installer adds what's missing. Install the latest release, with Ollama and the model if you don't have them:

```
curl -s -L get.ada-cli.run > ada-install && bash ada-install --server --model
```

**Code ↴**

Start it in your project:

```
ada
```

**Chat ↴**

Plain questions, no project tools:

```
ada --chat
```

**Ask once ↴**

One answer, for scripts:

```
ada -p "Where does this project read its settings?"
```

**Upgrade ↴**

Run the installer again and settings stay; `--model-upgrade` also brings a newer model:

```
ada-install
```

**Uninstall ↴**

Removes ADA and keeps your settings; `--purge` trashes those too:

```
ada-install --uninstall
```

**Learn ↴**

`/help` inside ADA, `man ada`, or the [usage reference](resources/documentation/USAGE.md). With [Terminal](https://github.com/nathaneltitane/terminal)'s `ada` function, `ada` chats, `ada -c` codes and `ada -o` finds your fastest settings.

---

### What It Does:

#### Works for you

Ask for a change: ADA plans, edits, runs your checks and reports back, and asks you when only you can decide.

#### Safe by design

You approve every risky change before it's written. Removed files go to the Trash, and commands run in a sandbox that only sees your project, offline unless you allow otherwise.

#### Knows your code

Definitions, references, Git history and language server errors, and it follows your project's `AGENTS.md` or `CLAUDE.md`.

#### Made for local models

Sized to your model's context, loaded at login for your last session, and steady with slow local models on low to mid tier hardware.

#### Easy to live with

`ada --chat` for plain questions, `ada -p "..."` for scripts, sessions saved every step with `--resume`.

Every feature, in detail: [ada-cli.run](https://ada-cli.run/#features).

---

### Workflow:

From your request to the answer: what ADA does at each step.

```
 ADA launcher
  │
  ↓
 Command line ── read the options, refuse the whole system as a root, check the sandbox
  │
  └─ One run
      │
      ├─ Open the place ──┬─ Chat: no folder, no tools
      │                   │
      │                   └─ Folder
      │                        ├─ Trust: ask when the folder is outside the roots
      │                        ├─ Permissions: rules and defaults
      │                        ├─ Instructions: system prompt, memory, project file
      │                        ├─ Terminal display
      │                        └─ Agent and tools
      │
      ├─ Start the session: model check, save settings, preload, new or resumed session
      │
      ├─ One prompt from the command line ────────────────────────────┐
      │                                                               │
      └─ Interactive session: typed lines                             │
           │                                                          │
           └─ Each line                                               │
                ├─ cd directory → switch folder, new session          │
                ├─ /command     → slash command handler               │
                └─ text         → run the request ────────────────────┘
                                   │
                                   │  session line follows the request
                                   ↓
 Agent ── one request, its state kept until it ends
  │
  ├─ Open the request: user message, workspace context, direct answers (returned at once, done and checked)
  │
  ├─ Steps, up to the maximum
  │    │
  │    ├─ Fit the context: trim old messages
  │    ├─ Ask the model, streamed → answer and thinking shown as they come
  │    ├─ Read the tool calls: structured, written in the text, or none
  │    │
  │    ├─ No calls → settle the answer: retry when empty, remind once, or stop
  │    │
  │    ├─ Calls → run each call
  │    │    │
  │    │    ├─ Preview: summary, difference, destructive flag
  │    │    ├─ Decide: allow, ask or deny by the permissions
  │    │    ├─ Approval: yes, no, always or edit
  │    │    ├─ Run
  │    │    │    ├─ ask  → question to the user
  │    │    │    ├─ task → helper agent with reading tools
  │    │    │    └─ tool
  │    │    │         └─ one module per tool
  │    │    │              ├─ files: workspace, protected paths
  │    │    │              ├─ sandbox: Bubblewrap shell, background jobs
  │    │    │              ├─ symbols and project information
  │    │    │              ├─ language server diagnostics
  │    │    │              ├─ web: fetch, search
  │    │    │              └─ memory
  │    │    ├─ Track changes: a change needs a verify
  │    │    └─ Result shortened to the limit → back to the model → next step
  │    │
  │    └─ Stop on repeated refusals or at the step limit
  │
  ├─ Finish: elapsed time, last request and session statistics kept
  │
  ↓
 Result: text, stop, kind, value, statistics, checked
  │
  │  checked = a verify ran after the last change, or nothing changed
  ↓
 Command line ── report the request
  │
  ├─ Outcome
  │    ├─ done and checked → status done, information, exit code 0
  │    ├─ done, unchecked  → status unchecked, warning, exit code 0
  │    └─ stopped early    → status stopped, warning, exit code 1
  │                          (context full, length, approval or step limit, with its value)
  ├─ Ctrl+C → status interrupted, warning, exit code 130
  ├─ error  → status failed, error, exit code 1, history kept for a retry
  ├─ Session line back to the folder
  ├─ Last streamed line finished
  ├─ Session saved: messages, statistics, model
  │
  ├─ Summary
  │    ├─ verbosity 0       → status and exit code lines, only for stops and failures
  │    └─ verbosity 1 to 3  → status line, then exit code line and figures:
  │                           seconds, passes, tools (names), generated tokens, inference seconds,
  │                           tool seconds, approval seconds, model waiting (1 second or more),
  │                           bytes per second
  │
  └─ Back to where the request came from
       ├─ One prompt          → Ctrl+C gives exit code 130
       │                        statistics as JSON when asked
       │                        ADA exits with the request's exit code
       └─ Interactive session → blank line, next prompt
                                /exit or end of input saves the session, exit code 0
```

---

### Tested Hardware:

No NVIDIA card · no cloud · no subscription · runs on what you have.

No guesswork: we measured everything.

ADA was built and tested on a 2018 mini PC with 4 GB of graphics memory. The model doesn't fit on the card, so Ollama splits it between the card and the processor, and ADA still gets real work done.
Through [Vulkan](https://www.vulkan.org), [Ollama](https://github.com/ollama/ollama) runs on AMD, Intel or NVIDIA graphics: [CUDA](https://developer.nvidia.com/cuda-toolkit) cores are great, not a must.
Every change is tested on Python 3.10 → 3.14 and against a real model before release.

Another computer will differ: `ada -o` in the [Terminal](https://github.com/nathaneltitane/terminal) wrapper finds the fastest thread count, and with `-o context` the fastest context window, for your own computer.

| Component | Specification                                                                                                                                                                                                               |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Computer  | Intel NUC 8 [NUC8i7HVK · 2018]                                                                                                                                                                                              |
| Processor | Intel Core i7-8809G · 4 cores · 8 threads · 3.1 GHz                                                                                                                                                                         |
| Graphics  | AMD Radeon RX Vega M GH · 4 GB                                                                                                                                                                                              |
| Memory    | 32 GB · DDR4-2666 · dual channel [2 × 16 GB SODIMM]                                                                                                                                                                         |
| System    | [Debian](https://www.debian.org) 12 · [Ollama](https://github.com/ollama/ollama) 0.40.19 · [Vulkan](https://www.vulkan.org) 1.3.230 [[RADV](https://docs.mesa3d.org/drivers/radv.html) · [Mesa](https://mesa3d.org) 22.3.6] |
| Model     | [Qwen3.6 35B-A3B Coding](https://ollama.com/library/qwen3.6) [qwen3.6:35b-a3b-coding · Q4_K_M] · 32768 token context                                                                                                        |
| Placement | 42 of 42 layers on the graphics card [2.1 GB shared weights] · experts in system memory, locked [20.3 GB] · 4 processor threads [one per core]                                                                              |

3, 4 and 8 processor threads, compared on this computer: one thread per core came out ahead.

| Threads          | Writing code | Writing prose | Cached + 120 new | Result                      |
| ---------------- | ------------ | ------------- | ---------------- | --------------------------- |
| 4 [one per core] | 9.5 tk/s     | 7.6 tk/s      | 4.0 s            | **Fastest** · ADA's setting |
| 3                | 8.7 tk/s     | 6.8 tk/s      | 4.4 s            | A core left idle            |
| 8                | 0.7 tk/s     | 0.5 tk/s      | 11.9 s           | Threads crowd the 4 cores   |

From 758 to 441 seconds in five changes.

The seven live tasks below [A to G] end to end on the computer above after each change.

| Change                                                       | Layers on the card | Writing   | Whole run | What changed?                                                                                                                                   |
| ------------------------------------------------------------ | ------------------ | --------- | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Qwen3.6 as downloaded                                        | 1 of 42            | 6.1 tk/s  | 758 s     | Its vision part reserves 1.1 GB of the card before any layer                                                                                    |
| Vision part left out                                         | 27 of 42           | 7.4 tk/s  | 718 s     | ADA sends images only to its vision model · **ada is built text only**                                                                          |
| Card margin, copy threshold, cache points, card kept powered | 42 of 42           | 11.4 tk/s | 538 s     | 512 MB kept free instead of 1 GB · weights copied to the card only for reads of 500+ tokens · no power saving that moved the model off the card |
| Stray processes ended                                        | 42 of 42           | 16.7 tk/s | 470 s     | A leftover shell held a core for 9 days · **every test now starts with a sweep**                                                                |
| Memory lock                                                  | 42 of 42           | 19.5 tk/s | 441 s     | File sync and indexing pushed unlocked weights out of memory: 2,244 s and 5 tk/s after hours of uptime · **locked they stay**                   |

```mermaid
---
config:
  theme: base
  xyChart:
    width: 896
    height: 896
    titleFontSize: 17
    showDataLabel: true
    xAxis:
      labelFontSize: 17
      showTitle: false
    yAxis:
      labelFontSize: 17
      titleFontSize: 17
  themeVariables:
    background: "#212830"
    xyChart:
      backgroundColor: "#212830"
      titleColor: "#d1d7e0"
      dataLabelColor: "#d1d7e0"
      xAxisLabelColor: "#d1d7e0"
      xAxisLineColor: "#3d444d"
      xAxisTickColor: "#3d444d"
      yAxisLabelColor: "#d1d7e0"
      yAxisTitleColor: "#d1d7e0"
      yAxisLineColor: "#3d444d"
      yAxisTickColor: "#3d444d"
      plotColorPalette: "#3d444d"
---
xychart-beta
	title "Whole run in seconds"
	x-axis ["As downloaded", "No vision", "Card settings", "No strays", "Memory lock", " "]
	y-axis "Whole run" 0 --> 800
	bar [758, 718, 538, 470, 441, 0]
```

```mermaid
---
config:
  theme: base
  xyChart:
    width: 896
    height: 896
    titleFontSize: 17
    showDataLabel: true
    xAxis:
      labelFontSize: 17
      showTitle: false
    yAxis:
      labelFontSize: 17
      titleFontSize: 17
  themeVariables:
    background: "#212830"
    xyChart:
      backgroundColor: "#212830"
      titleColor: "#d1d7e0"
      dataLabelColor: "#d1d7e0"
      xAxisLabelColor: "#d1d7e0"
      xAxisLineColor: "#3d444d"
      xAxisTickColor: "#3d444d"
      yAxisLabelColor: "#d1d7e0"
      yAxisTitleColor: "#d1d7e0"
      yAxisLineColor: "#3d444d"
      yAxisTickColor: "#3d444d"
      plotColorPalette: "#d1d7e0"
---
xychart-beta
	title "Writing in tokens per second"
	x-axis ["As downloaded", "No vision", "Card settings", "No strays", "Memory lock", " "]
	y-axis "Tokens per second" 0 --> 20
	line [6.1, 7.4, 11.4, 16.7, 19.5]
```

**As downloaded:** Qwen3.6 as Ollama ships it. Its vision part reserves 1.1 GB of the 4 GB card before any layer and only 1 of 42 layers fits.

**No vision:** `ada` is built without the vision part since ADA sends images only to its vision model. 27 of 42 layers fit.

**Card settings:** llama.cpp keeps 512 MB of the card free instead of 1 GB, copies weights to the card only for reads of 500 tokens or more and the card no longer powers down when idle. Preload also leaves a cache point where the instructions end. All 42 layers fit.

**No strays:** a stray is a process still running after the window or job that started it closed. A shell left by a closed terminal window kept one of the 4 processor cores busy for 9 days and the model's 4 threads had to share it. Every test now starts by finding and ending strays.

**Memory lock:** the model's weights stay locked in system memory. Unlocked they were pushed out by file sync and indexing after hours of uptime and a run took 2,244 s at 5 tk/s.

Real coding work, run twice, same results.

The same tasks, run twice on the computer above: times shift a little from run to run, the answers don't.

| Task                        | Parameter       | Run 1   | Run 2   | Result                                           |
| --------------------------- | --------------- | ------- | ------- | ------------------------------------------------ |
| Find and fix a bug          | coding fixture  | 40.9 s  | 37.9 s  | **Same one-line fix** · independent tests passed |
| Find the entry point        | StudWorx [C++]  | 37.8 s  | 37.3 s  | **Right file** · repository unchanged            |
| Navigate code               | 3 questions     | 109.3 s | 100.1 s | **3 of 3 right** · symbol tool first             |
| Read 8 files in one session | 8 questions     | 237.3 s | 236.7 s | **8 of 8 right** · each file read                |
| Check Git status            | allowed command | 17.0 s  | 16.8 s  | Ran through the allow rule                       |
| Make small talk             | 8 prompts       |         |         | One or two sentences · **no tool calls**         |

Each fix measured before, during and after.

Vulkan makes each step faster, ADA takes fewer steps, and the two multiply. Each previous figure was taken right before its fix.

| Task                          | Parameter                   | Previous build                             | Current build                                       | What changed?                                                                                             |
| ----------------------------- | --------------------------- | ------------------------------------------ | --------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Start the model               | preload off                 | 342.5 s                                    | 68.7 s ready                                        | Part of the model moved to the graphics card · **ADA loads it in the background at login**                |
| Log in and get a first answer | `ada -c`                    | 122.4 s at 8 threads                       | 72.5 s at 4 threads                                 | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder                 | `cd`                        | 55.1 s                                     | 0.4 s                                               | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused**  |
| Chat briefly                  | `test` · `What can you do?` | 6.0 → 79.8 s · stray tool calls            | 0.13 s or less · no tool calls                      | Short chats are answered **without calling the model**                                                    |
| Chat in a row                 | 14 prompts                  | 84 tool calls                              | 4 tool calls                                        | Conversation comes first in the instructions · **project tools wait for real work**                       |
| Find and fix a bug            | run the named test          | 876.1 s · right fix · named test never run | 91.0 s · one line fixed · named test run and passed | **ADA carries the named test into the work and steers the model to it**                                   |
| Run every test                | every test                  | 193 tests                                  | 396 tests                                           | A test for **each fix and feature**                                                                       |

The model itself, with the current build.

| Task             | Parameter   | Previous build                                             | Current build                                                                         | What changed?                                                                           |
| ---------------- | ----------- | ---------------------------------------------------------- | ------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Start the model  | preload on  | 68.7 s with preload off                                    | 1.1 s ready [average]                                                                 | The login preload has the model ready **before you open ADA**                           |
| Read the prompt  | prompt      | 5 tk/s                                                     | ≈ 273 tk/s                                                                            | All 42 layers on the graphics card **through Vulkan** · experts locked in system memory |
| Write the answer | answer      | 1.4 tk/s                                                   | ≈ 19.5 tk/s                                                                           | All 42 layers on the card · draft heads write 2 tokens ahead · 4 threads [one per core] |
| Start the model  | preload off | 7.8 s model start · **64.9** s ready [3,299 prompt tokens] | 5.0 s model start · **70** s ready · 2.7 s more to first answer [3,315 prompt tokens] | 4 processor threads [one per core] · **the instructions grew by 16 tokens**             |

Preloaded at login to match your last session.

| Last session | Preloaded            | Ready   | First answer | Shared                       |
| ------------ | -------------------- | ------- | ------------ | ---------------------------- |
| Chat         | `ada --chat`         | 6 → 8 s | 8 → 10 s     | One request only             |
| Code         | `ada` in that folder | 70 s    | 73 s         | 3,309 of 3,332 tokens reused |

The newest saved session decides, at 4 threads. A mismatch waits behind the wrong preload: up to 166 seconds.



---

### Credits:

ADA is written in [Python](https://www.python.org) and talks to [Ollama](https://ollama.com), with commands sandboxed by [Bubblewrap](https://github.com/containers/bubblewrap).

ADA is related to [Terminal](https://github.com/nathaneltitane/terminal), shell scripts, templates, dotfiles and utilities, where the `ada` shell function opens it for chatting and `ada --code` for coding, and [Frobulator](https://github.com/nathaneltitane/frobulator), the shell scripting library its installer uses.

---

### License:

ADA is free software released under the GNU General Public License version 3 - see 'LICENSE.md'.

Linux is a registered trademark of Linus Torvalds, who does not sponsor, authorize or endorse this project.

---

### Reports:

[Submit bug report or feature request](https://github.com/nathaneltitane/ada/issues)

---

### Projects:

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/dextop?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=DEXTOP)](https://github.com/nathaneltitane/dextop)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/frobulator?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=FROBULATOR)](https://github.com/nathaneltitane/frobulator)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/l2cu?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=L²CU)](https://github.com/nathaneltitane/l2cu)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/terminal?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=TERMINAL)](https://github.com/nathaneltitane/terminal)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/mechablocks?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=MECHA%20//%20BLOCKS)](https://github.com/nathaneltitane/mechablocks)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/studworx?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=STUDWORX)](https://github.com/nathaneltitane/studworx)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/nathaneltitane?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=NATHANEL%20%2b%20TITANE)](https://github.com/nathaneltitane/nathaneltitane)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/pewpewprints?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=PEW%21%20PEW%21%20PRINTS)](https://github.com/nathaneltitane/pewpewprints)

[![GitHub Repo stars](https://img.shields.io/github/stars/nathaneltitane/ada?style=for-the-badge&logo=gnubash&logoColor=ffffff&label=ADA)](https://github.com/nathaneltitane/ada)

---

[![Donate](https://img.shields.io/badge/Paypal-2f343f.svg?style=for-the-badge&logo=paypal&label=Donate)](https://www.paypal.com/donate?hosted_button_id=ZW3CDCANHJCWJ)<br>
Show your appreciation with a PayPal donation!

---

[![Star](https://img.shields.io/github/stars/nathaneltitane/ada.svg?style=for-the-badge&logo=github&label=Star&color=2f343f)](https://github.com/nathaneltitane/ada)<br>
Useful? Star the repository - it helps others find it.
