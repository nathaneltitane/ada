#!/usr/bin/env python3
import argparse, json, os, secrets, shutil, subprocess, sys, tempfile, time


# help text

text_description = """ADA benchmark utility.

  benchmark.py offline                      deterministic measurements, no model needed
  benchmark.py live [--repository PATH] [--cold]  benchmarks A-G against the local Ollama instance
  benchmark.py smoke --model MODEL          one real tool call through Ollama, for continuous integration

Live runs drive the real `ada` executable with `-p ... --json-statistics`, so they measure
exactly what a user gets. Timings are wall-clock for the complete request (all passes,
tools and approvals), alongside the final-pass inference numbers for comparison with
ADA 0.1 and OpenCode figures. Nothing here modifies a real repository: C, E and F use
temporary fixtures; G asks code navigation questions on a copy of ADA's source; D is read-only and verifies the repository is unchanged afterwards."""

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
ADA = os.path.join(ROOT, "ada")
sys.path.insert(0, os.path.join(ROOT, "source"))

def ada_run(directory_workspace, prompt, environment_process, arguments_extra=(), seconds_timeout=900):

	# run one prompt through ada

	time_begin = time.monotonic()
	result_process = subprocess.run([sys.executable, ADA, "-w", directory_workspace, "-p", prompt, "--json-statistics", "-v", "1", *arguments_extra],
						  capture_output=True, text=True, env=environment_process, timeout=seconds_timeout)
	seconds_wall = time.monotonic() - time_begin
	result_json = None
	for line in reversed(result_process.stdout.strip().splitlines()):
		try:
			result_json = json.loads(line)
			break
		except ValueError:
			continue
	return {"return_code": result_process.returncode, "wall_seconds": round(seconds_wall, 2), "output_json": result_json, "stderr": result_process.stderr[-800:]}

def result_summarize(result):

	# keep the measured fields

	if not result["output_json"]:
		return {"error": result["stderr"] or "no output", "return_code": result["return_code"]}
	statistics = result["output_json"]["statistics"]
	return {"return_code": result["return_code"], "stop_reason": result["output_json"]["stop"], "answer": result["output_json"]["text"][:300], "wall_seconds": result["wall_seconds"],
			"passes": statistics["passes"], "tool_calls": statistics["tool_calls"], "prompt_tokens_sum": statistics["prompt_tokens"],
			"generated": statistics["generated_tokens"], "latest_context": statistics["latest_context_tokens"],
			"context_estimated": statistics["context_estimated"], "load_seconds": round(statistics["load_seconds"], 2),
			"prompt_evaluation_seconds": round(statistics["prompt_evaluation_seconds"], 2), "generation_seconds": round(statistics["generation_seconds"], 2),
			"tool_seconds": round(statistics["tool_seconds"], 2), "approval_seconds": round(statistics["approval_seconds"], 2),
			"elapsed_seconds": round(statistics["elapsed_seconds"], 2), "truncated": statistics["truncated_results"], "prune_events": statistics["prune_events"],
			"cached_tokens": "unavailable" if statistics["cached_tokens"] is None else statistics["cached_tokens"]}

def environment_make(directory_temporary, list_roots, list_rules=(), checks_verify=None, name_model=None):

	# build isolated environment

	from ada_agent import configuration as module_configuration, jsonc as module_jsonc
	directory_configuration = os.path.join(directory_temporary, "configuration")
	os.makedirs(directory_configuration, exist_ok=True)
	settings_base = {}

	# parse user settings file

	directory_user = module_configuration.configuration_locate()
	configuration_user = os.path.join(directory_user, "configuration.json")
	if os.path.exists(configuration_user):
		settings_base = module_jsonc.text_parse(open(configuration_user).read())
	settings_base["roots"] = list(list_roots) + settings_base.get("roots", [])
	if checks_verify:
		settings_base["verify"] = checks_verify
	if name_model:
		settings_base["model"] = name_model
	json.dump(settings_base, open(os.path.join(directory_configuration, "configuration.json"), "w"))
	json.dump({"version": 1, "autonomy": "guided", "defaults": {}, "rules": list(list_rules)}, open(os.path.join(directory_configuration, "permissions.json"), "w"))
	for name_file in ("system.md", "ignore"):
		path_source = os.path.join(directory_user, name_file)
		shutil.copy(path_source if os.path.exists(path_source) else os.path.join(ROOT, "resources", "configuration", name_file), os.path.join(directory_configuration, name_file))
	return {**os.environ, "ADA_CONFIGURATION_DIRECTORY": directory_configuration, "ADA_DATA_DIRECTORY": os.path.join(directory_temporary, "data")}

