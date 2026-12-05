# Site

## Meet

[//]: # (introduction | pink | Meet ADA)

Ask a question or ask for a change. ADA reads your code, edits files and runs tests, with a local model on your machine. No subscription.

Your code stays on your computer. No monthly fee, no cap, and it works offline once your model is downloaded.

Try it below: type a request or watch the session play.

## Overview

[//]: # (overview | cyan | Overview)

ADA works in your terminal. Talk to it like a colleague and keep going in the same conversation.

The model runs on your own computer: no account, no fee, nothing leaves your machine.

No powerful computer needed: ADA fits its work to your model.

You stay in charge: ADA asks before anything you haven't allowed.

## Hardware

[//]: # (hardware | orange | Hardware)

No NVIDIA, no problem: ADA runs through [Vulkan](https://www.vulkan.org) on a 2018 AMD chip with 4 GB of graphics memory. [CUDA](https://developer.nvidia.com/cuda-toolkit) cores are great, not a must. Through Vulkan, [Ollama](https://github.com/ollama/ollama) runs on AMD, Intel or NVIDIA graphics.

**No NVIDIA card · no cloud · no subscription · runs on what you have.**

## Privacy

[//]: # (privacy | yellow | Privacy)

ADA talks only to your [Ollama](https://ollama.com) server, on the same computer by default. No account, no telemetry, no cloud.

**Your code stays with you.** Prompts, files and answers never leave your system. Sessions and memory stay in your settings folder.

**Web is off by default.** Turn on `web` and each request asks first. Public sites only.

**Secrets stay hidden.** SSH and cloud keys, `.env` files and tokens are out of reach.

## Safety

[//]: # (safety | red | Safety)

ADA works on your project without risking the rest of your system.

**Commands run in a sandbox.** [Bubblewrap](https://github.com/containers/bubblewrap): no network, no home folder, a clean environment, and a read-only project unless you approve a write. Memory, processes and run time are capped. No Bubblewrap, no ADA.

**Your settings stay untouched.** Shell startup files, autostart entries and ADA's own settings are read-only.

**Nothing is deleted.** Removals go to the [trash](https://specifications.freedesktop.org/trash/latest/), so you can get them back.

**You approve what matters.** You see the exact edit, and only that edit is written. Text from the model, a file or a web page never counts as permission.

**Know the limits.** An approved command sees what's in your project. Check commands, and a cloned project's [AGENTS.md](https://agents.md), before you trust them.

Full list: the [security model](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/SECURITY.md).

## Tested

[//]: # (tested | blue | Tested)

Built and tested daily on a 2018 mini PC with 4 GB of graphics memory. The model doesn't fit on the card, so Ollama splits it with the processor, and ADA still gets real work done.

| Component | Specification |
|---|---|
| Computer | Intel NUC 8 [NUC8i7HVK · 2018] |
| Processor | Intel Core i7-8809G · 4 cores · 8 threads · 3.1 GHz |
| Graphics | AMD Radeon RX Vega M GH · 4 GB |
| Memory | 32 GB · DDR4-2666 · dual channel [2 × 16 GB SODIMM] |
| System | [Debian](https://www.debian.org) 12 · [Ollama](https://github.com/ollama/ollama) 0.40.19 · [Vulkan](https://www.vulkan.org) 1.3.230 [[RADV](https://docs.mesa3d.org/drivers/radv.html) · [Mesa](https://mesa3d.org) 22.3.6] |
| Model | [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) [`qwen3-coder:30b` · Q4_K_M] · 32768 token context |
| Placement | 76% on the graphics card · 24% on the processor [34 of 49 layers on the card, chosen by Ollama] · 4 processor threads, one per core |

ADA's own changes on that computer, each previous figure taken right before its fix.

**Vulkan makes each step faster · ADA takes fewer steps · the two multiply with no compromise.**

| Measurement | Parameter | Previous build | Current build | What changed? |
|---|---|---|---|---|
| Start | no preload | {-342.5} s | {+68.7} s to ready | Part of the model moved to the graphics card · **ADA loads it in the background at login** |
| Login to first answer | `ada -c` | {-122.4} s at 8 threads | {+72.5} s at 4 threads | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder | `cd` | {-55.1} s | {+0.4} s | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused** |
| Short chat | "test" · "What can you do?" | {-6.0} to {-79.8} s · stray tool calls | {+0.13} s or less · no tool calls | Short chats are answered **without calling the model** |
| Consecutive chats | 14 prompts | {-84} tool calls | {+4} tool calls | Conversation comes first in the instructions · **project tools wait for real work** |
| Find and fix a bug | run the named test | {-876.1} s · right fix · named test never run | {+91.0} s · one line fixed · named test run and passed | ADA carries the named test into the work and steers the model to it |
| Test suite | every test | {-193} tests | {+355} tests | A test for **each fix and feature** |

The model itself, on that computer with the current build.

| Measurement | Parameter | Previous build | Current build | What changed? |
|---|---|---|---|---|
| Start | preload | {-68.7} s without it | {+1.1} s average to ready | The login preload has the model ready **before you open ADA** |
| Reading speed | prompt | {-5} tokens per second | about {+51} tokens per second | Part of the model moved to the graphics card **through Vulkan** |
| Writing speed | answer | {-1.4} tokens per second | about {+6.5} tokens per second | Part of the model moved to the graphics card **through Vulkan** · 4 threads, one per core |
| Start | no preload | {-7.8} s to start the model · 64.9 s to ready [3,299 prompt tokens] | {+5.0} s to start the model · 70 s to ready [3,315 prompt tokens] · first answer {+2.7} s later | 4 processor threads, one per core · the instructions grew by 16 tokens |

**Why this computer runs ADA the way it does.**

The model is far bigger than the 4 GB card, so every answer is shared work: the card reads the prompt, the processor and its memory carry the rest. Each setting below was measured on this computer, not guessed.

**Threads: 4, one per core.**

The i7-8809G has 4 cores with 2 threads each. The processor also feeds the graphics card, so 8 threads put two workers on each core and they wait on each other. Measured with `ada -o`, the Terminal wrapper's thread trials, two rounds each:

| Threads | Model setup | Reading | Writing | First answer | Whole answer |
|---|---|---|---|---|---|
| 4 | {+5.7} s | 50.7 tokens per second | {+6.4} tokens per second | 70.9 s | {+88.1} s |
| 2 | 5.8 s | 51.3 tokens per second | 5.0 tokens per second | 70.3 s | 92.4 s |
| 8 | {-33.3} s | 43.9 tokens per second | {-0.2} tokens per second | {-108.5} s | {-536.7} s |

Reading happens mostly on the card, so it barely moves. Writing runs through the processor part, one token at a time: 2 threads leave cores idle, 8 crowd them.

**Placement: Ollama decides.**

Ollama sizes the layers on the card to leave room for the context and its working buffers. Here it puts 34 of 49 layers on the card and keeps about 1.1 GB free. Forcing a layer count skips that sizing:

| Layers on the card | Free card memory | Reading | Writing | Whole answer |
|---|---|---|---|---|
| Automatic · 34 of 49 | {+1,105} MB | {+18} to {+20} tokens per second | {+7.0} tokens per second | {+23} s |
| Forced 20 | {-86} MB | {-8.3} tokens per second | 4.7 tokens per second | {-33} s |
| Forced 15 | {-156} MB | {-9.6} tokens per second | 5.2 tokens per second | 28 s |

A forced count filled the card almost to the last megabyte and halved reading speed, even with fewer layers. ADA sends no layer count and has no setting for one: on a small card, Ollama's own choice is the fast one.

**Memory: dual channel.**

The layers left on the processor are read from system memory for every written token. Two 16 GB modules in dual channel double that bandwidth, and writing speed follows it.

**Results with all of it in place.**

| Check | Run 1 | Run 2 | Result |
|---|---|---|---|
| Find and fix a bug | 116.8 s · 4 tools | 113.3 s · 5 tools | The same one-line fix · independent tests passed |
| Find the entry point | 127.1 s | 103.6 s | Right file and function |
| Code navigation · 3 questions | 151.1 s | 160.5 s | {+3} of 3 right |
| Small talk · 8 prompts | — | — | One or two sentences · {+no} tool calls |

Another computer will differ: run `ada -o` from the Terminal wrapper to measure your own.

**Login preload follows your last session.**

**What?**

Last used chat? Chat is preloaded.

Code? Your folder is.

**Why?**

A matching preload is shared with the terminal you open.

At 4 threads:

| Session | Parameter | Ready | First answer | Shared |
|---|---|---|---|---|
| Chat | `ada --chat` | {+6} to {+8} s | {+8} to {+10} s | Chat start · **one request only** |
| Code | `ada` | {+70} s | {+73} s | **3,309 of 3,332 tokens** reused |

A mismatch waits behind the wrong preload.

Up to {-166} seconds at 8 threads.

**How?**

The login service runs `ada --preload`.

The newest saved session decides: a chat loads chat, a folder loads that folder.

No sessions? The first trusted folder.

## Install

[//]: # (install | violet | Install)

Needs Python 3.10 or newer, Git, [Bubblewrap](https://github.com/containers/bubblewrap) and [Ollama](https://ollama.com) on a Linux based system. The installer adds what's missing.

[Download a release](https://github.com/nathaneltitane/ada/releases) and run:

```
bash install
```

Or clone it:

```
git clone https://github.com/nathaneltitane/ada.git
bash ada/install
```

Add `--ollama` and `--model` to set up Ollama and the default model:

```
bash install --ollama --model
```

Upgrades keep your settings. More in the [install details](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md#install-details).

## Use

[//]: # (use | lavender | Use)

Open a terminal in your project and start ADA. Asked to trust the folder? Check the path first.

```
ada
```

Try "Where does this project read its settings?" or "Update the help text and run the tests."

Just chatting? No project tools:

```
ada --chat
```

Same options every time? Alias them in your `.bashrc`:

```
alias ada='ada --think'
```

With [Terminal](https://github.com/nathaneltitane/terminal)'s `ada` function, `ada` chats and `ada -c` codes: `alias ada='ada -c'` opens code directly.

`/help` in ADA, `man ada`, or the [usage guide](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md).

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
