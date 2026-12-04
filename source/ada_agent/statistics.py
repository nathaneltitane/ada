# token and timing statistics

from __future__ import annotations

import time
from dataclasses import dataclass, asdict, field

from .messages import (DETAIL_NOT_MEASURED, ITEM_RATE_BYTES_NONE, ITEM_STATISTIC_CACHED, ITEM_STATISTIC_CACHED_NONE, ITEM_STATISTIC_CONTEXT,
	ITEM_STATISTIC_CONTEXT_ESTIMATED, ITEM_STATISTIC_RATE, ITEM_STATISTIC_SENT, ITEM_STATISTIC_TIME, LABEL_ITEM_BYTES, LABEL_RATE_GENERATION,
	LABEL_RATE_READING, LABEL_STATISTICS_RATES, LABEL_STATISTICS_TIMES, LABEL_STATISTICS_TRIMMING, LABEL_TIME_APPROVALS, LABEL_TIME_EVALUATION,
	LABEL_TIME_GENERATION, LABEL_TIME_INFERENCE, LABEL_TIME_LOADING, LABEL_TIME_TOOLS, LABEL_TIME_TOTAL, LABEL_TIME_WAITING, UNIT_PASS, UNIT_PRUNING,
	UNIT_SECONDS_PRECISE, UNIT_TOKENS_RATE, UNIT_TOOL_CALL, UNIT_TRUNCATED, count_build, items_join)

SECONDS_PER_NANOSECOND = 1e-9

# turn statistics

