#!/usr/bin/env python3
"""
NAME: lf_create_station.py

PURPOSE:
    One place to bring WiFi clients onto a network, virtual or real, with the same inputs:
      - every client (LANforge virtual station, Android, Linux, Windows, macOS) is one WiFi station
      - --device_list picks clients the same way for both kinds: all | virtual | real | OS | SSID |
        resource | port | hostname | serial  (comma separated, mix freely)
      - --ssid/--security/--passwd (+ enterprise options) apply to whatever was selected; the 802.1X set
        (enterprise_extra) is identical for virtual stations and every Linux real client
    New virtual stations are placed on LANforge radios chosen from the Resource Manager by free capacity
    (multi-resource aware); the plan is shown and confirmed before anything is created.
    Full CLI reference with verified examples and every option: lf_l3_l4_toolbox_CLI.md
    iOS is listed but cannot be configured remotely. Payloads follow StationProfile.create (virtual)
    and DeviceConfig.py (real clients).

EXAMPLES:
    ./lf_create_station.py --mgr 192.168.1.10 list                      # every client, virtual + real
    ./lf_create_station.py --mgr 192.168.1.10 radios                    # LANforge radios and free slots

    # 20 new virtual stations, radios auto-picked across all LANforge resources (asks to confirm)
    ./lf_create_station.py --mgr 192.168.1.10 create --num 20 --ssid lab --security wpa2 --passwd secret
    # ... or only on resource 1.2 / given radios, no prompt
    ./lf_create_station.py --mgr 192.168.1.10 create --num 6 --radio 1.2 --ssid lab --security wpa2 \
        --passwd secret --yes

    # point existing clients (virtual and real alike) at a network
    ./lf_create_station.py --mgr 192.168.1.10 connect --device_list all --ssid lab --security wpa2 --passwd secret
    ./lf_create_station.py --mgr 192.168.1.10 connect --device_list android,1.1.sta0000,lin-16 --ssid ent \
        --security wpa2_enterprise --passwd pw --eap_method TTLS --eap_identity user --key_mgmt WPA-EAP

    # groups and profiles (as DeviceConfig.py): each group of clients on its own SSID / BSSID
    ./lf_create_station.py --mgr 192.168.1.10 profiles --save \
        --profile "dut5g ssid=lab security=wpa2 passwd=secret bssid=aa:bb:cc:dd:ee:01"
    ./lf_create_station.py --mgr 192.168.1.10 groups --save --group "g5=1.1.sta0000,android,+4@1.2"
    ./lf_create_station.py --mgr 192.168.1.10 groups                     # groups + the clients they match now
    ./lf_create_station.py --mgr 192.168.1.10 groups --create            # numbered clients -> name -> pick numbers
    ./lf_create_station.py --mgr 192.168.1.10 dut                        # asks DUT name, SSID, encryption, password
    ./lf_create_station.py --mgr 192.168.1.10 dut --dut_name AP1 --ssid lab --passwd secret --security wpa2 --lanforge
    ./lf_create_station.py --mgr 192.168.1.10 connect --group_name g5 --profile_name dut5g --yes

    # radios, VAPs, VLANs, sniffing (as the webGUI's lf_modify_radio / create_vap / lf_sniff_radio)
    ./lf_create_station.py --mgr 192.168.1.10 set_radio --radio 1.1.wiphy0,1.1.wiphy1 --channel 36 --antenna 2x2
    ./lf_create_station.py --mgr 192.168.1.10 set_radio --radio 1.1.wiphy0 --channel AUTO     # back to auto
    ./lf_create_station.py --mgr 192.168.1.10 vap --radio 1.1.wiphy0 --num 2 --ssid lab-ap --security wpa2 \
        --passwd secret --channel 36 --bandwidth 80 --ip 192.168.50.1 --netmask 255.255.255.0
    ./lf_create_station.py --mgr 192.168.1.10 vap --delete 1.1.vap0000,1.1.vap0001
    ./lf_create_station.py --mgr 192.168.1.10 vlan --port 1.1.eth1 --vid 10,20 --dhcp
    ./lf_create_station.py --mgr 192.168.1.10 vlan --delete 1.1.eth1.10,1.1.eth1.20
    ./lf_create_station.py --mgr 192.168.1.10 sniff --radio 1.1.wiphy3 --channel 36 --bandwidth 80 \
        --duration 30 --local_outfile ./capture.pcap

    ./lf_create_station.py --mgr 192.168.1.10 disconnect --device_list real
    ./lf_create_station.py --mgr 192.168.1.10 delete --device_list 1.1.sta0000,1.1.sta0001   # virtual only

USE FROM OTHER TOOLBOX SCRIPTS (client toolbox; lf_l3_l4_toolbox.py uses it this way):
    lf_create_station = importlib.import_module("lf_create_station")  # with toolbox/ on sys.path
    clients = lf_create_station.list_clients(lf)                    # every client, virtual + real, one dict each
    os_of = lf_create_station.wifi_port(clients, "os")               # {port: OS}; wifi_port(lf) = {port: client}
    picked = lf_create_station.select_clients(clients, "1.1.sta0001,1.30.wlan0,Testing_wpa2")
    up = lf_create_station.connected(picked)                         # port up with an IP
    names = lf_create_station.create_from_args(lf, args)             # --num stations: radio plan, confirm, create
    plan = lf_create_station.plan_radios(lf_create_station.list_radios(lf), 4)
    lf_create_station.create_on_radios(lf, plan, cfg)                # cfg = {ssid, security, passwd, ...}
    lf_create_station.connect(lf, picked, cfg, mgr_ip)               # any client onto an SSID
    lf_create_station.disconnect(lf, picked); lf_create_station.delete_stations(lf, names)
    plan = lf_create_station.group_plan(args)                       # --group_name/--profile_name -> groups
    lf_create_station.apply_groups(lf, args, plan)                   # each on its profile; plan[i]["ports"]
    CLI pieces for a toolbox's parser: add_device_arg(p), add_wifi_args(p), add_create_args(p), add_group_args(p)
    Helpers: each(fn, items), keyed(json_items, key)

COPYRIGHT:
    Copyright (C) 2020-2026 Candela Technologies Inc
    License: Free to distribute and modify. LANforge systems must be licensed.
"""
import argparse
import csv
import importlib
import itertools
import logging
import os
import re
import shlex
import sys
import threading
import time
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

HERE = os.path.dirname(os.path.abspath(__file__))  # this folder: the toolbox scripts import each other by name
ROOT = os.path.abspath(os.environ.get("LANFORGE_SCRIPTS") or os.path.join(HERE, "..", ".."))  # lanforge-scripts
for _p in (HERE, ROOT):
    if _p not in sys.path:
        sys.path.insert(0 if _p == HERE else len(sys.path), _p)
if not os.path.isdir(os.path.join(ROOT, "py-json")):
    raise SystemExit("lanforge-scripts not found at %s: keep this folder in lanforge-scripts/py-scripts/ or set "
                     "LANFORGE_SCRIPTS=/path/to/lanforge-scripts" % ROOT)

LFUtils = importlib.import_module("py-json.LANforge.LFUtils")
add_sta = importlib.import_module("py-json.LANforge.add_sta")
set_port = importlib.import_module("py-json.LANforge.set_port")
realm = importlib.import_module("py-json.realm")
lf_logger_config = importlib.import_module("py-scripts.lf_logger_config")
Realm = realm.Realm

logger = logging.getLogger(__name__)

# add_sta flags for real laptops, from DeviceConfig.LAPTOPS.get_encoding
ENC_FLAGS = {
    "open": 0, "owe": 562949953421312, "owe_advanced": 564049498603520,
    "wpa": 16, "wpa_personal": 16, "psk": 16,
    "wpa2": 1024, "wpa2_personal": 1024, "psk2": 1024,
    "wpa3": 1099511627776, "wpa3_personal": 1099511627776, "psk3": 1099511627776,
    "wpa_enterprise": 33554448, "wpa2_enterprise": 33555456, "wpa3_enterprise": 1099545182208,
}
SECURITIES = sorted(ENC_FLAGS) + ["wep"]
ENT_HELP = {
    "eap_method": "EAP method: TTLS | PEAP | TLS | ... (EAP- prefix optional)",
    "eap_identity": "EAP identity / user name",
    "key_mgmt": "key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP",
    "pairwise": "pairwise (and group) cipher, e.g. CCMP, GCMP-256",
    "anonymous_identity": "outer anonymous identity (TTLS/PEAP)",
    "phase1": "phase1 (outer) options, e.g. peapver=0",
    "phase2": "phase2 (inner) auth, e.g. auth=MSCHAPV2",
    "ca_cert": "CA certificate path on the client",
    "private_key": "private key path on the client (TLS)",
    "client_cert": "client certificate path on the client (TLS)",
    "pk_passwd": "private key password (TLS)",
    "pac_file": "PAC file path (EAP-FAST)",
    "ieee80211u": "enable 802.11u (Interworking)",
    "enable_pkc": "enable PMKSA / opportunistic key caching",
    "bss_transition": "enable BSS transition (802.11v)",
    "power_save": "enable power save",
    "disable_ofdma": "disable OFDMA",
    "roam_ft_ds": "roam with FT over DS (802.11r)",
}
# MAC pattern for a Linux laptop WiFi port that has to be made again (as DeviceConfig): vendor bytes kept
LAPTOP_MAC = "xx:xx:xx:*:*:xx"
ENT_EXTRA_FLAGS = {"ieee80211u": 131072, "enable_pkc": 67108864, "bss_transition": 8796093022208,
                   "power_save": 34359738368, "disable_ofdma": 35184372088832, "roam_ft_ds": 140737488355328}
WECAN = "com.candela.wecan"
# Background scan for every client set up through create_stations (virtual stations, Linux laptops): the station keeps
# scanning while connected, so it can roam / band-steer on its own (as lf_roam_test.py --soft_roam). wpa_supplicant
# bgscan "<simple|learn>:<short s>:<signal dBm>:<long s>": every <short> s below <signal>, every <long> s above it.
# learn, not simple: on the mt7915e radios (192.168.245.117) "simple" made every station on the radio drop itself
# right after connecting, in a loop (re-checked 2026-11-13); "learn" stays connected and scans as set
DEFAULT_BGSCAN = "learn:30:-65:300"
BGSCAN = DEFAULT_BGSCAN  # --bgscan; a profile's bgscan= wins for its group
BGSCAN_HELP = ('background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): '
               'default "%s" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the '
               'channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; '
               '"simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it)' % DEFAULT_BGSCAN)


# ---- helpers ----

MAX_WORKERS = 24  # as the webGUI's create_station_parallel
WORKERS = None    # --workers: None = auto; a number is still capped by what the machine has free at that moment
_in_worker = threading.local()
_last_workers = [None]
try:
    import psutil  # optional: current CPU use; without it the 1-minute load average is used
    psutil.cpu_percent(None)  # first call starts the measurement window
except ImportError:
    psutil = None


def machine():
    """(hardware threads, physical cores, free threads) of the machine running the script, measured now."""
    threads = os.cpu_count() or 2
    cores = (psutil.cpu_count(logical=False) if psutil else None) or threads
    if psutil:
        busy = threads * psutil.cpu_percent(None) / 100.0  # CPU use since the last call
    else:
        try:
            busy = os.getloadavg()[0]
        except (AttributeError, OSError):
            busy = 0.0
    return threads, cores, max(0.0, threads - busy)


