#!/usr/bin/env python3
"""
NAME: toolbox_roaming_standalone.py

PURPOSE:
    Roaming under traffic. The toolbox tests (lf_l3_l4_toolbox.py) run WHILE the clients are moved from AP to AP,
    and every second the script notes each client's AP (BSSID), channel, signal, IP and realtime received rate
    (the 'rx rate (last)' fields). A BSSID change is a roam: its roam time (last second on the old AP -> first
    second on the new one) and the traffic gap (no data received) are measured.
    Moving:
      attenuators  each AP behind its attenuator modules (--ap_atten); along --roam_path the next AP is brought near
                   (--min_db) and every other AP pushed far (--max_db), --step_db every --step_time s, then --dwell s
      robot        a robot carrying the clients (real and / or virtual, any mix) drives a cycle through --waypoints
                   (names or x:y[:theta]) back to the first, --cycles times, --dwell s at each
    --execution series: every test gets its own full sweep; parallel: all tests in one sweep. The sweep sets the
    run time (--duration is not used). The attenuators are put back to their starting values at the end.
    Independent of lf_mobility_test.py (that one tests at each position after the clients settled).

    PASS: every toolbox endpoint passes, every client roamed at least --min_roams times (attenuators default: one
    per leg of --roam_path) and no roam took longer than --max_roam_time s.

    Output, one folder per run (<date_time>_roam) in codex_toolbox/l3_l4_toolbox_results/:
      <stem>_<sweep>.csv (+ _summary.csv)   toolbox results of the sweep
      <stem>_track.csv          per second per client: where (attenuation / robot point), AP, channel, signal, IP,
                                received Mbps
      <stem>_roams.csv          one row per roam: from / to AP, signals, roam time, traffic gap
      <stem>_roam_summary.csv   per sweep and client: roams, worst roam time, worst gap, endpoints passed, result

EXAMPLES:
    # two APs, clients roam AP1 -> AP2 -> AP1 under http + udp at the same time
    ./toolbox_roaming_standalone.py --mgr 192.168.1.10 attenuators --ap_atten "AP1=1.1.3253;AP2=1.1.3257" \
        --roam_path AP1,AP2,AP1 --step_db 5 --step_time 1 --dwell 15 \
        --tests http,udp --device_list Test_Wifi --upstream 1.1.eth3 --download 5M

    # one sweep per test (series), stricter roam time
    ./toolbox_roaming_standalone.py --mgr 192.168.1.10 attenuators --ap_atten "AP1=1.1.3253,1.1.3257:0-1;AP2=1.1.3264" \
        --roam_path AP1,AP2 --tests tcp,udp --execution series --max_roam_time 3 --device_list 1.1.sta0000 \
        --upstream 1.1.eth3

    # robot along waypoints, traffic running all the time
    ./toolbox_roaming_standalone.py --mgr 192.168.1.10 robot --robot_ip 192.168.1.50 --waypoints p1,p2,p3 --dwell 10 \
        --tests http,tcp --device_list android --upstream 1.1.eth2

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import importlib
import logging
import math
import os
import re
import sys
import threading
import time

import requests

HERE = os.path.dirname(os.path.abspath(__file__))  # this folder: the toolbox scripts import each other by name
ROOT = os.path.abspath(os.environ.get("LANFORGE_SCRIPTS") or os.path.join(HERE, "..", ".."))  # lanforge-scripts
for _p in (HERE, ROOT):
    if _p not in sys.path:
        sys.path.insert(0 if _p == HERE else len(sys.path), _p)
if not os.path.isdir(os.path.join(ROOT, "py-json")):
    raise SystemExit("lanforge-scripts not found at %s: keep this folder in lanforge-scripts/py-scripts/ or set "
                     "LANFORGE_SCRIPTS=/path/to/lanforge-scripts" % ROOT)

tb = importlib.import_module("lf_l3_l4_toolbox")  # same folder
LFUtils, Realm, lf_logger_config, _num = tb.LFUtils, tb.Realm, tb.lf_logger_config, tb._num
logger = logging.getLogger(__name__)
BSSID = re.compile(r"^(?!00:00:00:00:00:00)[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")





def cycle_path(items, explicit, cycles):
    """One cycle - `explicit` (comma list, used as given) or `items` in order back to the first (not closed twice
    when it already ends where it starts) - repeated `cycles` times."""
    path = [p.strip() for p in (explicit or "").split(",") if p.strip()] or \
        (items if len(items) > 1 and items[0] == items[-1] else items + items[:1])
    return path + (path[1:] if path[0] == path[-1] else path) * (cycles - 1)


class RobotSweep:
    """A robot carrying the clients (real and / or virtual, any combination), driven over its REST API (Reeman, as
    lf_base_robo.py): --waypoints names the robot knows or x:y[:theta] coordinates; path = one cycle back to the
    first point (p1 > p2 > p3 > p1), --cycles N repeats it, --dwell s at each point. where() = target + live pose."""
    COORD = re.compile(r"^(-?[\d.]+):(-?[\d.]+)(?::(-?[\d.]+))?$")  # x:y[:theta] in metres / degrees

    def __init__(self, lf, args):
        self.args, self.url, self.target = args, "http://%s" % args.robot_ip, "-"
        saved = self.get("/reeman/position").get("waypoints", [])
        known = {w["name"] for w in saved}
        self.poses = {w["name"]: (float(w["pose"]["x"]), float(w["pose"]["y"])) for w in saved if w.get("pose")}
        self.angles = [float(a) for a in str(getattr(args, "rotations", "") or "").split(",") if a.strip()]
        self.at = ""  # the stop the robot is standing at (point, point@angle), "" while it moves
        points = [p.strip() for p in args.waypoints.split(",") if p.strip()]
        unknown = [p for p in points if not RobotSweep.COORD.match(p) and p not in known]
        if unknown:
            raise SystemExit("robot has no waypoint %s (it has %s)" % (unknown, ", ".join(sorted(known))))
        if args.dock not in known:
            raise SystemExit("robot has no dock point '%s' (it has %s); give it with --dock" % (
                args.dock, ", ".join(sorted(known))))
        self.path = cycle_path(points, None, args.cycles)
        self.legs, self.expected_roams = len(self.path) - 1, 0  # roams along a robot path: set --min_roams
        base = self.get("/reeman/base_encode")
        if int(base.get("battery", 0)) <= 20:  # lf_base_robo sends it to charge at <= 20 %
            raise SystemExit("robot battery %s%% - charge it first" % base.get("battery"))
        self.home = args.dock  # every run ends on the charging dock (restore), wherever it started
        logger.info("robot battery %s%%, charge flag %s, emergency button %s, ends at dock %s, path %s", base.get("battery"),
                    base.get("chargeFlag"), base.get("emergencyButton"), self.home, " > ".join(self.path))

    def get(self, path, timeout=5):
        return requests.get(self.url + path, timeout=timeout).json()

    def pose(self):
        try:
            p = self.get("/reeman/pose", timeout=2)
            return float(p.get("x", 0)), float(p.get("y", 0))
        except (requests.RequestException, ValueError):
            return None

    def arrived(self, point, goal):
        """The robot says its navigation finished (res 3) and it is there: a waypoint name it reports as its goal
        within 0.5 m, or coordinates its pose is within 0.5 m of."""
        try:
            st = self.get("/reeman/nav_status")
        except (requests.RequestException, ValueError):
            return False
        if st.get("res") != 3:
            return False
        # A saved point is checked against its own x, y: nav_status still says "at 1, done" from the last run
        # while the robot sits on its dock. The dock itself is not - docking stops ~0.6 m off its saved pose.
        goal = goal or (self.poses.get(point) if point != self.args.dock else None)
        if goal:
            now = self.pose()
            return bool(now) and math.hypot(now[0] - goal[0], now[1] - goal[1]) < .5
        return st.get("goal") == point and float(st.get("dist", 9)) < .5

    def go(self, point):
        """Send the robot to a waypoint or x:y[:theta], wait until it is there (re-sent once if it stops moving)."""
        m = RobotSweep.COORD.match(point)
        goal = (float(m.group(1)), float(m.group(2))) if m else None
        cmd = ("/cmd/nav", {"x": goal[0], "y": goal[1], "theta": math.radians(float(m.group(3) or 0))}) if m \
            else ("/cmd/nav_name", {"point": point})
        self.target, self.at = point, ""
        requests.post(self.url + cmd[0], json=cmd[1], timeout=10)
        end, last, moved, resent = time.time() + self.args.max_wait_time, self.pose(), time.time(), False
        while time.time() < end:
            time.sleep(1)
            if self.arrived(point, goal):
                logger.info("robot at %s %s", point, self.pose())
                return True
            now = self.pose()
            if now and last and math.hypot(now[0] - last[0], now[1] - last[1]) > .1:
                moved = time.time()
            elif time.time() - moved > 20 and not resent:  # stuck: send the goal once more
                requests.post(self.url + cmd[0], json=cmd[1], timeout=10)
                moved, resent = time.time(), True
            last = now or last
        logger.warning("robot did not reach %s within %ds", point, self.args.max_wait_time)
        return False

    def turn(self, point, angle):
        """Turn in place to `angle` degrees (absolute heading), as lf_base_robo.rotate_angle: /cmd/nav to the same
        x, y with the new theta; done when the pose's theta is within 0.15 rad (up to 30 s)."""
        m = RobotSweep.COORD.match(point)
        xy = (float(m.group(1)), float(m.group(2))) if m else self.poses.get(point) or self.pose()
        if not xy:
            logger.warning("robot: no position for %s, not turning to %g", point, angle)
            return False
        rad = math.radians((angle + 180) % 360 - 180)
        requests.post(self.url + "/cmd/nav", json={"x": xy[0], "y": xy[1], "theta": rad}, timeout=10)
        end = time.time() + 30
        while time.time() < end:
            time.sleep(1)
            try:
                theta = float(self.get("/reeman/pose", timeout=2).get("theta", 99))
            except (requests.RequestException, ValueError):
                continue
            if abs(math.atan2(math.sin(theta - rad), math.cos(theta - rad))) <= .15:
                logger.info("robot at %s turned to %g deg", point, angle)
                return True
        logger.warning("robot at %s did not turn to %g deg within 30 s", point, angle)
        return False

    def stay(self, point):
        """--dwell s at the point, or at each --rotations angle there; the samples meanwhile are that stop's."""
        for angle in self.angles or [None]:
            if angle is not None:
                self.turn(point, angle)
            self.at = point if angle is None else "%s@%g" % (point, angle)
            time.sleep(self.args.dwell)
        self.at = ""

    def start(self):
        self.go(self.path[0])

    def sweep(self):
        for point in self.path[1:]:
            logger.info("robot leg -> %s", point)
            if self.go(point):
                self.stay(point)

    def where(self):
        p = self.pose()
        return "%s (%.2f, %.2f)" % ((self.target,) + p) if p else self.target

    def restore(self, wait=30):
        """Back to the charging dock, then up to `wait` s for the robot to report charging (charge flag 8 right
        after docking, then 2 - as seen on the Reeman at 10.28.3.238); logs battery and charge flag."""
        logger.info("robot back to the dock %s", self.home)
        if not self.go(self.home):
            logger.warning("robot did NOT reach the dock %s - check it, it is not charging", self.home)
            return False
        end, base = time.time() + wait, {}
        while time.time() < end:
            try:
                base = self.get("/reeman/base_encode")
            except (requests.RequestException, ValueError):
                base = {}
            if str(base.get("chargeFlag")) in ("2", "8"):
                logger.info("robot on the dock and charging: battery %s%%, charge flag %s", base.get("battery"),
                            base.get("chargeFlag"))
                return True
            time.sleep(2)
        logger.warning("robot at %s but not reporting charging after %d s (battery %s%%, charge flag %s)",
                       self.home, wait, base.get("battery"), base.get("chargeFlag"))
        return False