def sessions_find(directory_sessions):

	# list session files without the index

	return [name for name in os.listdir(directory_sessions) if name.endswith(".json") and name != "index.json" and not name.startswith(".")]

def tools_used_read(directory_sessions):

	# list tools called in the newest session

	try:
		name_session = max(sessions_find(directory_sessions), key=lambda name: os.path.getmtime(os.path.join(directory_sessions, name)))
		session = json.load(open(os.path.join(directory_sessions, name_session)))
	except (OSError, ValueError):
		return []
	return [call.get("function", {}).get("name") for message in session.get("messages", []) for call in message.get("tool_calls") or []]

def tool_calls_read(directory_sessions):

	# list calls with arguments and result starts in the newest session

	try:
		name_session = max(sessions_find(directory_sessions), key=lambda name: os.path.getmtime(os.path.join(directory_sessions, name)))
		session = json.load(open(os.path.join(directory_sessions, name_session)))
	except (OSError, ValueError):
		return []
	list_calls = []
	for message in session.get("messages", []):
		for call in message.get("tool_calls") or []:
			function = call.get("function", {})
			list_calls.append({"name": function.get("name"), "arguments": function.get("arguments"), "result": ""})
		if message.get("role") == "tool":
			for entry_call in list_calls:
				if not entry_call["result"]:
					entry_call["result"] = str(message.get("content", ""))[:200]
					break
	return list_calls

def git_run(directory_working, *arguments):

	# run git quietly

	return subprocess.run(["git", *arguments], cwd=directory_working, capture_output=True, text=True,
						  env={**os.environ, "GIT_AUTHOR_NAME": "benchmark", "GIT_AUTHOR_EMAIL": "benchmark@localhost", "GIT_COMMITTER_NAME": "benchmark", "GIT_COMMITTER_EMAIL": "benchmark@localhost"})

# ---------------------------------------------------------------- offline

def benchmark_offline(arguments):

	# time tools without model

	from ada_agent import configuration as module_configuration, project, tools as module_tools, context
	from ada_agent.filesystem import Workspace
	measurements = {}
	time_begin = time.monotonic()
	subprocess.run([sys.executable, ADA, "--version"], capture_output=True)
	measurements["startup_seconds"] = round(time.monotonic() - time_begin, 3)
	system = open(os.path.join(ROOT, "resources", "configuration", "system.md")).read() + "\nWorkspace: /home/user/projects/example"
	measurements["initial_prompt_tokens_estimated"] = context.tokens_estimate([{"role": "system", "content": system}], module_tools.TOOLS)
	measurements["tool_schema_characters"] = len(json.dumps(module_tools.TOOLS, separators=(",", ":")))
	with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory_temporary:
		repository = os.path.join(directory_temporary, "repository_large")
		for index in range(arguments.files):
			directory = os.path.join(repository, f"module_{index % 200}", f"submodule_{index % 7}")
			os.makedirs(directory, exist_ok=True)
			with open(os.path.join(directory, f"file_{index}.cpp"), "w") as handle:
				handle.write("// file\nint helper%d() { return %d; }\n" % (index, index) * 20)
		with open(os.path.join(repository, "app.pro"), "w") as handle:
			handle.write("TEMPLATE = app\nTARGET = repository_large\nSOURCES += module_0/submodule_0/file_0.cpp\n")
		with open(os.path.join(repository, "module_0/submodule_0/file_0.cpp"), "a") as handle:
			handle.write("int main(int argc, char **argv) { return 0; }\n")
		git_run(repository, "init", "-q")
		git_run(repository, "add", "-A")
		git_run(repository, "commit", "-qm", "initial")
		configuration, _ = module_configuration.configuration_load(None, {"roots": [directory_temporary]})
		workspace = Workspace(repository, configuration["roots"], module_configuration.configuration_locate())
		tools = module_tools.Tools(workspace, configuration, os.path.join(directory_temporary, "data"))
		def duration_measure(name_measurement, function_call):

			# time one call

			time_start = time.monotonic()
			result = function_call()
			measurements[name_measurement] = {"seconds": round(time.monotonic() - time_start, 3), "result_characters": len(result)}
			return result

		measurements["fixture_files"] = arguments.files
		duration_measure("project_cold", lambda: tools.tool_run("project", {}))
		information = project.project_identify(workspace, os.path.join(directory_temporary, "data"))
		measurements["project_top_entry"] = information["entry_points"][0]["path"] if information["entry_points"] else None
		duration_measure("project_cached", lambda: tools.tool_run("project", {}))
		duration_measure("list_root", lambda: tools.tool_run("list", {}))
		duration_measure("glob_cpp_limit100", lambda: tools.tool_run("glob", {"pattern": "**/*.cpp"}))
		duration_measure("grep_main_limit50", lambda: tools.tool_run("grep", {"pattern": r"int main\("}))
		duration_measure("grep_no_match_full_scan", lambda: tools.tool_run("grep", {"pattern": "zzz_no_such_token"}))
	measurements["note"] = "measured on the machine running this script; deterministic tools only, no model involved"
	directory_results = os.path.join(ROOT, "benchmarks", "results")
	os.makedirs(directory_results, exist_ok=True)
	path = os.path.join(directory_results, time.strftime("offline-%Y%m%d-%H%M%S.json"))
	json.dump(measurements, open(path, "w"), indent=1)
	print(json.dumps(measurements, indent=1))
	print("saved", path)
	return measurements

