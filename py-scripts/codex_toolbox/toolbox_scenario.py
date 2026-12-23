"""Run named Toolbox steps from the CLI or a JSON plan and persist their results."""

from contextlib import contextmanager
from copy import copy
from datetime import datetime, timedelta, timezone
from hashlib import sha256
from html import escape
import json
import logging
import math
import os
from pathlib import Path
import re
import sys
from time import sleep


WIFI_SETTINGS = {"args", "password_env", "profile", "profile_file"}
STEP_ID = re.compile(r"[A-Za-z0-9][A-Za-z0-9_-]*")
FIELDS = {
    "stations": WIFI_SETTINGS,
    "clients": {"select", "names", "group", "group_file", "configure"},
    "pause": {"message"},
    "create": {"args", "clients", "select"},
    "run": {"args", "cx", "select", "port_reset", "delay", "start_at"},
    "report": {"runs", "manual"},
}
# Lab setup and capture steps, as lf_create_station.py / lf_l3_l4_toolbox.py set_radio | vap | vlan | sniff:
# {"id": ..., "action": "vap", "args": ["--radio", "1.1.wiphy0", "--ssid", "lab-ap", ...]}
PORT_ACTIONS = ("set_radio", "vap", "vlan", "sniff")
FIELDS.update({action: {"args", "password_env"} for action in PORT_ACTIONS})


def add_parser(subcommands):
    parser = subcommands.add_parser("scenario", help="run or resume a staged JSON test plan")
    parser.add_argument("plan", type=Path, help="JSON test plan")
    parser.add_argument("--output", required=True, type=Path, help="directory for checkpoints and results")
    parser.add_argument("--run-id", help="ID shared by all rounds (defaults to the output directory name)")
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument("--next", action="store_true", help="run just the next pending step")
    modes.add_argument("--step", help="run this step if it is next")
    modes.add_argument("--through", help="resume up to and including this step")
    modes.add_argument("--status", action="store_true", help="list the steps and their status")
    parser.add_argument("--ack", action="store_true", help="acknowledge a manual pause named by --step")
    parser.add_argument("--retry", action="store_true", help="retry an interrupted step after checking its artifacts")


def add_workflow_parser(subcommands, stations, add_traffic_args, add_monitor_args):
    parser = subcommands.add_parser("workflow", help="set up and run traffic under one run ID using CLI options")
    parser.add_argument("--run-id", required=True, help="ID shared by all commands in this workflow")
    parser.add_argument("--mgr", dest="workflow_manager", help="LANforge manager (saved on the first command)")
    parser.add_argument("--mgr_port", dest="workflow_port", type=int, help="LANforge API port (saved on first use)")
    parser.add_argument("--retry", action="store_true", help="retry the interrupted step with the supplied options")
    commands = parser.add_subparsers(dest="action", required=True)

    p = commands.add_parser("stations", help="create and save virtual stations")
    stations.add_create_args(p, allow_cleanup=True)
    p.add_argument("--password-env", help="read the Wi-Fi password from this environment variable")

    clients = commands.add_parser("clients", help="list available clients, list saved sets, or save existing clients")
    clients.add_argument("--available", action="store_true", help="query the manager for real and virtual clients")
    connect = commands.add_parser("connect", help="configure existing clients on Wi-Fi and save their ports")
    for p in (clients, connect):
        selectors = p.add_mutually_exclusive_group(required=p is connect)
        selectors.add_argument("--device_list", help="LANforge selector, such as real, virtual, or a list of ports")
        selectors.add_argument("--names", help="comma-separated exact device names, ports, or serials")
        selectors.add_argument("--group", help="name of an existing saved client group")
        p.add_argument("--group_file", help="load the group from this CSV")
    stations.add_wifi_args(connect)
    connect.add_argument("--timeout", type=int, default=120, help="seconds to wait for Wi-Fi client IPs")
    connect.add_argument("--password-env", help="read the Wi-Fi password from this environment variable")
    connect.add_argument("--pre_cleanup", "--precleanup", action="store_true",
                         help="remove traffic CXs and endpoints attached to selected clients before connecting")

    stations.add_ports_parsers(commands)  # set_radio / vap / vlan / sniff steps (setup #N / capture #N)
    commands.choices["vap"].add_argument("--password-env", help="read the VAP passphrase from this environment "
                                                                "variable")

    create = commands.add_parser("create", help="create one traffic suite using --proto")
    suite = commands.add_parser("suite", help="create and number suites by name without starting them")
    suite.add_argument("tests", help="comma-separated suite names, e.g. tcp,udp,http")
    for p in (create, suite):
        sources = p.add_mutually_exclusive_group()
        sources.add_argument("--clients", help="saved client set numbers, comma-separated (default: all saved sets)")
        sources.add_argument("--device_list", help="LANforge selector for existing clients")
        p.add_argument("--select", help="subset of clients by port or list position, comma-separated")
        add_traffic_args(p, include_proto=p is create)

    p = commands.add_parser("run", help="start and sample saved traffic suites")
    suites = p.add_mutually_exclusive_group()
    suites.add_argument("saved_suites", nargs="?", metavar="SUITES",
                        help="all or a comma-separated list of suite numbers or testcase names")
    suites.add_argument("--suites", help="all or a comma-separated list of suite numbers or testcase names")
    p.add_argument("--select", help="subset of clients by port or list position, comma-separated")
    schedule = p.add_mutually_exclusive_group()
    schedule.add_argument("--delay", type=float, help="seconds after the preceding step finishes")
    schedule.add_argument("--start-at", help="earliest start as an ISO 8601 timestamp with timezone offset")
    p.add_argument("--reset_clients", help="clients to reset during traffic, by port or list position")
    p.add_argument("--reset_count", type=int, default=5, help="number of reset attempts per client")
    p.add_argument("--reset_interval", type=float, default=10, help="seconds before each reset attempt")
    p.add_argument("--reset_timeout", type=float, default=60, help="seconds to wait for reconnection")
    add_monitor_args(p, test=True, include_csv=False)

    p = commands.add_parser("report", help="generate reports from saved samples")
    p.add_argument("--rounds", help="comma-separated round numbers (default: all completed rounds)")
    commands.add_parser("status", help="list every step of the run ID with its number and status")
    commands.add_parser("suites", help="list suite numbers and the rounds that ran them")
    commands.add_parser("discard", help="drop the incomplete step so the run can go on (its folder is kept)")
    p = commands.add_parser("info", help="show everything saved under the run ID: client sets, suites, rounds, reports")
    p.add_argument("--json", action="store_true", help="print it as JSON")


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(",", ":"))


def fingerprint(data):
    return sha256(canonical(data).encode()).hexdigest()


def write_file(path, text):
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(text, encoding="utf-8")
    temporary.replace(path)


def write_json(path, value):
    write_file(path, json.dumps(value, indent=2) + "\n")


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def named_refs(value):
    if isinstance(value, str):
        return [value]
    if isinstance(value, list) and value and all(isinstance(item, str) for item in value):
        return list(dict.fromkeys(value))
    raise ValueError("Expected a step ID or a non-empty list of step IDs")


def run_profiles(step, actions):
    if step.get("cx") == "all":
        return [key for key, action in actions.items() if action == "create"]
    return named_refs(step.get("cx"))


# A CLI workflow names its steps itself: the run ID is the only name the user gives. Each kind of step is numbered
# in creation order (client set #1, suite #1, round #1, report #1) and saved under the key "<kind>-<number>".
WORKFLOW_KINDS = {"stations": "set", "clients": "set", "connect": "set", "create": "suite", "run": "round",
                  "report": "report", "set_radio": "setup", "vap": "setup", "vlan": "setup", "sniff": "capture"}


def workflow_kind_actions(kind):
    return tuple(action for action, name in WORKFLOW_KINDS.items() if name == kind)


def workflow_suite_numbers(entries):
    return workflow_numbers(entries, workflow_kind_actions("suite"))


def workflow_client_numbers(entries):
    return workflow_numbers(entries, workflow_kind_actions("set"))


def workflow_round_numbers(entries):
    return workflow_numbers(entries, workflow_kind_actions("round"))


def workflow_report_numbers(entries):
    return workflow_numbers(entries, workflow_kind_actions("report"))


def workflow_numbers(entries, actions):
    # Checkpoints record steps in execution order, so later suites cannot change an assigned number.
    ids = [key for key, entry in entries.items() if entry["action"] in actions and entry["status"] == "done"]
    return {key: number for number, key in enumerate(ids, 1)}


