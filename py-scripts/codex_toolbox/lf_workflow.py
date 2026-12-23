#!/usr/bin/env python3
"""
NAME: lf_workflow.py

PURPOSE:
    Runs several toolbox workflow steps (toolbox_workflow.Workflow) as one job, for a caller that plans them first
    and reads the output afterwards, e.g. the lab chatbot:

      show    every workflow saved for --mgr, as one line "Workflows: [JSON]"; contacts no LANforge
      do      the steps of a JSON list, in order:
                {"step": "clients", "clients": [PORT, ...]}                          save connected clients
                {"step": "traffic", "tests": [...], "clients": [PORT, ...], "options": {...}}   create, kept stopped
                {"step": "run", "suites": [NUMBER, ...], "clients": [PORT, ...], "options": {...}}      one round
                {"step": "report", "rounds": [NUMBER, ...]}                          one report over rounds
              options are the workflow command's own (`lf_l3_l4_toolbox.py workflow --run-id X suite -h` / `run -h`)

    A step that fails is dropped, and traffic it had half created is deleted, so the next job can go on. Finished
    steps stay. The output ends like lf_testcases.py: "Test case failed: <why>" when a step did not finish, then
    "Logs saved in: <folder>", the folder holding report.html. The steps are logged live in
    <results>/<name>/log/log_a.txt (log_b.txt: every detail). A low score is a result, not a failure.

EXAMPLES:
    python3 lf_workflow.py --mgr 10.28.3.53 show
    python3 lf_workflow.py --mgr 10.28.3.53 --run-id soak do --expect 0,0,0 \\
        '[{"step": "clients", "clients": ["1.1.sta0000"]},
          {"step": "traffic", "tests": ["tcp"], "options": {"upstream": "1.1.eth1"}}]'
    python3 lf_workflow.py --mgr 10.28.3.53 --run-id soak do \\
        '[{"step": "run", "suites": [1], "options": {"duration": "60s"}}, {"step": "report"}]'

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import html
import json
import logging
import os
import sys
import time
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import lf_testcases as testcases  # noqa: E402
import toolbox_workflow as api  # noqa: E402

tb = api.tb
logger = logging.getLogger(__name__)
STEP_FIELDS = {"clients": {"clients"}, "traffic": {"tests", "clients", "options"},
               "run": {"suites", "clients", "options"}, "report": {"rounds"}}


class Reason:
    """Standard error passed through, keeping the workflow's own last word on why a step stopped."""

    def __init__(self, stream):
        self.stream = stream
        self.text = ""

    def write(self, text):
        for line in text.splitlines():
            if line.startswith("Workflow: "):
                self.text = line.split(": ", 1)[1]
        return self.stream.write(text)

    def __getattr__(self, name):
        return getattr(self.stream, name)


# ---- reading what is saved ----

def saved_workflows(mgr):
    """info() of every workflow saved for this manager, the latest used first."""
    found = []
    for path in Path(tb.RESULTS_DIR).glob("workflows/*/scenario_state.json"):
        try:
            info = api.Workflow(path.parent.name).info()
            used = path.stat().st_mtime
        except (OSError, ValueError, KeyError, TypeError) as error:  # one damaged file must not hide the others
            logger.warning("skipped %s: %s", path, error)
            continue
        if info["manager"] == mgr and info["client_sets"]:
            found.append((used, info))
    return [info for _, info in sorted(found, key=lambda item: item[0], reverse=True)]


def counts(info):
    return [len(info[part]) for part in ("client_sets", "suites", "rounds")]


# ---- doing the steps ----

def check_steps(steps):
    if not isinstance(steps, list) or not steps:
        raise ValueError("give a JSON list of steps")
    for step in steps:
        kind = step.get("step") if isinstance(step, dict) else None
        if kind not in STEP_FIELDS:
            raise ValueError("unknown step %r" % (kind,))
        unknown = set(step) - {"step"} - STEP_FIELDS[kind]
        if unknown:
            raise ValueError("a %s step has no %s" % (kind, ", ".join(sorted(unknown))))


