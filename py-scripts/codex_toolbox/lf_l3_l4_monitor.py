"""Live LANforge sampling and CSV output for Codex Toolbox runs.

Copyright (C) 2020-2026 Candela Technologies Inc.
Free to distribute and modify. LANforge systems must be licensed.
"""
import json
import logging
import os
import re
import threading
import time
from concurrent.futures import ThreadPoolExecutor

import lf_l3_l4_report as rp
from lf_create_station import client_display_names
from lf_l3_l4_report import _num, append_csv, fields_query, kind_of, token_of, write_csv

logger = logging.getLogger(__name__)

# Extended Port Manager stats, as the webGUI's eMLSR / MLMR / Wi-Fi capacity scripts read them (utils/wifi_stats.py,
# emlsr.get_mlo_data): /wifi-stats/all/ counters per client (cumulative since the port came up; the parent radio's when
# the client has none) and /mlo/all per-link state of MLO (Wi-Fi 7 multi-link) clients. Written only when LANforge
# returns data for the run's clients; the report charts them when the files have rows.
AMPDU_BUCKETS = ("0_1", "2_10", "11_19", "20_28", "29_37", "38_46", "47_55", "56_79", "80_103", "104_127", "128_151",
                 "152_175", "176_199", "200_223", "224_247")
WIFI_STATS_FIELDS = tuple(
    ["v_%s_bw_%d" % (d, b) for d in ("rx", "tx") for b in (20, 40, 80, 160, 320)]
    + ["v_%s_mcs_%d" % (d, i) for d in ("rx", "tx") for i in range(14)]
    + ["v_%s_nss_%d" % (d, i) for d in ("rx", "tx") for i in range(1, 5)]
    + ["%s_ampdu_len_%s" % (d, b) for d in ("rx", "tx") for b in AMPDU_BUCKETS])
MLO_FIELDS = ("active", "channel", "bandwidth", "nss", "rx signal", "noise", "rx rate (last)", "tx rate (last)",
              "rx bytes", "tx bytes", "rx pkts", "tx pkts", "our address", "peer address")
API_META = {"handler", "uri", "buttons", "empty", "candela.lanforge.HttpMlo"}


def api_records(reply):
    """(key, row) of every record in a LANforge reply: {"interfaces": [{eid: row}]}, {eid: row} or nested lists."""
    for key, value in (reply or {}).items():
        if key in API_META:
            continue
        for item in value if isinstance(value, list) else [value]:
            if not isinstance(item, dict):
                continue
            nested = [(k, v) for k, v in item.items() if isinstance(v, dict)]
            if nested and len(nested) == len(item):
                yield from nested
            else:
                yield key, item


def port_of_link(key, row):
    """1.1.25.0.emlsr_sta_0 (an MLO link) -> 1.1.emlsr_sta_0, the client port it belongs to."""
    parts = str(row.get("eid") or row.get("entity id") or key).split(".")
    if len(parts) >= 3 and parts[0].isdigit() and parts[1].isdigit():
        return "%s.%s.%s" % (parts[0], parts[1], row.get("alias") or parts[-1])
    return None


