#!/usr/bin/env python3
"""
NAME: lf_l3_l4_report.py

PURPOSE:
    Report on saved Codex Toolbox runs. The toolbox's monitor collects the live samples and writes the files.
    summarize() reads the samples, run metadata and any port-reset results to write <stem>_summary.csv:
      endpoint      PASS/FAIL per endpoint: its layer's verdict (L4 URLs, L3 rate got / set, ping replies)
      client        per client and test: its CXs and connections added up (multi-endpoint, multi-conn)
      test          PASS counts per (group, test, SSID)
      client-total  per client, as webGUI wifi_capacity: realtime download / upload (avg, peak), RTT, RSSI, SNR,
                    drops, down / phantom seconds, state, disconnects, roams and band steering (BSSID / channel moves)
      ssid/channel  per (SSID, BSSID) and (channel, BSSID) segment
      port_reset    per client: resets, reconnected, reconnect / down-to-back times
    The toolbox calls summarize() at the end of every round and reports() at the
    end of every suite / run / roam: one report.html per run (write_html) -- verdicts, charts, ping / port reset,
    signal at BSSID changes and disconnects, the attenuation levels compared, and after a robot roam the robot
    section (the path and every disconnect / BSSID change on the floor plan). Run it on its own to report a finished
    run again, e.g. with another --pass_pct or a --floorplan_json.

    Inputs of one run: <stem>.csv (one row per client per second: <test>.endpoint, <test>.<kind>.*, port.*,
    probe.*) + <stem>_run.json (endpoint names, configured TCP connections, DUT BSSIDs, pass_pct) written by the
    toolbox when sampling starts; <stem>_port_reset.csv if the run had port resets. The HTML report links to
    the available ping, WiFi message, and monitor diagnostic CSVs for the run.

EXAMPLES:
    ./lf_l3_l4_report.py toolbox_results/2026-11-17_10-00-00_suite_tcp-udp/        # every run in the folder
    ./lf_l3_l4_report.py toolbox_results/2026-11-17_10-00-00_suite_tcp-udp/tcp-udp_parallel.csv --pass_pct 90

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import base64
import csv
import glob
import html
import json
import logging
import math
import os
import re
import shutil
import statistics
import struct
import sys
import urllib.parse
from collections import Counter, OrderedDict
from datetime import datetime

logger = logging.getLogger(__name__)
csv.field_size_limit(sys.maxsize)  # 'last results' of a ping endpoint can be long

# toolbox names: <res>_<port>_<test>[-<variant>...][_p<scenario tag>]_<kind>, kind l4 | l3 | gen
NAME_RE = re.compile(r"^(\d+)_(.+?)(?:_([a-z]+\d?)((?:-[A-Za-z0-9]+)*)(?:_p[0-9a-f]{10})?)?_(l4|l3|gen)$")
LAYER = ("l4.", "l3.", "gen.")  # field prefixes of the endpoint layers



# ---- small helpers ----

def _num(v):
    try:
        return float(v)
    except (TypeError, ValueError):
        return 0.0


def _avg(values, digits=None):
    """Average of a list ("" for none), rounded to `digits` if given."""
    if not values:
        return ""
    v = sum(values) / len(values)
    return round(v, digits) if digits is not None else v


def grow(e, key):
    """How much a counter grew from an endpoint's first to its last sample."""
    return max(0.0, _num(e["last"].get(key)) - _num(e["first"].get(key)))


def realtime(e, key):
    """Average of a realtime '(last)' field over the run, from its first non-zero sample (Report.run)."""
    total, n = e["rt"].get(key, (0.0, 0))
    return total / n if n else 0.0


def kind_of(name):
    m = NAME_RE.match(name)
    return m.group(5) if m else "l4"


def token_of(name):
    """<test>[-<variant>] of a toolbox name, e.g. udp-VO-c2 (endpoints without a test: their kind)."""
    m = NAME_RE.match(name)
    return (m.group(3) + m.group(4)) if m and m.group(3) else kind_of(name)


def write_csv(csv_file, rows):
    cols = list(dict.fromkeys(k for r in rows for k in r))
    with open(csv_file, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=cols)
        w.writeheader()
        w.writerows(rows)
    logger.info("Wrote %d rows x %d columns to %s", len(rows), len(cols), csv_file)


def append_csv(csv_file, rows, cols):
    """Append rows to csv_file. `cols` is the header written so far (updated in place; empty = new file).
    A column first seen now widens the header: the file is rewritten line by line, earlier rows blank there."""
    new = [k for k in dict.fromkeys(k for r in rows for k in r) if k not in cols]
    if new and cols:
        tmp = csv_file + ".tmp"
        with open(csv_file, newline="") as src, open(tmp, "w", newline="") as dst:
            rd, wr = csv.reader(src), csv.writer(dst)
            next(rd)
            wr.writerow(cols + new)
            for line in rd:
                wr.writerow(line + [""] * len(new))
        os.replace(tmp, csv_file)
    elif new:
        with open(csv_file, "w", newline="") as f:
            csv.writer(f).writerow(new)
    cols += new
    with open(csv_file, "a", newline="") as f:
        csv.DictWriter(f, fieldnames=cols).writerows(rows)


# ---- verdicts: one per layer; e = {"first": row, "last": row, "rt": {field: (sum, n)}, "samples", "live", "conns"}
#      -> {"pct": success % or None (= judge on live data), "basis": text, + numbers for the summary}

class L4Counters:
    """Count progress from the first observed counter values, including progress after resets."""

    FIELDS = ("bytes-rd", "bytes-wr", "total-urls", "total-err")

    def __init__(self):
        self.total = {}
        self.last = {}
        self.first_at = {}
        self.last_at = {}

    def add(self, row, prefix="l4.", at=None):
        if at is None and row.get("timestamp"):
            try:
                at = datetime.fromisoformat(row["timestamp"]).timestamp()
            except ValueError:
                pass
        for field in self.FIELDS:
            try:
                value = int(row.get(prefix + field))
            except (TypeError, ValueError):
                continue
            if value < 0:
                continue
            previous = self.last.get(field)
            self.total.setdefault(field, 0)
            if previous is not None:
                self.total[field] += value if value < previous else value - previous
            self.last[field] = value
            if at is not None:
                self.first_at.setdefault(field, at)
                self.last_at[field] = at

    def seconds(self, field):
        if field not in self.first_at:
            return 0
        return self.last_at[field] - self.first_at[field]

    def rate(self, field):
        seconds = self.seconds(field)
        return 8 * self.total[field] / seconds if seconds > 0 else None


def verdict_l4(e):
    """Judge delivery in the requested direction, URL success, and any explicit minimum rate."""
    counters = e["l4"]
    read = counters.total.get("bytes-rd", 0)
    written = counters.total.get("bytes-wr", 0)
    urls = counters.total.get("total-urls", 0)
    errs = counters.total.get("total-err", 0)
    upload = e.get("direction") == "ul"
    field = "bytes-wr" if upload else "bytes-rd"
    data = written if upload else read
    rate = counters.rate(field)
    target = e.get("min_rate", 0)
    rates = {"dl": (counters.rate("bytes-rd"), target if not upload else 0),
             "ul": (counters.rate("bytes-wr"), target if upload else 0)}
    good = max(0, urls - errs)
    pct = 100 * good / max(urls, errs) if urls or errs else 100.0
    reason = ""
    if not data:
        reason = "no bytes written" if upload else "no bytes read"
    elif e.get("test") == "video" and urls and not e.get("video_played"):
        reason = "URL traffic without video playback"
    verified = not reason
    if reason:
        pct = 0.0
    elif target:
        pct = min(pct, 100 * (rate or 0) / target)
    basis = "URLs +%d, errors +%d, read %s, wrote %s, avg %s %s Mbps over %.1f s" % (
        urls, errs, _size(read), _size(written), "upload" if upload else "download",
        "%.3f" % (rate / 1e6) if rate is not None else "—", counters.seconds(field))
    if target:
        basis += ", minimum %.3f Mbps" % (target / 1e6)
    if reason:
        basis += " — " + reason
    return dict(rates, pct=pct, verified=verified, urls=urls, errs=errs, basis=basis, counters=counters)


def _size(b):
    """Bytes as B / kB / MB."""
    return "%.0f B" % b if b < 1e3 else "%.1f kB" % (b / 1e3) if b < 1e6 else "%.2f MB" % (b / 1e6)


def verdict_l3(e):
    """Realtime throughput ('rx/tx rate (last)' from /endp, averaged over the run) vs the target.
    Targets from _run.json (what each side was configured to carry: rate per connection x connections; multicast
    sender: its rate, receiver: the sender's rate); older runs without them: LANforge's min rate (x connections).
    CX: per direction with a target, received vs target, the worse direction counts. Multicast: the sender's tx,
    a receiver's rx."""
    last = e["last"]
    made = e.get("conns") or {}  # {"conns": n, "a" / "b" / "tx" / "rx": bps}; older runs: n
    made = made if isinstance(made, dict) else {"conns": made}
    if token_of(str(last.get("endpoint", ""))).startswith("mcast") or (
            "l3.a.rx rate (last)" not in last and "l3.a.min rate" not in last):  # multicast endpoint
        own = made.get("tx") or _num(last.get("l3.min rate"))
        d, want = ("tx", own) if own else ("rx", made.get("rx") or _num(last.get("l3.group rate")))
        got = realtime(e, "l3.%s rate (last)" % d)
        return {"pct": 100.0 * got / want if want else None, "conns": 1, "dl": (got, want),
                "basis": "%s %.2f/%.2f Mbps" % (d, got / 1e6, want / 1e6)}
    conns = lambda s: made.get("conns") or max([1.0] + [_num(e[x].get("l3.%s.cx active" % s))  # noqa: E731
                                                         for x in ("first", "last")])  # 'cx active' jumps 0 <-> N
    dirs = {d: (realtime(e, "l3.%s.rx rate (last)" % rx), made[tx] if tx in made else
                _num(last.get("l3.%s.min rate" % tx)) * conns(tx)) for d, rx, tx in (("dl", "a", "b"), ("ul", "b", "a"))}
    dirs = {d: v for d, v in dirs.items() if v[1]}
    out = dict(dirs, conns=int(conns("a")), basis=" ".join(
        "%s %.2f/%.2f Mbps" % (d, got / 1e6, want / 1e6) for d, (got, want) in dirs.items()) or "no rate set")
    out["pct"] = min(100.0 * got / want for got, want in dirs.values()) if dirs else None
    return out


def verdict_gen(e):
    """ping: replies / pings sent over the whole run (Summary.ping_track: lfping's own counters per lfping run +
    pings sent while it printed nothing; the Generic tab's rx pkts can stay 0 while replies come back) + lfping's
    average reply time; any other command: live = the endpoint running in
    >= pass_pct % of the samples."""
    p = e.get("ping") or {}
    runs = p.get("runs", []) + ([p["cur"]] if p.get("cur") else [])
    silent = p.get("lost", 0) + p.get("silent", 0)
    if runs:  # ping: lfping's counters added up over its runs + pings sent while it printed nothing
        sent, recv = sum(x[0] for x in runs) + silent, sum(x[1] for x in runs)
    else:
        sent, recv = grow(e, "gen.tx pkts"), grow(e, "gen.rx pkts")
    if not sent:
        return {"pct": None, "basis": "no packets counted, running %"}
    avgs = [(x[1], x[2]) for x in runs if x[2] and x[1]]  # lfping's average per run, weighted by its replies
    rtt = sum(n * a for n, a in avgs) / sum(n for n, _ in avgs) if avgs else None
    if rtt is None and p.get("rtts"):  # plain ping (Android): average of the replies seen in the samples
        rtt = sum(p["rtts"].values()) / len(p["rtts"])
    if rtt is None:
        times = [float(t) for t in re.findall(r"time=([\d.]+)", str(e["last"].get("gen.last results", "")))]
        rtt = sum(times) / len(times) if times else None
    return {"pct": 100.0 * min(recv, sent) / sent, "sent": sent, "recv": recv, "rtt ms": rtt,
            "basis": "sent %d recv %d lost %d%s%s" % (sent, recv, max(0, sent - recv),
                                                     " (%d with no reply output)" % silent if runs and silent else "",
                                                     ", rtt %.1f ms" % rtt if rtt is not None else "")}





# ---- reading a run back ----

def read_samples(csv_file):
    """Each row of the combined CSV (one client, one second) -> (its endpoint rows as the toolbox sampled them:
    {"timestamp", "group", "test", "endpoint", "port", <kind>.* fields, port.* / probe.* of the client},
    the row itself). Empty cells are dropped (the CSV has every column on every row)."""
    with open(csv_file, newline="") as f:
        for row in csv.DictReader(f):
            row = {k: v for k, v in row.items() if v not in ("", None)}
            client = {k: v for k, v in row.items() if k.startswith(("port.", "probe."))}
            out = []
            for key, name in row.items():
                if not key.endswith(".endpoint"):
                    continue
                tag = key[:-len(".endpoint")]
                own = {k[len(tag) + 1:]: v for k, v in row.items() if k.startswith(tag + ".") and k != key}
                port = row.get("client") if row.get("client") != name else None
                out.append(dict({"timestamp": row["timestamp"], "group": row.get("group", ""),
                                 "test": token_of(name), "endpoint": name, "port": port}, **own, **client))
            yield out, row