def do_step(wf, step):
    """Run one step; the folder it wrote its report in, or None."""
    kind, options = step["step"], step.get("options") or {}
    if kind == "clients":
        wf.save_clients(names=step["clients"])  # by exact port: a client that is gone is an error, not left out
        return None
    if kind == "traffic":
        wf.suite(step["tests"], select=step.get("clients"), **options)
        return None
    if kind == "run":
        done = wf.run(step.get("suites") or "all", select=step.get("clients"), **options)
        folder = Path(done["csv"]).parent
        tb.rp.reports(str(folder))
        return folder
    return Path(wf.report(step.get("rounds"))["report"]).parent


def drop_unfinished(wf):
    """Drop the step that did not finish; traffic it had created goes with it, since no saved suite holds it."""
    entries = wf.state()["steps"]
    left = [(key, entry) for key, entry in entries.items() if entry["status"] != "done"]
    if not left:
        return
    key, entry = left[0]
    wf.discard()  # refused while another process holds this workflow, so its live step is never touched
    planned = wf.folder / "steps" / key / ("attempt-%s" % entry["attempt"]) / "planned-cx.json"
    if entry["action"] != "create" or not planned.exists():
        return
    lf = tb.Realm(*wf.manager())
    names = []
    for name in json.loads(planned.read_text(encoding="utf-8"))["endpoint_ports"]:
        if name in (tb.LAYERS[tb.kind_of(name)](lf).existing() or ()):
            names.append(name)
    if names:
        logger.info("Deleting %d endpoint(s) of the unfinished suite", len(names))
        tb.stop_traffic(lf, names)
        tb.delete_traffic(lf, names)


def overview(wf, folder):
    """report.html of a job that only saved clients or created traffic: what the workflow now holds."""
    info = wf.info()
    text = html.escape
    parts = ["<!doctype html><html lang='en'><head><meta charset='utf-8'><title>%s</title>" % text(wf.run_id),
             "<style>body{font:15px system-ui;margin:32px;max-width:900px}table{border-collapse:collapse}"
             "td,th{border:1px solid #ccc;padding:6px 10px;text-align:left}</style></head><body>",
             "<h1>Workflow %s</h1><p>LANforge %s</p><h2>Clients</h2><table><tr><th>Set</th><th>Port</th>"
             "<th>Name</th></tr>" % (text(wf.run_id), text(str(info["manager"])))]
    for group in info["client_sets"]:
        for port in group["ports"]:
            parts.append("<tr><td>%s</td><td>%s</td><td>%s</td></tr>" % (
                group["number"], text(port["port"]), text(port["name"])))
    parts.append("</table><h2>Traffic, created and stopped</h2><table><tr><th>Suite</th><th>Test</th>"
                 "<th>Clients</th><th>Endpoints</th></tr>")
    for suite in info["suites"]:
        parts.append("<tr><td>%s</td><td>%s</td><td>%d</td><td>%d</td></tr>" % (
            suite["number"], text(suite["test"]), len(suite["ports"]), len(suite["endpoints"])))
    parts.append("</table></body></html>")
    (folder / "report.html").write_text("".join(parts), encoding="utf-8")


def live_logs(folder):
    """The two logs the chatbot's run card follows, as lf_testcases.py writes them."""
    logs = folder / "log"
    logs.mkdir(parents=True, exist_ok=True)
    form = logging.Formatter("%(asctime)s %(levelname)-8s %(message)s")
    handlers = []
    for name, level in (("log_a.txt", logging.INFO), ("log_b.txt", logging.DEBUG)):
        handler = logging.FileHandler(str(logs / name), encoding="utf-8")
        handler.setLevel(level)
        handler.setFormatter(form)
        logging.getLogger().addHandler(handler)
        handlers.append(handler)
    return handlers