def scheduled_time(value):
    if isinstance(value, str):
        try:
            start = datetime.fromisoformat(value.replace("Z", "+00:00"))
            if start.utcoffset() is not None:
                return start.astimezone(timezone.utc)
        except (ValueError, OverflowError):
            pass
    raise ValueError("start_at must be an ISO 8601 timestamp with an offset, such as 2026-12-14T15:00:00+05:30")


def validate_schedule(step):
    if "start_at" in step and "delay" in step:
        raise ValueError(f"{step['id']}: choose start_at or delay")
    if "start_at" in step:
        scheduled_time(step["start_at"])
    if "delay" in step:
        delay = step["delay"]
        if type(delay) not in (int, float) or not 0 <= delay < timedelta.max.total_seconds():
            raise ValueError(f"{step['id']}: delay must be a finite, non-negative number of seconds")


def validate_traffic(toolbox, proto):
    allowed = set(toolbox.L3Test.TESTS) | set(toolbox.L4Test.TESTS) | {"ping"}
    if proto not in allowed:
        raise ValueError(f"Unsupported CX protocol {proto!r}. Use {', '.join(sorted(allowed))}")


def validate_run(toolbox, args, step):
    duration = toolbox.Realm.duration_time_to_seconds(args.duration)
    if duration <= 0 or args.interval <= 0:
        raise ValueError("Use a positive duration and sampling interval")
    if args.flush < 0 or not 0 <= args.pass_pct <= 100:
        raise ValueError("Use a non-negative flush interval and a success threshold from 0 to 100")
    if "port_reset" not in step:
        return
    reset = step["port_reset"]
    if not isinstance(reset, dict) or reset.keys() - {"select", "count", "interval", "timeout"}:
        raise ValueError("port_reset accepts select, count, interval, and timeout")
    if "select" not in reset:
        raise ValueError("Specify the run clients to reset in port_reset.select")
    count, interval, timeout = reset.get("count", 5), reset.get("interval", 10), reset.get("timeout", 60)
    if type(count) is not int or count < 1:
        raise ValueError("port_reset.count must be a positive integer")
    if type(interval) not in (int, float) or not math.isfinite(interval) or not 0 <= interval < duration:
        raise ValueError("port_reset.interval must be non-negative and shorter than the run duration")
    if type(timeout) not in (int, float) or not math.isfinite(timeout) or timeout <= 0:
        raise ValueError("port_reset.timeout must be positive and finite")
    args.reset_count, args.reset_interval, args.reset_timeout = count, interval, timeout
    args.reset_clients = None  # PortReset receives only the explicitly selected client ports.