ATTEN_MIN, ATTEN_MAX = 0.0, 95.0  # LANforge attenuator range (on .23: 200 dB reads back 95.0, below 0 is refused)


class AttenSweep:
    """Hops (an AP / place each) behind their own attenuator modules, any unique combination:
    --hop 'hop1=1.1.3253:0-1,1.1.3257:0+2' --hop 'hop2=1.1.3264' (or ';' between hops). Modules are 0-based:
    N, N-M, N+M..., none = every module of that attenuator; a module belongs to one hop only.
    start(): first hop at --min_db, every other hop at --max_db. sweep(): along the path (--roam_path, default
    one cycle hop1 > hop2 > .. > hopN > hop1; --cycles N repeats it), the next hop goes down to --min_db while the
    others go up to --max_db. Every --step_time s a hop going far rises by --step_up_db and the hop coming
    near falls by --step_down_db (both default --step_db), then --dwell s."""

    def __init__(self, lf, args):
        self.lf, self.args, self.levels, self.hops = lf, args, {}, {}
        if not ATTEN_MIN <= args.min_db < args.max_db <= ATTEN_MAX:
            raise SystemExit("need %g <= --min_db < --max_db <= %g dB" % (ATTEN_MIN, ATTEN_MAX))
        now = self.read()
        for spec in (s.strip() for v in args.hop for s in v.split(";") if s.strip()):
            hop, _, mods = spec.partition("=")
            self.hops[hop.strip()] = [self.modules(m.strip(), now) for m in mods.split(",") if m.strip()]
        owner = {}
        for hop, mods in self.hops.items():
            for eid, idxs in mods:
                for i in idxs:
                    if (eid, i) in owner:
                        raise SystemExit("%s module %d is in both %s and %s" % (eid, i, owner[eid, i], hop))
                    owner[eid, i] = hop
        names = list(self.hops)
        self.path = cycle_path(names, args.roam_path, args.cycles)
        if len(self.path) < 2 or set(self.path) - set(names):
            raise SystemExit("the roam path needs 2+ hops from --hop (%s)" % ", ".join(names))
        self.legs = self.expected_roams = len(self.path) - 1
        self.saved = {eid: now[eid] for eid in {e for mods in self.hops.values() for e, _ in mods}}
        logger.info("hops %s, path %s", {h: ["%s:%s" % (e, "+".join(map(str, i))) for e, i in m]
                                          for h, m in self.hops.items()}, " > ".join(self.path))

    @staticmethod
    def modules(spec, now):
        """'1.1.3253:0-1+3' -> ('1.1.3253', [0, 1, 3]), checked against the modules the attenuator has."""
        eid, _, idx = spec.partition(":")
        if eid not in now:
            raise SystemExit("no attenuator %s (have %s)" % (eid, ", ".join(now)))
        have = [i for i, v in enumerate(now[eid]) if v is not None]
        want = [i for part in idx.split("+") if part for lo, _, hi in [part.partition("-")]
                for i in range(int(lo), int(hi or lo) + 1)] if idx else have
        if set(want) - set(have):
            raise SystemExit("%s has modules %s, not %s" % (eid, have, sorted(set(want) - set(have))))
        return eid, want

    def read(self):
        out = {}
        reply = self.lf.json_get("/atten/list") or {}
        items = reply.get("attenuators") or reply.get("attenuator") or []
        for item in items if isinstance(items, list) else [items]:
            if not isinstance(item, dict):
                continue
            if "entity id" in item or "module 1" in item:
                item = {item.get("entity id") or item.get("name"): item}
            for eid, row in item.items():
                if not eid or not isinstance(row, dict):
                    continue
                out[eid] = [float(row[k]) if row.get(k) not in (None, "") else None
                            for k in ("module %d" % i for i in range(1, 9))]
        return out

    def post(self, eid, idx, db):
        shelf, resource, serno = LFUtils.name_to_eid(eid)[:3]
        self.lf.json_post("/cli-json/set_attenuator", {"shelf": shelf, "resource": resource, "serno": serno,
                                                       "atten_idx": idx, "val": int(round(db * 10))})

    def set(self, levels):
        for hop, db in levels.items():
            for eid, idxs in self.hops[hop]:
                for idx in idxs:
                    self.post(eid, idx, db)
        self.levels.update(levels)

    def target(self, near):
        return {hop: self.args.min_db if hop == near else self.args.max_db for hop in self.hops}

    def start(self):
        self.set(self.target(self.path[0]))

    def sweep(self):
        a = self.args
        for near in self.path[1:]:
            logger.info("roam leg -> %s at %g dB, others %g dB", near, a.min_db, a.max_db)
            goal = self.target(near)
            while any(abs(goal[h] - self.levels[h]) > 1e-6 for h in goal):
                self.set({h: self.levels[h] + max(-a.step_down_db, min(a.step_up_db, goal[h] - self.levels[h]))
                          for h in goal})  # going far: + up to --step_up_db, coming near: - up to --step_down_db
                time.sleep(a.step_time)
            time.sleep(a.dwell)

    def where(self):
        return " ".join("%s=%g" % (h, round(db, 1)) for h, db in self.levels.items())

    def restore(self):
        for eid, values in self.saved.items():
            for idx, db in enumerate(values):
                if db is not None:
                    self.post(eid, idx, db)
        logger.info("attenuators back to their starting values: %s", self.saved)


