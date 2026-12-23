"""Collect and review inputs for the Toolbox's normal suite command."""

from argparse import ArgumentTypeError
from contextlib import redirect_stderr
from getpass import getpass
from io import StringIO
import json
import os
import re
import shlex
from urllib.error import HTTPError
from urllib.request import Request, urlopen


def ask(label, example, default=None, convert=None):
    """Prompt until the input is accepted. None means a value is required."""
    hint = f"; Enter = {default or 'none'}" if default is not None else ""
    while True:
        value = input(f"{label} (e.g. {example}{hint}): ").strip()
        if not value:
            if default is None:
                print("Enter a value to continue.")
                continue
            value = str(default)
        try:
            return convert(value) if convert else value
        except (ValueError, ArgumentTypeError) as error:
            print(f"{error}. Try again.")


def menu(title, choices, default=None):
    print(f"\n{title}")
    for number, label in enumerate(choices, 1):
        print(f"  {number}. {label}")

    def pick(value):
        if value not in tuple(str(number) for number in range(1, len(choices) + 1)):
            raise ValueError(f"Choose a number from 1 to {len(choices)}")
        return int(value)

    return ask("Select a number", "1", default, pick)


def select_tests(tests):
    print("\nAvailable test suites")
    for number, test in enumerate(tests, 1):
        print(f"  {number:2}. {test}")

    def parse(value):
        selected = []
        for item in value.lower().split(","):
            item = item.strip()
            if item.isascii() and item.isdecimal() and len(item) <= len(str(len(tests))):
                number = int(item)
                if 1 <= number <= len(tests):
                    item = tests[number - 1]
            if item not in tests:
                raise ValueError(f"Unknown selection {item!r}. Use a listed number or suite name")
            if item not in selected:
                selected.append(item)
        return selected

    return ask("Test suites (comma-separated)", "1,3", convert=parse)


class ManagerInventory:
    """Read LANforge inventory without waiting for the suite's full connection setup."""

    def __init__(self, manager, port):
        host = f"[{manager}]" if ":" in manager and not manager.startswith("[") else manager
        self.base_url = f"http://{host}:{port}"

    def json_get(self, path):
        request = Request(self.base_url + path, headers={"Accept": "application/json"})
        try:
            with urlopen(request, timeout=5) as response:
                data = json.load(response)
        except HTTPError as error:
            if path == "/adb/all" and error.code == 404:
                return {}
            raise
        if not isinstance(data, dict):
            raise ValueError(f"Expected a LANforge JSON object from {path}")
        return data


def pick_discovered_clients(stations, manager, manager_port, kind, configure):
    try:
        clients = stations.list_clients(ManagerInventory(manager, manager_port))
    except (OSError, ValueError) as error:
        print(f"Could not list clients on {manager}:{manager_port}: {error}")
        print("Choose another client option or go back to check the manager address.")
        return None

    eligible = []
    for client in clients:
        if client["kind"] != kind or client["os"] == "iOS":
            continue
        if configure:
            usable = client.get("serial") if client["os"] == "Android" else (
                client["os"] in ("Linux", "macOS", "Windows") and client.get("port"))
        else:
            usable = client.get("port") and client.get("ip")
        if usable:
            eligible.append(client)
    eligible.sort(key=lambda client: (client["os"], client.get("name") or "", client.get("port") or ""))
    if not eligible:
        label = "configurable real devices" if configure else f"connected {kind} clients"
        print(f"No {label} found on {manager}. Choose another client option.")
        return None

    print(f"\nAvailable {'real devices' if kind == 'real' else 'virtual stations'} on {manager}")
    row = "{:>3}  {:<22} {:<9} {:<18} {:<18} {}"
    print(row.format("#", "Name", "OS", "Port", "IP address", "SSID"))
    for number, client in enumerate(eligible, 1):
        print(row.format(number, client.get("name") or "-", client["os"], client.get("port") or "-",
                         client.get("ip") or "-", client.get("ssid") or "-"))

    def pick(value):
        if value.lower() == "back":
            return None
        if value.lower() != "all" and not re.fullmatch(r"[0-9, -]+", value):
            raise ValueError("Enter listed numbers, a range, all, or back")
        return ",".join(stations.pick_members(eligible, value))

    return ask("Client numbers", "1 or 1,3-5; all selects every listed client; back returns to the menu", convert=pick)