def auto_workers():
    """Request workers for the next parallel step: 4 per free hardware thread (the requests mostly wait on the
    network), at least 2, at most MAX_WORKERS, and never more threads than the process may still start."""
    threads, cores, free = machine()
    n = max(2, min(MAX_WORKERS, int(round(4 * free))))
    try:
        import resource
        soft = resource.getrlimit(resource.RLIMIT_NPROC)[0]
        if soft != resource.RLIM_INFINITY:
            n = max(1, min(n, (soft - threading.active_count()) // 4))
    except (ImportError, ValueError, OSError):
        pass
    return n, threads, cores, free


WORKERS_HELP = ("LANforge requests sent at the same time (create / configure / start / delete). auto (default) = "
                "decided before every parallel step: 4 per free hardware thread of this machine, 2-%d; "
                "a number = at most that many, still capped by what is free" % MAX_WORKERS)


def set_bgscan(value):
    """--bgscan: None = default, off/none/0 = no background scan, anything else = the wpa_supplicant bgscan value."""
    global BGSCAN
    BGSCAN = DEFAULT_BGSCAN if value in (None, "", "default") else value
    return BGSCAN


def _bgscan(cfg):
    value = str(cfg.get("bgscan") or BGSCAN).strip().strip('"')
    return "" if value.lower() in ("off", "none", "no", "0", "false") else value


def set_workers(n):
    """--workers: 'auto' / None = decided before every parallel step, a number = at most that many (still capped
    by what the machine has free at that moment). Returns the number the next step would use."""
    global WORKERS
    WORKERS = None if n in (None, "auto", "0", 0) else int(n)
    return workers_now(log=True)


def workers_now(log=False):
    auto, threads, cores, free = auto_workers()
    n = auto if WORKERS is None else max(1, min(WORKERS, auto))
    if log or n != _last_workers[0]:
        logger.info("request workers %d (%s; this machine: %d threads, %d cores, %.1f threads free)", n,
                    "auto" if WORKERS is None else "--workers %d, capped" % WORKERS if n < WORKERS
                    else "--workers %d" % WORKERS, threads, cores, free)
        _last_workers[0] = n
    return n


def each(fn, items):
    """fn over items with a pool of workers_now() threads (create_station_parallel style), results in item order.
    Inside a worker (an each() within an each()) and with one item or WORKERS 1 it runs in the calling thread, so
    the number of threads never multiplies."""
    items = list(items)
    if len(items) <= 1 or getattr(_in_worker, "on", False):
        return [fn(i) for i in items]
    n = workers_now()  # decided now, from the CPU free at this moment
    if n <= 1:
        return [fn(i) for i in items]

    def work(i):
        _in_worker.on = True
        try:
            return fn(i)
        finally:
            _in_worker.on = False
    with ThreadPoolExecutor(max_workers=min(n, len(items))) as ex:
        return list(ex.map(work, items))


def keyed(items, key="name"):
    """Normalize LANforge JSON: one entity comes back flat, many as [{name: {...}}]."""
    if not items:
        return {}
    if isinstance(items, dict):
        return {items.get(key): items}
    return {k: v for item in items for k, v in item.items()}


def _has_ip(p):
    return p.get("ip") not in (None, "", "0.0.0.0")


def is_enterprise(security):
    return security.endswith("_enterprise")


ENT_OPTIONAL = ("anonymous_identity", "phase1", "phase2", "ca_cert", "private_key", "client_cert", "pk_passwd",
                "pac_file")


def enterprise_extra(cfg):
    """802.1X set_wifi_extra fields - one set for every Linux-based client (virtual stations and Linux laptops)."""
    data = {"key_mgmt": cfg.get("key_mgmt"), "pairwise": cfg.get("pairwise"), "group": cfg.get("pairwise"),
            "eap": (cfg.get("eap_method") or "").replace("EAP-", ""), "identity": cfg.get("eap_identity"),
            "password": cfg.get("passwd")}
    data.update({k: cfg[k] for k in ENT_OPTIONAL if cfg.get(k)})
    return data


def base_security(security):
    """wpa2_enterprise / wpa2_personal / psk2 -> wpa2 (what StationProfile.use_security understands)."""
    s = security.replace("_enterprise", "").replace("_personal", "").replace("owe_advanced", "owe")
    return {"psk": "wpa", "psk2": "wpa2", "psk3": "wpa3"}.get(s, s)


# ---- clients: one model for virtual and real ----
# {kind: virtual|real, os, eid (resource), port (wifi station eid), name, radio?, serial?, user?, adb_res?}

def _wifi_ports(ports):
    """{resource_eid: wifi port eid}: per resource, the up WiFi port with an IP (wlan0/en0), never p2p*."""
    best = {}
    for eid, p in ports.items():
        if not p.get("parent dev") or p.get("phantom") or p.get("alias", "").startswith("p2p"):
            continue
        res, score = eid.rsplit(".", 1)[0], (not p.get("down"), _has_ip(p))
        if res not in best or score > best[res][0]:
            best[res] = (score, eid)
    return {res: eid for res, (_, eid) in best.items()}


def _os_name(r):
    hw = r.get("hw version", "")
    if "Apple" in hw:
        return "iOS" if r.get("device type") == "IOS" else "macOS"
    return "Windows" if "Win" in hw else "Linux" if "Lin" in hw else hw


def list_resources(lf):
    """Return LANforge resources keyed by EID for both list and single-resource replies."""
    reply = lf.json_get("/resource/all") or {}
    return {eid: row for eid, row in keyed(reply.get("resources") or reply.get("resource"), key="eid").items()
            if eid}


def client_display_names(lf, ports):
    """Map WiFi port IDs to Resource Manager device names or short virtual station names."""
    try:
        resources = list_resources(lf)
    except (OSError, ValueError):
        logger.warning("Resource Manager names are unavailable. Using the port IDs in the results.")
        return {}
    names = {}
    for port in ports:
        if not port or port.count(".") < 2:
            continue
        resource, alias = port.rsplit(".", 1)
        row = resources.get(resource) or {}
        if row.get("ct-kernel"):
            if re.fullmatch(r"sta\d+", alias):
                names[port] = alias
        else:
            name = str(row.get("user") or "").strip() or str(row.get("hostname") or "").strip()
            if name:
                names[port] = name
    return names


def list_clients(lf):
    """Every WiFi client: virtual stations on LANforge resources + real clients (Android via /adb, laptops)."""
    ports = keyed((lf.json_get("/port/all") or {}).get("interfaces"), key="alias")
    resources = list_resources(lf)
    lanforge = {eid for eid, r in resources.items() if r.get("ct-kernel")}
    wifi = _wifi_ports(ports)
    clients = []
    for eid, p in ports.items():
        res = eid.rsplit(".", 1)[0]
        if res in lanforge and p.get("port type") == "WIFI-STA" and not p.get("phantom"):
            clients.append({"kind": "virtual", "os": "LANforge", "eid": res, "port": eid, "name": p.get("alias"),
                            "radio": "%s.%s" % (res, p.get("parent dev"))})
    for name, d in keyed((lf.json_get("/adb/all") or {}).get("devices")).items():  # the Interop tab
        if str(d.get("phantom")).lower() == "true":
            continue
        _, adb_res, serial = name.split(".")
        eid = d.get("resource-id", "")  # empty until the WE-CAN app registers the device
        clients.append({"kind": "real", "os": d.get("device-type") or "Android", "eid": eid, "port": wifi.get(eid),
                        "name": d.get("user-name") or serial, "serial": serial, "user": d.get("user-name"),
                        "adb_res": adb_res,
                        # Interop tab rule: an ADB device that is not phantom is configured over ADB even while its
                        # WE-CAN app / resource is offline (configuring starts the app); phantom ones are skipped above
                        "app_offline": bool(resources.get(eid, {}).get("phantom")) if eid else True})
    adb_eids = {c["eid"] for c in clients if c["kind"] == "real" and c["eid"]}
    for eid, r in resources.items():
        android = r.get("device type") == "Android"
        if eid in lanforge or eid in adb_eids or r.get("phantom") or (r.get("user") and not android):
            continue  # LANforge itself, Android already listed via /adb, or offline
        if android:  # Android (WE-CAN app) with no ADB attachment on this LANforge
            clients.append({"kind": "real", "os": "Android", "eid": eid, "port": wifi.get(eid),
                            "name": r.get("user") or r.get("hostname"), "user": r.get("user")})
            continue
        os_ = _os_name(r)
        # Linux without a WiFi station port (deleted): DeviceConfig's default sta0 is made on its radio by connect;
        # no radio port (no WiFi device, e.g. 1.93) -> no port, skipped
        port = wifi.get(eid) or ("%s.sta0" % eid if os_ == "Linux" and "%s.wiphy0" % eid in ports else None)
        parent = ports.get(port, {}).get("parent dev") or "wiphy0"
        clients.append({"kind": "real", "os": os_, "eid": eid, "port": port, "name": r.get("hostname"),
                        "radio": "%s.%s" % (eid, parent), "new_port": bool(port) and port not in ports})
    for c in clients:  # which network each client is on right now (app offline: unknown -> none)
        p = ports.get(c["port"], {}) if not c.get("app_offline") else {}
        c["ssid"], c["ip"] = (p.get("ssid") or None), (p.get("ip") if _has_ip(p) and not p.get("down") else None)
        c["ap"] = p.get("ap") if c["ip"] else None
    return clients


def print_clients(clients):
    """Show virtual and real client ports and their current Wi-Fi connection."""
    row = "%-8s %-9s %-6s %-14s %-18s %-17s %-15s %s"
    fields = ("kind", "os", "eid", "port", "ssid", "bssid", "ip", "name")
    print(row % fields)
    for client in sorted(clients, key=lambda c: (c.get("ssid") or "~", c["kind"], c["os"])):
        print(row % tuple(client.get("ap" if field == "bssid" else field) or "-" for field in fields))


def wifi_port(clients, field=None):
    """{port: client} of the clients with a WiFi port, or {port: client[field]}, e.g. wifi_port(lf, "os").
    clients = a list_clients() result, or the Realm to read them from."""
    if not isinstance(clients, list):
        clients = list_clients(clients)
    return {c["port"]: c[field] if field else c for c in clients if c.get("port")}


def connected(clients):
    """Clients that are on a network now (WiFi port up with an IP); logs the rest."""
    off = [c for c in clients if not c.get("ip")]
    for c in off:
        logger.warning("Skipping %s %s %s: %s", c["kind"], c["os"], c["port"] or c["name"],
                       "WE-CAN app offline (configure it to start the app)" if c.get("app_offline") else
                       "not connected (ssid %s)" %
                       (c.get("ssid") or "-"))
    return [c for c in clients if c.get("ip")]


SELECT_FIELDS = ("kind", "os", "ssid", "eid", "port", "name", "serial", "user")


def select_clients(clients, device_list):
    """device_list: 'all' or comma list of virtual/real, OS, SSID, resource eid, port eid, name, serial, user."""
    raw = {s.strip() for s in device_list.split(",") if s.strip()}
    keys = {k.lower() for k in raw}
    fields = [f for f in SELECT_FIELDS if f != "ssid"]

    def match(c):  # SSIDs are case-sensitive (Test_Wifi != Test_WiFi); everything else is not
        return "all" in keys or c.get("ssid") in raw or keys & {str(c.get(f) or "").lower() for f in fields}
    return [c for c in clients if match(c)]


# ---- LANforge radios (Resource Manager) ----

def list_radios(lf):
    """[{radio, driver, caps, max, used, free}] for non-phantom radios on LANforge resources."""
    lanforge = {eid for eid, r in list_resources(lf).items() if r.get("ct-kernel")}
    out = []
    for eid, r in (lf.json_get("/radiostatus/all") or {}).items():
        if not isinstance(r, dict) or r.get("phantom") or eid.rsplit(".", 1)[0] not in lanforge:
            continue
        mx = int(r.get("max_sta") or 0)
        used = int(r.get("stations_up") or 0) + int(r.get("stations_down") or 0)
        out.append({"radio": eid, "driver": r.get("driver", "").split("Driver: ")[-1].split(" Bus")[0],
                    "caps": r.get("capabilities", ""), "max": mx, "used": used, "free": max(mx - used, 0)})
    return sorted(out, key=lambda r: LFUtils.name_to_eid(r["radio"])[:2] + [int(r["radio"].split("wiphy")[-1])])


def plan_radios(radios, num, radio_spec=None):
    """Spread `num` new stations over radios by free capacity. radio_spec: None/'auto', resources or radios."""
    if radio_spec and radio_spec != "auto":
        keys = {k.strip() for k in radio_spec.split(",")}
        radios = [r for r in radios if r["radio"] in keys or r["radio"].rsplit(".", 1)[0] in keys]
    free = {r["radio"]: r["free"] for r in radios}
    if sum(free.values()) < num:
        raise SystemExit("Only %d free station slots on %s, need %d" % (sum(free.values()), list(free), num))
    plan = Counter()
    for _ in range(num):  # one at a time: fewest new stations first (spreads radios/resources), then most room
        radio = min((k for k in free if free[k] > plan[k]), key=lambda k: (plan[k], plan[k] - free[k]))
        plan[radio] += 1
    return dict(plan)


def confirm_plan(radios, plan, assume_yes=False):
    """Print the radio plan from the Resource Manager and ask before creating."""
    print("\n%-12s %-22s %-14s %5s %5s %5s" % ("radio", "driver", "capabilities", "max", "used", "+new"))
    for r in radios:
        if r["radio"] in plan:
            print("%-12s %-22s %-14s %5d %5d %5d" % (r["radio"], r["driver"][:22], r["caps"][:14], r["max"],
                                                    r["used"], plan[r["radio"]]))
    print("total new stations: %d\n" % sum(plan.values()))
    if assume_yes:
        return True
    if not sys.stdin.isatty():
        raise SystemExit("Not a terminal: re-run with --yes to accept the plan")
    return input("Create these stations? [y/N] ").strip().lower() in ("y", "yes")


# ---- virtual stations ----

def free_station_names(lf, radio, num, prefix="sta", start="auto", exclude=()):
    """Next unused '<prefix>NNNN' names. Auto begins at zero and skips every number already in use."""
    shelf, resource = LFUtils.name_to_eid(radio)[:2]
    pattern = re.compile(r"^%s\.%s\.%s(\d+)$" % (shelf, resource, re.escape(prefix)))
    eids = list(keyed((lf.json_get("/port/list?fields=alias") or {}).get("interfaces"))) + list(exclude)
    used = {int(m.group(1)) for m in map(pattern.match, eids) if m}
    if start in (None, "auto"):
        start = 0
    free = (i for i in itertools.count(start) if i not in used)
    return ["%s.%s.%s%04d" % (shelf, resource, prefix, next(free)) for _ in range(num)]


def _station_profile(lf, cfg, mode=0):
    """StationProfile from the generic WiFi config (personal or enterprise), as stock create_station.py does."""
    sp = lf.new_station_profile()
    sp.use_security(base_security(cfg["security"]), cfg["ssid"], cfg.get("passwd") or "[BLANK]")
    sp.mode = mode
    sp.bssid = cfg.get("bssid") or "DEFAULT"  # lock to one AP radio (DUT BSSID); DEFAULT = any
    sp.set_command_flag("add_sta", "create_admin_down", 1)
    sp.set_command_param("set_port", "report_timer", 1500)
    sp.set_command_flag("set_port", "rpt_timer", 1)
    # StationProfile turns 802.11u on by default; stock create_station.py/DeviceConfig only on request
    sp.set_command_flag("add_sta", "80211u_enable", 1 if cfg.get("ieee80211u") else 0)
    if is_enterprise(cfg["security"]):
        sp.set_command_flag("add_sta", "8021x_radius", 1)
        if "wpa3" in cfg["security"]:
            sp.set_command_param("add_sta", "ieee80211w", 2)
        sp.set_wifi_extra()
        sp.wifi_extra_data.update(enterprise_extra(cfg))
    return sp


def _sta_payloads(sp, radio):
    """add_sta / set_port / set_wifi_extra payloads from a configured StationProfile (as StationProfile.create)."""
    shelf, resource, rport = LFUtils.name_to_eid(radio)[:3]
    suppress = {"suppress_preexec_cli": "yes", "suppress_preexec_method": 1}
    add = dict(sp.add_sta_data, shelf=shelf, resource=resource, radio=rport, ap=sp.bssid, mode=sp.mode,
               flags=sp.add_named_flags(sp.desired_add_sta_flags, add_sta.add_sta_flags),
               flags_mask=sp.add_named_flags(sp.desired_add_sta_flags_mask, add_sta.add_sta_flags), **suppress)
    setp = dict(sp.set_port_data, shelf=shelf, resource=resource,
                current_flags=sp.add_named_flags(sp.desired_set_port_current_flags, set_port.set_port_current_flags),
                interest=sp.add_named_flags(sp.desired_set_port_interest_flags, set_port.set_port_interest_flags),
                **suppress)
    extra = dict(sp.wifi_extra_data, shelf=shelf, resource=resource) if sp.wifi_extra_data_modified else None
    return add, setp, extra


def create_stations(lf, radio, names, cfg, mode=0, timeout=120, wait_ip=True, mac=None, keep_mac=False):
    """Parallel add_sta -> wait ports -> set_port (+wifi_extra) -> admin up. Also re-configures existing stations,
    virtual or a real Linux client's WiFi port (same config path). New stations get a random MAC (the profile's
    pattern, or `mac`); keep_mac (existing ports): no mac in add_sta, LANforge keeps the port's MAC (a pattern
    there is refused: "Cannot change MAC address with the 'add-vwifi' command")."""
    add, setp, extra = _sta_payloads(_station_profile(lf, cfg, mode), radio)
    bits = sum(v for k, v in ENT_EXTRA_FLAGS.items() if cfg.get(k))
    add.update(flags=add["flags"] | bits, flags_mask=add["flags_mask"] | bits, **({"mac": mac} if mac else {}))
    if keep_mac:
        add.pop("mac", None)
    short = lambda n: n.split(".")[-1]  # noqa: E731
    t0 = time.time()
    each(lambda n: lf.json_post("/cli-json/add_sta", dict(add, sta_name=short(n))), names)
    # set_port before the port exists gets dropped, so wait in between (see webGUI create_station_parallel)
    if not LFUtils.wait_until_ports_appear(lf.lfclient_url, names, timeout=timeout):
        raise RuntimeError("Stations did not appear: %s" % names)
    each(lambda n: lf.json_post("/cli-json/set_port", dict(setp, port=short(n))), names)
    if extra:
        each(lambda n: lf.json_post("/cli-json/set_wifi_extra", dict(extra, port=short(n))), names)
    set_bgscan_on(lf, names, _bgscan(cfg))
    each(lf.admin_up, names)
    if wait_ip and not lf.wait_for_ip(names, timeout_sec=timeout):
        logger.warning("Not all stations got an IP")
    logger.info("%d station(s) on %s in %.1fs", len(names), radio, time.time() - t0)
    logger.debug("Stations on %s: %s", radio, names)
    return names


def set_bgscan_on(lf, names, value):
    """Background scan on these ports, before they come up. set_wifi_custom appends, so clear first ([BLANK]); an
    empty value only clears."""
    def one(n):
        shelf, resource, port = LFUtils.name_to_eid(n)[:3]
        base = {"shelf": shelf, "resource": resource, "port": port, "type": "NA"}
        lf.json_post("/cli-json/set_wifi_custom", dict(base, text="[BLANK]"))
        if value:
            lf.json_post("/cli-json/set_wifi_custom", dict(base, text='bgscan="%s"' % value))
    each(one, names)
    logger.info("Background scan %s on %d port(s)", value or "off", len(names))


def create_on_radios(lf, plan, cfg, prefix="sta", start="auto", mode=0, timeout=120):
    """plan {radio: count}: names allocated up front (no clashes on a shared resource), radio after radio, then one
    wait for every new station's IP."""
    jobs, taken = [], []
    for radio, count in plan.items():
        names = free_station_names(lf, radio, count, prefix, start, exclude=taken)
        taken += names
        jobs.append((radio, names))
    names = [n for radio, mine in jobs for n in create_stations(lf, radio, mine, cfg, mode, timeout, wait_ip=False)]
    if names and not lf.wait_for_ip(names, timeout_sec=timeout):
        logger.warning("Not all stations got an IP")
    return names


def delete_stations(lf, names):
    each(lambda n: lf.rm_port(n, check_exists=True), names)
    return LFUtils.wait_until_ports_disappear(base_url=lf.lfclient_url, port_list=names)


def _port_num(eid):
    """shelf.resource.port as numbers: a port's 'port' field (1.1.03) or an endpoint's eid (1.1.3.3.1)."""
    parts = str(eid or "").split(".")[:3]
    return tuple(int(n) for n in parts) if len(parts) == 3 and all(n.isdigit() for n in parts) else None


def traffic_on(lf, ports):
    """(CXs, endpoints) with an endpoint on any of `ports`: L3 / multicast from /cx + /endp (an L3 CX takes both
    its endpoints, the upstream side too), L4 / Generic as CX_<endpoint>. Matched by the endpoint's eid, which
    starts with its port's shelf.resource.port; other users' traffic on other ports is left alone."""
    def get(url, key, alternate=None):
        try:
            reply = lf.json_get(url) or {}
            return keyed(reply.get(key) or reply.get(alternate))
        except Exception:  # noqa: BLE001  e.g. /generic/list while the Generic tab is hidden
            return {}
    info = get("/port/all?fields=alias,port", "interfaces")
    where = {_port_num(info[p].get("port")) for p in ports if p in info} - {None}
    if not where:
        return [], []
    def on(url, key, alternate=None):  # noqa: E306
        return {r.get("name") or k for k, r in get(url, key, alternate).items()
                if isinstance(r, dict) and _port_num(r.get("eid")) in where}
    l3 = on("/endp/all?fields=name,eid", "endpoint")
    other = on("/layer4/all?fields=name,eid", "endpoint") | on(
        "/generic/list?fields=name,eid", "endpoints", "endpoint"
    )
    cx_all = {k: c for k, c in (lf.json_get("/cx/all") or {}).items() if isinstance(c, dict)}
    cxs = {k for k, c in cx_all.items() if l3 & set(c.get("endpoints") or [])}
    endps = l3 | other | {e for k in cxs for e in cx_all[k].get("endpoints") or []}
    return sorted(cxs | {"CX_" + n for n in other}), sorted(endps)


def delete_traffic(lf, ports):
    """Stop and remove every CX / endpoint on `ports` (traffic_on), CXs first: an endpoint is still 'in' its CX
    until the CX is gone. Returns (CXs, endpoints) removed."""
    cxs, endps = traffic_on(lf, ports)
    each(lf.stop_cx, cxs)
    each(lf.rm_cx, cxs)
    each(lf.rm_endp, endps)
    return cxs, endps


# ---- real clients (payloads from DeviceConfig.py) ----

def _adb(lf, d, cmd):
    lf.json_post("/cli-json/adb", {"shelf": 1, "resource": d["adb_res"], "adb_id": d["serial"],
                                   "key": 8, "adb_cmd": cmd})


def _wecan_cmd(d, cfg, server_ip):
    """WE-CAN start intent, same as DeviceConfig.ADB_DEVICES.configure_wifi."""
    cmd = ('shell am start -n %s/%s.StartupActivity --es auto_start 1 --es username %s --es serverip %s '
           '--es ssid \\"%s\\" --es password \\"%s\\" ' % (WECAN, WECAN, d["user"], server_ip,
                                                          cfg["ssid"], cfg["passwd"]))
    if is_enterprise(cfg["security"]):
        enc = cfg["security"].replace("_enterprise", "-ent")
        return cmd + ("--es encryption %s --es eap_method %s --es eap_user %s --es eap_passwd %s "
                      "--es app_flags 1 --es auto_wifi 1" % (enc, cfg.get("eap_method"),
                                                             cfg.get("eap_identity"), cfg["passwd"]))
    return cmd + "--es encryption %s --es auto_wifi 1 --es app_flags 0" % cfg["security"]


def _android_forget(lf, devs):
    each(lambda d: _adb(lf, d, "shell am force-stop " + WECAN), devs)
    each(lambda d: lf.json_post("/cli-json/clear_wifi_profiles",
                                     {"shelf": 1, "resource": d["adb_res"], "id": d["serial"], "type": "adb"}), devs)


def configure_android(lf, devs, cfg, server_ip):
    logger.info("Connecting %d Android client(s) over ADB to %s; WE-CAN reports to %s", len(devs), cfg["ssid"],
                server_ip)
    logger.debug("Android clients over ADB: %s", [d["name"] for d in devs])
    _android_forget(lf, devs)
    each(lambda d: _adb(lf, d, "shell svc wifi enable"), devs)
    each(lambda d: _adb(lf, d, _wecan_cmd(d, cfg, server_ip)), devs)


def _laptop_set_port(d, flags, interest):
    shelf, resource, port = LFUtils.name_to_eid(d["port"])[:3]
    return {"shelf": shelf, "resource": resource, "port": port, "report_timer": 1,
            "current_flags": flags, "interest": interest}


def _laptop_add_sta(d, cfg):
    shelf, resource, port = LFUtils.name_to_eid(d["port"])[:3]
    ent = is_enterprise(cfg["security"]) or cfg["security"] == "owe_advanced"
    flags = ENC_FLAGS[cfg["security"]] + (sum(v for k, v in ENT_EXTRA_FLAGS.items() if cfg.get(k)) if ent else 0)
    data = {"shelf": shelf, "resource": resource, "radio": "wiphy0", "sta_name": port, "flags": flags,
            "ssid": cfg["ssid"], "ieee80211w": cfg.get("ieee80211w", 1) if ent else 1}
    if not ent:
        data["key"] = cfg["passwd"]
    if cfg.get("bssid"):
        data["ap"] = cfg["bssid"]
    return data  # no mac: the laptop's WiFi port exists, LANforge keeps its MAC


def configure_laptops(lf, devs, cfg, step_wait=5):
    """Windows/macOS agents: port up -> add_sta -> DHCP + up (DeviceConfig.connectivity, minus fixed sleeps)."""
    post = lambda data: lf.json_post("/cli-json/set_port", data)  # noqa: E731
    each(post, [_laptop_set_port(d, 0, 92291074) for d in devs])
    each(lambda data: lf.json_post("/cli-json/add_sta", data), [_laptop_add_sta(d, cfg) for d in devs])
    time.sleep(step_wait)  # let the agents apply the profile
    each(post, [_laptop_set_port(d, 2147483648, 92291074) for d in devs])


# ---- generic: any selected client ----

def _split(devs):
    """-> (stations, android, laptops): stations = virtual + Linux real clients (same config path)."""
    stations = [d for d in devs if d["kind"] == "virtual" or d["os"] == "Linux"]
    android = [d for d in devs if d["os"] == "Android" and d.get("serial")]  # over ADB (phantom ADB: not listed)
    laptops = [d for d in devs if d["os"] in ("Windows", "macOS") and d.get("port")]
    skipped = [d for d in devs if d not in stations + android + laptops]
    for d in skipped:
        logger.warning("Skipping %s %s: %s", d["os"], d["name"],
                       "no remote config for iOS" if d["os"] == "iOS" else
                       "no ADB device on this LANforge (set its WiFi in the WE-CAN app)" if d["os"] == "Android"
                       else "no WiFi port")
    return stations, android, laptops


def wait_connected(lf, devs, ssid, timeout=120, bssid=None):
    """Poll until each client's WiFi port has an IP on `ssid` (and on `bssid` when given). Returns
    ({port: ip or None}, {port: BSSID it is on})."""
    end, status, aps = time.time() + timeout, {}, {}
    while True:
        ports = keyed((lf.json_get("/port/all?fields=alias,ip,ssid,ap,down") or {}).get("interfaces"), key="alias")
        for d in devs:
            p = ports.get(d["port"], {})
            aps[d["port"]] = p.get("ap") or ""
            # Android without location permission reports '<unknown ssid>' while connected
            ok = (_has_ip(p) and p.get("ssid") in (ssid, "<unknown ssid>") and not p.get("down")
                  and (not bssid or aps[d["port"]].lower() == bssid.lower()))
            status[d["port"]] = p["ip"] if ok else None
        if all(status.values()) or time.time() > end:
            return status, aps
        time.sleep(2)


def app_server(lf, args):
    """Where the Android WE-CAN app reports to: --server_ip, else the --upstream port's IP (LANforge on the phones'
    network), else --mgr. A --mgr the phones cannot reach leaves them configured but phantom (seen on .117:
    192.168.245.117 vs the 172.16.x test network, upstream 1.1.eth2 = 172.16.0.1)."""
    if getattr(args, "server_ip", None):
        return args.server_ip
    up = getattr(args, "upstream", None)
    if up:
        shelf, resource, port = LFUtils.name_to_eid(up)[:3]
        ip = ((lf.json_get("/port/%s/%s/%s?fields=ip" % (shelf, resource, port)) or {}).get("interface") or {}).get("ip")
        if ip and ip != "0.0.0.0":
            return ip
    return args.mgr


def connect(lf, devs, cfg, server_ip, timeout=120, wait=True):
    """Put every selected client (virtual or real) on cfg's network, then (wait) wait for IPs. Returns {port: ip}."""
    stations, android, laptops = _split(devs)
    by_radio = defaultdict(list)
    for d in stations:
        by_radio[(d["radio"], d["kind"], bool(d.get("new_port")))].append(d["port"])
    # existing ports: keep their MAC (no mac in add_sta); a Linux laptop whose WiFi port was deleted gets it made
    # again with DeviceConfig's MAC pattern (add_sta without a MAC cannot create a port: "'NA' for MAC address")
    jobs = [lambda r=r, n=n, new=new: create_stations(lf, r, n, cfg, timeout=timeout, wait_ip=False,
                                                     mac=LAPTOP_MAC if new else None, keep_mac=not new)
            for (r, _, new), n in by_radio.items()]
    for d in stations:
        if d.get("new_port"):
            logger.info("%s %s: no WiFi port, creating %s on %s", d["os"], d["name"], d["port"], d["radio"])
    if android:
        jobs.append(lambda: configure_android(lf, android, cfg, server_ip))
    if laptops:
        jobs.append(lambda: configure_laptops(lf, laptops, cfg))
    if android and cfg.get("bssid"):
        logger.warning("Android (WE-CAN) cannot lock a BSSID: %s join any %s AP; checked against %s after connect",
                       [d["name"] for d in android], cfg["ssid"], cfg["bssid"])
    def run(job):  # one client / radio failing (e.g. its WiFi port never appears) must not stop the others
        try:
            job()
        except Exception as e:
            logger.warning("connect step failed, continuing: %s: %s", type(e).__name__, e)
    each(run, jobs)
    if not wait:
        return {}
    if android:  # the app restarts with the new config: its port is phantom (stale IP) until it reports back
        deadline, back = time.time() + timeout, {}
        while time.time() < deadline:
            back = {c["serial"]: c for c in list_clients(lf) if c.get("serial") and c.get("ip")}
            if all(d["serial"] in back for d in android):
                break
            time.sleep(3)
        for d in android:
            if d["serial"] in back:
                d["port"] = back[d["serial"]]["port"]
            else:
                logger.warning("Android %s: WE-CAN app not back on LANforge with an IP after %d s (server %s "
                               "reachable from the phone?)", d["name"], timeout, server_ip)
                d["port"] = None
    tracked = [d for d in stations + android + laptops if d.get("port")]  # unregistered Androids have no port
    status, aps = wait_connected(lf, tracked, cfg["ssid"], timeout, cfg.get("bssid"))
    for d in tracked:
        logger.debug("%-8s %-8s %-28s %-14s %-15s %s %s", d["kind"], d["os"], d["name"], d["port"],
                     status[d["port"]] or "NOT CONNECTED", cfg["ssid"], aps[d["port"]] or "-")
    return status


def disconnect(lf, devs):
    stations, android, laptops = _split(devs)
    each(lf.admin_down, [d["port"] for d in stations])
    _android_forget(lf, android)
    each(lambda d: _adb(lf, d, "shell svc wifi disable"), android)
    each(lambda data: lf.json_post("/cli-json/set_port", data),
              [_laptop_set_port(d, 1, 8388608) for d in laptops])


# ---- radios, VAPs, VLANs and sniffing (as the webGUI's lf_modify_radio / create_vap / lf_sniff_radio) ----
# One table per LANforge command; a channel is a number (6, 36, 149) or a 6 GHz one with "e" (37e), AUTO = auto.

ANTENNAS = {"all": 0, "1x1": 1, "2x2": 4, "3x3": 7, "4x4": 8, "8x8": 9}  # set_wifi_radio antenna (webGUI create_vap)
RADIO_MODES = {"auto": 0, "a": 1, "b": 2, "g": 3, "abg": 4, "abgn": 5, "bgn": 6, "bg": 7, "abgnAC": 8, "anAC": 9,
               "an": 10, "bgnAC": 11, "abgnAX": 12, "bgnAX": 13, "anAX": 14, "aAX": 15, "abgn7": 16, "bgn7": 17,
               "an7": 18, "a7": 19}  # set_wifi_radio / add_vap mode (py-json set_wifi_radio.set_radio_mode)
BANDWIDTHS = ("20", "40", "80", "160", "320")
BW_FLAGS = {"20": ("disable_ht40", "disable_ht80"), "40": ("disable_ht80",), "80": (),  # add_vap / add_monitor
            "160": ("ht160_enable",), "320": ("ht160_enable", "be320-enable")}
VAP_FLAGS = {"enable_wpa": 0x10, "enable_80211d": 0x40, "wep_enable": 0x200, "wpa2_enable": 0x400,
             "disable_ht40": 0x800, "80211u_enable": 0x20000, "disable_ht80": 0x8000000, "80211h_enable": 0x10000000,
             "ht160_enable": 0x100000000, "use-wpa3": 0x10000000000, "be320-enable": 0x4000000000000}  # add_vap.py
VAP_SECURITY = {"wpa": "enable_wpa", "wep": "wep_enable", "wpa2": "wpa2_enable", "wpa3": "use-wpa3"}
MONITOR_FLAGS = {"disable_ht40": 0x800, "disable_ht80": 0x8000000, "ht160_enable": 0x100000000,
                 "be320-enable": 0x4000000000000}  # add_monitor
MONITOR_STATUS = 0x1000000 | 0x2000000 | 0x8000000 | 0x10000  # set_wifi_radio: extra tx/rx status, txs all, verbose
SNIFF_USING = {"wireshark": 0x0, "tshark": 0x1, "dumpcap": 0x2, "mate_terminal": 0x4, "mate_xterm": 0x8,
               "mate_kill_dumpcap": 0x10}  # sniff_port flags (wifi_monitor_profile SNIFF_*)
IP_INTEREST = 0x2 | 0x4 | 0x8 | 0x10  # set_port interest: current_flags, ip, netmask, gateway
DHCP_INTEREST = 0x2 | 0x4000  # set_port interest: current_flags, dhcp


def is_6ghz(channel):
    text = str(channel).strip().lower()
    return text.endswith("e") and text[:-1].isdigit()


def channel_freq(channel):
    """MHz of a channel: 1-13 = 2.4 GHz, 14 = 2484, 36-177 = 5 GHz, 1e-233e = 6 GHz (lf_sniff_radio formulas)."""
    text = str(channel).strip().lower()
    if is_6ghz(text):
        return 5950 + 5 * int(text[:-1])
    n = int(text)
    return 2484 if n == 14 else 2407 + 5 * n if n <= 13 else 5000 + 5 * n


def is_dfs(channel):
    """5 GHz DFS channels 52-144 (a 6 GHz 'e' channel never is)."""
    text = str(channel).strip().lower()
    return not is_6ghz(text) and text.isdigit() and 52 <= int(text) <= 144


def center_freq(freq, bw):
    """Center MHz of a 40/80/160/320 MHz channel holding `freq`; None for 20 MHz (lf_sniff_radio.infer_center_freq)."""
    bw = int(bw)
    if bw <= 20:
        return None
    if freq < 2500:  # 2.4 GHz: only HT40, + up to channel 7, - above
        return (freq + 10 if freq <= 2442 else freq - 10) if bw == 40 else None
    start = 5180 if freq < 5900 else 5955
    return start + (freq - start) // bw * bw + bw // 2 - 10


def _flags(names, table):
    return sum(table[n] for n in dict.fromkeys(names))


def _eid(port):
    shelf, resource, name = LFUtils.name_to_eid(port)[:3]
    return {"shelf": shelf, "resource": resource, "port": name}


RADIO_KEYS = ("shelf", "resource", "radio")


def _radio_eid(radio):
    shelf, resource, name = LFUtils.name_to_eid(radio)[:3]
    return {"shelf": shelf, "resource": resource, "radio": name}


def radio_status(lf, radio):
    """The radio's /radiostatus row (channel, frequency, country, ...), {} if not found."""
    e = _radio_eid(radio)
    reply = lf.json_get("/radiostatus/%s/%s/%s" % (e["shelf"], e["resource"], e["radio"])) or {}
    return next((row for key, row in reply.items() if isinstance(row, dict) and key != "handler"), {})


def set_radio(lf, radio, channel=None, antenna=None, txpower=None, country=None, mode=None, flags=None, freq=None):
    """set_wifi_radio on one radio; only the values given change. The radio's own country is sent when none is
    given (LANforge refuses the command without one). channel AUTO also puts the frequency back on AUTO."""
    data = dict(_radio_eid(radio), country=country if country is not None else radio_status(lf, radio).get("country", 0))
    if channel is not None:
        data["channel"] = channel
        if str(channel).upper() == "AUTO":
            data["frequency"] = "AUTO"
    if freq is not None:
        data["frequency"] = freq
    if antenna is not None:
        data["antenna"] = ANTENNAS[antenna] if antenna in ANTENNAS else antenna
    if txpower is not None:
        data["txpower"] = txpower
    if mode is not None:
        data["mode"] = RADIO_MODES.get(mode, mode)
    if flags is not None:
        data.update(flags=flags, flags_mask=flags)
    lf.json_post("/cli-json/set_wifi_radio", data)
    logger.info("Radio %s: %s", radio, ", ".join("%s %s" % kv for kv in data.items() if kv[0] not in RADIO_KEYS))
    return data


def ip_series(first, count):
    """first, first+1, ... (static IPs, one per port)."""
    parts = [int(p) for p in first.split(".")]
    base = (parts[0] << 24) | (parts[1] << 16) | (parts[2] << 8) | parts[3]
    return [".".join(str((base + i) >> s & 255) for s in (24, 16, 8, 0)) for i in range(count)]


def set_ip(lf, ports, ip=None, netmask=None, gateway=None, dhcp=False):
    """DHCP on every port, or static IPs counting up from `ip` (with netmask / gateway)."""
    if dhcp:
        each(lambda p: lf.json_post("/cli-json/set_port", dict(_eid(p), current_flags=0x80000000,
                                                              interest=DHCP_INTEREST)), ports)
    elif ip:
        addrs = dict(zip(ports, ip_series(ip, len(ports))))
        each(lambda p: lf.json_post("/cli-json/set_port", dict(
            _eid(p), current_flags=0, interest=IP_INTEREST, ip_addr=addrs[p], netmask=netmask or "255.255.255.0",
            **({"gateway": gateway} if gateway else {}))), ports)


def vap_flags(security, channel=None, bandwidth=None):
    """add_vap flags: security, 802.11d on 5/6 GHz, 802.11h + u on DFS channels, the bandwidth's ht flags."""
    names = [VAP_SECURITY[security]] if security in VAP_SECURITY else []
    if channel is not None and str(channel).upper() != "AUTO" and (is_6ghz(channel) or int(channel) >= 36):
        names.append("enable_80211d")
    if channel is not None and is_dfs(channel):
        names += ["80211u_enable", "80211h_enable"]
    names += BW_FLAGS.get(str(bandwidth), ())
    return _flags(names, VAP_FLAGS)


def create_vaps(lf, radio, num, ssid, security="open", passwd="[BLANK]", channel=None, bandwidth=None, mode=None,
                prefix="vap", start="auto", ip=None, netmask=None, gateway=None, timeout=120):
    """VAPs on one radio: radio channel first (if given), add_vap each, wait, admin up, static IPs. Returns eids."""
    if channel is not None:
        set_radio(lf, radio, channel=channel)
        time.sleep(2)
    e = _radio_eid(radio)
    names = free_station_names(lf, radio, num, prefix, start)  # <prefix>NNNN, first unused on the resource
    data = dict(e, flags=vap_flags(security, channel, bandwidth), ssid=ssid, mac="xx:xx:xx:xx:*:xx",
                key=passwd if security != "open" else "[BLANK]")
    if mode is not None:
        data["mode"] = RADIO_MODES.get(mode, mode)
    if security == "wpa3":
        data["ieee80211w"] = 2  # SAE needs PMF required
    each(lambda n: lf.json_post("/cli-json/add_vap", dict(data, ap_name=n.split(".")[-1])), names)
    if not LFUtils.wait_until_ports_appear(lf.lfclient_url, names, timeout=timeout):
        raise RuntimeError("VAPs did not appear: %s" % names)
    each(lf.admin_up, names)
    set_ip(lf, names, ip, netmask, gateway)
    logger.info("%d VAP(s) on %s, SSID %s (%s): %s", len(names), radio, ssid, security, ", ".join(names))
    return names


def create_vlans(lf, parent, vids, ip=None, netmask=None, gateway=None, dhcp=False, timeout=120):
    """802.1Q VLANs <parent>.<vid> on a parent port (add_vlan), DHCP or static IPs, admin up. Returns eids."""
    e = _eid(parent)
    names = ["%s.%s.%s.%s" % (e["shelf"], e["resource"], e["port"], vid) for vid in vids]
    each(lambda vid: lf.json_post("/cli-json/add_vlan", dict(e, vid=vid)), vids)
    if not LFUtils.wait_until_ports_appear(lf.lfclient_url, names, timeout=timeout):
        raise RuntimeError("VLANs did not appear: %s" % names)
    set_ip(lf, names, ip, netmask, gateway, dhcp)
    each(lf.admin_up, names)
    logger.info("%d VLAN(s) on %s: %s", len(names), parent, ", ".join(names))
    return names


def delete_ports(lf, names):
    """Delete virtual ports of any kind (VAP, VLAN, monitor, station): rm_vlan each, wait until gone."""
    each(lambda n: lf.rm_port(n, check_exists=True), names)
    return LFUtils.wait_until_ports_disappear(base_url=lf.lfclient_url, port_list=names)


def ssh_run(host, user, passwd, commands, port=22, get=None):
    """Run shell commands on a LANforge resource over SSH (paramiko); get=(remote, local) also downloads a file."""
    try:
        import paramiko
    except ImportError:
        raise RuntimeError("SSH steps need paramiko: pip install paramiko")
    ssh = paramiko.SSHClient()
    ssh.set_missing_host_key_policy(paramiko.AutoAddPolicy())
    ssh.connect(host, port, user, passwd, look_for_keys=False, allow_agent=False, timeout=15)
    if get:
        commands = list(commands) + ["sudo chmod 0644 %s" % shlex.quote(get[0])]
    try:
        for cmd in commands:
            stdin, stdout, _ = ssh.exec_command(cmd, get_pty=True)
            if "sudo" in cmd:
                stdin.write(passwd + "\n")
                stdin.flush()
            logger.debug("%s: %s", cmd, stdout.read().decode(errors="replace").strip())
        if get:
            ssh.open_sftp().get(*get)
            logger.info("Capture copied to %s", get[1])
    finally:
        ssh.close()


def resource_ip(lf, port, mgr):
    """The control IP of the port's resource (where its monitor runs); the manager for resource 1 / unknown."""
    e = _eid(port)
    row = list_resources(lf).get("%s.%s" % (e["shelf"], e["resource"])) or {}
    return row.get("ctrl-ip") or mgr


def sniff(lf, radio, channel, duration=60, bandwidth="20", center=None, monitor="moni0",
          outfile="/home/lanforge/capture.pcap", local=None, filter_=None, snaplen=None, using="dumpcap",
          ssh=None, keep=False):
    """Capture on `radio` like lf_sniff_radio: radio to the channel, monitor port (bandwidth flags), iw sets the
    frequency + width + center over SSH, sniff_port for `duration` s, monitor down, optional download, remove it.
    ssh = {host, user, passwd, port} or None (no iw step: 20 MHz on the radio's channel)."""
    e = _radio_eid(radio)
    freq = channel_freq(channel)
    center = center or center_freq(freq, bandwidth)
    if str(bandwidth) not in ("20",) and not center:
        raise ValueError("No center frequency for %s MHz at %s MHz: give --center_freq" % (bandwidth, freq))
    set_radio(lf, radio, channel=int(channel[:-1]) + 190 if is_6ghz(channel) else channel, freq=freq,
              flags=MONITOR_STATUS)
    time.sleep(1)
    name = "%s.%s.%s" % (e["shelf"], e["resource"], monitor)
    lf.json_post("/cli-json/add_monitor", dict(e, ap_name=monitor, flags=_flags(BW_FLAGS[str(bandwidth)],
                                                                                 MONITOR_FLAGS), flags_mask=0xFFFFFFFFFFFF))
    if not LFUtils.wait_until_ports_appear(lf.lfclient_url, [name], timeout=60):
        raise RuntimeError("Monitor %s did not appear" % name)
    lf.admin_up(name)
    time.sleep(5)
    if ssh:
        width = "" if str(bandwidth) == "20" else " %s %s" % (bandwidth, center)
        ssh_run(ssh["host"], ssh["user"], ssh["passwd"], [". lanforge.profile; sudo iw dev %s set freq %s%s"
                                                          % (monitor, freq, width)], ssh.get("port", 22))
    data = dict(_eid(name), display="NA", outfile=outfile, duration=duration,
                flags=sum(SNIFF_USING[u] for u in using.split(",")))
    if snaplen is not None:
        data["snaplen"] = snaplen
    if filter_:
        data["filter"] = filter_
    lf.json_post("/cli-json/sniff_port", data)
    logger.info("Capturing on %s (%s MHz, %s MHz wide%s) for %s s into %s", name, freq, bandwidth,
                ", center %s" % center if center else "", duration, outfile)
    time.sleep(duration + 2)
    lf.admin_down(name)
    time.sleep(2)
    if local and ssh:
        ssh_run(ssh["host"], ssh["user"], ssh["passwd"], [], ssh.get("port", 22), get=(outfile, local))
    if not keep:
        delete_ports(lf, [name])
    return outfile


def ports_command(lf, args):
    """set_radio / vap / vlan / sniff subcommands (also lf_l3_l4_toolbox.py, its scenarios and workflows).
    Returns {"radios": [...]} / {"ports": created} / {"deleted": [...]} / {"pcap": remote, "local": copy or None}."""
    if args.cmd == "set_radio":
        radios = split_list(args.radio)
        for radio in radios:
            set_radio(lf, radio, args.channel, args.antenna, args.txpower, args.country, args.radio_mode)
        return {"radios": radios}
    if args.cmd in ("vap", "vlan") and args.delete:
        gone = split_list(args.delete)
        delete_ports(lf, gone)
        logger.info("Deleted %d port(s): %s", len(gone), ", ".join(gone))
        return {"deleted": gone}
    if args.cmd == "vap":
        if not (args.radio and args.ssid):
            raise ValueError("vap needs --radio and --ssid (or --delete)")
        return {"ports": [n for radio in split_list(args.radio) for n in create_vaps(
            lf, radio, args.num, args.ssid, args.security, args.passwd, args.channel, args.bandwidth,
            args.radio_mode, args.prefix, args.start, args.ip, args.netmask, args.gateway)]}
    if args.cmd == "vlan":
        if not (args.port and args.vid):
            raise ValueError("vlan needs --port and --vid (or --delete)")
        return {"ports": create_vlans(lf, args.port, split_list(args.vid), args.ip, args.netmask, args.gateway,
                                      args.dhcp)}
    ssh = None if args.no_ssh else {"host": args.ssh_host or resource_ip(lf, args.radio, args.mgr),
                                     "user": args.ssh_user, "passwd": args.ssh_passwd, "port": args.ssh_port}
    sniff(lf, args.radio, args.channel, args.duration, args.bandwidth, args.center_freq, args.monitor_name,
          args.outfile, args.local_outfile, args.filter, args.snaplen, args.sniff_using, ssh, args.keep_monitor)
    return {"pcap": args.outfile, "local": args.local_outfile if ssh else None}


def split_list(text):
    return [t.strip() for t in str(text or "").split(",") if t.strip()]


def add_ports_parsers(sub):
    """CLI: set_radio, vap, vlan, sniff."""
    radio_help = "radio EID(s), comma separated, e.g. 1.1.wiphy0,1.2.wiphy1"
    channel_help = "channel number (6, 36, 149), 6 GHz with e (37e), or AUTO"
    p = sub.add_parser("set_radio", help="configure radios: channel, antennas (NSS), tx power, country, mode")
    p.add_argument("--radio", required=True, help=radio_help)
    p.add_argument("--channel", help=channel_help)
    p.add_argument("--antenna", choices=sorted(ANTENNAS), help="antennas / spatial streams in use (all = every one)")
    p.add_argument("--txpower", help="tx power in dBm, or DEFAULT")
    p.add_argument("--country", type=int, help="country code number (e.g. 840 = US); default: keep the radio's")
    p.add_argument("--radio_mode", choices=sorted(RADIO_MODES), help="802.11 mode the radio allows")

    p = sub.add_parser("vap", help="create virtual APs on radios (or --delete them)")
    p.add_argument("--radio", help=radio_help + " (VAPs on each)")
    p.add_argument("--num", type=int, default=1, help="VAPs per radio (default 1)")
    p.add_argument("--ssid", help="SSID the VAPs broadcast")
    p.add_argument("--security", default="open", choices=["open"] + sorted(VAP_SECURITY), help="default open")
    p.add_argument("--passwd", default="[BLANK]", help="passphrase (not for open)")
    p.add_argument("--channel", help=channel_help + "; sets the radio first (default: keep the radio's)")
    p.add_argument("--bandwidth", choices=BANDWIDTHS, help="channel width in MHz (default: the radio's widest)")
    p.add_argument("--radio_mode", choices=sorted(RADIO_MODES), help="802.11 mode of the VAP")
    p.add_argument("--prefix", default="vap", help="name prefix (default vap) -> vapNNNN")
    p.add_argument("--start", type=station_start, default="auto", help="numbering: auto (first unused) or a number")
    p.add_argument("--delete", help="delete these VAPs instead, e.g. 1.1.vap0000,1.1.vap0001")
    add_ip_args(p, dhcp=False)

    p = sub.add_parser("vlan", help="create 802.1Q VLANs on a port (or --delete them)")
    p.add_argument("--port", help="parent port, e.g. 1.1.eth1")
    p.add_argument("--vid", help="VLAN IDs, comma separated, e.g. 10,20 -> 1.1.eth1.10, 1.1.eth1.20")
    p.add_argument("--delete", help="delete these VLANs instead, e.g. 1.1.eth1.10")
    add_ip_args(p, dhcp=True)

    p = sub.add_parser("sniff", help="capture WiFi frames on a radio (monitor port, pcap on the LANforge)")
    p.add_argument("--radio", required=True, help="radio EID, e.g. 1.1.wiphy3")
    p.add_argument("--channel", required=True, help="channel number (6, 36), 6 GHz with e (37e)")
    p.add_argument("--bandwidth", default="20", choices=BANDWIDTHS, help="capture width in MHz (default 20)")
    p.add_argument("--center_freq", type=int, help="center MHz for 40+ MHz (default: the standard channel block)")
    p.add_argument("--duration", type=int, default=60, help="seconds (default 60)")
    p.add_argument("--monitor_name", default="moni0", help="monitor port name (default moni0)")
    p.add_argument("--outfile", default="/home/lanforge/capture.pcap", help="pcap path on the LANforge resource")
    p.add_argument("--local_outfile", help="also copy the pcap here (SFTP)")
    p.add_argument("--filter", help='capture filter, e.g. "type mgt subtype beacon"')
    p.add_argument("--snaplen", type=int, help="bytes kept per frame (default all)")
    p.add_argument("--sniff_using", default="dumpcap", help="dumpcap (default) | tshark, comma list with "
                                                            "mate_terminal / mate_xterm / mate_kill_dumpcap")
    p.add_argument("--keep_monitor", action="store_true", help="leave the monitor port after the capture")
    p.add_argument("--no_ssh", action="store_true", help="skip the SSH iw step (20 MHz on the radio's channel only; "
                                                         "no --local_outfile)")
    p.add_argument("--ssh_host", help="resource to SSH to (default: the radio's resource IP)")
    p.add_argument("--ssh_user", default="lanforge")
    p.add_argument("--ssh_passwd", default="lanforge")
    p.add_argument("--ssh_port", type=int, default=22)


def add_ip_args(p, dhcp):
    p.add_argument("--ip", help="static IP of the first port; the next ports count up from it")
    p.add_argument("--netmask", help="static netmask (default 255.255.255.0)")
    p.add_argument("--gateway", help="static gateway")
    if dhcp:
        p.add_argument("--dhcp", action="store_true", help="use DHCP instead of a static IP")


PORT_CMDS = ("set_radio", "vap", "vlan", "sniff")


# ---- groups and profiles (as DeviceConfig.py / lf_interop_*.py: --file_name, --group_name, --profile_name) ----
# group   = a named set of clients: any --device_list items (virtual or real) + "+N[@radio]" = N new virtual stations
# profile = a named network: ssid, security, passwd, bssid (e.g. one DUT radio), mode + the enterprise options
# --group_name g1,g2 --profile_name p1,p2 puts each group on its own profile (one profile = every group).

GROUP_FILE = os.path.join(HERE, "toolbox_groups.csv")
PROFILE_FILE = os.path.join(HERE, "toolbox_profiles.csv")
PROFILE_KEYS = ("dut", "ssid_idx", "ssid", "security", "passwd", "bssid", "mode", "eap_method", "eap_identity",
                "key_mgmt", "pairwise") + ENT_OPTIONAL + ("ieee80211w",) + tuple(ENT_EXTRA_FLAGS) + ("bgscan",)
PROFILE_ALIASES = {"enc": "security", "key_management": "key_mgmt"}  # DeviceConfig's profile.csv columns
NEW = re.compile(r"^\+(\d+)(?:@(.+))?$")  # +4 / +4@1.2 / +4@1.1.wiphy0


def _csv_path(path, default):
    """A file as given, else with .csv, else in py-scripts/ (where DeviceConfig keeps its --file_name groups);
    no path = the toolbox's own file."""
    if not path:
        return default
    for p in (path, path + ".csv", os.path.join(ROOT, "py-scripts", path),
              os.path.join(ROOT, "py-scripts", path + ".csv")):
        if os.path.exists(p):
            return p
    return path if path.endswith(".csv") else path + ".csv"


def make_profile(name, raw):
    """Profile from text / CSV values: DeviceConfig names, booleans and numbers understood; empty / DEFAULT = unset."""
    cfg = {"profile": name, "security": "open", "passwd": "[BLANK]", "ieee80211w": 1}
    for k, v in raw.items():
        k, v = PROFILE_ALIASES.get(k, k), "" if v is None else str(v).strip()
        if k not in PROFILE_KEYS or v in ("", "DEFAULT", "None", "nan"):
            continue
        cfg[k] = (v.lower() in ("1", "true", "yes", "on") if k in ENT_EXTRA_FLAGS
                  else int(float(v)) if k in ("mode", "ieee80211w", "ssid_idx") else v)
    if not cfg.get("ssid") or cfg["security"] not in SECURITIES:
        raise SystemExit("profile %s: needs ssid=, security= one of %s" % (name, " ".join(SECURITIES)))
    return cfg


def read_profiles(path, mgr=None):
    """{name: cfg}, one CSV row per profile (DeviceConfig's profile.csv too: rows for another 'Lanforge' skipped)."""
    path = _csv_path(path, PROFILE_FILE)
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as f:
        rows = [r for r in csv.DictReader(f) if not (mgr and r.get("Lanforge") and r["Lanforge"] != mgr)]
    return {r.get("profile") or r["Profile"]: make_profile(r.get("profile") or r["Profile"], r) for r in rows}


def read_groups(path):
    """{group: [members]}: one column per group, one member per cell (DeviceConfig's --file_name layout)."""
    path = _csv_path(path, GROUP_FILE)
    if not os.path.exists(path):
        return {}
    with open(path, newline="") as f:
        rows = list(csv.reader(f))
    return {g.strip(): [r[i].strip() for r in rows[1:] if i < len(r) and r[i].strip()]
            for i, g in enumerate(rows[0] if rows else []) if g.strip()}


def save_groups_profiles(args, groups, profiles):
    """Write both files (groups as columns, profiles as rows)."""
    gfile, pfile = _csv_path(args.group_file, GROUP_FILE), _csv_path(args.profile_file, PROFILE_FILE)
    with open(gfile, "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(list(groups))
        w.writerows(itertools.zip_longest(*groups.values(), fillvalue=""))
    cols = ["profile"] + [k for k in PROFILE_KEYS if any(k in p for p in profiles.values())]
    with open(pfile, "w", newline="") as f:
        w = csv.DictWriter(f, cols, extrasaction="ignore")
        w.writeheader()
        w.writerows(profiles.values())
    logger.info("Saved %d groups to %s, %d profiles to %s", len(groups), gfile, len(profiles), pfile)


def load_groups(args):
    """Groups and profiles from the files + inline --group / --profile (inline wins). -> (groups, profiles)"""
    groups, profiles = read_groups(args.group_file), read_profiles(args.profile_file, getattr(args, "mgr", None))
    for text in args.group or []:
        name, _, members = text.partition("=")
        if not name.strip() or not members.strip():
            raise SystemExit("--group '%s': use NAME=member,member,+N@radio" % text)
        groups[name.strip()] = [m.strip() for m in members.split(",") if m.strip()]
    for text in args.profile or []:
        name, *kv = shlex.split(text)
        if not kv or any("=" not in x for x in kv):
            raise SystemExit("--profile '%s': use \"NAME ssid=... security=... passwd=... [bssid=...]\"" % text)
        profiles[name] = make_profile(name, dict(x.split("=", 1) for x in kv))
    return groups, profiles


def group_plan(args):
    """--group_name g1,g2 + --profile_name p1,p2 (one = every group, none = clients stay as they are)
    -> [{group, members, new [(count, radio)], profile, cfg}]."""
    groups, profiles = load_groups(args)
    names = [g.strip() for g in args.group_name.split(",") if g.strip()]
    profs = [p.strip() for p in (args.profile_name or "").split(",") if p.strip()]
    missing = [g for g in names if g not in groups] + [p for p in profs if p not in profiles]
    if missing or len(profs) not in (0, 1, len(names)):
        raise SystemExit("groups: %s; profiles: %s; %s" % (", ".join(groups) or "-", ", ".join(profiles) or "-", (
            "unknown: %s" % ", ".join(missing)) if missing else "--profile_name: one, or one per --group_name"))
    use = {g.strip() for g in (getattr(args, "use_bssid", None) or "").split(",") if g.strip()}
    if use - set(names) - {"all"}:
        raise SystemExit("--use_bssid %s: not in --group_name %s" % (",".join(use - set(names)), ",".join(names)))
    plan = []
    for i, g in enumerate(names):
        prof = profs[i if len(profs) > 1 else 0] if profs else None
        new = [(int(m.group(1)), m.group(2)) for m in map(NEW.match, groups[g]) if m]
        if new and not prof:
            raise SystemExit("group %s creates stations (+N): give it a --profile_name" % g)
        cfg = dict(profiles[prof]) if prof else None
        if cfg and not use & {"all", g}:  # the profile / DUT BSSID only on request
            cfg.pop("bssid", None)
        plan.append({"group": g, "members": [m for m in groups[g] if not NEW.match(m)], "new": new,
                     "profile": prof, "cfg": cfg})
    return plan


def apply_groups(lf, args, plan, server_ip=None, timeout=120):
    """Each group onto its profile: '+N' stations created on it (group by group), members connected to it (all
    groups at once). A client in two groups with different profiles is refused; with a profile bssid, clients on
    another AP are left out. Sets each entry's 'ports' (connected) and returns the new station eids."""
    clients, owner = list_clients(lf), {}
    for e in plan:
        e["clients"] = select_clients(clients, ",".join(e["members"])) if e["members"] else []
        for c in e["clients"]:
            first = owner.setdefault(c["port"] or c["name"], e)
            if first["profile"] != e["profile"]:
                raise SystemExit("%s is in group %s (%s) and %s (%s): one profile per client" % (
                    c["port"] or c["name"], first["group"], first["profile"], e["group"], e["profile"]))
    opt = lambda k, d: getattr(args, k, None) or d  # noqa: E731  create options (absent on 'connect')
    for e in plan:
        e["stations"] = []
        for count, radio in e["new"]:
            radios = list_radios(lf)
            rplan = plan_radios(radios, count, radio or opt("radio", "auto"))
            if not confirm_plan(radios, rplan, opt("yes", False)):
                raise SystemExit("Cancelled")
            e["stations"] += create_on_radios(lf, rplan, e["cfg"], opt("prefix", "sta"), opt("start", 0),
                                              e["cfg"].get("mode", opt("mode", 0)), timeout)
    todo = [e for e in plan if e["cfg"] and e["clients"]]
    for e in todo:  # configure every group first, then wait: the clients connect at the same time on their side
        connect(lf, e["clients"], e["cfg"], server_ip or app_server(lf, args), timeout, wait=False)
    for e in todo:
        tracked = [c for c in e["clients"] if c.get("port")]
        status, aps = wait_connected(lf, tracked, e["cfg"]["ssid"], timeout, e["cfg"].get("bssid"))
        for c in tracked:
            logger.debug("group %-10s %-8s %-8s %-28s %-14s %-15s %s", e["group"], c["kind"], c["os"],
                         c["name"], c["port"], status[c["port"]] or "NOT CONNECTED", aps[c["port"]] or "-")
    now = {c["port"]: c for c in list_clients(lf) if c.get("port")}
    for e in plan:
        bssid = ((e["cfg"] or {}).get("bssid") or "").lower()
        mine = connected([now[p] for p in dict.fromkeys(e["stations"] + [c["port"] for c in e["clients"]]) if p in now])
        wrong = [c["port"] for c in mine if bssid and (c.get("ap") or "").lower() != bssid]
        if wrong:
            logger.warning("group %s: %s not on BSSID %s, left out", e["group"], wrong, bssid)
        e["ports"] = [c["port"] for c in mine if c["port"] not in wrong]
        cfg = e["cfg"] or {}
        logger.info("Group %-10s profile %-10s SSID %-16s BSSID %-17s has %d client(s)", e["group"],
                    e["profile"] or "-", cfg.get("ssid", "(as is)"), cfg.get("bssid", "any"), len(e["ports"]))
        logger.debug("Group %s clients: %s", e["group"], e["ports"])
    return [n for e in plan for n in e["stations"]]


GROUP_CMDS = ("groups", "profiles", "dut")
DUT_SSID_FLAGS = {"open": 0x0, "wep": 0x8, "wpa": 0x10, "wpa2": 0x20, "wpa3": 0x100}  # create_chamberview_dut.py
NAME = re.compile(r"^[\w.-]+$")


def member_id(c):
    """How a client is written into a group: Android by serial (stays the same), others by WiFi port, else name."""
    return c["serial"] if c["os"] == "Android" and c.get("serial") else c.get("port") or c["name"]


def numbered_clients(lf):
    """Every client (virtual first), printed with a number to pick it by."""
    clients = sorted(list_clients(lf), key=lambda c: (c["kind"] != "virtual", c["os"], c.get("port") or c["name"]))
    row = "%4s %-8s %-9s %-14s %-18s %-17s %-15s %s"
    print(row % ("#", "kind", "os", "port", "ssid", "bssid", "ip", "name"))
    for i, c in enumerate(clients, 1):
        print(row % (i, c["kind"], c["os"], c["port"] or "-", c.get("ssid") or "-", c.get("ap") or "-",
                     c.get("ip") or "-", c["name"]))
    return clients


def pick_members(clients, text):
    """'1,3,5-8' = numbers of the list, 'all' or any --device_list word (android, virtual, <SSID>, ...), '+N[@radio]'
    = N new stations -> member ids, each once, in the order picked."""
    out = []
    for tok in [t for t in re.split(r"[,\s]+", text.strip()) if t]:
        rng = re.fullmatch(r"(\d+)(?:-(\d+))?", tok)
        if NEW.match(tok):
            out.append(tok)
        elif rng:
            lo, hi = int(rng.group(1)), int(rng.group(2) or rng.group(1))
            if not 1 <= lo <= hi <= len(clients):
                raise ValueError("%s: pick numbers 1-%d" % (tok, len(clients)))
            out += [member_id(c) for c in clients[lo - 1:hi]]
        else:
            found = select_clients(clients, tok)
            if not found:
                raise ValueError("%s matches no client" % tok)
            out += [member_id(c) for c in found]
    if not out:
        raise ValueError("no clients picked")
    return list(dict.fromkeys(out))


def create_groups(lf, args, groups, profiles):
    """Numbered list of the clients on the system -> group name (next free gN suggested) -> numbers -> repeat;
    --pick NAME=1,3-5 (repeat) does the same without questions. Prints the inline --group options and the
    --group_name / --profile_name to use; saves on --save or 'y'. Returns {group: members} made."""
    if not args.pick and not sys.stdin.isatty():
        raise SystemExit("Not a terminal: pick with --pick NAME=1,3-5 (numbers from 'groups --create' in a terminal)")
    clients, made, picks = numbered_clients(lf), {}, list(args.pick or [])
    print("\nexisting groups: %s\nprofiles: %s" % (", ".join(groups) or "-", ", ".join(profiles) or "-"))
    while not args.pick or picks:
        if args.pick:
            name, _, text = (x.strip() for x in picks.pop(0).partition("="))
        else:
            suggest = next(n for n in ("g%d" % i for i in itertools.count(1)) if n not in groups and n not in made)
            name = input("\ngroup name [%s] (q = done): " % suggest).strip() or suggest
            if name.lower() == "q":
                break
        if not NAME.match(name):
            if args.pick:
                raise SystemExit("group name '%s': letters, digits, _ . - only" % name)
            print("  letters, digits, _ . - only")
            continue
        if name in groups:
            print("  %s exists (%s): replaced" % (name, ",".join(groups[name])))
        while name not in made:
            if not args.pick:
                text = input("  clients for %s - numbers 1,3,5-8 | all | android, virtual, <SSID>, ... | +N[@1.2] "
                             "new stations: " % name)
            try:
                made[name] = pick_members(clients, text)
            except ValueError as e:
                if args.pick:
                    raise SystemExit("--pick %s: %s" % (name, e))
                print("  %s - try again" % e)
        print("  %s = %s" % (name, ",".join(made[name])))
    if made:
        print("\ninline (no file needed):\n  " + " ".join('--group "%s=%s"' % (n, ",".join(m)) for n, m in made.items()))
        print("then:\n  --group_name %s --profile_name %s" % (",".join(made), ",".join(
            ["<%s>" % "|".join(profiles)] if profiles else ["<profile>"])))
        if args.save or (not args.pick and input("save to %s? [y/N] " % _csv_path(args.group_file, GROUP_FILE))
                         .strip().lower() in ("y", "yes")):
            groups.update(made)
            save_groups_profiles(args, groups, profiles)
    return made


def make_dut(lf, args):
    """A DUT network (DUT name, SSID, password, encryption [, BSSID, SSID slot]) -> profile '<DUT>' (slot 0) or
    '<DUT>-<slot>'; asks for what is missing in a terminal. --lanforge also adds it to the LANforge DUT database
    (add_dut + add_dut_ssid, as create_chamberview_dut.py). Returns {profile: cfg}."""
    tty = sys.stdin.isatty()

    def ask(label, value, default=None, choices=None):
        while not value and tty:
            value = input("%s%s: " % (label, " [%s]" % default if default else "")).strip() or default
            if choices and value not in choices:
                print("  one of: %s" % " ".join(choices))
                value = None
        if not value:
            raise SystemExit("dut needs %s (not a terminal to ask)" % label)
        return value
    prompted = tty and not (args.dut_name and args.ssid and args.security)
    dut = ask("DUT name", args.dut_name)
    if not NAME.match(dut):
        raise SystemExit("DUT name '%s': letters, digits, _ . - only" % dut)
    ssid = ask("SSID", args.ssid)
    security = ask("encryption (open, wpa, wpa2, wpa3, owe, wep, wpa2_enterprise, ...)", args.security, "wpa2",
                   SECURITIES)
    passwd = "[BLANK]" if security in ("open", "owe") else ask("password", args.passwd)
    bssid = args.bssid or (input("BSSID (Enter = any AP radio): ").strip() if prompted else "") or None
    name = args.as_profile or (dut if args.ssid_idx == 0 else "%s-%d" % (dut, args.ssid_idx))
    cfg = make_profile(name, {"dut": dut, "ssid_idx": args.ssid_idx, "ssid": ssid, "security": security,
                              "passwd": passwd, "bssid": bssid})
    if args.lanforge:
        lf.json_post("/cli-json/add_dut", {"name": dut, "flags": 0, "flags_mask": 0})  # new, or keep its flags
        lf.json_post("/cli-json/add_dut_ssid", {
            "name": dut, "ssid_idx": args.ssid_idx, "ssid": ssid, "passwd": passwd,
            "bssid": bssid or "00:00:00:00:00:00", "ssid_flags": DUT_SSID_FLAGS.get(base_security(security), 0),
            "ssid_flags_mask": 0xFFFFFFFF})
        logger.info("LANforge DUT %s: ssid slot %d = %s (%s)", dut, args.ssid_idx, ssid, security)
    logger.info("profile %s: DUT %s ssid %s %s bssid %s", name, dut, ssid, security, bssid or "any")
    return {name: cfg}


def group_command(lf, args):
    """groups | profiles | dut: list, create (groups --create / --pick, dut), save, delete."""
    groups, profiles = load_groups(args)
    if args.cmd == "dut" and not args.list:
        profiles.update(make_dut(lf, args))
        return save_groups_profiles(args, groups, profiles)
    if args.cmd == "groups" and (args.create or args.pick):
        return create_groups(lf, args, groups, profiles)
    for n in (getattr(args, "delete", None) or "").split(","):
        (groups if args.cmd == "groups" else profiles).pop(n.strip(), None)
    if getattr(args, "save", False) or getattr(args, "delete", None):
        save_groups_profiles(args, groups, profiles)
    if args.cmd in ("profiles", "dut"):
        for n, p in profiles.items():
            if args.cmd == "profiles" or p.get("dut"):
                print("%-12s dut %-10s ssid %-18s %-16s bssid %-17s %s" % (
                    n, p.get("dut") or "-", p["ssid"], p["security"], p.get("bssid") or "any", " ".join(
                        "%s=%s" % (k, v) for k, v in p.items() if k not in (
                            "profile", "dut", "ssid", "security", "passwd", "bssid", "ieee80211w") and v)))
        return
    clients = list_clients(lf)
    for n, members in groups.items():
        now = select_clients(clients, ",".join(m for m in members if not NEW.match(m)))
        print("%-12s %-40s -> %s" % (n, ",".join(members), ", ".join(
            "%s(%s %s)" % (c["port"] or c["name"], c["os"], c.get("ssid") or "-") for c in now) or "-"))


def add_group_parsers(sub):
    """groups / profiles / dut subcommands (lf_create_station.py and lf_l3_l4_toolbox.py)."""
    p = sub.add_parser("groups", help="list groups and the clients they match now; --create picks clients by number "
                                      "(or --pick NAME=1,3-5); --group + --save stores, --delete removes")
    add_group_args(p)
    p.add_argument("--create", action="store_true",
                   help="show every client on the system numbered, ask a group name (next free gN suggested) and the "
                        "numbers; prints the inline --group options, saves on --save or 'y'")
    p.add_argument("--pick", action="append", metavar="NAME=NUMBERS",
                   help="same without questions (repeat), e.g. g1=1,3-5 g2=android,+4@1.2")
    p.add_argument("--save", action="store_true", help="write the groups / inline --group / --profile to the files")
    p.add_argument("--delete", help="comma list of groups to remove from the file")
    p = sub.add_parser("profiles", help="list profiles (SSID / BSSID / security); --profile + --save stores, --delete "
                                        "removes")
    add_group_args(p)
    p.add_argument("--save", action="store_true", help="write the inline --group / --profile into the files")
    p.add_argument("--delete", help="comma list of profiles to remove from the file")
    p = sub.add_parser("dut", help="add a DUT network as a profile: --dut_name --ssid --passwd --security [--bssid] "
                                   "(asks for what is missing); --lanforge also creates it in LANforge; --list")
    add_group_args(p)
    p.add_argument("--dut_name", help="DUT name, e.g. AP1")
    p.add_argument("--ssid", help="the DUT's SSID")
    p.add_argument("--passwd", help="its password (not needed for open / owe)")
    p.add_argument("--security", "--encryption", choices=SECURITIES, help="its encryption")
    p.add_argument("--bssid", help="the radio's BSSID (optional: clients then join only that radio)")
    p.add_argument("--ssid_idx", type=int, default=0, help="SSID slot of the DUT, 0-7 (one per band / SSID); profile "
                                                           "name <DUT> for 0, <DUT>-<slot> otherwise")
    p.add_argument("--as_profile", help="profile name instead of <DUT>[-<slot>]")
    p.add_argument("--lanforge", action="store_true",
                   help="also add / update the DUT in LANforge's DUT database (add_dut + add_dut_ssid)")
    p.add_argument("--list", action="store_true", help="list the DUT profiles")


# ---- CLI (arg groups shared with lf_l3_l4_toolbox.py) ----

def add_device_arg(p, default=None):
    p.add_argument("--device_list", "--clients", "--ports", dest="device_list", default=default,
                   required=default is None,
                   help="WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; "
                        "or all | virtual | real | OS | SSID | resource | hostname | serial (comma separated)")


def add_wifi_args(p, required=True):
    """Same WiFi inputs for every client kind."""
    p.add_argument("--ssid", required=required, help="network name (case-sensitive)")
    p.add_argument("--security", default="open", choices=SECURITIES,
                   help="same value for every client kind; *_enterprise uses the options below")
    p.add_argument("--passwd", default="[BLANK]", help="passphrase (personal) or EAP password (enterprise)")
    p.add_argument("--bssid", help="join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP "
                                   "of --ssid. Android cannot lock it: checked after connect")
    ent = p.add_argument_group("enterprise / advanced")
    for opt in ("eap_method", "eap_identity", "key_mgmt", "pairwise") + ENT_OPTIONAL:
        ent.add_argument("--" + opt, help=ENT_HELP[opt])
    p.add_argument("--bgscan", help=BGSCAN_HELP)
    p.add_argument("--server_ip", help="LANforge IP the Android WE-CAN app reports to, reachable from the phones' "
                                       "network (default: the --upstream port's IP, else --mgr)")
    ent.add_argument("--ieee80211w", type=int, default=1, help="0 disabled, 1 optional, 2 required")
    for flag in ENT_EXTRA_FLAGS:
        ent.add_argument("--" + flag, action="store_true", help=ENT_HELP[flag])


def add_group_args(p):
    """Groups of clients, each on its own profile (SSID / BSSID / security) - same idea as DeviceConfig.py."""
    g = p.add_argument_group("groups and profiles (as DeviceConfig / lf_interop: --file_name, --group_name, "
                             "--profile_name): each group of clients on its own SSID / BSSID")
    g.add_argument("--group_file", "--file_name",
                   help="groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, "
                        "name with or without .csv); default toolbox/toolbox_groups.csv")
    g.add_argument("--profile_file",
                   help="profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... "
                        "(DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv")
    g.add_argument("--group", action="append", metavar="NAME=MEMBERS",
                   help="define a group here (repeat): members = any --device_list items, +N[@radio|resource] = N "
                        "new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2'")
    g.add_argument("--profile", action="append", metavar='"NAME key=value ..."',
                   help="define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise "
                        "option, e.g. \"dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b\"")
    g.add_argument("--group_name", help="groups to use, comma list, e.g. g5,g2")
    g.add_argument("--profile_name", help="profile of each --group_name group, same order (one = every group; "
                                          "none = the groups' clients are used as they are)")
    g.add_argument("--use_bssid", nargs="?", const="all", metavar="GROUPS",
                   help="also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after "
                        "connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored "
                        "but not used (clients join any AP of the SSID)")


def station_count(value):
    """An explicit station count, or 'max' to use every currently free radio slot."""
    if str(value).strip().lower() == "max":
        return "max"
    try:
        count = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("use a positive number or 'max'")
    if count < 1:
        raise argparse.ArgumentTypeError("station count must be greater than zero")
    return count


def station_start(value):
    """Automatic first-unused station numbering, or an explicit lowest permitted number."""
    if str(value).strip().lower() == "auto":
        return "auto"
    try:
        number = int(value)
    except (TypeError, ValueError):
        raise argparse.ArgumentTypeError("use a non-negative number or 'auto'")
    if number < 0:
        raise argparse.ArgumentTypeError("station start must not be negative")
    return number


def selected_radios(radios, radio_spec=None):
    """The radio rows selected by auto, resource IDs, or exact radio IDs."""
    if not radio_spec or radio_spec == "auto":
        return list(radios)
    keys = {key.strip() for key in radio_spec.split(",") if key.strip()}
    return [row for row in radios
            if row["radio"] in keys or row["radio"].rsplit(".", 1)[0] in keys]


def add_confirmation_args(parser, subject="radio plan"):
    """Automatic operation by default, with an explicit switch for an interactive confirmation."""
    parser.add_argument("--yes", dest="yes", action="store_true", default=True,
                        help="accept the %s automatically (default)" % subject)
    parser.add_argument("--confirm", dest="yes", action="store_false",
                        help="ask before accepting the %s" % subject)


def add_create_args(p, required=True, *, allow_cleanup=False):
    """New virtual stations: how many and where (+ WiFi inputs)."""
    p.add_argument("--num", type=station_count, required=required, default=0,
                   help="total new virtual stations, or max to fill every currently free slot")
    p.add_argument("--radio", default="auto",
                   help="auto (default: dynamically use all radios by free capacity), resources (1.2), or exact "
                        "radios (1.1.wiphy0)")
    p.add_argument("--prefix", default="sta", help="station name prefix (default sta) -> <prefix>NNNN")
    p.add_argument("--start", type=station_start, default="auto",
                   help="station numbering (default auto: choose the first unused number); or a lowest number")
    p.add_argument("--mode", type=int, default=0,
                   help="add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ...")
    if allow_cleanup:
        p.add_argument("--pre_cleanup", "--precleanup", dest="station_pre_cleanup", action="store_true",
                       help="remove existing virtual stations and their traffic on the selected radios before creating")
    add_confirmation_args(p)
    add_wifi_args(p, required)


def station_cleanup_plan(lf, radios, radio_spec):
    """Find virtual stations to remove and estimate the free slots after cleanup."""
    if not radios:
        raise ValueError("The manager reported no usable LANforge radios for station pre-cleanup")
    selected = selected_radios(radios, radio_spec)
    if radio_spec and radio_spec != "auto":
        for item in radio_spec.split(","):
            key = item.strip()
            if not key or not selected_radios(radios, key):
                available = ", ".join(row["radio"] for row in radios)
                raise ValueError(f"Unknown radio or resource {key!r}. Available radios: {available}")
    selected_ids = {row["radio"] for row in selected}
    gone = [client for client in list_clients(lf)
            if client["kind"] == "virtual" and client.get("port") and client.get("radio") in selected_ids]
    removed = Counter(client["radio"] for client in gone)
    projected = []
    for row in selected:
        used = max(0, row["used"] - removed[row["radio"]])
        projected.append(dict(row, used=used, free=max(0, row["max"] - used)))
    return projected, [client["port"] for client in gone]


def create_from_args(lf, args):
    """Resource-manager radio plan -> confirm -> create. Returns station eids ([] if declined)."""
    radios = list_radios(lf)
    gone = []
    if getattr(args, "station_pre_cleanup", False):
        radios, gone = station_cleanup_plan(lf, radios, args.radio)
    count = args.num
    if count == "max":
        available = selected_radios(radios, args.radio)
        count = sum(row["free"] for row in available)
        if count < 1:
            logger.info("--num max found no free station slots; keeping every existing station and creating none")
            return []
        timing = "after station pre-cleanup" if gone else "currently"
        logger.info("--num max selected %d station slots available %s", count, timing)
    plan = plan_radios(radios, count, args.radio)
    if gone:
        print("Station pre-cleanup removes these virtual stations and their traffic:", ", ".join(gone), flush=True)
    if not confirm_plan(radios, plan, args.yes):
        logger.info("Cancelled")
        return []
    if gone:
        cxs, endpoints = delete_traffic(lf, gone)
        if not delete_stations(lf, gone):
            raise RuntimeError("Station pre-cleanup could not confirm removal of all selected stations")
        logger.info("Station pre-cleanup removed %d stations, %d CXs and %d endpoints",
                    len(gone), len(cxs), len(endpoints))
        selected_ids = {row["radio"] for row in radios}
        radios = [row for row in list_radios(lf) if row["radio"] in selected_ids]
        if args.num == "max":
            count = sum(row["free"] for row in radios)
            if not count:
                raise RuntimeError("No free station slots after station pre-cleanup")
        plan = plan_radios(radios, count)
    return create_on_radios(lf, plan, vars(args), args.prefix, args.start, args.mode)


def build_parser():
    """The whole command line (lf_l3_l4_suites.py reads its options to build calls)."""
    parser = argparse.ArgumentParser(prog="lf_create_station.py", description="Create / connect WiFi clients",
                                     formatter_class=argparse.RawDescriptionHelpFormatter, epilog=__doc__)
    parser.add_argument("--mgr", default="localhost", help="LANforge manager IP/hostname (GUI JSON API)")
    parser.add_argument("--mgr_port", type=int, default=8080, help="LANforge JSON API port")
    parser.add_argument("--log_level", default="info", help="debug | info | warning | error")
    parser.add_argument("--debug", dest="log_level", action="store_const", const="debug",
                        help="show verbose client, station, command, and cleanup logs")
    parser.add_argument("--workers", default="auto", help=WORKERS_HELP)
    sub = parser.add_subparsers(dest="cmd", required=True)
    add_device_arg(sub.add_parser("list", help="virtual + real clients"), default="all")
    sub.add_parser("radios", help="LANforge radios and free station slots")
    add_create_args(sub.add_parser("create", help="new virtual stations on auto-picked LANforge radios"),
                    allow_cleanup=True)
    p = sub.add_parser("connect", help="put selected clients (virtual or real) on a network, or each "
                                       "--group_name group on its --profile_name profile")
    add_device_arg(p, default="")
    add_wifi_args(p, required=False)
    add_group_args(p)
    p.add_argument("--timeout", type=int, default=120, help="seconds to wait for IPs")
    add_confirmation_args(p, "radio plan of a group's new stations")
    add_group_parsers(sub)
    add_device_arg(sub.add_parser("disconnect", help="take selected clients off the network"))
    add_ports_parsers(sub)
    p = sub.add_parser("delete", help="delete selected virtual stations")
    add_device_arg(p)
    p.add_argument("--cx", action="store_true", help="also stop and delete every CX / endpoint on those stations "
                                                     "(L3, multicast, L4, Generic)")
    return parser


def parse_args(argv=None):
    """The command line (argv None = sys.argv)."""
    return build_parser().parse_args(argv)


def main():
    args = parse_args()
    lf_logger_config.lf_logger_config().set_level(level=args.log_level)
    try:
        sys.exit(execute(args) or 0)
    except (ValueError, RuntimeError) as error:
        if args.cmd not in ("create",) + PORT_CMDS:
            raise
        sys.exit(f"{args.cmd}: {error}")


def execute(args):
    """Run one parsed command: its exit code (0 / 1); a command that cannot run stops with SystemExit(message)."""
    set_workers(args.workers)
    set_bgscan(getattr(args, "bgscan", None))
    lf = Realm(args.mgr, args.mgr_port)

    if args.cmd == "radios":
        for r in list_radios(lf):
            print("%-12s %-22s %-14s max %3d used %3d free %3d" % (r["radio"], r["driver"][:22], r["caps"][:14],
                                                                  r["max"], r["used"], r["free"]))
        return
    if args.cmd == "create":
        create_from_args(lf, args)
        return
    if args.cmd in GROUP_CMDS:
        group_command(lf, args)
        return
    if args.cmd in PORT_CMDS:
        ports_command(lf, args)
        return
    if args.cmd == "connect" and args.group_name:
        plan = group_plan(args)
        apply_groups(lf, args, plan, args.server_ip, args.timeout)
        return 0 if all(e["ports"] for e in plan) else 1
    if args.cmd == "connect" and not (args.device_list and args.ssid):
        sys.exit("connect needs --device_list + --ssid, or --group_name (+ --profile_name)")
    devs = select_clients(list_clients(lf), args.device_list)
    if not devs:
        sys.exit("Nothing matches --device_list '%s'" % args.device_list)
    if args.cmd == "list":
        print_clients(devs)
    elif args.cmd == "connect":
        status = connect(lf, devs, vars(args), app_server(lf, args), args.timeout)
        return 0 if all(status.values()) else 1
    elif args.cmd == "disconnect":
        disconnect(lf, devs)
    elif args.cmd == "delete":
        real = [d["name"] for d in devs if d["kind"] == "real"]
        if real:
            logger.warning("Not deleting real clients: %s", real)
        gone = [d["port"] for d in devs if d["kind"] == "virtual"]
        if args.cx:
            cxs, endps = delete_traffic(lf, gone)
            logger.info("Deleted %d CXs and %d endpoints", len(cxs), len(endps))
            logger.debug("Deleted CXs: %s", cxs)
        delete_stations(lf, gone)
        logger.info("Deleted %d station(s)", len(gone))
        logger.debug("Deleted stations: %s", gone)


if __name__ == "__main__":
    main()