def step_args(toolbox, action, step, profile=None):
    items = step.get("args", [])
    if not isinstance(items, list):
        raise ValueError("args must be a JSON list of CLI arguments")
    flags, password_env = [], None
    for item in items:
        if isinstance(item, str):
            flags.append(item)
            continue
        if (action not in ("stations", "connect", "vap") or not flags or flags[-1] != "--passwd"
                or not isinstance(item, dict) or item.keys() != {"password_env"} or password_env is not None):
            raise ValueError("Only --passwd can take a single password_env object in args")
        password_env = item["password_env"]
        if not isinstance(password_env, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", password_env):
            raise ValueError("password_env must name an environment variable")
        flags[-1] = "--passwd=__scenario_password__"
    if password_env and ("password_env" in step or sum(
        flag.split("=", 1)[0] == "--passwd" for flag in flags
    ) != 1):
        raise ValueError("Choose one Wi-Fi password source in the step")
    if any(flag in ("--help", "-h", "--") for flag in flags):
        raise ValueError("args must contain option flags and values")
    if profile:
        inherited = []
        for key, value in profile.items():
            if key in ("profile", "dut", "ssid_idx", "bssid") or (key == "mode" and action == "connect"):
                continue
            if type(value) is bool:
                if value:
                    inherited.append("--" + key)
            else:
                inherited.append(f"--{key}={value}")
        flags = inherited + flags
    elif "profile" in step:
        # Validate the CLI arguments before loading the saved profile for execution.
        flags = ["--ssid", "__scenario_profile__", *flags]
    if action == "stations":
        args = toolbox.parse_args(["stations", *flags])
    elif action in PORT_ACTIONS:
        args = toolbox.parse_args([action, *flags])
    elif action == "connect":
        args = toolbox.lf_create_station.parse_args(["connect", *flags])
        if args.device_list or args.group_name or args.group or args.profile or args.profile_name:
            raise ValueError("Use the clients step's names or group field to select real devices")
        if not args.ssid or args.timeout <= 0:
            raise ValueError("configure.args must include --ssid and a positive --timeout")
    elif action == "create":
        args = toolbox.parse_args(["create", "--device_list", "__scenario_clients__", *flags])
        if args.device_list != "__scenario_clients__":
            raise ValueError("Choose clients with the clients and select fields")
        validate_traffic(toolbox, args.proto)
    else:
        args = toolbox.parse_args(["test", *flags])
        if args.csv is not None or args.names or args.no_start:
            raise ValueError("A run controls the CX names, start/stop, and CSV location")
        validate_run(toolbox, args, step)
    if password_env:
        args.password_env_arg = password_env
    return args


def load_plan(toolbox, path):
    # Keep line breaks so JSON parse errors point to the original plan lines.
    source = path.read_text(encoding="utf-8")
    plan = json.loads(re.sub(r"^[ \t]*//[^\n]*", "", source, flags=re.MULTILINE))
    if not isinstance(plan, dict) or plan.keys() - {"manager", "manager_port", "steps"}:
        raise ValueError("The plan accepts manager, manager_port, and steps")
    if not isinstance(plan.get("steps"), list) or not plan["steps"]:
        raise ValueError("steps must be a non-empty array")
    actions = {}
    parsed = {}
    for step in plan["steps"]:
        if not isinstance(step, dict):
            raise ValueError("Each step must be a JSON object")
        key, action = step.get("id"), step.get("action")
        if not isinstance(key, str) or not STEP_ID.fullmatch(key) or key in actions:
            raise ValueError(f"Invalid or repeated step ID {key!r}")
        if not isinstance(action, str) or action not in FIELDS:
            raise ValueError(f"{key}: unknown action {action!r}")
        unknown = step.keys() - FIELDS[action] - {"id", "action"}
        if unknown:
            raise ValueError(f"{key}: unexpected fields {', '.join(sorted(unknown))}")
        if action in ("stations", "create", "run") + PORT_ACTIONS:
            parsed[key] = step_args(toolbox, action, step)
        if action == "create":
            refs = named_refs(step.get("clients"))
            if any(actions.get(ref) not in ("stations", "clients") for ref in refs):
                raise ValueError(f"{key}: clients must reference earlier client steps")
        if action == "run":
            refs = run_profiles(step, actions)
            if not refs or any(actions.get(ref) != "create" for ref in refs):
                raise ValueError(f"{key}: cx must select earlier create steps")
            validate_schedule(step)
        if action == "report":
            if "runs" in step and any(actions.get(ref) != "run" for ref in named_refs(step["runs"])):
                raise ValueError(f"{key}: runs must reference earlier run steps")
            if type(step.get("manual", False)) is not bool:
                raise ValueError(f"{key}: manual must be true or false")
        if action == "pause" and not isinstance(step.get("message", ""), str):
            raise ValueError(f"{key}: message must be text")
        if action == "clients":
            if len(step.keys() & {"select", "names", "group"}) > 1:
                raise ValueError(f"{key}: choose one of select, names, or group")
            if "names" in step:
                names = step["names"]
                if not isinstance(names, list) or not names or any(
                    not isinstance(name, str) or not name.strip() for name in names
                ):
                    raise ValueError(f"{key}: names must be a non-empty list of exact names, port IDs, or serials")
            if "group_file" in step and "group" not in step:
                raise ValueError(f"{key}: group_file requires a saved group name")
            for field in step.keys() & {"group", "group_file"}:
                if not isinstance(step[field], str) or not step[field].strip():
                    raise ValueError(f"{key}: {field} must be non-empty text")
        settings = step
        if action == "clients" and "configure" in step:
            settings = step["configure"]
            if not step.keys() & {"names", "group"} or not isinstance(settings, dict) or settings.keys() - WIFI_SETTINGS:
                raise ValueError(f"{key}: configure requires exact names or a saved group")
            parsed[key] = step_args(toolbox, "connect", settings)
        if "profile_file" in settings and "profile" not in settings:
            raise ValueError(f"{key}: profile_file requires a saved profile name")
        for field in settings.keys() & {"profile", "profile_file", "password_env"}:
            if not isinstance(settings[field], str) or not settings[field].strip():
                raise ValueError(f"{key}: {field} must be non-empty text")
        actions[key] = action
    return plan, parsed


def select_ports(ports, selection):
    if selection == "all":
        return ports
    items = [selection] if isinstance(selection, str) else selection
    if not isinstance(items, list) or not items:
        raise ValueError("select must be all, ask, a port ID, or a list of port IDs or client numbers")
    selected = []
    for item in items:
        if type(item) is int and 1 <= item <= len(ports):
            item = ports[item - 1]
        if item not in ports:
            raise ValueError(f"{item!r} is outside the saved client set")
        if item not in selected:
            selected.append(item)
    return selected


def choose_ports(ports, selection, names=None):
    if selection != "ask":
        return select_ports(ports, selection)
    if not sys.stdin.isatty():
        raise ValueError('Select clients in a terminal or replace "ask" with ports or client numbers')
    for number, port in enumerate(ports, 1):
        name = (names or {}).get(port)
        print(f"  {number}. {name} ({port})" if name and name != port else f"  {number}. {port}")
    while True:
        text = input("Select saved clients by number or port ID (e.g. 1,3 or all): ").strip()
        items = [word.strip() for word in text.split(",")]
        try:
            if text == "all":
                return ports
            return select_ports(ports, [int(word) if re.fullmatch(r"[0-9]{1,9}", word) else word for word in items])
        except ValueError as error:
            print(error)


class Scenario:
    def __init__(self, toolbox, launch, plan, parsed, state):
        self.tb = toolbox
        self.launch = launch
        self.steps = plan["steps"]
        self.parsed = parsed
        self.state = state
        self.output = launch.output
        self.lf = None

    def manager(self):
        if self.lf is None:
            self.lf = self.tb.Realm(self.state["manager"], self.state["manager_port"])
        return self.lf

    def completed(self, references):
        return [self.state["steps"][key]["result"] for key in named_refs(references)]

    def saved_profile_args(self, action, settings):
        profiles = self.tb.lf_create_station.read_profiles(settings.get("profile_file"), self.state["manager"])
        name = settings["profile"]
        if name not in profiles:
            raise ValueError(f"Saved Wi-Fi profile {name!r} was not found")
        return step_args(self.tb, action, settings, profiles[name])

    def ports(self, step, args, folder):
        """set_radio / vap / vlan / sniff on the run's manager. A sniff's pcap is copied into the step folder
        unless --local_outfile names another place. Result: radios / created / deleted ports, or the pcap."""
        args.cmd = step["action"]
        args.mgr = self.state["manager"]
        variable = getattr(args, "password_env_arg", None) or step.get("password_env") or \
            getattr(args, "password_env", None)
        if variable and args.cmd == "vap":
            if not os.environ.get(variable):
                raise ValueError(f"Set the environment variable {variable} before creating VAPs")
            args.passwd = os.environ[variable]
        if args.cmd == "sniff" and not args.local_outfile and not args.no_ssh:
            args.local_outfile = str(folder / os.path.basename(args.outfile))
        result = self.tb.lf_create_station.ports_command(self.manager(), args)
        out = {"command": args.cmd}
        if "ports" in result:
            out["created"] = result["ports"]
        for field in ("radios", "deleted", "pcap"):
            if field in result:
                out[field] = result[field]
        if result.get("local"):
            local = Path(result["local"]).resolve()
            inside = local.is_relative_to(self.output.resolve())
            out["artifact" if inside else "local"] = local.relative_to(self.output.resolve()).as_posix() \
                if inside else str(local)
        return out

    def wifi_args(self, args, settings):
        args.mgr = self.state["manager"]
        args.mgr_port = self.state["manager_port"]
        variable = getattr(args, "password_env_arg", None) or settings.get("password_env")
        if variable:
            password = os.environ.get(variable)
            if not password:
                raise ValueError(f"Set the environment variable {variable} before configuring Wi-Fi")
            args.passwd = password
        self.tb.lf_create_station.set_bgscan(args.bgscan)

    def configure_clients(self, lf, matches, args, settings, *, allow_virtual=False):
        stations = self.tb.lf_create_station
        if not matches:
            raise ValueError("No clients matched the Wi-Fi configuration selection")
        if not allow_virtual:
            other = [client["name"] for client in matches if client["kind"] != "real"]
            if other:
                raise ValueError("Real device configuration requires physical clients: " + ", ".join(other))
        linux, android, laptops = stations._split(matches)
        supported = [client for client in linux if client.get("port")] + android + laptops
        unavailable = [client["name"] for client in matches if client not in supported]
        if unavailable:
            raise ValueError("Remote Wi-Fi configuration is unavailable for: " + ", ".join(unavailable))
        self.wifi_args(args, settings)
        server_ip = stations.app_server(lf, args)
        if settings.get("pre_cleanup"):
            ports = list(dict.fromkeys(client["port"] for client in matches if client.get("port")))
            if ports:
                cxs, endpoints = stations.delete_traffic(lf, ports)
                print(f"Client pre-cleanup removed {len(cxs)} CXs and {len(endpoints)} endpoints on {', '.join(ports)}",
                      flush=True)
        status = stations.connect(lf, matches, vars(args), server_ip, timeout=args.timeout)
        failed = [client["name"] for client in matches if not status.get(client.get("port"))]
        if failed:
            raise ValueError(f"These clients did not join {args.ssid!r} with an IP: " + ", ".join(failed))

    def clients(self, step, args, folder):
        tb = self.tb
        matches = []
        if step["action"] == "stations":
            self.wifi_args(args, step)
            if args.radio == "ask":
                from toolbox_interactive import select_radio

                if not sys.stdin.isatty():
                    raise ValueError('Choose a radio in a terminal or replace "--radio", "ask" with a radio ID')
                slots = 1 if args.num == "max" else args.num
                if args.station_pre_cleanup:
                    slots = 0
                selection = select_radio(tb.lf_create_station, args.mgr, args.mgr_port, required_slots=slots)
                if selection is None:
                    raise ValueError("No radio selected")
                args.radio, _ = selection
            ports = tb.create_station(self.manager(), args)
        else:
            lf = self.manager()
            inventory = tb.list_clients(lf)
            if "names" in step:
                for name in step["names"]:
                    key = name.strip().casefold()
                    found = [client for client in inventory if any(
                        str(client.get(field) or "").casefold() == key for field in ("name", "user", "port", "serial")
                    )]
                    if not found:
                        raise ValueError(f"Existing client {name!r} was not found")
                    if len(found) != 1:
                        raise ValueError(f"Existing client {name!r} is ambiguous. Use its port ID or ADB serial")
                    if found[0] not in matches:
                        matches.append(found[0])
            elif "group" in step:
                groups = tb.lf_create_station.read_groups(step.get("group_file"))
                members = groups.get(step["group"])
                if not members:
                    raise ValueError(f"Saved group {step['group']!r} was not found or is empty")
                for member in members:
                    if tb.lf_create_station.NEW.fullmatch(member):
                        raise ValueError("Use a stations step for new virtual stations in a scenario")
                    selected = tb.select_clients(inventory, member)
                    if not selected:
                        raise ValueError(f"Saved group member {member!r} matched no existing client")
                    matches.extend(client for client in selected if client not in matches)
            else:
                selector = step.get("select", "all")
                if not isinstance(selector, str) or not selector.strip():
                    raise ValueError("A clients step needs a LANforge selector such as real or 1.1.sta0000")
                matches = tb.select_clients(inventory, selector)
                if step["action"] == "connect":
                    for item in tb.split_commas(selector):
                        if not tb.select_clients(inventory, item):
                            raise ValueError(f"Client selector {item!r} matched no available devices")
            if "configure" in step:
                self.configure_clients(lf, matches, args, step["configure"], allow_virtual=step["action"] == "connect")
            elif step.keys() & {"names", "group"}:
                without_port = [client["name"] for client in matches if not client.get("port")]
                if without_port:
                    raise ValueError("These clients do not have Wi-Fi ports yet: " + ", ".join(without_port))
            ports = list(dict.fromkeys(client["port"] for client in matches if client.get("port")))
        if not ports:
            raise ValueError("The step did not save any client ports")
        artifact = folder / "clients.json"
        saved_clients = {client["port"]: client.get("name") or client["port"] for client in matches if client.get("port")}
        if step["action"] == "stations":  # new virtual stations are shown by their short name, e.g. sta0000
            saved_clients = {port: port.rsplit(".", 1)[-1] for port in ports}
        result = {"ports": ports, "client_names": saved_clients}
        if step["action"] == "stations":
            result["radio"] = args.radio
        elif step["action"] == "connect":
            result["ssid"] = args.ssid
        if self.state.get("workflow"):
            result.update(run_id=self.state["run_id"], client_set_id=step["id"],
                          client_set_number=len(workflow_client_numbers(self.state["steps"])) + 1)
        write_json(artifact, {"manager": self.state["manager"], **result})
        result["artifact"] = self.link(artifact)
        return result

    def create(self, step, args, folder):
        tb = self.tb
        lf = self.manager()
        inventory = tb.list_clients(lf)
        if "device_list" in step:
            clients = tb.select_clients(inventory, step["device_list"])
            names = {client["port"]: client.get("name") or client["port"] for client in clients if client.get("port")}
            pools = [{"ports": list(names), "client_names": names}]
        else:
            pools = self.completed(step["clients"])
        ports = list(dict.fromkeys(port for pool in pools for port in pool["ports"]))
        if not ports:
            raise ValueError("No Wi-Fi client ports matched the traffic profile")
        names = {port: name for pool in pools for port, name in pool.get("client_names", {}).items()}
        picked = choose_ports(ports, step.get("select", "all"), names)
        live = tb.wifi_port(inventory)
        unavailable = [port for port in picked if not live.get(port, {}).get("ip")]
        if unavailable:
            raise ValueError("Wait for these saved clients to reconnect: " + ", ".join(unavailable))
        test = args.proto
        args.scenario_tag = fingerprint([self.state["run_id"], self.state["started_at"], step["id"]])[:10]
        os_of = {port: live[port]["os"] for port in picked}
        if test in ("browser", "video") and any(os != "Android" for os in os_of.values()):
            raise ValueError(f"{test} requires Android clients")
        if test in tb.L3Test.TESTS:
            layer = tb.L3Test(lf, args)
        elif test == "ping":
            layer = tb.GenTest(lf, args)
        else:
            layer = tb.L4Test(lf, args)
        cfg = layer.settings(test)
        if (layer.kind == "l3" or (test == "ping" and not args.ping_dest)) and not args.upstream:
            raise ValueError(f"{test} needs an upstream port")
        if layer.kind == "l4" and not (args.upstream or cfg.get("url") or cfg.get("site")):
            raise ValueError(f"{test} needs an upstream port or a URL")
        endpoint_ports = {name: port for port, name, _ in layer.endpoint_jobs(picked, layer.endpoint_variants(test, cfg))}
        if test == "mcast":
            endpoint_ports[layer.multicast_sender_name(args.upstream)] = None
        if not endpoint_ports:
            raise ValueError("The CX step has no endpoint jobs")
        existing = layer.existing()
        if existing is None:
            raise ValueError(f"LANforge could not list {layer.kind} endpoints")
        reserved = {name for item in self.state["steps"].values()
                    for name in item.get("result", {}).get("endpoint_ports", {})}
        conflicts = endpoint_ports.keys() & (existing | reserved)
        if conflicts:
            raise ValueError("CX names already exist or belong to a saved step: " + ", ".join(sorted(conflicts)))
        identity = {}
        if self.state.get("workflow"):
            entries = self.state["steps"]
            client_numbers = workflow_client_numbers(entries)
            identity = {"run_id": self.state["run_id"], "suite_id": step["id"],
                        "suite_number": len(workflow_suite_numbers(entries)) + 1,
                        "client_sets": {key: client_numbers[key] for key in step.get("clients", [])}}
        write_json(folder / "planned-cx.json", {**identity, "endpoint_ports": endpoint_ports})
        args.mgr = self.state["manager"]
        if layer.kind == "l4":
            tb.L4Test.RUN_INFO.pop(test, None)
        names = tb.create_traffic(lf, args, test, picked, os_of)
        current = layer.existing()
        if set(names) != set(endpoint_ports) or current is None or set(names) - current:
            raise ValueError("LANforge did not confirm every planned endpoint. See planned-cx.json")
        artifact = folder / "cx.json"
        result = {
            **identity,
            "test": test, "ports": picked, "endpoint_ports": endpoint_ports,
            "client_names": {port: live[port].get("name") or port for port in picked},
            "cross_connects": ["CX_" + name for name in names] if test != "mcast" else [],
            "upstream": args.upstream,
            "traffic_targets": {name: tb.Traffic.CONNS[name] for name in names if name in tb.Traffic.CONNS},
            "suite_info": tb.L4Test.RUN_INFO.get(test, {}) if layer.kind == "l4" else {},
            "artifact": self.link(artifact),
        }
        write_json(artifact, result)
        return result

    def run(self, step, args, folder):
        tb = self.tb
        steps = self.state["steps"]
        profiles = run_profiles(step, {key: entry["action"] for key, entry in steps.items()
                                       if entry["status"] == "done"})
        sets = self.completed(profiles)
        ports = list(dict.fromkeys(port for group in sets for port in group["ports"]))
        client_names = {port: name for group in sets for port, name in group.get("client_names", {}).items()}
        selected = choose_ports(ports, step.get("select", "all"), client_names)
        picked = set(selected)
        reset_ports = choose_ports(selected, step["port_reset"]["select"], client_names) if "port_reset" in step else []
        names, targets, suites, app_ports = [], {}, {}, set()
        profile_endpoints = {}
        for profile, group in zip(profiles, sets):
            used = picked.intersection(group["ports"])
            if not used:
                continue
            test = group["test"]
            suite_info = group["suite_info"]
            if suite_info:
                if test in suites and suites[test] != suite_info:
                    raise ValueError(f"Run {test} sets with different settings in separate steps")
                suites[test] = suite_info
            if test in ("browser", "video"):
                if app_ports & used:
                    raise ValueError("Run browser and video on the same Android client in separate steps")
                app_ports.update(used)
            for name, port in group["endpoint_ports"].items():
                if port is None or port in used:
                    names.append(name)
                    profile_endpoints.setdefault(profile, []).append(name)
                    if name in group["traffic_targets"]:
                        targets[name] = group["traffic_targets"][name]
        if not names:
            raise ValueError("The run step selected no saved endpoints")
        if self.state.get("workflow"):
            numbers = workflow_suite_numbers(steps)
            active_suites = ", ".join(f"#{numbers[key]} {steps[key]['result']['test']}" for key in profile_endpoints)
            print(f"  Selected suites {active_suites}", flush=True)

        lf = self.manager()
        live = tb.wifi_port(tb.list_clients(lf))
        unavailable = sorted(port for port in picked if not live.get(port, {}).get("ip"))
        if unavailable:
            raise ValueError("Wait for these saved clients to reconnect: " + ", ".join(unavailable))
        missing = []
        for kind in {tb.kind_of(name) for name in names}:
            existing = tb.LAYERS[kind](lf).existing()
            if existing is None:
                raise ValueError(f"LANforge could not list {kind} endpoints")
            missing.extend(name for name in names if tb.kind_of(name) == kind and name not in existing)
        if missing:
            raise ValueError("Saved endpoints no longer exist: " + ", ".join(missing))

        tb.Traffic.CONNS.clear()
        tb.Traffic.CONNS.update(targets)
        tb.L4Test.RUN_INFO.clear()
        tb.L4Test.RUN_INFO.update(suites)
        handlers = set(logging.getLogger().handlers)
        args.csv = str(folder / "samples.csv")
        resetter = None
        reset_csv = folder / "samples_port_reset.csv"
        if reset_ports:
            resetter = tb.PortReset(lf, args, reset_ports, str(reset_csv))
            eligible = {client["port"] for client in resetter.clients}
            unsupported = set(reset_ports) - eligible
            if unsupported:
                raise ValueError("Port reset is unavailable for: " + ", ".join(sorted(unsupported)))
        tb.result_file(args.csv, args)
        try:
            sampler = tb.sample_round(lf, args, names, args.csv, resetter, strict_reset=True)
            if sampler.interrupted:
                raise KeyboardInterrupt
            if not sampler.saved:
                raise ValueError("The run collected no samples")
            if resetter is not None and not resetter.rows:
                raise ValueError("The run completed without recording any requested port resets")
            verdicts = sampler.evaluate(args.pass_pct)
            if not verdicts:
                raise ValueError("The run produced no endpoint verdicts")
        finally:
            for handler in set(logging.getLogger().handlers) - handlers:
                logging.getLogger().removeHandler(handler)
                handler.close()
        result = {"duration": args.duration, "ports": sorted(picked), "endpoints": names,
                  "profile_endpoints": profile_endpoints,
                  "passed": sum(verdicts.values()), "failed": len(verdicts) - sum(verdicts.values()),
                  "csv": self.link(Path(args.csv)), "summary": self.link(folder / "samples_summary.csv")}
        if resetter is not None:
            result["port_reset_csv"] = self.link(reset_csv)
        return result

    def link(self, path):
        return path.relative_to(self.output).as_posix()

    def run_row(self, key):
        entry = self.state["steps"][key]
        run = entry["result"]
        endpoints = run.get("profile_endpoints")
        if endpoints is None:
            step = next(step for step in self.steps if step["id"] == key)
            profiles = named_refs(step["cx"])
        else:
            profiles = list(endpoints)
        row = {
            "run_id": self.state["run_id"], "step": key, "attempt": entry["attempt"],
            "profiles": canonical(profiles), "profile_endpoints": canonical(endpoints) if endpoints else "",
            "scheduled_at": entry.get("scheduled_at", ""), "started_at": entry.get("started_at", ""),
            "finished_at": entry.get("finished_at", ""), "duration": run["duration"],
            "clients": len(run["ports"]), "client_ports": canonical(run["ports"]),
            "passed": run["passed"], "failed": run["failed"], "csv": run["csv"],
            "summary": run["summary"], "port_reset_csv": run.get("port_reset_csv", ""),
        }
        if self.state.get("workflow"):
            numbers = workflow_suite_numbers(self.state["steps"])
            row["suite_numbers"] = canonical({key: numbers[key] for key in profiles})
        return row

    def write_runs(self):
        rows = [self.run_row(key) for key, entry in self.state["steps"].items()
                if entry["action"] == "run" and entry["status"] == "done"]
        if rows:
            temporary = self.output / "runs.csv.tmp"
            self.tb.write_csv(str(temporary), rows)
            temporary.replace(self.output / "runs.csv")

    def round_label(self, key):
        """("Round #2", "#1 tcp, #3 udp") in a workflow; the step ID and its CX profiles in a JSON scenario."""
        entries = self.state["steps"]
        suites = list(entries[key]["result"].get("profile_endpoints") or [])
        if not self.state.get("workflow"):
            return key, ", ".join(suites)
        numbers = workflow_suite_numbers(entries)
        return (workflow_label(entries, key).capitalize(), ", ".join(
            "#%s %s" % (numbers.get(s, "?"), entries[s].get("result", {}).get("test", s)) for s in suites))

    def report(self, step, folder):
        ids = named_refs(step["runs"]) if "runs" in step else [
            key for key, entry in self.state["steps"].items() if entry["action"] == "run" and entry["status"] == "done"]
        if not ids:
            raise ValueError("The report needs at least one completed run")
        rows = []
        for key in ids:
            row = self.run_row(key)
            csv = self.output / row["csv"]
            reports = self.tb.rp.reports(str(csv.parent))
            if not reports:
                raise ValueError(f"Could not build the report for {key}")
            row["report"] = self.link(Path(reports[0]))
            rows.append(row)
        summary = folder / "scenario_summary.csv"
        self.tb.write_csv(str(summary), rows)
        rounds, details = [], []
        for row in rows:
            href = lambda field: os.path.relpath(self.output / row[field], folder)  # noqa: E731
            label, tests = self.round_label(row["step"])
            rounds.append({"label": label, "tests": tests, "summary": str(self.output / row["summary"]),
                           "started": local_time(row["started_at"]), "duration": row["duration"],
                           "files": [(name, href(field)) for name, field in (
                               ("Report", "report"), ("Samples", "csv"), ("Summary", "summary"),
                               ("Port resets", "port_reset_csv")) if row[field]]})
            page = (self.output / row["report"]).read_text(encoding="utf-8")
            base = '<base href="%s/">' % escape(os.path.dirname(href("report")))
            details.append((label, page.replace("<head>", "<head>" + base, 1)))
        note = "Run ID %s · %d rounds" % (escape(self.state["run_id"]), len(rows))
        links = ('<a href="scenario_summary.csv">rounds CSV</a> · <a href="overall_by_test.csv">tests CSV</a> · '
                 '<a href="overall_by_client.csv">clients CSV</a> · <a href="#levels">each round\'s full report</a>')
        report = Path(self.tb.rp.write_overall(str(folder), "Candela Report · Overall · %s" % self.state["run_id"], note,
                                               rounds, details, links))
        return {"report": self.link(report), "summary": self.link(summary), "runs": ids}

    def execute(self, step, folder):
        action = step["action"]
        args = copy(self.parsed.get(step["id"]))
        if action == "stations" and "profile" in step:
            args = self.saved_profile_args("stations", step)
        if action == "clients" and "profile" in step.get("configure", {}):
            args = self.saved_profile_args("connect", step["configure"])
        if action in ("stations", "clients", "connect"):
            return self.clients(step, args, folder)
        if action in PORT_ACTIONS:
            return self.ports(step, args, folder)
        if action == "create":
            return self.create(step, args, folder)
        if action == "run":
            return self.run(step, args, folder)
        if action == "report":
            return self.report(step, folder)
        return {"message": step.get("message", "")}


def local_time(stamp):
    """A saved ISO time as this computer's clock time, like the round reports show it."""
    try:
        return datetime.fromisoformat(stamp).astimezone().strftime("%Y-%m-%d %H:%M:%S")
    except (TypeError, ValueError):
        return stamp or ""


def checkpoint(path, state, manager, port, launch):
    if not isinstance(manager, str) or not manager.strip() or type(port) is not int or not 1 <= port <= 65535:
        raise ValueError("Use a LANforge manager address and an integer manager port from 1 to 65535")
    if state is None:
        state = {"manager": manager, "manager_port": port, "steps": {}}
    if (state["manager"], state["manager_port"]) != (manager, port):
        raise ValueError("This output folder is already tied to a different manager")
    if launch.run_id is not None and not launch.run_id.strip():
        raise ValueError("--run-id must be non-empty")
    state.setdefault("run_id", launch.run_id or launch.output.name or "scenario")
    if launch.run_id is not None and state["run_id"] != launch.run_id:
        raise ValueError(f"This output folder is tied to run ID {state['run_id']!r}")
    if "started_at" not in state:
        start = datetime.fromtimestamp(path.stat().st_mtime, timezone.utc) if path.exists() else datetime.now(timezone.utc)
        state["started_at"] = start.isoformat()
    return state


def load_state(path, plan, launch):
    state = checkpoint(path, read_json(path) if path.exists() else None,
                       plan.get("manager", launch.mgr), plan.get("manager_port", launch.mgr_port), launch)
    if state.get("workflow"):
        raise ValueError("Use the workflow command with an output folder created by workflow")
    recorded = state["steps"]
    for step, (key, saved) in zip(plan["steps"], recorded.items()):
        if key != step["id"] or saved["action"] != step["action"]:
            raise ValueError("Keep the IDs, actions, and order of steps already recorded")
        if saved["status"] == "done" and saved["fingerprint"] != fingerprint(step):
            raise ValueError("The inputs of a completed step changed. Edit only unfinished steps")
    if len(recorded) > len(plan["steps"]):
        raise ValueError("The plan is missing saved steps")
    return state


def acknowledge_pause(step, launch):
    print(step.get("message") or "Pause for an optional manual environment change.")
    if launch.ack:
        return True
    if sys.stdin.isatty():
        return input("Press Enter to resume after the change, or type q to leave it pending: ").strip() == ""
    print(f"Pause pending. Resume with --step {step['id']} --ack.")
    return False


def wait_for_run(step, state):
    if "start_at" in step:
        due = scheduled_time(step["start_at"])
    elif "delay" in step:
        completed = [entry for entry in state["steps"].values() if entry["status"] == "done"]
        base = completed[-1].get("finished_at", state["started_at"]) if completed else state["started_at"]
        try:
            due = scheduled_time(base) + timedelta(seconds=step["delay"])
        except OverflowError as error:
            raise ValueError(f"{step['id']}: delay exceeds the supported calendar range") from error
    else:
        return None
    remaining = (due - datetime.now(timezone.utc)).total_seconds()
    if remaining > 0:
        print(f"{step['id']}: waiting until {due.isoformat()}", flush=True)
    while remaining > 0:
        sleep(min(remaining, 60))
        remaining = (due - datetime.now(timezone.utc)).total_seconds()
    return due.isoformat()


def execute_step(scenario, step, state_path):
    state = scenario.state
    key, action = step["id"], step["action"]
    previous = state["steps"].get(key)
    due = wait_for_run(step, state) if action == "run" else None
    attempt = previous["attempt"] + 1 if previous else 1
    while (scenario.output / "steps" / key / f"attempt-{attempt}").exists():  # a discarded step keeps its folders
        attempt += 1
    folder = scenario.output / "steps" / key / f"attempt-{attempt}"
    entry = {"action": action, "fingerprint": fingerprint(step), "status": "running", "attempt": attempt,
             "started_at": datetime.now(timezone.utc).isoformat()}
    if due is not None:
        entry["scheduled_at"] = due
    if action == "create" and "test" in step:
        entry["test"] = step["test"]
    state["steps"][key] = entry
    write_json(state_path, state)
    name = workflow_label(state["steps"], key) if state.get("workflow") else key
    print(f"{name}: {action} → {folder}", flush=True)
    try:
        folder.mkdir(parents=True, exist_ok=False)
        entry["result"] = scenario.execute(step, folder)
    except (Exception, KeyboardInterrupt, SystemExit):
        entry["status"] = "incomplete"
        write_json(state_path, state)
        raise
    entry["status"] = "done"
    entry["finished_at"] = datetime.now(timezone.utc).isoformat()
    write_json(state_path, state)
    if action == "run":
        scenario.write_runs()
    if state.get("workflow"):
        print_workflow_done(state, key)
    for field in ("artifact", "csv", "report"):
        if field in entry["result"]:
            print(f"  {scenario.output / entry['result'][field]}")
    return int(bool(entry["result"].get("failed")))


def print_workflow_done(state, key):
    """One line naming the finished workflow step by its number."""
    entries = state["steps"]
    entry, result = entries[key], entries[key]["result"]
    label = workflow_label(entries, key)
    if entry["action"] == "create":
        print(f"  {label[0].upper() + label[1:]} created: {len(result['endpoint_ports'])} endpoints on "
              f"{len(result['ports'])} clients", flush=True)
    elif entry["action"] in ("stations", "clients", "connect"):
        print(f"  {label[0].upper() + label[1:]} saved: {len(result['ports'])} clients", flush=True)
    elif entry["action"] == "run":
        print(f"  Round #{workflow_round_numbers(entries)[key]} done: {verdict_text(result)}", flush=True)
    elif entry["action"] == "report":
        print(f"  Report #{workflow_report_numbers(entries)[key]} written", flush=True)
    elif entry["action"] in PORT_ACTIONS:
        done = result.get("created") or result.get("deleted") or result.get("radios") or []
        what = "deleted" if result.get("deleted") else "configured" if result.get("radios") else "created"
        text = f"{len(done)} port(s) {what}: {', '.join(done)}" if done else f"capture {result.get('pcap', '')}"
        print(f"  {label[0].upper() + label[1:]} done: {text}", flush=True)


@contextmanager
def output_lock(output):
    try:
        import fcntl
    except ImportError as error:
        raise ValueError("Run from a Toolbox host with POSIX file locking") from error
    output.mkdir(parents=True, exist_ok=True)
    with (output / ".scenario.lock").open("a") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError("Another Toolbox process is using this output folder") from error
        yield


def print_status(state, steps):
    print(f"Run ID {state['run_id']}")
    numbers = workflow_suite_numbers(state["steps"]) if state.get("workflow") else {}
    client_numbers = workflow_client_numbers(state["steps"]) if state.get("workflow") else {}
    for step in steps:
        key = step["id"]
        entry = state["steps"].get(key, {})
        result = entry.get("result", {})
        if "test" in result:
            label = f"suite #{numbers[key]}, " if key in numbers else ""
            detail = f" ({label}{result['test']}, {len(result['ports'])} clients)"
        elif result.get("failed"):
            detail = f" ({result['failed']} failed)"
        elif "ports" in result:
            label = f"client set #{client_numbers[key]}, " if key in client_numbers else ""
            detail = f" ({label}{len(result['ports'])} clients)"
        else:
            detail = ""
        print(f"{key:<22} {step['action']:<10} {entry.get('status', 'pending')}{detail}")


def verdict_text(result):
    """'16/16 passed' or, with port resets, '8/10 passed (8 endpoints, 2 port-reset clients)'."""
    total = result["passed"] + result["failed"]
    resets = total - len(result["endpoints"])
    text = f"{result['passed']}/{total} passed"
    if resets > 0:
        text += f" ({len(result['endpoints'])} endpoints, {resets} port-reset clients)"
    return text


def workflow_info(state, output):
    """Everything saved under a workflow run ID, by number: client sets with their numbered ports, suites with their
    CXs, rounds with their results and CSVs, and reports. Paths are absolute. The Python API returns this too."""
    entries = state["steps"]
    set_numbers = workflow_client_numbers(entries)
    suite_numbers = workflow_suite_numbers(entries)
    round_numbers = workflow_round_numbers(entries)
    report_numbers = workflow_report_numbers(entries)

    def path(relative):
        return str(output / relative) if relative else ""

    info = {"run_id": state["run_id"], "manager": state.get("manager"), "manager_port": state.get("manager_port"),
            "folder": str(output), "client_sets": [], "suites": [], "rounds": [], "reports": [],
            "incomplete": [workflow_label(entries, key) for key, entry in entries.items() if entry["status"] != "done"]}

    for key, number in set_numbers.items():
        result = entries[key]["result"]
        names = result.get("client_names", {})
        ports = []
        for index, port in enumerate(result["ports"], 1):
            ports.append({"number": index, "port": port, "name": names.get(port) or port})
        info["client_sets"].append({
            "number": number, "made_by": entries[key]["action"], "ports": ports,
            "ssid": result.get("ssid"), "radio": result.get("radio"), "file": path(result.get("artifact")),
            "step": key})

    ran_in = {}
    for key, number in round_numbers.items():
        for suite_key in entries[key]["result"].get("profile_endpoints", {}):
            ran_in.setdefault(suite_key, []).append(number)

    for key, number in suite_numbers.items():
        result = entries[key]["result"]
        client_sets = []
        for set_key in result.get("client_sets", {}):
            if set_key in set_numbers:
                client_sets.append(set_numbers[set_key])
        info["suites"].append({
            "number": number, "test": result["test"], "client_sets": client_sets, "ports": result["ports"],
            "endpoints": list(result.get("endpoint_ports", {})), "cross_connects": result.get("cross_connects", []),
            "upstream": result.get("upstream"), "rounds": ran_in.get(key, []), "file": path(result.get("artifact")),
            "step": key})

    for key, number in round_numbers.items():
        entry = entries[key]
        result = entry["result"]
        suites = []
        for suite_key in result.get("profile_endpoints", {}):
            if suite_key in suite_numbers:
                suites.append({"number": suite_numbers[suite_key], "test": entries[suite_key]["result"]["test"]})
        total = result["passed"] + result["failed"]
        info["rounds"].append({
            "number": number, "suites": suites, "ports": result["ports"], "endpoints": len(result["endpoints"]),
            "port_reset_clients": total - len(result["endpoints"]), "passed": result["passed"],
            "failed": result["failed"], "verdicts": verdict_text(result),
            "success_pct": round(100.0 * result["passed"] / total, 1) if total else None,
            "duration": result.get("duration"), "started_at": entry.get("started_at"),
            "finished_at": entry.get("finished_at"), "csv": path(result.get("csv")),
            "summary": path(result.get("summary")), "port_reset_csv": path(result.get("port_reset_csv")),
            "step": key})

    for key, number in report_numbers.items():
        result = entries[key]["result"]
        rounds = []
        for round_key in result.get("runs", []):
            if round_key in round_numbers:
                rounds.append(round_numbers[round_key])
        info["reports"].append({"number": number, "rounds": rounds, "report": path(result.get("report")),
                                "summary": path(result.get("summary")), "step": key})
    return info


def print_workflow_info(state, output, as_json=False):
    info = workflow_info(state, output)
    if as_json:
        print(json.dumps(info, indent=2))
        return
    print(f"Run ID {info['run_id']} on {info['manager']}:{info['manager_port']}")
    print(f"Folder {info['folder']}")
    print("\nClient sets")
    if not info["client_sets"]:
        print("  none yet")
    for item in info["client_sets"]:
        where = f"SSID {item['ssid']}" if item["ssid"] else f"radio {item['radio']}" if item["radio"] else "existing"
        print(f"  #{item['number']}  {item['made_by']:<9} {len(item['ports'])} clients  {where}")
        for port in item["ports"]:
            print(f"        {port['number']:>3}  {port['port']:<16} {port['name']}")
    print("\nSuites")
    if not info["suites"]:
        print("  none yet")
    for item in info["suites"]:
        sets = ", ".join(f"#{number}" for number in item["client_sets"]) or "device list"
        rounds = ", ".join(f"#{number}" for number in item["rounds"]) or "none"
        print(f"  #{item['number']}  {item['test']:<8} client sets {sets:<10} {len(item['ports'])} clients  "
              f"{len(item['endpoints'])} endpoints  upstream {item['upstream']}  rounds {rounds}")
    print("\nRounds")
    if not info["rounds"]:
        print("  none yet")
    for item in info["rounds"]:
        suites = ", ".join(f"#{suite['number']} {suite['test']}" for suite in item["suites"])
        print(f"  #{item['number']}  suites {suites:<20} {len(item['ports'])} clients  "
              f"{item['verdicts']}  {item['success_pct']}%  {item['duration']}")
        print(f"        {item['csv']}")
    print("\nReports")
    if not info["reports"]:
        print("  none yet")
    for item in info["reports"]:
        rounds = ", ".join(f"#{number}" for number in item["rounds"]) or "all"
        print(f"  #{item['number']}  rounds {rounds}  {item['report']}")
    for label in info["incomplete"]:
        print(f"\nIncomplete: {label}. Repeat its command with --retry after checking its artifacts.")


def print_workflow_status(state):
    entries = state["steps"]
    print(f"Run ID {state['run_id']}")
    for key, entry in entries.items():
        result = entry.get("result", {})
        if entry["action"] == "run" and "passed" in result:
            detail = f"{len(result['ports'])} clients, {verdict_text(result)}"
        elif "ports" in result:
            detail = f"{len(result['ports'])} clients"
        elif entry["action"] in PORT_ACTIONS:
            detail = ", ".join(result.get("created") or result.get("deleted") or result.get("radios") or
                               [result.get("artifact") or result.get("pcap", "")])
        else:
            detail = ""
        print(f"{workflow_label(entries, key):<22} {entry['action']:<9} {entry['status']:<11} {detail}")


def print_workflow_suites(state):
    entries = state["steps"]
    numbers = workflow_suite_numbers(entries)
    round_numbers = workflow_round_numbers(entries)
    print(f"Run ID {state['run_id']}")
    if not numbers:
        print("No traffic suites have been created.")
        return
    rounds = {key: [] for key in numbers}
    for key, number in round_numbers.items():
        for suite_key in entries[key]["result"]["profile_endpoints"]:
            rounds.setdefault(suite_key, []).append(f"#{number}")
    print(f"{'No.':>3}  {'Suite':<10} {'Clients':>7}  {'Endpoints':>9}  Rounds")
    for key, number in numbers.items():
        suite = entries[key]["result"]
        completed = ", ".join(rounds[key]) or "None"
        print(f"{number:>3}  {suite['test']:<10} {len(suite['ports']):>7}  {len(suite['endpoint_ports']):>9}  {completed}")


def print_workflow_clients(state):
    entries = state["steps"]
    print(f"Run ID {state['run_id']}")
    numbers = workflow_client_numbers(entries)
    if not numbers:
        print("No client sets have been saved.")
        return
    print(f"{'Set No.':>7}  {'Client No.':>10}  {'Port':<16} Name")
    for key, number in numbers.items():
        result = entries[key]["result"]
        names = result.get("client_names", {})
        for index, port in enumerate(result["ports"], 1):
            print(f"{number:>7}  {index:>10}  {port:<16} {names.get(port) or port}")


def run_pending(scenario, launch, state_path):
    state = scenario.state
    if launch.through and state["steps"].get(launch.through, {}).get("status") == "done":
        print(f"{launch.through} is already complete.")
        return int(bool(state["steps"][launch.through]["result"].get("failed")))
    pending = [step for step in scenario.steps if state["steps"].get(step["id"], {}).get("status") != "done"]
    if not pending:
        print("Scenario complete.")
    elif launch.step and pending[0]["id"] != launch.step:
        raise ValueError(f"Next step is {pending[0]['id']!r}. Use --next or --step {pending[0]['id']}")
    if launch.ack and (not launch.step or not pending or pending[0]["action"] != "pause"):
        raise ValueError("--ack requires --step for the next manual pause")
    scenario.tb.lf_create_station.set_workers(launch.workers)
    for step in pending:
        key, action = step["id"], step["action"]
        previous = state["steps"].get(key)
        if previous and not launch.retry:
            raise ValueError(f"{key} was interrupted or failed. Check its output before using --retry")
        if action == "report" and step.get("manual") and launch.step != key:
            print(f"Report pending. When ready, use --step {key}.")
            break
        if action == "pause" and not acknowledge_pause(step, launch):
            return 0
        code = execute_step(scenario, step, state_path)
        if launch.step or launch.next:
            return code
        if launch.through == key:
            break
    return int(any(item.get("result", {}).get("failed") for item in state["steps"].values()))


def run_scenario(toolbox, launch):
    try:
        plan, parsed = load_plan(toolbox, launch.plan)
        target = launch.step or launch.through
        if target and not any(step["id"] == target for step in plan["steps"]):
            raise ValueError(f"Unknown step {target!r}")
        launch.output = launch.output.resolve()
        state_path = launch.output / "scenario_state.json"
        if launch.status:
            state = load_state(state_path, plan, launch)
            print_status(state, plan["steps"])
            return 0
        with output_lock(launch.output):
            state = load_state(state_path, plan, launch)
            write_json(state_path, state)
            print(f"Run ID {state['run_id']}", flush=True)
            scenario = Scenario(toolbox, launch, plan, parsed, state)
            scenario.write_runs()
            return run_pending(scenario, launch, state_path)
    except KeyboardInterrupt:
        print("\nScenario interrupted. Check --status to see where it stopped.", file=sys.stderr)
        return 130
    except EOFError:
        print("Input closed. Reopen the scenario in a terminal to continue.", file=sys.stderr)
        return 1
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Scenario: {error}", file=sys.stderr)
        return 1


def workflow_id(args, entries):
    """The key of the next step: the incomplete step on --retry, else "<kind>-<next number>" (set-2, suite-3 ...)."""
    incomplete = next((key for key, entry in entries.items() if entry["status"] != "done"), None)
    if incomplete:
        if not args.retry:
            raise ValueError(f"{workflow_label(entries, incomplete)} is incomplete. Check its artifacts, "
                             "then repeat its command with --retry")
        if entries[incomplete]["action"] != args.action:
            raise ValueError(f"Retry the {entries[incomplete]['action']} command of {workflow_label(entries, incomplete)}")
        return incomplete
    if args.retry:
        raise ValueError("There is no incomplete step to retry")
    kind = WORKFLOW_KINDS[args.action]
    number = len(workflow_numbers(entries, workflow_kind_actions(kind))) + 1
    key = f"{kind}-{number}"
    while key in entries:  # only in runs saved before steps were numbered
        number += 1
        key = f"{kind}-{number}"
    return key


def workflow_label(entries, key):
    """How the user sees a step: "client set #2", "suite #1 (tcp)", "round #3", "report #1"."""
    entry = entries[key]
    kind = WORKFLOW_KINDS.get(entry["action"])
    if kind is None:
        return key
    numbers = workflow_numbers(entries, workflow_kind_actions(kind))
    number = numbers.get(key, len(numbers) + 1)  # an incomplete step gets the next number
    names = {"set": "client set", "suite": "suite", "round": "round", "report": "report", "setup": "setup",
             "capture": "capture"}
    label = f"{names[kind]} #{number}"
    if kind == "setup":
        label += f" ({entry['action']})"
    if kind == "suite":
        label += f" ({entry.get('test') or entry.get('result', {}).get('test', '')})"
    return label


def workflow_number_refs(refs, numbers, what):
    """Saved steps by number ("2") or by key; each must be one of `numbers` ({key: number})."""
    by_number = {str(number): key for key, number in numbers.items()}
    selected = []
    for ref in refs:
        key = by_number.get(str(ref), ref)
        if key not in numbers:
            choices = ", ".join(str(number) for number in numbers.values()) or "none yet"
            raise ValueError(f"Unknown {what} {ref!r}. Saved {what} numbers: {choices}")
        selected.append(key)
    return selected


def workflow_selection(toolbox, value):
    if value in ("all", "ask"):
        return value
    return [int(item) if re.fullmatch(r"[0-9]{1,9}", item) else item for item in toolbox.split_commas(value)]


def workflow_suite_refs(refs, entries):
    """Saved suites by number, testcase name (when one suite has it) or key."""
    suite_numbers = workflow_suite_numbers(entries)
    by_number = {str(number): key for key, number in suite_numbers.items()}
    selected = []
    for ref in refs:
        key = by_number.get(str(ref), ref)
        if key not in suite_numbers:
            matching = [suite_id for suite_id in suite_numbers if entries[suite_id]["result"]["test"] == str(ref).lower()]
            if len(matching) > 1:
                choices = ", ".join(f"#{suite_numbers[suite_id]}" for suite_id in matching)
                raise ValueError(f"Several saved suites run {ref!r}: {choices}. Choose one by its suite number")
            if matching:
                key = matching[0]
        selected.append(key)
    return selected


def workflow_step(toolbox, args, entries):
    action = args.action
    if action == "create":
        validate_traffic(toolbox, args.proto)
    key = workflow_id(args, entries)
    step = {"id": key, "action": action}
    actions = {key: entry["action"] for key, entry in entries.items() if entry["status"] == "done"}
    if action == "stations":
        if args.password_env:
            step["password_env"] = args.password_env
        if args.station_pre_cleanup:
            step["pre_cleanup"] = True
    elif action in ("clients", "connect"):
        if args.group_file and not args.group:
            raise ValueError("--group_file requires --group")
        if args.group:
            step["group"] = args.group
            if args.group_file:
                step["group_file"] = args.group_file
        elif args.names is not None:
            step["names"] = named_refs(toolbox.split_commas(args.names))
        elif args.device_list is None:
            raise ValueError("Choose --device_list, --names, or --group to save an existing client set")
        else:
            step["select"] = args.device_list
        if action == "connect":
            if not args.ssid or args.timeout <= 0:
                raise ValueError("Connect requires a non-empty --ssid and a positive --timeout")
            step["configure"] = {"ssid": args.ssid}
            if args.password_env:
                step["configure"]["password_env"] = args.password_env
            if args.pre_cleanup:
                step["configure"]["pre_cleanup"] = True
    elif action == "create":
        previous_test = entries.get(key, {}).get("test", args.proto)
        if previous_test != args.proto:
            raise ValueError(f"Retry {workflow_label(entries, key)} with its original testcase {previous_test!r}")
        step["test"] = args.proto
        if args.device_list is not None:
            step["device_list"] = args.device_list
        else:
            saved = workflow_client_numbers(entries)
            if not saved:
                raise ValueError("Save a client set first (stations, connect or clients) or use --device_list")
            if args.clients is None:
                step["clients"] = list(saved)
            else:
                step["clients"] = workflow_number_refs(toolbox.split_commas(args.clients), saved, "client set")
    elif action == "run":
        selection = next((value for value in (args.saved_suites, args.suites) if value is not None), "all")
        if selection == "all":
            step["cx"] = "all"
        else:
            step["cx"] = workflow_suite_refs(toolbox.split_commas(selection), entries)
        refs = run_profiles(step, actions)
        if not refs or any(actions.get(ref) != "create" for ref in refs):
            raise ValueError("Select saved traffic suites. Use workflow suites to see their suite numbers")
        if args.delay is not None:
            step["delay"] = args.delay
        if args.start_at is not None:
            step["start_at"] = args.start_at
        if args.reset_clients is not None:
            step["port_reset"] = {"select": workflow_selection(toolbox, args.reset_clients),
                                  "count": args.reset_count, "interval": args.reset_interval,
                                  "timeout": args.reset_timeout}
        validate_schedule(step)
        validate_run(toolbox, args, step)
    elif action == "report":
        rounds = workflow_round_numbers(entries)
        if not rounds:
            raise ValueError("The report needs a completed round. Use workflow status to see the rounds")
        if args.rounds is None:
            step["runs"] = list(rounds)
        else:
            step["runs"] = workflow_number_refs(toolbox.split_commas(args.rounds), rounds, "round")
    if action in ("create", "run") and args.select is not None:
        step["select"] = workflow_selection(toolbox, args.select)
    return step


def discard_incomplete(state, state_path):
    """Drop the incomplete step from the checkpoint; its number is free again and its folder stays as evidence."""
    entries = state["steps"]
    incomplete = [key for key, entry in entries.items() if entry["status"] != "done"]
    if not incomplete:
        raise ValueError("There is no incomplete step to discard")
    key = incomplete[0]
    label = workflow_label(entries, key)
    del entries[key]
    write_json(state_path, state)
    print(f"Discarded incomplete {label}. Its files stay under {state_path.parent / 'steps' / key}")
    return 0


def workflow_checkpoint(path, launch):
    state = read_json(path) if path.exists() else None
    if state is not None and not state.get("workflow"):
        raise ValueError("The output folder belongs to a JSON scenario")
    saved = state or {}
    manager, port = launch.workflow_manager, launch.workflow_port
    if manager is None:
        manager = launch.mgr if launch.mgr != "localhost" else saved.get("manager", launch.mgr)
    if port is None:
        port = launch.mgr_port if launch.mgr_port != 8080 else saved.get("manager_port", launch.mgr_port)
    state = checkpoint(path, state, manager, port, launch)
    state["workflow"] = True
    return state


def workflow_commands(toolbox, launch):
    if launch.action != "suite":
        return [copy(launch)]
    names = named_refs(toolbox.split_commas(launch.tests.lower()))
    for name in names:
        validate_traffic(toolbox, name)
    if len(names) > 1 and launch.retry:
        raise ValueError("Supply one suite name when using --retry")
    commands = []
    for name in names:
        args = copy(launch)
        args.action = "create"
        args.proto = name
        commands.append(args)
    return commands


def run_workflow(toolbox, launch):
    try:
        if not STEP_ID.fullmatch(launch.run_id):
            raise ValueError("--run-id must start with a letter or digit and use only letters, digits, hyphens, or underscores")
        launch.output = (Path(toolbox.RESULTS_DIR) / "workflows" / launch.run_id).resolve()
        state_path = launch.output / "scenario_state.json"
        if launch.action == "clients" and launch.available:
            if any(value is not None for value in (launch.names, launch.group, launch.group_file)) or launch.retry:
                raise ValueError("Use --device_list as the filter for --available")
            state = workflow_checkpoint(state_path, launch)
            lf = Scenario(toolbox, launch, {"steps": []}, {}, state).manager()
            devices = toolbox.select_clients(toolbox.list_clients(lf), launch.device_list or "all")
            print(f"Available clients on {state['manager']}:{state['manager_port']}")
            toolbox.lf_create_station.print_clients(devices)
            return 0
        list_clients = launch.action == "clients" and all(
            getattr(launch, option) is None for option in ("device_list", "names", "group", "group_file")
        ) and not launch.retry
        if launch.action in ("status", "suites", "info") or list_clients:
            if not state_path.exists():
                raise ValueError(f"No workflow has been saved for run ID {launch.run_id!r}")
            state = workflow_checkpoint(state_path, launch)
            if launch.action == "suites":
                print_workflow_suites(state)
            elif launch.action == "info":
                print_workflow_info(state, launch.output, as_json=launch.json)
            elif list_clients:
                print_workflow_clients(state)
            else:
                print_workflow_status(state)
            return 0
        with output_lock(launch.output):
            state = workflow_checkpoint(state_path, launch)
            if launch.action == "discard":
                return discard_incomplete(state, state_path)
            commands = workflow_commands(toolbox, launch)
            entries = state["steps"]
            # Validate the first stage before creating the checkpoint.
            step = workflow_step(toolbox, commands[0], entries)
            write_json(state_path, state)
            print(f"Run ID {state['run_id']}", flush=True)
            toolbox.lf_create_station.set_workers(launch.workers)
            scenario = Scenario(toolbox, launch, {"steps": []}, {}, state)
            scenario.write_runs()
            for index, args in enumerate(commands):
                if index:
                    step = workflow_step(toolbox, args, entries)
                scenario.parsed[step["id"]] = args
                code = execute_step(scenario, step, state_path)
                if code:
                    return code
            return 0
    except KeyboardInterrupt:
        print("\nWorkflow interrupted. Use workflow status to see where it stopped.", file=sys.stderr)
        return 130
    except EOFError:
        print("Input closed. Reopen the workflow in a terminal to continue.", file=sys.stderr)
        return 1
    except (ValueError, OSError, RuntimeError) as error:
        print(f"Workflow: {error}", file=sys.stderr)
        return 1
