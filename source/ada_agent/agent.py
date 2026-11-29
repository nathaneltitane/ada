# agent loop with tool calls

from __future__ import annotations

import json
import time
from typing import Callable

from . import memory as module_memory
from . import ollama as module_ollama
from .context import ContextManager, tokens_estimate, messages_repair
from .messages import detail_format
from .permissions import ALLOW, ASK, DENY, Policy
from .stats import Stats
from .tools import TOOLS, Tools

def text_clip(text: str, limit: int) -> tuple[str, bool]:

	# use to keep head and tail

	if len(text) <= limit:
		return text, False
	tail = max(200, limit // 4)
	head = max(0, limit - tail - 60)
	omitted = len(text) - head - tail
	return f"{text[:head]}\n[... {omitted} chars omitted; narrow the request ...]\n{text[-tail:]}", True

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
		self.session_stats = Stats()
		self.always: set[str] = policy.approvals_load() if policy else set()
		self.is_changed = False

		# prompt length of the previous pass

		self.prompt_previous = 0
		self.context = ContextManager(configuration["context"], configuration["output"], configuration["prune_at"], configuration["prune_to"], self.definitions)
		self.last_turn: Stats | None = None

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

		turn = Stats()
		started = time.monotonic()
		stop = "done"
		text = ""
		seen: dict[str, int] = {}
		self.is_changed = False

		# matching memory topics ride on the request, the instructions stay cached

		hint = module_memory.hint_build(self.tools.directory_memory, user_text) if self.tools and self.tools.directory_memory else ""
		self.messages.append({"role": "user", "content": user_text + hint})
		try:
			for step in range(self.configuration["max_steps"]):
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
				sent_estimate = tokens_estimate(full, self.definitions)
				message, final = self.chat(self.configuration, full, self.definitions, self.interface.stream, getattr(self.interface, "thinking_stream", None))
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
				text = message.get("content", "")
				calls = message.get("tool_calls") or []
				if final.get("done_reason") == "length" and not calls:
					stop = "the answer hit the length limit. Raise 'output' in the settings to allow longer answers."
				if not calls:
					break
				self.interface.stream_end()
				for call in calls:
					function = call.get("function", {})
					name, arguments = function.get("name", ""), function.get("arguments", {})
					if isinstance(arguments, str):
						try:
							arguments = json.loads(arguments)
						except ValueError:
							arguments = {}
					result = self._call_execute(name, arguments if isinstance(arguments, dict) else {}, turn, seen)
					self.messages.append({"role": "tool", "tool_name": name, "content": result})
			else:
				stop = f"the request took {self.configuration['max_steps']} steps, the most allowed. Send a follow-up to continue."
		except KeyboardInterrupt:
			messages_repair(self.messages)
			stop = "interrupted"
			raise
		finally:
			turn.elapsed_s = time.monotonic() - started
			self.last_turn = turn
			self.session_stats.statistics_merge(turn)
		return {"text": text, "stop": stop, "stats": turn}

	# -- tool execution -----------------------------------------------------

	def _call_execute(self, name: str, arguments: dict, turn: Stats, seen: dict) -> str:

		# use to check and run one tool call

		turn.tool_calls += 1
		key = name + json.dumps(arguments, sort_keys=True, default=str)
		seen[key] = seen.get(key, 0) + 1
		if seen[key] > 2:
			return "error: identical call repeated 3 times; try a different approach or answer with what you have"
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
			turn.approval_s += time.monotonic() - asked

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
		turn.tool_s += time.monotonic() - began
		if name in ("edit", "write", "shell") and not raw.startswith(("error", "denied")):
			self.is_changed = True
		model_text, truncated = text_clip(raw, self.configuration["tool_chars"])
		if truncated:
			turn.truncated_results += 1
		self.interface.result_show(raw, truncated, time.monotonic() - began)
		return model_text
