# context budget and pruning

from __future__ import annotations

import json

CHARACTERS_PER_TOKEN = 3.5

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
				list_problems.append(f"message {index}: {len(calls)} tool calls without matching results")
			index += 1 + len(calls)
			continue
		if message.get("role") == "tool":
			list_problems.append(f"message {index}: orphan tool result")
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
							"content": "[interrupted: not executed]"})
				count_repairs += 1
	messages[:] = messages_repaired
	return count_repairs

# context budget keeper

class ContextManager:
	def __init__(self, limit: int, output: int, prune_at: float, prune_to: float, tools: list[dict]):

		# use to set up the context budget

		self.limit = limit
		self.output = output
		self.prune_at = prune_at
		self.prune_to = prune_to
		self.tools = tools
		self.ratio = 1.0

	def ratio_calibrate(self, messages: list[dict], measured: int) -> None:

		# use to learn tokens per character

		estimate = tokens_estimate(messages, self.tools)
		if estimate > 0 and measured > 0:
			self.ratio = min(2.0, max(0.5, measured / estimate))

	def tokens_count(self, messages: list[dict]) -> int:

		# use to count tokens in use

		return int(tokens_estimate(messages, self.tools) * self.ratio)

	def budget_compute(self) -> int:

		# use to compute the prompt budget

		return self.limit - self.output

	# pruning

	@staticmethod
	def _turns_find(messages: list[dict]) -> list[int]:

		# use to find where turns start

		return [index for index, item in enumerate(messages) if item.get("role") == "user" and not item.get("_digest") and not item.get("_note")]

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
		count_changed = 0
		for index in indices_victims:
			text_body = messages[index].get("content") or ""
			if len(text_body) <= 120:
				continue
			text_first_line = text_body.strip().splitlines()[0][:80] if text_body.strip() else ""
			messages[index] = {**messages[index], "content": f"[pruned {len(text_body)} chars] {text_first_line}", "_pruned": True}
			count_changed += 1
		return count_changed

	def _turns_drop(self, messages: list[dict]) -> int:

		# use to drop the oldest turns

		indices_start = self._turns_find(messages)
		if len(indices_start) < 2:
			return 0
		index_first_kept = indices_start[-1]
		dropped = messages[1:index_first_kept] if messages and messages[0].get("role") == "system" else messages[:index_first_kept]
		lines_requests = []
		for item in dropped:

			# read digests kept as messages

			if item.get("_digest"):
				lines_requests.append(item["content"].split("\n", 1)[1] if "\n" in item["content"] else "")
				continue

			# skip notes added by ada

			if item.get("_note"):
				continue

			# read digests kept on requests

			if item.get("_digest_text"):
				lines_requests.append(item["_digest_text"])
			if item.get("role") == "user":
				lines_requests.append("- " + (item.get("_request", item.get("content")) or "").strip().replace("\n", " ")[:100])
		text_digest = "\n".join(line_request for line_request in lines_requests if line_request)[-1500:]
		message_kept = messages[index_first_kept]
		text_request = message_kept.get("_request", message_kept.get("content") or "")

		# merge into one user message

		messages[index_first_kept] = {**message_kept, "_digest_text": text_digest, "_request": text_request,
								"content": f"[earlier requests pruned from context]\n{text_digest}\n\n[current request]\n{text_request}"}
		messages_head = messages[:1] if messages and messages[0].get("role") == "system" else []
		messages[:] = messages_head + messages[index_first_kept:]
		return len(dropped)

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