class Monitor:
    """Realtime part of a run: run() samples the endpoints every `interval` s into the combined CSV (one row per
    client per timestamp: each endpoint's fields as <token>.<kind>.*, then port.* / probe.* once), written every
    `flush` s, every ping once into <stem>_ping.csv, every WiFi message (supplicant / driver events, GET /wifi-msgs)
    of the run's clients once into <stem>_wifi_msgs.csv (on by default, --no_wifi_msgs = off), and <stem>_run.json
    (what the report needs besides the CSV).
    Diagnostics go to <stem>_monitor_log.csv. evaluate() calls the reporting script with the saved files."""
    extended, ext_rows, ext_cols, ext_now = {}, {}, {}, {}  # no extended stats unless __init__ turns them on

    # 1-minute averages are not sampled (L4 'rx rate (1m)' / 'tx-rate-1m', L3 endp 'rx rate (1m)');
    # '(last)' is the realtime rate
    ONE_MIN = re.compile(r"(\(1m\)|-1m)$")
    # fields not sampled (user, 2026-11-12): settings that stay constant during a run, and fields chosen as not needed
    SKIP_FIELDS = {
        "probe": {"Number of Radios", "PHYAD", "Max ANQP Service Advertisements Supported",
                  "Max Number of Wake on Incoming Action Frame Patterns Supported",
                  "Maximum Number of Secondary STAs Supported", "Number of MLO Connections Supported",
                  "VHT RX highest supported", "VHT TX highest supported", "QoS MSCS Configured",
                  "QoS Map Allowed by Policy", "QoS Map Configured", "Lease Duration (seconds)"},
    }
    # Port Manager fields written per client (user, 2026-11-17); ap = BSSID, key/phrase = the WiFi passphrase
    PORT_FIELDS = ("ssid", "status", "security", "phantom", "mode", "mac", "key/phrase", "ipv6 address", "ip",
                   "device", "channel", "ap", "4way time (us)",
                   # read by the report: RSSI / SNR (signal - noise), down seconds and state, wifi retries,
                   # roam from / to signal
                   "down", "signal", "noise", "wifi retries",
                   # not written for now - uncomment to add them back:
                   # "alias", "chain rssi", "avg chain rssi",
                   )
    # one ping reply line of lfping (virtual / Linux / macOS) and lfping.py (Windows):
    # 'icmp_seq=N ... time=T ms *** drop: D ... rx: R ... min/avg/max: a/b/c'
    PING_LINE = {"seq": re.compile(r"icmp_seq=(\d+)"), "rtt ms": re.compile(r"time[=<]\s*([\d.]+)"),
                 "recv": re.compile(r"rx:\s*(\d+)"), "dropped": re.compile(r"drop:\s*(\d+)"),
                 "mam": re.compile(r"min/avg/max\S*\s*[:=]?\s*([\d.]+)/([\d.]+)/([\d.]+)")}

    @staticmethod
    def duration_seconds(text):
        """'30s' / '5m' / '2h' / '1d' -> seconds (as Realm.duration_time_to_seconds)."""
        m = re.match(r"^(\d+)([dhms])$", str(text))
        if not m:
            raise ValueError("Unknown value for a duration: %s" % text)
        return int(m.group(1)) * {"d": 86400, "h": 3600, "m": 60, "s": 1}[m.group(2)]

    @staticmethod
    def keyed(items, key="name"):
        """Normalize LANforge JSON: one entity comes back flat, many as [{name: {...}}] (as lf_create_station.keyed)."""
        if not items:
            return {}
        if isinstance(items, dict):
            return {items.get(key): items}
        out = {}
        for item in items:
            out.update(item)
        return out

    def __init__(self, lf, names, csv_file=None, interval=1, probe=True, flush=60, groups=None, duts=None,
                 watch=None, detailed=False, wifi_msgs=True, layers=None, multithread=False, extended=True):
        self.lf, self.names, self.interval, self.probe, self.flush = lf, names, interval, probe, flush
        # extended Port Manager: /wifi-stats/all/ + /mlo/all every sample -> <stem>_wifi_stats.csv / _mlo.csv
        self.extended = {"wifi_stats": self.wifi_stats, "mlo": self.mlo_links} if extended else {}
        self.ext_rows = {kind: [] for kind in self.extended}
        self.ext_cols = {kind: [] for kind in self.extended}
        self.ext_now, self.ext_ports, self.ext_parent = {}, set(), {}
        # the toolbox's traffic layers {kind: class}: each one's stats() is read every sample; their shared
        # verdict targets (CONNS) and what each L4 suite fetched (RUN_INFO) go into <stem>_run.json
        self.layers = layers or {}
        self.name_kinds = {}
        for name in names:
            self.name_kinds[name] = kind_of(name)
        self.samplers = {}
        for kind in sorted(set(self.name_kinds.values())):
            self.samplers[kind] = self.layers[kind](lf)
        self.watch = list(watch or [])  # client ports sampled every second without endpoints (port reset)
        self.detailed = detailed  # --detailed_csv: the report also splits the data by test suite and by client
        self.groups = groups or {}  # {port: group} with --group_name: a 'group' column everywhere
        self.csv = csv_file or time.strftime("monitor_%Y%m%d_%H%M%S.csv")
        self.fault_csv = os.path.splitext(self.csv)[0] + "_faults.csv"
        self.faults, self.missing_streak = {}, {}
        self.faults_dirty = False
        self.rows, self.cols, self.saved = [], [], 0
        self.cycle_count, self.cycle_total = 0, 0.0
        self.cycle_min, self.cycle_max = None, 0.0
        self.query_total, self.query_count = {}, {}
        self.events = []
        self.event_cols = []
        self.missing_logged = set()  # endpoints missing from the stats at the last warning (left out of samples)
        self.unavailable = set()  # layers LANforge refuses to report (hidden GUI tab)
        self.pings, self.ping_cols, self.ping_seen = [], [], {}  # every ping once -> <csv stem>_ping.csv
        # WiFi messages (debugging): every one of the run's clients once -> <csv stem>_wifi_msgs.csv
        self.wifi_on, self.wifi, self.wifi_cols, self.wifi_seen = wifi_msgs, [], [], set()
        self.multithread = multithread
        self.probe_cache, self.probing = {}, False  # extended port stats, kept fresh by one thread (probes)
        # each endpoint's client port: from the toolbox name, else via its eid shelf.resource.port-index
        stats, ports = self.stats()
        idx = lambda v: tuple(re.findall(r"\d+", str(v or ""))[:3])  # noqa: E731  "1.030.0" -> ("1","030","0")
        by_idx = {tuple(int(x) for x in idx(r.get("port"))): eid for eid, r in ports.items()}
        self.pmap = {}
        self.sample_sources = []
        for name in names:
            m, row = rp.NAME_RE.match(name), stats.get(name, {})
            port = "1.%s.%s" % m.group(1, 2) if m else None
            if port not in ports:
                endpoint_index = idx(row.get("eid") or row.get("entity id"))
                port = by_idx.get(tuple(int(part) for part in endpoint_index))
            self.pmap[name] = port
            self.sample_sources.append((name, self.name_kinds[name], token_of(name), port))
        for port in self.watch:
            self.sample_sources.append(("", "", rp.PORT_RESET, port))
        monitored_ports = set(self.pmap.values()) | set(self.watch)
        self.client_names = client_display_names(self.lf, sorted(p for p in monitored_ports if p))
        targets = next((c.CONNS for c in self.layers.values() if hasattr(c, "CONNS")), {})
        suites = getattr(self.layers.get("l4"), "RUN_INFO", {})
        self.meta = {"endpoints": names, "port_reset": self.watch,
                     "client_names": self.client_names,
                     "port_reset_groups": {port: self.groups[port] for port in self.watch if port in self.groups},
                     "conns": {n: targets[n] for n in names if n in targets},
                     "duts": duts or {}, "pass_pct": None, "radios": self.radios(),
                     "suites": {t: v for t, v in suites.items() if any(token_of(n) == t for n in names)}}
        self.ext_ports = {p for p in monitored_ports if p}
        self.ext_parent = {p: str(r).split(" ")[0] for p, r in self.meta["radios"].items()}
        self.write_meta()
        if self.wifi_on:  # what LANforge holds now is from before this run: seen (no clock compare, clocks can differ)
            try:
                self.wifi_seen = {k for k, _ in self.wifi_read()}
            except Exception as e:
                self.log_event(logging.DEBUG, "WiFi messages not read: %s: %s", type(e).__name__, e)

    def radios(self):
        """{client port: "<radio> · <driver>"} once per run, e.g. 1.1.open0 -> "1.1.wiphy1 · mt7915e (7915)"
        (the report's client column shows which radio a station sits on, a real client's WiFi hardware)."""
        mine = set(self.pmap.values()) | set(self.watch)
        ports = self.keyed((self.lf.json_get("/port/all" + fields_query(("alias", "port", "parent dev"))) or {})
                      .get("interfaces"))
        self.all_ports = set(ports)  # every port on the LANforge: wifi_messages() tells client / other lines apart
        drv = {}
        for eid, r in (self.lf.json_get("/radiostatus/all") or {}).items():
            d = " ".join(str(r.get("driver", "") if isinstance(r, dict) else "").split("Driver: ")[-1]
                         .split(" Bus")[0].split())
            d = re.sub(r"\s*\(Unknown\)$", "", d)  # Android: "mt6771 (Unknown)"
            half = (len(d) - 3) // 2  # macOS names it twice: "Wi-Fi (0x14E4, 0x117) (Wi-Fi (0x14E4, 0x117))"
            if half > 0 and d[half:half + 2] == " (" and d[:half] == d[half + 2:-1]:
                d = d[:half]
            drv[eid] = "" if "Cannot Detect" in d else d
        out = {}
        for eid, r in ports.items():
            if eid in mine and r.get("parent dev"):
                radio = "%s.%s" % (eid.rsplit(".", 1)[0], r["parent dev"])
                out[eid] = " · ".join(x for x in (radio, drv.get(radio)) if x)
        return out

    def write_meta(self):
        """<stem>_run.json: what lf_l3_l4_report.py needs besides the CSV (endpoints, TCP connections, DUTs)."""
        os.makedirs(os.path.dirname(os.path.abspath(self.csv)), exist_ok=True)
        with open(os.path.splitext(self.csv)[0] + "_run.json", "w") as f:
            json.dump(self.meta, f, indent=1)

    def evaluate(self, pass_pct=80):
        """PASS/FAIL + <stem>_summary.csv from this run's files (lf_l3_l4_report.summarize). {name: passed}"""
        self.meta["pass_pct"] = pass_pct
        self.write_meta()
        results, self.summary = rp.summarize(self.csv, pass_pct, self.detailed)
        return results

    @staticmethod
    def timed_query(query):
        """Run one LANforge query and return its result with elapsed wall-clock seconds."""
        started = time.monotonic()
        result = query()
        return result, time.monotonic() - started

    def port_stats(self):
        """{port: row} containing the selected Port Manager fields for every port."""
        url = "/port/all" + fields_query(("alias", "port") + self.PORT_FIELDS)
        reply = self.lf.json_get(url) or {}
        return self.keyed(reply.get("interfaces"), key="alias")

    def stats(self, *, poll_wifi=False):
        """Query active traffic layers, Port Manager, and optionally WiFi messages concurrently."""
        endpoints = {}
        jobs = {}
        worker_count = len(self.samplers) + 1 + int(poll_wifi) + len(self.extended)
        started = time.monotonic()
        with ThreadPoolExecutor(max_workers=worker_count, thread_name_prefix="monitor-query") as pool:
            for kind, sampler in self.samplers.items():
                jobs[kind] = pool.submit(self.timed_query, sampler.stats)
            jobs["port"] = pool.submit(self.timed_query, self.port_stats)
            for kind, query in self.extended.items():
                jobs[kind] = pool.submit(self.timed_query, self.extended_query(kind, query))
            wifi_job = pool.submit(self.timed_query, self.wifi_read) if poll_wifi else None

        self.query_seconds = {}
        if wifi_job is not None:
            self.poll_wifi(wifi_job)
        ports = {}
        for kind, future in jobs.items():
            stats, seconds = future.result()
            self.query_seconds[kind] = seconds
            if kind == "port":
                ports = stats
                continue
            if kind in self.extended:
                self.ext_now[kind] = stats
                continue
            if stats is None:
                if kind not in self.unavailable:
                    self.unavailable.add(kind)
                    self.log_event(logging.WARNING, "%s stats unavailable from LANforge (GUI tab hidden): "
                                   "sampling the other layers", self.layers[kind].__name__)
            else:
                endpoints.update(stats)
        self.stats_seconds = time.monotonic() - started
        return endpoints, ports

    def sample(self):
        """One snapshot per endpoint: its layer's fields + Port Manager stats of its port (probe: commented out)."""
        ts = time.strftime("%Y-%m-%d %H:%M:%S")
        stats, ports = self.stats(poll_wifi=self.multithread and self.wifi_on)
        missing = []
        for name, kind in self.name_kinds.items():
            if name not in stats and kind not in self.unavailable:
                missing.append(name)
        self.record_missing_endpoints(missing, ts)
        # A missing endpoint has no data this second (not 0 bps): only its own row is left out, every other
        # endpoint and client keeps its sample. One missing endpoint no longer throws the whole sample away.
        missing_now = set(missing)
        if missing_now and missing_now != self.missing_logged:  # log when the set changes, not every second
            self.log_event(logging.WARNING, "%d endpoint(s) missing from the stats: left out of the samples, the "
                           "other %d kept; client and traffic details are in %s", len(missing_now),
                           len(self.name_kinds) - len(missing_now), self.fault_csv)
        self.missing_logged = missing_now
        # extended Port Manager (probe) stats are not collected for now (user, 2026-11-17); to bring them back,
        # uncomment this line and the ("probe", ...) entry below
        # probes = self.probes() if self.probe else {}
        rows = []
        # Each row holds the client's Port Manager fields and, for traffic, the endpoint's layer fields.
        for name, kind, test, port in self.sample_sources:
            if name in missing_now:
                continue
            row = {"timestamp": ts, "group": self.groups.get(port, ""), "test": test, "endpoint": name, "port": port,
                   "client name": self.client_names.get(port, port or name)}
            skip = self.SKIP_FIELDS.get(kind, ())
            own = {}
            for field, value in stats.get(name, {}).items():
                if not self.ONE_MIN.search(field) and field not in skip:
                    own[field] = value
            if kind == "gen" and test.startswith("ping") and "last results" in own:
                own.update(self.ping_rows(ts, port, name, own.pop("last results")))
            for field, value in own.items():
                if not field.startswith("_"):
                    row["%s.%s" % (kind, field)] = value
            for field, value in ports.get(port, {}).items():
                if field in self.PORT_FIELDS:
                    row["port." + field] = value
            # for field, value in probes.get(port, {}).items():
            #     if field not in self.SKIP_FIELDS["probe"]:
            #         row["probe." + field] = value
            rows.append(row)
        self.extended_rows(ts)
        return rows

    def extended_query(self, kind, query):
        """The query, or nothing once LANforge refused it (older LANforge without the endpoint): logged once."""
        def run():
            try:
                return query()
            except Exception as e:
                self.extended.pop(kind, None)
                self.log_event(logging.INFO, "Extended Port Manager %s not available (%s: %s): not collected",
                               kind, type(e).__name__, e)
                return {}
        return run

    def wifi_stats(self):
        """{client port: row} of /wifi-stats/all/ counters; a client without its own row gets its radio's
        ("source" says which, as the webGUI's generic_monitor does)."""
        by_id = {}
        for key, row in api_records(self.lf.json_get("/wifi-stats/all/")):
            for name in (row.get("entity id"), row.get("eid"), key):
                if name:
                    by_id.setdefault(str(name), row)
        out = {}
        for port in self.ext_ports:
            source = port if port in by_id else self.ext_parent.get(port)
            row = by_id.get(source) if source else None
            if row and any(_num(row.get(f)) for f in WIFI_STATS_FIELDS):
                out[port] = dict({f: row.get(f) for f in WIFI_STATS_FIELDS}, source=source)
        return out

    def mlo_links(self):
        """{client port: {link: row}} of /mlo/all for the run's MLO clients."""
        out = {}
        for key, row in api_records(self.lf.json_get("/mlo/all")):
            port = port_of_link(key, row) if "active" in row else None
            if port in self.ext_ports:
                link = str(row.get("eid") or key)
                out.setdefault(port, {})[link] = {f: row.get(f) for f in MLO_FIELDS}
        return out

    def extended_rows(self, ts):
        for port, row in self.ext_now.get("wifi_stats", {}).items():
            self.ext_rows["wifi_stats"].append(dict({"timestamp": ts, "port": port,
                                                     "client name": self.client_names.get(port, port)}, **row))
        for port, links in self.ext_now.get("mlo", {}).items():
            for link, row in links.items():
                self.ext_rows["mlo"].append(dict({"timestamp": ts, "port": port, "link": link,
                                                  "client name": self.client_names.get(port, port)}, **row))
        self.ext_now = {}

    def record_missing_endpoints(self, missing, timestamp):
        """Update one durable fault row per missing endpoint and mark previously missing endpoints recovered."""
        missing_now = set(missing)
        previously_missing = {name for name, streak in self.missing_streak.items() if streak > 0}

        for name in missing_now:
            streak = self.missing_streak.get(name, 0) + 1
            self.missing_streak[name] = streak
            port = self.pmap.get(name) or ""
            row = self.faults.get(name)
            if row is None:
                row = {
                    "first seen": timestamp,
                    "last seen": timestamp,
                    "occurrences": 0,
                    "max consecutive": 0,
                    "client": port,
                    "client name": self.client_names.get(port, port or name),
                    "traffic": token_of(name),
                    "layer": self.name_kinds.get(name) or kind_of(name),
                    "endpoint": name,
                    "reason": "endpoint missing from LANforge stats",
                    "recovered": "no",
                    "recovered at": "",
                }
                self.faults[name] = row
            row["last seen"] = timestamp
            row["occurrences"] += 1
            row["max consecutive"] = max(row["max consecutive"], streak)
            row["recovered"] = "no"
            row["recovered at"] = ""
            self.faults_dirty = True

        for name in previously_missing - missing_now:
            self.missing_streak[name] = 0
            row = self.faults[name]
            row["recovered"] = "yes"
            row["recovered at"] = timestamp
            self.faults_dirty = True

    WIFI_LAST = 1000  # newest messages read per sample (GET /wifi-msgs/last/N; LANforge has no "since" query)

    def wifi_messages(self, got=None):
        """New WiFi messages (supplicant / driver: scan, auth, assoc, 4-way, CQM, disconnect reasons) since the run
        started (the buffer at start is marked seen in __init__), once each, for the run's clients -> self.wifi rows {timestamp, resource, port, text}. Per message
        the port = its first word (sta0001 / IFNAME=sta0001 / wlan0:) on its resource; lines without one of the
        LANforge's ports (phy #N radio events, Android logcat lines tagged with the ADB serial) are kept when they
        come from a resource the run uses. A message can hold several texts (a list): one row each."""
        mine = {p for p in list(self.pmap.values()) + self.watch if p}
        resources = {p.rsplit(".", 1)[0] for p in mine}
        if got is None:
            got = self.wifi_read()
        new = [(k, m) for k, m in got if k not in self.wifi_seen]
        if self.wifi_seen and len(got) >= self.WIFI_LAST and len(new) == len(got):
            self.log_event(logging.WARNING, "More than %d WiFi messages since the last sample: some are missing "
                           "from %s", self.WIFI_LAST, os.path.basename(self.csv_stem_file("_wifi_msgs.csv")))
        for key, m in sorted(new, key=lambda kv: _num(kv[1].get("time-stamp"))):
            self.wifi_seen.add(key)
            res, ms = str(m.get("resource", "")), _num(m.get("time-stamp"))
            when = time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(ms / 1000)) + ".%03d" % (ms % 1000)
            texts = m.get("text")
            for text in (texts if isinstance(texts, list) else [texts]):
                first = (str(text or "").split() or [""])[0]
                port = "%s.%s" % (res, first.replace("IFNAME=", "").rstrip(":"))
                if port in mine or (res in resources and port not in self.all_ports):
                    self.wifi.append({"timestamp": when, "resource": res, "port": port if port in mine else "",
                                      "client name": self.client_names.get(port, port) if port in mine else "",
                                      "text": str(text or "").strip()})

    def wifi_read(self):
        """[(key, message)] of the newest WIFI_LAST WiFi messages; key = resource.time-stamp (unique)."""
        got = (self.lf.json_get("/wifi-msgs/last/%d" % self.WIFI_LAST) or {}).get("wifi-messages") or []
        return [kv for item in (got if isinstance(got, list) else [got]) for kv in item.items()]

    def csv_stem_file(self, suffix):
        return os.path.splitext(self.csv)[0] + suffix

    def log_event(self, level, message, *args):
        logger.log(level, message, *args)
        self.events.append({"timestamp": time.strftime("%Y-%m-%d %H:%M:%S"),
                            "level": logging.getLevelName(level), "message": message % args})

    def probes(self, refresh=10):
        """Extended port stats (signal, chains, tx/rx bitrate, MCS, ...) {port: {key: value}} from a cache. One
        background thread keeps it fresh: one POST /probe/1/<res>/<port> per client in turn (it probes and answers
        with the report, ~0.3-0.5 s; probe_ports 'all' does not fill these reports and GET /probe takes one port
        only, on 5.5.4), a round at most every `refresh` s (a real client takes seconds, Android ~30 s). Sampling
        never waits for it; one thread for any number of clients."""
        if not self.probing:
            self.probing = True

            def loop():
                while self.probing:
                    t0 = time.time()
                    for p in sorted({p for p in list(self.pmap.values()) + self.watch if p}):
                        answer = []
                        try:
                            self.lf.json_post("/probe/1/%s/%s" % tuple(p.split(".")[-2:]), {},
                                              response_json_list_=answer)
                            text = list(answer[0]["probe-results"][0].values())[0]["probe results"]
                        except Exception as e:  # keep the last values, try again next round
                            logger.debug("probe %s failed: %s", p, e)
                            continue
                        self.probe_cache[p] = {k.strip(): v.strip() for k, _, v in
                                               (line.partition(":") for line in text.splitlines())
                                               if k.strip() and v.strip()}
                    time.sleep(max(0.0, refresh - (time.time() - t0)))
            threading.Thread(target=loop, daemon=True).start()
        return dict(self.probe_cache)

    def save(self):
        if self.pings:
            append_csv(os.path.splitext(self.csv)[0] + "_ping.csv", self.pings, self.ping_cols)
            self.pings.clear()
        if self.wifi:
            append_csv(self.csv_stem_file("_wifi_msgs.csv"), self.wifi, self.wifi_cols)
            self.wifi.clear()
        for kind, ext in self.ext_rows.items():
            if ext:
                append_csv(self.csv_stem_file("_%s.csv" % kind), ext, self.ext_cols[kind])
                ext.clear()
        if self.rows:
            out = self.client_rows(self.rows)
            append_csv(self.csv, out, self.cols)
            self.saved += len(out)
            logger.debug("Saved %d rows (%d total, %d columns) to %s",
                         len(out), self.saved, len(self.cols), self.csv)
            self.rows.clear()
        if self.events:
            append_csv(self.csv_stem_file("_monitor_log.csv"), self.events, self.event_cols)
            self.events.clear()
        if self.faults_dirty:
            rows = sorted(self.faults.values(), key=lambda row: (row["traffic"], row["client"], row["endpoint"]))
            write_csv(self.fault_csv, rows)
            self.faults_dirty = False

    def run(self, duration=None, stop=None, on_sample=None):
        """Sample until `duration` (None = Ctrl+C) or the `stop` event; RAM holds at most one flush period. A failed
        sample saves what was collected and moves on."""
        self.interrupted = False
        end = time.time() + self.duration_seconds(duration) if duration else None
        self.log_event(logging.INFO, "Monitoring %d endpoints and %d port reset clients every %g s into %s",
                       len(self.pmap), len(self.watch), self.interval, self.csv)
        if self.client_names:
            logger.debug("Client labels %s", self.client_names)
        last_save = time.time()
        try:
            while (end is None or time.time() < end) and not (stop and stop.is_set()):
                t0 = time.time()
                try:
                    rows = self.sample()
                    if on_sample is not None:
                        on_sample(rows)
                    self.rows.extend(rows)
                except Exception as e:  # keep what we have on disk, then try the next sample
                    self.log_event(logging.WARNING, "Sample failed (%s: %s); saving what was collected, continuing",
                                   type(e).__name__, e)
                    self.save()
                if not self.multithread:
                    self.poll_wifi()
                elapsed = time.time() - t0
                self.cycle_count += 1
                self.cycle_total += elapsed
                self.cycle_min = elapsed if self.cycle_min is None else min(self.cycle_min, elapsed)
                self.cycle_max = max(self.cycle_max, elapsed)
                for source, seconds in self.query_seconds.items():
                    self.query_total[source] = self.query_total.get(source, 0.0) + seconds
                    self.query_count[source] = self.query_count.get(source, 0) + 1
                if elapsed > self.interval:
                    detail = ", ".join("%s %.2fs" % item for item in sorted(self.query_seconds.items()))
                    logger.debug("Sampling cycle %.2fs exceeds interval %gs (%s)", elapsed, self.interval, detail)
                if self.flush and time.time() - last_save >= self.flush:
                    self.save()
                    last_save = time.time()
                time.sleep(max(0, self.interval - elapsed))
        except KeyboardInterrupt:
            self.interrupted = True
            self.log_event(logging.INFO, "Monitor stopped by keyboard interrupt")
        finally:
            self.poll_wifi()  # the last messages (e.g. the disconnects at the end)
            if self.cycle_count:
                averages = ", ".join("%s %.2fs" % (source, self.query_total[source] / self.query_count[source])
                                     for source in sorted(self.query_total))
                self.log_event(logging.INFO,
                               "Sampling summary: %d cycles, %.2fs average, %.2fs min, %.2fs max (%s)",
                               self.cycle_count, self.cycle_total / self.cycle_count, self.cycle_min,
                               self.cycle_max, averages)
            self.log_event(logging.INFO, "Monitoring finished")
            self.save()
            self.probing = False  # the probe thread ends after its current round

    def poll_wifi(self, job=None):
        """Collect WiFi messages directly or from a scheduled read. Log failures without stopping sampling."""
        if not self.wifi_on:
            return
        try:
            if job is None:
                self.wifi_messages()
            else:
                messages, self.query_seconds["wifi"] = job.result()
                self.wifi_messages(messages)
        except Exception as e:
            self.log_event(logging.DEBUG, "WiFi messages not read: %s: %s", type(e).__name__, e)

    def ping_rows(self, ts, port, name, text):
        """Parse a ping endpoint's 'last results': every reply line once (the buffer repeats lines and starts
        mid-line) as {seq, rtt ms, sent, recv, dropped, min/avg/max rtt ms}; pings not seen before go to the ping
        file (one row per ping); the combined CSV row gets only the newest ping's seq / rtt / min / avg / max."""
        by_seq = {}
        for line in str(text or "").splitlines():
            m = {k: r.search(line) for k, r in self.PING_LINE.items()}
            if m["seq"] and m["rtt ms"]:
                seq = int(m["seq"].group(1))
                by_seq[seq] = dict({"seq": seq, "rtt ms": float(m["rtt ms"].group(1)), "sent": seq,
                                    "recv": int(m["recv"].group(1)) if m["recv"] else "",
                                    "dropped": int(m["dropped"].group(1)) if m["dropped"] else ""},
                                   **dict(zip(("min rtt ms", "avg rtt ms", "max rtt ms"),
                                              map(float, m["mam"].groups()))) if m["mam"] else {})
        lines = [by_seq[k] for k in sorted(by_seq)]
        if not lines:
            return {}
        last = self.ping_seen.get(name, 0)
        if lines[-1]["seq"] < last:  # endpoint restarted: sequence numbers begin again
            last = 0
        self.pings += [dict({"timestamp": ts, "client": port, "client name": self.client_names.get(port, port),
                             "endpoint": name}, **p) for p in lines if p["seq"] > last]
        self.ping_seen[name] = max(last, lines[-1]["seq"])
        newest = lines[-1]  # lfping's own counters: the Generic tab's rx pkts can stay 0 while replies come back
        out = {k: v for k, v in newest.items() if k not in ("sent", "recv", "dropped")}
        out.update({"ping recv": newest["recv"], "ping dropped": newest["dropped"]})
        return out

    @staticmethod
    def client_rows(rows):
        """One row per client per timestamp: each endpoint's stats as <token>.endpoint / <token>.<kind>.*, then
        the client's Port Manager + probe stats once (the same for every test on that client)."""
        out = {}
        for r in rows:
            client = r.get("port") or r["endpoint"]
            c = out.setdefault((r["timestamp"], client), {"group": r.get("group", ""),
                                                          "name": r.get("client name", client), "tests": [], "endp": {},
                                                          "port": {}})
            tag = r["test"] if r["test"] not in c["tests"] else r["endpoint"]  # same token twice: use names
            c["tests"].append(tag)
            c["endp"].update({"%s.%s" % (tag, k): v for k, v in r.items()
                              if k == "endpoint" or k.startswith(rp.LAYER)})
            c["port"].update({k: v for k, v in r.items() if k.startswith(("port.", "probe."))})
        return [dict({"timestamp": ts, "group": c["group"], "client": client, "client name": c["name"],
                      "tests": ",".join(c["tests"])},
                     **c["endp"], **c["port"]) for (ts, client), c in out.items()]
