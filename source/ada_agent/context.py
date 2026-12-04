# context budget and pruning

from __future__ import annotations

import json
import re

from .messages import (DETAIL_FACT_CHANGED, DETAIL_FACT_CLEAN, DETAIL_FACT_EMPTY, DETAIL_FACT_LATEST, DETAIL_MORE, DETAIL_REPAIR_ORPHAN, DETAIL_REPAIR_UNMATCHED,
	MESSAGE_PRUNED, MESSAGE_PRUNED_DIGEST, RESULT_INTERRUPTED, UNIT_COMMIT_WORD, UNIT_ENTRIES, UNIT_ENTRY, UNIT_FILE_WORD, UNIT_LINES, UNIT_LINE_WORD)

CHARACTERS_PER_TOKEN = 3.5

# ratio bounds and learning

RATIO_MINIMUM, RATIO_MAXIMUM = 0.5, 2.0

# smallest growth in estimated tokens worth learning from

GROWTH_MINIMUM = 100

# estimated tokens the seed ratio weighs

SEED_WEIGHT = 1000

# characters kept from dropped turns

DIGEST_CHARACTERS = 2000

# facts kept from pruned results

FACT_ARGUMENTS = ("operation", "path", "name", "pattern", "command", "query", "url", "glob")
FACT_LOCATIONS = 4
FACT_ENTRIES = 3
PATTERN_LOCATION = re.compile(r"(?<![\w/.-])((?:[\w.-]+/)*[\w-][\w.-]*\.\w{1,8}):(\d+)\b")
PATTERN_TRACEBACK = re.compile(r'File "([^"]+)", line (\d+)')
PATTERN_FAILED = re.compile(r"^(?:error|denied|refused)\b|\bFAIL|\bfailed\b|\bexit[= ]?[1-9]\d*\b|timed out", re.I)
PATTERN_CAUSE = re.compile(r"\b\w*(?:Error|Exception|Failure)\b:?\s*\S|^\s*(?:error|fatal|panic)\b|\berror(?:\[\w+\])?:|^E\s+\S|\*\*\*", re.I)
PATTERN_TALLY = re.compile(r"^(?:Ran \d+ tests?\b|OK\b|FAILED\b|\d+ (?:failed|passed|errors?)\b|test result:|\d+ (?:tests?|examples?)\b.*\b(?:passed|failed|failures?)\b)", re.I)
PATTERN_RULE = re.compile(r"^[=\-_*~#]{5,}$")
PATTERN_FOOTER = re.compile(r"^\[(lines \d+-\d+ of \d+)\]")
PATTERN_COMMIT = re.compile(r"^[0-9a-f]{7,40}\b")
TOOLS_CONTENT = ("read", "fetch", "edit", "write", "image")
TOOLS_LISTING = ("glob", "list")

# tools whose first line sums up the result

TOOLS_SUMMARY = ("grep", "edit", "write", "verify", "project", "trash", "plan", "diagnostics", "job", "task")

def tokens_estimate(messages: list[dict], tools: list[dict] | None = None) -> int:

	# use to estimate tokens from text

	count_characters = 0
	for message in messages:
		count_characters += len(message.get("content") or "") + len(message.get("thinking") or "") + 8
		for call in message.get("tool_calls") or []:
			count_characters += len(json.dumps(call.get("function", {}), separators=(",", ":")))
	if tools:
		count_characters += len(json.dumps(tools, separators=(",", ":")))
	return int(count_characters / CHARACTERS_PER_TOKEN)

def _text_clip(text: str, limit: int) -> str:

	# use to shorten one line

	text = " ".join(text.split())
	return text if len(text) <= limit else text[:limit - 1] + "…"

def _arguments_read(function: dict) -> dict:

	# use to read call arguments given as text or object

	arguments = function.get("arguments")
	if isinstance(arguments, str):
		try:
			arguments = json.loads(arguments)
		except ValueError:
			return {}
	return arguments if isinstance(arguments, dict) else {}