class Summary:
    """One run's results from its samples: add() every sample (the toolbox's rows, or read_samples), then
    evaluate() -> {endpoint: passed} + self.summary rows, written to <stem>_summary.csv."""
    # per client realtime rates as webGUI wifi_capacity: download = received at the client (L4 endpoint, L3 side A,
    # multicast receiver), upload = received at the upstream (L3 side B) / sent by the L4 endpoint; each counted
    # only while its endpoint runs: (rate field, run field)
    CLIENT_RATES = {"dl": (("l4.rx rate (last)", "l4.status"), ("l3.a.rx rate (last)", "l3.a.run"),
                           ("l3.rx rate (last)", "l3.run")),
                    "ul": (("l4.tx rate (last)", "l4.status"), ("l3.b.rx rate (last)", "l3.b.run"))}
    COUNTERS = ("l3.a.rx bytes", "l3.b.rx bytes", "l3.rx bytes", "l3.tx bytes",
                "gen.tx pkts")  # a counter going down = the endpoint was (re)started: count from there
    L4_TOTALS = ("bytes-rd transferred", "bytes-wr transferred", "bytes-rd last", "bytes-wr last",
                 "total-urls last", "total-err last")
    MAC = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")  # a real BSSID (not 'Not-Associated')
    VERDICTS = {"l4": verdict_l4, "l3": verdict_l3, "gen": verdict_gen}  # endpoint verdict per layer

    @staticmethod
    def _lead(v):
        """Leading number of a LANforge value ('-29 dBm' -> -29.0), 0.0 if there is none."""
        m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(v or ""))
        return float(m.group(1)) if m else 0.0

    def __init__(self, stem, names, conns=None, duts=None, suites=None):
        self.stem, self.names, self.conns = stem, names, conns or {}
        self.duts = {b.lower(): d for b, d in (duts or {}).items()}  # {BSSID: DUT} from the DUT profiles
        self.suites = suites or {}
        self.ends, self.clients, self.segments, self.groups = {}, {}, {}, {}

    def add(self, rows):
        """One sample: each endpoint's first / last row, realtime sums and live count; the clients' totals."""
        for r in rows:
            if r.get("port"):
                self.groups[r["port"]] = r.get("group", "")
            e = self.ends.setdefault(r["endpoint"], {"first": r, "samples": 0, "live": 0, "rt": {}})
            if any(_num(r.get(k)) < _num(e.get("last", {}).get(k)) for k in Summary.COUNTERS):
                e["first"], e["rt"] = {}, {}  # counters reset (a (re)start shows old stats ~15 s)
            e["last"], e["samples"] = r, e["samples"] + 1
            if kind_of(r["endpoint"]) == "l4":
                if "l4" not in e:
                    e["l4"] = L4Counters()
                e["l4"].add(r)
                quality = str(r.get("l4.video-quality") or "").upper()
                if _num(r.get("l4.total-buffers")) > 0 or _num(r.get("l4.video-format-bitrate")) > 0 or (
                        quality and quality not in ("0", "0X0", "N/A", "-")):
                    e["video_played"] = True
            if "gen.tx pkts" in r:
                self.ping_track(e, r)
            for k, v in r.items():  # realtime rates: '(last)' fields, summed from the first non-zero
                if k.endswith(" (last)") and k.startswith(LAYER) and (_num(v) or k in e["rt"]):
                    total, n = e["rt"].get(k, (0.0, 0))
                    e["rt"][k] = (total + _num(v), n + 1)
            e["live"] += any(_num(v) > 0 for k, v in r.items() if k.startswith(LAYER)
                             and k.endswith(("rx rate (last)", "tx rate (last)"))) \
                or str(r.get("gen.status", "")).lower().startswith("run")  # generic: running
        self.track_clients(rows)

    @staticmethod
    def ping_track(e, r):
        """A ping endpoint over the whole run, through restarts (port reset, idle restart): lfping's own counters
        per run of lfping ('runs' [(sent, recv, avg rtt)]), and pings sent while lfping printed no counters
        (Generic tab tx pkts growth, e.g. no route after a reset) as lost. tx pkts going down = endpoint restart:
        the open lfping run ends there and silent pings before it are lost; silent pings after it belong to the
        new run once its counters show up."""
        p = e.setdefault("ping", {"runs": [], "cur": None, "lost": 0, "silent": 0, "tx": None, "rtts": {}})
        tx = _num(r.get("gen.tx pkts"))
        if p["tx"] is not None and tx < p["tx"]:  # endpoint restarted
            p["lost"], p["silent"] = p["lost"] + p["silent"], 0
            if p["cur"]:
                p["runs"].append(p["cur"])
                p["cur"] = None
        grew = tx - p["tx"] if p["tx"] is not None and tx >= p["tx"] else 0
        p["tx"] = tx
        if str(r.get("gen.seq", "")) != "" and str(r.get("gen.rtt ms", "")) != "":  # newest reply per sample
            p["rtts"][r["gen.seq"]] = _num(r["gen.rtt ms"])
        if str(r.get("gen.ping recv", "")) != "":  # lfping's counters of its current run
            recv = int(_num(r["gen.ping recv"]))
            sent = recv + int(_num(r.get("gen.ping dropped")))
            if p["cur"] and sent < p["cur"][0]:  # lfping restarted without tx pkts showing it
                p["runs"].append(p["cur"])
            p["cur"], p["silent"] = (sent, recv, _num(r.get("gen.avg rtt ms")) or None), 0  # counters cover it
        elif str(r.get("gen.status", "")).lower().startswith("run"):
            p["silent"] += grew  # sent, nothing printed

    def track_clients(self, rows):
        """Per WiFi client and second: total download / upload over all its L3 + L4 endpoints (client side,
        'rx/tx rate (last)'), seconds down / phantom, and every change of BSSID or channel (connection_change)."""
        by = {}
        for r in rows:  # WiFi clients: tracked from their first sample with an SSID (never the wired upstream)
            if r.get("port") and (r["port"] in self.clients or r.get("port.ssid")):
                by.setdefault(r["port"], []).append(r)
        for port, rs in by.items():
            c = self.clients.setdefault(port, {"samples": 0, "dl": [], "ul": [], "down": 0, "phantom": 0,
                                               "ssid": "", "ap": None, "channel": None, "away": False,
                                               "events": [], "rtt": [], "rssi": [], "snr": [], "rx drop": [],
                                               "tx drop": [], "first": rs[-1]["timestamp"], "latest": {},
                                               "changes": Counter(), "real": {}})
            c["samples"] += 1
            for d, keys in self.CLIENT_RATES.items():
                c[d].append(sum(_num(r.get(k)) for r in rs for k, run in keys
                                if k in r and str(r.get(run, "run")).lower() in ("run", "true")))
            w = self.client_sample(rs)
            for k in ("rtt", "rssi", "snr", "rx drop", "tx drop"):
                if w[k] is not None:
                    c[k].append(w[k])
            c["latest"] = dict(w, seen=rs[-1]["timestamp"])
            for k in ("state", "ssid", "channel", "bssid", "mac"):  # a change = a real value other than the last one
                if w[k] not in (None, "", "N/A"):
                    if c["real"].get(k) not in (None, w[k]):
                        c["changes"][k] += 1
                    c["real"][k] = w[k]
            if w["bssid"]:
                for kind, value in (("ssid", w["ssid"]), ("channel", w["channel"])):
                    g = self.segments.setdefault((kind, value, w["bssid"]), dict(
                        {"stations": set(), "samples": 0, "dl": 0.0, "ul": 0.0},
                        **{k: [] for k in ("rtt", "rssi", "rx drop", "tx drop")}))
                    g["stations"].add(port)
                    g.update(samples=g["samples"] + 1, dl=g["dl"] + c["dl"][-1], ul=g["ul"] + c["ul"][-1])
                    for k in ("rtt", "rssi", "rx drop", "tx drop"):
                        if w[k] is not None:
                            g[k].append(w[k])
            last = rs[-1]
            c["down"] += str(last.get("port.down")).lower() == "true"
            c["phantom"] += str(last.get("port.phantom")).lower() == "true"
            ap, ch = str(last.get("port.ap") or ""), str(last.get("port.channel") or "")
            c["ssid"] = last.get("port.ssid") or c["ssid"]
            when = last["timestamp"][11:]
            if not Summary.MAC.match(ap):  # Not-Associated / empty: off the AP (e.g. a port reset), not a new BSSID
                if c["ap"] and not c["away"]:
                    c["events"].append("%s disconnect: from %s ch %s" % (when, c["ap"], c["channel"]))
                c["away"] = True
                continue
            if c["ap"] and (ap, ch) != (c["ap"], c["channel"]):  # compared with the last real BSSID / channel
                kind, where = self.connection_change(c["ap"], c["channel"], ap, ch)
                c["events"].append("%s %s: %s ch %s -> %s ch %s%s" % (when, kind, c["ap"], c["channel"], ap, ch,
                                                                     where))
            elif c["away"] and c["ap"]:  # back on the same AP after a disconnect
                c["events"].append("%s reconnect: %s ch %s" % (when, ap, ch))
            c["ap"], c["channel"], c["away"] = ap, ch, False

    @staticmethod
    def client_sample(rs):
        """This second's WiFi / latency values of one client, as webGUI wifi_capacity: RTT = average over its running
        L3 CXs of side A + side B delay (ms), rx / tx drop % = average 'rx drop %' of side A / side B, RSSI and
        SNR (RSSI - noise) from the Port Manager, state phantom / down / with_ip / associated / scanning."""
        last = rs[-1]
        cx = [r for r in rs if "l3.a.delay" in r and str(r.get("l3.a.run")).lower() == "true"]
        avg = lambda v: _avg(v) if v else None  # noqa: E731
        rssi = Summary._lead(last.get("port.signal")) or None  # 0 dBm = none
        noise = Summary._lead(last.get("port.noise"))
        noise = noise if noise <= -60 else None  # 0 / -1 dBm are placeholders, not a noise floor
        ap, ip = str(last.get("port.ap") or ""), str(last.get("port.ip") or "")
        state = ("phantom" if str(last.get("port.phantom")).lower() == "true" else
                 "down" if str(last.get("port.down")).lower() == "true" else
                 "with_ip" if Summary.MAC.match(ap) and ip not in ("", "0.0.0.0") else
                 "associated" if Summary.MAC.match(ap) else "scanning")
        return {"rtt": avg([_num(r.get("l3.a.delay")) + _num(r.get("l3.b.delay")) for r in cx]),
                "rx drop": avg([_num(r.get("l3.a.rx drop %")) for r in cx]),
                "tx drop": avg([_num(r.get("l3.b.rx drop %")) for r in cx]),
                "rssi": rssi, "snr": rssi - noise if rssi is not None and noise is not None else None,
                "state": state, "ip": ip, "mac": last.get("port.mac"), "retries": last.get("port.wifi retries"),
                "ssid": last.get("port.ssid"), "bssid": ap if Summary.MAC.match(ap) else None,
                # -1 while off the AP
                "channel": str(last.get("port.channel") or "") if Summary.MAC.match(ap) else None}

    def segment_rows(self):
        """wifi_capacity's segment summaries: per (SSID, BSSID) and per (channel, BSSID) - clients, samples, average
        download / upload per client-sample, RTT, RSSI and drops."""
        out = []
        for (kind, value, bssid), g in sorted(self.segments.items(), key=lambda kv: tuple(map(str, kv[0]))):
            out.append({"level": kind, kind: value, "bssid": bssid, "clients": len(g["stations"]),
                        "samples": g["samples"], "dl avg Mbps": round(g["dl"] / g["samples"] / 1e6, 3),
                        "ul avg Mbps": round(g["ul"] / g["samples"] / 1e6, 3),
                        **{"%s avg %s" % (k, u): _avg(g[k], 2) for k, u in
                           (("rtt", "ms"), ("rssi", "dBm"), ("rx drop", "%"), ("tx drop", "%"))}})
            logger.info("%-7s %-14s BSSID %s  clients %2d  dl %.2f ul %.2f Mbps per client  rtt %s ms  rssi %s dBm",
                        kind, value, bssid, len(g["stations"]), out[-1]["dl avg Mbps"], out[-1]["ul avg Mbps"],
                        out[-1]["rtt avg ms"], out[-1]["rssi avg dBm"])
        return out

    def connection_change(self, old_ap, old_ch, ap, ch):
        """(kind, where) of a client moving from one BSSID / channel to another. With both BSSIDs in the DUT
        profiles: another DUT = roam (between access points), the same DUT = band steering. Otherwise (DUT BSSIDs
        not given): a new channel = band steering, the same channel with a new BSSID = roam."""
        old_dut, dut = self.duts.get(old_ap.lower()), self.duts.get(ap.lower())
        if old_dut and dut:
            return ("roam" if old_dut != dut else "band steering"), " (DUT %s -> %s)" % (old_dut, dut)
        return ("band steering" if ch != old_ch else "roam"), ""

    def client_totals(self):
        """One row per client for the summary: realtime totals (avg / peak Mbps), down / phantom seconds,
        roams and band steering (connection_change)."""
        out = []
        for port, c in sorted(self.clients.items()):
            mbps = lambda d, f: round(f(c[d]) / 1e6, 3) if c[d] else ""  # noqa: E731
            worst = lambda k, f: f(c[k]) if c[k] else ""  # noqa: E731
            count = lambda k: sum(k in e for e in c["events"])  # noqa: E731
            row = {"level": "client-total", "client": port, "ssid": c["ssid"], "group": self.groups.get(port, ""),
                   "samples": c["samples"], "dl avg Mbps": mbps("dl", _avg),
                   "dl peak Mbps": mbps("dl", max), "ul avg Mbps": mbps("ul", _avg),
                   "ul peak Mbps": mbps("ul", max), "down s": c["down"], "phantom s": c["phantom"],
                   "roams": count(" roam:"), "band steering": count("band steering"),
                   "disconnects": count(" disconnect:"), "bssid": c["ap"] or "",
                   "events": "; ".join(c["events"])}
            latest = c["latest"]
            row.update({"first seen": c["first"], "last seen": latest.get("seen", ""),
                        "state": latest.get("state", ""), "ip": latest.get("ip", ""), "mac": latest.get("mac", ""),
                        "channel": latest.get("channel", ""), "wifi retries": latest.get("retries", ""),
                        "rtt avg ms": _avg(c["rtt"], 2), "rtt worst ms": worst("rtt", max),
                        "rssi avg dBm": _avg(c["rssi"], 2), "rssi worst dBm": worst("rssi", min),
                        "snr avg dB": _avg(c["snr"], 2),
                        "rx drop worst %": worst("rx drop", max), "tx drop worst %": worst("tx drop", max),
                        **{"%s changes" % k: c["changes"][k] for k in ("state", "ssid", "channel", "bssid", "mac")}})
            out.append(row)
            logger.debug("client %-13s dl %7.2f avg %7.2f peak  ul %7.2f avg %7.2f peak Mbps  down %ds phantom %ds  "
                        "disconnects %d  roams %d  band steering %d%s", port, row["dl avg Mbps"] or 0,
                        row["dl peak Mbps"] or 0, row["ul avg Mbps"] or 0, row["ul peak Mbps"] or 0, c["down"],
                        c["phantom"], row["disconnects"], row["roams"], row["band steering"],
                        "  [%s]" % row["events"] if c["events"] else "")
        return out

    @staticmethod
    def per_client(rows):
        """Per client and test (all its ToS / --cx_cnt CXs and connections added up): what the client got in total
        vs what was set, e.g. per_client load = --upload / --download."""
        groups = {}
        for r in rows:
            groups.setdefault((r["client"], r["test"].split("-")[0]), []).append(r)
        out = []
        for (client, test), rs in sorted(groups.items()):
            tot = lambda k: sum(_num(r[k]) for r in rs)  # noqa: E731
            pcts = [100.0 * tot(d + " got Mbps") / tot(d + " set Mbps") for d in ("dl", "ul") if tot(d + " set Mbps")]
            if not pcts and tot("urls"):  # L4: URLs that succeeded
                pcts = [100.0 * max(0.0, tot("urls") - tot("errs")) / tot("urls")]
            if not pcts and tot("sent"):  # ping: replies / requests
                pcts = [100.0 * min(tot("recv"), tot("sent")) / tot("sent")]
            row = {"level": "client", "group": rs[0]["group"], "client": client, "ssid": rs[0]["ssid"], "test": test,
                   "endpoints": len(rs),
                   "conns": int(tot("conns")) or "", "pass": sum(r["pass"] for r in rs),
                   "result": "PASS" if all(r["pass"] for r in rs) else "FAIL",
                   "success %": round(min(pcts), 1) if pcts else min(r["success %"] for r in rs),
                   "urls": int(tot("urls")) if rs[0]["urls"] != "" else "",
                   "errs": int(tot("errs")) if rs[0]["errs"] != "" else "",
                   **{k: int(tot(k)) if rs[0][k] != "" else "" for k in ("sent", "recv")},
                   "rtt ms": round(sum(_num(r["rtt ms"]) for r in rs if r["rtt ms"] != "") /
                                   max(1, sum(r["rtt ms"] != "" for r in rs)), 1) if any(r["rtt ms"] != "" for r in rs) else "",
                   **{k: round(tot(k), 3) or "" for k in ("dl got Mbps", "dl set Mbps", "ul got Mbps", "ul set Mbps")}}
            if any("bytes-rd transferred" in r for r in rs):
                fields = (*Summary.L4_TOTALS, "urls", "errs")
                for field in fields:
                    values = [r[field] for r in rs if r.get(field) not in ("", None)]
                    row[field] = sum(values) if values else ""
                for field in ("dl got Mbps", "ul got Mbps"):
                    if any(r.get(field) not in ("", None) for r in rs):
                        row[field] = round(tot(field), 6)
                seconds = [r["transfer seconds"] for r in rs if "transfer seconds" in r]
                row["transfer seconds"] = max(seconds) if seconds else ""
                row["success %"] = min(r["success %"] for r in rs)
            out.append(row)
            got = " ".join("%s %.2f/%.2f Mbps" % (d, row[d + " got Mbps"] or 0, row[d + " set Mbps"])
                           for d in ("dl", "ul") if row[d + " set Mbps"])
            logger.debug("client %-13s %-6s endpoints %2d  conns %3s  %-34s %s  pass %d/%d", client, test, len(rs),
                        row["conns"] or "-", got or "urls %s err %s dl %.2f Mbps" % (
                            row["urls"] or 0, row["errs"] or 0, row["dl got Mbps"] or 0),
                        "%5.1f%%" % row["success %"] if pcts else "      ", row["pass"], len(rs))
        return out

    @staticmethod
    def per_test(rows):
        """Pass / fail counts per (group, test token, SSID)."""
        groups = {}
        for r in rows:
            groups.setdefault((r["group"], r["test"], r["ssid"]), []).append(r["pass"])
        out = []
        for (group, test, ssid), oks in sorted(groups.items()):
            out.append({"level": "test", "group": group, "ssid": ssid, "test": test, "endpoints": len(oks),
                        "pass": sum(oks), "success %": round(100 * sum(oks) / len(oks), 1),
                        "result": "PASS" if all(oks) else "FAIL"})
            logger.info("%s%-10s SSID %-16s endpoints %3d  pass %3d  fail %3d", "group %-10s " % group if group
                        else "", test, ssid, len(oks), sum(oks), len(oks) - sum(oks))
        return out

    def evaluate(self, pass_pct=80, client_names=None):
        """PASS per endpoint if its layer's success % (verdict) >= pass_pct, counted from its first to its last
        sample; with nothing to count, live data: rx/tx rate (last) > 0 in >= pass_pct % of the samples.
        Returns {name: bool}."""
        rows = []
        for name in self.names:
            e = self.ends.get(name)
            last = e["last"] if e else {}
            kind = kind_of(name)
            test = token_of(name).split("-", 1)[0]
            conns = self.conns.get(name)
            if e and kind == "l4":
                info = self.suites.get(test) or {}
                direction = info.get("direction") or str(info.get("url", "")).partition(" ")[0]
                configured = conns if isinstance(conns, dict) else {}
                min_rate = configured.get("min_rate") or info.get("min_rate")
                if min_rate is None and test != "video":
                    min_rate = configured.get("rx")  # explicit rate in older run metadata
                v = verdict_l4(dict(e, test=test, direction=direction, min_rate=min_rate or 0))
            elif e:
                v = Summary.VERDICTS[kind](dict(e, conns=conns))
            else:
                v = {"pct": 0.0, "basis": "no samples", "verified": False}
            live = 100.0 * e["live"] / e["samples"] if e else 0.0
            pct = live if v["pct"] is None else v["pct"]
            if kind == "gen" and v["pct"] is not None and live < pct:  # stopped mid-run (e.g. after a
                pct, v["basis"] = live, v["basis"] + ", running only %.0f%% of the samples" % live  # port reset)
            passed = v.get("verified", True) and pct >= pass_pct
            rows.append(dict({"level": "endpoint", "group": last.get("group", ""),
                              "client": last.get("port") or "-",
                              "ssid": last.get("port.ssid") or "-", "test": re.sub(r"-c\d+$", "", token_of(name)), "endpoint": name,
                              "endpoints": 1, "conns": v.get("conns", ""), "basis": v["basis"],
                              "success %": round(pct, 1), "live %": round(live), "pass": int(passed),
                              "result": "PASS" if passed else "FAIL"},
                             **{k: int(v[k]) if k in v else "" for k in ("urls", "errs", "sent", "recv")},
                             **{"rtt ms": round(v["rtt ms"], 1) if v.get("rtt ms") is not None else ""},
                             **{"%s %s Mbps" % (d, w): round(x / 1e6, 3) if x else ""  # realtime rate of a direction
                                for d in ("dl", "ul") for w, x in zip(("got", "set"), v.get(d, ("", "")))}))
            if kind == "l4" and e:
                counters = v["counters"]
                for field in L4Counters.FIELDS:
                    rows[-1][field + " last"] = counters.last.get(field, "")
                for field in ("bytes-rd", "bytes-wr"):
                    rows[-1][field + " transferred"] = counters.total.get(field, "")
                for label in ("dl", "ul"):
                    rate = v[label][0]
                    rows[-1][label + " got Mbps"] = round(rate / 1e6, 6) if rate is not None else ""
                field = "bytes-wr" if direction == "ul" else "bytes-rd"
                rows[-1]["transfer seconds"] = round(counters.seconds(field), 3)
            logger.debug("%-26s %-12s %-40s %5.1f%% (need %d%%)  live %3.0f%%  %s", name, rows[-1]["ssid"],
                        v["basis"], pct, pass_pct, live, rows[-1]["result"])
        self.summary = rows + self.per_client(rows) + self.per_test(rows) + self.client_totals() + self.segment_rows()
        for row in self.summary:
            port = row.get("client")
            if port:
                row["client name"] = (client_names or {}).get(port, port)
        write_csv(self.stem + "_summary.csv", self.summary)
        return {r["endpoint"]: bool(r["pass"]) for r in rows}


def port_reset_summary(rows, ports, pass_pct=80, groups=None, name="port_reset"):
    """Port reset: PASS per client if >= pass_pct % of its resets reconnected (rows of <stem>_port_reset.csv or
    PortReset.rows). Returns ({"<client> port_reset": passed}, summary rows)."""
    groups = groups or {}
    out, results = [], {}
    for port in ports:
        mine = [r for r in rows if r["client"] == port]
        back = [r for r in mine if r["result"] == "PASS"]
        times = [_num(r["reconnect s"]) for r in back if r["reconnect s"] != ""]
        outages = [_num(r["down to back s"]) for r in back if r["down to back s"] != ""]
        pct = 100.0 * len(back) / len(mine) if mine else 0.0
        ok = bool(mine) and pct >= pass_pct
        results["%s %s" % (port, name)] = ok
        out.append({"level": "client", "group": groups.get(port, ""), "client": port,
                    "test": name, "endpoints": "", "resets": len(mine), "reconnected": len(back),
                    "success %": round(pct, 1), "avg reconnect s": _avg(times, 1),
                    "max reconnect s": max(times, default=""), "avg down to back s": _avg(outages, 1),
                    "max down to back s": max(outages, default=""), "pass": int(ok),
                    "result": "PASS" if ok else "FAIL"})
        logger.debug("port_reset %-14s resets %2d  reconnected %2d  reconnect avg %s / max %s s  down avg %s / "
                    "max %s s  %s", port, len(mine), len(back), out[-1]["avg reconnect s"] or "-",
                    out[-1]["max reconnect s"] or "-", out[-1]["avg down to back s"] or "-",
                    out[-1]["max down to back s"] or "-", out[-1]["result"])
    return results, out


class Split:
    """The combined CSV segregated, for reading one kind of data at a time:
      by test suite, all clients (each row: timestamp, group, client, test, endpoint, the suite's own API fields,
      port.*, probe.*); ToS / multi-endpoint variants (qos-VO, tcp-VO-c2) stay in their suite's file
        <stem>_by_test/<suite>.csv     e.g. tcp / udp / qos / mcast (+ its sender): Layer-3 /endp fields (a. / b.
                                       sides); http / ftp / browser / video: Layer-4 /layer4 fields; ping / generic:
                                       Generic tab /generic fields
        <stem>_by_test/port_reset.csv  the reset clients: port.* + probe.* only, every second
      by client, every API merged (its rows of the combined CSV: all its endpoints + port.* + probe.*)
        <stem>_by_client/<client>.csv
    Rows are buffered and appended (a column seen later widens the file), so any number of clients works with few
    open files. Made again on every report."""
    def __init__(self, stem, reset_clients, buffer=20000):
        self.stem, self.reset, self.buffer = stem, set(reset_clients), buffer
        self.rows, self.cols, self.n = {}, {}, 0
        for d in (stem + "_by_test", stem + "_by_client"):  # a re-report starts clean
            shutil.rmtree(d, ignore_errors=True)

    def add(self, rows, row):
        """One combined-CSV row (one client, one second) and its endpoint rows."""
        by_test = self.stem + "_by_test"
        for r in rows:
            self.put(os.path.join(by_test, r["test"].split("-")[0] + ".csv"), dict(  # suite: qos-VO -> qos
                {"timestamp": r["timestamp"], "group": r.get("group", ""), "client": r.get("port") or "-",
                 "test": r["test"], "endpoint": r["endpoint"]},
                **{k: v for k, v in r.items() if k not in ("timestamp", "group", "port", "test", "endpoint")}))
        client = row.get("client", "-")
        if client in self.reset:
            self.put(os.path.join(by_test, "port_reset.csv"), dict(
                {k: row.get(k, "") for k in ("timestamp", "group", "client")},
                **{k: v for k, v in row.items() if k.startswith(("port.", "probe."))}))
        self.put(os.path.join(self.stem + "_by_client", client + ".csv"), row)
        if self.n >= self.buffer:
            self.flush()

    def put(self, path, row):
        self.rows.setdefault(path, []).append(row)
        self.n += 1

    def flush(self):
        for path, rows in self.rows.items():
            os.makedirs(os.path.dirname(path), exist_ok=True)
            append_csv(path, rows, self.cols.setdefault(path, []))
        if self.rows:
            logger.info("Split %d rows into %d files (%s_by_test/, %s_by_client/)", self.n, len(self.rows),
                        os.path.basename(self.stem), os.path.basename(self.stem))
        self.rows, self.n = {}, 0


# ---- whole runs ----

def ping_twice(stem, names):
    """Runs from before 2026-11-18 could run 'generic' with a ping --gen_cmd next to the ping suite (now skipped by
    the toolbox): those generic endpoints only repeat ping -> left out of the verdicts."""
    if not any(token_of(n) == "ping" for n in names) or not any(token_of(n) == "generic" for n in names):
        return set()
    log = open(stem + ".log").read(200000) if os.path.exists(stem + ".log") else ""
    cmd = re.search(r"--gen_cmd\s+(['\"]?)(\S+)", log)
    if not cmd or os.path.basename(cmd.group(2)) not in ("ping", "lfping", "ping6", "lfping.py"):
        return set()
    logger.info("generic --gen_cmd was a ping next to the ping suite: its endpoints are left out (duplicate)")
    return {n for n in names if token_of(n) == "generic"}


APP_TESTS = ("browser", "video")  # run in the Android app only


def app_elsewhere(stem, names):
    """Runs from before 2026-11-18 17:30 also made browser / video endpoints on non-Android clients (they only
    fetched the URL): those are left out. OS per client from the log's 'Targets:' line (new stations: virtual)."""
    app = [n for n in names if token_of(n) in APP_TESTS]
    if not app:
        return set()
    # a roam sweep's stem (<csv>_sweep1_<tests>) has no log of its own: the run's log is in the same folder
    logs = [stem + ".log"] + sorted(glob.glob(os.path.join(os.path.dirname(stem) or ".", "*.log")))
    log = next((open(p).read(400000) for p in logs if os.path.exists(p)), "")
    # Only those old runs logged a 'Targets:' line. Newer runs make app endpoints on Android phones only, and their
    # log names Androids only in 'Skipping real Android <name>' lines (names, not ports), so filtering them would
    # drop every browser / video endpoint (seen 2026-12-22 on .117: vivo's 39 browser URLs missing from the report)
    if "Targets:" not in log:
        return set()
    android = set(re.findall(r"real Android (\S+)", log))
    port = lambda n: "1.%s.%s" % NAME_RE.match(n).group(1, 2) if NAME_RE.match(n) else None  # noqa: E731
    out = {n for n in app if port(n) not in android}
    if out:
        logger.info("browser / video run in the Android app: %d endpoints on other clients left out", len(out))
    return out


def summarize(csv_file, pass_pct=None, detailed=False):
    """Report one run from its files: <stem>.csv + <stem>_run.json (+ <stem>_port_reset.csv).
    pass_pct None = the one the run used (from _run.json), else 80. detailed: also the Split files (_by_test /
    _by_client). Returns ({name: passed}, summary rows)."""
    stem = os.path.splitext(csv_file)[0]
    meta = json.load(open(stem + "_run.json")) if os.path.exists(stem + "_run.json") else {}
    if pass_pct is None:
        pass_pct = meta.get("pass_pct")
    if pass_pct is None:
        pass_pct = 80
    names, dup = meta.get("endpoints"), set()
    if names:
        dup = ping_twice(stem, names) | app_elsewhere(stem, names)
        names = [n for n in names if n not in dup]
    s = Summary(stem, names or [], meta.get("conns"), meta.get("duts"), meta.get("suites"))
    reset_csv = stem + "_port_reset.csv"
    reset_rows = []
    reset_groups = dict(meta.get("port_reset_groups") or {})
    reset_ports = list(meta.get("port_reset") or [])
    if os.path.exists(reset_csv):
        with open(reset_csv, newline="") as reset_file:
            reset_rows = list(csv.DictReader(reset_file))
        for row in reset_rows:
            port = row["client"]
            if port not in reset_ports:
                reset_ports.append(port)  # older runs may only list the reset clients in the CSV
            reset_groups[port] = row.get("group", "")
    split = Split(stem, reset_ports) if detailed else None
    if os.path.exists(csv_file):
        for rows, row in read_samples(csv_file):
            s.add(rows)
            if split:
                split.add([r for r in rows if r["endpoint"] not in dup], row)
    if split:
        split.flush()
    if not names:  # no _run.json: every endpoint seen in the CSV
        dup = ping_twice(stem, list(s.ends)) | app_elsewhere(stem, list(s.ends))
        s.names = [n for n in s.ends if n not in dup]
    client_names = meta.get("client_names") or {}
    results = s.evaluate(pass_pct, client_names) if s.names else {}
    summary = s.summary if s.names else []
    if reset_ports:
        ok, pr_rows = port_reset_summary(reset_rows, list(dict.fromkeys(reset_ports)), pass_pct, reset_groups)
        for row in pr_rows:
            row["client name"] = client_names.get(row["client"], row["client"])
        results.update(ok)
        summary += pr_rows
        write_csv(stem + "_summary.csv", summary)
    return results, summary


# ---- shared names and report generation ----

PORT_RESET = "port_reset"  # the port reset test's name (no endpoints: its clients are sampled as "watch")


def fields_query(fields):
    """?fields=... for a LANforge list request: only these columns come back (much faster than /all for many
    endpoints); names with spaces / brackets / '!' are URL-encoded."""
    return "?fields=" + urllib.parse.quote(",".join(fields), safe=",")


def robot_track(folder):
    """The folder's roam track when the robot drove it: rows carry the robot's position (x / y, or 'where' as
    'point (x, y)'); an attenuator roam's 'where' is 'hop1=0 hop2=60'. None otherwise."""
    for path in sorted(glob.glob(os.path.join(folder, "*_track.csv"))):
        with open(path, newline="") as f:
            for row in csv.DictReader(f):
                if row.get("x") or re.search(r"\(-?[\d.]+, -?[\d.]+\)", row.get("where") or ""):
                    return path
    return None


def reports(folder, floorplan_json=None):
    """The run's report, called by the toolbox at the end of each suite / run / roam: report.html (write_html) --
    verdicts, charts, ping / port reset, signal at BSSID changes and disconnects (--atten_steps: the levels
    compared), and after a robot roam the robot section: the path and every disconnect / BSSID change on the floor
    plan (floorplan_json) or a grid in metres. Returns the paths written; a report that fails is logged, the run's
    own files are there either way."""
    folder = os.path.abspath(folder)
    # a run that stopped before any sampling (bad option, no clients) has nothing to report: no report, no warning
    if not glob.glob(os.path.join(folder, "*_summary.csv")) and not robot_track(folder):
        logger.debug("no reports: nothing sampled in %s", folder)
        return []
    try:
        path = write_html(folder, floorplan_json)
        logger.info("report: %s", path)
        return [path]
    except Exception as e:  # noqa: BLE001
        logger.warning("report not written: %s", e)
        return []



# ---- report.html: verdicts, charts, ping / port reset, signal at BSSID changes and disconnects ----

ORDER = ["http", "ftp", "browser", "video", "tcp", "udp", "tcp6", "udp6", "mcast", "ping", "generic", "port_reset"]
e = html.escape


