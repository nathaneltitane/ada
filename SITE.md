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

**Web is off by default.** Turn on web access and each request asks first. Public sites only.

**Secrets stay hidden.** SSH and cloud keys, .env files and tokens are out of reach.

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
| Model     | [Qwen3.6 35B-A3B Coding](https://ollama.com/library/qwen3.6) [qwen3.6:35b-a3b-coding · Q4_K_M] · 32768 token context                                                                                                        |
| Placement | 42 of 42 layers on the graphics card [2.1 GB shared weights] · experts in system memory, locked [20.3 GB] · 4 processor threads [one per core]                                                                              |

3, 4 and 8 processor threads, compared on this computer: one thread per core came out ahead.

| Threads          | Writing code | Writing prose | Cached + 120 new | Result                      |
| ---------------- | ------------ | ------------- | ---------------- | --------------------------- |
| 4 [one per core] | {+9.5} tk/s  | {+7.6} tk/s   | {+4.0} s         | **Fastest** · ADA's setting |
| 3                | 8.7 tk/s     | 6.8 tk/s      | 4.4 s            | A core left idle            |
| 8                | {-0.7} tk/s  | {-0.5} tk/s   | {-11.9} s        | Threads crowd the 4 cores   |

From 758 to 441 seconds in five changes.

The seven live tasks below [A to G] end to end on the computer above after each change.

| Change                                                       | Layers on the card | Writing      | Whole run | What changed?                                                                                                                                   |
| ------------------------------------------------------------ | ------------------ | ------------ | --------- | ----------------------------------------------------------------------------------------------------------------------------------------------- |
| Qwen3.6 as downloaded                                        | {-1} of 42         | {-6.1} tk/s  | {-758} s  | Its vision part reserves 1.1 GB of the card before any layer                                                                                    |
| Vision part left out                                         | 27 of 42           | 7.4 tk/s     | 718 s     | ADA sends images only to its vision model · **ada is built text only**                                                                          |
| Card margin, copy threshold, cache points, card kept powered | {+42} of 42        | 11.4 tk/s    | 538 s     | 512 MB kept free instead of 1 GB · weights copied to the card only for reads of 500+ tokens · no power saving that moved the model off the card |
| Stray processes ended                                        | {+42} of 42        | 16.7 tk/s    | 470 s     | A leftover shell held a core for 9 days · **every test now starts with a sweep**                                                                |
| Memory lock                                                  | {+42} of 42        | {+19.5} tk/s | {+441} s  | File sync and indexing pushed unlocked weights out of memory: {-2,244} s and {-5} tk/s after hours of uptime · **locked they stay**             |

**As downloaded:**

> Qwen3.6 as Ollama ships it.\
> Its vision part takes 1.1 GB of the 4 GB card: 1 of 42 layers fits.

**No vision:**

> ADA's model is built without the vision part.\
> ADA sends images only to its vision model.\
> 27 of 42 layers fit.

**Card settings:**

> 512 MB of the card kept free instead of 1 GB.\
> Weights copied to the card only for reads of 500+ tokens.\
> The card stays powered when idle.\
> All 42 layers fit.

**No strays:**

> A stray is a process left running after its window or job closed.\
> One held a processor core for 9 days.\
> Every test now starts by ending strays.

**Memory lock:**

> The model stays locked in system memory.\
> File sync and indexing used to push it out after hours of uptime: {-2,244} s at {-5} tk/s.

### Results that speak

**Real coding work:**

> The same tasks run twice on the computer above.\
> Times shift a little from run to run; the answers don't.

| Task                        | Parameter       | Run 1   | Run 2   | Result                                              |
| --------------------------- | --------------- | ------- | ------- | --------------------------------------------------- |
| Find and fix a bug          | coding fixture  | 40.9 s  | 37.9 s  | **Same one-line fix** · independent tests {+passed} |
| Find the entry point        | StudWorx [C++]  | 37.8 s  | 37.3 s  | **Right file** · repository unchanged               |
| Navigate code               | 3 questions     | 109.3 s | 100.1 s | **3 of 3 right** · symbol tool first                |
| Read 8 files in one session | 8 questions     | 237.3 s | 236.7 s | **8 of 8 right** · each file read                   |
| Check Git status            | allowed command | 17.0 s  | 16.8 s  | Ran through the allow rule                          |
| Make small talk             | 8 prompts       |         |         | One or two sentences · **no tool calls**            |

**Each fix measured:**

> Vulkan makes each step faster and ADA takes fewer steps: the two multiply.\
> Each previous figure was taken right before its fix.

| Task                          | Parameter                   | Previous build                                | Current build                                          | What changed?                                                                                             |
| ----------------------------- | --------------------------- | --------------------------------------------- | ------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| Start the model               | preload off                 | {-342.5} s                                    | {+68.7} s ready                                        | Part of the model moved to the graphics card · **ADA loads it in the background at login**                |
| Log in and get a first answer | `ada -c`                    | {-122.4} s at 8 threads                       | {+72.5} s at 4 threads                                 | One thread per core: the processor also feeds the graphics card, so 8 threads **compete for its 4 cores** |
| Change folder                 | `cd`                        | {-55.1} s                                     | {+0.4} s                                               | ADA skips a second model load when nothing it sends has changed: 3,293 of 3,299 prompt tokens **reused**  |
| Chat briefly                  | "test" · "What can you do?" | {-6.0} → {-79.8} s · stray tool calls         | {+0.13} s or less · no tool calls                      | Short chats are answered **without calling the model**                                                    |
| Chat in a row                 | 14 prompts                  | {-84} tool calls                              | {+4} tool calls                                        | Conversation comes first in the instructions · **project tools wait for real work**                       |
| Find and fix a bug            | run the named test          | {-876.1} s · right fix · named test never run | {+91.0} s · one line fixed · named test run and passed | **ADA carries the named test into the work and steers the model to it**                                   |
| Run every test                | every test                  | {-193} tests                                  | {+396} tests                                           | A test for **each fix and feature**                                                                       |

**The model itself:**

> Measured with the current build.

| Task             | Parameter   | Previous build                                                | Current build                                                                               | What changed?                                                                           |
| ---------------- | ----------- | ------------------------------------------------------------- | ------------------------------------------------------------------------------------------- | --------------------------------------------------------------------------------------- |
| Start the model  | preload on  | {-68.7} s with preload off                                    | {+1.1} s ready [average]                                                                    | The login preload has the model ready **before you open ADA**                           |
| Read the prompt  | prompt      | {-5} tk/s                                                     | ≈ {+273} tk/s                                                                               | All 42 layers on the graphics card **through Vulkan** · experts locked in system memory |
| Write the answer | answer      | {-1.4} tk/s                                                   | ≈ {+19.5} tk/s                                                                              | All 42 layers on the card · draft heads write 2 tokens ahead · 4 threads [one per core] |
| Start the model  | preload off | {-7.8} s model start · **64.9** s ready [3,299 prompt tokens] | {+5.0} s model start · **70** s ready · {+2.7} s more to first answer [3,315 prompt tokens] | 4 processor threads [one per core] · **the instructions grew by 16 tokens**             |

**Preloaded at login:**

> Matched to your last session.\
> The newest saved session decides at 4 threads.\
> A mismatch waits behind the wrong preload: up to {-166} seconds.

| Last session | Preloaded            | Ready         | First answer   | Shared                          |
| ------------ | -------------------- | ------------- | -------------- | ------------------------------- |
| Chat         | `ada --chat`         | {+6} → {+8} s | {+8} → {+10} s | One request only                |
| Code         | `ada` in that folder | {+70} s       | {+73} s        | {+3,309} of 3,332 tokens reused |

## Install

[//]: # (install | violet | Install)

Needs Git, Python 3.10 or newer, [Bubblewrap](https://github.com/containers/bubblewrap) and [Ollama](https://ollama.com) on a Linux based system. The installer adds what's missing.

Install the latest release in one line, with Ollama and the default model if you don't have them:

```
curl -s -L get.ada-cli.run > ada-install && bash ada-install --server --model
```

Run `ada-install` again to upgrade; your settings stay. More in the [install details](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md#install-details).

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

Same options every time? Alias them in your .bashrc:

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

## Workflow

[//]: # (workflow | khaki | Workflow)

From your request to the answer: what ADA does at each step.

[//]: # (include diagram)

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
