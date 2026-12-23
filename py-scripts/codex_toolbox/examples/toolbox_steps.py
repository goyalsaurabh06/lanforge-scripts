#!/usr/bin/env python3
"""
One LANforge step per call, with the names each step creates kept in plain text files: create stations, make your
own changes to the AP or the environment, create CXs, start them, sample them to CSV, stop them, clean up.

STEPS:
    create_stations  new virtual stations on --radio and --ssid; --out_file saves their names
    create_cx        traffic of --traffic_type from --upstream to --stations; --out_file saves the CX names
    start_cx         start --cx
    monitor          sample --cx (and --stations) for --duration into --csv_dir/<tag>.csv, then its report
    stop_cx          stop --cx
    del_cx           stop and delete --cx
    del_stations     delete --stations (virtual stations only) and the traffic on them

NAME LISTS:
    --stations and --cx take names separated by commas, or @FILE (one name per line, # starts a comment),
    or both: --stations @stations.txt,1.1.sta0009. Every step acts only on the names given.

EXAMPLE:
    TB="python3 examples/toolbox_steps.py --mgr 192.168.50.103"

    # Step 1: create a station and save its name
    $TB create_stations --radio 1.1.wiphy3 --num_stations 1 --ssid ax1800_2g \\
        --passwd '<wifi-password>' --security wpa2 --replace --out_file stations.txt

    # Step 2: your own changes to the AP / environment go here

    # Step 3: create UDP CXs from the upstream port to the stations
    $TB create_cx --upstream 1.1.eth2 --stations @stations.txt \\
        --traffic_type lf_udp --rate_down 10M --rate_up 1M --out_file cxs.txt

    # Step 4: run traffic and collect 20 seconds of stats to CSV
    $TB start_cx --cx @cxs.txt
    $TB monitor --cx @cxs.txt --stations @stations.txt --duration 20 --csv_dir ./out --tag run1
    $TB stop_cx --cx @cxs.txt

    # Optional cleanup
    $TB del_cx --cx @cxs.txt
    $TB del_stations --stations @stations.txt

    create_cx passes any other option to the toolbox's create command, such as --multicon 4, --tos VO,VI or
    --url_rate 60 (see: python3 lf_l3_l4_toolbox.py create -h).
"""
import argparse
import logging
import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), ".."))  # the codex_toolbox folder

import lf_create_station  # noqa: E402
import lf_l3_l4_toolbox as tb  # noqa: E402

# --traffic_type: the LANforge names (lf_udp, lf_tcp ...) or the toolbox test names
TRAFFIC = {"lf_udp": "udp", "lf_tcp": "tcp", "lf_udp6": "udp6", "lf_tcp6": "tcp6"}
logger = logging.getLogger("toolbox_steps")


def names(text):
    """'a,b', '@file' (one name per line, # comments) or a mix -> [names], in order, without repeats."""
    found = []
    for item in (text or "").split(","):
        item = item.strip()
        if item.startswith("@"):
            with open(item[1:]) as listed:
                found += [line.split("#", 1)[0].strip() for line in listed]
        else:
            found.append(item)
    found = list(dict.fromkeys(name for name in found if name))
    if not found:
        raise SystemExit("No names in %r" % text)
    return found


def save(path, items):
    """Write one name per line (nothing when path is None); print the names either way."""
    print("\n".join(items))
    if path:
        with open(path, "w") as out:
            out.write("".join(item + "\n" for item in items))
        logger.info("Saved %d name(s) to %s", len(items), path)


def seconds(text):
    """--duration 20 -> 20s; 30s / 5m pass as they are."""
    return text + "s" if str(text).replace(".", "", 1).isdigit() else text


def toolbox_args(args, command, *options):
    """The toolbox's parsed command line for one command (its defaults filled in)."""
    return tb.parse_args(["--mgr", args.mgr, "--mgr_port", str(args.mgr_port), command, *options])


def virtual_only(lf, ports):
    """Refuse anything that is not a virtual station: del_stations must never remove a real client's port."""
    kind = {c["port"]: c["kind"] for c in tb.list_clients(lf) if c.get("port")}
    other = [port for port in ports if kind.get(port, "virtual") != "virtual"]
    if other:
        raise SystemExit("Not virtual stations, left alone: %s" % ", ".join(other))


def remove_stations(lf, ports):
    """Traffic on the stations, then the stations, by exact name."""
    virtual_only(lf, ports)
    cxs, endpoints = lf_create_station.delete_traffic(lf, ports)
    if not lf_create_station.delete_stations(lf, ports):
        raise SystemExit("Could not confirm removal of: %s" % ", ".join(ports))
    logger.info("Deleted %d station(s), %d CX(s), %d endpoint(s)", len(ports), len(cxs), len(endpoints))


def create_stations(lf, args, extra):
    if args.replace and args.out_file and os.path.exists(args.out_file):
        remove_stations(lf, names("@" + args.out_file))  # the stations this file saved last time
    options = ["--num", str(args.num_stations), "--ssid", args.ssid, "--security", args.security, "--yes"]
    for flag, value in (("--radio", args.radio), ("--passwd", args.passwd)):
        if value:
            options += [flag, value]
    created = tb.create_station(lf, toolbox_args(args, "stations", *options, *extra))
    if not created:
        raise SystemExit("No stations were created")
    save(args.out_file, created)