class RoamTrack:
    """Add the mover's position and each client's WiFi state to the shared monitor's samples."""

    def __init__(self, mover, ports):
        self.mover = mover
        self.ports = sorted(set(ports))
        self.track = []

    def record(self, rows):
        now = time.time()
        xy = self.mover.pose() if hasattr(self.mover, "pose") else None  # robot metres, for the floor plan
        for client in self.ports:
            mine = [r for r in rows if r["port"] == client]
            if not mine:
                continue
            rx = sum(_num(v) for r in mine for k, v in r.items()  # client side only (not L3 side B)
                     if k.endswith("rx rate (last)") and k.startswith(("l4.", "l3.")) and not k.startswith("l3.b."))
            self.track.append({"time": now, "timestamp": mine[0]["timestamp"], "client": client,
                               "where": self.mover.where(), "at": getattr(self.mover, "at", ""),
                               "x": xy[0] if xy else "", "y": xy[1] if xy else "",
                               "ap": mine[0].get("port.ap", ""),
                               "channel": mine[0].get("port.channel", ""), "signal": mine[0].get("port.signal", ""),
                               "ip": mine[0].get("port.ip", ""), "rx Mbps": round(rx / 1e6, 3)})


def positions(track):
    """Per client and stop (a waypoint, or waypoint@angle with --rotations): samples, average / min received
    Mbps, average signal and the APs seen - only samples taken while the robot stood there."""
    stops = {}
    for r in track:
        if r.get("at"):
            stops.setdefault((r.get("sweep", ""), r["client"], r["at"]), []).append(r)
    out = []
    for (sweep, client, at), rows in stops.items():
        rx = [r["rx Mbps"] for r in rows]
        sig = [float(m.group()) for m in (re.match(r"-?\d+(\.\d+)?", str(r["signal"]).strip()) for r in rows) if m]
        out.append({"sweep": sweep, "client": client, "position": at, "samples": len(rows),
                    "rx avg Mbps": round(sum(rx) / len(rx), 3), "rx min Mbps": min(rx),
                    "signal avg dBm": round(sum(sig) / len(sig), 1) if sig else "",
                    "aps": " ".join(dict.fromkeys(str(r["ap"]) for r in rows if BSSID.match(str(r["ap"]))))})
    return out