def num(v):
    m = re.match(r"\s*(-?\d+(?:\.\d+)?)", str(v)) if v not in (None, "") else None
    return float(m.group(1)) if m else None


def rows(path):
    return list(csv.DictReader(open(path))) if os.path.exists(path) else []


def load(run, summ=None):
    """A run folder's files; summ = one step's <stem>_summary.csv (--atten_steps: one dataset per level)."""
    summ = summ or sorted(f for f in glob.glob(os.path.join(run, "*_summary.csv"))
                          if not f.endswith("_roam_summary.csv"))[0]
    stem = summ[:-len("_summary.csv")]
    logs = [stem + ".log"] + sorted(glob.glob(os.path.join(run, "*.log")))  # roaming: one log for all sweeps
    log = next((open(f).read() for f in logs if os.path.exists(f)), "")
    return stem, rows(summ), rows(stem + ".csv"), rows(stem + "_port_reset.csv"), log, rows(stem + "_ping.csv")


def kinds(log):
    """{client port: (kind, OS)} from the log's Targets line: "real Android 1.11.wlan0 @SSID" each, or a bare port
    when the toolbox could not look the client up (e.g. it was removed from the LANforge as the run started)."""
    out = {}
    m = re.search(r"Targets: \[(.*?)\]", log)
    for item in re.findall(r"'([^']+)'", m.group(1)) if m else []:
        parts = item.split()
        if len(parts) >= 3:
            out[parts[2]] = (parts[0], parts[1])
        elif parts:
            out[parts[0]] = ("unknown", "not found")
    for group in re.findall(r"stations on \S+ in [\d.]+s: \[([^\]]*)\]", log):
        for port in re.findall(r"'([^']+)'", group):
            out.setdefault(port, ("virtual", "LANforge · new"))
    return out


def radios(stem, log):
    """{client port: "<radio> · <driver>"}: _run.json "radios" (runs from 2026-11-18 on), else the radio each new
    station was made on ("18 stations on 1.1.wiphy0 in 18.7s: [...]" in the log)."""
    try:
        out = json.load(open(stem + "_run.json")).get("radios") or {}
    except (OSError, ValueError):
        out = {}
    for radio, group in re.findall(r"stations on (\S+) in [\d.]+s: \[([^\]]*)\]", log):
        for port in re.findall(r"'([^']+)'", group):
            out.setdefault(port, radio)
    return out


def client_names(stem):
    """Read the client display names captured during the run."""
    try:
        with open(stem + "_run.json") as file:
            return json.load(file).get("client_names") or {}
    except (OSError, ValueError):
        return {}


def success_rate(count, total):
    return 100 * count / total if total else None


def percent_text(pct):
    return "%g%%" % round(pct, 1) if pct is not None else "—"


def success_badge(pct, met_threshold):
    style = "muted" if pct is None else "good" if met_threshold else "crit"
    return '<span class="st %s">%s</span>' % (style, percent_text(pct))


def client_score(row, fallback=None):
    score = num(row.get("success %"))
    if score is not None:
        return min(100.0, max(0.0, score))
    if fallback is not None:
        return fallback
    count = num(row.get("pass"))
    return success_rate(count, num(row.get("endpoints"))) if count is not None else None


# ---- row charts (ping, port reset): one row per client, marks placed in % of a track; HTML, so text never scales.
#      Hover anywhere on a row = its numbers (data-tip). The table view stays below each chart (collapsed).

def nice_max(m):
    if m <= 0:
        return 1.0
    p = 10 ** math.floor(math.log10(m))
    return next(f * p for f in (1, 1.2, 1.5, 2, 2.5, 3, 4, 5, 6, 8, 10) if m <= f * p)


def axis(ticks, label):
    """Tick labels over a track: [(pos %, text)]."""
    return '<div class="rc-ax" aria-hidden="true">%s</div><div class="rc-axl">%s</div>' % (
        "".join('<span style="left:%.2f%%">%s</span>' % (x, t) for x, t in ticks), label)


def grid(ticks):
    return "".join('<i class="rc-g" style="left:%.2f%%"></i>' % x for x, _ in ticks)


def row_chart(title, sub, legend, panels, rows, note=""):
    """panels = [(axis html, grid html)] per track column; rows = [(name, sub, [track html per panel], badge, tip)]."""
    cols = "var(--rc-name) %s var(--rc-badge)" % " ".join("minmax(0,1fr)" for _ in panels)  # same in every row
    head = '<div class="rc-row rc-head" style="grid-template-columns:%s"><span></span>%s<span></span></div>' % (
        cols, "".join("<div>%s</div>" % a for a, _ in panels))
    body = "".join('<div class="rc-row" style="grid-template-columns:%s" data-tip="%s"><span class="rc-n"><b>%s</b>'
                   '<span class="sub">%s</span></span>%s<span class="t">%s</span></div>' % (
                       cols, e(tip), e(name), e(sub), "".join('<div class="rc-trk">%s%s</div>' % (g, t) for (_, g), t
                                                              in zip(panels, tracks)), badge_html, )
                   for name, sub, tracks, badge_html, tip in rows)
    return ('<h2>%s<small>%s</small></h2><div class="card rc">%s%s%s%s</div>' % (
        title, sub, '<div class="legend">%s</div>' % legend if legend else "", head, body, note))


def ping_chart(ping, need, names=None):
    """Per client: replies % (bar, PASS line at `need`) | RTT min-max range + avg dot (log scale, ms)."""
    hi = max([v["max"] for v in ping.values()] + [1])
    top = 10 ** math.ceil(math.log10(max(hi, 10)))
    lx = lambda v: 100 * math.log10(max(v, 1)) / math.log10(top)  # noqa: E731  1 ms .. top, log
    ms = lambda v: "%g ms" % v if v < 1000 else "%g s" % (v / 1000)  # noqa: E731
    t_pct = [(x, "%d%%" % x) for x in (0, 25, 50, 75, 100)]
    t_rtt = [(lx(10 ** k), ms(10 ** k)) for k in range(0, int(round(math.log10(top))) + 1)]
    rows = []
    for c, v in sorted(ping.items(), key=lambda kv: (kv[1]["pct"], -kv[1]["avg"] if kv[1]["avg"] else 0)):
        client = (names or {}).get(c, c)
        bar = '<b class="rc-bar" style="width:%.2f%%"></b><i class="rc-thr" style="left:%g%%"></i>' % (v["pct"], need)
        rng = ('<i class="rc-rng" style="left:%.2f%%;width:%.2f%%"></i><b class="rc-dot" style="left:%.2f%%"></b>' % (
            lx(v["min"]), max(0.0, lx(v["max"]) - lx(v["min"])), lx(v["avg"])) if v["avg"] else
            '<span class="rc-none">no replies</span>')
        tip = "<b>%s</b><br>success %.1f%% · sent %d, received %d, lost %d<br>rtt min / avg / max %s / %s / %s" % (
            e(client), v["pct"], v["sent"], v["recv"], v["lost"], ms(v["min"]), ms(round(v["avg"] or 0, 1)),
            ms(v["max"])) + ("<br>verdict: %s" % e(v["basis"]) if v.get("basis") else "")
        rows.append((client, "%d pings logged" % v["pings"], [bar, rng], success_badge(v["pct"], v["res"] == "PASS"), tip))
    return row_chart("Ping", "per client, worst first · replies / sent (threshold line at %g%%) · round-trip time "
                     "min&ndash;max with the average as a dot, log scale · hover a row for its numbers" % need, "",
                     [(axis(t_pct, "replies received"), grid(t_pct)), (axis(t_rtt, "round-trip time"), grid(t_rtt))],
                     rows)


def reset_chart(rs_client, names=None, need=80):
    """Per client: one dot per reset = its own outage (down -> back with an IP), one ring = reset start -> back;
    resets that never came back are counted at the end of the row."""
    hi = max([x for v in rs_client.values() for x in v["times"] + (v.get("outages") or [])] + [1])
    top = nice_max(hi)
    ticks = [(100 * k / 4, "%g s" % (top * k / 4)) for k in range(5)]
    rows = []
    for c, v in sorted(rs_client.items(), key=lambda kv: (kv[1]["ok"] - kv[1]["n"], -max(kv[1]["times"] or [0]))):
        client = (names or {}).get(c, c)
        marks = "".join('<b class="rc-ring" style="left:%.2f%%"></b>' % (100 * t / top) for t in v["times"]) + \
            "".join('<b class="rc-dot" style="left:%.2f%%"></b>' % (100 * t / top) for t in v.get("outages") or [])
        lost = v["n"] - v["ok"]  # resets it never came back from: under the badge (no mark on the time axis)
        tip = "<b>%s</b>%s<br>%d resets · reconnected %d · drops seen %d<br>down &rarr; back: %s s<br>" \
              "reset &rarr; back: %s s" % (e(client), " · " + e(v["os"]) if v["os"] else "", v["n"], v["ok"], v["drops"],
                                           ", ".join("%.1f" % x for x in v.get("outages") or []) or "—",
                                           ", ".join("%.1f" % x for x in v["times"]) or "—")
        pct = success_rate(v["ok"], v["n"])
        rows.append((client, v["os"], [marks], success_badge(pct, pct is not None and pct >= need) +
                     ('<span class="rc-miss">%d not back</span>' % lost if lost else ""), tip))
    legend = ('<span><span class="rc-key rc-dot"></span>down &rarr; back with an IP (the client\'s own outage)</span>'
              '<span><span class="rc-key rc-ring"></span>reset start &rarr; back (includes LANforge sending all resets)'
              '</span>')
    return row_chart("Port reset", "per client, one mark per reset, worst first · percentage of resets followed by reconnection · "
                     "hover a row for its numbers", legend, [(axis(ticks, "seconds"), grid(ticks))], rows)


# ---- mobility: where (RSSI, attenuation, robot point) a client dropped or changed BSSID ----
BSSID_RE = re.compile(r"^[0-9A-Fa-f]{2}(:[0-9A-Fa-f]{2}){5}$")


def clock_s(ts):
    """'2026-11-20 14:47:53' -> epoch seconds (local), None if not a timestamp."""
    try:
        return datetime.strptime(str(ts)[:19], "%Y-%m-%d %H:%M:%S").timestamp()
    except ValueError:
        return None


def mobility(run, stem, combined, resets):
    """Per client: samples (time, RSSI, BSSID, position) and events (BSSID change, disconnect, reconnect) with the
    RSSI just before each one and where the mover was. Sources, best first: roam runs' <stem>_track.csv (1 s,
    'where' = hop levels 'hop1=0 hop2=60' or a robot point), --atten_steps runs' <stem>_atten<dB>dB.csv files (all
    levels of the run, one timeline), else this dataset's combined CSV (no mover). Events inside a port reset
    (reset start .. back + 10 s) are flagged: those drops are deliberate, not radio."""
    track = sorted(glob.glob(os.path.join(run, "*_track.csv")))
    steps = sorted(f for f in glob.glob(os.path.join(run, "*_atten*dB.csv")) if re.search(r"_atten[\d.]+dB\.csv$", f))
    pts = []  # (client, epoch, rssi, bssid, channel, connected, where, atten dB or None)
    if track:
        for r in rows(track[0]):
            t = num(r.get("time")) or clock_s(r.get("timestamp"))
            pts.append((r["client"], t, num(r.get("signal")), r.get("ap", ""), r.get("channel", ""),
                        BSSID_RE.match(str(r.get("ap", ""))) and r.get("ip") not in ("", "0.0.0.0"), r.get("where", ""),
                        None))
        mode = "robot" if any("(" in p[6] for p in pts) else "hops"
    else:
        files = [(f, float(re.search(r"_atten([\d.]+)dB\.csv$", f).group(1))) for f in steps] or [(stem + ".csv", None)]
        mode = "attenuation" if steps else "none"
        for f, db in files:
            for r in (rows(f) if f != stem + ".csv" else combined):
                ap = r.get("port.ap", "")
                pts.append((r.get("client"), clock_s(r.get("timestamp")), num(r.get("port.signal")), ap,
                            r.get("port.channel", ""), BSSID_RE.match(str(ap)) and r.get("port.ip") not in ("", "0.0.0.0"),
                            "all attenuators %g dB" % db if db is not None else "", db))
    pts = [p for p in pts if p[0] and p[1]]
    if not pts:
        return None
    t0 = min(p[1] for p in pts)
    windows = {}  # port reset windows per client (--atten_steps: every level's own _port_reset.csv)
    for f in sorted(glob.glob(os.path.join(run, "*_atten*dB_port_reset.csv"))) if steps and not track else []:
        resets = resets + [r for r in rows(f) if r not in resets]
    for r in resets:
        a = clock_s(r.get("timestamp"))
        if a:
            windows.setdefault(r["client"], []).append((a - 2, a + (num(r.get("reconnect s")) or 60) + 10))
    bssids, clients = [], {}
    for c in sorted({p[0] for p in pts}):
        mine = sorted((p for p in pts if p[0] == c), key=lambda p: p[1])
        samples, events, last, down = [], [], None, False
        for _, t, rssi, ap, ch, conn, where, db in mine:
            sec = round(t - t0, 1)
            key = "%s ch %s" % (ap.upper(), ch) if conn else None
            if key and key not in bssids:
                bssids.append(key)
            samples.append([sec, rssi if conn else None, bssids.index(key) if key else -1, where, db])
            ev = None
            if conn and last and down:  # back after a drop: on another BSSID = a BSSID change (via the drop)
                ev = ("bssid change" if key != last[0] else "reconnect", last, key)
            elif conn and last and key != last[0]:
                ev = ("bssid change", last, key)
            elif not conn and last and not down:
                ev = ("disconnect", last, None)
            if ev:
                kind, before, to = ev
                in_reset = any(a <= t <= b for a, b in windows.get(c, []))
                events.append({"sec": sec, "type": kind, "rssi": before[1], "rssi_after": rssi if conn else None,
                               "from": before[0], "to": to, "where": where or before[2], "db": db if db is not None
                               else before[3], "reset": in_reset, "after_drop": kind == "bssid change" and down})
            if conn:
                last, down = (key, rssi, where, db), False
            elif last:
                down = True
        if events:
            clients[c] = {"samples": samples, "events": events}
    if not clients and mode == "none":
        return None  # nothing moved and nothing happened: no section
    return {"mode": mode, "t0": datetime.fromtimestamp(t0).strftime("%H:%M:%S"), "t0s": t0, "bssids": bssids,
            "clients": clients}


def mobility_client_table(clients, names):
    entries = []
    for port, data in clients.items():
        signal = [sample[1] for sample in data["samples"] if sample[1] is not None]
        counts = Counter(event["type"] for event in data["events"])
        entries.append((port, ("%.1f" % statistics.mean(signal) if signal else "—", len(data["samples"]),
                              counts["bssid change"], counts["disconnect"], counts["reconnect"])))
    return device_table(("Avg RSSI dBm", "Samples", "BSSID changes", "Disconnects", "Reconnects"), entries, names)


def mobility_section(mob, names=None):
    if not mob:
        return ""
    if not mob["clients"]:
        return ('<h2>Signal at BSSID changes and disconnects</h2><div class="card pad">No BSSID change and no disconnect '
                'on any client during the %s.</div>' % {"attenuation": "attenuation steps", "hops": "attenuator hops",
                                                         "robot": "robot moves"}[mob["mode"]])
    n = {k: sum(e_["type"] == k for c in mob["clients"].values() for e_ in c["events"]) for k in
         ("bssid change", "disconnect", "reconnect")}
    dlb = sum(e_["reset"] for c in mob["clients"].values() for e_ in c["events"])
    how = {"attenuation": "attenuation = the --atten_steps level of each dataset",
           "hops": "attenuation = each hop's level (roam attenuators)", "robot": "position = the robot's waypoint",
           "none": "no attenuation or robot moves in this run: RSSI and events over time only"}[mob["mode"]]
    rows_ = "".join('<tr><td><b>%s</b></td><td class="num">%s</td><td>%s</td><td class="num">%s</td><td class="num">%s</td>'
                    '<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>' % (
                        v.get("label", e(c)), datetime.fromtimestamp(mob["t0s"] + ev["sec"]).strftime("%H:%M:%S"),
                        e(ev["type"] + (" (after a drop)" if ev.get("after_drop") else "")), "%g" % ev["rssi"] if ev["rssi"] is not None else "—",
                        "%g" % ev["rssi_after"] if ev["rssi_after"] is not None else "—", e(ev["from"] or "—"),
                        e(ev["to"] or "—"), e(ev["where"] or "—"), "port reset" if ev["reset"] else "")
                    for c, v in mob["clients"].items() for ev in v["events"])
    return ('<h2>Signal at BSSID changes and disconnects<small>%d BSSID changes · %d disconnects · %d reconnects · '
            '%d of them during a port reset (hollow marks: deliberate, not radio) · %s</small></h2>'
            '<div class="card chart" id="mob-at"></div>%s<div class="mob-grid" id="mob-tl"></div>%s' % (
                n["bssid change"], n["disconnect"], n["reconnect"], dlb, how,
                mobility_client_table(mob["clients"], names or {}),
                table_view('<table><thead><tr><th>Client</th><th>Time</th><th>Event</th><th>RSSI before</th>'
                           '<th>RSSI after</th><th>From</th><th>To</th><th>Attenuation / position</th><th>Note</th></tr>'
                           '</thead><tbody>%s</tbody></table>' % rows_, "Event table")))


# ---- extended Port Manager: /wifi-stats/all/ distributions and /mlo/all links (as the webGUI's MLMR / eMLSR) ----

AMPDU_LENS = ("0_1", "2_10", "11_19", "20_28", "29_37", "38_46", "47_55", "56_79", "80_103", "104_127", "128_151",
              "152_175", "176_199", "200_223", "224_247")
EXT_GROUPS = (  # (title, rx fields, tx fields, labels) over the counters the monitor writes to <stem>_wifi_stats.csv
    ("Wi-Fi bandwidth", ["v_rx_bw_%d" % b for b in (20, 40, 80, 160, 320)],
     ["v_tx_bw_%d" % b for b in (20, 40, 80, 160, 320)], ["%d MHz" % b for b in (20, 40, 80, 160, 320)]),
    ("Wi-Fi MCS", ["v_rx_mcs_%d" % i for i in range(14)], ["v_tx_mcs_%d" % i for i in range(14)],
     ["MCS %d" % i for i in range(14)]),
    ("Wi-Fi NSS", ["v_rx_nss_%d" % i for i in range(1, 5)], ["v_tx_nss_%d" % i for i in range(1, 5)],
     ["NSS %d" % i for i in range(1, 5)]),
    ("A-MPDU length", ["rx_ampdu_len_" + b for b in AMPDU_LENS], ["tx_ampdu_len_" + b for b in AMPDU_LENS],
     [b.replace("_", "-") for b in AMPDU_LENS]))
EXT_COLORS = ("var(--ac1)", "var(--ac2)", "var(--ac3)", "var(--ac4)", "#8e5bd0", "#d0457f", "#4aa3a8", "#7a8a2e")


def counter_deltas(rows_):
    """{source: {field: counted during the run}} from cumulative counter samples: last - first per source (a
    radio shared by several clients counts once); a counter that went down was reset, so its last value counts."""
    first, last = {}, {}
    for r in rows_:
        src = r.get("source") or r.get("port")
        first.setdefault(src, r)
        last[src] = r
    out = {}
    for src, end in last.items():
        out[src] = {f: (lambda a, b: b - a if b >= a else b)(_num(first[src].get(f)), _num(v))
                    for f, v in end.items() if f not in ("timestamp", "port", "client name", "source")}
    return out


def bar_chart_svg(labels, series, unit="%"):
    """Grouped vertical bars: series = [(name, color, [value per label])]."""
    w, h, left, bottom, top = 760, 230, 40, 34, 10
    hi = nice_max(max([v for _, _, vals in series for v in vals] + [1]))
    slot = (w - left - 10) / max(len(labels), 1)
    bw = slot * 0.8 / max(len(series), 1)
    y = lambda v: top + (h - top - bottom) * (1 - v / hi)  # noqa: E731
    out = ['<svg viewBox="0 0 %d %d" class="ext-svg" role="img">' % (w, h)]
    for k in range(5):
        v = hi * k / 4
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="ext-g"/><text x="%d" y="%.1f" class="ext-t" '
                   'text-anchor="end">%g%s</text>' % (left, w - 10, y(v), y(v), left - 4, y(v) + 4, round(v, 1), unit))
    for i, label in enumerate(labels):
        x0 = left + i * slot + slot * 0.1
        for j, (name, color, vals) in enumerate(series):
            v = vals[i]
            out.append('<rect x="%.1f" y="%.1f" width="%.1f" height="%.1f" fill="%s"><title>%s %s: %g%s</title>'
                       '</rect>' % (x0 + j * bw, y(v), max(bw - 1, 1), h - bottom - y(v), color, e(name), e(label),
                                    round(v, 2), unit))
        out.append('<text x="%.1f" y="%d" class="ext-t" text-anchor="middle">%s</text>' % (
            left + i * slot + slot / 2, h - bottom + 14, e(label)))
    return "".join(out) + "</svg>"


def line_chart_svg(lines, unit="Mbps"):
    """lines = [(name, color, [(seconds, value)])] on one time axis."""
    w, h, left, bottom, top = 760, 240, 48, 30, 22
    xs = [x for _, _, pts in lines for x, _ in pts] or [0]
    xmax = max(max(xs), 1)
    hi = nice_max(max([v for _, _, pts in lines for _, v in pts] + [1]))
    X = lambda s: left + (w - left - 10) * s / xmax  # noqa: E731
    Y = lambda v: top + (h - top - bottom) * (1 - v / hi)  # noqa: E731
    out = ['<svg viewBox="0 0 %d %d" class="ext-svg" role="img">' % (w, h)]
    for k in range(5):
        v = hi * k / 4
        out.append('<line x1="%d" x2="%d" y1="%.1f" y2="%.1f" class="ext-g"/><text x="%d" y="%.1f" class="ext-t" '
                   'text-anchor="end">%g</text>' % (left, w - 10, Y(v), Y(v), left - 4, Y(v) + 4, round(v, 1)))
        s = xmax * k / 4
        out.append('<text x="%.1f" y="%d" class="ext-t" text-anchor="middle">%s</text>' % (
            X(s), h - 10, "%g s" % round(s, 1) if xmax < 120 else "%g min" % round(s / 60, 1)))
    for name, color, pts in lines:
        out.append('<polyline fill="none" stroke="%s" stroke-width="1.8" points="%s"><title>%s</title></polyline>' % (
            color, " ".join("%.1f,%.1f" % (X(s), Y(v)) for s, v in pts), e(name)))
    out.append('<text x="%d" y="12" class="ext-t" text-anchor="end">%s</text>' % (left - 4, unit))
    return "".join(out) + "</svg>"


def legend_html(items):
    return '<div class="legend">%s</div>' % "".join(
        '<span><i style="display:inline-block;width:10px;height:10px;border-radius:2px;background:%s;margin-right:5px">'
        '</i>%s</span>' % (c, e(n)) for n, c in items)