# ---------------------------------------------------------------- live

def benchmark_live(arguments):

	# run model benchmarks

	results = {"model": None, "benchmarks": {}}
	with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as directory_temporary:
		directory_temporary = os.path.realpath(directory_temporary)
		fixture = os.path.join(directory_temporary, "fixture")
		os.makedirs(fixture)
		open(os.path.join(fixture, "hello.txt"), "w").write("hi\n")
		git_run(fixture, "init", "-q")
		git_run(fixture, "add", "-A")
		git_run(fixture, "commit", "-qm", "init")
		list_rules = [{"action": "allow", "tool": "shell", "argv": ["git", "status", "--short"]}]
		environment_benchmark = environment_make(directory_temporary, [directory_temporary] + ([arguments.repository] if arguments.repository else []), list_rules, name_model=arguments.model)
		if arguments.cold:
			name_model = arguments.model or json.load(open(os.path.join(environment_benchmark["ADA_CONFIGURATION_DIRECTORY"], "configuration.json"))).get("model", "qwen3-coder:30b")
			subprocess.run(["ollama", "stop", name_model], capture_output=True)
		results["benchmarks"]["A_initial"] = result_summarize(ada_run(fixture, "Reply exactly OK.", environment_benchmark, ["--no-session"]))
		results["benchmarks"]["B_warm"] = result_summarize(ada_run(fixture, "Reply exactly OK.", environment_benchmark, ["--no-session"]))
		results["benchmarks"]["C_git_status"] = result_summarize(ada_run(fixture, "Execute git status --short using the shell tool and report the result.", environment_benchmark, ["--no-session"]))
		if arguments.repository:
			status_before = git_run(arguments.repository, "status", "--porcelain").stdout
			result = result_summarize(ada_run(arguments.repository, "Inspect the repository structure and identify the main application entry point. Do not modify any files. Be concise.", environment_benchmark, ["--no-session"]))
			result["expected"] = arguments.expect
			result["answer_contains_expected"] = bool(arguments.expect and result.get("answer") and arguments.expect in result["answer"])
			result["repository_unchanged"] = git_run(arguments.repository, "status", "--porcelain").stdout == status_before
			results["benchmarks"]["D_discovery"] = result

		# run development task

		directory_development = os.path.join(directory_temporary, "development_task")
		os.makedirs(os.path.join(directory_development, "package"))
		open(os.path.join(directory_development, "package", "__init__.py"), "w").write("")
		open(os.path.join(directory_development, "package", "calculator.py"), "w").write("def average(values):\n    return sum(values) / (len(values) + 1)\n\n\ndef total(values):\n    return sum(values)\n")
		open(os.path.join(directory_development, "test_calculator.py"), "w").write("import unittest\nfrom package.calculator import average, total\n\nclass CalculatorTests(unittest.TestCase):\n    def test_average(self):\n        self.assertEqual(average([2, 4, 6]), 4)\n    def test_total(self):\n        self.assertEqual(total([1, 2]), 3)\n\nif __name__ == '__main__':\n    unittest.main()\n")
		git_run(directory_development, "init", "-q")
		git_run(directory_development, "add", "-A")
		git_run(directory_development, "commit", "-qm", "init")
		command_verify = ["python3", "-B", "-m", "unittest", "-q"]
		environment_scenario_e = environment_make(os.path.join(directory_temporary, "scenario_development"), [directory_temporary], list_rules=[{"action": "allow", "tool": "verify", "argv": command_verify}], checks_verify={"unit": {"argv": command_verify}}, name_model=arguments.model)
		result = result_summarize(ada_run(directory_development, "average() in package/calculator.py returns wrong values and test_calculator.py fails. Investigate, fix the defect with a targeted edit, run the verify tool with name 'unit', and report what you changed and the result.", environment_scenario_e, ["--no-session"]))
		result_check = subprocess.run([sys.executable, "-B", "-m", "unittest", "-q"], cwd=directory_development, capture_output=True, text=True)
		result["independent_test_pass"] = result_check.returncode == 0
		result["diff"] = git_run(directory_development, "diff", "--stat").stdout.strip()
		results["benchmarks"]["E_dev_task"] = result

		# run context endurance

		directory_endurance = os.path.join(directory_temporary, "directory_endurance")
		for index in range(8):
			os.makedirs(os.path.join(directory_endurance, f"module_{index}"))
			open(os.path.join(directory_endurance, f"module_{index}", "core.py"), "w").write("".join(f"def function_{index}_{number}(value):\n    return value + {number}\n\n" for number in range(60)))
		git_run(directory_endurance, "init", "-q")
		git_run(directory_endurance, "add", "-A")
		git_run(directory_endurance, "commit", "-qm", "init")
		environment_scenario_f = environment_make(os.path.join(directory_temporary, "scenario_endurance"), [directory_temporary], name_model=arguments.model)
		steps = []
		for index in range(8):
			arguments_extra = ["--resume"] if index else []
			steps.append(result_summarize(ada_run(directory_endurance, f"Read module_{index}/core.py lines 1-120 and tell me the value function_{index}_3 adds. Be concise.", environment_scenario_f, arguments_extra)))
		directory_sessions = os.path.join(directory_temporary, "scenario_endurance", "data", "sessions")
		history_valid = None
		if os.path.isdir(directory_sessions):
			from ada_agent.context import messages_validate
			name_session = sorted(sessions_find(directory_sessions))[-1]
			session = json.load(open(os.path.join(directory_sessions, name_session)))
			history_valid = messages_validate(session["messages"]) == []
		results["benchmarks"]["F_endurance"] = {"steps": steps, "history_valid": history_valid,
												 "all_correct": all("3" in (step.get("answer") or "") for step in steps),
												 "prune_events": sum(step.get("prune_events", 0) for step in steps if "prune_events" in step)}

		# run code navigation on a copy of ada itself

		directory_navigation = os.path.join(directory_temporary, "navigation")
		shutil.copytree(os.path.join(ROOT, "source", "ada_agent"), os.path.join(directory_navigation, "ada_agent"), ignore=shutil.ignore_patterns("__pycache__"))
		git_run(directory_navigation, "init", "-q")
		git_run(directory_navigation, "add", "-A")
		git_run(directory_navigation, "commit", "-qm", "init")
		directory_scenario_g = os.path.join(directory_temporary, "scenario_navigation")
		environment_scenario_g = environment_make(directory_scenario_g, [directory_temporary], name_model=arguments.model)
		questions = [
			("Which function calls masks_find, and in which file is masks_find defined? Do not modify files. Be concise.", ["sandbox_prepare", "sandbox.py"]),
			("List the methods of the IgnoreRules class and the file it is in. Do not modify files. Be concise.", ["hidden_check", "filesystem.py"]),
			("Which files call tokens_estimate? Do not modify files. Be concise.", ["context.py", "agent.py"]),
		]
		steps = []
		for prompt, texts_expected in questions:
			step = result_summarize(ada_run(directory_navigation, prompt, environment_scenario_g))
			step["tools_used"] = tools_used_read(os.path.join(directory_scenario_g, "data", "sessions"))
			step["correct"] = all(text_expected in (step.get("answer") or "") for text_expected in texts_expected)
			steps.append(step)
		results["benchmarks"]["G_navigation"] = {"steps": steps, "symbol_used": sum("symbol" in step["tools_used"] for step in steps),
												 "all_correct": all(step["correct"] for step in steps)}
	directory_results = os.path.join(ROOT, "benchmarks", "results")
	os.makedirs(directory_results, exist_ok=True)
	path = os.path.join(directory_results, time.strftime("live-%Y%m%d-%H%M%S.json"))
	json.dump(results, open(path, "w"), indent=1)
	print(json.dumps(results, indent=1))
	print("saved", path)