def _path_shorten(path: str, root: str) -> str:

	# use to show a path from the workspace

	if root and path.startswith(root.rstrip("/") + "/"):
		return path[len(root.rstrip("/")) + 1:]
	return "/".join(path.split("/")[-2:]) if path.startswith("/") else path

def _count_word(count: int, word: str) -> str:

	# use to word a count

	return f"{count} {word}" + ("" if count == 1 else "s")

def _verdict_build(name: str, arguments: dict, lines: list[str], text: str) -> str:

	# use to word what a successful result found

	operation = arguments.get("operation")
	if name in ("read", "fetch"):
		footers = [match.group(1) for match in map(PATTERN_FOOTER.match, lines) if match]
		return footers[-1] if footers else UNIT_LINES.format(len(lines))
	if name in TOOLS_LISTING:
		names = [line.split("  ")[0] for line in lines if not line.startswith("[")]
		return (UNIT_ENTRY if len(names) == 1 else UNIT_ENTRIES.format(len(names))) + ": " + ", ".join(names[:FACT_ENTRIES]) + (", …" if len(names) > FACT_ENTRIES else "")
	if name == "git" and operation == "diff" or name == "git" and lines[0].startswith("diff --git"):
		paths = re.findall(r"^diff --git a/(\S+) b/", text, re.M)
		count_added = sum(1 for line in text.splitlines() if line.startswith("+") and not line.startswith("+++"))
		count_removed = sum(1 for line in text.splitlines() if line.startswith("-") and not line.startswith("---"))
		if paths:
			return f"{_count_word(len(paths), UNIT_FILE_WORD)} (+{count_added} -{count_removed}): " + ", ".join(paths[:FACT_ENTRIES]) + (", …" if len(paths) > FACT_ENTRIES else "")
	if name == "git" and operation == "status" and lines[0].startswith("##"):
		return f"{lines[0]}; " + (DETAIL_FACT_CHANGED.format(len(lines) - 1) + ", ".join(lines[1:1 + FACT_ENTRIES]) if len(lines) > 1 else DETAIL_FACT_CLEAN)
	if name == "git" and operation == "log":
		commits = [line for line in lines if PATTERN_COMMIT.match(line)]
		if commits:
			return DETAIL_FACT_LATEST.format(_count_word(len(commits), UNIT_COMMIT_WORD), commits[0])
	if name in TOOLS_SUMMARY or len(lines) == 1:
		return lines[0]
	return f"{lines[0]} (+{_count_word(len(lines) - 1, UNIT_LINE_WORD)})"

def result_fact(name: str, arguments: dict, text: str, root: str = "") -> str:

	# use to keep the key facts of a tool result in one line

	values_target = [_text_clip(str(arguments[key]), 60) for key in FACT_ARGUMENTS if isinstance(arguments.get(key), (str, int)) and str(arguments[key]).strip()]
	text_label = " ".join([name or "tool"] + values_target[:2])
	lines = [line.strip() for line in (text or "").splitlines() if line.strip() and not PATTERN_RULE.match(line.strip())]
	if not lines:
		return DETAIL_FACT_EMPTY.format(text_label)
	is_failed = bool(PATTERN_FAILED.search(lines[0]))

	# every check of a verify run

	lines_status = [line for line in lines if re.match(r"(PASS|FAIL)\b", line)] if name == "verify" else []
	if len(lines_status) > 1:
		is_failed = any(line.startswith("FAIL") for line in lines_status)
		text_verdict = ", ".join(re.sub(r"^(PASS|FAIL)(?: \([^)]*\))? ([\w.-]+).*", r"\1 \2", line) for line in lines_status)
	elif is_failed or lines[0].startswith(("error", "denied")):
		text_verdict = lines[0]
	else:
		text_verdict = _verdict_build(name, arguments, lines, text)
	parts = [f"{text_label}: {_text_clip(text_verdict, 100)}"]

	# content tools say nothing more

	if name in TOOLS_CONTENT or name in TOOLS_LISTING or name == "git" and not is_failed:
		return parts[0]

	# the cause of a failure

	if is_failed:
		lines_cause = [line for line in lines[1:] if PATTERN_CAUSE.search(line) and not line.startswith(("Traceback", "File "))]
		if lines_cause:
			parts.append(_text_clip(lines_cause[-1] if "Traceback" in text else lines_cause[0], 90))

	# the test tally

	lines_tally = [line.strip("= ") for line in lines[1:] if PATTERN_TALLY.match(line.strip("= "))]
	if lines_tally:
		parts.append(_text_clip(lines_tally[-1], 60))

	# places the result points to

	locations: list[str] = []
	for path, line_number in PATTERN_TRACEBACK.findall(text) + PATTERN_LOCATION.findall(text):
		location = f"{_path_shorten(path, root)}:{line_number}"

		# skip places the cause already names

		if location not in locations and location not in "; ".join(parts[1:]):
			locations.append(location)
	if locations:
		text_more = DETAIL_MORE.format(len(locations) - FACT_LOCATIONS) if len(locations) > FACT_LOCATIONS else ""
		parts.append("at " + ", ".join(locations[:FACT_LOCATIONS]) + text_more)
	return "; ".join(parts)