def wifi_stats_section(stem, names):
    """Bandwidth / MCS / NSS / A-MPDU share of the frames the run's clients received (download) and sent (upload)."""
    deltas = counter_deltas(rows(stem + "_wifi_stats.csv"))
    if not deltas:
        return ""
    total = lambda fields: [sum(d.get(f, 0) for d in deltas.values()) for f in fields]  # noqa: E731
    cards = []
    for title, rx, tx, labels in EXT_GROUPS:
        dl, ul = total(rx), total(tx)
        if not sum(dl) and not sum(ul):
            continue
        pct = lambda vals: [100.0 * v / sum(vals) if sum(vals) else 0.0 for v in vals]  # noqa: E731
        series = [("Download (received)", "var(--ac3)", pct(dl)), ("Upload (sent)", "var(--ac4)", pct(ul))]
        cards.append('<div class="card pad"><h3 class="ext-h">%s</h3>%s%s</div>' % (
            title, legend_html([(n, c) for n, c, _ in series]), bar_chart_svg(labels, series)))
    if not cards:
        return ""
    clients = sorted({r["port"]: r.get("source") for r in rows(stem + "_wifi_stats.csv")}.items())
    radio = [p for p, s in clients if s and s != p]
    note = (" · %d client(s) reported by their radio: %s" % (len(radio), ", ".join(names.get(p, p) for p in radio))
            if radio else "")
    return ('<h2>Wi-Fi stats<small>extended Port Manager (GET /wifi-stats/all/) · share of frames per bandwidth, MCS, '
            'NSS and A-MPDU length during the run, %d client(s)%s</small></h2><div class="ext-grid">%s</div>' % (
                len(clients), e(note), "".join(cards)))


def mlo_section(stem, names):
    """Per MLO link (GET /mlo/all): rates over time, and a table of channel / width / NSS / RSSI / share active."""
    data = rows(stem + "_mlo.csv")
    if not data:
        return ""
    t0 = datetime.strptime(data[0]["timestamp"], "%Y-%m-%d %H:%M:%S")
    links = OrderedDict()
    for r in data:
        links.setdefault((r["port"], r["link"]), []).append(r)
    label = lambda port, link, rs: "%s · link %s (ch %s)" % (  # noqa: E731
        names.get(port, port), link.split(".")[-2] if link.count(".") >= 4 else link, rs[-1].get("channel") or "?")
    stamps = sorted({r["timestamp"] for r in data})
    spread = (datetime.strptime(stamps[-1], "%Y-%m-%d %H:%M:%S") - t0).seconds
    # time from the first sample; samples within one second (very short runs) are spread by their order instead
    sec = (lambda r: (datetime.strptime(r["timestamp"], "%Y-%m-%d %H:%M:%S") - t0).seconds) if spread else \
        (lambda r: stamps.index(r["timestamp"]))
    charts, legend, table = [], [], []
    for direction, field in (("Download (link rx rate)", "rx rate (last)"), ("Upload (link tx rate)", "tx rate (last)")):
        lines = [(label(p, l, rs), EXT_COLORS[i % len(EXT_COLORS)], [(sec(r), _num(r.get(field)) / 1e6) for r in rs])
                 for i, ((p, l), rs) in enumerate(links.items())]
        if any(v for _, _, pts in lines for _, v in pts):
            charts.append('<div class="card pad"><h3 class="ext-h">%s</h3>%s%s</div>' % (
                direction, legend_html([(n, c) for n, c, _ in lines]), line_chart_svg(lines)))
    for (p, l), rs in links.items():
        avg = lambda f: sum(_num(r.get(f)) for r in rs) / len(rs)  # noqa: E731
        active = sum(str(r.get("active")).lower() in ("true", "1", "yes") for r in rs) * 100.0 / len(rs)
        moved = lambda f: max(_num(rs[-1].get(f)) - _num(rs[0].get(f)), 0)  # noqa: E731
        table.append('<tr><td><b>%s</b></td><td>%s</td><td>%s</td><td>%s</td><td class="num">%s</td>'
                     '<td class="num">%.0f%%</td><td class="num">%.1f</td><td class="num">%.2f</td><td class="num">%.2f</td>'
                     '<td class="num">%.1f / %.1f</td></tr>' % (
                         e(names.get(p, p)), e(l), e(rs[-1].get("channel") or "—"), e(rs[-1].get("bandwidth") or "—"),
                         e(rs[-1].get("nss") or "—"), active, avg("rx signal"), avg("rx rate (last)") / 1e6,
                         avg("tx rate (last)") / 1e6, moved("rx bytes") / 1e6, moved("tx bytes") / 1e6))
    return ('<h2>MLO links<small>extended Port Manager (GET /mlo/all) · %d link(s) on %d client(s)</small></h2>'
            '<div class="ext-grid">%s</div>%s' % (len(links), len({p for p, _ in links}), "".join(charts), table_view(
                '<table><thead><tr><th>Client</th><th>Link</th><th>Channel</th><th>Bandwidth</th><th>NSS</th>'
                '<th>Active</th><th>RSSI avg dBm</th><th>RX avg Mbps</th><th>TX avg Mbps</th><th>RX / TX MB</th></tr>'
                '</thead><tbody>%s</tbody></table>' % "".join(table), "MLO link table")))


def extended_section(stem, names=None):
    """Both extended Port Manager sections; empty when the run has no such data."""
    names = names or {}
    return wifi_stats_section(stem, names) + mlo_section(stem, names)


def table_view(html_table, label="Client averages"):
    return '<details class="tv"><summary>%s</summary><div class="card tw">%s</div></details>' % (e(label), html_table)


def device_table(headers, entries, names):
    """Expandable table of one row per device, with its port ID available for lookup."""
    head = "".join('<th scope="col">%s</th>' % e(h) for h in ("Client", *headers))
    body = []
    for port, values in entries:
        cells = "".join('<td class="num">%s</td>' % e(str(value)) for value in values)
        body.append('<tr><th scope="row" title="%s">%s</th>%s</tr>' % (e(port), e(names.get(port, port)), cells))
    if not body:
        body.append('<tr><td colspan="%d" class="muted">No client samples</td></tr>' % (len(headers) + 1))
    table = "<table><thead><tr>%s</tr></thead><tbody>%s</tbody></table>" % (head, "".join(body))
    return table_view(table, "Client averages (%d)" % len(entries))


def suite_rates(combined, timestamps, totals, judged):
    """Collect chart totals and per-device rate sums from the same endpoint samples."""
    rate_fields = {"download": ("l4.rx rate (last)", "l3.a.rx rate (last)", "l3.rx rate (last)"),
                   "upload": ("l4.tx rate (last)", "l3.b.rx rate (last)", "l3.tx rate (last)")}
    times = {ts: i for i, ts in enumerate(timestamps)}
    sums, devices = {}, {}
    for row in combined:
        port = row["client"]
        index = times.get(row["timestamp"])
        if port not in totals or index is None:
            continue
        snapshot = {}
        for key, name in row.items():
            if not key.endswith(".endpoint") or not name or name not in judged:
                continue
            tag = key[:-len(".endpoint")]
            token = token_of(name)
            suite = token.split("-", 1)[0]
            rates = snapshot.setdefault(suite, {})
            for direction, fields in rate_fields.items():
                values = [num(row.get("%s.%s" % (tag, field))) for field in fields]
                present = [value for value in values if value is not None]
                if present:
                    value = sum(present)
                    rates[direction] = rates.get(direction, 0.0) + value
                    if direction == "download" and suite == "qos":
                        access_class = token.split("-")[1:2]
                        if access_class:
                            ac = access_class[0]
                            rates[ac] = rates.get(ac, 0.0) + value
        for suite, rates in snapshot.items():
            if suite not in sums:
                sums[suite] = [0.0] * len(timestamps)
            sums[suite][index] += rates.get("download", 0.0)
            device = devices.setdefault(suite, {}).setdefault(port, {"samples": 0, "rates": {}})
            device["samples"] += 1
            for key, rate in rates.items():
                pair = device["rates"].setdefault(key, [0.0, 0])
                pair[0] += rate
                pair[1] += 1
    return sums, devices


def suite_client_table(test, devices, clients, totals, cells, names, senders, categories=(), l4=False):
    """Show the devices in one suite and average each measured direction or access category."""
    labels = ("Avg download Mbps", "Avg upload Mbps", *("Avg %s Mbps" % ac for ac in categories),
              "Avg RSSI dBm", "Samples", "Success")
    counters = (("Bytes read (last)", "bytes-rd last"), ("Bytes read in window", "bytes-rd transferred"),
                ("Bytes written in window", "bytes-wr transferred"), ("URLs (last)", "total-urls last"),
                ("URLs in window", "urls"), ("URL errors in window", "errs"), ("Measured seconds", "transfer seconds"))
    if l4:
        labels += tuple(label for label, _ in counters)
    entries = []
    for port in clients:
        if (port, test) in senders:
            continue
        device = devices.get(port)
        verdict = cells.get(port, {}).get(test)
        if device is None and verdict is None:
            continue
        rates = device["rates"] if device else {}
        averages = []
        for metric in ("download", "upload", *categories):
            total, count = rates.get(metric, (0.0, 0))
            averages.append("%.3f" % (total / count / 1e6) if count else "—")
        if l4:
            verdict = verdict or {}
            for i, field in enumerate(("dl got Mbps", "ul got Mbps")):
                rate = num(verdict.get(field))
                averages[i] = "%.3f" % rate if rate is not None else "—"
        signal = num(totals[port].get("rssi avg dBm"))
        values = (*averages, "%.1f" % signal if signal is not None else "—",
                  device["samples"] if device else 0, percent_text(client_score(verdict)) if verdict else "—")
        if l4:
            values += tuple(verdict.get(field) or "—" for _, field in counters)
        entries.append((port, values))
    return device_table(labels, entries, names)


def build_page(run, summ=None, floorplan_json=None):
    stem, summary, combined, resets, log, pings = load(run, summ)
    step = re.search(r"_atten([\d.]+)dB$", stem)  # --atten_steps: which attenuation level this dataset is
    need = re.search(r"\(need ([\d.]+)%\)", log) or re.search(r"--pass_pct (\S+)", log)
    need = float(need.group(1)) if need else 80.0
    kind_of = kinds(log)
    radio_of = radios(stem, log)
    names = client_names(stem)
    cmd = re.search(r"Command: (.*)", log)
    cmd = re.sub(r"(--(?:passwd|ftp_passwd|pk_passwd)\s+)\S+", r"\1••••", cmd.group(1).strip() if cmd else "")
    mgr = (re.search(r"--mgr (\S+)", cmd) or [None, "—"])[1]
    dur = (re.search(r"--duration (\S+)", cmd) or [None, "—"])[1]
    found = {r["test"].split("-")[0] for r in summary if r["level"] == "test"}
    tests_all = [t for t in ORDER if t in found] + sorted(found - set(ORDER))

    mcast_tos = multicast_tos(stem, cmd)
    # per suite: clients (a client passes a suite when all its endpoints of it pass: every ToS / -cN variant)
    suite, seen, senders = OrderedDict(), {}, {}
    tx_ports = {(r["client"], r["test"].split("-")[0]) for r in summary
                if r["level"] == "endpoint" and r["test"].endswith("-tx")}  # mcast-tx: the sender port, not a client
    for r in summary:
        if r["level"] == "client" and r.get("result") in ("PASS", "FAIL"):
            t = r["test"].split("-")[0]
            if (r["client"], t) in tx_ports:
                senders.setdefault(t, []).append(r)
                continue
            seen.setdefault(t, {}).setdefault(r["client"], []).append(r["result"] == "PASS")
    for t, by in seen.items():
        suite[t] = [len(by), sum(all(v) for v in by.values())]
    if resets and PORT_RESET not in suite:
        by = {}
        for r in resets:
            by.setdefault(r["client"], []).append(r["result"] == "PASS")
        suite[PORT_RESET] = [len(by), sum(success_rate(sum(v), len(v)) >= need for v in by.values())]
    if PORT_RESET in suite and PORT_RESET not in tests_all:
        tests_all.append(PORT_RESET)

    # per client
    totals = {r["client"]: r for r in summary if r.get("level") == "client-total"}
    endpoint_scores = {}
    for r in summary:
        if r["level"] == "endpoint":
            score = client_score(r)
            if score is not None:
                key = r["client"], r["test"].split("-", 1)[0]
                endpoint_scores[key] = min(endpoint_scores.get(key, 100.0), score)
    cells = {}
    for r in summary:
        if r["level"] == "client" and r["client"] in totals:
            key = r["client"], r["test"].split("-", 1)[0]
            score = client_score(r, endpoint_scores.get(key))
            cells.setdefault(key[0], {})[key[1]] = dict(r, **{"success %": score})
    ping = {}
    last_ping, all_rtt = {}, {}
    for r in pings:
        last_ping[r["client"]] = r
        if num(r.get("rtt ms")) is not None:
            all_rtt.setdefault(r["client"], []).append(num(r["rtt ms"]))
    for c, cell in cells.items():  # the summary's ping verdict: whole run, through restarts (lf_l3_l4_report)
        r = cell.get("ping")
        if not r or r.get("sent") in (None, ""):
            continue
        sent, recv = int(num(r["sent"]) or 0), int(num(r["recv"]) or 0)
        ping[c] = {"sent": sent, "recv": recv, "lost": max(0, sent - recv), "pct": num(r.get("success %")) or 0.0,
                   "res": r["result"], "min": min(all_rtt.get(c) or [0]), "avg": num(r.get("rtt ms")),
                   "max": max(all_rtt.get(c) or [0]), "pings": len(all_rtt.get(c) or []), "basis": r.get("basis")}
    for c, r in ({} if ping else last_ping).items():  # older summaries without sent / recv: lfping's last counters
        recv, lost = int(num(r["recv"]) or 0), int(num(r["dropped"]) or 0)
        sent = recv + lost
        pct = 100.0 * recv / sent if sent else 0.0
        ping[c] = {"sent": sent, "recv": recv, "lost": lost, "pct": pct, "res": "PASS" if pct >= need else "FAIL",
                   "min": min(all_rtt.get(c) or [0]), "avg": num(r.get("avg rtt ms")),
                   "max": max(all_rtt.get(c) or [0]), "pings": len(all_rtt.get(c) or [])}
        cells.setdefault(c, {})["ping"] = dict(cells.get(c, {}).get("ping") or {}, result=ping[c]["res"],
                                              **{"success %": "%.1f" % pct,
                                                 "basis": "sent %d recv %d lost %d (ping's own counters)" % (
                                                     sent, recv, lost)})
    if ping:
        suite["ping"] = [len(ping), sum(v["res"] == "PASS" for v in ping.values())]
    rs_client = {}
    for r in resets:
        c = rs_client.setdefault(r["client"], {"n": 0, "ok": 0, "times": []})
        c["n"] += 1
        c["ok"] += r["result"] == "PASS"
        c["drops"] = c.get("drops", 0) + (str(r.get("drop seen")) in ("1", "True", "true"))
        c["os"] = r.get("os", "")
        if num(r["reconnect s"]) is not None:
            c["times"].append(num(r["reconnect s"]))
        if (num(r.get("down to back s")) or -1) >= 0:  # runs before 17:2x on 2026-11-12 had late-drop negatives
            c.setdefault("outages", []).append(num(r["down to back s"]))

    clients = sorted(totals, key=lambda p: (kind_of.get(p, ("z",))[0] != "virtual", [int(x) if x.isdigit() else x
                                                                                       for x in re.split(r"(\d+)", p)]))
    total_results = sum(total for total, _ in suite.values())
    successful_results = sum(ok for _, ok in suite.values())
    overall_rate = success_rate(successful_results, total_results)
    n_virtual = sum(1 for p in clients if kind_of.get(p, ("virtual",))[0] == "virtual")
    ev = Counter()
    for p in clients:
        t = totals[p]
        ev["roams"] += int(num(t.get("roams")) or 0)
        ev["band steering"] += int(num(t.get("band steering")) or 0)
        ev["disconnects"] += int(num(t.get("disconnects")) or 0)
    ts = sorted({r["timestamp"] for r in combined})
    secs = [(datetime.strptime(x, "%Y-%m-%d %H:%M:%S") - datetime.strptime(ts[0], "%Y-%m-%d %H:%M:%S")).seconds
            for x in ts] if ts else []
    gaps = [b - a for a, b in zip(secs, secs[1:])]

    series = OrderedDict()
    judged = {r["endpoint"] for r in summary if r["level"] == "endpoint"}  # left-out endpoints are not charted
    l4_tests = {token_of(name).split("-", 1)[0] for name in judged if name.endswith("_l4")}
    sums, devices = suite_rates(combined, ts, totals, judged)
    for t in tests_all:
        vals = [round(v / 1e6, 2) for v in sums.get(t, [])]
        if t in sums and t not in ("qos", "ping", "generic"):  # ping / generic: no download rate to chart  # a suite that moved nothing still gets its (flat) chart + details  # qos: one line per access category, at the end (qos_section)
            series[t] = vals

    # html pieces
    def label(t):  # mcast: its ToS and the sender port's own verdict (tx rate vs set), apart from the clients
        sub = ["ToS %s" % e(mcast_tos)] if t == "mcast" and mcast_tos else []
        sub += ["Sender %s · %s" % (e(r["client"]), percent_text(client_score(r)))
                for r in senders.get(t, [])]
        return e(t) + "".join('<div class="sub">%s</div>' % x for x in sub)
    suite_rows = "".join(
        '<tr><td><b>%s</b></td><td class="num">%d</td>'
        '<td><div class="bar"><span style="width:%.1f%%"></span></div></td><td class="num">%s</td></tr>'
        % (label(t), n, success_rate(ok, n) or 0, percent_text(success_rate(ok, n)))
        for t, (n, ok) in ((t, suite[t]) for t in tests_all if t in suite))
    head = "".join("<th>%s</th>" % e(t) for t in tests_all)
    def wc(t):  # wifi_capacity style client cells: RTT, RSSI / SNR, worst drop, state  # noqa: E306
        f = lambda k, fmt="%.0f": fmt % num(t.get(k)) if num(t.get(k)) is not None else "—"  # noqa: E731
        return ('<td class="num">%s<div class="sub">worst %s</div></td><td class="num">%s<div class="sub">'
                'worst %s · SNR %s</div></td><td class="num">%s / %s %%</td><td>%s<div class="sub">%s</div></td>') % (
            f("rtt avg ms"), f("rtt worst ms"), f("rssi avg dBm"), f("rssi worst dBm"), f("snr avg dB"),
            f("rx drop worst %", "%.1f"), f("tx drop worst %", "%.1f"), e(t.get("state") or "—"),
            e("retries %s" % t["wifi retries"]) if t.get("wifi retries") not in (None, "") else "")
    body = []
    for p in clients:
        t, k = totals[p], kind_of.get(p, ("", ""))
        c = []
        for test in tests_all:
            if test == "port_reset":
                rc = rs_client.get(p)
                if not rc:
                    c.append('<td class="na">—</td>')
                    continue
                avg = sum(rc["times"]) / len(rc["times"]) if rc["times"] else None
                pct = success_rate(rc["ok"], rc["n"])
                c.append('<td class="t">%s<div class="sub">%d/%d back%s</div></td>' % (
                    success_badge(pct, pct is not None and pct >= need), rc["ok"], rc["n"],
                    " · avg %.0f s" % avg if avg is not None else ""))
                continue
            r = cells.get(p, {}).get(test)
            if not r:
                c.append('<td class="na">—</td>')
                continue
            c.append('<td class="t" title="%s">%s</td>' % (
                e(r.get("basis") or ""), success_badge(client_score(r), r["result"] == "PASS")))
        moves = []
        for key, label in (("disconnects", "disc"), ("roams", "roam"), ("band steering", "steer")):
            v = int(num(t.get(key)) or 0)
            if v:
                moves.append("%d %s" % (v, label))
        body.append(
            '<tr><td class="cl" title="%s"><b>%s</b><div class="sub">%s</div></td>'
            '<td class="num">%s<div class="sub">%s</div></td><td class="num">%s<div class="sub">%s</div></td>'
            '<td class="num">%s</td><td class="num" title="%s">%s</td>%s%s</tr>' % (
                e(p), e(names.get(p, p)), e(" · ".join(x for x in tuple(k) + (radio_of.get(p),) if x)),
                "%.2f" % (num(t.get("dl avg Mbps")) or 0), "peak %.2f" % (num(t.get("dl peak Mbps")) or 0),
                "%.2f" % (num(t.get("ul avg Mbps")) or 0), "peak %.2f" % (num(t.get("ul peak Mbps")) or 0),
                "%s / %s s" % (int(num(t.get("down s")) or 0), int(num(t.get("phantom s")) or 0)),
                e(t.get("events") or ""), e(", ".join(moves)) or '<span class="muted">none</span>', wc(t), "".join(c)))
    ping_rows = "".join(
        '<tr><td><b>%s</b></td><td class="num">%d</td><td class="num">%d</td><td class="num">%d</td>'
        '<td class="num">%.1f%%</td><td class="num">%.1f</td><td class="num">%.1f</td><td class="num">%.1f</td>'
        '<td class="num">%d</td><td class="t">%s</td></tr>' % (
            e(names.get(c, c)), v["sent"], v["recv"], v["lost"], 100 - v["pct"], v["min"], v["avg"] or 0, v["max"], v["pings"],
            success_badge(v["pct"], v["res"] == "PASS")) for c, v in sorted(ping.items(), key=lambda kv: kv[1]["pct"]))
    reset_rows = "".join(
        '<tr><td><b>%s</b><div class="sub">%s</div></td><td class="num">%d</td><td class="num">%d</td>'
        '<td class="num">%d</td><td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
        '<td class="num">%s</td><td class="t">%s</td></tr>' % (
            e(names.get(c, c)), e(v["os"]), v["n"], v["drops"], len(v["times"]),
            "%.1f" % (sum(v["outages"]) / len(v["outages"])) if v.get("outages") else "—",
            "%.1f" % max(v["outages"]) if v.get("outages") else "—",
            "%.1f" % (sum(v["times"]) / len(v["times"])) if v["times"] else "—",
            "%.1f" % max(v["times"]) if v["times"] else "—",
            success_badge(success_rate(v["ok"], v["n"]), success_rate(v["ok"], v["n"]) >= need))
        for c, v in sorted(rs_client.items(), key=lambda kv: -max(kv[1]["times"] or [0])))
    extra = ""
    if ping_rows:
        extra += ping_chart(ping, need, names) + table_view(
            '<table><thead><tr><th>Client</th><th>Sent</th><th>Received</th><th>Lost</th>'
            '<th>Loss</th><th>RTT min</th><th>RTT avg</th><th>RTT max</th><th>Pings logged</th><th>Success</th>'
            '</tr></thead><tbody>%s</tbody></table>' % ping_rows, "Client averages (%d)" % len(ping))
    if reset_rows:
        extra += reset_chart(rs_client, names, need) + table_view(
            '<table><thead><tr><th>Client</th><th>Resets</th>'
            '<th>Drops seen</th><th>Reconnected</th><th>Avg down s</th><th>Worst down s</th>'
            '<th>Avg from reset s</th><th>Worst from reset s</th><th>Success</th></tr></thead>'
            '<tbody>%s</tbody></table>' % reset_rows, "Client averages (%d)" % len(rs_client))
    segs = []
    for kind, label in (("ssid", "SSID"), ("channel", "Channel")):
        rs = [r for r in summary if r["level"] == kind]
        if rs:
            segs.append('<h2>Per %s and BSSID<small>average per client and sample</small></h2><div class="card tw">'
                        '<table><thead><tr><th>%s</th><th>BSSID</th><th>Clients</th><th>DL Mbps</th><th>UL Mbps</th>'
                        '<th>RTT ms</th><th>RSSI dBm</th><th>Drop rx / tx %%</th></tr></thead><tbody>%s</tbody></table>'
                        '</div>' % (label, label, "".join(
                            '<tr><td><b>%s</b></td><td>%s</td><td class="num">%s</td><td class="num">%s</td>'
                            '<td class="num">%s</td><td class="num">%s</td><td class="num">%s</td>'
                            '<td class="num">%s / %s</td></tr>' % tuple(e(str(r.get(k) or "—")) for k in (
                                kind, "bssid", "clients", "dl avg Mbps", "ul avg Mbps", "rtt avg ms", "rssi avg dBm",
                                "rx drop avg %", "tx drop avg %")) for r in rs)))
    events = "".join('<li><b>%s</b> %s</li>' % (e(names.get(p, p)), e(totals[p]["events"]).replace("; ", "<br>"))
                     for p in clients if totals[p].get("events") and re.search(r"roam|band steering", totals[p]["events"]))
    qos_data = qos_section(combined, ts)
    chart_names = list(series)
    if qos_data:
        chart_names.append("qos")
    chart_cards = []
    l4_averages = {}
    for test in chart_names:
        categories = qos_data["acs"] if test == "qos" else ()
        table = suite_client_table(test, devices.get(test, {}), clients, totals, cells, names, tx_ports, categories,
                                   l4=test in l4_tests)
        chart_cards.append('<div class="suite-graph"><div class="card chart" id="suite-chart-%s"></div>%s</div>'
                           % (e(test), table))
        if test in l4_tests:
            rates = [num(client[test].get("dl got Mbps")) for client in cells.values()
                     if "bytes-rd transferred" in client.get(test, {})]
            measured = [rate for rate in rates if rate is not None]
            if measured:
                l4_averages[test] = sum(measured)
    mob = mobility(run, stem, combined, resets)
    if mob:
        for port, client in mob["clients"].items():
            client["label"] = e(names.get(port, port))
            client["table"] = mobility_client_table({port: client}, names)
    extra = mobility_section(mob, names) + extra
    extra += extended_section(stem, names)  # /wifi-stats/all/ + /mlo/all charts when the run has them
    data = json.dumps({"secs": secs, "t0": ts[0] if ts else "", "series": series, "qos": qos_data, "mob": mob,
                       "l4_averages": l4_averages,
                       "mcast_tos": mcast_tos, "info": suite_details(stem, combined, summary)})
    # endpoints whose client port the run never found (client "-"): their FAIL says nothing about the AP
    ends = [r for r in summary if r["level"] == "endpoint"]
    lost = [r["endpoint"] for r in ends if (r.get("client") or "-") == "-"]
    gone = sorted(p for p, (k, _) in kind_of.items() if k == "unknown")
    notice = ('<p class="notice"><b>No client data for %d of %d endpoints</b> (%s): their client port was not found on '
              'the LANforge while the run sampled%s, so nothing was measured for them.</p>' % (
                                             len(lost), len(ends), e(", ".join(lost[:6]) + (" ..." if len(lost) > 6
                                                                                       else "")),
                                             e(" -- not found: " + ", ".join(gone)) if gone else "")) if lost else ""
    robot = robot_section(run, floorplan_json, names) or hop_section(run, names)
    return TEMPLATE.format(
        notice=notice, robot=robot, robot_css=ROBOT_CSS if robot else "", robot_js=ROBOT_JS if robot else "",
        title="Candela Report · " + (e(" + ".join(tests_all)) + " · " if tests_all else "") +
              (ts[0][:16] if ts else os.path.basename(run)) +
              (" · attenuation %s dB" % step.group(1) if step else ""), folder=e(os.path.basename(run)),
        mgr=e(mgr), dur=e(dur), samples=len(ts), gap="%.0f s" % (sum(gaps) / len(gaps)) if gaps else "—",
        overall=percent_text(overall_rate), total_results=total_results,
        rcls="muted" if overall_rate is None else "good" if overall_rate >= need else "crit",
        n_clients=len(clients), n_virtual=n_virtual, n_real=len(clients) - n_virtual, n_tests=len(tests_all),
        ssids=e(", ".join(sorted({totals[p].get("ssid") or "-" for p in clients}))),
        moves="%d disconnects · %d roams · %d band steering" % (ev["disconnects"], ev["roams"], ev["band steering"]),
        moves_n=sum(ev.values()),
        suite_rows=suite_rows, head=head, body="\n".join(body),
        events=('<h2>Roams and band steering</h2><div class="card pad"><ul class="ev">%s</ul></div>' % events)
        if events else "", segments=extra + "".join(segs), charts="".join(chart_cards), data=data,
        need="%g" % need, cmd=e(cmd or "not recorded"),
        files=e(", ".join(os.path.basename(f) for f in sorted(glob.glob(stem + "*.csv")))),
        generated=datetime.now().strftime("%Y-%m-%d %H:%M"))


