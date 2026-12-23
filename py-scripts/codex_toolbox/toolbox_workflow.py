#!/usr/bin/env python3
"""
NAME: toolbox_workflow.py

PURPOSE:
    The toolbox workflow (lf_l3_l4_toolbox.py workflow --run-id ID ...) as Python calls. The run ID is the only name:
    everything created under it is numbered in creation order and found again by that number.

      client set #1, #2 ...   stations(), connect(), save_clients()
      suite #1, #2 ...        create(proto) or suite("tcp,udp,ping")     CXs per test, saved and kept stopped
      round #1, #2 ...        run(suites, ...) or run_rounds([...])      chosen suites started, sampled, stopped
      report #1 ...           report(rounds)

    Read back from the run ID alone, in this script or any later one:
      info()            everything (the same data as `workflow info --json`)
      client_sets()     each set with its numbered ports and device names
      suites()          each suite: test, client sets, ports, endpoints, CX names, rounds that ran it
      suite_of(ref)     one suite by number or testcase name
      rounds()          each round: suites, clients, passed / failed endpoints, success_pct, CSV paths

    Every call runs the same workflow code as the command line (toolbox_scenario.run_workflow): the same checks,
    checkpoint (toolbox_results/workflows/ID/scenario_state.json), numbering, CSVs and reports, so a shell
    block, this module and a later script can all work on the same run ID. Named step IDs exist only in JSON
    scenario plans (scenario()).

    Keyword options are the workflow command's own options without the dashes, exactly as in
    `lf_l3_l4_toolbox.py workflow --run-id X <command> -h`: True / False = a flag, a list = a comma list (or a
    repeated option such as --l3), a dict = per-suite settings (l3={"tcp": {"download": "5M"}}).

EXAMPLES:
    from toolbox_workflow import Workflow

    wf = Workflow("robot-full-001", mgr="10.28.3.103")
    wf.available_clients("real")                                  # [{"name": "lin-16", "port": "1.16.wlan0", ...}]
    wf.stations(num=4, radio="1.1.wiphy0", ssid="Lab", security="wpa2", passwd=password)     # client set #1
    wf.connect(names="lin-16,vivo23", ssid="Lab", security="wpa2", passwd=password)          # client set #2
    wf.suite("tcp,udp,ping", clients=[1, 2], upstream="1.1.eth2", upload="1M",
             l3={"tcp": {"download": "5M"}, "udp": {"download": "2M"}})                      # suites #1-#3

    wf.run("tcp,ping", duration="60s", interval=2)                 # round #1 (testcase names or suite numbers)
    wf.run([2], select=[1, 2], delay=30, duration="45s")           # round #2: suite #2 on clients 1 and 2
    wf.report()                                                    # report #1 of every round

    # A later script, given only the run ID:
    wf = Workflow("robot-full-001")
    wf.client_sets()[1]["ports"]        # [{"number": 1, "port": "1.16.wlan0", "name": "lin-16"}, ...]
    wf.suite_of("udp")["cross_connects"]
    wf.rounds()[-1]["success_pct"]

    python3 toolbox_workflow.py --run-id robot-full-001            # the same as `workflow info`

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import logging
import os
import sys
from pathlib import Path

HERE = os.path.dirname(os.path.abspath(__file__))  # the toolbox scripts import each other by name
if HERE not in sys.path:
    sys.path.insert(0, HERE)

import lf_l3_l4_suites as lfs  # noqa: E402  (after the path: it sets up lanforge-scripts' own imports)
import toolbox_scenario as ts  # noqa: E402

tb = lfs.tb
logger = logging.getLogger(__name__)


class WorkflowError(RuntimeError):
    """A workflow command did not finish its step. `.result` holds exit, error and argv."""

    def __init__(self, message, result):
        super().__init__(message)
        self.result = result


# ---- building and running one workflow command ----

def masked(argv):
    """The command line with every password value replaced by ***, safe to log or return."""
    out = list(argv)
    for index, item in enumerate(out[:-1]):
        if item.startswith("--") and "passw" in item:
            out[index + 1] = "***"
    return out


def workflow_argv(run_id, action, positional=(), mgr=None, mgr_port=None, retry=False, top=None, **options):
    """The lf_l3_l4_toolbox.py command line of one workflow command.

    workflow_argv("demo", "run", suites="tcp", duration="30s")
    -> ["workflow", "--run-id", "demo", "run", "--suites", "tcp", "--duration", "30s"]
    """
    parser = tb.build_parser()
    workflow = lfs._subparser(parser, ["workflow"])
    command = lfs._subparser(parser, ["workflow", action])
    head = lfs.option_argv(parser, top or {}, "lf_l3_l4_toolbox.py")
    middle = lfs.option_argv(workflow, {"run-id": run_id, "mgr": mgr, "mgr_port": mgr_port, "retry": retry},
                             "lf_l3_l4_toolbox.py workflow")
    tail = [str(item) for item in positional if item]
    tail += lfs.option_argv(command, options, "lf_l3_l4_toolbox.py workflow " + action)
    return head + ["workflow"] + middle + [action] + tail


def shell_word(text):
    """Quote a command-line word for display when it has spaces or shell characters."""
    if text and all(ch.isalnum() or ch in "-_.,:/=@+%" for ch in text):
        return text
    return "'" + text.replace("'", "'\\''") + "'"


def comma(value):
    """A list of numbers / names / ports -> "a,b,c"; a single value -> its text; None stays None."""
    if isinstance(value, (list, tuple)):
        return ",".join(str(item) for item in value)
    if value is None:
        return None
    return str(value)


class Workflow:
    """One workflow run ID: its commands, and everything saved under it found by number."""

    def __init__(self, run_id, mgr=None, mgr_port=None, workers=None, log_level=None, check=True, echo=False,
                 retry_incomplete=False):
        if not ts.STEP_ID.fullmatch(run_id or ""):
            raise ValueError("run_id must start with a letter or digit and use only letters, digits, - or _")
        self.run_id = run_id
        self.mgr = mgr                  # saved by the first command; later commands may leave it out
        self.mgr_port = mgr_port
        self.top = {"workers": workers, "log_level": log_level}
        self.check = check              # raise WorkflowError when a step does not finish
        self.echo = echo                # print each command line (passwords masked) before it runs
        self.retry_incomplete = retry_incomplete  # the next command retries an interrupted step, if there is one
        self.last = None                # the raw result of the latest command

    # ---- where the run lives ----

    @property
    def folder(self):
        return Path(tb.RESULTS_DIR) / "workflows" / self.run_id

    def state(self):
        """The saved checkpoint, or an empty one before the first command."""
        path = self.folder / "scenario_state.json"
        if not path.exists():
            return {"run_id": self.run_id, "steps": {}}
        return ts.read_json(path)

    def manager(self):
        """(manager, port) given to this object or saved by the first command."""
        state = self.state()
        mgr = self.mgr or state.get("manager")
        port = self.mgr_port or state.get("manager_port") or 8080
        if not mgr:
            raise ValueError("Give mgr= or run a first command that saves the manager")
        return mgr, port

    # ---- running a command ----

    def command(self, action, *positional, retry=False, **options):
        """Run one workflow command; {"exit", "error", "argv", "steps": [keys of the steps it finished]}."""
        before = self.state()["steps"]
        if self.retry_incomplete and any(entry["status"] != "done" for entry in before.values()):
            retry = True
        argv = workflow_argv(self.run_id, action, positional, self.mgr, self.mgr_port, retry, self.top, **options)
        if self.echo:
            print("\n$ python3 lf_l3_l4_toolbox.py " + " ".join(shell_word(item) for item in masked(argv)), flush=True)
        _, code, error = lfs._execute("toolbox", argv)
        after = self.state()["steps"]
        changed = [key for key, entry in after.items() if before.get(key) != entry]
        unfinished = [key for key in changed if after[key]["status"] != "done"]
        self.last = {"exit": code, "error": error, "argv": masked(argv),
                     "steps": [key for key in changed if key not in unfinished]}
        # Exit 1 with every step done = a round that ran but missed its threshold: that is a measurement, not a fault.
        if self.check and code and (unfinished or not changed):
            labels = ", ".join(ts.workflow_label(after, key) for key in unfinished)
            raise WorkflowError("workflow %s failed (exit %s)%s. See the output above; fix the cause and repeat the "
                                "call with retry=True." % (action, code, ": " + labels if labels else ""), self.last)
        return self.last

    def finished(self, part):
        """The info() entries ("client_sets", "suites", "rounds", "reports") the latest command finished."""
        keys = set(self.last["steps"])
        return [item for item in self.info()[part] if item["step"] in keys]

    def first(self, part):
        found = self.finished(part)
        return found[0] if found else None

    # ---- client sets ----

    def available_clients(self, device_list="all"):
        """The manager's real and virtual Wi-Fi clients that `device_list` selects (nothing is saved)."""
        mgr, port = self.manager()
        return lfs.clients(mgr, device_list, port)

    def stations(self, retry=False, **options):
        """New virtual stations saved as the next client set: num=, radio=, ssid=, security=, passwd=, pre_cleanup="""
        self.command("stations", retry=retry, **options)
        return self.first("client_sets")

    def connect(self, names=None, device_list=None, group=None, retry=False, **wifi):
        """Configure existing clients on Wi-Fi (ssid=, security=, passwd=, server_ip=, pre_cleanup= ...) and save
        them as the next client set. Choose them by names=, device_list= or group=."""
        self.command("connect", retry=retry, names=comma(names), device_list=comma(device_list), group=group, **wifi)
        return self.first("client_sets")

    def save_clients(self, names=None, device_list=None, group=None, retry=False, group_file=None):
        """Save already connected clients as the next client set without changing their Wi-Fi."""
        if names is None and device_list is None and group is None:
            raise ValueError("Choose names=, device_list= or group= (client_sets() lists the saved sets)")
        self.command("clients", retry=retry, names=comma(names), device_list=comma(device_list), group=group,
                     group_file=group_file)
        return self.first("client_sets")

    # ---- suites (CXs per test) ----

    def create(self, proto, clients=None, device_list=None, select=None, retry=False, **traffic):
        """Create one suite's CXs (kept stopped) on client set numbers (default all sets) or on device_list=.
        select= picks clients by port or list position. traffic = upstream=, download=, upload= ..."""
        self.command("create", retry=retry, proto=proto, clients=comma(clients), device_list=comma(device_list),
                     select=comma(select), **traffic)
        return self.first("suites")

    def suite(self, tests, clients=None, device_list=None, select=None, retry=False, **traffic):
        """Create several suites at once ("tcp,udp,ping" or a list), numbered in that order; a list of suites."""
        self.command("suite", comma(tests), retry=retry, clients=comma(clients), device_list=comma(device_list),
                     select=comma(select), **traffic)
        return self.finished("suites")

    # ---- rounds ----

    def run(self, suites="all", select=None, delay=None, start_at=None, reset_clients=None, retry=False, **monitor):
        """Start, sample and stop saved suites (numbers or testcase names; default all) as the next round.
        select= limits the clients; delay= / start_at= schedule it; reset_clients= adds port resets;
        monitor = duration=, interval=, pass_pct=, reset_count= ... Returns the round with success_pct."""
        suites = comma(suites)
        self.command("run", retry=retry, suites=None if suites == "all" else suites, select=comma(select),
                     delay=delay, start_at=start_at, reset_clients=comma(reset_clients), **monitor)
        return self.first("rounds")

    def run_rounds(self, rounds):
        """Run rounds in order, each a dict of run() options; returns the rounds, numbered as they finish."""
        out = []
        for options in rounds:
            out.append(self.run(**options))
        return out

    def report(self, rounds=None, retry=False):
        """The combined report of round numbers (default every completed round)."""
        self.command("report", retry=retry, rounds=comma(rounds))
        return self.first("reports")

    # ---- lab setup and capture (setup #N / capture #N steps) ----

    def set_radio(self, radio, retry=False, **options):
        """Configure radios: radio="1.1.wiphy0,1.1.wiphy1", channel= (36, 37e, AUTO), antenna= (1x1 .. 4x4, all),
        txpower=, country=, radio_mode= (lf_create_station.py set_radio)."""
        return self.command("set_radio", retry=retry, radio=comma(radio), **options)

    def vap(self, radio=None, ssid=None, retry=False, **options):
        """Virtual APs: radio=, ssid=, num=, security=, passwd= or password_env=, channel=, bandwidth=, ip= /
        netmask= / gateway= ...; delete="1.1.vap0000,..." removes them instead (lf_create_station.py vap)."""
        return self.command("vap", retry=retry, radio=comma(radio), ssid=ssid, **options)

    def vlan(self, port=None, vid=None, retry=False, **options):
        """802.1Q VLANs: port="1.1.eth1", vid="10,20" (or a list), dhcp=True or ip= / netmask= / gateway=;
        delete="1.1.eth1.10" removes them instead (lf_create_station.py vlan)."""
        return self.command("vlan", retry=retry, port=port, vid=comma(vid), **options)

    def sniff(self, radio, channel, retry=False, **options):
        """WiFi capture on a radio: channel=, bandwidth= (20..320), duration= s, filter=, ...; the pcap is copied
        into the step folder (lf_create_station.py sniff)."""
        return self.command("sniff", retry=retry, radio=radio, channel=channel, **options)

    def discard(self):
        """Drop the incomplete step (its folder is kept) so later steps can run."""
        return self.command("discard")

    # ---- read back what is saved under the run ID ----

    def info(self):
        """Everything saved: client sets, suites, rounds, reports, incomplete steps (workflow info --json)."""
        state = self.state()
        state.setdefault("manager", self.mgr)
        state.setdefault("manager_port", self.mgr_port)
        return ts.workflow_info(state, self.folder)

    def client_sets(self):
        return self.info()["client_sets"]

    def suites(self):
        return self.info()["suites"]

    def rounds(self):
        return self.info()["rounds"]

    def reports(self):
        return self.info()["reports"]

    def suite_of(self, ref):
        """One saved suite by suite number or testcase name (must be unique), e.g. suite_of("udp") or suite_of(2)."""
        entries = self.state()["steps"]
        key = ts.workflow_suite_refs([str(ref)], entries)[0]
        for item in self.suites():
            if item["step"] == key:
                return item
        raise ValueError("No saved suite %r. suites() lists them" % ref)


# ---- JSON scenario plans (the only place with named step IDs) ----

def scenario(plan, output, mgr=None, mgr_port=None, **options):
    """Run or resume a JSON scenario plan (lf_l3_l4_toolbox.py scenario PLAN --output DIR ...); its exit code.
    options: run_id=, step=, through=, next=True, status=True, ack=True, retry=True."""
    argv = lfs.command_line("toolbox", ["scenario"], mgr or "localhost", mgr_port or 8080, [str(plan)],
                            output=str(output), **options)
    _, code, _ = lfs._execute("toolbox", argv)
    return code


# ---- command line: read back a run ----

def main():
    p = argparse.ArgumentParser(description="Show everything saved under a toolbox workflow run ID", epilog=__doc__,
                                formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--run-id", required=True, help="workflow run ID")
    p.add_argument("--json", action="store_true", help="print it as JSON")
    args = p.parse_args()
    wf = Workflow(args.run_id)
    if not (wf.folder / "scenario_state.json").exists():
        sys.exit("No workflow has been saved for run ID %r" % args.run_id)
    ts.print_workflow_info(wf.state(), wf.folder, as_json=args.json)


if __name__ == "__main__":
    main()
