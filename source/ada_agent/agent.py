# agent loop with tool calls

from __future__ import annotations

import json
import re
import time
from typing import Callable

from . import memory as module_memory
from . import ollama as module_ollama
from .context import ContextManager, tokens_estimate, messages_repair
from .messages import detail_format
from .permissions import ALLOW, ASK, DENY, Policy
from .statistics import Statistics
from .tools import TOOLS, Tools

def text_clip(text: str, limit: int) -> tuple[str, bool]:

	# use to keep head and tail

	if len(text) <= limit:
		return text, False
	tail = max(200, limit // 4)
	head = max(0, limit - tail - 60)
	omitted = len(text) - head - tail
	return f"{text[:head]}\n[... {omitted} chars omitted; narrow the request ...]\n{text[-tail:]}", True

# refusals that end a run with no one to ask

REFUSALS_UNATTENDED = 2

# failures of one tool on one target before it is blocked

FAILURES_TARGET = 3

# answers sent back when a written tool call cannot be read

NUDGES_LIMIT = 2

PATTERN_TOOL_CALL = re.compile(r"<tool_call>\s*(.*?)\s*(?:</tool_call>|$)", re.S)
PATTERN_FUNCTION = re.compile(r"<function=([\w.-]+)>(.*?)(?:</function>|$)", re.S)
PATTERN_PARAMETER = re.compile(r"<parameter=([\w.-]+)>\n?(.*?)\n?</parameter>", re.S)
PATTERN_FENCE = re.compile(r"^```(?:json)?\s*(.*?)\s*```$", re.S)

def value_parse(text: str):

	# use to read a parameter as json when it is json

	try:
		return json.loads(text)
	except ValueError:
		return text

def call_build(item: object, names: set[str]) -> dict | None:

	# use to turn a written json call into a tool call

	if not isinstance(item, dict) or item.get("name") not in names:
		return None
	arguments = item.get("arguments", item.get("parameters", {}))

	# arguments written as a json string

	if isinstance(arguments, str):
		arguments = value_parse(arguments)
	return {"function": {"name": item["name"], "arguments": arguments if isinstance(arguments, dict) else {}}}

def calls_extract(text: str, names: set[str]) -> tuple[list[dict], str]:

	# use to find tool calls written in the answer text

	calls = []

	# xml style function blocks

	for name, body in PATTERN_FUNCTION.findall(text):
		if name in names:
			calls.append({"function": {"name": name, "arguments": {key: value_parse(value) for key, value in PATTERN_PARAMETER.findall(body)}}})
	if calls:
		return calls, PATTERN_TOOL_CALL.sub("", PATTERN_FUNCTION.sub("", text)).strip()

	# json inside tool call tags

	for body in PATTERN_TOOL_CALL.findall(text):
		call = call_build(value_parse(body), names)
		if call:
			calls.append(call)
	if calls:
		return calls, PATTERN_TOOL_CALL.sub("", text).strip()

	# the whole answer is one json call

	stripped = text.strip()
	fenced = PATTERN_FENCE.match(stripped)
	call = call_build(value_parse(fenced.group(1) if fenced else stripped), names) if stripped.startswith(("{", "```")) else None
	return ([call], "") if call else ([], text)

def target_name(name: str, arguments: dict) -> str:

	# use to name what a call works on

	for key in ("path", "pattern", "name", "operation"):
		if isinstance(arguments.get(key), str) and arguments[key]:
			return f"{name} {arguments[key]}"
	argv = arguments.get("argv")
	if isinstance(argv, list) and argv:
		return f"{name} " + " ".join(map(str, argv[:2]))
	return name

# agent loop

class Agent:
	def __init__(self, configuration: dict, tools: Tools | None, policy: Policy | None, interface, system: str,
				 chat: Callable = module_ollama.chat_request):

		# use to set up the agent - without tools it only chats

		self.configuration, self.tools, self.policy, self.interface = configuration, tools, policy, interface
		self.chat = chat
		self.system = system
		self.definitions = [tool for tool in TOOLS if tool["function"]["name"] != "memory" or tools.directory_memory] if tools else []

		# system message excluded

		self.messages: list[dict] = []
		self.session_statistics = Statistics()
		self.always: set[str] = policy.approvals_load() if policy else set()
		self.is_changed = False

		# failures per tool and target in the current request

		self.failures: dict[str, int] = {}

		# prompt length of the previous pass

		self.prompt_previous = 0
		self.context = ContextManager(configuration["context"], configuration["output"], configuration["prune_at"], configuration["prune_to"], self.definitions)
		self.last_turn: Statistics | None = None

	def _messages_full(self) -> list[dict]:

		# use to prepend the system prompt - a chat without instructions sends none

		if not self.system:
			return list(self.messages)
		return [{"role": "system", "content": self.system}] + self.messages

	def warm_up(self) -> float:

		# use to load the model and cache the instructions

		started = time.monotonic()
		_, final = self.chat({**self.configuration, "output": 1}, self._messages_full()[:1] if self.system else [], self.definitions, None)
		self.prompt_previous = int(final.get("prompt_eval_count") or 0)
		return time.monotonic() - started

	def state_reset(self) -> None:

		# use to start a fresh conversation

		self.messages = []
		self.always = self.policy.approvals_load() if self.policy else set()
		self.prompt_previous = 0

	# -- one user request ---------------------------------------------------

	def turn_run(self, user_text: str) -> dict:

		# use to answer one request

		turn = Statistics()
		started = time.monotonic()
		stop = "done"
		text = ""
		seen: dict[str, int] = {}
		self.is_changed = False

		# failures per tool and target start over

		self.failures = {}
		refusals: list[str] = []
		nudges = 0
		names = {tool["function"]["name"] for tool in self.definitions}
		is_unattended = not getattr(self.interface, "interactive", True)

		# matching memory topics ride on the request, the instructions stay cached

		hint = module_memory.hint_build(self.tools.directory_memory, user_text) if self.tools and self.tools.directory_memory else ""
		self.messages.append({"role": "user", "content": user_text + hint})
		try:
			for step in range(self.configuration["step_limit"]):
				full = self._messages_full()
				pruned, exhausted = self.context.messages_prune(full)
				if pruned:
					self.prompt_previous = 0
					self.messages = full[1:] if self.system else full
					turn.prune_events += 1
					self.interface.information_show("Context trimmed: older tool results and turns made room.")
				if exhausted:
					stop = "the task no longer fits in the context. Narrow it down, or start fresh with '/reset'."
					break
				message, final = self._pass_run(full, turn, self.definitions)
				text = message.get("content", "")
				calls = message.get("tool_calls") or []

				# tool calls the parser missed, written in the text

				if not calls and names and text:
					calls, text_left = calls_extract(text, names)
					if calls:
						message["tool_calls"], message["content"], text = calls, text_left, text_left
						self.interface.information_show(f"Tool call read from the answer text: {', '.join(call['function']['name'] for call in calls)}.")

					# a call that cannot be read gets one more try

					elif "<tool_call>" in text or "<function=" in text:
						if nudges < NUDGES_LIMIT:
							nudges += 1
							self.messages.append({"role": "user", "content": "Your tool call could not be read. Send it again as a tool call with a JSON object of arguments, or answer in plain text."})
							continue
				if final.get("done_reason") == "length" and not calls:
					stop = "the answer hit the length limit. Raise 'output' in the settings to allow longer answers."
				if not calls:
					break
				self.interface.stream_end()
				for call in calls:
					function = call.get("function", {})
					name, arguments = function.get("name", ""), function.get("arguments", {})
					result = self._arguments_check(arguments)
					if result is None:
						if isinstance(arguments, str):
							arguments = json.loads(arguments)
						result = self._call_execute(name, arguments, turn, seen)

					# refusals are counted for unattended runs

					if result.startswith("denied:"):
						refusals.append(target_name(name, arguments if isinstance(arguments, dict) else {}))
					self.messages.append({"role": "tool", "tool_name": name, "content": result})

				# no one can approve, so stop instead of looping

				if is_unattended and len(refusals) >= REFUSALS_UNATTENDED:
					stop = f"needs approval for {', '.join(dict.fromkeys(refusals))}. Run the request interactively, or allow these in permissions.json."
					break
			else:
				stop = f"the request took {self.configuration['step_limit']} steps, the most allowed. Send a follow-up to continue."
				text = self._summary_run(turn) or text
		except KeyboardInterrupt:
			messages_repair(self.messages)
			stop = "interrupted"
			raise
		finally:
			turn.elapsed_seconds = time.monotonic() - started
			self.last_turn = turn
			self.session_statistics.statistics_merge(turn)
		return {"text": text, "stop": stop, "statistics": turn}

	def _pass_run(self, full: list[dict], turn: Statistics, definitions: list[dict]) -> tuple[dict, dict]:

		# use to send one pass and keep its counts

		sent_estimate = tokens_estimate(full, definitions)
		message, final = self.chat(self.configuration, full, definitions, self.interface.stream, getattr(self.interface, "thinking_stream", None))
		turn.inference_add(final)
		measured = int(final.get("prompt_eval_count") or 0)

		# ollama keeps the unchanged start of the previous prompt

		if measured and self.prompt_previous:
			turn.cache_add(min(self.prompt_previous, measured))
		self.prompt_previous = measured
		if measured and measured >= 0.6 * sent_estimate:
			self.context.ratio_calibrate(full, measured)
		else:

			# flag missing counts as estimated

			turn.latest_context_tokens = int(sent_estimate * self.context.ratio) + int(final.get("eval_count") or 0)
			turn.context_estimated = True
		self.messages.append(message)
		return message, final

	def _summary_run(self, turn: Statistics) -> str:

		# use to close a request that ran out of steps with a report

		self.messages.append({"role": "user", "content": "Step limit reached. Do not call tools. Report in a few lines what is done, what is left, and the next step."})
		full = self._messages_full()
		_, exhausted = self.context.messages_prune(full)
		if exhausted:
			self.messages.pop()
			return ""
		self.messages = full[1:] if self.system else full
		self.interface.stream_end()
		message, _ = self._pass_run(full, turn, [])

		# calls are dropped, the report is the last word

		message.pop("tool_calls", None)
		return message.get("content", "")

	@staticmethod
	def _arguments_check(arguments: object) -> str | None:

		# use to refuse arguments that are not a json object

		if isinstance(arguments, dict):
			return None
		if isinstance(arguments, str):
			try:
				parsed = json.loads(arguments)
			except ValueError as error:
				return f"error: arguments are not valid JSON ({error}): {arguments[:300]!r}. Send the call again with a JSON object."
			if isinstance(parsed, dict):
				return None
		return f"error: arguments must be a JSON object, got {type(arguments).__name__}: {str(arguments)[:300]!r}. Send the call again with a JSON object."

	# -- tool execution -----------------------------------------------------

	def _call_execute(self, name: str, arguments: dict, turn: Statistics, seen: dict) -> str:

		# use to check and run one tool call

		turn.tool_calls += 1
		key = name + json.dumps(arguments, sort_keys=True, default=str)
		seen[key] = seen.get(key, 0) + 1
		if seen[key] > 2:
			return "error: identical call repeated 3 times; try a different approach or answer with what you have"

		# a target that keeps failing is blocked

		target = target_name(name, arguments)
		if self.failures.get(target, 0) >= FAILURES_TARGET:
			return f"error: {target} failed {self.failures[target]} times in this request; stop retrying it, try another approach or report what blocks you"
		result = self._call_run(name, arguments, turn, key)

		# count failures by target

		if result.startswith(("error", "denied", "FAIL")):
			self.failures[target] = self.failures.get(target, 0) + 1
		return result

	def _call_run(self, name: str, arguments: dict, turn: Statistics, key: str) -> str:

		# use to ask about and run one tool call

		if name == "verify" and not arguments.get("name") and not self.is_changed:
			return "error: nothing was changed in this request; the built-in checks run only after an edit, write or shell change. Answer instead."
		preflight = self.tools.call_preflight(name, arguments)
		action, reason = self.policy.action_decide(preflight["policy_tool"], preflight["policy_args"])

		# destructive calls always ask

		is_destructive = bool(preflight.get("destructive"))
		if is_destructive and action != DENY:

			# deny or ask by default

			action = DENY if self.policy._default_find("destructive") == DENY else ASK

			# prefer the specific reason

			reason = preflight.get("destructive_reason") or "potentially destructive change"
		elif action == ALLOW and preflight.get("caution"):

			# caution forces an ask

			action, reason = ASK, preflight["caution"]
		approval_key = key
		if action == DENY:
			self.interface.denial_show(preflight["summary"], reason)
			return f"denied: {reason}. Do not retry this operation."
		if action == ASK and approval_key not in self.always:
			asked = time.monotonic()
			answer = self.interface.approval_ask(preflight["summary"], reason, preflight.get("diff", ""))
			turn.approval_seconds += time.monotonic() - asked

			# remember only safe approvals

			if answer == "always" and not is_destructive and not (preflight["policy_args"] or {}).get("write"):
				self.always.add(approval_key)
				try:
					self.policy.approval_save(approval_key)
				except OSError as error:
					self.interface.message_show("warning", f"Approval kept for this session only: {detail_format(error)}.")
			elif answer not in ("yes", "always"):
				self.interface.denial_show(preflight["summary"], "you declined it")
				return "denied: user declined this operation. Do not retry it; ask the user or choose another approach."
		self.interface.tool_announce(preflight["summary"])
		began = time.monotonic()
		raw = self.tools.tool_run(name, arguments)
		turn.tool_seconds += time.monotonic() - began
		if name in ("edit", "write", "shell") and not raw.startswith(("error", "denied")):
			self.is_changed = True
		model_text, truncated = text_clip(raw, self.configuration["tool_characters"])
		if truncated:
			turn.truncated_results += 1
		self.interface.result_show(raw, truncated, time.monotonic() - began)
		return model_text