ACS = ("VO", "VI", "BE", "BK")  # WMM access categories, highest priority first


def multicast_tos(stem, cmd):
    """The access category multicast ran in: _run.json (runs from 2026-11-17 15:2x on), else --l3 "mcast tos=X" /
    --multicast_tos X from the command, else None (not recorded)."""
    try:
        conns = json.load(open(stem + "_run.json")).get("conns", {})
    except (OSError, ValueError):
        conns = {}
    tos = {v.get("tos") for n, v in conns.items() if "_mcast" in n and isinstance(v, dict) and "tos" in v}
    if tos:
        return next(iter(tos)) or "none"
    m = re.search(r"mcast tos=([A-Za-z0-9]+)", cmd) or re.search(r"--multicast_tos (\S+)", cmd)
    if m:
        return m.group(1).split(",")[0]
    # not given: the toolbox default when the run was made (VO from 2026-11-17 13:00, none before)
    when = re.search(r"(\d{4}-\d{2}-\d{2}_\d{2}-\d{2})", os.path.basename(os.path.dirname(stem)) or "")
    return ("VO (default)" if when.group(1) >= "2026-11-17_13-00" else "none") if when else None


def size(b):
    return "%.0f B" % b if b < 1e3 else "%.1f kB" % (b / 1e3) if b < 1e6 else "%.2f MB" % (b / 1e6) if b < 1e9 \
        else "%.2f GB" % (b / 1e9)


def suite_details(stem, combined, summary):
    """{suite: [line, ...]} shown under each chart: what the suite fetched (_run.json "suites": URL, FTP file size,
    video stream / quality, optional minimum) + what the data shows (bytes read, URLs, bytes per URL,
    video player stats; L3: rate set per client)."""
    try:
        meta = json.load(open(stem + "_run.json"))
    except (OSError, ValueError):
        meta = {}
    judged = {r["endpoint"] for r in summary if r["level"] == "endpoint"}  # left-out endpoints: not counted
    seen = {}
    player = {}
    for r in combined:
        for k, name in r.items():
            if not k.endswith(".endpoint") or not name or not name.endswith("_l4") or name not in judged:
                continue
            tag = k[:-len(".endpoint")]
            test = token_of(name).split("-", 1)[0]
            endpoints = seen.setdefault(test, {})
            if name not in endpoints:
                endpoints[name] = L4Counters()
            endpoints[name].add(r, prefix=tag + ".l4.", at=0)
            for f in ("total-buffers", "total-rebuffers", "video-format-bitrate", "audio-format-bitrate"):
                v = num(r.get("%s.l4.%s" % (tag, f))) or 0.0
                player.setdefault(test, {})[f] = max(player.get(test, {}).get(f, 0.0), v)
            q = r.get("%s.l4.video-quality" % tag)
            if q and q != "0X0":
                player.setdefault(test, {})["video-quality"] = q
    out = {}
    for t, info in (meta.get("suites") or {}).items():
        url = re.sub(r"^\S+\s+|\s+(/dev/null|NUL)$", "", info.get("url", "")) if info.get("url") else ""
        line = []
        if info.get("file_size"):
            line.append("<b>File</b> %s · %s" % (os.path.basename(url) or "-", size(info["file_size"])))
        if url:
            line.append("<b>URL</b> <code>%s</code>" % html.escape(url))
        if info.get("quality"):
            line.append("<b>Stream</b> %s · %s" % (e(info.get("source", "").upper()), e(info["quality"])))
        minimum = info.get("min_rate") or (info.get("target") if t != "video" else None)
        if minimum:
            line.append("<b>Explicit minimum</b> %.3f Mbps per client" % (minimum / 1e6))
        out[t] = [" · ".join(line)] if line else []
    for t, eps in seen.items():
        b, written, u, er = (sum(v.total.get(field, 0) for v in eps.values()) for field in L4Counters.FIELDS)
        good = max(0.0, u - er)
        fsize = ((meta.get("suites") or {}).get(t) or {}).get("file_size")
        if fsize:  # FTP: complete transfers x file size; the rest was read by transfers that failed part-way
            line = "<b>Read</b> %s by %d client(s) · %d complete transfers × %s = %s · %d failed (%s read part-way)" % (
                size(b), len(eps), good, size(fsize), size(good * fsize), er, size(max(0.0, b - good * fsize)))
        else:
            line = "<b>Read</b> %s by %d client(s) · %d URLs OK, %d failed · %s per URL" % (
                size(b), len(eps), good, er, size(b / u) if u else "-")
        if written:
            line += " · <b>Wrote</b> %s" % size(written)
        out.setdefault(t, []).append(line)
        pl = player.get(t, {})
        if t == "video" or any(pl.values()):
            out[t].append("<b>Player</b> buffers %d · rebuffers %d · video %s · audio %s · quality %s" % (
                pl.get("total-buffers", 0), pl.get("total-rebuffers", 0),
                "%.2f Mbps" % (pl["video-format-bitrate"] / 1e6) if pl.get("video-format-bitrate") else "-",
                "%.0f kbps" % (pl["audio-format-bitrate"] / 1e3) if pl.get("audio-format-bitrate") else "-",
                e(pl.get("video-quality", "-"))) + ("" if any(pl.values()) else
                                                 " — nothing played: only the playlist was fetched (%s per URL)" % (
                                                     size(b / good)) if good else " — nothing played or read"))
    for t in {r["test"].split("-")[0] for r in summary if r["level"] == "client"} - set(seen):  # L3 / ping
        rs = [r for r in summary if r["level"] == "client" and r["test"].split("-")[0] == t]
        sets = [(num(r.get("dl set Mbps")) or 0, num(r.get("ul set Mbps")) or 0) for r in rs]
        if any(d or u for d, u in sets):
            d, u = max(x[0] for x in sets), max(x[1] for x in sets)
            out.setdefault(t, []).append("<b>Rate set</b> per client: %s%s · %d clients" % (
                "dl %.2f Mbps" % d if d else "", " · ul %.2f Mbps" % u if u else "", len(rs)))
    return out


def qos_section(combined, ts):
    """qos suite: realtime download per access category over time (client side rx, summed over the clients), for the
    one qos chart. None without qos."""
    ac_of = lambda name: (re.search(r"_qos-(VO|VI|BE|BK)", name or "") or [None, None])[1]  # noqa: E731
    idx = {x: i for i, x in enumerate(ts)}
    dl = {}
    for r in combined:
        for k, name in r.items():
            ac = ac_of(name) if k.endswith(".endpoint") else None
            if ac and r["timestamp"] in idx:
                v = num(r.get(k[:-len(".endpoint")] + ".l3.a.rx rate (last)")) or 0
                dl.setdefault(ac, [0.0] * len(ts))[idx[r["timestamp"]]] += v / 1e6
    if not dl:
        return None
    acs = [ac for ac in ACS if ac in dl]
    return {"acs": acs, "dl": {ac: [round(v, 3) for v in dl[ac]] for ac in acs}}


