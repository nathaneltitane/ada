# memory topics, index and project file

from __future__ import annotations

import os
import re
import subprocess
import time

from .configuration import MODE_STRICT

NAME_INDEX = "MEMORY.md"
KINDS = ("user", "feedback", "project", "reference")
PATTERN_NAME = re.compile(r"[a-z0-9][a-z0-9-]{0,63}")
PATTERN_WORD = re.compile(r"[a-z0-9][a-z0-9+#.-]*[a-z0-9+#]|[a-z0-9]")
LENGTH_TOPIC = 20_000
COUNT_HINTS = 3

# words too common to match a topic on

WORDS_COMMON = {
	"the", "and", "for", "with", "this", "that", "from", "into", "onto", "over", "under", "about", "after", "before",
	"are", "was", "were", "been", "being", "have", "has", "had", "not", "but", "you", "your", "our", "its", "his", "her",
	"can", "could", "should", "would", "will", "shall", "may", "might", "must", "please", "make", "made", "use", "used",
	"add", "get", "set", "put", "all", "any", "each", "every", "some", "one", "two", "new", "old", "now", "then", "than",
	"them", "they", "what", "when", "where", "which", "who", "why", "how", "also", "just", "only", "very", "more", "most",
	"file", "files", "code", "line", "lines", "change", "changes", "work", "thing", "things", "here", "there", "like",
}

HEADER_INDEX = "# Memory\n\nOne line per topic: read a topic with the memory tool before work it touches.\n\n"

# memory failure

class MemoryTopicError(Exception):
	pass

def name_check(name) -> str:

	# use to check a topic name

	if not isinstance(name, str) or not PATTERN_NAME.fullmatch(name):
		raise MemoryTopicError("name must be lowercase letters, digits and hyphens, such as code-style")
	return name

def topic_parse(text: str) -> tuple[dict, str]:

	# use to split a topic into header and body

	header: dict = {}
	if not text.startswith("---\n"):
		return header, text.strip()
	position_end = text.find("\n---", 4)
	if position_end < 0:
		return header, text.strip()
	for line in text[4:position_end].splitlines():
		key, separator, value = line.partition(":")
		if separator and key.strip():
			header[key.strip()] = value.strip().strip("\"'")
	return header, text[position_end + 4:].lstrip("-").strip()

def topic_format(name: str, description: str, kind: str, keywords: str, body: str) -> str:

	# use to write a topic with its header

	lines = ["---", f"name: {name}", f"description: {description}", f"kind: {kind}"]
	if keywords:
		lines.append(f"keywords: {keywords}")
	lines += ["---", "", body.strip(), ""]
	return "\n".join(lines)

def index_line_build(name: str, description: str) -> str:

	# use to build one index line

	return f"- [{name}]({name}.md): {description}"

def _file_write(path: str, text: str) -> None:

	# use to replace a file whole

	path_temporary = f"{path}.{os.getpid()}-{int(time.time() * 1000)}.tmp"
	with open(path_temporary, "w", encoding="utf-8") as handle:
		handle.write(text)
		handle.flush()
		os.fsync(handle.fileno())
	os.replace(path_temporary, path)

def _file_read(path: str) -> str:

	# use to read a text file, empty when missing

	try:
		with open(path, encoding="utf-8", errors="replace") as handle:
			return handle.read()
	except FileNotFoundError:
		return ""

def index_read(directory: str, limit: int) -> tuple[str, bool]:

	# use to read the index within a limit

	text = _file_read(os.path.join(directory, NAME_INDEX)).strip()
	if limit <= 0 or len(text) <= limit:
		return text, False

	# cut at a line end

	position_cut = text.rfind("\n", 0, limit)
	return text[:position_cut if position_cut > 0 else limit], True

def index_line_set(directory: str, name: str, line: str | None) -> None:

	# use to replace, add or drop one topic line

	path_index = os.path.join(directory, NAME_INDEX)
	text = _file_read(path_index) or HEADER_INDEX
	marker = f"]({name}.md)"
	lines = text.rstrip("\n").split("\n")
	positions_found = [position for position, line_item in enumerate(lines) if marker in line_item]
	if positions_found:
		if line is None:
			del lines[positions_found[0]]
		else:
			lines[positions_found[0]] = line
	elif line is not None:

		# blank line before first topic

		if lines and lines[-1].strip() and not lines[-1].startswith("- "):
			lines.append("")
		lines.append(line)
	os.makedirs(directory, exist_ok=True)
	_file_write(path_index, "\n".join(lines) + "\n")

