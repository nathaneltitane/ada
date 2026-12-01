# Site

## Overview

[//]: # (overview | lavender | OVERVIEW)

Open ADA in your project to ask a question or ask for a change. It can read the code, edit files and run tests with a local model on your machine, with no subscription to pay.

- **Work in your terminal.** Ask about an unfamiliar file or work through a change in the same session.
- **Run a local model.** Pick a model installed in Ollama. No subscription, no account and no cloud service in between.
- **Run on the hardware you have.** ADA sizes its work to your model, so it runs well on low to mid tier computers. Tested with Qwen3 Coder 30B on a 2018 Intel NUC with 4 GB of graphics memory and 32 GB of RAM.
- **Stay in control.** Set approval rules for your workspace and review actions that ask for permission.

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