def find_roams(track, client):
    """Roams of one client: a sample on a new BSSID (with an IP) after one on another. Roam time = first second on
    the new AP - last second on the old one; traffic gap = time between the last data received before and the
    first data after, minus one sample."""
    pts = [r for r in track if r["client"] == client]
    ok = [i for i, r in enumerate(pts) if BSSID.match(str(r["ap"])) and r["ip"] not in ("", "0.0.0.0")]
    out = []
    for a, b in zip(ok, ok[1:]):
        old, new = pts[a], pts[b]
        if old["ap"] == new["ap"]:
            continue
        before = next((pts[i] for i in range(a, -1, -1) if pts[i]["rx Mbps"] > 0), old)
        after = next((pts[i] for i in range(b, len(pts)) if pts[i]["rx Mbps"] > 0), pts[-1])
        step = (pts[1]["time"] - pts[0]["time"]) if len(pts) > 1 else 1
        out.append({"client": client, "time": new["timestamp"], "from ap": old["ap"], "to ap": new["ap"],
                    "from signal": old["signal"], "to signal": new["signal"], "where": new["where"],
                    "roam s": round(new["time"] - old["time"], 1),
                    "traffic gap s": round(max(0.0, after["time"] - before["time"] - step), 1)})
    return out


def run(lf, args, mover):
    """Clients once (toolbox setup_clients); per sweep (one, or one per test with --execution series): start
    position -> settle -> endpoints -> start -> sweep in a thread while the common monitor samples -> PASS/FAIL ->
    roams per client. Returns 0 if every endpoint passed and every client roamed well enough."""
    tb.pre_cleanup(lf, args)
    ports, os_of, stations = tb.setup_clients(lf, args)
    sweeps = [args.tests] if args.execution == "parallel" else [[t] for t in args.tests]
    stem, ext = os.path.splitext(args.csv)
    min_roams = args.min_roams if args.min_roams is not None else mover.expected_roams
    track, roams, summary, ok = [], [], [], True
    try:
        for i, tests in enumerate(sweeps, 1):
            label = "sweep%d_%s" % (i, "-".join(tests))
            logger.info("==== %s: start position, settle %s ====", label, args.settle)
            mover.start()
            time.sleep(Realm.duration_time_to_seconds(args.settle))
            names = []
            for test, clients in tb.test_targets(args, tests, ports, os_of):
                if clients:
                    logger.info("Creating %s traffic for %d client(s)", test, len(clients))
                    names.extend(tb.create_traffic(lf, args, test, clients, os_of))
            logger.info("Starting %d traffic name(s) before the roam", len(names))
            tb.start_traffic(lf, names)
            done = threading.Event()
            sweep_csv = "%s_%s%s" % (stem, label, ext)
            sweep_track = RoamTrack(mover, ports)

            def sweep():
                try:
                    mover.sweep()
                finally:
                    done.set()
            mover_thread = threading.Thread(target=sweep, daemon=True)
            try:
                logger.info("Sampling during the roam into %s", sweep_csv)
                report = tb.monitor(lf, args, names, sweep_csv, stop=done,
                                    on_ready=mover_thread.start, on_sample=sweep_track.record)
            finally:
                if mover_thread.ident is not None:
                    mover_thread.join()
                tb.stop_traffic(lf, names)
            results = report.evaluate(args.pass_pct)
            if args.post_cleanup_cx or args.post_cleanup_all:
                tb.delete_traffic(lf, names)
            track += [dict(r, sweep=label) for r in sweep_track.track]
            for port in ports:
                mine = find_roams(sweep_track.track, port)
                roams += [dict(r, sweep=label) for r in mine]
                eps = [n for n in results if report.pmap.get(n) == port]
                worst = max([r["roam s"] for r in mine] or [0])
                good = (len(mine) >= min_roams and worst <= args.max_roam_time and all(results[n] for n in eps))
                ok = ok and good
                summary.append({"sweep": label, "client": port, "roams": len(mine), "min roams": min_roams,
                                "worst roam s": worst, "worst traffic gap s": max([r["traffic gap s"] for r in mine]
                                                                                  or [0]),
                                "aps": " > ".join(dict.fromkeys(r["ap"] for r in sweep_track.track
                                                                if r["client"] == port and BSSID.match(str(r["ap"])))),
                                "endpoints": len(eps), "endpoints pass": sum(results[n] for n in eps),
                                "result": "PASS" if good else "FAIL"})
                for r in mine:
                    logger.info("roam %-13s %s -> %s  %s -> %s  in %.1f s, traffic gap %.1f s  (%s)", port,
                                r["from ap"], r["to ap"], r["from signal"], r["to signal"], r["roam s"],
                                r["traffic gap s"], r["where"])
                logger.info("%-22s %-13s roams %d (need %d)  worst roam %.1f s (max %g)  endpoints %d/%d  %s", label,
                            port, len(mine), min_roams, worst, args.max_roam_time, summary[-1]["endpoints pass"],
                            len(eps), summary[-1]["result"])
    finally:
        mover.restore()
        tb.post_cleanup(lf, args, ports, stations)
        stops = positions(track)
        for r in stops:
            logger.info("position %-12s %-13s %3d samples  rx avg %.2f Mbps  min %.2f  signal %s  %s", r["position"],
                        r["client"], r["samples"], r["rx avg Mbps"], r["rx min Mbps"], r["signal avg dBm"], r["aps"])
        for name, rows in (("track", track), ("roams", roams), ("roam_summary", summary), ("positions", stops)):
            if rows:
                tb.write_csv("%s_%s.csv" % (stem, name), rows)
    return 0 if ok and summary else 1