def topics_list(directory: str) -> list[dict]:

	# use to read every topic header

	topics = []
	try:
		names = sorted(entry for entry in os.listdir(directory) if entry.endswith(".md") and entry != NAME_INDEX)
	except OSError:
		return topics
	for entry in names:
		name = entry[:-3]
		if not PATTERN_NAME.fullmatch(name):
			continue
		header, _ = topic_parse(_file_read(os.path.join(directory, entry))[:4000])
		topics.append({"name": name, "description": header.get("description", ""), "kind": header.get("kind", ""),
					   "keywords": header.get("keywords", "")})
	return topics

def topic_read(directory: str, name: str) -> str:

	# use to read one topic whole

	path = os.path.join(directory, name_check(name) + ".md")
	if not os.path.isfile(path):
		names = ", ".join(topic["name"] for topic in topics_list(directory)) or "none yet"
		raise MemoryTopicError(f"no topic named {name}; topics: {names}")
	return _file_read(path)

def topic_save(directory: str, name: str, description: str, kind: str, body: str, keywords: str = "") -> str:

	# use to save a topic and its index line together

	name_check(name)
	description = " ".join(str(description or "").split())
	keywords = " ".join(str(keywords or "").split())
	if not description:
		raise MemoryTopicError("description required: one line saying what the topic covers")
	if kind not in KINDS:
		raise MemoryTopicError("kind must be " + ", ".join(KINDS))
	if not isinstance(body, str) or not body.strip():
		raise MemoryTopicError("content required")
	text = topic_format(name, description, kind, keywords, body)
	if len(text) > LENGTH_TOPIC:
		raise MemoryTopicError(f"topic over {LENGTH_TOPIC} characters; split it into two topics")
	path = os.path.join(directory, name + ".md")
	is_new = not os.path.exists(path)
	os.makedirs(directory, exist_ok=True)
	_file_write(path, text)
	index_line_set(directory, name, index_line_build(name, description))
	return ("saved new topic " if is_new else "updated topic ") + name

def index_sync(directory: str, name: str) -> None:

	# use to refresh one index line

	header, _ = topic_parse(topic_read(directory, name))
	index_line_set(directory, name, index_line_build(name, header.get("description") or name))

def topic_forget(directory: str, name: str) -> str:

	# use to move a topic to the trash and drop its line

	path = os.path.join(directory, name_check(name) + ".md")
	if not os.path.isfile(path):
		raise MemoryTopicError(f"no topic named {name}")
	try:
		result = subprocess.run(["gio", "trash", "--", path], capture_output=True, text=True, timeout=60)
	except FileNotFoundError:
		raise MemoryTopicError("gio is not installed, so the topic cannot be trashed")
	if result.returncode != 0:
		raise MemoryTopicError("trash failed: " + (result.stderr or result.stdout).strip()[:300])
	index_line_set(directory, name, None)
	return f"trashed topic {name}"

def words_split(text: str) -> set[str]:

	# use to pick the meaningful words of a text

	return {word for word in PATTERN_WORD.findall(text.lower()) if len(word) >= 3 and word not in WORDS_COMMON}

def _words_meet(word_request: str, word_topic: str) -> bool:

	# use to match a word or its shared stem

	if word_request == word_topic:
		return True
	shorter, longer = sorted((word_request, word_topic), key=len)
	return len(shorter) >= 4 and longer.startswith(shorter)

def topics_match(directory: str, text: str, count: int = COUNT_HINTS) -> list[str]:

	# use to find the topics a request touches

	words_request = words_split(text)
	if not words_request:
		return []
	scored = []
	for topic in topics_list(directory):
		words_topic = words_split(" ".join((topic["name"].replace("-", " "), topic["description"], topic["keywords"])))
		score = sum(1 for word in words_request if any(_words_meet(word, word_topic) for word_topic in words_topic))
		if score:
			scored.append((-score, topic["name"]))
	return [name for _, name in sorted(scored)[:max(0, count)]]