def wifi_options(stations, defaults):
    ssid = ask("Test SSID", "Testing_wpa2")

    def security_mode(value):
        value = value.lower()
        if value not in stations.SECURITIES:
            raise ValueError("Choose a supported Wi-Fi security mode, such as open, wpa2, or wpa2_enterprise")
        return value

    security = ask("Wi-Fi security mode", "wpa2 or wpa2_enterprise", defaults.security, security_mode)
    options = {"ssid": ssid, "security": security}
    if security != "open" and not security.startswith("owe"):
        options["passwd"] = getpass("Wi-Fi or EAP password (Enter leaves it unset): ")
    if stations.is_enterprise(security):
        options["eap_method"] = ask("EAP method", "PEAP or TLS")
        options["eap_identity"] = ask("EAP identity", "test-user")
    return options


def select_radio(stations, manager, manager_port, *, required_slots=1):
    try:
        radios = stations.list_radios(ManagerInventory(manager, manager_port))
    except (OSError, ValueError) as error:
        print(f"Could not list radios on {manager}:{manager_port}: {error}")
        print("Enter a radio ID manually or go back. The suite checks capacity when it starts.")
        radios = None

    numbered = {}
    if radios is not None:
        if sum(radio["free"] for radio in radios) < required_slots:
            print(f"{manager} does not have {required_slots} free station slot(s).")
            return None
        print(f"\nLANforge radios on {manager}")
        row = "{:>3}  {:<18} {:>5} {:>5} {:>5}  {}"
        print(row.format("#", "Radio ID", "Max", "Used", "Free", "Driver / hardware (reference)"))
        for number, radio in enumerate(radios, 1):
            numbered[str(number)] = radio["radio"]
            print(row.format(number, radio["radio"], radio["max"], radio["used"], radio["free"],
                             radio.get("driver") or "-"))

    def pick_radio(value):
        if value.lower() == "back":
            return None
        spec = numbered.get(value, value.lower() if value.lower() == "auto" else value)
        if radios is None:
            if spec != "auto" and not re.fullmatch(r"\d+\.\d+(?:\.wiphy\d+)?(?:\s*,\s*\d+\.\d+(?:\.wiphy\d+)?)*", spec):
                raise ValueError("Enter a radio ID such as 1.1.wiphy0, a resource such as 1.1, auto, or back")
            return spec, None
        if spec != "auto":
            for item in spec.split(","):
                if not item.strip() or not stations.selected_radios(radios, item.strip()):
                    raise ValueError(f"Unknown radio selection {item.strip()!r}. Use a listed number, radio ID, resource, or auto")
        free = sum(radio["free"] for radio in stations.selected_radios(radios, spec))
        if free < required_slots:
            raise ValueError(f"That selection has {free} free slot(s), but {required_slots} are needed. Pick another radio")
        return spec, free

    example = "1, 1.1.wiphy0, auto, or back" if numbered else "1.1.wiphy0, auto, or back"
    selection = ask("Radio selection", example, "auto", pick_radio)
    if selection is None:
        return None
    radio, free = selection
    if free is not None:
        print(f"{radio} has {free} free station slot(s) at the moment.")
    return selection


def select_station_options(stations, manager, manager_port, max_scale):
    selection = select_radio(stations, manager, manager_port, required_slots=0 if max_scale else 1)
    if selection is None:
        return None
    radio, free = selection
    if max_scale:
        return {"radio": radio, "num": "max"}

    def specific_count(value):
        if value.lower() == "back":
            return None
        count = stations.station_count(value)
        if count == "max":
            raise ValueError("Enter a positive station count. Choose client option 5 for maximum scale")
        if free is not None and count > free:
            raise ValueError(f"Only {free} free station slot(s) on {radio}")
        return count

    example = "2 or back" if free is None else "1 or back"
    if free is not None and free > 1:
        example = f"1–{free} or back"
    count = ask("Number of new stations", example, 1, specific_count)
    if count is None:
        return None
    return {"radio": radio, "num": count}


