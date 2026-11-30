#!/usr/bin/env python3
import argparse, json, os, shutil, subprocess, sys, tempfile, time


# help text

text_description = """ADA benchmark utility.

  benchmark.py offline                      deterministic measurements, no model needed
  benchmark.py live [--repository PATH] [--cold]  benchmarks A-F against the local Ollama instance

Live runs drive the real `ada` executable with `-p ... --json-statistics`, so they measure
exactly what a user gets. Timings are wall-clock for the complete request (all passes,
tools and approvals), alongside the final-pass inference numbers for comparison with
ADA 0.1 and OpenCode figures. Nothing here modifies a real repository: C, E and F use
temporary fixtures; D is read-only and verifies the repository is unchanged afterwards."""

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADA = os.path.join(ROOT, "ada")
sys.path.insert(0, os.path.join(ROOT, "source"))

def ada_run(path_workspace, prompt, environment_run, extra=(), timeout=900):

	# use to run one prompt through ada

	time_begin = time.monotonic()
	process = subprocess.run([sys.executable, ADA, "-w", path_workspace, "-p", prompt, "--json-statistics", "-v", "1", *extra],
						  capture_output=True, text=True, env=environment_run, timeout=timeout)
	seconds_wall = time.monotonic() - time_begin
	data = None
	for line in reversed(process.stdout.strip().splitlines()):
		try:
			data = json.loads(line)
			break
		except ValueError:
			continue
	return {"rc": process.returncode, "wall_seconds": round(seconds_wall, 2), "data": data, "stderr": process.stderr[-800:]}

def result_summarize(result):

	# use to keep the measured fields

	if not result["data"]:
		return {"error": result["stderr"] or "no output", "rc": result["rc"]}
	stats = result["data"]["statistics"]
	return {"rc": result["rc"], "stop": result["data"]["stop"], "answer": result["data"]["text"][:300], "wall_seconds": result["wall_seconds"],
			"passes": stats["passes"], "tool_calls": stats["tool_calls"], "prompt_tokens_sum": stats["prompt_tokens"],
			"generated": stats["generated_tokens"], "latest_context": stats["latest_context_tokens"],
			"context_estimated": stats["context_estimated"], "load_seconds": round(stats["load_seconds"], 2),
			"prompt_evaluation_seconds": round(stats["prompt_evaluation_seconds"], 2), "generation_seconds": round(stats["generation_seconds"], 2),
			"tool_seconds": round(stats["tool_seconds"], 2), "approval_seconds": round(stats["approval_seconds"], 2),
			"elapsed_seconds": round(stats["elapsed_seconds"], 2), "truncated": stats["truncated_results"], "prunes": stats["prune_events"],
			"cached_tokens": "unavailable" if stats["cached_tokens"] is None else stats["cached_tokens"]}

def environment_make(temporary, roots, rules=(), verify=None, model=None):

	# use to build an isolated environment

	from ada_agent import configuration as module_configuration, jsonc as module_jsonc
	directory_configuration = os.path.join(temporary, "configuration")
	os.makedirs(directory_configuration, exist_ok=True)
	base = {}

	# the user's settings file may hold comments

	directory_user = module_configuration.configuration_locate()
	configuration_user = os.path.join(directory_user, "configuration.json")
	if os.path.exists(configuration_user):
		base = module_jsonc.text_parse(open(configuration_user).read())
	base["roots"] = list(roots) + base.get("roots", [])
	if verify:
		base["verify"] = verify
	if model:
		base["model"] = model
	json.dump(base, open(os.path.join(directory_configuration, "configuration.json"), "w"))
	json.dump({"version": 1, "autonomy": "guided", "defaults": {}, "rules": list(rules)}, open(os.path.join(directory_configuration, "permissions.json"), "w"))
	for name in ("system.md", "ignore"):
		source = os.path.join(directory_user, name)
		shutil.copy(source if os.path.exists(source) else os.path.join(ROOT, "resources", "configuration", name), os.path.join(directory_configuration, name))
	return {**os.environ, "ADA_CONFIGURATION_DIRECTORY": directory_configuration, "ADA_DATA_DIRECTORY": os.path.join(temporary, "data")}

def git_run(cwd, *arguments):

	# use to run git quietly

	return subprocess.run(["git", *arguments], cwd=cwd, capture_output=True, text=True,
						  env={**os.environ, "GIT_AUTHOR_NAME": "b", "GIT_AUTHOR_EMAIL": "b@b", "GIT_COMMITTER_NAME": "b", "GIT_COMMITTER_EMAIL": "b@b"})

# ---------------------------------------------------------------- offline