def hint_build(directory: str, text: str) -> str:

	# use to note the topics that may apply

	names = topics_match(directory, text)
	if not names:
		return ""
	return f"\n\n(Memory topics that may apply: {', '.join(names)}. Read them with the memory tool before working.)"

# instructions file read when the configured one is missing

NAME_PROJECT_FALLBACK = "CLAUDE.md"

def project_names_list(name: str) -> list[str]:

	# use to list instruction file names in order

	if not name or os.sep in name or name in (".", ".."):
		return []
	return [name] if name == NAME_PROJECT_FALLBACK else [name, NAME_PROJECT_FALLBACK]

def project_file_read(directory: str, name: str, limit: int) -> tuple[str, str, bool]:

	# use to read the instructions file of one folder

	for name_file in project_names_list(name):
		path = os.path.join(directory, name_file)

		# links are never followed

		if not os.path.isfile(path) or os.path.islink(path):
			continue
		text = _file_read(path).strip()

		# an empty file counts as found

		if limit > 0 and len(text) > limit:
			position_cut = text.rfind("\n", 0, limit)
			return text[:position_cut if position_cut > 0 else limit], path, True
		return text, path, False
	return "", "", False

def project_files_nested(root: str, path_target: str, name: str, limit: int, paths_seen: set[str]) -> list[tuple[str, str, bool]]:

	# use to find instruction files between a path and the workspace top

	if not project_names_list(name):
		return []
	root_real = os.path.realpath(root)
	directory = os.path.realpath(os.path.join(root_real, path_target))

	# start from the folder of a file

	if not os.path.isdir(directory):
		directory = os.path.dirname(directory)

	# stay inside the workspace

	try:
		if os.path.commonpath([root_real, directory]) != root_real:
			return []
	except ValueError:
		return []
	found = []

	# walk up below the top, which the instructions hold

	while directory != root_real and len(directory) > len(root_real):
		if os.path.isdir(directory):
			text, path, is_cut = project_file_read(directory, name, limit)
			if path and path not in paths_seen and text:
				found.append((text, path, is_cut))
		directory = os.path.dirname(directory)

	# outermost folder first

	return found[::-1]

# strict mode keeps tools for tasks

INSTRUCTIONS_STRICT = "Use tools only when the message asks for work. A greeting, thanks or a question that names no work gets one or two plain sentences and no tool call, not even project."

INSTRUCTIONS_MEMORY = (
	"Memory topics hold the user's own rules: read one before work it touches. "
	"When the user corrects you or states a lasting rule, save it, updating an existing topic over adding one."
)

def instructions_build(system: str, configuration: dict, directory_memory: str | None, root: str | None, text_map: str = "") -> tuple[str, list[str]]:

	# use to join the prompt parts

	parts = [system] if system else []
	sources = []

	# the strict rule follows the first line, where the model weighs it most

	if system and configuration.get("mode") == MODE_STRICT:
		line_first, _, text_rest = system.partition("\n")
		parts = [line_first + "\n" + INSTRUCTIONS_STRICT + ("\n" + text_rest if text_rest else "")]
	if configuration.get("memory") and directory_memory:
		text_index, is_cut_index = index_read(directory_memory, configuration.get("memory_index_characters", 0))
		parts.append(INSTRUCTIONS_MEMORY)
		parts.append("Memory index:\n" + (text_index or "(empty)") + ("\n[index cut at the memory_index_characters limit]" if is_cut_index else ""))
		sources.append(f"memory {os.path.join(directory_memory, NAME_INDEX)}" + (" (cut)" if is_cut_index else ""))
	if root:
		text, path, is_cut_project = project_file_read(root, configuration.get("project_file", ""), configuration.get("project_file_characters", 0))
		if text:
			parts.append(f"Project instructions from the user's {os.path.basename(path)}:\n{text}" + ("\n[cut at the project_file_characters limit]" if is_cut_project else ""))
			sources.append(f"project {path}" + (" (cut)" if is_cut_project else ""))
		parts.append(f"Workspace: {root}")

		# repository map after the workspace line

		if text_map:
			parts.append(text_map)
			sources.append(f"repository map ({len(text_map)} characters)")
	return "\n\n".join(parts), sources