def create_cx(lf, args, extra):
    stations = names(args.stations)
    options = ["--device_list", ",".join(stations), "--proto", TRAFFIC.get(args.traffic_type, args.traffic_type)]
    for flag, value in (("--upstream", args.upstream), ("--download", args.rate_down), ("--upload", args.rate_up)):
        if value:
            options += [flag, value]
    parsed = toolbox_args(args, "create", *options, *extra)
    ports, os_of = tb.target_ports(tb.list_clients(lf), parsed.device_list)
    save(args.out_file, tb.create_traffic(lf, parsed, parsed.proto, ports, os_of))


def monitor(lf, args, extra):
    cxs = names(args.cx)
    os.makedirs(args.csv_dir, exist_ok=True)
    csv_file = os.path.join(args.csv_dir, (args.tag or "monitor") + ".csv")
    options = ["--duration", seconds(args.duration), "--interval", str(args.interval), "--csv", csv_file]
    parsed = toolbox_args(args, "monitor", *options, *extra)
    watch = names(args.stations) if args.stations else None
    logger.info("Sampling %d CX(s) every %g s for %s into %s", len(cxs), args.interval, parsed.duration, csv_file)
    tb.monitor(lf, parsed, cxs, csv_file, duration=parsed.duration, watch=watch)
    print(csv_file)
    if not args.no_report:
        for path in tb.rp.reports(args.csv_dir):
            print(path)


def control(method):
    def step(lf, args, extra):
        cxs = names(args.cx)
        if method == "delete":
            tb.stop_traffic(lf, cxs)
            tb.delete_traffic(lf, cxs)
        else:
            getattr(tb, method + "_traffic")(lf, cxs)
        logger.info("%s: %d CX(s)", method, len(cxs))
    return step


STEPS = {"create_stations": create_stations, "create_cx": create_cx, "start_cx": control("start"),
         "monitor": monitor, "stop_cx": control("stop"), "del_cx": control("delete"),
         "del_stations": lambda lf, args, extra: remove_stations(lf, names(args.stations))}


def build_parser():
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("--mgr", default="localhost", help="LANforge manager (default localhost)")
    p.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port (default 8080)")
    p.add_argument("--log_level", default="info", help="debug | info | warning (default info)")
    steps = p.add_subparsers(dest="step", required=True, metavar="STEP")

    s = steps.add_parser("create_stations", help="new virtual stations; --out_file saves their names")
    s.add_argument("--radio", help="radio(s), e.g. 1.1.wiphy3 (default: the radio plan picks)")
    s.add_argument("--num_stations", type=int, default=1, help="how many (default 1)")
    s.add_argument("--ssid", required=True)
    s.add_argument("--passwd", help="Wi-Fi password (not for open)")
    s.add_argument("--security", default="wpa2", help="open | wpa2 | wpa3 ... (default wpa2)")
    s.add_argument("--replace", action="store_true",
                   help="first delete the stations --out_file lists from the last time (by exact name)")
    s.add_argument("--out_file", help="save the station names here, one per line")

    s = steps.add_parser("create_cx", help="traffic to --stations; --out_file saves the CX names")
    s.add_argument("--stations", required=True, help="names, or @FILE")
    s.add_argument("--upstream", help="wired port on the AP side, e.g. 1.1.eth2")
    s.add_argument("--traffic_type", default="lf_udp",
                   help="lf_udp | lf_tcp | lf_udp6 | lf_tcp6, or a toolbox test: qos mcast http ftp ping ... "
                        "(default lf_udp)")
    s.add_argument("--rate_down", help="upstream-to-station rate, e.g. 10M (default 1M)")
    s.add_argument("--rate_up", help="station-to-upstream rate, e.g. 1M; 0 = off (default 1M)")
    s.add_argument("--out_file", help="save the CX names here, one per line")

    for name, text in (("start_cx", "start --cx"), ("stop_cx", "stop --cx"), ("del_cx", "stop and delete --cx")):
        steps.add_parser(name, help=text).add_argument("--cx", required=True, help="names, or @FILE")

    s = steps.add_parser("monitor", help="sample --cx into --csv_dir/<tag>.csv for --duration")
    s.add_argument("--cx", required=True, help="names, or @FILE")
    s.add_argument("--stations", help="stations to sample too (Port Manager / Wi-Fi stats): names, or @FILE")
    s.add_argument("--duration", default="30", help="seconds, or 30s / 5m (default 30)")
    s.add_argument("--interval", type=float, default=2, help="seconds between samples (default 2)")
    s.add_argument("--csv_dir", default=".", help="folder for the CSV and the report (default .)")
    s.add_argument("--tag", help="CSV name: <tag>.csv (default monitor)")
    s.add_argument("--no_report", action="store_true", help="CSV only, no HTML report")

    steps.add_parser("del_stations", help="delete --stations (virtual only) and their traffic").add_argument(
        "--stations", required=True, help="names, or @FILE")
    return p


def main(argv=None):
    args, extra = build_parser().parse_known_args(argv)
    if extra and args.step not in ("create_stations", "create_cx", "monitor"):
        raise SystemExit("Unknown option(s) for %s: %s" % (args.step, " ".join(extra)))
    logging.basicConfig(level=args.log_level.upper(), format="%(levelname)s %(message)s")
    lf = tb.Realm(args.mgr, args.mgr_port)
    STEPS[args.step](lf, args, extra)


if __name__ == "__main__":
    main()
