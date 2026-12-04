<p align="center"><img src="https://raw.githubusercontent.com/nathaneltitane/ada/main/resources/logo/logo-github.svg" alt="ADA"><br><b>Local Autonomous Development Agent</b><br>YOUR CODE, YOUR MACHINE.</p>

---

[![Donate](https://img.shields.io/badge/Paypal-2f343f.svg?style=for-the-badge&logo=paypal&label=Donate)](https://www.paypal.com/donate?hosted_button_id=ZW3CDCANHJCWJ)<br>
Show your appreciation with a PayPal donation!

---

[![Star](https://img.shields.io/github/stars/nathaneltitane/ada.svg?style=for-the-badge&logo=github&label=Star&color=2f343f)](https://github.com/nathaneltitane/ada)<br>
Useful? Star the repository - it helps others find it.

---

### Welcome to [ADA](https://github.com/nathaneltitane/ada)

ADA is an autonomous coding agent for the terminal that runs on a local [Ollama](https://ollama.com) model, so your code never leaves your machine. No subscription, no account, and it runs well on low to mid tier hardware - tested with [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) (`qwen3-coder:30b`).
It plans the work, then searches, edits, runs and checks your project on its own in a sandbox, and asks before anything risky - news in 'NOTICE.md'.

---

### TL:DR

**Install ↴**

Download the [latest release](https://github.com/nathaneltitane/ada/releases/latest), unpack it and run `bash install` from that folder. Releases are listed in [RELEASES.md](RELEASES.md). You can also get the repository and run the installer:

```
git clone https://github.com/nathaneltitane/ada.git
```

```
bash ada/install
```

Running the installer again upgrades ADA and keeps your settings. Add `--dry-run` (`-d`) to see the steps first, or `--help` (`-h`) to list the options.

If you need Ollama, add `--ollama` (`-o`) to install it. Add `--model` (`-m`) to download the default model, `qwen3-coder:30b`, if it's missing. You can do both in one go:

```
bash ada/install --ollama --model
```

To remove ADA and keep your settings and sessions, run the installer with `--uninstall` (`-u`). Add `--purge` (`-p`) alongside `--uninstall` to move your settings, sessions, logs and backups to the Trash too.

To install under another home directory, set `ADA_INSTALL_HOME` to its path.

**Use ↴**

Start it inside the project directory you want to work on:

```
ada
```

Options shape a run, such as a chat without project tools, thinking first, or one request for a script:

```
ada --chat
ada --think
ada -p "Where does this project read its settings?"
```

To start the same way every time, put the options in an alias in your `.bashrc`:

```
alias ada='ada --think'
```

With the `ada` function from [Terminal](https://github.com/nathaneltitane/terminal), `ada` chats and `ada -c` codes, so `alias ada='ada -c'` opens the coding agent directly.

**Learn ↴**

Type `/help` once it runs, open the manual with `man ada`, or read the [usage reference](resources/documentation/USAGE.md).

---

### What It Does:

**Works on its own, step by step ↴**

Ask for a change and ADA looks around your project, makes a short plan, edits the files, runs your checks and tells you what it did. For longer jobs you can watch it tick items off its list.

**Talks first, works when asked ↴**

Say hello or ask a question and ADA just answers. It only opens your project when you ask for real work, so small talk stays quick.

**Thinks it through ↴**

With a reasoning model, ADA keeps its thinking for the whole request, so it does not lose the thread between steps, and lets it go at the next request to save room.

**Checks its own work ↴**

After changing code, ADA runs your tests before it says it is done. If it skips them, it tells you plainly that the change was not checked.

**Edits that land ↴**

Small slips like tabs instead of spaces do not break an edit, and several changes to one file go in together or not at all, never half done.

**Knows when to stop ↴**

ADA takes at most 50 steps per request, then reports what it did and what is left. It stops trying something that failed three times, and a run with no one to approve stops when it needs a yes.

**Asks before anything risky ↴**

Reading is free, but writing, running commands and committing follow rules you set. You see the exact change before you say yes, and that exact change is what gets written. You can open the whole diff, or fix the change in your own editor first and have your version written instead.

**Yes, no or always ↴**

Every question that needs your permission offers yes, no or always. Yes counts this once, always keeps the answer for good. A new folder works the same way: yes trusts it until ADA exits, always keeps it trusted.

**Nothing gets deleted ↴**

ADA can never erase files. When something has to go, it moves it to the Trash and asks you first, so you can always get it back. Commands that would quietly wipe a file count as deleting too.

**Keeps its hands off its own rules ↴**

ADA cannot change its own settings, your shell startup files or other tools' settings, even inside a folder you trust.

**Runs commands in a box ↴**

Commands run in a sandbox that only sees your project, with limits on memory and processes, so one runaway build cannot freeze your machine. They can use the tools you installed in your home folder, like Node or Rust, but cannot change them or see anything else there. Git and other tools still know your name.

**Internet only when you say so ↴**

Commands have no internet. When one needs it, for example to install a package, ADA asks you first. Answering always keeps that exact command for good, after a second yes.

**Knows its way around your code ↴**

ADA keeps an index of your project, so it can jump to where something is defined, find every place it is used and start each session with a short map of the files that matter most. It skips what your `.gitignore` files leave out, the same way Git does.

**Strict or lenient ↴**

Strict, the default, takes paths exactly as written and only maps real projects. Lenient fixes paths that are almost right and maps any folder, your home too. Pick one with `--mode`.

**Sharper search ↴**

Searches show the lines around each match, can list just the files or count matches, and get faster when ripgrep is installed.

**More from Git ↴**

ADA can look at a past commit, see who changed a line, compare against another branch and read a file's history with its changes.

**Command lines that make sense ↴**

ADA can run a whole command line with pipes in one go, after one question. A folder it moves into stays put for the next command, and errors show apart from the normal output.

**Long jobs in the background ↴**

Builds, servers and test runs can keep going in the background while ADA carries on, and it checks on them when it needs to.

**Helpers for big searches ↴**

A wide search can go to a helper that works in its own space and comes back with a short report, so the main conversation stays clear.

**It asks when it should ↴**

When only you can decide, ADA stops and asks, with numbered answers to pick from, instead of guessing.

**Follows your project's notes ↴**

ADA reads the `AGENTS.md` (or `CLAUDE.md`) notes of your project, and the ones in each folder it walks into.

**It remembers your rules ↴**

Tell ADA how you like things done once, and it keeps that rule for every later session. Type `/memory` to see them.

**A long memory on a small budget ↴**

A local model can only keep so much in mind. ADA measures exactly how full that space is, and when old results have to go, it keeps a one-line note of what each one said, such as the file, the line or the test result.

**Fits your model ↴**

ADA asks Ollama how much your model can keep in mind and sizes its work to match, so you do not have to look it up. It runs well on low to mid tier hardware: it is tested every day with [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) on a 2018 computer with 4 GB of graphics memory.

**Ready when you are ↴**

ADA loads your model in the background when you log in, for the kind of session you used last, chat or code, so it is ready in about a second when you open it. Changing folders does not make the model read everything again, and `/unload` frees its memory when you need it for something else.

**Steady with slow local models ↴**

ADA retries when Ollama hiccups, catches tool calls the model wrote as plain text, tells the model when its request was malformed, points it to the right file when it gets a path slightly wrong and stops repeating a call that keeps failing.

**Finds mistakes without running code ↴**

When a language server is installed, ADA asks it for errors and warnings in a file before it reports back.

**Easy to read answers ↴**

Answers show headings, bold text, lists and code blocks with colors for keywords, text and comments, right in the terminal.

**See what it did ↴**

Each tool call shows on its own line with the tool and what it works on. After each answer, the Done line gives the time, the tools used and the tokens written, and `/statistics` and `/context` show more.

**Keeps your place ↴**

Resize, maximize or tile the window and the conversation is drawn again at the new size, with the line you were typing where you left it. Page Up or `/history` opens the whole conversation in a pager, and `q` brings you back.

**Status at a glance ↴**

With the `ada` function from [Terminal](https://github.com/nathaneltitane/terminal), panels above the conversation show the model, its context, how its memory splits between processor and graphics card, the processor's load and temperature, system memory, the server and the session. The session line shows what ADA is doing right now, with a running time.

**Completes as you type ↴**

Tab completes slash commands, and `/` then Tab lists them all. With the `ada` function, Tab after `ada` in the shell completes its options, your installed models and folders.

**Stop any time ↴**

Ctrl+C stops the answer in progress and keeps the conversation so far. At start, it skips the wait for the model, which keeps loading in the background.

**Moves with you ↴**

Type `cd` or `/cd` and a folder to carry on somewhere else. ADA starts a fresh session there and asks before working in a folder you have not trusted yet.

**Chat or code ↴**

`ada --chat` is a plain conversation, with no project tools. Use it for questions that have nothing to do with your files.

**Picks only models you have ↴**

Switching models with `/model` lists the ones Ollama has installed and refuses a name it does not know, so a typo never ends in a failed request.

**Pick up where you left off ↴**

ADA saves after every step. `ada --resume` or `/resume` opens your last session again, and `/sessions` lists the others of the folder.

**Sessions that stay tidy ↴**

ADA keeps your last 100 sessions and sends older ones to the Trash, and lists them quickly from a small index instead of opening every file.

**Works in scripts too ↴**

`ada -p "..."` answers once and exits, and `--json-statistics` adds a line of numbers for scripts to read, such as steps, tokens and whether the change was checked.

**Your settings, per run ↴**

Every setting is also an option for a single run, such as `--context` or `--temperature`, and `--save` keeps them. `--think` lets a reasoning model think first, `--verbosity` sets how much tool output you see, and `/configuration` shows every setting and where its file is.

**Reads pictures ↴**

Point ADA at a vision model and it can describe screenshots and diagrams in your project.

**Reads the web, when you allow it ↴**

Turn on `web` and ADA can search and read public pages, asking you each time. It stays off until you do.

---

### Note:

ADA needs Python 3.10 or newer, Git, Ollama and [Bubblewrap](https://github.com/containers/bubblewrap), the sandbox that every command it runs for you goes through. The installer adds the missing ones, and `--ollama` installs Ollama.

Every change to ADA is tested on Python 3.10 to 3.14 and against a real small model before it is released.

---

### Tested Hardware:

No NVIDIA, no problem: ADA runs through [Vulkan](https://www.vulkan.org) on a 2018 AMD chip with 4 GB of graphics memory. [CUDA](https://developer.nvidia.com/cuda-toolkit) cores are great, but they are not a must to get work done with local models. Through Vulkan, [Ollama](https://github.com/ollama/ollama) runs on AMD, Intel or NVIDIA graphics: it runs on any graphics card.

**No NVIDIA card · no cloud · no subscription · runs on what you have.**

ADA is built and tested every day on a small computer from 2018 with 4 GB of graphics memory. The model does not fit on the graphics card, so Ollama splits it between the card and the processor, and ADA still finishes real work.

| Component | Specification |
|---|---|
| Computer | Intel NUC 8 [NUC8i7HVK · 2018] |
| Processor | Intel Core i7-8809G · 4 cores · 8 threads · 3.1 GHz |
| Graphics | AMD Radeon RX Vega M GH · 4 GB |
| Memory | 32 GB · DDR4-2666 · dual channel [2 × 16 GB SODIMM] |
| System | [Debian](https://www.debian.org) 12 · [Ollama](https://github.com/ollama/ollama) 0.40.19 · [Vulkan](https://www.vulkan.org) 1.3.230 [[RADV](https://docs.mesa3d.org/drivers/radv.html) · [Mesa](https://mesa3d.org) 22.3.6] |
| Model | [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) [`qwen3-coder:30b` · Q4_K_M] · 32768 token context |
| Placement | 68% on the graphics card · 32% on the processor [25 to 27 of 49 layers on the card] · 4 processor threads, one per core |

ADA's own changes on that computer. Each previous figure was taken just before its fix.

**Vulkan makes each step faster · ADA takes fewer steps · the two multiply with no compromise.**

| Measurement | Parameter | Previous build | Current build | What changed? |
|---|---|---|---|---|
| Start | no preload | 342.5 s | 68.7 s to ready | Part of the model moved to the graphics card · **ADA loads it in the background at login** |
| Login to first answer | `ada -c` | 122.4 s at 8 threads | 72.5 s at 4 threads | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder | `cd` | 55.1 s | 0.4 s | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused** |
| Short chat | "test" · "What can you do?" | 6.0 to 79.8 s · stray tool calls | 0.13 s or less · no tool calls | Short chats are answered **without calling the model** |
| Chat prompts in a row | 14 prompts | 84 tool calls | 4 tool calls | Conversation comes first in the instructions · **project tools wait for real work** |
| Find and fix a bug | run the named test | 876.1 s · right fix · named test never run | 91.0 s · one line fixed · named test run and passed | ADA carries the named test into the work and steers the model to it |
| Test suite | every test | 193 tests | 355 tests | A test for **each fix and feature** |

The model itself, on that computer with the current build.

| Measurement | Parameter | Previous build | Current build | What changed? |
|---|---|---|---|---|
| Start | preload | 68.7 s without it | 1.1 s average to ready | The login preload has the model ready **before you open ADA** |
| Reading speed | prompt | 5 tokens per second | about 51 tokens per second | Part of the model moved to the graphics card **through Vulkan** |
| Writing speed | answer | 1.4 tokens per second | about 3.7 tokens per second | Part of the model moved to the graphics card **through Vulkan** |
| Start | no preload | 7.8 s to start the model · 64.9 s to ready [3,299 prompt tokens] | 5.0 s to start the model · 70 s to ready [3,315 prompt tokens] · first answer 2.7 s later | 4 processor threads, one per core · the instructions grew by 16 tokens |

**Login preload follows your last session.**

**What:** the login preload loads the profile you used last. If your newest session was a chat, it preloads chat; otherwise it preloads the folder of your latest session, for code.

**Why:** a matching preload is shared with the terminal you open. At 4 threads that means:

| Opened after a matching preload | Parameter | Ready | First answer | What it shares |
|---|---|---|---|---|
| Chat | `ada --chat` | 6 to 8 s | 8 to 10 s | The login preload's chat start · **one request instead of two** |
| Code | `ada` | 70 s | 73 s | The 3,315-token start · the first question **reuses 3,309 of 3,332 tokens** |

A mismatch costs a lot: a chat terminal after a code preload waited behind it, 134 to 166 s to the first answer at 8 threads.

**How:** the login service runs `ada --preload`. ADA looks at the newest saved session: a chat preloads the chat profile, a folder preloads that folder. Runs with `--no-session` save nothing, so they don't count. With no sessions at all, it takes the first trusted folder, then the current folder.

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
