# token and timing statistics

from __future__ import annotations

import time
from dataclasses import dataclass, asdict

SECONDS_PER_NANOSECOND = 1e-9

# rows only tools fill

ROWS_TOOLS = ("Tool calls", "Tool execution", "Approval waiting", "Truncated tool responses")

# turn statistics

@dataclass
class Statistics:
	passes: int = 0
	tool_calls: int = 0

	# prompt tokens over all passes

	prompt_tokens: int = 0
	generated_tokens: int = 0

	# none when not reported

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

	def inference_add(self, final: dict) -> None:

		# use to add one inference pass

		self.passes += 1
		self.prompt_tokens += int(final.get("prompt_eval_count") or 0)
		self.generated_tokens += int(final.get("eval_count") or 0)
		self.load_seconds += (final.get("load_duration") or 0) * SECONDS_PER_NANOSECOND
		self.prompt_evaluation_seconds += (final.get("prompt_eval_duration") or 0) * SECONDS_PER_NANOSECOND
		self.generation_seconds += (final.get("eval_duration") or 0) * SECONDS_PER_NANOSECOND
		if final.get("prompt_eval_count") is not None:
			self.latest_context_tokens = int(final.get("prompt_eval_count") or 0) + int(final.get("eval_count") or 0)
			self.context_estimated = False

	def cache_add(self, count: int) -> None:

		# use to add tokens read from the cache

		self.cached_tokens = (self.cached_tokens or 0) + count

	def statistics_merge(self, other: "Statistics") -> None:

		# use to add another set of statistics

		for key, value in asdict(other).items():
			if key in ("cached_tokens", "latest_context_tokens", "context_estimated"):
				continue
			setattr(self, key, getattr(self, key) + value)
		if other.cached_tokens is not None:
			self.cache_add(other.cached_tokens)
		self.latest_context_tokens = other.latest_context_tokens or self.latest_context_tokens
		self.context_estimated = other.context_estimated

	def rate_compute(self) -> float | None:

		# use to compute tokens per second

		return self.generated_tokens / self.generation_seconds if self.generation_seconds > 0 else None

	def summary_render(self, context_limit: int, title: str = "", is_tools: bool = True) -> str:

		# use to describe the statistics - a chat leaves out the tool rows

		cached = "unavailable" if self.cached_tokens is None else str(self.cached_tokens)
		processed = self.prompt_tokens - (self.cached_tokens or 0)
		rate_prompt = processed / self.prompt_evaluation_seconds if self.prompt_evaluation_seconds > 0 else None
		rate = self.rate_compute()
		utilization = 100.0 * self.latest_context_tokens / context_limit if context_limit else 0.0
		kind = "estimated" if self.context_estimated else "measured"
		seconds_inference = self.load_seconds + self.prompt_evaluation_seconds + self.generation_seconds
		rows = [
			("Inference passes", self.passes),
			("Tool calls", self.tool_calls),
			("Prompt tokens sent (sum over passes)", self.prompt_tokens),
			("Cached tokens (estimated)", cached),
			("Prompt tokens processed", processed),
			(f"Latest context tokens ({kind})", self.latest_context_tokens),
			("Context utilization", f"{utilization:.1f}% of {context_limit}"),
			("Generated tokens", self.generated_tokens),
			("Model loading", f"{self.load_seconds:.2f} seconds"),
			("Prompt evaluation", f"{self.prompt_evaluation_seconds:.2f} seconds"),
			("Generation", f"{self.generation_seconds:.2f} seconds"),
			("Inference total", f"{seconds_inference:.2f} seconds"),
			("Tool execution", f"{self.tool_seconds:.2f} seconds"),
			("Approval waiting", f"{self.approval_seconds:.2f} seconds"),
			("Total elapsed", f"{self.elapsed_seconds:.2f} seconds"),
			("Reading rate", "not measured" if rate_prompt is None else f"{rate_prompt:.1f} tokens/s"),
			("Generation rate", "not measured" if rate is None else f"{rate:.1f} tokens/s"),
			("Truncated tool responses", self.truncated_results),
			("Context pruning events", self.prune_events),
		]
		if not is_tools:
			rows = [row for row in rows if row[0] not in ROWS_TOOLS]
		heading = f"{title}\n" if title else ""
		return heading + "\n".join(f"  {row_name:<44}{row_value}" for row_name, row_value in rows)

	def dictionary_create(self) -> dict:

		# use to export as a dictionary

		return asdict(self)

	@classmethod
	def dictionary_load(cls, data: dict) -> "Statistics":

		# use to import from a dictionary

		known = {row_name: row_value for row_name, row_value in (data or {}).items() if row_name in cls.__dataclass_fields__}
		return cls(**known)

# wall clock timer

class Timer:
	def __init__(self):

		# use to start the timer

		self.start = time.monotonic()

	def seconds_elapsed(self) -> float:

		# use to read elapsed seconds

		return time.monotonic() - self.start
