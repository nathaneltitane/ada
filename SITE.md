# Site

## Overview

[//]: # (overview | lavender | OVERVIEW)

Open ADA in your project to ask a question or ask for a change. It can read the code, edit files and run tests with a local model on your machine, with no subscription to pay.

- **Work in your terminal.** Ask about an unfamiliar file or work through a change in the same session.
- **Run a local model.** Pick a model installed in Ollama. No subscription, no account and no cloud service in between.
- **Run on the hardware you have.** ADA sizes its work to your model, so it runs well on low to mid tier computers. Tested with Qwen3 Coder 30B on a 2018 Intel NUC with 4 GB of graphics memory and 32 GB of RAM.
- **Stay in control.** Set approval rules for your workspace and review actions that ask for permission.

## Tested

[//]: # (tested | lavender | TESTED)

ADA is built and tested every day on a small computer from 2018 with 4 GB of graphics memory. The model does not fit on the graphics card, so Ollama splits it between the card and the processor, and ADA still finishes real work.

| Part | Specification |
|---|---|
| Computer | Intel NUC 8 (NUC8i7HVK, 2018) |
| Processor | Intel Core i7-8809G, 4 cores, 8 threads, 3.1 GHz |
| Graphics | AMD Radeon RX Vega M GH, 4 GB |
| Memory | 32 GB |
| System | Debian 12, Ollama with Vulkan |
| Model | [Qwen3 Coder 30B](https://ollama.com/library/qwen3-coder) (`qwen3-coder:30b`, Q4_K_M), 32768 token context |
| Placement | 68% on the graphics card, 32% on the processor (25 to 27 of 49 layers on the card) |

Measured on that computer while ADA was being tuned.

| Measurement | Before (2026-11-29) | Now (2026-12-01) |
|---|---|---|
| First start, model loaded from scratch | 342.5 s | 68.7 s to ready: 7.8 s to start the model, 64.9 s to read 3,299 prompt tokens |
| Start with the model already loaded | — | 1.0 to 1.2 s to ready |
| Change folder (`cd`) | 55.1 s, waiting behind a second model load | 0.4 s, no second load: 3,293 of 3,299 prompt tokens reused |
| Short chat ("test", "What can you do?") | 6.0 to 79.8 s, stray tool calls | 0.13 s or less, no tool calls |
| 14 chat prompts in a row | 84 tool calls | 4 tool calls |
| Find and fix a bug, then run the named test | 876.1 s, right fix, named test never run | 91.0 s, one line fixed, named test run and passed |
| Find the entry point of a large project | 632.5 s | — |
| Check `git status` | 66.8 s, one tool call | — |
| Reading speed (prompt) | 5 to 6 tokens per second | about 51 tokens per second |
| Writing speed (answer) | — | 3.7 tokens per second |
| Test suite | 193 tests | 310 tests, 1 skipped when Bubblewrap is installed |

## Install

[//]: # (install | lavender | INSTALL)

You’ll need Python 3.10 or newer, Git and [Ollama](https://ollama.com) on a Linux based system. Start Ollama with a model installed. Add [Bubblewrap](https://github.com/containers/bubblewrap) so ADA can run project commands in a sandbox.

[Download a release](https://github.com/nathaneltitane/ada/releases) and run the installer from the unpacked folder.

```
bash install.sh
```

Or clone the repository and run the installer.

```
git clone https://github.com/nathaneltitane/ada.git
bash ada/install.sh
```

The installer adds ADA and its manual to your home directory and keeps your existing settings. See the [install details](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md#install-details) for upgrades and removal.

## Use

[//]: # (use | lavender | USE)

Open a terminal in your project folder and start ADA. If ADA asks whether you trust the folder, review the path before continuing.

```
ada
```

Try asking “Where does this project read its settings?” or “Update the help text and run the tests.” Use chat mode for a conversation without project tools.

```
ada --chat
```

Type `/help` in ADA, open the manual with `man ada`, or read the [usage guide](https://github.com/nathaneltitane/ada/blob/main/resources/documentation/USAGE.md).

## Features

[//]: # (features | lavender | FEATURES)

Explore code, make changes and pick up where you left off.

[//]: # (include features)

## News

[//]: # (news | lavender | NEWS)

Read the latest changes to ADA.

[//]: # (include notices)

[Read the full notices](https://github.com/nathaneltitane/ada/blob/main/NOTICE.md).

## Credits

[//]: # (credits | lavender | CREDITS)

ADA is written in [Python](https://www.python.org), uses [Ollama](https://ollama.com) and runs project commands in a [Bubblewrap](https://github.com/containers/bubblewrap) sandbox.

ADA is released under the [GNU General Public License version 3](https://github.com/nathaneltitane/ada/blob/main/LICENSE.md).

ADA is related to [Terminal](https://github.com/nathaneltitane/terminal) and [Frobulator](https://github.com/nathaneltitane/frobulator).

Linux is a registered trademark of Linus Torvalds, who does not sponsor, authorize or endorse this project.