def select_clients(toolbox, defaults, manager, manager_port):
    stations = toolbox.lf_create_station

    while True:
        choice = menu("How should the suite get its clients?", (
            "List and select available real devices",
            "List and select available virtual stations",
            "Choose a radio and create a specific number of virtual stations",
            "Configure selected real devices on a test SSID",
            "Scale to max clients (keep connected clients and fill free radio slots)",
            "Enter specific client ports, names, or selectors",
            "Use existing clients and add a specific number of virtual stations",
            "Use saved groups and Wi-Fi profiles",
            "Go back",
        ))
        if choice == 9:
            return None
        if choice == 8:
            groups = ask("Group names", "stations,phones")
            profiles = ask("Profile names", "lab5g,lab2g", default="")
            return {"group_name": groups, "profile_name": profiles}

        options = {}
        if choice in (1, 2, 4):
            selector = pick_discovered_clients(stations, manager, manager_port,
                                               "virtual" if choice == 2 else "real", configure=choice == 4)
            if selector is None:
                continue
            options["device_list"] = selector
        elif choice in (6, 7):
            options["device_list"] = ask("Client ports, names, or selectors", "1.1.open0,lin-16 or real")

        if choice in (3, 5, 7):
            creation = select_station_options(stations, manager, manager_port, max_scale=choice == 5)
            if creation is None:
                continue
            options.update(creation)
        if choice == 5:
            options["device_list"] = "all"
        if choice in (3, 4, 5, 7):
            options.update(wifi_options(stations, defaults))
        if choice == 4:
            options["connect"] = True
        return options


def parse_suite(toolbox, launch, manager, tests, options, extra):
    """Use the same argument parser and defaults as a non-interactive suite."""
    command = ["--mgr", manager, "--mgr_port", str(launch.mgr_port), "--workers", str(launch.workers),
               "--log_level", launch.log_level, "suite", ",".join(tests)]
    for key, value in options.items():
        if value is True:
            command.append("--" + key)
        elif value != "":
            command.extend(["--" + key, str(value)])
    if any(flag in ("-h", "--help") for flag in extra):
        raise ValueError("Run python3 lf_l3_l4_toolbox.py suite --help in another terminal for the option reference")
    errors = StringIO()
    try:
        with redirect_stderr(errors):
            return toolbox.parse_args(command + extra)
    except SystemExit as error:
        lines = errors.getvalue().strip().splitlines()
        raise ValueError(lines[-1].partition("error: ")[-1] if lines else "Invalid suite options") from error


def collect_targets(tests, previous):
    options = dict(previous)
    options["upstream"] = ask("Wired upstream port", "1.1.eth2", previous.get("upstream", ""))
    if "ping" in tests or "generic" in tests:
        print("The destination defaults to the upstream port's IP when you leave it blank.")
        options["ping_dest"] = ask("Ping or Generic destination", "192.0.2.1", previous.get("ping_dest", ""))
    if "generic" in tests:
        options["gen_cmd"] = ask("Generic command", "iperf3 -c {dest} -t 0 -B {ip}", previous.get("gen_cmd") or None)
    return options


def change_default(toolbox, options, current):
    choice = menu("Choose a setting to change", (
        "Duration", "Execution mode", "Sampling interval", "Success threshold", "CSV output path",
        "HTML report", "Detailed sample CSVs", "Wi-Fi messages",
    ))
    if choice == 1:
        def duration(value):
            if toolbox.Realm.duration_time_to_seconds(value) <= 0:
                raise ValueError("Duration must be positive")
            return value

        options["duration"] = ask("Run duration", "30s or 5m", current.duration, duration)
    elif choice == 2:
        mode = menu("Execution mode", ("Parallel, run tests together", "Series, run one test at a time"),
                    default=1 if current.execution == "parallel" else 2)
        options["execution"] = ("parallel", "series")[mode - 1]
    elif choice == 3:
        options["interval"] = ask("Sampling interval in seconds", "2", current.interval, int)
    elif choice == 4:
        options["pass_pct"] = ask("Success threshold as a percent", "90", current.pass_pct, float)
    elif choice == 5:
        print("Enter without a filename to use the automatic timestamped result folder.")
        options["csv"] = ask("CSV filename or path", "./results/run-01/samples.csv", "")
    else:
        flag, enabled = {
            6: ("no_report", not current.no_report),
            7: ("no_detailed_csv", current.detailed_csv),
            8: ("no_wifi_msgs", not current.no_wifi_msgs),
        }[choice]
        options[flag] = menu("Enable this output?", ("Yes", "No"), 1 if enabled else 2) == 2 or ""