def do(args):
    try:
        steps = json.loads(args.steps)
        check_steps(steps)
        wf = api.Workflow(args.run_id, mgr=args.mgr, mgr_port=args.mgr_port, workers=args.workers)
    except ValueError as error:
        print("Test case failed: %s" % error, flush=True)
        return 2
    folder = Path(tb.RESULTS_DIR) / (args.name or time.strftime("%Y-%m-%d_%H-%M-%S_workflow"))
    handlers = live_logs(folder)
    reason, stderr = Reason(sys.stderr), sys.stderr
    sys.stderr = reason
    written, failure, code = None, "", 0
    try:
        drop_unfinished(wf)  # left by a job killed outright, which could not clean up after itself
        if args.expect and counts(wf.info()) != [int(part) for part in args.expect.split(",")]:
            raise ValueError("workflow %s has changed since these steps were planned; plan them again" % args.run_id)
        for number, step in enumerate(steps, 1):
            logger.info("Step %d of %d: %s %s", number, len(steps), step["step"], ", ".join(
                str(item) for item in step.get("tests") or step.get("suites") or step.get("rounds") or ()))
            written = do_step(wf, step) or written
    except KeyboardInterrupt as error:
        failure, code = "stopped before it finished (%s)" % (error or "Ctrl+C"), 3
    except api.WorkflowError as error:
        if error.result["exit"] == 130:  # the workflow code turns a stop into this exit code
            failure, code = "stopped before it finished", 3
        else:
            failure, code = reason.text or error.result["error"] or str(error), 2
    except (ValueError, OSError, RuntimeError) as error:
        failure, code = str(error), 2
    finally:
        sys.stderr = stderr
    if failure:
        try:
            drop_unfinished(wf)
        except Exception:  # noqa: BLE001  (the run's own failure is what the user must see)
            logger.exception("Could not clean up the unfinished step")
        logger.error("%s", failure)
        print("Test case failed: %s" % failure, flush=True)
    if written is None:
        written = folder
        overview(wf, folder)
    for handler in handlers:
        logging.getLogger().removeHandler(handler)
        handler.close()
    print("Logs saved in: %s" % os.path.abspath(str(written)), flush=True)
    return code


# ---- command line ----

def build_parser():
    parser = argparse.ArgumentParser(prog="lf_workflow.py", description="Toolbox workflow steps as one job",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--mgr", default="localhost", help="LANforge manager IP/hostname (GUI JSON API)")
    parser.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port")
    parser.add_argument("--workers", default="auto", help="LANforge requests at the same time (default auto)")
    parser.add_argument("--results", help="folder holding workflows/ and the logs (default l3_l4_toolbox_results)")
    parser.add_argument("--run-id", help="the workflow's name; `do` needs it")
    sub = parser.add_subparsers(dest="cmd", required=True)
    sub.add_parser("show", help="every workflow saved for --mgr, as JSON")
    p = sub.add_parser("do", help="run the steps of a JSON list")
    p.add_argument("steps", help="JSON list of steps (see above)")
    p.add_argument("--name", help="folder for this job's live logs (default: date and time)")
    p.add_argument("--expect", metavar="SETS,SUITES,ROUNDS",
                   help="refuse when the workflow does not hold exactly this many saved steps")
    return parser


def main(argv=None):
    testcases.stop_on_sigterm()
    parser = build_parser()
    args = parser.parse_args(argv)
    if args.results:
        tb.RESULTS_DIR = os.path.abspath(args.results)
    if args.cmd == "show":
        print("Workflows: %s" % json.dumps(saved_workflows(args.mgr)), flush=True)
        return 0
    if not args.run_id:
        parser.error("do needs --run-id")
    tb.lf_logger_config.lf_logger_config().set_level(level="info")
    tb.filter_runtime_lanforge_errors(enabled=True)
    return do(args)


if __name__ == "__main__":
    sys.exit(main())
