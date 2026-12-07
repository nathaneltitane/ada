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

No NVIDIA card · no cloud · no subscription · runs on what you have.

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

No guesswork: we measured everything.

ADA was built and tested on a 2018 mini PC with 4 GB of graphics memory. The model doesn't fit on the card, so Ollama splits it between the card and the processor, and ADA still gets real work done.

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

| Threads          | Model setup | Writing      | Whole answer | Result                      |
| ---------------- | ----------- | ------------ | ------------ | --------------------------- |
| 4 [one per core] | {+5.7} s    | {+6.4} tok/s | {+88.1} s    | **Fastest** · ADA's setting |
| 2                | 5.8 s       | 5.0 tok/s    | 92.4 s       | Cores left idle             |
| 8                | {-33.3} s   | {-0.2} tok/s | {-536.7} s   | Threads crowd the 4 cores   |

The processor also feeds the card.

Ollama leaves room on the card for the context.

| Layers on the card         | Free card memory | Reading             | Whole answer | Result                                       |
| -------------------------- | ---------------- | ------------------- | ------------ | -------------------------------------------- |
| Ollama's choice · 34 of 49 | {+1,105} MB      | {+18} → {+20} tok/s | {+23} s      | Room left for the context · **ADA keeps it** |
| Forced 20                  | {-86} MB         | {-8.3} tok/s        | {-33} s      | Card full · reading speed halved             |
| Forced 15                  | {-156} MB        | {-9.6} tok/s        | 28 s         | Card full · reading speed halved             |

Real coding work, run twice, same results.

The same tasks, run twice on the computer above: times shift a little from run to run, the answers don't.

| Task                 | Parameter      | Run 1   | Run 2   | Result                                              |
| -------------------- | -------------- | ------- | ------- | --------------------------------------------------- |
| Find and fix a bug   | coding fixture | 116.8 s | 113.3 s | **Same one-line fix** · independent tests {+passed} |
| Find the entry point | ADA's own code | 127.1 s | 103.6 s | **Right file and function**                         |
| Navigate code        | 3 questions    | 151.1 s | 160.5 s | **3 of 3 right** · symbol tool first                |
| Make small talk      | 8 prompts      |         |         | One or two sentences · **no tool calls**            |

Each fix measured before, during and after.

Vulkan makes each step faster, ADA takes fewer steps, and the two multiply. Each previous figure was taken right before its fix.

| Task                          | Parameter                   | Previous build                                | Current build                                          | What changed?                                                                                             |
| ----------------------------- | --------------------------- | --------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| Start the model               | preload off                 | {-342.5} s                                    | {+68.7} s ready                                        | Part of the model moved to the graphics card · **ADA loads it in the background at login**                |
| Log in and get a first answer | `ada -c`                    | {-122.4} s at 8 threads                       | {+72.5} s at 4 threads                                 | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder                 | `cd`                        | {-55.1} s                                     | {+0.4} s                                               | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused**  |
| Chat briefly                  | `test` · `What can you do?` | {-6.0} → {-79.8} s · stray tool calls         | {+0.13} s or less · no tool calls                      | Short chats are answered **without calling the model**                                                    |
| Chat in a row                 | 14 prompts                  | {-84} tool calls                              | {+4} tool calls                                        | Conversation comes first in the instructions · **project tools wait for real work**                       |
| Find and fix a bug            | run the named test          | {-876.1} s · right fix · named test never run | {+91.0} s · one line fixed · named test run and passed | **ADA carries the named test into the work and steers the model to it**                                   |
| Run every test                | every test                  | {-193} tests                                  | {+356} tests                                           | A test for **each fix and feature**                                                                       |

The model itself, with the current build.

| Task             | Parameter   | Previous build                                                | Current build                                                                               | What changed?                                                                              |
| ---------------- | ----------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------ |
| Start the model  | preload on  | {-68.7} s with preload off                                    | {+1.1} s ready [average]                                                                    | The login preload has the model ready **before you open ADA**                              |
| Read the prompt  | prompt      | {-5} tok/s                                                    | ≈ {+51} tok/s                                                                               | Part of the model moved to the graphics card **through Vulkan**                            |
| Write the answer | answer      | {-1.4} tok/s                                                  | ≈ {+6.5} tok/s                                                                              | Part of the model moved to the graphics card **through Vulkan** · 4 threads [one per core] |
| Start the model  | preload off | {-7.8} s model start · **64.9** s ready [3,299 prompt tokens] | {+5.0} s model start · **70** s ready · {+2.7} s more to first answer [3,315 prompt tokens] | 4 processor threads [one per core] · **the instructions grew by 16 tokens**                |

Preloaded at login to match your last session.

| Last session | Preloaded            | Ready         | First answer   | Shared                          |
| ------------ | -------------------- | ------------- | -------------- | ------------------------------- |
| Chat         | `ada --chat`         | {+6} → {+8} s | {+8} → {+10} s | One request only                |
| Code         | `ada` in that folder | {+70} s       | {+73} s        | {+3,309} of 3,332 tokens reused |

The newest saved session decides, at 4 threads. A mismatch waits behind the wrong preload: up to {-166} seconds.

## Install

[//]: # (install | violet | Install)

Needs Git, Python 3.10 or newer, [Bubblewrap](https://github.com/containers/bubblewrap) and [Ollama](https://ollama.com) on a Linux based system. The installer adds what's missing.

Install the latest release in one line:

```
curl -s -L get.ada-cli.run > ada-install && bash ada-install
```

Or [download a release](https://github.com/nathaneltitane/ada/releases), unpack it and run the installer from its folder:

```
tar -xzf ada-*.tar.gz
cd ada-*/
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

Try `Where does this project read its settings?` or `Update the help text and run the tests.`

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

## Reference

[//]: # (reference | mint | Reference)

Every command, option, setting and tool, in one search.

[//]: # (include reference)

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