def validate_run(toolbox, args):
    """Check local input and cross-option requirements before any LANforge operation."""
    args.tests = toolbox.split_commas(args.test)
    toolbox.plan_tests(args)
    if args.group_name:
        if args.num or args.device_list or args.connect:
            raise ValueError("Use either saved groups or direct client and station options")
        toolbox.lf_create_station.group_plan(args)
    elif not (args.num or toolbox.split_commas(args.device_list)):
        raise ValueError("Select existing clients or enter a station count")
    if (args.num or args.connect) and not args.ssid:
        raise ValueError("New stations or --connect require an SSID")
    if args.connect and not toolbox.split_commas(args.device_list):
        raise ValueError("--connect requires existing clients")
    if toolbox.Realm.duration_time_to_seconds(args.duration) <= 0:
        raise ValueError("Use a positive duration such as 30s or 1m")
    if args.interval <= 0 or not 0 <= args.pass_pct <= 100 or args.flush < 0:
        raise ValueError("Use a positive sampling interval, a threshold from 0 to 100, and a non-negative flush interval")
    resolved = {}
    for test in args.tests:
        if test in toolbox.L3Test.TESTS:
            if not args.upstream:
                raise ValueError(f"{test} needs an upstream port, such as 1.1.eth2")
            settings = toolbox.L3Test(None, args).settings(test)
            for rate in ("upload", "download"):
                toolbox.L3Test.span(settings[rate])
            if settings["multiendp"] < 1 or settings["multiconn"] < 1:
                raise ValueError(f"{test} requires at least one endpoint and connection")
            resolved[test] = settings
        if test in toolbox.L4Test.TESTS:
            settings = toolbox.L4Test(None, args).settings(test)
            if not (args.upstream or settings.get("url") or settings.get("site")):
                raise ValueError(f"{test} needs an upstream port or an explicit --url")
            resolved[test] = settings
    if "generic" in args.tests and not args.gen_cmd:
        raise ValueError("Generic needs a command, such as iperf3 -c {dest} -t 0 -B {ip}")
    if ("ping" in args.tests or "{dest}" in (args.gen_cmd or "")) and not (args.ping_dest or args.upstream):
        raise ValueError("Provide a destination IP or an upstream port for ping or Generic")
    return resolved


def show_plan(toolbox, args, extra, resolved):
    print("\nSuite plan (including CLI defaults)")
    print(f"  Manager: {args.mgr} (port {args.mgr_port}, workers {args.workers})")
    print(f"  Tests: {', '.join(args.tests)}")
    print(f"  Existing clients: {args.device_list or 'none'}; new stations: {args.num}; radio: {args.radio}")
    if args.group_name:
        print(f"  Groups: {args.group_name}; profiles: {args.profile_name or 'current Wi-Fi'}")
        for group, tests in args.tests_of.items():
            print(f"    {group}: {', '.join(tests)}")
    if args.num:
        acceptance = "automatic" if args.yes else "prompt before creation"
        print(f"  Station names: {args.prefix} prefix, start {args.start}; radio plan: {acceptance}")
    if args.ssid:
        print(f"  SSID: {args.ssid}; security: {args.security}; reconnect existing clients: {args.connect}")
    print(f"  Upstream: {args.upstream or 'none'}; destination: {args.ping_dest or 'upstream IP when needed'}")
    print(f"  Execution: {args.execution}; duration: {args.duration}; sample interval: {args.interval}s")
    print(f"  Success threshold: {args.pass_pct:g}%; detailed CSV: {args.detailed_csv}; HTML report: {not args.no_report}")
    print(f"  Wi-Fi messages: {not args.no_wifi_msgs}; CSV flush: {args.flush}s")
    csv = args.csv or toolbox.dynamic_csv_name(args)
    if not os.path.dirname(csv):
        csv = f"{toolbox.RESULTS_DIR}/<timestamp>_suite_{args.test.replace(',', '-')}/{csv}"
    print(f"  Output CSV: {csv}")
    if not args.no_report:
        print("  HTML: report.html beside the data CSVs")
    for test, settings in resolved.items():
        if test == "mcast":
            print(f"  {test}: sender rate {args.mcast_rate}, group {args.mcast_group}:{args.mcast_port}")
        elif test in toolbox.L3Test.TESTS:
            print(f"  {test}: download {settings['download']}, upload {settings['upload']}, load {args.load_mode}, "
                  f"{settings['multiconn']} connections per endpoint, {settings['multiendp']} endpoints per marking")
        else:
            print(f"  {test}: {settings['url_rate']} requests per 10 min; direction: {settings['dir']}")
    if "port_reset" in args.tests:
        print(f"  Port reset: {args.reset_count} attempts, {args.reset_interval:g}s apart; disconnects selected clients")
    if args.pre_cleanup:
        print("  Pre-cleanup deletes all manager traffic endpoints and virtual stations outside --device_list.")
    elif args.num:
        print("  Existing stations are preserved during setup.")
    cleanup = "none"
    if args.post_cleanup_all:
        cleanup = "remove endpoints and virtual stations used by the run, and disconnect its real clients"
    elif args.post_cleanup_cx:
        cleanup = "remove the run's endpoints"
    print(f"  Post-run cleanup: {cleanup}")
    if extra:
        flags = [token.partition("=")[0] for token in extra if token.startswith("--")]
        print(f"  Additional flags: {', '.join(flags)}")


