# context budget and pruning

from __future__ import annotations

import json

CHARS_PER_TOKEN = 3.5

def tokens_estimate(messages: list[dict], tools: list[dict] | None = None) -> int:

	# use to estimate tokens from text

	chars = 0
	for message in messages:
		chars += len(message.get("content") or "") + 8
		for call in message.get("tool_calls") or []:
			chars += len(json.dumps(call.get("function", {}), separators=(",", ":")))
	if tools:
		chars += len(json.dumps(tools, separators=(",", ":")))
	return int(chars / CHARS_PER_TOKEN)

def messages_validate(messages: list[dict]) -> list[str]:

	# use to list broken tool exchanges

	problems = []
	index = 0
	while index < len(messages):
		message = messages[index]
		calls = message.get("tool_calls") or []
		if message.get("role") == "assistant" and calls:
			following = messages[index + 1:index + 1 + len(calls)]
			if len(following) != len(calls) or any(item.get("role") != "tool" for item in following):
				problems.append(f"message {index}: {len(calls)} tool calls without matching results")
			index += 1 + len(calls)
			continue
		if message.get("role") == "tool":
			problems.append(f"message {index}: orphan tool result")
		index += 1
	return problems

def messages_repair(messages: list[dict]) -> int:

	# use to repair an interrupted history

	repairs = 0
	out: list[dict] = []
	index = 0
	while index < len(messages):
		message = messages[index]
		calls = message.get("tool_calls") or []
		if message.get("role") == "tool":
			# drop orphan result

			repairs += 1
			index += 1
			continue
		out.append(message)
		index += 1
		if message.get("role") == "assistant" and calls:
			have = 0
			while have < len(calls) and index < len(messages) and messages[index].get("role") == "tool":
				out.append(messages[index])
				index += 1
				have += 1
			for call in calls[have:]:
				out.append({"role": "tool", "tool_name": call.get("function", {}).get("name", ""),
							"content": "[interrupted: not executed]"})
				repairs += 1
	messages[:] = out
	return repairs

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

	# -- pruning ------------------------------------------------------------

	@staticmethod
	def _turns_find(messages: list[dict]) -> list[int]:

		# use to find where turns start

		return [index for index, item in enumerate(messages) if item.get("role") == "user" and not item.get("_digest")]

	def _results_stub(self, messages: list[dict], keep_last: int) -> int:

		# use to shorten old tool results

		indices = [index for index, item in enumerate(messages) if item.get("role") == "tool" and not item.get("_pruned")]
		victims = indices[:-keep_last] if keep_last else indices
		changed = 0
		for index in victims:
			body = messages[index].get("content") or ""
			if len(body) <= 120:
				continue
			first = body.strip().splitlines()[0][:80] if body.strip() else ""
			messages[index] = {**messages[index], "content": f"[pruned {len(body)} chars] {first}", "_pruned": True}
			changed += 1
		return changed

	def _turns_drop(self, messages: list[dict]) -> int:

		# use to drop the oldest turns

		starts = self._turns_find(messages)
		if len(starts) < 2:
			return 0
		first_kept = starts[-1]
		dropped = messages[1:first_kept] if messages and messages[0].get("role") == "system" else messages[:first_kept]
		requests = []
		for item in dropped:

			# older sessions kept the digest as its own message

			if item.get("_digest"):
				requests.append(item["content"].split("\n", 1)[1] if "\n" in item["content"] else "")
				continue

			# an earlier digest rides on its request

			if item.get("_digest_text"):
				requests.append(item["_digest_text"])
			if item.get("role") == "user":
				requests.append("- " + (item.get("_request", item.get("content")) or "").strip().replace("\n", " ")[:100])
		text_digest = "\n".join(request for request in requests if request)[-1500:]
		kept = messages[first_kept]
		request = kept.get("_request", kept.get("content") or "")

		# one user message, so roles keep alternating

		messages[first_kept] = {**kept, "_digest_text": text_digest, "_request": request,
								"content": f"[earlier requests pruned from context]\n{text_digest}\n\n[current request]\n{request}"}
		head = messages[:1] if messages and messages[0].get("role") == "system" else []
		messages[:] = head + messages[first_kept:]
		return len(dropped)

	def messages_prune(self, messages: list[dict]) -> tuple[bool, bool]:

		# use to fit messages in the budget

		# shares of the prompt budget, the same limit as the hard stop

		if self.tokens_count(messages) <= self.prune_at * self.budget_compute():
			return False, False
		target = self.prune_to * self.budget_compute()
		pruned = False
		steps = (
			lambda: self._results_stub(messages, keep_last=2),
			lambda: self._turns_drop(messages),
			lambda: self._results_stub(messages, keep_last=1),
			lambda: self._results_stub(messages, keep_last=0),
		)
		for step in steps:
			if step():
				pruned = True
			if self.tokens_count(messages) <= target:
				break
		exhausted = self.tokens_count(messages) > self.budget_compute()
		return pruned, exhausted