@dataclass
class Statistics:
	passes: int = 0
	tool_calls: int = 0

	# prompt tokens over all passes

	prompt_tokens: int = 0

	# prompt bytes over all passes

	prompt_bytes: int = 0
	generated_tokens: int = 0

	# none when unreported

	cached_tokens: int | None = None
	load_seconds: float = 0.0
	prompt_evaluation_seconds: float = 0.0
	generation_seconds: float = 0.0
	tool_seconds: float = 0.0
	approval_seconds: float = 0.0
	elapsed_seconds: float = 0.0
	truncated_results: int = 0
	prune_events: int = 0

	# last measured context size

	latest_context_tokens: int = 0
	context_estimated: bool = False

	# tools called, each name once in calling order

	tool_names: list[str] = field(default_factory=list)

	def tool_add(self, name: str) -> None:

		# use to count one tool call

		self.tool_calls += 1
		if name not in self.tool_names:
			self.tool_names.append(name)

	def inference_add(self, chunk_final: dict, count_bytes: int = 0) -> None:

		# use to add one inference pass

		self.passes += 1
		if chunk_final.get("prompt_eval_count"):
			self.prompt_bytes += count_bytes
		self.prompt_tokens += int(chunk_final.get("prompt_eval_count") or 0)
		self.generated_tokens += int(chunk_final.get("eval_count") or 0)
		self.load_seconds += (chunk_final.get("load_duration") or 0) * SECONDS_PER_NANOSECOND
		self.prompt_evaluation_seconds += (chunk_final.get("prompt_eval_duration") or 0) * SECONDS_PER_NANOSECOND
		self.generation_seconds += (chunk_final.get("eval_duration") or 0) * SECONDS_PER_NANOSECOND
		if chunk_final.get("prompt_eval_count") is not None:
			self.latest_context_tokens = int(chunk_final.get("prompt_eval_count") or 0) + int(chunk_final.get("eval_count") or 0)
			self.context_estimated = False

	def cache_add(self, count: int) -> None:

		# use to add tokens read from the cache

		self.cached_tokens = (self.cached_tokens or 0) + count

	def statistics_merge(self, statistics_other: "Statistics") -> None:

		# use to add other statistics

		for name_field, value_field in asdict(statistics_other).items():
			if name_field in ("cached_tokens", "latest_context_tokens", "context_estimated", "tool_names"):
				continue
			setattr(self, name_field, getattr(self, name_field) + value_field)
		if statistics_other.cached_tokens is not None:
			self.cache_add(statistics_other.cached_tokens)
		self.latest_context_tokens = statistics_other.latest_context_tokens or self.latest_context_tokens
		self.context_estimated = statistics_other.context_estimated
		self.tool_names += [name for name in statistics_other.tool_names if name not in self.tool_names]

	def rate_compute(self) -> float | None:

		# use to compute tokens per second

		return self.generated_tokens / self.generation_seconds if self.generation_seconds > 0 else None

	def bytes_compute(self) -> float | None:

		# use to compute prompt bytes per token

		return self.prompt_bytes / self.prompt_tokens if self.prompt_bytes and self.prompt_tokens else None

	def waiting_compute(self) -> float:

		# use to compute time spent waiting for the model

		seconds_inference = self.load_seconds + self.prompt_evaluation_seconds + self.generation_seconds
		return max(0.0, self.elapsed_seconds - seconds_inference - self.tool_seconds - self.approval_seconds)

	def total_lines(self, context_limit: int, label: str, is_tools: bool = True) -> list[str]:

		# use to describe the totals as one item line

		items_total = [count_build(self.passes, *UNIT_PASS)]
		if is_tools:
			items_total.append(count_build(self.tool_calls, *UNIT_TOOL_CALL))
		items_total.append(ITEM_STATISTIC_SENT.format(self.prompt_tokens))
		items_total.append(ITEM_STATISTIC_CACHED_NONE if self.cached_tokens is None else ITEM_STATISTIC_CACHED.format(self.cached_tokens))
		items_total.append((ITEM_STATISTIC_CONTEXT_ESTIMATED if self.context_estimated else ITEM_STATISTIC_CONTEXT).format(self.latest_context_tokens, context_limit))
		return [items_join(label, items_total)]

	def detail_lines(self, is_tools: bool = True) -> list[str]:

		# use to describe times, rates and trimming as item lines

		count_processed = self.prompt_tokens - (self.cached_tokens or 0)
		rate_prompt = count_processed / self.prompt_evaluation_seconds if self.prompt_evaluation_seconds > 0 else None
		rate_generation = self.rate_compute()
		rate_bytes = self.bytes_compute()
		seconds_inference = self.load_seconds + self.prompt_evaluation_seconds + self.generation_seconds
		rows_times = [(LABEL_TIME_LOADING, self.load_seconds), (LABEL_TIME_EVALUATION, self.prompt_evaluation_seconds),
					  (LABEL_TIME_GENERATION, self.generation_seconds), (LABEL_TIME_INFERENCE, seconds_inference)]
		if is_tools:
			rows_times += [(LABEL_TIME_TOOLS, self.tool_seconds), (LABEL_TIME_APPROVALS, self.approval_seconds)]
		rows_times += [(LABEL_TIME_WAITING, self.waiting_compute()), (LABEL_TIME_TOTAL, self.elapsed_seconds)]
		items_times = [ITEM_STATISTIC_TIME.format(label_time, UNIT_SECONDS_PRECISE.format(seconds)) for label_time, seconds in rows_times]
		items_rates = [ITEM_STATISTIC_RATE.format(LABEL_RATE_READING, DETAIL_NOT_MEASURED if rate_prompt is None else UNIT_TOKENS_RATE.format(rate_prompt)),
					   ITEM_STATISTIC_RATE.format(LABEL_RATE_GENERATION, DETAIL_NOT_MEASURED if rate_generation is None else UNIT_TOKENS_RATE.format(rate_generation)),
					   ITEM_RATE_BYTES_NONE if rate_bytes is None else LABEL_ITEM_BYTES.format(rate_bytes)]
		items_trimming = [count_build(self.prune_events, *UNIT_PRUNING)]
		if is_tools:
			items_trimming.insert(0, count_build(self.truncated_results, *UNIT_TRUNCATED))
		return [items_join(LABEL_STATISTICS_TIMES, items_times), items_join(LABEL_STATISTICS_RATES, items_rates), items_join(LABEL_STATISTICS_TRIMMING, items_trimming)]

	def dictionary_create(self) -> dict:

		# use to export as a dictionary

		return asdict(self)

	@classmethod
	def dictionary_load(cls, dictionary_source: dict) -> "Statistics":

		# use to import from a dictionary

		fields_known = {name_field: value_field for name_field, value_field in (dictionary_source or {}).items() if name_field in cls.__dataclass_fields__}
		return cls(**fields_known)

# wall clock timer

class Timer:
	def __init__(self):

		# use to start the timer

		self.time_start = time.monotonic()

	def seconds_elapsed(self) -> float:

		# use to read elapsed seconds

		return time.monotonic() - self.time_start
