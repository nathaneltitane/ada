# Site

## Meet

[//]: # (introduction | pink | Meet ADA)

Open ADA in your project to ask a question or ask for a change. It can read the code, edit files and run tests with a local model on your machine, with no subscription to pay.

ADA is a helper for people who write code. You ask in plain words, and it looks through your project, makes the change and checks that it works.

Why use it? Your code stays on your computer: private work **stays private**. There is no monthly fee and no cap on how much you ask, and it keeps working without an internet connection, once your model is downloaded.

Try it below: type a request or watch the session play.

## Overview

[//]: # (overview | cyan | Overview)

ADA works in your terminal, the text window you already use for your projects. You talk to it like you would to a colleague, and keep going in the same conversation.

It thinks with a model that runs on your own computer. Your code never leaves your machine, and there is no account or monthly fee.

You don't need a powerful computer: ADA fits its work to the model you have, so older and everyday machines get the job done.

You stay in charge. ADA asks before it does something you haven't allowed, and you decide what it may do on its own.

## Hardware

[//]: # (hardware | orange | Hardware)

No NVIDIA, no problem: ADA runs through [Vulkan](https://www.vulkan.org) on a 2018 AMD chip with 4 GB of graphics memory. [CUDA](https://developer.nvidia.com/cuda-toolkit) cores are great, but they are not a must to get work done with local models. Through Vulkan, [Ollama](https://github.com/ollama/ollama) runs on AMD, Intel or NVIDIA graphics: it runs on any graphics card.

**No NVIDIA card · no cloud · no subscription · runs on what you have.**

## Privacy

[//]: # (privacy | yellow | Privacy)

ADA runs on your computer and talks only to the [Ollama](https://ollama.com) server you set, which runs on the same computer by default. It has no account, no telemetry and no cloud service.

**Your code stays with you.** Your prompts, your files and the model's answers never leave your system. Sessions, statistics and memory are saved in your settings folder, and only you can read them.

**Web access is off by default.** Fetching pages and searching only work after you turn on `web`, and every request asks you first. ADA reaches only public websites. Your local network and Ollama can't be reached from the web tools.

**Secrets stay hidden.** SSH and cloud keys, `.env` files, credentials and tokens can't be read by ADA's tools, and they're hidden inside the sandbox.

## Safety

[//]: # (safety | red | Safety)

ADA works on your project without putting the rest of your system at risk.

**Commands run in a sandbox.** [Bubblewrap](https://github.com/containers/bubblewrap) runs each command without network access, without your home folder and with a clean environment. The project folder can be read but not changed unless you approve a run that can write. Memory, process count and run time are limited. If Bubblewrap is missing, ADA won't start.

**Your settings stay untouched.** Shell startup files, autostart entries and ADA's own settings can be read but never changed.

**Nothing is deleted.** Removal commands are always refused. Files that ADA removes go to the [trash](https://specifications.freedesktop.org/trash/latest/), so you can get them back.

**You approve what matters.** Edits, writable runs and anything that discards changes all ask you first. The edit you approve is the edit that gets made: if the file changed in the meantime, ADA refuses it. A project folder's settings can only make the rules stricter. Text from the model, a file or a web page never counts as permission.

**Know the limits.** Anything an approved command can read in your project, it can see. Check each command before you approve it, and read a cloned project's [AGENTS.md](https://agents.md) before you trust its folder.

Read the [security model](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/SECURITY.md) for the full list of boundaries and known limitations.

## Tested

[//]: # (tested | blue | Tested)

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
| Start | no preload | {-342.5} s | {+68.7} s to ready | Part of the model moved to the graphics card · **ADA loads it in the background at login** |
| Login to first answer | `ada -c` | {-122.4} s at 8 threads | {+72.5} s at 4 threads | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder | `cd` | {-55.1} s | {+0.4} s | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused** |
| Short chat | "test" · "What can you do?" | {-6.0} to {-79.8} s · stray tool calls | {+0.13} s or less · no tool calls | Short chats are answered **without calling the model** |
| Chat prompts in a row | 14 prompts | {-84} tool calls | {+4} tool calls | Conversation comes first in the instructions · **project tools wait for real work** |
| Find and fix a bug | run the named test | {-876.1} s · right fix · named test never run | {+91.0} s · one line fixed · named test run and passed | ADA carries the named test into the work and steers the model to it |
| Test suite | every test | {-193} tests | {+355} tests | A test for **each fix and feature** |

The model itself, on that computer with the current build.

| Measurement | Parameter | Previous build | Current build | What changed? |
|---|---|---|---|---|
| Start | preload | {-68.7} s without it | {+1.1} s average to ready | The login preload has the model ready **before you open ADA** |
| Reading speed | prompt | {-5} tokens per second | about {+51} tokens per second | Part of the model moved to the graphics card **through Vulkan** |
| Writing speed | answer | {-1.4} tokens per second | about {+3.7} tokens per second | Part of the model moved to the graphics card **through Vulkan** |
| Start | no preload | {-7.8} s to start the model · 64.9 s to ready [3,299 prompt tokens] | {+5.0} s to start the model · 70 s to ready [3,315 prompt tokens] · first answer {+2.7} s later | 4 processor threads, one per core · the instructions grew by 16 tokens |

**Login preload follows your last session.**

**What:** the login preload loads the profile you used last. If your newest session was a chat, it preloads chat; otherwise it preloads the folder of your latest session, for code.

**Why:** a matching preload is shared with the terminal you open. At 4 threads that means:

| Opened after a matching preload | Parameter | Ready | First answer | What it shares |
|---|---|---|---|---|
| Chat | `ada --chat` | {+6} to {+8} s | {+8} to {+10} s | The login preload's chat start · **one request instead of two** |
| Code | `ada` | {+70} s | {+73} s | The 3,315-token start · the first question **reuses 3,309 of 3,332 tokens** |

A mismatch costs a lot: a chat terminal after a code preload waited behind it, {-134} to {-166} s to the first answer at 8 threads.

**How:** the login service runs `ada --preload`. ADA looks at the newest saved session: a chat preloads the chat profile, a folder preloads that folder. Runs with `--no-session` save nothing, so they don't count. With no sessions at all, it takes the first trusted folder, then the current folder.

## Install

[//]: # (install | violet | Install)

You’ll need Python 3.10 or newer, Git, [Bubblewrap](https://github.com/containers/bubblewrap) and [Ollama](https://ollama.com) on a Linux based system. The installer adds missing requirements, and can set up Ollama and its default model for you.

[Download a release](https://github.com/nathaneltitane/ada/releases) and run the installer from the unpacked folder.

```
bash install
```

Or clone the repository and run the installer.

```
git clone https://github.com/nathaneltitane/ada.git
bash ada/install
```

Add `--ollama` to install Ollama and `--model` to download the default model.

```
bash install --ollama --model
```

The installer adds ADA and its manual to your home directory and keeps your existing settings. See the [install details](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md#install-details) for upgrades and removal.

## Use

[//]: # (use | lavender | Use)

Open a terminal in your project folder and start ADA. If ADA asks whether you trust the folder, review the path before continuing.

```
ada
```

Try asking “Where does this project read its settings?” or “Update the help text and run the tests.” Use chat mode for a conversation without project tools.

```
ada --chat
```

To start the same way every time, put the options in an alias in your `.bashrc`:

```
alias ada='ada --think'
```

With the `ada` function from [Terminal](https://github.com/nathaneltitane/terminal), `ada` chats and `ada -c` codes, so `alias ada='ada -c'` opens the coding agent directly.

Type `/help` in ADA, open the manual with `man ada`, or read the [usage guide](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md).

## Features

[//]: # (features | tan | Features)

Explore code, make changes and pick up where you left off.

[//]: # (include features)

## News

[//]: # (news | green | News)

Read the latest changes to ADA.

[//]: # (include notices)

[Read the full notices](https://github.com/nathaneltitane/ada/blob/main/NOTICE.md).

## Credits

[//]: # (credits | none | Credits)

ADA is written in [Python](https://www.python.org), uses [Ollama](https://ollama.com) and runs project commands in a [Bubblewrap](https://github.com/containers/bubblewrap) sandbox.

ADA is released under the [GNU General Public License version 3](https://github.com/nathaneltitane/ada/blob/main/LICENSE.md).

ADA is related to [Terminal](https://github.com/nathaneltitane/terminal) and [Frobulator](https://github.com/nathaneltitane/frobulator).

Linux is a registered trademark of Linus Torvalds, who does not sponsor, authorize or endorse this project.