def benchmark_offline(arguments):

	# use to time the tools without model

	from ada_agent import configuration as module_configuration, project, tools as module_tools, context
	from ada_agent.filesystem import Workspace
	measurements = {}
	time_begin = time.monotonic()
	subprocess.run([sys.executable, ADA, "--version"], capture_output=True)
	measurements["startup_seconds"] = round(time.monotonic() - time_begin, 3)
	system = open(os.path.join(ROOT, "resources", "configuration", "system.md")).read() + "\nWorkspace: /home/user/projects/example"
	measurements["initial_prompt_tokens_estimated"] = context.tokens_estimate([{"role": "system", "content": system}], module_tools.TOOLS)
	measurements["tool_schema_chars"] = len(json.dumps(module_tools.TOOLS, separators=(",", ":")))
	with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
		repository = os.path.join(temporary, "big")
		for index in range(arguments.files):
			directory = os.path.join(repository, f"mod{index % 200}", f"sub{index % 7}")
			os.makedirs(directory, exist_ok=True)
			with open(os.path.join(directory, f"f{index}.cpp"), "w") as handle:
				handle.write("// file\nint helper%d() { return %d; }\n" % (index, index) * 20)
		with open(os.path.join(repository, "app.pro"), "w") as handle:
			handle.write("TEMPLATE = app\nTARGET = big\nSOURCES += mod0/sub0/f0.cpp\n")
		with open(os.path.join(repository, "mod0/sub0/f0.cpp"), "a") as handle:
			handle.write("int main(int argc, char **argv) { return 0; }\n")
		git_run(repository, "init", "-q")
		git_run(repository, "add", "-A")
		git_run(repository, "commit", "-qm", "x")
		configuration, _ = module_configuration.configuration_load(None, {"roots": [temporary]})
		workspace = Workspace(repository, configuration["roots"], module_configuration.configuration_locate())
		tools = module_tools.Tools(workspace, configuration, os.path.join(temporary, "data"))
		def duration_measure(label, function):

			# use to time one call

			time_start = time.monotonic()
			result = function()
			measurements[label] = {"s": round(time.monotonic() - time_start, 3), "result_chars": len(result)}
			return result

		measurements["fixture_files"] = arguments.files
		duration_measure("project_cold", lambda: tools.tool_run("project", {}))
		information = project.project_identify(workspace, os.path.join(temporary, "data"))
		measurements["project_top_entry"] = information["entry_points"][0]["path"] if information["entry_points"] else None
		duration_measure("project_cached", lambda: tools.tool_run("project", {}))
		duration_measure("list_root", lambda: tools.tool_run("list", {}))
		duration_measure("glob_cpp_limit100", lambda: tools.tool_run("glob", {"pattern": "**/*.cpp"}))
		duration_measure("grep_main_limit50", lambda: tools.tool_run("grep", {"pattern": r"int main\("}))
		duration_measure("grep_nomatch_full_scan", lambda: tools.tool_run("grep", {"pattern": "zzz_no_such_token"}))
	measurements["note"] = "measured on the machine running this script; deterministic tools only, no model involved"
	path = os.path.join(ROOT, "benchmarks", "results")
	os.makedirs(path, exist_ok=True)
	path = os.path.join(path, time.strftime("offline-%Y%m%d-%H%M%S.json"))
	json.dump(measurements, open(path, "w"), indent=1)
	print(json.dumps(measurements, indent=1))
	print("saved", path)
	return measurements

# ---------------------------------------------------------------- live

