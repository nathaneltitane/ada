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

Needs Python 3.10 or newer, Git and [Bubblewrap](https://github.com/containers/bubblewrap); the installer adds what's missing. Clone the repository:

```
git clone https://github.com/nathaneltitane/ada.git
```

Run the installer, with Ollama and the model if you don't have them:

```
bash ada/install --ollama --model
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

Run the installer again, settings stay:

```
bash ada/install
```

**Uninstall ↴**

Removes ADA and keeps your settings; `--purge` trashes those too:

```
bash ada/install --uninstall
```

**Learn ↴**

`/help` inside ADA, `man ada`, or the [usage reference](resources/documentation/USAGE.md). With [Terminal](https://github.com/nathaneltitane/terminal)'s `ada` function, `ada` chats, `ada -c` codes and `ada -o` finds your fastest settings.

---

### What It Does:

#### Works for you

**Works on its own, step by step ↴**

Ask for a change: ADA plans, edits, runs your checks and reports back.

**Thinks it through ↴**

Reasoning models keep their thinking for the whole request.

**Checks its own work ↴**

Tests run before "done", or it tells you they didn't.

**Edits that land ↴**

Tabs or spaces, it fits. Several changes go in together or not at all.

**Knows when to stop ↴**

50 steps at most, three tries per failing call, then a report.

**It asks when it should ↴**

Numbered choices when only you can decide.

**Long jobs in the background ↴**

Builds and servers keep running while ADA works.

**Helpers for big searches ↴**

A helper searches on its own and reports back short.

#### Safe by design

**Asks before anything risky ↴**

You see the exact change, and that exact change gets written.

**Yes, no or always ↴**

Every permission prompt. Always means for good.

**Nothing gets deleted ↴**

Removed files go to the Trash, after asking.

**Keeps its hands off its own rules ↴**

Its settings, your shell files and other tools' settings stay read-only.

**Runs commands in a box ↴**

A sandbox that sees only your project, with memory and process limits.

**Internet only when you say so ↴**

Commands stay offline unless you approve.

#### Knows your code

**Knows its way around your code ↴**

Definitions, references and a map of the files that matter. `.gitignore` respected.

**Strict or lenient ↴**

Exact paths by default. `--mode lenient` fixes near misses.

**Sharper search ↴**

Context lines, file lists and counts. Faster with ripgrep.

**More from Git ↴**

Past commits, blame, branch diffs and file history.

**Command lines that make sense ↴**

Pipes in one go, folder and variables kept, errors apart.

**Finds mistakes without running code ↴**

Language server errors and warnings before it reports.

**Follows your project's notes ↴**

`AGENTS.md` or `CLAUDE.md`, in every folder it enters.

**It remembers your rules ↴**

Say it once, kept for good. `/memory` lists them.

#### Made for local models

**Fits your model ↴**

Context size read from Ollama. Runs on low to mid tier hardware: tested daily with [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) on 4 GB of graphics memory.

**Ready when you are ↴**

Loads at login for your last session, chat or code. `cd` keeps the cache, `/unload` frees memory.

**A long memory on a small budget ↴**

Context measured exactly. Old results shrink to one-line notes.

**Steady with slow local models ↴**

Retries, catches tool calls written as text, fixes near paths, stops repeats.

**Reads pictures ↴**

Point it at a vision model for screenshots and diagrams.

**Reads the web, when you allow it ↴**

Turn on `web`. Each request asks first.

#### Easy to live with

**Talks first, works when asked ↴**

Say hello and it says hello. Your project opens only for real work.

**Chat or code ↴**

`ada --chat` for plain questions, no project tools.

**Easy to read answers ↴**

Headings, lists and highlighted code as it streams.

**See what it did ↴**

One line per tool call. The Done line gives time, tools and tokens.

**Keeps your place ↴**

Resize and the conversation redraws. Page Up or `/history` reads back.

**Status at a glance ↴**

With [Terminal](https://github.com/nathaneltitane/terminal)'s `ada` function: model, memory split, processor, server and session, live.

**Completes as you type ↴**

Tab completes commands. In the shell: options, models and folders.

**Stop any time ↴**

Ctrl+C stops the answer and keeps the conversation.

**Moves with you ↴**

`cd` to another folder starts a fresh session there.

**Picks only models you have ↴**

`/model` lists installed models and refuses typos.

**Pick up where you left off ↴**

Saved every step. `--resume` or `/resume`.

**Sessions that stay tidy ↴**

Last 100 kept, older ones to the Trash.

**Works in scripts too ↴**

`ada -p "..."` answers once. `--json-statistics` adds the numbers.

**Your settings, per run ↴**

Any setting as an option, `--save` keeps it. `/configuration` shows them all.

---

### Tested Hardware:

No NVIDIA card · no cloud · no subscription · runs on what you have.

No guesswork: we measured everything.

ADA was built and tested on a 2018 mini PC with 4 GB of graphics memory. The model doesn't fit on the card, so Ollama splits it between the card and the processor, and ADA still gets real work done.
Through [Vulkan](https://www.vulkan.org), [Ollama](https://github.com/ollama/ollama) runs on AMD, Intel or NVIDIA graphics: [CUDA](https://developer.nvidia.com/cuda-toolkit) cores are great, not a must.
Every change is tested on Python 3.10 to 3.14 and against a real model before release.

Another computer will differ: `ada -o` in the [Terminal](https://github.com/nathaneltitane/terminal) wrapper finds the fastest thread count, and with `-o context` the fastest context window, for your own computer.

| Component | Specification                                                                                                                                                                                                               |
| --------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Computer  | Intel NUC 8 [NUC8i7HVK · 2018]                                                                                                                                                                                              |
| Processor | Intel Core i7-8809G · 4 cores · 8 threads · 3.1 GHz                                                                                                                                                                         |
| Graphics  | AMD Radeon RX Vega M GH · 4 GB                                                                                                                                                                                              |
| Memory    | 32 GB · DDR4-2666 · dual channel [2 × 16 GB SODIMM]                                                                                                                                                                         |
| System    | [Debian](https://www.debian.org) 12 · [Ollama](https://github.com/ollama/ollama) 0.40.19 · [Vulkan](https://www.vulkan.org) 1.3.230 [[RADV](https://docs.mesa3d.org/drivers/radv.html) · [Mesa](https://mesa3d.org) 22.3.6] |
| Model     | [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) [`qwen3-coder:30b` · Q4_K_M] · 32768 token context                                                                                                                |
| Placement | 76% on the graphics card · 24% on the processor [34 of 49 layers on the card, chosen by Ollama] · 4 processor threads [one per core]                                                                                        |

2, 4 and 8 processor threads, compared on this computer: one thread per core came out ahead.

| Threads          | Model setup | Writing   | Whole answer | Result                      |
| ---------------- | ----------- | --------- | ------------ | --------------------------- |
| 4 [one per core] | 5.7 s       | 6.4 tok/s | 88.1 s       | **Fastest** · ADA's setting |
| 2                | 5.8 s       | 5.0 tok/s | 92.4 s       | Cores left idle             |
| 8                | 33.3 s      | 0.2 tok/s | 536.7 s      | Threads crowd the 4 cores   |

The processor also feeds the card.

Ollama leaves room on the card for the context.

| Layers on the card         | Free card memory | Reading        | Whole answer | Result                                       |
| -------------------------- | ---------------- | -------------- | ------------ | -------------------------------------------- |
| Ollama's choice · 34 of 49 | 1,105 MB         | 18 to 20 tok/s | 23 s         | Room left for the context · **ADA keeps it** |
| Forced 20                  | 86 MB            | 8.3 tok/s      | 33 s         | Card full · reading speed halved             |
| Forced 15                  | 156 MB           | 9.6 tok/s      | 28 s         | Card full · reading speed halved             |

Real coding work, run twice, same results.

The same tasks, run twice on the computer above: times shift a little from run to run, the answers don't.

| Task                 | Parameter      | Run 1   | Run 2   | Result                                               |
| -------------------- | -------------- | ------- | ------- | ---------------------------------------------------- |
| Find and fix a bug   | coding fixture | 116.8 s | 113.3 s | **Same one-line fix** · independent tests **passed** |
| Find the entry point | ADA's own code | 127.1 s | 103.6 s | **Right file and function**                          |
| Code navigation      | 3 questions    | 151.1 s | 160.5 s | **3 of 3 right** · symbol tool first                 |
| Small talk           | 8 prompts      |         |         | One or two sentences · **no tool calls**             |

Each fix measured before, during and after.

Vulkan makes each step faster, ADA takes fewer steps, and the two multiply. Each previous figure was taken right before its fix.

| Measurement           | Parameter                   | Previous build                             | Current build                                       | What changed?                                                                                             |
| --------------------- | --------------------------- | ------------------------------------------ | --------------------------------------------------- | --------------------------------------------------------------------------------------------------------- |
| Start                 | no preload                  | 342.5 s                                    | 68.7 s to ready                                     | Part of the model moved to the graphics card · **ADA loads it in the background at login**                |
| Login to first answer | `ada -c`                    | 122.4 s at 8 threads                       | 72.5 s at 4 threads                                 | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder         | `cd`                        | 55.1 s                                     | 0.4 s                                               | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused**  |
| Short chat            | `test` · `What can you do?` | 6.0 to 79.8 s · stray tool calls           | 0.13 s or less · no tool calls                      | Short chats are answered **without calling the model**                                                    |
| Consecutive chats     | 14 prompts                  | 84 tool calls                              | 4 tool calls                                        | Conversation comes first in the instructions · **project tools wait for real work**                       |
| Find and fix a bug    | run the named test          | 876.1 s · right fix · named test never run | 91.0 s · one line fixed · named test run and passed | **ADA carries the named test into the work and steers the model to it**                                   |
| Test suite            | every test                  | 193 tests                                  | 356 tests                                           | A test for **each fix and feature**                                                                       |

The model itself, with the current build.

| Measurement   | Parameter  | Previous build                                                   | Current build                                                                             | What changed?                                                                              |
| ------------- | ---------- | ---------------------------------------------------------------- | ----------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Start         | preload    | 68.7 s without it                                                | 1.1 s average to ready                                                                    | The login preload has the model ready **before you open ADA**                              |
| Reading speed | prompt     | 5 tok/s                                                          | about 51 tok/s                                                                            | Part of the model moved to the graphics card **through Vulkan**                            |
| Writing speed | answer     | 1.4 tok/s                                                        | about 6.5 tok/s                                                                           | Part of the model moved to the graphics card **through Vulkan** · 4 threads [one per core] |
| Start         | no preload | 7.8 s to start the model · 64.9 s to ready [3,299 prompt tokens] | 5.0 s to start the model · 70 s to ready [3,315 prompt tokens] · first answer 2.7 s later | 4 processor threads [one per core] · **the instructions grew by 16 tokens**                |

Preloaded at login to match your last session.

| Last session | Preloaded            | Ready    | First answer | Shared                       |
| ------------ | -------------------- | -------- | ------------ | ---------------------------- |
| Chat         | `ada --chat`         | 6 to 8 s | 8 to 10 s    | One request only             |
| Code         | `ada` in that folder | 70 s     | 73 s         | 3,309 of 3,332 tokens reused |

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