def parse_args():
    parser = argparse.ArgumentParser(prog="toolbox_roaming_standalone.py", epilog=__doc__,
                                     description="Roaming under L3 / L4 traffic: move clients AP to AP while testing",
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--mgr", default="localhost", help="LANforge manager IP/hostname (GUI JSON API)")
    parser.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port")
    parser.add_argument("--log_level", default="info", help="debug | info | warning | error")
    parser.add_argument("--debug", dest="log_level", action="store_const", const="debug",
                        help="show verbose roaming, client, and sampling logs")
    parser.add_argument("--workers", default="auto", help=tb.lf_create_station.WORKERS_HELP)
    add_parsers(parser.add_subparsers(dest="mover", required=True))
    args = parser.parse_args()
    check_args(args, parser.error)
    return args


def add_parsers(sub):
    """The attenuators / robot commands on a subparsers object: this script's own CLI and lf_l3_l4_toolbox.py roam."""
    p = sub.add_parser("attenuators", help="roam by attenuation: every hop (AP / place) behind its own modules")
    p.add_argument("--hop", "--ap_atten", dest="hop", action="append", required=True,
                   help="hop name = attenuators[:modules], repeat --hop (or ';' between hops), modules 0-based "
                        "N, N-M, N+M (none = all), each module in one hop only, e.g. --hop 'hop1=1.1.3253:0-1,"
                        "1.1.3257:0+2' --hop 'hop2=1.1.3264:2-3' --hop 'hop3=1.1.3266'")
    p.add_argument("--roam_path", help="hops to roam to in turn (first = start), default one cycle in --hop order "
                                       "back to the first: hop1,hop2,..,hopN,hop1 (2 hops: hop1,hop2,hop1)")
    p.add_argument("--cycles", type=int, default=1, help="times round the roam path, e.g. 3 = hop1>hop2>hop3>hop1 "
                                                         "three times (default 1)")
    p.add_argument("--min_db", type=float, default=ATTEN_MIN,
                   help="attenuation in dB for the destination hop (default %g)" % ATTEN_MIN)
    p.add_argument("--max_db", type=float, default=ATTEN_MAX,
                   help="attenuation in dB for every other hop (default %g)" % ATTEN_MAX)
    p.add_argument("--step_db", type=float, default=5, help="attenuation change per step, dB (default 5)")
    p.add_argument("--step_up_db", type=float, help="dB added per step to a hop going far (default --step_db)")
    p.add_argument("--step_down_db", type=float, help="dB taken per step from the hop coming near (default --step_db)")
    p.add_argument("--step_time", type=float, default=1, help="seconds between steps (default 1)")
    common(p)

    p = sub.add_parser("robot", help="roam by driving a robot carrying the clients")
    p.add_argument("--robot_ip", required=True, help="robot IP (Reeman API)")
    p.add_argument("--waypoints", required=True,
                   help="waypoint names the robot knows and / or x:y[:theta] (metres, degrees), e.g. p1,p2,3.2:1.5:90; "
                        "one cycle = p1 > p2 > .. > p1 (a list already ending on its first point is kept as is)")
    p.add_argument("--cycles", type=int, default=1, help="times round the waypoints, e.g. --waypoints 1,2,3 "
                                                         "--cycles 2 = 1>2>3>1>2>3>1 (default 1)")
    p.add_argument("--max_wait_time", type=int, default=60,
                   help="maximum seconds to wait for arrival on each robot move, including the dock")
    p.add_argument("--floorplan_json",
                   help="JSON with the floor plan image and its points (name, x / y as fractions of the image, "
                        "robot_pose x / y in metres), as candela-assist writes coordinates.json: the robot report "
                        "draws the path and the disconnect / BSSID-change markers on that plan")
    p.add_argument("--rotations", default="",
                   help="headings in degrees to turn to at every waypoint, --dwell s at each, e.g. 0,90,180,270 "
                        "(as lf_ftp.py --rotation); results per waypoint@angle in <stem>_positions.csv")
    p.add_argument("--dock", default="DockingStation",
                   help="the robot's charging dock (a saved point): every run ends there, also after an error / "
                        "Ctrl+C (default DockingStation)")
    common(p)


def check_args(args, error):
    """Step sizes and test names after parsing; `error` reports a CLI error (parser.error)."""
    if args.mover == "attenuators":
        args.step_up_db = args.step_up_db or args.step_db
        args.step_down_db = args.step_down_db or args.step_db
        if min(args.step_up_db, args.step_down_db) <= 0:
            error("step sizes must be > 0 dB")
    args.tests = [t.strip() for t in args.test.split(",") if t.strip()]
    try:
        tb.plan_tests(args)  # common --tests + per-group --group_tests
        if tb.PortReset.NAME in args.tests:
            raise SystemExit("port_reset does not run while roaming (the roam drops the clients itself)")
    except SystemExit as e:
        error(str(e))


def common(p):
    """This script's roam options + the toolbox's run options (clients, traffic, sampling, PASS, --execution)."""
    p.add_argument("--tests", dest="test", default="",
                   help="toolbox tests running during the sweep, e.g. http,tcp,udp (--execution series = one sweep "
                        "per test, parallel = all in one sweep); optional when every group has --group_tests")
    p.add_argument("--dwell", type=float, default=15, help="seconds to stay after each leg / waypoint (default 15)")
    p.add_argument("--settle", default="10s", help="wait at the start position before traffic starts")
    p.add_argument("--max_roam_time", type=float, default=5, help="FAIL if a roam takes longer, s (default 5)")
    p.add_argument("--min_roams", type=int, help="roams every client must make per sweep (attenuators default: legs "
                                                 "of --roam_path, robot default: 0)")
    tb.add_run_args(p)


def main():
    args = parse_args()
    lf_logger_config.lf_logger_config().set_level(level=args.log_level)
    tb.lf_create_station.set_workers(args.workers)
    tb.lf_create_station.set_bgscan(getattr(args, "bgscan", None))
    args.cmd = "roam"  # results folder <date_time>_roam
    args.csv = tb.result_file(args.csv or "l3_l4_roam.csv", args)
    try:
        sys.exit(start(Realm(args.mgr, args.mgr_port), args))
    finally:
        tb.write_reports(args)


def start(lf, args):
    """The mover from args (attenuators | robot) -> run(). Also called by lf_l3_l4_toolbox.py roam."""
    return run(lf, args, AttenSweep(lf, args) if args.mover == "attenuators" else RobotSweep(lf, args))


if __name__ == "__main__":
    main()