def benchmark_live(arguments):

	# use to run the model benchmarks

	results = {"model": None, "benchmarks": {}}
	with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temporary:
		temporary = os.path.realpath(temporary)
		fixture = os.path.join(temporary, "fixture")
		os.makedirs(fixture)
		open(os.path.join(fixture, "hello.txt"), "w").write("hi\n")
		git_run(fixture, "init", "-q")
		git_run(fixture, "add", "-A")
		git_run(fixture, "commit", "-qm", "init")
		rules = [{"action": "allow", "tool": "shell", "argv": ["git", "status", "--short"]}]
		environment_benchmark = environment_make(temporary, [temporary] + ([arguments.repository] if arguments.repository else []), rules, model=arguments.model)
		if arguments.cold:
			model = arguments.model or json.load(open(os.path.join(environment_benchmark["ADA_CONFIGURATION_DIRECTORY"], "configuration.json"))).get("model", "qwen3-coder:30b")
			subprocess.run(["ollama", "stop", model], capture_output=True)
		results["benchmarks"]["A_initial"] = result_summarize(ada_run(fixture, "Reply exactly OK.", environment_benchmark, ["--no-session"]))
		results["benchmarks"]["B_warm"] = result_summarize(ada_run(fixture, "Reply exactly OK.", environment_benchmark, ["--no-session"]))
		results["benchmarks"]["C_git_status"] = result_summarize(ada_run(fixture, "Execute git status --short using the shell tool and report the result.", environment_benchmark, ["--no-session"]))
		if arguments.repository:
			before = git_run(arguments.repository, "status", "--porcelain").stdout
			result = result_summarize(ada_run(arguments.repository, "Inspect the repository structure and identify the main application entry point. Do not modify any files. Be concise.", environment_benchmark, ["--no-session"]))
			result["expected"] = arguments.expect
			result["answer_contains_expected"] = bool(arguments.expect and result.get("answer") and arguments.expect in result["answer"])
			result["repository_unchanged"] = git_run(arguments.repository, "status", "--porcelain").stdout == before
			results["benchmarks"]["D_discovery"] = result

		# scenario e development task

		directory_development = os.path.join(temporary, "devtask")
		os.makedirs(os.path.join(directory_development, "package"))
		open(os.path.join(directory_development, "package", "__init__.py"), "w").write("")
		open(os.path.join(directory_development, "package", "calculator.py"), "w").write("def average(values):\n    return sum(values) / (len(values) + 1)\n\n\ndef total(values):\n    return sum(values)\n")
		open(os.path.join(directory_development, "test_calculator.py"), "w").write("import unittest\nfrom package.calculator import average, total\n\nclass CalculatorTests(unittest.TestCase):\n    def test_average(self):\n        self.assertEqual(average([2, 4, 6]), 4)\n    def test_total(self):\n        self.assertEqual(total([1, 2]), 3)\n\nif __name__ == '__main__':\n    unittest.main()\n")
		git_run(directory_development, "init", "-q")
		git_run(directory_development, "add", "-A")
		git_run(directory_development, "commit", "-qm", "init")
		command_verify = ["python3", "-B", "-m", "unittest", "-q"]
		environment_scenario_e = environment_make(os.path.join(temporary, "scenario_e"), [temporary], rules=[{"action": "allow", "tool": "verify", "argv": command_verify}], verify={"unit": {"argv": command_verify}}, model=arguments.model)
		result = result_summarize(ada_run(directory_development, "average() in package/calculator.py returns wrong values and test_calculator.py fails. Investigate, fix the defect with a targeted edit, run the verify tool with name 'unit', and report what you changed and the result.", environment_scenario_e, ["--no-session"]))
		check = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=directory_development, capture_output=True, text=True)
		result["independent_test_pass"] = check.returncode == 0
		result["diff"] = git_run(directory_development, "diff", "--stat").stdout.strip()
		results["benchmarks"]["E_dev_task"] = result

		# scenario f context endurance

		directory_endurance = os.path.join(temporary, "directory_endurance")
		for index in range(8):
			os.makedirs(os.path.join(directory_endurance, f"module_{index}"))
			open(os.path.join(directory_endurance, f"module_{index}", "core.py"), "w").write("".join(f"def function_{index}_{number}(value):\n    return value + {number}\n\n" for number in range(60)))
		git_run(directory_endurance, "init", "-q")
		git_run(directory_endurance, "add", "-A")
		git_run(directory_endurance, "commit", "-qm", "init")
		environment_scenario_f = environment_make(os.path.join(temporary, "scenario_f"), [temporary], model=arguments.model)
		steps = []
		for index in range(8):
			extra = ["--resume"] if index else []
			steps.append(result_summarize(ada_run(directory_endurance, f"Read module_{index}/core.py lines 1-120 and tell me the value function_{index}_3 adds. Be concise.", environment_scenario_f, extra)))
		directory_sessions = os.path.join(temporary, "f", "data", "sessions")
		valid = None
		if os.path.isdir(directory_sessions):
			from ada_agent.context import messages_validate
			name = sorted(os.listdir(directory_sessions))[-1]
			data = json.load(open(os.path.join(directory_sessions, name)))
			valid = messages_validate(data["messages"]) == []
		results["benchmarks"]["F_endurance"] = {"steps": steps, "history_valid": valid,
												 "all_correct": all("3" in (step.get("answer") or "") for step in steps),
												 "prune_events": sum(step.get("prunes", 0) for step in steps if "prunes" in step)}
	directory_results = os.path.join(ROOT, "benchmarks", "results")
	os.makedirs(directory_results, exist_ok=True)
	path = os.path.join(directory_results, time.strftime("live-%Y%m%d-%H%M%S.json"))
	json.dump(results, open(path, "w"), indent=1)
	print(json.dumps(results, indent=1))
	print("saved", path)

def main():

	# use to parse arguments and run

	parser = argparse.ArgumentParser(description=text_description, formatter_class=argparse.RawDescriptionHelpFormatter)
	subparsers = parser.add_subparsers(dest="command", required=True)
	parser_offline = subparsers.add_parser("offline")
	parser_offline.add_argument("--files", type=int, default=20000)
	parser_live = subparsers.add_parser("live")
	parser_live.add_argument("--repository", help="read-only discovery benchmark repository (D), such as a large local project")
	parser_live.add_argument("--expect", default="source/application/sw_main.cpp")
	parser_live.add_argument("--model")
	parser_live.add_argument("--cold", action="store_true", help="run `ollama stop MODEL` first")
	arguments = parser.parse_args()
	benchmark_offline(arguments) if arguments.command == "offline" else benchmark_live(arguments)

if __name__ == "__main__":
	main()