def calls_map(messages: list[dict]) -> dict[int, dict]:

	# use to pair each tool result with its call

	mapping = {}
	for index, message in enumerate(messages):
		if message.get("role") != "assistant":
			continue
		for offset, call in enumerate(message.get("tool_calls") or []):
			index_result = index + 1 + offset
			if index_result < len(messages) and messages[index_result].get("role") == "tool":
				mapping[index_result] = call.get("function") or {}
	return mapping

def message_fact(messages: list[dict], index: int, mapping: dict[int, dict], root: str = "") -> str:

	# use to read or build the fact of one result

	message = messages[index]
	if message.get("_fact"):
		return message["_fact"]
	function = mapping.get(index, {})
	return result_fact(message.get("tool_name") or function.get("name", ""), _arguments_read(function), message.get("content") or "", root)

def messages_validate(messages: list[dict]) -> list[str]:

	# use to list broken tool exchanges

	list_problems = []
	index = 0
	while index < len(messages):
		message = messages[index]
		calls = message.get("tool_calls") or []
		if message.get("role") == "assistant" and calls:
			messages_following = messages[index + 1:index + 1 + len(calls)]
			if len(messages_following) != len(calls) or any(item.get("role") != "tool" for item in messages_following):
				list_problems.append(DETAIL_REPAIR_UNMATCHED.format(index, len(calls)))
			index += 1 + len(calls)
			continue
		if message.get("role") == "tool":
			list_problems.append(DETAIL_REPAIR_ORPHAN.format(index))
		index += 1
	return list_problems

def messages_repair(messages: list[dict]) -> int:

	# use to repair an interrupted history

	count_repairs = 0
	messages_repaired: list[dict] = []
	index = 0
	while index < len(messages):
		message = messages[index]
		calls = message.get("tool_calls") or []
		if message.get("role") == "tool":
			# drop the orphan result

			count_repairs += 1
			index += 1
			continue
		messages_repaired.append(message)
		index += 1
		if message.get("role") == "assistant" and calls:
			count_results = 0
			while count_results < len(calls) and index < len(messages) and messages[index].get("role") == "tool":
				messages_repaired.append(messages[index])
				index += 1
				count_results += 1
			for call in calls[count_results:]:
				messages_repaired.append({"role": "tool", "tool_name": call.get("function", {}).get("name", ""),
							"content": RESULT_INTERRUPTED})
				count_repairs += 1
	messages[:] = messages_repaired
	return count_repairs

# context budget keeper

def head_count(messages: list[dict]) -> int:

	# use to count the leading system prompt and workspace line, which trimming keeps

	count = 0
	while count < len(messages) and (messages[count].get("role") == "system" or messages[count].get("_head")):
		count += 1
	return count