def choose_suite(toolbox, launch):
    """Return the confirmed suite arguments, or None when the operator cancels."""
    tests = [test for layer in toolbox.LAYERS.values() for test in layer.TESTS] + [toolbox.PortReset.NAME]
    defaults = toolbox.parse_args(["suite"])
    try:
        selected = select_tests(tests)
        manager = launch.mgr
        clients = None
        while clients is None:
            manager = ask("LANforge manager hostname or IP", "192.0.2.20", manager)
            clients = select_clients(toolbox, defaults, manager, launch.mgr_port)
        targets = collect_targets(selected, {})
        extra = []
        options = {}
        while True:
            try:
                args = parse_suite(toolbox, launch, manager, selected, {**clients, **targets, **options}, extra)
                resolved = validate_run(toolbox, args)
            except (ValueError, OSError, SystemExit) as error:
                print(f"\nCheck the suite inputs: {error}")
                args = None
            if args is not None:
                show_plan(toolbox, args, extra, resolved)
            print("\nEdit the test plan")
            print("  1. Change which tests to run")
            print("  2. Change the LANforge manager IP address or hostname")
            print("  3. Change which clients to use, configure, or create")
            print("  4. Change the wired upstream port or ping/Generic destination")
            print("  5. Enter extra CLI flags for test-specific settings (advanced)")
            print("  6. Change duration, execution mode, sampling, threshold, or output")
            print()
            if args is not None:
                print("  r. Start the test with the settings shown above")
            else:
                print("  Fix the input shown above before starting the test.")
            print("  q. Exit without running the test")
            choice = input("Enter a menu choice: ").strip().lower()
            if choice == "q":
                return None
            if choice == "r" and args is not None:
                return args
            if choice == "1":
                selected = select_tests(tests)
            elif choice == "2":
                new_manager = ask("LANforge manager hostname or IP", "192.0.2.20", manager)
                if new_manager != manager:
                    print("Select clients for the new manager.")
                    new_clients = select_clients(toolbox, defaults, new_manager, launch.mgr_port)
                    if new_clients is not None:
                        manager, clients = new_manager, new_clients
            elif choice == "3":
                new_clients = select_clients(toolbox, defaults, manager, launch.mgr_port)
                if new_clients is not None:
                    clients = new_clients
            elif choice == "4":
                targets = collect_targets(selected, targets)
            elif choice == "5":
                print("Additional flags override guided settings. Enter the full set or press Enter to clear it.")
                print("Common options: --duration 30s --execution series --pass_pct 90 --csv ./results/run/samples.csv")
                examples = []
                for test in selected:
                    if test == "mcast":
                        examples.append("--mcast_rate 5M")
                    elif test in toolbox.L3Test.TESTS:
                        examples.append(f'--l3 "{test} download=5M"')
                    elif test in toolbox.L4Test.TESTS:
                        examples.append(f'--l4 "{test} url_rate=60"')
                    elif test == "ping":
                        examples.append("--ping_interval 0.5")
                    elif test == "port_reset":
                        examples.append("--reset_count 2")
                extra = ask("Additional suite options", " ".join(examples) or "--post_cleanup_cx", "", shlex.split)
            elif choice == "6":
                change_default(toolbox, options, args or defaults)
            else:
                choices = "1–6 to edit, r to start the test, or q to exit" if args is not None else "1–6 to edit or q to exit"
                print(f"Enter {choices}.")
    except (EOFError, KeyboardInterrupt):
        print()
        return None
