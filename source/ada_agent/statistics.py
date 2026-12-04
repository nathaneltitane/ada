# token and timing statistics

from __future__ import annotations

import time
from dataclasses import dataclass, asdict, field

from .messages import (DETAIL_ESTIMATED, DETAIL_MEASURED, DETAIL_NOT_MEASURED, DETAIL_UNAVAILABLE, DETAIL_UTILIZATION, LABEL_STATISTIC_APPROVAL, LABEL_STATISTIC_BYTES,
	LABEL_STATISTIC_CACHED, LABEL_STATISTIC_CONTEXT, LABEL_STATISTIC_ELAPSED, LABEL_STATISTIC_EVALUATION, LABEL_STATISTIC_GENERATED,
	LABEL_STATISTIC_GENERATION, LABEL_STATISTIC_GENERATION_RATE, LABEL_STATISTIC_INFERENCE, LABEL_STATISTIC_LOADING, LABEL_STATISTIC_PASSES,
	LABEL_STATISTIC_PROMPT_PROCESSED, LABEL_STATISTIC_PROMPT_SENT, LABEL_STATISTIC_PRUNING, LABEL_STATISTIC_READING_RATE, LABEL_STATISTIC_TOOL_CALLS,
	LABEL_STATISTIC_TOOL_EXECUTION, LABEL_STATISTIC_TRUNCATED, LABEL_STATISTIC_UTILIZATION, LABEL_STATISTIC_WAITING, UNIT_SECONDS_PRECISE,
	UNIT_TOKENS_RATE)

SECONDS_PER_NANOSECOND = 1e-9

# rows filled by tools only

ROWS_TOOLS = (LABEL_STATISTIC_TOOL_CALLS, LABEL_STATISTIC_TOOL_EXECUTION, LABEL_STATISTIC_APPROVAL, LABEL_STATISTIC_TRUNCATED)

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

	def summary_render(self, context_limit: int, title: str = "", is_tools: bool = True) -> str:

		# use to describe the statistics

		text_cached = DETAIL_UNAVAILABLE if self.cached_tokens is None else str(self.cached_tokens)
		count_processed = self.prompt_tokens - (self.cached_tokens or 0)
		rate_prompt = count_processed / self.prompt_evaluation_seconds if self.prompt_evaluation_seconds > 0 else None
		rate_generation = self.rate_compute()
		rate_bytes = self.bytes_compute()
		percent_utilization = 100.0 * self.latest_context_tokens / context_limit if context_limit else 0.0
		text_kind = DETAIL_ESTIMATED if self.context_estimated else DETAIL_MEASURED
		seconds_inference = self.load_seconds + self.prompt_evaluation_seconds + self.generation_seconds
		rows_summary = [
			(LABEL_STATISTIC_PASSES, self.passes),
			(LABEL_STATISTIC_TOOL_CALLS, self.tool_calls),
			(LABEL_STATISTIC_PROMPT_SENT, self.prompt_tokens),
			(LABEL_STATISTIC_CACHED, text_cached),
			(LABEL_STATISTIC_PROMPT_PROCESSED, count_processed),
			(LABEL_STATISTIC_CONTEXT.format(text_kind), self.latest_context_tokens),
			(LABEL_STATISTIC_UTILIZATION, DETAIL_UTILIZATION.format(percent_utilization, context_limit)),
			(LABEL_STATISTIC_GENERATED, self.generated_tokens),
			(LABEL_STATISTIC_LOADING, UNIT_SECONDS_PRECISE.format(self.load_seconds)),
			(LABEL_STATISTIC_EVALUATION, UNIT_SECONDS_PRECISE.format(self.prompt_evaluation_seconds)),
			(LABEL_STATISTIC_GENERATION, UNIT_SECONDS_PRECISE.format(self.generation_seconds)),
			(LABEL_STATISTIC_INFERENCE, UNIT_SECONDS_PRECISE.format(seconds_inference)),
			(LABEL_STATISTIC_TOOL_EXECUTION, UNIT_SECONDS_PRECISE.format(self.tool_seconds)),
			(LABEL_STATISTIC_APPROVAL, UNIT_SECONDS_PRECISE.format(self.approval_seconds)),
			(LABEL_STATISTIC_WAITING, UNIT_SECONDS_PRECISE.format(self.waiting_compute())),
			(LABEL_STATISTIC_ELAPSED, UNIT_SECONDS_PRECISE.format(self.elapsed_seconds)),
			(LABEL_STATISTIC_READING_RATE, DETAIL_NOT_MEASURED if rate_prompt is None else UNIT_TOKENS_RATE.format(rate_prompt)),
			(LABEL_STATISTIC_GENERATION_RATE, DETAIL_NOT_MEASURED if rate_generation is None else UNIT_TOKENS_RATE.format(rate_generation)),
			(LABEL_STATISTIC_BYTES, DETAIL_NOT_MEASURED if rate_bytes is None else f"{rate_bytes:.1f}"),
			(LABEL_STATISTIC_TRUNCATED, self.truncated_results),
			(LABEL_STATISTIC_PRUNING, self.prune_events),
		]
		if not is_tools:
			rows_summary = [row_summary for row_summary in rows_summary if row_summary[0] not in ROWS_TOOLS]
		text_heading = f"{title}\n" if title else ""
		return text_heading + "\n".join(f"  {row_name:<44}{row_value}" for row_name, row_value in rows_summary)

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