def benchmark_smoke(arguments):

	# check one real tool call end to end

	text_token = "marigold-" + secrets.token_hex(4)
	checks = {}
	with tempfile.TemporaryDirectory() as directory_temporary:
		directory_temporary = os.path.realpath(directory_temporary)
		directory_workspace = os.path.join(directory_temporary, "workspace")
		directory_configuration = os.path.join(directory_temporary, "configuration")
		os.makedirs(directory_workspace)
		os.makedirs(directory_configuration)
		with open(os.path.join(directory_workspace, "token.txt"), "w") as handle:
			handle.write(text_token + "\n")

		# small context for a small model, lenient so a near path such as /tmp/token.txt still reads

		settings = {"model": arguments.model, "roots": [directory_temporary], "context": 8192, "output": 512, "temperature": 0, "color": "never", "memory": False, "mode": "lenient",
					"system": "This is a file-read test. Your first action must be a read tool call using the requested relative path. After the tool returns, copy the file contents into your answer."}
		with open(os.path.join(directory_configuration, "configuration.json"), "w") as handle:
			json.dump(settings, handle)
		environment_process = {**os.environ, "ADA_CONFIGURATION_DIRECTORY": directory_configuration, "ADA_DATA_DIRECTORY": os.path.join(directory_temporary, "data")}

		# an unknown model is refused before any request

		result_missing = subprocess.run([sys.executable, ADA, "-w", directory_workspace, "--model", "missing-model:0b", "-p", "hi"], capture_output=True, text=True, env=environment_process, timeout=120)
		checks["missing model refused"] = result_missing.returncode == 2 and "Model not found: missing-model:0b" in result_missing.stderr

		# the model decides, so a few attempts

		attempts = []
		for index_attempt in range(arguments.attempts):
			directory_attempt = os.path.join(directory_temporary, f"attempt-{index_attempt + 1}")
			environment_attempt = {**environment_process, "ADA_DATA_DIRECTORY": directory_attempt}
			result = ada_run(directory_workspace, "Read the relative path token.txt with the read tool. Reply with the line shown inside the file.", environment_attempt, seconds_timeout=600)
			summary = result_summarize(result)
			calls = tool_calls_read(os.path.join(directory_attempt, "sessions"))
			tools_used = [entry_call["name"] for entry_call in calls]
			read_succeeded = any(entry_call["name"] == "read" and text_token in entry_call["result"] for entry_call in calls)
			is_passed = summary.get("return_code") == 0 and summary.get("stop_reason") == "done" and read_succeeded and text_token in summary.get("answer", "")
			attempts.append({"attempt": index_attempt + 1, "passed": is_passed, "tools": tools_used, "calls": calls, **summary})
			if is_passed:
				break
		checks["tool call read and answered"] = any(entry_attempt["passed"] for entry_attempt in attempts)
	print(json.dumps({"model": arguments.model, "token": text_token, "checks": checks, "attempts": attempts}, indent=2))
	sys.exit(0 if all(checks.values()) else 1)

def main():

	# parse arguments and run

	parser = argparse.ArgumentParser(description=text_description, formatter_class=argparse.RawDescriptionHelpFormatter)
	subparsers = parser.add_subparsers(dest="command", required=True)
	parser_offline = subparsers.add_parser("offline")
	parser_offline.add_argument("--files", type=int, default=20000)
	parser_live = subparsers.add_parser("live")
	parser_live.add_argument("--repository", help="read-only discovery benchmark repository (D), such as a large local project")
	parser_live.add_argument("--expect", default="source/application/sw_main.cpp")
	parser_live.add_argument("--model")
	parser_live.add_argument("--cold", action="store_true", help="run `ollama stop MODEL` first")
	parser_smoke = subparsers.add_parser("smoke")
	parser_smoke.add_argument("--model", required=True)
	parser_smoke.add_argument("--attempts", type=int, default=3)
	arguments = parser.parse_args()
	{"offline": benchmark_offline, "live": benchmark_live, "smoke": benchmark_smoke}[arguments.command](arguments)

if __name__ == "__main__":
	main()