class ContextManager:
	def __init__(self, limit: int, output: int, prune_at: float, prune_to: float, tools: list[dict]):

		# use to set up the context budget

		self.limit = limit
		self.output = output
		self.prune_at = prune_at
		self.prune_to = prune_to
		self.tools = tools

		# workspace for shorter paths in facts

		self.root = ""
		self.calibration_reset()

	def calibration_reset(self) -> None:

		# use to forget counts of another model

		# ratio of the instructions and of the conversation

		self.ratio_instructions = 1.0
		self.ratio = 1.0
		self.tokens_measured = 0.0
		self.tokens_estimated = 0.0

		# measured prompts as messages, tools and tokens

		self.measure_base: tuple[list[dict], list[dict], int] | None = None
		self.measure_latest: tuple[list[dict], list[dict], int] | None = None

	def calibration_copy(self, other: ContextManager) -> None:

		# use to start from the ratios of the same model

		self.ratio_instructions, self.ratio = other.ratio_instructions, other.ratio
		self.tokens_measured, self.tokens_estimated = other.tokens_measured, other.tokens_estimated

	def ratio_calibrate(self, messages: list[dict], measured: int, tools: list[dict] | None = None) -> None:

		# use to set both ratios from a whole prompt

		estimate = tokens_estimate(messages, self.tools if tools is None else tools)
		if estimate > 0 and measured > 0:
			self.ratio_instructions = self.ratio = min(RATIO_MAXIMUM, max(RATIO_MINIMUM, measured / estimate))
			self.tokens_measured, self.tokens_estimated = self.ratio * SEED_WEIGHT, float(SEED_WEIGHT)

	@staticmethod
	def _measure_match(measure: tuple[list[dict], list[dict], int] | None, messages: list[dict], tools: list[dict]) -> bool:

		# use to tell if a measured prompt starts these messages

		if not measure or measure[1] != tools or len(messages) < len(measure[0]):
			return False
		return messages[:len(measure[0])] == measure[0]

	def _measure_find(self, messages: list[dict], tools: list[dict]) -> tuple[list[dict], list[dict], int] | None:

		# use to pick the longest measured start

		for measure in (self.measure_latest, self.measure_base):
			if self._measure_match(measure, messages, tools):
				return measure
		return None

	def measure_record(self, messages: list[dict], tools: list[dict], measured: int) -> None:

		# use to learn from the exact size of a sent prompt

		if measured <= 0:
			return
		measure = self._measure_find(messages, tools)
		if measure is None:

			# the first prompt seeds both ratios

			if self.measure_latest is None:
				self.ratio_calibrate(messages, measured, tools)
		else:

			# learn the ratio from what was added since

			estimate_growth = tokens_estimate(messages[len(measure[0]):])
			tokens_growth = measured - measure[2]
			if estimate_growth >= GROWTH_MINIMUM and tokens_growth > 0:
				self.tokens_measured += tokens_growth
				self.tokens_estimated += estimate_growth
				self.ratio = min(RATIO_MAXIMUM, max(RATIO_MINIMUM, self.tokens_measured / self.tokens_estimated))
		record = (list(messages), tools, measured)

		# a prompt of instructions only stays as the base

		if len(messages) <= max(1, head_count(messages)):
			self.measure_base = record
		self.measure_latest = record

	def tokens_count(self, messages: list[dict], tools: list[dict] | None = None) -> int:

		# use to count tokens in use

		tools = self.tools if tools is None else tools
		measure = self._measure_find(messages, tools)
		if measure:
			return measure[2] + int(tokens_estimate(messages[len(measure[0]):]) * self.ratio)

		# instructions and conversation apart

		count_head = head_count(messages)
		return int(tokens_estimate(messages[:count_head], tools) * self.ratio_instructions + tokens_estimate(messages[count_head:]) * self.ratio)

	def budget_compute(self) -> int:

		# use to compute the prompt budget

		return self.limit - self.output

	# pruning

	@staticmethod
	def _turns_find(messages: list[dict]) -> list[int]:

		# use to find where turns start

		return [index for index, item in enumerate(messages) if item.get("role") == "user" and not item.get("_note") and not item.get("_head")]

	@staticmethod
	def _thinking_drop(messages: list[dict]) -> int:

		# use to drop reasoning before the latest answer

		indices_thinking = [index for index, item in enumerate(messages) if item.get("role") == "assistant" and item.get("thinking")]
		for index in indices_thinking[:-1]:
			messages[index] = {name_field: value_field for name_field, value_field in messages[index].items() if name_field != "thinking"}
		return len(indices_thinking[:-1])

	def _results_stub(self, messages: list[dict], keep_last: int) -> int:

		# use to shorten old tool results

		indices_results = [index for index, item in enumerate(messages) if item.get("role") == "tool" and not item.get("_pruned")]
		indices_victims = indices_results[:-keep_last] if keep_last else indices_results

		# the latest plan stays whole

		indices_plan = [index for index in indices_results if messages[index].get("tool_name") == "plan"]
		if indices_plan:
			indices_victims = [index for index in indices_victims if index != indices_plan[-1]]
		mapping = calls_map(messages)
		count_changed = 0
		for index in indices_victims:
			text_body = messages[index].get("content") or ""
			if len(text_body) <= 120:
				continue
			text_fact = message_fact(messages, index, mapping, self.root)
			messages[index] = {**messages[index], "content": MESSAGE_PRUNED.format(len(text_body), text_fact), "_pruned": True, "_fact": text_fact}
			count_changed += 1
		return count_changed

	def _turns_drop(self, messages: list[dict]) -> int:

		# use to drop the oldest turns

		indices_start = self._turns_find(messages)
		if len(indices_start) < 2:
			return 0
		index_first_kept = indices_start[-1]
		index_head = head_count(messages)
		count_dropped = index_first_kept - index_head
		mapping = calls_map(messages)
		lines_digest: list[str] = []
		for index in range(index_head, index_first_kept):
			item = messages[index]

			# skip notes added by ada

			if item.get("_note"):
				continue

			# read digests kept on requests

			if item.get("_digest_text"):
				lines_digest += item["_digest_text"].splitlines()
			if item.get("role") == "user":
				lines_digest.append("- " + _text_clip(item.get("_request", item.get("content")) or "", 100))

			# facts of each result, once

			elif item.get("role") == "tool":
				line_fact = "  " + message_fact(messages, index, mapping, self.root)
				if line_fact not in lines_digest:
					lines_digest.append(line_fact)

			# the answer that closed a request

			elif item.get("role") == "assistant" and not item.get("tool_calls") and (item.get("content") or "").strip():
				lines_digest.append("  answer: " + _text_clip(item["content"].strip().splitlines()[0], 100))

		# newest lines win the space

		lines_kept: list[str] = []
		count_characters = 0
		for line_digest in reversed([line for line in lines_digest if line.strip()]):
			count_characters += len(line_digest) + 1
			if count_characters > DIGEST_CHARACTERS:
				break
			lines_kept.append(line_digest)
		text_digest = "\n".join(reversed(lines_kept))
		message_kept = messages[index_first_kept]
		text_request = message_kept.get("_request", message_kept.get("content") or "")

		# merge into one user message

		messages[index_first_kept] = {**message_kept, "_digest_text": text_digest, "_request": text_request,
								"content": MESSAGE_PRUNED_DIGEST.format(text_digest, text_request)}
		messages[:] = messages[:index_head] + messages[index_first_kept:]
		return count_dropped

	def messages_prune(self, messages: list[dict]) -> tuple[bool, bool]:

		# use to fit messages in the budget

		# skip when within budget

		if self.tokens_count(messages) <= self.prune_at * self.budget_compute():
			return False, False
		tokens_target = self.prune_to * self.budget_compute()
		is_pruned = False
		actions_prune = (
			lambda: self._thinking_drop(messages),
			lambda: self._results_stub(messages, keep_last=2),
			lambda: self._turns_drop(messages),
			lambda: self._results_stub(messages, keep_last=1),
			lambda: self._results_stub(messages, keep_last=0),
		)
		for action in actions_prune:
			if action():
				is_pruned = True
			if self.tokens_count(messages) <= tokens_target:
				break
		is_exhausted = self.tokens_count(messages) > self.budget_compute()
		return is_pruned, is_exhausted