TEMPLATE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Candela Report</title>
<style>
:root {{ color-scheme: light; --page:#f9f9f7; --surface:#fcfcfb; --ink:#0b0b0b; --ink2:#52514e; --muted:#898781;
  --grid:#e1e0d9; --axis:#c3c2b7; --ring:rgba(11,11,11,.10); --s1:#2a78d6; --good:#0ca30c; --good-ink:#006300;
  --crit:#d03b3b; --wash:rgba(11,11,11,.04); --ac1:#2a78d6; --ac2:#eb6834; --ac3:#1baf7a; --ac4:#eda100; }}
@media (prefers-color-scheme: dark) {{ :root:not([data-theme="light"]) {{ color-scheme: dark; --page:#0d0d0d;
  --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7; --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10);
  --s1:#3987e5; --good-ink:#0ca30c; --wash:rgba(255,255,255,.05); --ac1:#3987e5; --ac2:#d95926; --ac3:#199e70;
  --ac4:#c98500; }} }}
:root[data-theme="dark"] {{ color-scheme: dark; --page:#0d0d0d; --surface:#1a1a19; --ink:#f0efec; --ink2:#c3c2b7;
  --grid:#2c2c2a; --axis:#383835; --ring:rgba(255,255,255,.10); --s1:#3987e5; --good-ink:#0ca30c;
  --wash:rgba(255,255,255,.05); --ac1:#3987e5; --ac2:#d95926; --ac3:#199e70; --ac4:#c98500; }}
* {{ box-sizing:border-box; }}
body {{ margin:0; background:var(--page); color:var(--ink); font:14px/1.45 system-ui,-apple-system,"Segoe UI",sans-serif; }}
main {{ max-width:1400px; margin:0 auto; padding:32px 16px 48px; }}
h1 {{ font-size:22px; margin:0 0 4px; font-weight:650; }} header p {{ margin:0; color:var(--ink2); }}
.card {{ background:var(--surface); border:1px solid var(--ring); border-radius:12px; }} .pad {{ padding:14px 18px; }}
.tiles {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(190px,1fr)); gap:12px; margin:24px 0; }}
.tile {{ padding:16px 18px; }} .tile .k {{ color:var(--ink2); font-size:12px; text-transform:uppercase; letter-spacing:.06em; }}
.tile .v {{ font-size:28px; font-weight:650; margin-top:6px; }} .tile .d {{ color:var(--ink2); font-size:13px; }}
.v.good {{ color:var(--good-ink); }} .v.crit {{ color:var(--crit); }}
h2 {{ font-size:15px; margin:30px 0 10px; font-weight:650; }} h2 small {{ color:var(--muted); font-weight:400; margin-left:8px; font-size:13px; }}
.tw {{ overflow-x:auto; }} table {{ width:100%; border-collapse:collapse; font-variant-numeric:tabular-nums; }}
th, td {{ text-align:left; padding:8px 10px; border-bottom:1px solid var(--grid); vertical-align:top; }}
thead th {{ font-size:11.5px; color:var(--ink2); font-weight:600; text-transform:uppercase; letter-spacing:.05em; white-space:nowrap; }}
tbody tr:last-child td {{ border-bottom:0; }} .num {{ white-space:nowrap; }} td.t {{ white-space:nowrap; }}
.sub {{ color:var(--ink2); font-size:12px; }} .na, .muted {{ color:var(--muted); }}
.st {{ white-space:nowrap; font-size:12.5px; font-weight:650; }}
.st.good {{ color:var(--good-ink); }} .st.crit {{ color:var(--crit); }}
.bar {{ height:8px; background:var(--wash); border-radius:4px; min-width:140px; }}
.bar span {{ display:block; height:8px; border-radius:4px; background:var(--s1); }}
.rule {{ margin-top:8px !important; font-size:13px; }}
.notice {{ margin-top:12px !important; padding:10px 14px; border-radius:8px; font-size:13.5px;
  border:1px solid var(--crit); background:var(--wash); color:var(--ink); }}
.ev {{ margin:0; padding-left:18px; columns:2 420px; }} .ev li {{ margin-bottom:8px; font-size:12.5px; break-inside:avoid; }}
.charts {{ display:flex; flex-direction:column; gap:14px; }}
.suite-graph {{ min-width:0; }}
.chart {{ padding:12px 12px 6px; position:relative; }} .chart h3 {{ margin:0; font-size:13px; }}
.chart .peak {{ color:var(--ink2); font-size:12px; margin:2px 0 6px; }} .chart svg {{ width:100%; display:block; overflow:visible; }}
.tip {{ position:absolute; pointer-events:none; background:var(--surface); border:1px solid var(--ring); border-radius:8px;
  padding:5px 8px; font-size:12px; white-space:nowrap; opacity:0; box-shadow:0 4px 14px rgba(0,0,0,.12); }}
.chart h3 .ac {{ font-weight:500; color:var(--ink2); margin-left:6px; }}
.sw {{ display:inline-block; width:10px; height:10px; border-radius:3px; margin-right:6px; vertical-align:-1px; }}
.chart .info {{ border-top:1px solid var(--grid); margin-top:8px; padding-top:8px; font-size:12.5px; color:var(--ink2); line-height:1.7; }}
.chart .info b {{ color:var(--ink); font-weight:600; }} .chart .info code {{ font:12px ui-monospace,Menlo,monospace; color:var(--ink); word-break:break-all; }}
.ext-grid {{ display:grid; grid-template-columns:repeat(auto-fit,minmax(420px,1fr)); gap:12px; }}
.ext-h {{ font-size:13px; margin:0 0 4px; font-weight:600; }} .ext-svg {{ width:100%; height:auto; }}
.ext-g {{ stroke:var(--grid); stroke-width:1; }} .ext-t {{ fill:var(--ink2); font-size:10px; }}
.legend {{ display:flex; flex-wrap:wrap; gap:4px 14px; font-size:12px; color:var(--ink2); margin:2px 0 6px; }}
.rc {{ padding:12px 16px 8px; position:relative; --rc-name:170px; --rc-badge:64px; }}
.rc-row {{ display:grid; gap:14px; align-items:center; min-height:26px; border-bottom:1px solid var(--grid); }}
.rc-row:last-child {{ border-bottom:0; }} .rc-row[data-tip]:hover {{ background:var(--wash); }}
.rc-head {{ border-bottom:0; align-items:end; padding-bottom:2px; }}
.rc-n {{ display:flex; flex-direction:column; line-height:1.15; overflow:hidden; white-space:nowrap; text-overflow:ellipsis; font-size:12.5px; }}
.rc-n .sub {{ font-size:11px; overflow:hidden; text-overflow:ellipsis; }}
.rc-trk {{ position:relative; height:26px; }}
.rc-g {{ position:absolute; top:0; bottom:0; width:1px; background:var(--grid); }}
.rc-ax {{ position:relative; height:16px; font-size:11px; color:var(--muted); }}
.rc-ax span {{ position:absolute; transform:translateX(-50%); white-space:nowrap; }}
.rc-ax span:first-child {{ transform:none; }} .rc-ax span:last-child {{ transform:translateX(-100%); }}
.rc-axl {{ font-size:11px; color:var(--ink2); margin-bottom:2px; }}
.rc-bar {{ position:absolute; left:0; top:9px; height:8px; background:var(--s1); border-radius:0 4px 4px 0; }}
.rc-thr {{ position:absolute; top:4px; bottom:4px; width:2px; margin-left:-1px; background:var(--ink2); border-radius:1px; }}
.rc-rng {{ position:absolute; top:12px; height:2px; background:var(--axis); border-radius:1px; }}
.rc-dot, .rc-ring {{ position:absolute; top:9px; width:8px; height:8px; margin-left:-4px; border-radius:50%;
  box-shadow:0 0 0 2px var(--surface); }}
.rc-dot {{ background:var(--s1); }} .rc-ring {{ background:var(--surface); border:2px solid var(--ac2); box-sizing:border-box; }}
.rc-key {{ position:relative; display:inline-block; top:0; margin:0 6px 0 0; vertical-align:-1px; }}
.rc-miss {{ display:block; font-size:11px; color:var(--ink2); line-height:1.1; white-space:nowrap; }}
.rc-none {{ position:absolute; left:0; top:5px; font-size:11.5px; color:var(--muted); }}
.mob-grid {{ display:grid; grid-template-columns:repeat(auto-fill,minmax(440px,1fr)); gap:12px; margin-top:12px; }}
@media (max-width:640px) {{ .mob-grid {{ grid-template-columns:1fr; }} }}
details.tv {{ margin-top:8px; }} details.tv summary {{ cursor:pointer; color:var(--ink2); font-size:12.5px; padding:6px 2px; }}
.tv tbody th {{ white-space:nowrap; font-weight:600; }}
@media (max-width:640px) {{ .rc {{ --rc-name:88px; --rc-badge:58px; padding:10px 10px 6px; }} .rc-row {{ gap:8px; }}
  .rc-n .sub {{ display:none; }} .rc-ax span:not(:first-child):not(:last-child) {{ display:none; }}
  .rc .st {{ font-size:10.5px; }} .rc-miss {{ font-size:10px; }} }}
footer {{ margin-top:30px; color:var(--ink2); font-size:12.5px; }}
footer code {{ display:block; margin-top:6px; padding:10px 12px; background:var(--surface); border:1px solid var(--ring);
  border-radius:8px; white-space:pre-wrap; word-break:break-all; color:var(--ink); font:12px/1.5 ui-monospace,Menlo,monospace; }}
{robot_css}
</style></head><body><main>
<header><h1>{title}</h1>
<p>LANforge {mgr} · {dur} · {samples} samples (every {gap} on average) · <span class="muted">{folder}</span></p>
<p class="rule"><b>Success threshold {need}%</b> (--pass_pct). L4 measures bytes delivered and the share of successful URLs when counted.
Average L4 rate is transferred bytes over elapsed sample time. An explicit minimum rate applies when configured.
L3 = rate received vs rate set
(per direction, the worse counts) · ping = replies vs pings sent over the whole run, capped by the time it was running ·
Generic commands = seconds with live data · port_reset = back with an IP after every reset</p>
{notice}</header>
<section class="tiles">
 <div class="card tile"><div class="k">Overall success</div><div class="v {rcls}">{overall}</div><div class="d">Across {total_results} client-suite results</div></div>
 <div class="card tile"><div class="k">Clients</div><div class="v">{n_clients}</div><div class="d">{n_virtual} virtual · {n_real} real · {ssids}</div></div>
 <div class="card tile"><div class="k">Suites</div><div class="v">{n_tests}</div><div class="d">all at the same time</div></div>
 <div class="card tile"><div class="k">Connection events</div><div class="v">{moves_n}</div><div class="d">{moves}</div></div>
</section>
<h2>Suites<small>share of clients meeting the threshold on every endpoint in the suite</small></h2>
<div class="card tw"><table><thead><tr><th>Suite</th><th>Clients</th><th></th><th>Success</th></tr></thead>
<tbody>{suite_rows}</tbody></table></div>
<h2>Clients<small>dl / ul = total realtime rate over all its L3 + L4 endpoints (Mbps) · cell % = success · hover a cell for its basis</small></h2>
<div class="card tw"><table><thead><tr><th>Client</th><th>DL Mbps</th><th>UL Mbps</th><th>Down / phantom</th><th>Moves</th><th>RTT ms</th><th>RSSI dBm</th><th>Drop rx / tx</th><th>State</th>{head}</tr></thead>
<tbody>
{body}
</tbody></table></div>
{robot}
{segments}
{events}
<h2>Download rate per suite<small>client side, summed over its clients · Mbps over clock time · what each suite fetched underneath</small></h2>
<div class="charts">{charts}</div>
<footer>Files: {files} · report generated {generated}<code>{cmd}</code></footer>
</main>
<script>
const D = {data}, NS = "http://www.w3.org/2000/svg";
const el = (t, a, p) => {{ const n = document.createElementNS(NS, t); for (const k in a) n.setAttribute(k, a[k]); if (p) p.appendChild(n); return n; }};
const nice = m => {{ if (m <= 0) return 1; const p = Math.pow(10, Math.floor(Math.log10(m))), f = m / p; return (f <= 1 ? 1 : f <= 2 ? 2 : f <= 5 ? 5 : 10) * p; }};
const fmt = v => v >= 100 ? v.toFixed(0) : v >= 10 ? v.toFixed(1) : v.toFixed(2);
const pad = n => String(n).padStart(2, "0");
const t0 = D.t0 ? new Date(D.t0.replace(" ", "T")) : null;
const clock = s => {{ if (!t0) return s + " s"; const d = new Date(t0.getTime() + s * 1000); return `${{pad(d.getHours())}}:${{pad(d.getMinutes())}}:${{pad(d.getSeconds())}}`; }};
const tickStep = xmax => {{ for (const st of [5, 10, 15, 30, 60, 120, 300, 600, 900, 1800, 3600, 7200]) if (st >= xmax / 8) return st; return 14400; }};
// one full-width chart: lines [{{name, color, ys}}] over D.secs, x axis = clock time, details (info) underneath
function chart(card, title, tag, lines, info, measuredAverage) {{
  card.innerHTML = "";
  const xs = D.secs, xmax = Math.max(...xs) || 1, peak = Math.max(0, ...lines.flatMap(l => l.ys));
  const head = document.createElement("div");
  head.innerHTML = `<h3>${{title}}${{tag || ""}}</h3>` + (lines.length === 1
    ? `<div class="peak">${{measuredAverage == null
      ? "avg " + fmt(lines[0].ys.reduce((a, b) => a + b, 0) / lines[0].ys.length)
      : "avg from bytes and elapsed time " + measuredAverage.toFixed(3)}} · sampled peak ${{fmt(peak)}} Mbps · summed over its clients</div>`
    : `<div class="peak">per access category · summed over the clients · Mbps</div><div class="legend">${{lines.map(l => `<span><span class="sw" style="background:${{l.color}}"></span>${{l.name}}</span>`).join("")}}</div>`);
  card.appendChild(head);
  const W = Math.max(320, card.clientWidth - 24), H = 220, L = 40, R = lines.length > 1 ? 30 : 12, T = 8, B = 24;
  const top = nice(peak || 0.001);
  const svg = el("svg", {{viewBox: `0 0 ${{W}} ${{H}}`, role: "img", "aria-label": `${{title}} download over time, Mbps`}}, card);
  svg.style.height = H + "px";
  const X = s => L + (W - L - R) * s / xmax, Y = v => T + (H - T - B) * (1 - v / top);
  for (const f of [0, .25, .5, .75, 1]) {{
    el("line", {{x1: L, x2: W - R, y1: Y(top * f), y2: Y(top * f), stroke: f ? "var(--grid)" : "var(--axis)", "stroke-width": 1}}, svg);
    el("text", {{x: L - 6, y: Y(top * f) + 4, "text-anchor": "end", "font-size": 10, fill: "var(--muted)"}}, svg).textContent = +(top * f).toPrecision(3);
  }}
  const step = tickStep(xmax);
  for (let s = 0; s <= xmax; s += step) {{
    el("line", {{x1: X(s), x2: X(s), y1: H - B, y2: H - B + 4, stroke: "var(--axis)", "stroke-width": 1}}, svg);
    if (X(s) < W - R - 30 || s === 0)
      el("text", {{x: X(s), y: H - B + 16, "text-anchor": s ? "middle" : "start", "font-size": 10, fill: "var(--muted)"}}, svg).textContent = clock(s);
  }}
  el("text", {{x: W - R, y: H - B + 16, "text-anchor": "end", "font-size": 10, fill: "var(--muted)"}}, svg).textContent = clock(xmax);
  for (const l of lines) {{
    el("polyline", {{points: xs.map((s, i) => `${{X(s)}},${{Y(l.ys[i])}}`).join(" "), fill: "none", stroke: l.color, "stroke-width": 2, "stroke-linejoin": "round"}}, svg);
    if (lines.length === 1) xs.forEach((s, i) => el("circle", {{cx: X(s), cy: Y(l.ys[i]), r: 2.5, fill: l.color}}, svg));
  }}
  if (lines.length > 1) {{
    const ends = lines.map(l => ({{n: l.name, y: Y(l.ys[l.ys.length - 1]) + 4}})).sort((a, b) => a.y - b.y);
    ends.forEach((p, k) => {{ if (k && p.y - ends[k - 1].y < 11) p.y = ends[k - 1].y + 11; }});  // labels never overlap
    for (const p of ends) el("text", {{x: W - R + 4, y: p.y, "font-size": 10, fill: "var(--ink2)"}}, svg).textContent = p.n;
  }}
  const guide = el("line", {{y1: T, y2: H - B, stroke: "var(--axis)", "stroke-width": 1, opacity: 0}}, svg);
  const dots = lines.map(l => el("circle", {{r: 4, fill: l.color, stroke: "var(--surface)", "stroke-width": 2, opacity: 0}}, svg));
  const tip = document.createElement("div"); tip.className = "tip"; card.appendChild(tip);
  const hit = el("rect", {{x: L, y: 0, width: W - L - R, height: H - B, fill: "transparent"}}, svg);
  hit.addEventListener("pointermove", ev => {{
    const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * W / r.width;
    let i = 0; xs.forEach((s, j) => {{ if (Math.abs(X(s) - sx) < Math.abs(X(xs[i]) - sx)) i = j; }});
    guide.setAttribute("x1", X(xs[i])); guide.setAttribute("x2", X(xs[i])); guide.setAttribute("opacity", 1);
    dots.forEach((d, k) => {{ d.setAttribute("cx", X(xs[i])); d.setAttribute("cy", Y(lines[k].ys[i])); d.setAttribute("opacity", 1); }});
    tip.innerHTML = `<b>${{clock(xs[i])}}</b> <span class="muted">+${{xs[i]}} s</span><br>` + lines.map(l =>
      (lines.length > 1 ? `<span class="sw" style="background:${{l.color}}"></span>${{l.name}} ` : "") + `<b>${{fmt(l.ys[i])}}</b> Mbps`).join("<br>");
    tip.style.left = Math.min(X(xs[i]) * r.width / W + 14, card.clientWidth - tip.offsetWidth - 6) + "px";
    tip.style.top = (head.offsetHeight + 16) + "px"; tip.style.opacity = 1;
  }});
  hit.addEventListener("pointerleave", () => {{ tip.style.opacity = 0; guide.setAttribute("opacity", 0); dots.forEach(d => d.setAttribute("opacity", 0)); }});
  if (info && info.length) {{ const d = document.createElement("div"); d.className = "info"; d.innerHTML = info.join("<br>"); card.appendChild(d); }}
}}
const draws = [];
for (const [test, ys] of Object.entries(D.series)) {{
  // multicast runs in one access category: shown beside its name (swatch in that AC's colour)
  const ac = test === "mcast" && D.mcast_tos ? D.mcast_tos : "", k = ["VO", "VI", "BE", "BK"].indexOf(ac.slice(0, 2));
  const tag = ac ? ` <span class="ac">${{k >= 0 ? `<span class="sw" style="background:var(--ac${{k + 1}})"></span>` : ""}}ToS ${{ac}}</span>` : "";
  const c = document.getElementById("suite-chart-" + test);
  draws.push(() => chart(c, test, tag, [{{name: test, color: "var(--s1)", ys}}], D.info[test], D.l4_averages[test]));
}}
if (D.qos) {{
  const c = document.getElementById("suite-chart-qos");
  const lines = D.qos.acs.map(ac => ({{name: ac, color: `var(--ac${{["VO", "VI", "BE", "BK"].indexOf(ac) + 1}})`, ys: D.qos.dl[ac]}}));
  draws.push(() => chart(c, "qos · download", "", lines, D.info.qos));
}}
// ---- mobility: "at what signal" + one timeline per client (RSSI by BSSID, events, attenuation / robot below) ----
if (D.mob && Object.keys(D.mob.clients).length) {{
  const M = D.mob, BC = i => i < 0 ? "var(--muted)" : i < 4 ? `var(--ac${{i + 1}})` : "var(--ink2)";
  // events: own shapes + neutral / status colours (the categorical hues belong to the BSSIDs)
  const EV = {{"bssid change": "var(--ink)", "disconnect": "var(--crit)", "reconnect": "var(--good)"}};
  const clk = sec => {{ const d = new Date((M.t0s + sec) * 1000); return d.toTimeString().slice(0, 8); }};
  const sym = (g, type, x, y, col, hollow) => {{  // ◆ BSSID change, ✕-ish square for disconnect, ● reconnect
    const a = {{fill: hollow ? "var(--surface)" : col, stroke: hollow ? col : "var(--surface)", "stroke-width": 2}};
    if (type === "bssid change") return el("path", Object.assign({{d: `M${{x}} ${{y - 6}}l6 6-6 6-6-6z`}}, a), g);
    if (type === "disconnect") return el("rect", Object.assign({{x: x - 5, y: y - 5, width: 10, height: 10, rx: 2}}, a), g);
    return el("circle", Object.assign({{cx: x, cy: y, r: 5}}, a), g);
  }};
  const evs = Object.values(M.clients).flatMap(v => v.events.map(ev => Object.assign({{c: v.label}}, ev)));
  const legendHTML = `<div class="legend">` + Object.keys(EV).map(k => `<span><svg width="14" height="14" style="vertical-align:-2px;margin-right:5px">` +
     (k === "bssid change" ? `<path d="M7 1l6 6-6 6-6-6z" fill="${{EV[k]}}"/>` : k === "disconnect" ? `<rect x="2" y="2" width="10" height="10" rx="2" fill="${{EV[k]}}"/>` : `<circle cx="7" cy="7" r="5" fill="${{EV[k]}}"/>`) +
     `</svg>${{k}}</span>`).join("") + `<span><svg width="14" height="14" style="vertical-align:-2px;margin-right:5px"><circle cx="7" cy="7" r="4.5" fill="none" stroke="var(--ink2)" stroke-width="2"/></svg>hollow = during a port reset</span></div>`;
  const tipOf = ev => `<b>${{ev.c}}</b> · ${{ev.type}}${{ev.after_drop ? " after a drop" : ""}}${{ev.reset ? " (port reset)" : ""}} · ${{clk(ev.sec)}}<br>RSSI before <b>${{ev.rssi ?? "—"}} dBm</b>` +
     (ev.rssi_after != null ? ` · after ${{ev.rssi_after}} dBm` : "") + `<br>${{ev.from || "—"}}${{ev.to ? " &rarr; " + ev.to : ""}}` + (ev.where ? `<br>${{ev.where}}` : "");
  const hover = (card, svg, items) => {{  // items: [(x, y, html)] in svg px; nearest within 24 px
    const tip = document.createElement("div"); tip.className = "tip"; card.appendChild(tip);
    svg.addEventListener("pointermove", ev => {{
      const r = svg.getBoundingClientRect(), sx = (ev.clientX - r.left) * svg.viewBox.baseVal.width / r.width,
            sy = (ev.clientY - r.top) * svg.viewBox.baseVal.height / r.height;
      let best = null, bd = 24 * 24; items.forEach(it => {{ const d = (it.x - sx) ** 2 + (it.y - sy) ** 2; if (d < bd) {{ bd = d; best = it; }} }});
      if (!best) return void (tip.style.opacity = 0);
      const c = card.getBoundingClientRect(); tip.innerHTML = best.html;
      tip.style.left = Math.max(6, Math.min(ev.clientX - c.left + 14, card.clientWidth - tip.offsetWidth - 6)) + "px";
      tip.style.top = (ev.clientY - c.top + 14) + "px"; tip.style.opacity = 1;
    }});
    svg.addEventListener("pointerleave", () => tip.style.opacity = 0);
  }};
  const dbTop = v => Math.max(10, Math.ceil(v * 1.05 / 10) * 10);  // dB axis: next 10 above the highest level
  const yTicks = (lo, hi, step) => {{ const t = []; for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) t.push(v); return t; }};
  // 1) at what signal: x = RSSI before the event; y = attenuation (steps / hops) or one lane per event type
  const at = document.getElementById("mob-at");
  const drawAt = () => {{
    at.innerHTML = `<h3>At what signal</h3><div class="peak">each event at the RSSI the client had just before it` +
      (M.mode === "attenuation" || M.mode === "hops" ? " · y = attenuation dB" : " · one row per event type") + ` · hover for details</div>` + legendHTML;
    const W = Math.max(320, at.clientWidth - 24), lanes = Object.keys(EV), useDb = M.mode === "attenuation" || M.mode === "hops";
    const H = useDb ? 260 : 150, L = 56, R = 12, T = 10, B = 34;
    const svg = el("svg", {{viewBox: `0 0 ${{W}} ${{H}}`, role: "img", "aria-label": "events by RSSI"}}, at);
    const rs = evs.map(e => e.rssi).filter(v => v != null), lo = Math.floor((Math.min(...rs, -40) - 5) / 10) * 10, hi = Math.min(0, Math.ceil((Math.max(...rs, -20) + 5) / 10) * 10);
    const X = v => L + (v - lo) / (hi - lo) * (W - L - R);
    const dbOf = e => M.mode === "hops" ? Math.max(...Object.values(Object.fromEntries((e.where || "").split(" ").map(p => p.split("=")).filter(p => p.length === 2).map(([k, v]) => [k, +v]))), 0) : (e.db ?? 0);
    const dbs = useDb ? evs.map(dbOf) : [], dmax = useDb ? dbTop(Math.max(...dbs, 1)) : 1;
    const Y = useDb ? (v => T + (1 - v / dmax) * (H - T - B)) : (type => T + (lanes.indexOf(type) + .5) * (H - T - B) / lanes.length);
    yTicks(lo, hi, 10).forEach(v => {{ el("line", {{x1: X(v), x2: X(v), y1: T, y2: H - B, stroke: "var(--grid)"}}, svg);
      el("text", {{x: X(v), y: H - B + 16, "text-anchor": "middle", "font-size": 11, fill: "var(--muted)"}}, svg).textContent = v; }});
    el("text", {{x: W - R, y: H - 4, "text-anchor": "end", "font-size": 11, fill: "var(--ink2)"}}, svg).textContent = "RSSI before the event, dBm (stronger →)";
    if (useDb) [0, .25, .5, .75, 1].forEach(f => {{ const v = dmax * f; el("line", {{x1: L, x2: W - R, y1: Y(v), y2: Y(v), stroke: "var(--grid)"}}, svg);
      el("text", {{x: L - 8, y: Y(v) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--muted)"}}, svg).textContent = `${{+v.toFixed(1)}} dB`; }});
    else lanes.forEach(k => el("text", {{x: L - 8, y: Y(k) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--ink2)"}}, svg).textContent = k.replace("bssid change", "BSSID chg"));
    const items = [];
    evs.filter(e => e.rssi != null).forEach((e, i) => {{
      const jit = useDb ? 0 : ((i * 37) % 13 - 6);  // small fixed offset so equal values stay visible
      const x = X(e.rssi), y = (useDb ? Y(dbOf(e)) : Y(e.type)) + jit;
      sym(svg, e.type, x, y, EV[e.type], e.reset); items.push({{x, y, html: tipOf(e)}});
    }});
    hover(at, svg, items);
  }};
  draws.push(drawAt);
  // 2) one timeline per client: clients with a BSSID change first, then the most events; at most 24
  const tl = document.getElementById("mob-tl");
  const order = Object.entries(M.clients).sort((a, b) => (b[1].events.some(e => e.type === "bssid change") - a[1].events.some(e => e.type === "bssid change")) || (b[1].events.length - a[1].events.length)).slice(0, 24);
  order.forEach(([c, v]) => {{
    const group = document.createElement("div"); group.className = "suite-graph"; tl.appendChild(group);
    const card = document.createElement("div"); card.className = "card chart"; group.appendChild(card);
    group.insertAdjacentHTML("beforeend", v.table);
    draws.push(() => {{
      const used = [...new Set(v.samples.map(s => s[2]).filter(i => i >= 0))];
      card.innerHTML = `<h3>${{v.label}}</h3><div class="legend">` + used.map(i => `<span><span class="sw" style="background:${{BC(i)}}"></span>${{M.bssids[i]}}</span>`).join("") + `</div>`;
      const pos = M.mode !== "none", W = Math.max(300, card.clientWidth - 24), L = 44, R = 10, T = 12, H1 = 120, H2 = pos ? 56 : 0, G = 30, B = 22, H = T + H1 + (pos ? G + H2 : 0) + B;
      const svg = el("svg", {{viewBox: `0 0 ${{W}} ${{H}}`, role: "img", "aria-label": `${{c}} RSSI over time`}}, card);
      const xs = v.samples.map(s => s[0]), x0 = Math.min(...xs), x1 = Math.max(...xs, x0 + 1), X = t => L + (t - x0) / (x1 - x0) * (W - L - R);
      const rs = v.samples.map(s => s[1]).filter(r => r != null), lo = Math.floor((Math.min(...rs, -40) - 5) / 10) * 10, hi = Math.min(0, Math.ceil((Math.max(...rs, -20) + 5) / 10) * 10);
      const Y = r => T + (hi - r) / (hi - lo) * H1;
      yTicks(lo, hi, (hi - lo) > 40 ? 20 : 10).forEach(r => {{ el("line", {{x1: L, x2: W - R, y1: Y(r), y2: Y(r), stroke: "var(--grid)"}}, svg);
        el("text", {{x: L - 6, y: Y(r) + 4, "text-anchor": "end", "font-size": 11, fill: "var(--muted)"}}, svg).textContent = r; }});
      el("text", {{x: L, y: T - 2, "font-size": 11, fill: "var(--ink2)"}}, svg).textContent = "RSSI dBm";
      for (let i = 1; i < v.samples.length; i++) {{  // a segment per sample pair on the same BSSID; gaps = not connected
        const a = v.samples[i - 1], b = v.samples[i];
        if (a[1] != null && b[1] != null && a[2] === b[2]) el("line", {{x1: X(a[0]), y1: Y(a[1]), x2: X(b[0]), y2: Y(b[1]), stroke: BC(a[2]), "stroke-width": 2, "stroke-linecap": "round"}}, svg);
      }}
      v.samples.forEach(s => {{ if (s[1] != null) el("circle", {{cx: X(s[0]), cy: Y(s[1]), r: v.samples.length > 60 ? 1.6 : 2.6, fill: BC(s[2])}}, svg); }});
      const items = [];
      v.events.forEach(ev => {{
        const x = X(ev.sec); el("line", {{x1: x, x2: x, y1: T, y2: T + H1 + (pos ? G + H2 : 0), stroke: "var(--axis)", "stroke-width": 1}}, svg);
        const y = ev.rssi != null ? Y(ev.rssi) : T + 6; sym(svg, ev.type, x, y, EV[ev.type], ev.reset); items.push({{x, y, html: tipOf(Object.assign({{c: v.label}}, ev))}});
      }});
      if (pos) {{  // attenuation (dB) or robot point under the RSSI, same time axis
        const top = T + H1 + G, base = top + H2;
        if (M.mode === "robot") {{
          let start = 0; v.samples.forEach((s, i) => {{ const nxt = v.samples[i + 1]; if (!nxt || nxt[3] !== s[3]) {{
            const xa = X(v.samples[start][0]), xb = X(s[0]); el("rect", {{x: xa, y: top + 18, width: Math.max(1, xb - xa - 2), height: 10, rx: 3, fill: "var(--wash)", stroke: "var(--axis)"}}, svg);
            if (xb - xa > 40) el("text", {{x: xa + 4, y: top + 14, "font-size": 10.5, fill: "var(--ink2)"}}, svg).textContent = String(s[3]).split(" (")[0];
            start = i + 1; }} }});
          el("text", {{x: L - 6, y: top + 27, "text-anchor": "end", "font-size": 11, fill: "var(--muted)"}}, svg).textContent = "robot";
        }} else {{
          const series = {{}};  // hop name -> [[t, dB]]; attenuation steps: one series
          v.samples.forEach(s => {{ if (M.mode === "attenuation") (series["atten"] = series["atten"] || []).push([s[0], s[4] ?? 0]);
            else String(s[3]).split(" ").map(p => p.split("=")).filter(p => p.length === 2).forEach(([k, d]) => (series[k] = series[k] || []).push([s[0], +d])); }});
          const dm = dbTop(Math.max(1, ...Object.values(series).flat().map(p => p[1]))), YD = d => base - d / dm * H2;
          [0, dm].forEach(d => {{ el("line", {{x1: L, x2: W - R, y1: YD(d), y2: YD(d), stroke: "var(--grid)"}}, svg);
            el("text", {{x: L - 6, y: YD(d) + 4, "text-anchor": "end", "font-size": 10.5, fill: "var(--muted)"}}, svg).textContent = `${{d}} dB`; }});
          const greys = ["var(--ink)", "var(--ink2)", "var(--muted)", "var(--axis)"];
          Object.entries(series).forEach(([k, ps], j) => {{
            let d = ""; ps.forEach((p, i) => d += (i ? `H${{X(p[0])}}V${{YD(p[1])}}` : `M${{X(p[0])}} ${{YD(p[1])}}`));
            el("path", {{d, fill: "none", stroke: greys[j % 4], "stroke-width": 1.5}}, svg);
            const lastp = ps[ps.length - 1]; if (Object.keys(series).length > 1) el("text", {{x: W - R, y: YD(lastp[1]) - 3, "text-anchor": "end", "font-size": 10.5, fill: "var(--ink2)"}}, svg).textContent = k;
          }});
          el("text", {{x: L, y: top - 2, "font-size": 11, fill: "var(--ink2)"}}, svg).textContent = M.mode === "hops" ? "attenuation per hop" : "attenuation";
        }}
      }}
      [x0, (x0 + x1) / 2, x1].forEach((t, i) => el("text", {{x: X(t), y: H - 6, "text-anchor": ["start", "middle", "end"][i], "font-size": 11, fill: "var(--muted)"}}, svg).textContent = clk(t));
      v.samples.forEach(s => {{ if (s[1] != null) items.push({{x: X(s[0]), y: Y(s[1]), html: `<b>${{v.label}}</b> · ${{clk(s[0])}}<br>RSSI <b>${{s[1]}} dBm</b> · ${{M.bssids[s[2]] || ""}}` + (s[3] ? `<br>${{s[3]}}` : "")}}); }});
      hover(card, svg, items);
    }});
  }});
  if (Object.keys(M.clients).length > order.length) {{ const n = document.createElement("p"); n.className = "sub"; n.textContent = `${{Object.keys(M.clients).length - order.length}} more clients with events: see the table view`; tl.after(n); }}
}}
document.querySelectorAll(".rc").forEach(card => {{
  const tip = document.createElement("div"); tip.className = "tip"; card.appendChild(tip);
  card.querySelectorAll("[data-tip]").forEach(row => {{
    row.addEventListener("pointermove", ev => {{
      const r = card.getBoundingClientRect(); tip.innerHTML = row.dataset.tip;
      tip.style.left = Math.max(6, Math.min(ev.clientX - r.left + 14, card.clientWidth - tip.offsetWidth - 6)) + "px";
      tip.style.top = (ev.clientY - r.top + 14) + "px"; tip.style.opacity = 1;
    }});
    row.addEventListener("pointerleave", () => tip.style.opacity = 0);
  }});
}});
draws.forEach(f => f());
let resized; window.addEventListener("resize", () => {{ clearTimeout(resized); resized = setTimeout(() => draws.forEach(f => f()), 150); }});
</script><script>{robot_js}</script>
</body></html>
"""

def build_compare(run, summs, details=None):
    """--atten_steps: one page comparing the attenuation levels of a run (report_atten_compare.html): per-suite
    clients passing at each level (dumbbell chart + table with the change), RF / throughput per level, results by
    radio chipset, and per-client deltas (RSSI, download, suites passed)."""
    e = html.escape
    lv = []
    names = {}
    for summ in summs:
        stem = summ[:-len("_summary.csv")]
        names.update(client_names(stem))
        db = float(re.search(r"_atten([\d.]+)dB$", stem).group(1))
        summary = rows(summ)
        try:
            radios = json.load(open(stem + "_run.json")).get("radios") or {}
        except (OSError, ValueError):
            radios = {}
        suites, per_client = OrderedDict(), {}
        tx_ports = {(r["client"], r["test"].split("-")[0]) for r in summary
                    if r["level"] == "endpoint" and r["test"].endswith("-tx")}  # the mcast sender is not a client
        for r in summary:
            if r["level"] == "client" and r.get("result") in ("PASS", "FAIL"):
                t = r["test"].split("-")[0]
                if (r["client"], t) in tx_ports:
                    continue
                suites.setdefault(t, {}).setdefault(r["client"], []).append(r["result"] == "PASS")
        totals = {r["client"]: r for r in summary if r.get("level") == "client-total"}
        for t, by in suites.items():
            for c, oks in by.items():
                per_client.setdefault(c, [0, 0])
                per_client[c][0] += all(oks)
                per_client[c][1] += 1
        vals = lambda k: [num(r.get(k)) for r in totals.values() if num(r.get(k)) is not None]  # noqa: E731
        med = lambda xs: statistics.median(xs) if xs else None  # noqa: E731
        lv.append({"db": db, "suites": {t: (sum(all(v) for v in by.values()), len(by)) for t, by in suites.items()},
                   "clients": per_client, "totals": totals, "radios": radios,
                   "samples": len({r["timestamp"] for r in rows(stem + ".csv")}),
                   "rssi": med(vals("rssi avg dBm")), "dl": sum(vals("dl avg Mbps")), "dl_med": med(vals("dl avg Mbps")),
                   "rtt": med(vals("rtt avg ms")), "disc": int(sum(vals("disconnects")))})
    lv.sort(key=lambda x: x["db"])
    tests = [t for t in ORDER if any(t in x["suites"] for x in lv)] + sorted(
        {t for x in lv for t in x["suites"]} - set(ORDER))
    pct = lambda x, t: 100.0 * x["suites"][t][0] / x["suites"][t][1] if x["suites"].get(t, (0, 0))[1] else None  # noqa
    col = lambda i: "var(--ac%d)" % (i % 4 + 1)  # noqa: E731  levels in the fixed categorical order
    fmt = lambda v, f="%.1f": f % v if v is not None else "—"  # noqa: E731
    head = "".join('<th class="num"><span class="sw" style="background:%s"></span>%g dB</th>' % (col(i), x["db"])
                   for i, x in enumerate(lv))
    suite_rows = "".join(
        "<tr><td><b>%s</b></td>%s<td class=\"num\">%s</td></tr>" % (
            e(t), "".join('<td class="num">%s</td>' % percent_text(pct(x, t)) for x in lv),
            fmt(pct(lv[-1], t) - pct(lv[0], t), "%+.0f pts") if pct(lv[-1], t) is not None and pct(lv[0], t) is not None
            else "—") for t in tests)
    rf = [("Samples", lambda x: "%d" % x["samples"]), ("Median RSSI", lambda x: fmt(x["rssi"], "%.0f dBm")),
          ("Total download", lambda x: fmt(x["dl"], "%.1f Mbps")), ("Median download / client",
                                                                     lambda x: fmt(x["dl_med"], "%.2f Mbps")),
          ("Median RTT", lambda x: fmt(x["rtt"] / 1000 if x["rtt"] else None, "%.1f s")),
          ("Disconnects", lambda x: "%d" % x["disc"])]
    rf_rows = "".join("<tr><td>%s</td>%s</tr>" % (k, "".join('<td class="num">%s</td>' % f(x) for x in lv))
                      for k, f in rf)
    chip = lambda x, c: (x["radios"].get(c, "").split(" · ")[1:] or [  # noqa: E731
        "upstream (multicast sender)" if c not in x["radios"] else "chipset unknown"])[0]
    chips = sorted({chip(x, c) for x in lv for c in x["clients"]})
    chip_rows = "".join("<tr><td>%s</td>%s</tr>" % (e(ch), "".join(
        '<td class="num">%s</td>' % percent_text(success_rate(
            sum(v[0] for c, v in x["clients"].items() if chip(x, c) == ch),
            sum(v[1] for c, v in x["clients"].items() if chip(x, c) == ch))) for x in lv)) for ch in chips)
    clients = sorted({c for x in lv for c in x["clients"]})
    def cl(x, c, k):
        return num(x["totals"].get(c, {}).get(k))
    drop = lambda c: (cl(lv[-1], c, "rssi avg dBm") or 0) - (cl(lv[0], c, "rssi avg dBm") or 0)  # noqa: E731
    client_rows = "".join(
        "<tr><td><b>%s</b><div class=\"sub\">%s</div></td>%s%s%s<td class=\"num\">%s</td></tr>" % (
            e(names.get(c, c)), e(lv[0]["radios"].get(c, "")),
            "".join('<td class="num">%s</td>' % fmt(cl(x, c, "rssi avg dBm"), "%.0f") for x in lv),
            "".join('<td class="num">%s</td>' % fmt(cl(x, c, "dl avg Mbps"), "%.2f") for x in lv),
            "".join('<td class="num">%s</td>' % percent_text(success_rate(*x["clients"].get(c, (0, 0))))
                    for x in lv),
            fmt(drop(c), "%+.0f dB")) for c in sorted(clients, key=drop))
    data = json.dumps({"labels": ["%g dB" % x["db"] for x in lv], "tests": tests,
                       "aria": "client success percentages per suite at each attenuation level",
                       "pct": [[pct(x, t) for x in lv] for t in tests]})
    css = TEMPLATE[TEMPLATE.index("<style>") + 7:TEMPLATE.index("</style>")].replace("{{", "{").replace("}}", "}")
    levels = " → ".join("%g dB" % x["db"] for x in lv)
    thin = [x for x in lv if x["samples"] < 5]
    note = ('<p class="rule"><b>Few samples:</b> %s — directions are reliable, exact numbers are not.</p>' % ", ".join(
        "%g dB has %d" % (x["db"], x["samples"]) for x in thin)) if thin else ""
    return COMPARE.format(css=css, title=e("Attenuation comparison · %s" % levels), folder=e(os.path.basename(run)),
                          note=note, head=head, suite_rows=suite_rows, rf_rows=rf_rows, chip_rows=chip_rows,
                          client_rows=client_rows, n_clients=len(clients), data=data, script=SWITCH_JS,
                          rssi_head="".join("<th class=\"num\">RSSI %g dB</th>" % x["db"] for x in lv),
                          dl_head="".join("<th class=\"num\">DL Mbps %g dB</th>" % x["db"] for x in lv),
                          pass_head="".join("<th class=\"num\">Suite success %g dB</th>" % x["db"] for x in lv),
                          links='<a href="#levels">full report of each level below</a>',
                          details=level_frames(details or []))


def level_frames(details):
    """Each level's full report inside this one file (report_frames)."""
    return report_frames([("%g dB" % db, page) for db, page in details], "Full report per level", "pick a level")


def report_frames(details, heading, hint):
    """Full reports inside this one file: a switch + an isolated frame per report (its own charts / scripts
    unchanged), sized to its content. details = [(label, page)]."""
    if not details:
        return ""
    btns = "".join('<button type="button" class="lvl%s" data-i="%d">%s</button>' % (" on" if i == 0 else "", i, e(label))
                   for i, (label, _) in enumerate(details))
    frames = "".join('<iframe class="lvlf" title="%s" data-i="%d"%s srcdoc="%s"></iframe>' % (
        e(label), i, "" if i == 0 else " hidden", html.escape(page, quote=True)) for i, (label, page) in enumerate(details))
    return '<h2 id="levels">%s<small>%s</small></h2><div class="lvls">%s</div>%s' % (e(heading), e(hint), btns, frames)


SWITCH_JS = """const NS = "http://www.w3.org/2000/svg";
const el = (t, a, p) => { const n = document.createElementNS(NS, t); for (const k in a) n.setAttribute(k, a[k]); if (p) p.appendChild(n); return n; };
const col = i => `var(--ac${i % (D.colors || 4) + 1})`;
function draw() {
  const box = document.getElementById("dumb"); box.innerHTML = "";
  const lg = document.createElement("div"); lg.className = "legend";
  lg.innerHTML = D.labels.map((l, i) => `<span><span class="sw" style="background:${col(i)}"></span>${l}</span>`).join("");
  box.appendChild(lg);
  const W = Math.max(320, box.clientWidth - 28), row = 30, L = 92, R = 16, T = 8, B = 26, H = T + B + row * D.tests.length;
  const svg = el("svg", {viewBox: `0 0 ${W} ${H}`, role: "img", "aria-label": D.aria}, box);
  svg.style.height = H + "px";
  const X = v => L + (W - L - R) * v / 100;
  for (const v of [0, 25, 50, 75, 100]) {
    el("line", {x1: X(v), x2: X(v), y1: T, y2: H - B, stroke: v ? "var(--grid)" : "var(--axis)", "stroke-width": 1}, svg);
    el("text", {x: X(v), y: H - B + 16, "text-anchor": "middle", "font-size": 10, fill: "var(--muted)"}, svg).textContent = v + "%";
  }
  const tip = document.createElement("div"); tip.className = "tip"; box.appendChild(tip);
  D.tests.forEach((t, k) => {
    const y = T + row * k + row / 2, ps = D.pct[k];
    el("text", {x: L - 10, y: y + 4, "text-anchor": "end", "font-size": 12, fill: "var(--ink)"}, svg).textContent = t;
    const have = ps.map((p, i) => [p, i]).filter(([p]) => p !== null);
    if (have.length > 1) el("line", {x1: X(Math.min(...have.map(h => h[0]))), x2: X(Math.max(...have.map(h => h[0]))), y1: y, y2: y, stroke: "var(--axis)", "stroke-width": 2}, svg);
    have.forEach(([p, i]) => el("circle", {cx: X(p), cy: y, r: 5, fill: col(i), stroke: "var(--surface)", "stroke-width": 2}, svg));
    const hit = el("rect", {x: 0, y: y - row / 2, width: W, height: row, fill: "transparent"}, svg);
    hit.addEventListener("pointermove", ev => {
      tip.innerHTML = `<b>${t}</b><br>` + D.labels.map((l, i) => `<span class="sw" style="background:${col(i)}"></span>${l} <b>${ps[i] === null ? "—" : Number(ps[i].toFixed(1)) + "%"}</b>`).join("<br>");
      const r = box.getBoundingClientRect();
      tip.style.left = Math.min(ev.clientX - r.left + 14, box.clientWidth - tip.offsetWidth - 6) + "px";
      tip.style.top = (ev.clientY - r.top + 12) + "px"; tip.style.opacity = 1;
    });
    hit.addEventListener("pointerleave", () => tip.style.opacity = 0);
  });
}
draw(); let rs; window.addEventListener("resize", () => { clearTimeout(rs); rs = setTimeout(draw, 150); });
// report switch: one embedded report at a time, each frame as tall as its page
const fit = f => { try {
  if (!f.hidden) f.style.height = (f.contentDocument.body.offsetHeight + 4) + "px";
} catch (e) {} };
document.querySelectorAll(".lvlf").forEach(f => f.addEventListener("load", () => {
  fit(f);
  f.contentDocument?.addEventListener("toggle", () => fit(f), true);
}));
document.querySelectorAll(".lvl").forEach(b => b.addEventListener("click", () => {
  document.querySelectorAll(".lvl").forEach(x => x.classList.toggle("on", x === b));
  document.querySelectorAll(".lvlf").forEach(f => { f.hidden = f.dataset.i !== b.dataset.i; if (!f.hidden) fit(f); });
}));
"""


COMPARE = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>Attenuation Comparison</title>
<style>{css}
.lvls {{ display:flex; gap:6px; margin:0 0 10px; }} .lvl {{ font:13px system-ui,sans-serif; padding:5px 12px;
  border:1px solid var(--ring); border-radius:8px; background:var(--surface); color:var(--ink2); cursor:pointer; }}
.lvl.on {{ background:var(--ink); color:var(--page); }} .lvlf {{ width:100%; border:1px solid var(--ring);
  border-radius:12px; background:var(--page); min-height:600px; }}
.dumb svg {{ width:100%; display:block; overflow:visible; }} .dumb {{ padding:14px 14px 8px; position:relative; }}
a {{ color:var(--s1); }}
</style></head><body><main>
<header><h1>{title}</h1>
<p>Same clients and tests at each attenuation level (--atten_steps) · <span class="muted">{folder}</span> · {links}</p>
{note}</header>
<h2>Client success per suite<small>each dot = one attenuation level · line = the change between levels</small></h2>
<div class="card dumb" id="dumb"></div>
<details class="tv"><summary>Client averages ({n_clients})</summary><div class="card tw">
<table><thead><tr><th>Client</th>{rssi_head}{dl_head}{pass_head}<th class="num">RSSI change</th></tr></thead>
<tbody>{client_rows}</tbody></table></div></details>
<div class="card tw" style="margin-top:12px"><table><thead><tr><th>Suite</th>{head}<th class="num">Change</th></tr></thead>
<tbody>{suite_rows}</tbody></table></div>
<h2>RF and throughput per level<small>medians over the clients</small></h2>
<div class="card tw"><table><thead><tr><th></th>{head}</tr></thead><tbody>{rf_rows}</tbody></table></div>
<h2>By radio chipset<small>percentage of client-suite results meeting the threshold</small></h2>
<div class="card tw"><table><thead><tr><th>Chipset</th>{head}</tr></thead><tbody>{chip_rows}</tbody></table></div>
{details}
</main>
<script>
const D = {data};
{script}</script></body></html>
"""


# ---- overall report: several rounds of one workflow / scenario on one page ----

def test_order(test):
    return (ORDER.index(test) if test in ORDER else len(ORDER), test)


def overall_tables(rounds):
    """Every round's <stem>_summary.csv in long form, from its per-client rows (each endpoint verdict and each
    port-reset verdict counted once): one row per client, test and round, and one per test and round.
    rounds = [{"label": ..., "summary": path}]."""
    clients = []
    for rnd in rounds:
        summary = rows(rnd["summary"])
        rssi = {r["client"]: num(r.get("rssi avg dBm")) for r in summary if r.get("level") == "client-total"}
        senders = {r["client"] for r in summary if r.get("level") == "endpoint" and r.get("test") == "mcast-tx"}
        for r in sorted((r for r in summary if r.get("level") == "client"), key=lambda r: test_order(r["test"])):
            total = num(r.get("endpoints")) or 1
            passed = num(r.get("pass"))
            passed = (total if r.get("result") == "PASS" else 0) if passed is None else passed
            clients.append({"round": rnd["label"], "test": r["test"], "client": r["client"],
                            "client name": r.get("client name") or r["client"], "passed": int(passed),
                            "verdicts": int(total), "success %": round(100 * passed / total, 1),
                            "dl Mbps": num(r.get("dl got Mbps")), "rtt ms": num(r.get("rtt ms")),
                            "rssi avg dBm": rssi.get(r["client"]),
                            "role": "multicast sender" if r["client"] in senders else "client"})
    tests = OrderedDict()
    for row in clients:
        test = tests.setdefault((row["round"], row["test"]), {
            "round": row["round"], "test": row["test"], "clients": 0, "passed": 0, "verdicts": 0, "dl": [], "rtt": []})
        test["clients"] += 1
        test["passed"] += row["passed"]
        test["verdicts"] += row["verdicts"]
        test["dl"] += [row["dl Mbps"]] if row["dl Mbps"] is not None else []
        test["rtt"] += [row["rtt ms"]] if row["rtt ms"] is not None else []
    mean = lambda values: round(sum(values) / len(values), 3) if values else None  # noqa: E731
    tests = [dict(t, **{"success %": round(100 * t["passed"] / t["verdicts"], 1), "dl Mbps": mean(t.pop("dl")),
                        "rtt ms": mean(t.pop("rtt"))}) for t in tests.values()]
    return tests, clients


def build_overall(title, note, rounds, tests, clients, details=None, links=""):
    """One page for several rounds: overall success, each test's success per round (chart + table), each client's
    success per test, the rounds with their files, and each round's full report (details = [(label, page)]).
    rounds = [{"label", "tests", "started", "duration", "report"(href), "files": [(name, href)]}];
    tests / clients = overall_tables()."""
    labels = [r["label"] for r in rounds]
    names = sorted({t["test"] for t in tests}, key=test_order)

    def score(items):
        passed, total = sum(x["passed"] for x in items), sum(x["verdicts"] for x in items)
        return success_rate(passed, total), passed, total

    def cell(items, bar=False):
        pct, passed, total = score(items)
        if not total:
            return '<td class="na">—</td>'
        meter = '<div class="bar"><span style="width:%.1f%%"></span></div>' % pct if bar else ""
        return '<td class="num"><b>%s</b> <span class="sub">%d/%d</span>%s</td>' % (percent_text(pct), passed, total,
                                                                                   meter)

    pick = lambda items, **keys: [x for x in items if all(x[k] == v for k, v in keys.items())]  # noqa: E731
    avg = lambda items, key: [x[key] for x in items if x[key] is not None]  # noqa: E731
    fmt = lambda values, f: f % (sum(values) / len(values)) if values else "—"  # noqa: E731
    test_rows = "".join("<tr><td><b>%s</b></td>%s%s<td class=\"num\">%s</td><td class=\"num\">%s</td></tr>" % (
        e(t.replace("_", " ")), "".join(cell(pick(tests, test=t, round=r)) for r in labels),
        cell(pick(tests, test=t), True), fmt(avg(pick(clients, test=t), "dl Mbps"), "%.2f"),
        fmt(avg(pick(clients, test=t), "rtt ms"), "%.1f")) for t in names)
    ports = list(OrderedDict.fromkeys(c["client"] for c in clients))
    senders = {c["client"] for c in clients if c["role"] != "client"}
    client_rows = "".join("<tr><td><b>%s</b><div class=\"sub\">%s</div></td>%s%s<td class=\"num\">%s</td></tr>" % (
        e(pick(clients, client=p)[0]["client name"]), e(p + (" · multicast sender" if p in senders else "")), "".join(cell(pick(clients, client=p, test=t)) for t in names),
        cell(pick(clients, client=p), True), fmt(avg(pick(clients, client=p), "rssi avg dBm"), "%.0f")) for p in ports)
    round_rows = "".join(
        "<tr><td><b>%s</b></td><td>%s</td><td class=\"t\">%s</td><td class=\"num\">%s</td><td class=\"num\">%d</td>"
        "%s<td>%s</td></tr>" % (
            e(r["label"]), e(r.get("tests", "")), e(r.get("started", "")), e(str(r.get("duration", ""))),
            len({c["client"] for c in pick(clients, round=r["label"]) if c["role"] == "client"}), cell(pick(tests, round=r["label"]), True),
            " · ".join('<a href="%s">%s</a>' % (e(href), e(name)) for name, href in r.get("files", []))) for r in rounds)
    pct, passed, total = score(tests)
    resets = pick(tests, test="port_reset")
    tiles = [("Overall success", percent_text(pct), "%d of %d verdicts passed" % (passed, total)),
             ("Rounds", str(len(rounds)), ", ".join(labels)),
             ("Clients", str(len(ports) - len(senders)), "%d tests%s" % (
                 len(names), " · + %d multicast sender" % len(senders) if senders else ""))]
    if resets:
        tiles.append(("Port resets", percent_text(score(resets)[0]), "%d of %d came back" % score(resets)[1:]))
    tiles = "".join('<div class="card tile"><div class="k">%s</div><div class="v">%s</div><div class="d">%s</div></div>'
                    % (e(k), e(v), e(d)) for k, v, d in tiles)
    data = json.dumps({"labels": labels, "tests": [t.replace("_", " ") for t in names],
                       "aria": "success percentage of each test in each round", "colors": 8,
                       "pct": [[score(pick(tests, test=t, round=r))[0] for r in labels] for t in names]})
    css = TEMPLATE[TEMPLATE.index("<style>") + 7:TEMPLATE.index("</style>")].replace("{{", "{").replace("}}", "}")
    return OVERALL.format(css=css, title=e(title), note=note, links=links, tiles=tiles, data=data, script=SWITCH_JS,
                          round_head="".join('<th class="num">%s</th>' % e(r) for r in labels),
                          test_head="".join('<th class="num">%s</th>' % e(t.replace("_", " ")) for t in names),
                          test_rows=test_rows, client_rows=client_rows, round_rows=round_rows,
                          n_clients=len(ports) - len(senders), details=report_frames(details or [], "Full report per round",
                                                                       "pick a round"))


def write_overall(folder, title, note, rounds, details=None, links=""):
    """Write <folder>/report.html + overall_by_test.csv + overall_by_client.csv for several rounds; returns the
    report's path. rounds as build_overall, each with its "summary" path."""
    tests, clients = overall_tables(rounds)
    write_csv(os.path.join(folder, "overall_by_test.csv"), tests)
    write_csv(os.path.join(folder, "overall_by_client.csv"), clients)
    path = os.path.join(folder, "report.html")
    with open(path, "w", encoding="utf-8") as report:
        report.write(build_overall(title, note, rounds, tests, clients, details, links))
    return path


OVERALL = """<!doctype html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1"><title>{title}</title>
<style>{css}
.lvls {{ display:flex; flex-wrap:wrap; gap:6px; margin:0 0 10px; }} .lvl {{ font:13px system-ui,sans-serif; padding:5px 12px;
  border:1px solid var(--ring); border-radius:8px; background:var(--surface); color:var(--ink2); cursor:pointer; }}
.lvl.on {{ background:var(--ink); color:var(--page); }} .lvlf {{ width:100%; border:1px solid var(--ring);
  border-radius:12px; background:var(--page); min-height:600px; }}
.dumb svg {{ width:100%; display:block; overflow:visible; }} .dumb {{ padding:14px 14px 8px; position:relative; }}
td .bar {{ margin-top:4px; }} a {{ color:var(--s1); }}
:root {{ --ac5:#8a5cd6; --ac6:#d6408f; --ac7:#6b7a8f; --ac8:#a8642a; }}
</style></head><body><main>
<header><h1>{title}</h1><p>{note} · {links}</p></header>
<div class="tiles">{tiles}</div>
<h2>Success per test<small>each dot = one round · line = the spread between rounds</small></h2>
<div class="card dumb" id="dumb"></div>
<div class="card tw" style="margin-top:12px"><table><thead><tr><th>Test</th>{round_head}<th class="num">All rounds</th>
<th class="num">DL Mbps avg</th><th class="num">RTT ms avg</th></tr></thead><tbody>{test_rows}</tbody></table></div>
<h2>Clients<small>success per test over all rounds · {n_clients} clients</small></h2>
<div class="card tw"><table><thead><tr><th>Client</th>{test_head}<th class="num">All tests</th>
<th class="num">RSSI avg dBm</th></tr></thead><tbody>{client_rows}</tbody></table></div>
<h2>Rounds<small>verdicts passed per round</small></h2>
<div class="card tw"><table><thead><tr><th>Round</th><th>Suites</th><th>Started</th><th class="num">Duration</th>
<th class="num">Clients</th><th class="num">Success</th><th>Files</th></tr></thead><tbody>{round_rows}</tbody></table></div>
{details}
</main>
<script>
const D = {data};
{script}</script></body></html>
"""


def write_html(run, floorplan_json=None):
    """Write <run>/report.html for a finished run folder; returns its path. After a robot roam it has the robot
    section (robot_section: the path on the floor plan of floorplan_json, or a grid in metres)."""
    run = run.rstrip("/")
    steps = sorted(glob.glob(os.path.join(run, "*_atten*dB_summary.csv")),
                   key=lambda f: float(re.search(r"_atten([\d.]+)dB_", f).group(1)))
    out = os.path.join(run, "report.html")  # one report per run
    if len(steps) > 1:  # --atten_steps: the levels compared + each level's full report, in one file
        page = build_compare(run, steps, [(float(re.search(r"_atten([\d.]+)dB_", f).group(1)), build_page(run, f))
                                          for f in steps])
    else:
        page = build_page(run, steps[0] if steps else None, floorplan_json)
    links = []
    for suffix in ("_monitor_log.csv", "_wifi_msgs.csv", "_ping.csv", "_port_reset.csv", "_wifi_stats.csv", "_mlo.csv"):
        for path in sorted(glob.glob(os.path.join(run, "*" + suffix))):
            name = os.path.basename(path)
            links.append('<li><a href="%s">%s</a></li>' % (urllib.parse.quote(name, safe=""), e(name)))
    if links:
        section = '<section><h2>Diagnostic CSVs</h2><ul>%s</ul></section>' % "".join(links)
        page = page.replace("</body>", section + "</body>", 1)
    with open(out, "w", encoding="utf-8") as report:
        report.write(page)
    for old in glob.glob(os.path.join(run, "report_atten*.html")):  # earlier per-level files
        os.remove(old)
    return out


# ---- robot section of report.html (after a robot roam) ----

W_PLAIN = 1000  # px width of the plain grid without a plan


def read_csv(path):
    with open(path, newline="", encoding="utf-8", errors="replace") as f:
        return list(csv.DictReader(f))


def connected(row):
    return bool(BSSID_RE.match(str(row.get("ap") or ""))) and str(row.get("ip") or "") not in ("", "0.0.0.0")


def dbm(v):
    """A signal as the track has it ('-23 dBm' or -23) -> '-23 dBm'; '?' when there is none."""
    n = num(v)
    return "%g dBm" % n if n is not None else "?"


def events(track):
    """Per client, in time order: a disconnect (lost the AP or its IP), a reconnect, or a BSSID change while
    connected. Each event carries where the robot was then (x, y in metres)."""
    out, by_client = [], {}
    for r in track:
        by_client.setdefault(r["client"], []).append(r)
    for client, rows in by_client.items():
        rows.sort(key=lambda r: num(r.get("time")) or 0)
        last_ap, up = None, None
        for r in rows:
            now = connected(r)
            ap = str(r.get("ap") or "")
            kind = None
            if up is True and not now:
                kind, text = "disconnect", "disconnected from %s (was %s)" % (last_ap, dbm(prev_signal))
            elif up is False and now:
                kind, text = "reconnect", "back on %s (%s)" % (ap, dbm(r.get("signal")))
            elif now and last_ap and ap != last_ap:
                kind, text = "bssid", "BSSID %s -> %s (%s -> %s)" % (last_ap, ap, dbm(prev_signal),
                                                                     dbm(r.get("signal")))
            if kind:
                out.append({"client": client, "kind": kind, "text": text, "time": r.get("timestamp", ""),
                            "x": num(r.get("x")), "y": num(r.get("y")), "where": r.get("where", "")})
            if now:
                last_ap = ap
            up, prev_signal = now, r.get("signal")
    return out


def png_size(path):
    with open(path, "rb") as f:
        head = f.read(24)
    if head[:8] == b"\x89PNG\r\n\x1a\n":
        return struct.unpack(">II", head[16:24])
    raise ValueError("%s is not a PNG" % path)


def fit(points):
    """Robot metres -> image fractions from the plan's points that have both. 3+ points: least-squares affine
    (handles any rotation / mirror); 2 points: similarity with the image's y axis pointing down."""
    pairs = [((p["robot_pose"]["x"], p["robot_pose"]["y"]), (p["x"], p["y"])) for p in points
             if isinstance(p.get("robot_pose"), dict) and "x" in p["robot_pose"] and p.get("x") is not None]
    if len(pairs) >= 3:
        def solve(k):  # normal equations for u = a*x + b*y + c
            sxx = sum(x * x for (x, _), _ in pairs); sxy = sum(x * y for (x, y), _ in pairs)
            syy = sum(y * y for (_, y), _ in pairs); sx = sum(x for (x, _), _ in pairs)
            sy = sum(y for (_, y), _ in pairs); n = len(pairs)
            su = sum(t[k] for _, t in pairs); sxu = sum(x * t[k] for (x, _), t in pairs)
            syu = sum(y * t[k] for (_, y), t in pairs)
            m = [[sxx, sxy, sx, sxu], [sxy, syy, sy, syu], [sx, sy, n, su]]
            for i in range(3):  # Gaussian elimination
                piv = max(range(i, 3), key=lambda r: abs(m[r][i]))
                m[i], m[piv] = m[piv], m[i]
                if abs(m[i][i]) < 1e-12:
                    return None
                for r in range(3):
                    if r != i:
                        f = m[r][i] / m[i][i]
                        m[r] = [a - f * b for a, b in zip(m[r], m[i])]
            return [m[i][3] / m[i][i] for i in range(3)]
        cu, cv = solve(0), solve(1)
        if cu and cv:
            return lambda x, y: (cu[0] * x + cu[1] * y + cu[2], cv[0] * x + cv[1] * y + cv[2])
    if len(pairs) >= 2:
        (a, fa), (b, fb) = pairs[0], pairs[1]
        za, zb = complex(a[0], -a[1]), complex(b[0], -b[1])  # mirrored: image y grows downward
        wa, wb = complex(*fa), complex(*fb)
        if za != zb:
            k = (wb - wa) / (zb - za)
            return lambda x, y: ((k * (complex(x, -y) - za) + wa).real, (k * (complex(x, -y) - za) + wa).imag)
    return None


def svg_plan(track, evts, plan):
    """The figure: plan (or grid), path, waypoints, event markers. Returns HTML."""
    poses = [(num(r.get("x")), num(r.get("y"))) for r in track]
    poses = [p for p in poses if p[0] is not None and p[1] is not None]
    pts = (plan or {}).get("coordinates") or []
    to_frac, image, size = None, "", None
    if plan and plan.get("image") and os.path.exists(plan["image"]):
        size = png_size(plan["image"])
        to_frac = fit(pts)
        with open(plan["image"], "rb") as f:
            image = "data:image/png;base64," + base64.b64encode(f.read()).decode()
    if to_frac:
        w, h = size
        to_px = lambda x, y: (to_frac(x, y)[0] * w, to_frac(x, y)[1] * h)  # noqa: E731
    else:  # plain grid in metres, y up
        allxy = poses + [(e["x"], e["y"]) for e in evts if e["x"] is not None] + \
            [(p["robot_pose"]["x"], p["robot_pose"]["y"]) for p in pts if isinstance(p.get("robot_pose"), dict)]
        if not allxy:
            return "<p class=muted>No robot positions were recorded.</p>"
        x0, x1 = min(p[0] for p in allxy) - 1, max(p[0] for p in allxy) + 1
        y0, y1 = min(p[1] for p in allxy) - 1, max(p[1] for p in allxy) + 1
        s = W_PLAIN / max(x1 - x0, .1)
        w, h = W_PLAIN, max(200, (y1 - y0) * s)
        to_px = lambda x, y: ((x - x0) * s, (y1 - y) * s)  # noqa: E731
        image = ""
    out = ['<svg viewBox="0 0 %d %d" class=rb-plan role=img aria-label="robot path and connection events">' % (w, h)]
    if image:
        out.append('<image href="%s" x=0 y=0 width=%d height=%d />' % (image, w, h))
    else:
        out.append('<rect width=%d height=%d class=rb-grid />' % (w, h))
    stroke = max(2, w / 400)
    if poses:
        line = " ".join("%.1f,%.1f" % to_px(*p) for p in dict.fromkeys(poses))
        out.append('<polyline points="%s" class=rb-path style="stroke-width:%.1f" />' % (line, stroke))
    if not image:  # the plan image already has its points drawn
        for p in pts:
            rp = p.get("robot_pose") or {}
            if "x" in rp:
                px, py = to_px(rp["x"], rp["y"])
                out.append('<circle cx=%.1f cy=%.1f r=%.1f class=rb-wp /><text x=%.1f y=%.1f class=rb-wpl>%s</text>' % (
                    px, py, stroke * 3, px + stroke * 4, py, html.escape(str(p.get("name")))))
    # events grouped by where they happened (within ~0.5 m), one marker per spot, hover lists all
    spots = []
    for e in evts:
        if e["x"] is None:
            continue
        for s_ in spots:
            if math.hypot(s_["x"] - e["x"], s_["y"] - e["y"]) < .5:
                s_["events"].append(e)
                break
        else:
            spots.append({"x": e["x"], "y": e["y"], "events": [e]})
    r = max(7, w / 120)
    for s_ in spots:
        px, py = to_px(s_["x"], s_["y"])
        kinds = {e["kind"] for e in s_["events"]}
        cls = "disc" if "disconnect" in kinds else ("bssid" if "bssid" in kinds else "reco")
        tip = "\n".join("%s %s: %s" % (e["time"][-8:], e["client"], e["text"]) for e in s_["events"])
        label = len(s_["events"]) if len(s_["events"]) > 1 else ""
        shape = ('<polygon points="%.1f,%.1f %.1f,%.1f %.1f,%.1f" class="rb-ev rb-%s"/>' % (
            px, py - r, px - r, py + r * .8, px + r, py + r * .8, cls)) if cls == "bssid" else \
            '<circle cx=%.1f cy=%.1f r=%.1f class="rb-ev rb-%s"/>' % (px, py, r, cls)
        out.append('<g class=rb-spot tabindex=0 data-tip="%s"><title>%s</title>%s<text x=%.1f y=%.1f class=rb-cnt>%s'
                   '</text></g>' % (html.escape(tip), html.escape(tip), shape, px, py + r * .35, label))
    out.append("</svg>")
    return "".join(out)

ROBOT_CSS = """
.rb svg.rb-plan {{ width:100%; height:auto; display:block; }}
.rb .rb-grid {{ fill:var(--wash); }} .rb .rb-path {{ fill:none; stroke:var(--s1); stroke-linejoin:round; opacity:.8; }}
.rb .rb-wp {{ fill:var(--s1); }} .rb .rb-wpl {{ font-size:14px; fill:var(--ink); }}
.rb .rb-ev {{ stroke:var(--surface); stroke-width:2; }} .rb .rb-disc {{ fill:var(--crit); }}
.rb .rb-bssid {{ fill:var(--ac4); }} .rb .rb-reco {{ fill:var(--good); }} .rb .rb-spot {{ cursor:pointer; }}
.rb .rb-cnt {{ font-size:11px; fill:#fff; text-anchor:middle; font-weight:600; pointer-events:none; }}
.rb-ptab .rb-avg td {{ font-weight:600; }} .rb-ptab .rb-clients td {{ color:var(--ink2); font-size:12.5px; }}
.rb-tg {{ border:1px solid var(--ring); background:var(--surface); color:var(--ink); border-radius:6px; width:24px;
  height:22px; cursor:pointer; margin-right:4px; line-height:1; }}
.rb-tg[aria-expanded="true"] {{ transform:rotate(90deg); }}
.rb-legend {{ display:flex; gap:6px 16px; flex-wrap:wrap; margin:0 0 8px; color:var(--ink2); font-size:12.5px; }}
.rb-legend i {{ display:inline-block; width:10px; height:10px; border-radius:50%; margin-right:6px;
  vertical-align:middle; }}
#rb-tip {{ position:fixed; pointer-events:none; background:var(--surface); color:var(--ink);
  border:1px solid var(--ring); border-radius:8px; padding:8px 10px; white-space:pre; font:12px ui-monospace,Menlo,monospace; display:none;
  box-shadow:0 4px 16px rgba(0,0,0,.2); max-width:90vw; overflow:hidden; z-index:5; }}
""".replace("{{", "{").replace("}}", "}")  # written with doubled braces to read like the page's own CSS

ROBOT_JS = """
document.querySelectorAll('.rb-tg').forEach(b => b.addEventListener('click', () => {
  const open = b.getAttribute('aria-expanded') !== 'true';
  b.setAttribute('aria-expanded', open); document.getElementById(b.getAttribute('aria-controls')).hidden = !open;
}));
const rbTip = document.getElementById('rb-tip');
document.querySelectorAll('.rb-spot').forEach(g => {
  const show = e => { rbTip.textContent = g.dataset.tip; rbTip.style.display = 'block';
    const r = (e.touches ? e.touches[0] : e);
    rbTip.style.left = Math.min(r.clientX + 12, innerWidth - rbTip.offsetWidth - 8) + 'px';
    rbTip.style.top = Math.min(r.clientY + 12, innerHeight - rbTip.offsetHeight - 8) + 'px'; };
  g.addEventListener('mousemove', show);
  g.addEventListener('focus', () => { const b = g.getBoundingClientRect(); show({clientX: b.right, clientY: b.top}); });
  g.addEventListener('mouseleave', () => rbTip.style.display = 'none');
  g.addEventListener('blur', () => rbTip.style.display = 'none');
});
"""


def robot_table(rows, cols):
    """A plain table of `cols` from rows (the page's own table style)."""
    if not rows:
        return '<div class="card pad muted">None.</div>'
    head = "".join("<th>%s</th>" % html.escape(c) for c in cols)
    body = "".join("<tr>%s</tr>" % "".join("<td>%s</td>" % html.escape(str(r.get(c, ""))) for c in cols)
                   for r in rows)
    return '<div class="card tw"><table><thead><tr>%s</tr></thead><tbody>%s</tbody></table></div>' % (head, body)


def robot_positions(positions, order=None, title="position"):
    """The per-position results: one row per position averaged over its clients (clients, samples, rx avg / min
    Mbps, signal, APs), each with a button that shows its clients' own rows underneath. Positions in ascending
    order (1, 2, 10, 1@90 ...), or in `order` (attenuator hop states: as the sweep went)."""
    if not positions:
        return '<div class="card pad muted">None.</div>'
    by = OrderedDict()
    natural = lambda p: [int(t) if t.isdigit() else t for t in re.split(r"(\d+)", str(p))]  # noqa: E731
    rank = {p: i for i, p in enumerate(order or [])}
    for r in sorted(positions, key=lambda r: (rank.get(r.get("position"), 0), natural(r.get("position"))) if order
                    else natural(r.get("position"))):
        by.setdefault(r.get("position"), []).append(r)
    cols = ["samples", "rx avg Mbps", "rx min Mbps", "signal avg dBm", "aps"]

    def mean(rows, key):
        vals = [num(r.get(key)) for r in rows if num(r.get(key)) is not None]
        return "%.2f" % (sum(vals) / len(vals)) if vals else "-"

    def low(rows, key):
        vals = [num(r.get(key)) for r in rows if num(r.get(key)) is not None]
        return "%.2f" % min(vals) if vals else "-"
    body = []
    for i, (pos, rows) in enumerate(by.items()):
        aps = sorted({a for r in rows for a in str(r.get("aps") or "").split() if a})
        samples = [num(r.get("samples")) for r in rows if num(r.get("samples")) is not None]
        body.append(
            '<tbody class="rb-pos"><tr class="rb-avg"><td><button type="button" class="rb-tg" aria-expanded="false" '
            'aria-controls="rb-c%d">&#9656;</button> %s</td><td>%d</td><td>%s</td><td>%s</td><td>%s</td>'
            '<td>%s</td><td>%s</td></tr>' % (
                i, html.escape(str(pos)), len(rows), "%.0f" % (sum(samples) / len(samples)) if samples else "-",
                mean(rows, "rx avg Mbps"), low(rows, "rx min Mbps"), mean(rows, "signal avg dBm"),
                html.escape(", ".join(aps)) or "-"))
        body.append('</tbody><tbody id="rb-c%d" class="rb-clients" hidden>%s</tbody>' % (i, "".join(
            "<tr><td></td><td>%s</td>%s</tr>" % (html.escape(str(r.get("client", ""))), "".join(
                "<td>%s</td>" % html.escape(str(r.get(c, ""))) for c in cols)) for r in rows)))
    head = "".join("<th>%s</th>" % c for c in [title, "client", "samples", "rx avg Mbps", "rx min Mbps",
                                               "signal avg dBm", "AP"])
    return ('<div class="card tw"><table class="rb-ptab"><thead><tr>%s</tr></thead>%s</table></div>' % (
        head, "".join(body)))


def hop_state(where):
    """'hop1=0 hop2=60 hop3=60' -> 'at hop1' when one hop is nearest and every other at the same far level, else
    'moving' (a step between hops)."""
    levels = {k: num(v) for k, _, v in (p.partition("=") for p in str(where).split()) if num(v) is not None}
    if len(levels) < 2:
        return ""
    near = min(levels.values())
    nearest = [k for k, v in levels.items() if v == near]
    return "at %s" % nearest[0] if len(nearest) == 1 and len(set(levels.values())) == 2 else "moving"


def hop_section(folder, names=None):
    """report.html's attenuator section after an attenuator roam: one row per hop state ('hop1=0 hop2=60 ...', in
    the order the sweep went, 'at hopN' or a step between) averaged over the clients -- samples, rx avg / min Mbps,
    signal, APs -- with each client's own row behind a button. "" when the folder has no attenuator track."""
    tracks = [t for t in sorted(glob.glob(os.path.join(folder, "*_track.csv")))]
    rows = read_csv(tracks[0]) if tracks else []
    rows = [r for r in rows if "=" in str(r.get("where") or "")]
    if not rows:
        return ""
    order, cells = [], OrderedDict()
    for r in rows:
        state = r["where"]
        if state not in order:
            order.append(state)
        cells.setdefault((state, r.get("client", "")), []).append(r)
    table = []
    for (state, client), rs in cells.items():
        rx = [num(r.get("rx Mbps")) for r in rs if num(r.get("rx Mbps")) is not None]
        sig = [num(r.get("signal")) for r in rs if num(r.get("signal")) is not None]
        table.append({"position": "%s (%s)" % (state, hop_state(state)) if hop_state(state) else state,
                      "client": (names or {}).get(client, client), "samples": len(rs),
                      "rx avg Mbps": "%.3f" % (sum(rx) / len(rx)) if rx else "",
                      "rx min Mbps": "%.3f" % min(rx) if rx else "",
                      "signal avg dBm": "%.1f" % (sum(sig) / len(sig)) if sig else "",
                      "aps": " ".join(sorted({r.get("ap") for r in rs if BSSID_RE.match(str(r.get("ap") or ""))}))})
    labels = ["%s (%s)" % (s_, hop_state(s_)) if hop_state(s_) else s_ for s_ in order]
    hops = len({k for s_ in order for k in (p.partition("=")[0] for p in s_.split())})
    return ('<h2>Attenuator hops<small>%d hops · %d attenuation states, in the order the sweep went · average over '
            "the clients (rx min = the lowest client) · &#9656; for each client</small></h2>" % (hops, len(order))
            + robot_positions(table, order=labels, title="hop state"))


def robot_section(folder, floorplan_json=None, names=None):
    """report.html's robot section after a robot roam: the robot's path on the floor plan (floorplan_json: the plan
    image and its points with their robot poses, as candela-assist writes coordinates.json; else a grid in metres)
    with a marker wherever a client disconnected, changed BSSID or reconnected (hover it for the clients), the
    results per position, and the connection events. "" when the folder has no robot track."""
    track_file = robot_track(folder)
    if not track_file:
        return ""
    stem = track_file[:-len("_track.csv")]
    track = read_csv(track_file)
    samples_by_client = {}
    for sample in track:
        if sample.get("client"):
            samples_by_client.setdefault(sample["client"], []).append(sample)
    entries = []
    for port, samples in sorted(samples_by_client.items()):
        averages = []
        for metric in ("rx Mbps", "signal"):
            values = [num(sample.get(metric)) for sample in samples]
            values = [value for value in values if value is not None]
            averages.append("%.2f" % statistics.mean(values) if values else "—")
        entries.append((port, (*averages, len(samples))))
    plan = None
    if floorplan_json and os.path.exists(floorplan_json):
        with open(floorplan_json, encoding="utf-8") as f:
            plan = json.load(f)
    evts = events(track)
    positions = read_csv(stem + "_positions.csv") if os.path.exists(stem + "_positions.csv") else []
    for row in evts + positions:
        row["client"] = (names or {}).get(row.get("client"), row.get("client", ""))
    count = lambda k: sum(1 for e in evts if e["kind"] == k)  # noqa: E731
    facts = [("floor plan %s" % plan.get("floorplan", "")) if plan else "no floor plan: robot metres",
             "%d positions" % len({r["position"] for r in positions}), "%d disconnects" % count("disconnect"),
             "%d BSSID changes" % count("bssid"), "%d reconnects" % count("reconnect")]
    legend = ('<div class="rb-legend"><span><i style="background:var(--s1)"></i>robot path</span>'
              '<span><i style="background:var(--crit)"></i>disconnect</span><span><i style="background:var(--ac4)">'
              '</i>BSSID change</span><span><i style="background:var(--good)"></i>reconnect</span>'
              '<span>hover a marker for the clients</span></div>')
    return "".join([
        '<h2>Robot path<small>%s</small></h2>' % html.escape(" · ".join(facts)),
        '<div class="card pad rb">%s%s</div><div id="rb-tip" role="tooltip"></div>' % (
            legend, svg_plan(track, evts, plan)),
        device_table(("Avg download Mbps", "Avg RSSI dBm", "Samples"), entries, names or {}),
        '<h2>Per robot position<small>average over the clients (rx min = the lowest client) · &#9656; for each '
        "client · only samples taken while the robot stood at the position</small></h2>",
        robot_positions(positions),
        '<h2>Connection events<small>where the robot was when it happened</small></h2>',
        robot_table(evts, ["time", "client", "kind", "text", "where"])])



def parse_args():
    p = argparse.ArgumentParser(prog="lf_l3_l4_report.py", description="Report lf_l3_l4_toolbox.py runs from their "
                                "files (summary CSV)", formatter_class=argparse.RawDescriptionHelpFormatter,
                                epilog=__doc__)
    p.add_argument("path", help="a run's combined CSV, or a results folder (every run in it)")
    p.add_argument("--pass_pct", type=float, help="PASS threshold %% (default: the one the run used, else 80)")
    p.add_argument("--detailed_csv", action="store_true", default=True,
                   help="write data split by test suite (<stem>_by_test/<suite>.csv) and by client "
                        "(<stem>_by_client/<client>.csv); enabled by default")
    p.add_argument("--no_detailed_csv", dest="detailed_csv", action="store_false",
                   help="write the summary without per-suite and per-client CSV files")
    p.add_argument("--no_report", action="store_true",
                   help="summary only: skip report.html (+ the robot report after a robot roam), rebuilt by default")
    p.add_argument("--floorplan_json", help="robot roam: the floor plan with its points' robot poses "
                                            "(default: a grid in metres)")
    p.add_argument("--log_level", default="info", help="debug | info | warning | error")
    p.add_argument("--debug", dest="log_level", action="store_const", const="debug",
                   help="show verbose per-endpoint and per-client report calculations")
    return p.parse_args()


def main():
    args = parse_args()
    logging.basicConfig(level=args.log_level.upper(), format="%(asctime)s %(levelname)-8s %(message)s")
    runs = [args.path] if os.path.isfile(args.path) else \
        [j[:-len("_run.json")] + ".csv" for j in sorted(glob.glob(os.path.join(args.path, "*_run.json")))]
    if not runs:
        sys.exit("no run in %s (a run has <stem>.csv + <stem>_run.json)" % args.path)
    failed = False
    for csv_file in runs:
        results, _ = summarize(csv_file, args.pass_pct, args.detailed_csv)
        failed |= not results or not all(results.values())
    if not args.no_report:
        reports(os.path.dirname(os.path.abspath(runs[0])), args.floorplan_json)
    sys.exit(1 if failed else 0)


if __name__ == "__main__":
    main()
