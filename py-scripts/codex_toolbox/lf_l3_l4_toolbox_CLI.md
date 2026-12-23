# Toolbox for LANforge

Start with the [README](README.md) for examples by task, or use [Test case CLI options](tool_docs/testcase_options/README.md) to find flags and API references for a specific test.

Run Toolbox commands from `lanforge-scripts/py-scripts/codex_toolbox/` or call them by path. The **Verified commands** section records lab results from earlier Toolbox versions. This version has been checked offline.

## Quick start

Use `python3 lf_l3_l4_toolbox.py interactive` for numbered suite selection, example inputs and a review of editable defaults. The confirmed plan uses the standard suite runner. [Interactive suite walkthrough](README.md#run-a-suite-interactively)

Use `python3 lf_l3_l4_toolbox.py workflow --run-id ID suite tcp,udp` with the usual client and traffic options to create saved suites. Start them with `run tcp,udp` and your sampling options. Use `suites` to list IDs and numbers, or `run --suites 1,3` to select by number. The run ID links all the artifacts. [CLI workflow walkthrough](README.md#run-staged-traffic-from-the-cli)

Use `python3 lf_l3_l4_toolbox.py scenario PLAN.json --output DIRECTORY` when you want to start from a saved plan. `--through ID` runs through a stage boundary, and `--step ID` triggers the next named step, including a manual report. [Staged scenario walkthrough](README.md#run-a-staged-json-scenario)

1. Use existing connected clients with `--device_list`, a named group with `--group_name`, or create virtual stations with `stations` or `--num`.
2. Choose the test suites and the upstream port. Parallel execution runs the suites together. Series execution runs each suite for the full duration and writes a separate sample CSV for each.
3. Read the progress log as it moves through client setup, endpoint creation, traffic start, sampling, traffic stop, verdicts, and optional cleanup. The log prints the results path before the run starts.
4. Open `report.html` in the printed folder for the verdicts, charts, and links to the diagnostic CSVs. Use `--post_cleanup_cx` to remove the traffic created by the suite when it finishes.

For example, run TCP, HTTP and ping for 30 seconds on an existing station. Replace the manager and port names with yours.

```bash
cd lanforge-scripts/py-scripts/codex_toolbox
python3 lf_l3_l4_toolbox.py --mgr 192.0.2.20 suite tcp,http,ping \
    --device_list 1.1.sta0000 --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

For manual control, use `create` to set up one suite, `list` to find endpoint names, and `start` or `stop` to control them. Use `monitor` for samples or `test` to start traffic and evaluate it. The `delete` command stops and removes the selected traffic.

## Functions by task

| Task | Functions in `lf_l3_l4_toolbox.py` |
|---|---|
| Create virtual stations | `create_station` |
| Layer 3 TCP, UDP, QoS and multicast | `create_l3`, `start_l3`, `stop_l3` |
| Layer 4 HTTP, FTP, browser and video | `create_l4`, `start_l4`, `stop_l4` |
| Generic ping and configured commands | `create_generic`, `start_generic`, `stop_generic` |
| Work with mixed traffic | `create_traffic`, `list_traffic`, `start_traffic`, `stop_traffic`, `delete_traffic` |
| Run suites and collect samples | `run_tests`, `run_rounds`, `run_round`, `monitor` |
| Reset client ports and record reconnection | `port_reset` |
| Generate HTML from saved run files | `write_reports` |

Layer 3 uses one creation flow for all its suites. `multiconn` sets the TCP connections per endpoint, `multiendp` sets the number of endpoints per ToS and client, and `tos` selects the traffic classes. QoS uses the same flow with VO, VI, BE, and BK by default. Multicast uses one sender on the upstream and one receiver per client.

The shared `monitor` function uses `lf_l3_l4_monitor.py` for endpoint and Port Manager sampling during suites, standalone monitoring, tests, port resets and roaming. `lf_l3_l4_report.py` reads the saved run files for verdicts and HTML. `lf_create_station.py` handles client discovery, radio planning, WiFi configuration, groups and profiles. `lf_l3_l4_suites.py` provides higher-level Python calls for suites, client management and roaming.

## Python decorators

Add the `codex_toolbox` directory to your project's `PYTHONPATH`. The decorators use the toolbox and its LANforge
dependencies from that directory.

```bash
export PYTHONPATH="/path/to/lanforge-scripts/py-scripts/codex_toolbox${PYTHONPATH:+:$PYTHONPATH}"
```

```python
from lf_l3_l4_decorators import create, monitor, start, stop, suite

manager = "192.0.2.20"
client = "1.1.sta0000"
endpoint = "1_sta0000_tcp_l3"

@suite("tcp,ping", manager, clients=client, upstream="1.1.eth2", duration="30s",
       multithread=True, post_cleanup_cx=True, result_arg="lanforge_result")
def run_and_get_reports(*, lanforge_result):
    return lanforge_result["reports"]

@create(manager, proto="tcp", device_list=client, upstream="1.1.eth2")
@stop(manager, endpoint)
@start(manager, endpoint)
@monitor(manager, endpoint, duration="30s", multithread=True, csv="./results/tcp.csv")
def collect_tcp():
    return "./results/tcp.csv"
```

Calling `collect_tcp()` creates and starts the endpoint, collects samples, calls the function body, and stops
traffic. `stop` also runs if an inner operation raises. `start`, `stop`, and `monitor` accept a single endpoint
name or a list of names. Omitting names selects all endpoints, as on the CLI.

The decorators run on each invocation of a synchronous function and preserve its return value. `result_arg`
passes a command's result dictionary as a keyword argument. A nonzero toolbox exit raises `ToolboxError`, whose
`result` attribute contains the command result, including any available suite verdicts and reports.

## Results files

The default results folder is `codex_toolbox/toolbox_results/<date_time>_<command>_<tests>/`.

| File | Contents |
|---|---|
| `<stem>.csv` | One row per client per timestamp with Layer 3, Layer 4, Generic and Port Manager fields |
| `<stem>_run.json` | Endpoints, traffic targets, reset clients and radio metadata used to calculate verdicts |
| `<stem>_monitor_log.csv` | Timestamped collector events, including start, save, missing data, retries and completion |
| `<stem>_wifi_msgs.csv`, `<stem>_ping.csv`, `<stem>_port_reset.csv` | WiFi messages, ping replies and reconnect measurements when collected |
| `<stem>.log` | Command and run progress |
| `<stem>_summary.csv`, `report.html` | Verdicts and charts built from the saved files |

The report shows virtual stations by their short aliases, such as `sta0000`, and real clients by their Resource Manager names. In the CSVs, `client name` is the display label and `client` is the LANforge port ID.

**Moving the folder.** No helper file is needed: each script puts its own folder on `sys.path` (local modules
import each other by name) and takes the lanforge-scripts root (`py-json`, `py-scripts/lf_logger_config.py`) as two
folders up, i.e. it expects `lanforge-scripts/py-scripts/<folder>/`. Anywhere else, set
`LANFORGE_SCRIPTS=/path/to/lanforge-scripts` (without it the scripts stop with that hint). After a move, run
`tools/toolbox_check.py` (imports, all 30 `--help`s, logic on fixed data, groups / profiles / DUT, port reset on a fake LANforge, generic ping commands, the suites API and its docstrings) and `tools/toolbox_check.py --mgr <ip>
[--robot_ip <ip>]` (also reads clients / endpoints / attenuators / robot, changes nothing); exit 0 = all good.

## How it works

**Classes.** `L4Test`, `L3Test` (multicast included) and `GenTest` (Generic tab) share one interface (`Traffic`: create / start / stop /
delete / stats / verdict) and only add their own LANforge commands for one client. `monitor` samples the endpoints into the CSV. The report gives PASS/FAIL per endpoint, per client and per (test, SSID). Names are
`<resource>_<port>_<token>_<l4|l3|gen>`, where token = test plus any variant (e.g. `udp-VO-c2`); cross-connects are `CX_` + that.
`start` / `stop` / `delete` / `monitor` / `test` take any mix of names.

**Scenarios (`main()` → `SCENARIOS`).** Each command is one scenario function taking `(lf, args)` and returning the
exit code; `main()` only sets up logging / workers / background scan / the results folder and calls
`SCENARIOS[cmd]`. `create` → `scenario_create`, `start` / `stop` / `delete` → `scenario_control` (delete stops
first), `list` → `scenario_list`, `monitor` → `scenario_monitor`, `test` → `scenario_test`, `suite` / `run` →
`scenario_tests` → `run_tests` (pre-cleanup → plan → clients → rounds → post-cleanup), `roam` →
`toolbox_roaming_standalone.start`, `stations` / groups / profiles / dut → `lf_create_station`. Another script can call
any of them directly (`tb.run_tests(lf, args)`); a new command = one function + one `SCENARIOS` entry.

**Request workers (`--workers`, all three scripts).** Creating / configuring / starting / deleting clients and
endpoints and each port-reset step go out from a pool of workers at the same time, as webGUI create_station_parallel.
`auto` (default) decides before every such step from the machine running the script: 4 per free hardware thread
(threads − current CPU use, psutil or the load average), 2..24, never more than the process may still start; a number
= at most that many, still capped. The log says `request workers N (auto; this machine: T threads, C cores, F threads
free)` whenever it changes. A step started inside another one runs in its worker (threads never multiply). Steps keep
their order: every client is created / configured and has an IP before any traffic CX is made (`Clients ready: N`).
41 clients x 12 suites: endpoints made in ~80 s (one after another it was ~7 min).

**Station pre-cleanup.** Add `--pre_cleanup` or `--precleanup` to `stations`, `workflow … stations`, or
`lf_create_station.py create` to remove virtual stations and their traffic on the radios selected by `--radio`.
With `--confirm`, review the deletion list and the creation plan before the command changes the manager.

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.103 stations \
  --num 4 --radio 1.1.wiphy0 --ssid Robot_Testing --security wpa2 \
  --passwd "$wifi_password" --precleanup --confirm
```

Use `workflow … clients --available` to query available real and virtual clients. Use `workflow … connect` to join
selected clients to Wi-Fi and save their ports for suite creation. On `connect`, `--precleanup` removes traffic
attached to the selected ports before configuring Wi-Fi. [Discover and configure workflow clients](README.md#discover-and-configure-workflow-clients)

**Concurrent monitoring (`--multithread`).** Layer 3, Layer 4, Generic, and Port Manager bulk requests already
run concurrently. Add `--multithread` to also send `/wifi-msgs` on its own worker as part of the same sampling cycle.
Each cycle collects the replies before writing a combined sample. `--no_wifi_msgs` disables Wi-Fi message requests.
Use the flag with `monitor`, `test`, `run`, `suite`, or either roaming mode. The Python suite API accepts `multithread=True`.

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 monitor --duration 30s --multithread
```

**Background scan (`--bgscan`, on by default).** Every virtual station and Linux laptop set up through
`lf_create_station.py` (`create`, `connect`, the toolbox's `--num` / `--connect` / groups, `roam`, the roaming script)
gets a wpa_supplicant `bgscan` before it comes up, so it keeps scanning while connected and can roam / band-steer on
its own instead of only after losing the AP. Default `learn:30:-65:300`: scan every 30 s while the signal is below
-65 dBm, every 300 s above it (`learn` also remembers the channels it saw and scans those). Any other value is passed as
it is (`--bgscan learn:10:-70:120`); `--bgscan off` = none. A profile's `bgscan=` wins for its group. Sent with
`set_wifi_custom`, which appends, so it is cleared first (`[BLANK]`): re-running `connect` never stacks lines, and
`off` removes it from existing stations. Windows, macOS and Android clients are not touched (no wpa_supplicant line).
Why not `simple` (lf_roam_test.py's `simple:30:-65:300`): on mt7915e radios (192.168.245.117) a station with it
dropped itself (local deauth, reason 3) right after every connect, in a loop, and took the other stations on that
radio down too; `learn` stays connected. `simple:...` can still be given for radios where it works.

**Parallel or series (`--execution`, `run` / `suite`).** `parallel` (default): every test at the same time, one
CSV. `series`: one test after another in the given order on the same clients, each for `--duration` with its own
create → start → sample → PASS/FAIL → delete; files `<csv stem>_<test>.csv` + `_<test>_summary.csv` per test and one
combined `<csv stem>_summary.csv`. New `--num` stations are made once and removed at the end. In series, Android
phones run both browser and video (no split needed).

**WiFi messages (debugging, on by default).** While any run samples, the toolbox reads LANforge's WiFi messages (GET
`/wifi-msgs/last/1000`: supplicant / driver events - scan, auth, assoc, 4-way handshake, CQM, deauth / disconnect with
the reason code) and writes every message of the run's clients once to `<csv stem>_wifi_msgs.csv` (timestamp, resource,
port, text); radio-level lines (`phy #N`) and Android logcat lines (tagged with the ADB serial) from the run's resources
are kept with an empty port. Messages already in LANforge's buffer when the run starts are left out. `--no_wifi_msgs`
turns it off. If more than 1000 arrive between two samples the log warns that some are missing.

**Roaming under traffic (`lf_l3_l4_toolbox.py roam attenuators|robot ...`).** The code lives in
`toolbox_roaming_standalone.py`, which the toolbox loads for `roam` (`add_parsers` / `check_args` / `start`); that
script also runs on its own with the same options. The
toolbox `--tests` run *while* the clients are moved: `attenuators` or `robot` (`--waypoints`, `--dwell`).
- Hops: `--hop 'hop1=1.1.3253:0-1,1.1.3257:0-1' --hop 'hop2=1.1.3253:2-3,1.1.3257:2-3' --hop 'hop3=1.1.3264'` (any
  unique combination of attenuators and 0-based modules `N`, `N-M`, `N+M`, none = all; a module used by two hops, an
  unknown attenuator or module is refused).
- Path: default one cycle in `--hop` order back to the first (hop1 > hop2 > hop3 > hop1; with 2 hops AP1 > AP2 > AP1),
  `--cycles N` repeats it, or `--roam_path` given explicitly.
- Each leg: the hop being left goes from `--min_db` up to `--max_db` while the next hop comes down from `--max_db` to `--min_db`,
  at the same time, every `--step_time` s by `--step_up_db` / `--step_down_db` (both default `--step_db`, 5); other
  hops stay at `--max_db`; then `--dwell` s. `--min_db` / `--max_db` default to the attenuator range 0 / 95 dB (measured:
  200 dB reads back 95.0, below 0 refused). Starting values are restored at the end.
- Robot: `--robot_ip`, `--waypoints` = names the robot knows and / or `x:y[:theta]` (metres, degrees), one cycle back
  to the first point (1 > 2 > 1), `--cycles N`, `--dwell` s at each, `--max_wait_time` s per point. Reeman REST API
  (as lf_base_robo.py): waypoints checked against /reeman/position, battery > 20 % required, arrival = nav_status
  res 3 + within 0.5 m (pose), one re-send if it stops moving. Every run ends on the charging dock `--dock` (default
  `DockingStation`, must be a saved point), also after an error / Ctrl+C, then waits up to 30 s for the robot to
  report charging (charge flag 8 / 2). Waypoint items: `x:y[:theta]` = coordinates (`/cmd/nav`), anything else =
  a saved point's name (`/cmd/nav_name`), also when it looks like a number (`1`, `2`). The track's `where` has the
  target and the live pose. Clients can be any mix of real and virtual.
- Every second: each client's AP (BSSID), channel, signal, IP, realtime received rate (`rx rate (last)`). A BSSID
  change = a roam: roam time and traffic gap. `--execution series` = one sweep per test. PASS: endpoints pass, roams
  ≥ `--min_roams` (default: legs), every roam ≤ `--max_roam_time` s (default 5).
- Files: `<stem>_<sweep>.csv` (+ summary), `<stem>_track.csv`, `<stem>_roams.csv`, `<stem>_roam_summary.csv`.

**Generic tab (`ping`, `generic`): one generic endpoint + CX per client** (`add_gen_endp` type `gen_generic`,
`ClearPortOnStart`, `set_gen_cmd`, report timer 1 s), as gen_cxprofile / lf_interop_ping.py; a test like any L3 / L4
one (parallel / series, groups, `--group_tests`, `run --proto ping`). Stats from `/generic/all` (`gen.*` columns);
only the toolbox's `*_gen` endpoints are touched.

| Test | Command (per client) | PASS |
|---|---|---|
| `ping` | virtual / Linux `lfping -I <port> -i <interval> <dest>` · macOS `lfping -b <port> ...` · Android `ping -i <interval> <dest>` · Windows `py lfping.py -S <client ip> -n -1 -dest_ip <dest>` (GenCreationGUI) | replies / pings sent over the whole run ≥ `--pass_pct`: lfping's own counters (`rx:` / `drop:`) added up over each lfping run, pings sent while it printed no replies (e.g. after a port reset) count as lost, and the score is capped by the share of samples the endpoint was running (a ping stopped after a reset fails) - the Generic tab's `rx pkts` can stay 0 while replies come back; summary also has sent, recv and the average reply time per endpoint and per client (lfping's avg; Android `ping`: average of the replies seen) |
| `generic` | `--gen_cmd` with `{port}` `{ip}` `{dest}` `{interval}` filled in, e.g. `"iperf3 -c {dest} -t 0 -B {ip}"`. A ping command (`ping`/`lfping`) is not repeated: generic is skipped when `ping` also runs, else `ping` runs in its place | running in ≥ `--pass_pct` % of the samples |

`--ping_dest` (default: the `--upstream` port's IP), `--ping_interval` (s, default 1; Windows fixed by lfping.py).
Ping output is not stored raw: the combined CSV gets the newest ping's `seq`, `rtt ms`, `min / avg / max rtt ms`,
`ping recv`, `ping dropped`; every ping once (by sequence number) goes to `<stem>_ping.csv` (timestamp seen, client,
endpoint, seq, rtt ms, sent, recv, dropped, min / avg / max). A seq going down = lfping restarted (e.g. a port reset).
`generic` keeps its raw `last results`.

**Port reset (`port_reset`, real and virtual clients).** A test name like the others (`suite http,udp,port_reset`,
`--group_tests g1=port_reset`), as LANforge's Port Reset test (virtual) and `lf_interop_port_reset_test.py` (real
clients; the webGUI's port_reset). No endpoints: `--reset_count` times (alias `--iterations`, default 5), after
`--reset_interval` s (alias `--time_int`, default 10), all its clients are reset at once:

| Client | Reset |
|---|---|
| virtual station | `reset_port` |
| Linux / Windows / macOS | admin down → admin up |
| Android | WE-CAN stop → `svc wifi disable` → `svc wifi enable` → WE-CAN start |

Each client is polled every 0.5 s (+ the `/port/all` answer time) from the moment the resets are sent:
`drop s` = until first seen down / without IP / phantom (an Android keeps showing its old IP while WE-CAN is stopped;
LANforge marks its port phantom instead), `down to back s` = from then until back up with an IP (its own outage),
`reconnect s` = reset start until back (includes LANforge sending all resets); + SSID, BSSID, IP. Not back within
`--reset_timeout` s (default 60) = FAIL for that reset; not seen down within 20 s = "no drop seen" (macOS drops 13-17 s
after admin down; a drop after that still counts). PASS per client if ≥ `--pass_pct` % of its resets reconnected. `--reset_clients virtual,android,...`
resets only those of its clients (default all). With `--execution parallel` the resets run in a thread during the
round's traffic (stops at `--duration`, warning if fewer resets were done; the traffic CSV shows each drop, and
those clients' endpoints may fail `--pass_pct`); with `series` (or alone) it is its own round and runs every reset.
Files: `<stem>_port_reset.csv` (one row per reset per client) + `client` rows `test = port_reset` in the summary.
Not with `roam` (refused). iOS is skipped, and so is an Android without an ADB device on this LANforge (its WiFi
can only be toggled over ADB; admin down/up has no effect on a WE-CAN port). A reset with no drop seen still
counts as reconnected (seen on macOS 1.154 and before the phantom check on Android) — open item.

**Groups and profiles (`--group_name` + `--profile_name`, as DeviceConfig.py / lf_interop_*.py).** A *group* is a
named set of clients: any `--device_list` items (virtual or real: port, OS, SSID, hostname, serial, ...) plus
`+N` / `+N@<resource or radio>` = N new virtual stations. A *profile* is a named network: `ssid`, `security`,
`passwd`, `bssid` (one AP radio, e.g. a DUT's 5 GHz BSSID), `mode` and any enterprise option.
`--group_name g5,g2 --profile_name dut5g,dut2g` puts each group on its own profile (one profile = every group; no
profile = the group's clients are used as they are). This is the place for DUT logic: one profile per DUT radio /
SSID, groups mapped to them.
- Stored in two CSVs in the toolbox folder: `toolbox_groups.csv` (one column per group, one member per cell — the
  DeviceConfig `--file_name` layout) and `toolbox_profiles.csv` (one row per profile). `--group_file` /
  `--file_name` and `--profile_file` point elsewhere; DeviceConfig's own groups file and `py-scripts/profile.csv`
  work as they are (`enc`, `key_management` understood; rows for another `Lanforge` skipped).
- Or inline, no files: `--group "g5=1.1.sta0000,android,+4@1.2"`, `--profile "dut5g ssid=Test_Wifi security=wpa2
  passwd=secret bssid=2E:B7:7C:E1:BC:4B"` (repeat; inline wins over the files). `lf_create_station.py groups|profiles
  ... --save` writes them to the files, `--delete a,b` removes; without either they are listed (groups with the
  clients they match now).
- Making a group from what is on the system: `groups --create` lists every client (virtual first) with a number,
  kind, OS, port, SSID, BSSID, IP, shows the existing groups, suggests the next free name (`g1`, `g2`, ...) and takes
  numbers `1,3,5-8`, `all`, any `--device_list` word (`android`, `virtual`, an SSID) or `+N[@1.2]`; repeat, `q` to
  finish. It prints the inline `--group "..."` options and the `--group_name` / `--profile_name` to use, and saves on
  `y` / `--save`. Android phones are stored by serial, others by WiFi port. `--pick g1=1,3-5` (repeat) = the same
  without questions.
- DUTs: `dut --dut_name AP1 --ssid X --passwd Y --security wpa2 [--bssid ..] [--ssid_idx N]` (asks for what is
  missing) stores a profile `AP1` (slot 0) / `AP1-<N>` with a `dut` column, used like any profile
  (`--profile_name AP1,AP1-1`). `--lanforge` also adds / updates the DUT in LANforge's DUT database (`add_dut` +
  `add_dut_ssid`, flags as create_chamberview_dut.py). `dut --list` lists them. `groups`, `profiles`, `dut` are
  commands of both `lf_create_station.py` and `lf_l3_l4_toolbox.py`.
- Applying (`lf_create_station.py connect --group_name ...`, or `run` / `suite` / `roam` with `--group_name`): new
  `+N` stations are created group by group on their profile, every group's members are configured at the same time.
  A profile's / DUT's `bssid` is only stored until you ask for it with `--use_bssid` (every group) or
  `--use_bssid g5,g2` (those groups); without it clients join any AP of the SSID. When used, stations / Linux /
  laptops are locked to it (`add_sta ap`); Android (WE-CAN) cannot lock it, so every client is checked against the
  BSSID after connecting and one on another AP is left out (warning). (`--bssid` with `--ssid`, outside groups, is
  explicit already and always used.) A client in
  two groups with different profiles is refused.
- Different tests per group: `--group_tests g5=http,ftp --group_tests g2=tcp,udp` (repeat); a group without one runs
  the common tests (`suite <tests>`, `run --proto`, `roam --tests`). `--execution parallel` = every group's tests at
  the same time; `series` = one test at a time, on the groups that have it. Results get a `group` column (CSV, per
  endpoint / client rows) and per (group, test, SSID) PASS counts.

**Suites are table rows; one generic path for every layer.** Each layer (L4, L3) has a table with one row of
settings per suite (`L4Test.TESTS`, `L3Test.TESTS`, `GenTest.TESTS`); every suite of every layer is created by the same code
(`create_traffic` → the layer's `create`) and started / stopped / deleted by `each_layer`. A new suite is one more row,
not new functions. A suite's settings, a later layer wins: (1) its row; (2) the layer's common options, when given;
(3) its own `--l4` / `--l3 "SUITE key=value ..."` (repeat per suite); (4) the keyword settings of `create_traffic()`
from another script.

**Layer 4: one L4 endpoint + CX per client** (`<res>_<port>_<suite>_l4`). Common options: `--url` (not browser /
video), `--dir`, `--path`, `--url_rate`, `--max_speed`; `--l4` keys: `proto`, `url`, `dir`, `path`, `url_rate`,
`max_speed`, plus `add_l4_endp` fields sent only when set (no global flags): `timeout` (connect ms, default 10000),
`ip_addr`, `user_agent`, `dns_cache_timeout`, `proxy_server`, `proxy_port`, `proxy_userpwd`, `proxy_auth_type`,
`http_auth_type` (hex like `0x200` works), `ssl_cert_fname`, `quiesce_after`, `quiesce_after_sec`, `block_size`,
`smtp_from`, e.g. `--l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000"`. Any name without a row runs
as that curl proto (`https`, `sftp`, `scp`, `tftp`, `smtp` ...).

| Suite | URL | Extra |
|---|---|---|
| `http` | `dl http://<upstream IP>/ /dev/null` | LANforge HTTP service switched on on `--upstream` |
| `ftp` | `dl ftp://user:pw@<upstream IP>/ftp_test.txt /dev/null` | FTP service on; file checked first (2 MB if missing; `--file_size` recreates it) |
| `browser` | `dl http://<--browser_url> /dev/null` | **Android only** (WE-CAN app): `proxy_auth_type 0x2200`, `timeout 1000` |
| `video` | `dl <--video_url> /dev/null` | **Android only**: `proxy_auth_type 0x12200`, `timeout 1000`, `ca-bundle.crt`, `set_l4_endp` media source / quality; `--media_quality` selects the stream quality |

What each L4 suite fetched goes to `_run.json` `"suites"`: the URL (FTP password masked), the FTP file's real size
(read on the LANforge after it is checked / created), video source / quality / target, a `--l4 "<suite>
min_rate=<bps>"` target. The HTML report prints it under each suite's chart.

Windows clients write to `NUL` instead of `/dev/null`.

**Layer 3: one CX per client per ToS value × `multiendp`**, side A (`-A`) on the client, side B (`-B`) on `--upstream`,
as create_l3.py / WiFi Capacity (`AutoHelper` flag, `UseAutoNAT` for UDP).

| Suite | Protocol | ToS | multiconn | multiendp |
|---|---|---|---|---|
| `tcp` / `tcp6` | TCP | none | 10 (as WiFi Capacity) | 1 |
| `udp` / `udp6` | UDP | none | 1 | 1 |
| `qos` | UDP | VO, VI, BE, BK (one CX per access category) | 1 | 1 |
| `mcast` | multicast | VO (`--multicast_tos` or `--l3 "mcast tos=..."` to change; one value) | 1 | – |

Common options: `--tos` (the CX suites tcp, udp, tcp6, udp6, qos; e.g. `--tos VO,VI,BE,BK`), `--multicast_tos`
(mcast only, e.g. `VO`), `--multicon` / `--multiconn`, `--cx_cnt` / `--multiendp`, `--upload`, `--download`.
`--l3` keys: `proto`, `tos`, `multiconn`, `multiendp`, `upload`, `download`, plus `add_endp` fields sent only when
set: `payload_pattern` (increasing | decreasing | random | zeros | ones | PRBS_11_8_10 ...), `use_checksum` (YES | NO),
`ttl` (multicast default 32), `send_bad_crc_per_million`, e.g. `--l3 "tcp payload_pattern=increasing" --l3 "mcast
ttl=8"`. UDP and multicast always run 1 connection.

```bash
# qos with the four access categories, multicast at VO, tcp / udp with their own settings, all at the same time
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite qos,mcast,tcp,udp --device_list Test_Wifi --upstream 1.1.eth3 \
  --tos VO,VI,BE,BK --multicast_tos VO \
  --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "udp tos=VO multiconn=4 multiendp=10"
# qos over TCP; ftp with a bigger file at 60 URLs / 10 min
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 suite qos,ftp --device_list Test_Wifi --upstream 1.1.eth3 \
  --l3 "qos proto=tcp" --l4 "ftp path=/big.bin url_rate=60"
```

```python
# the same from another script (tb = lf_l3_l4_toolbox; ports already up with an IP)
args = {"upstream": "1.1.eth3", "download": "10M"}   # or the parsed CLI
names  = tb.create_traffic(lf, args, "mcast", ports, tos=["VO"])
names += tb.create_traffic(lf, args, "qos", ports, tos=["VO", "VI", "BE", "BK"])
names += tb.create_traffic(lf, args, "tcp", ports, tos=["VO"], multiconn=4, multiendp=10)
names += tb.create_traffic(lf, args, "udp", ports, tos=["VO"], multiconn=4, multiendp=10)
names += tb.create_traffic(lf, args, "ftp", ports, path="/big.bin", url_rate=60)
tb.each_layer(lf, names, "start")   # ... "stop", "delete"
```

Names: `<res>_<port>_<suite>[-<ToS>][-c<n>]_l3`, e.g. `1_sta0000_qos-VO_l3`, `1_sta0000_tcp-VO-c7_l3`.

| Option | Effect |
|---|---|
| `--upload` / `--download` | side A / side B rate in bps (`2M`, `500K`); `MIN-MAX` = bursty; `0` = no traffic that way |
| `--load_mode` | how the rate is split: `per_client` (default) = each client's total per test, divided over its CXs (ToS × `--cx_cnt`) and, for TCP, its `--multicon` connections; `intended` = total for all clients, divided the same way; `per_cx` = every CX connection runs at the full rate. Note: webGUI wifi_capacity gives every CX the full rate and does not divide by multicon (LANforge applies the rate per connection, so it offers rate × multicon × cx_cnt); the toolbox keeps "the rate set = the client's total" |
| `--upload_pdu` / `--download_pdu` | payload bytes, `-1` = MTU; `MIN-MAX` = random size |
| `--multicon N` / `--multiconn N` | every L3 suite: TCP connections per endpoint (suite default; UDP always runs 1). LANforge applies the endpoint rate to each connection, so the toolbox divides it by N unless `per_cx` |
| `--cx_cnt N` / `--multiendp N` | every L3 suite: N CXs per client per ToS (multi-endpoint), token suffix `-c1..-cN` |
| `--tos BE,VI,VO` | CX suites: QoS (`BE BK VI VO Voice Video` or a number); a comma list makes one CX set per ToS |
| `--multicast_tos VO` | multicast sender and receivers |
| `--l3 "SUITE key=value ..."` | one suite only, wins over the three above (see the table) |
| `--ip_port` | side A port, passed to `add_endp`; `payload_pattern`, `use_checksum`, `ttl`, `send_bad_crc_per_million` are `--l3` keys |

**Multicast (`mcast`, part of L3)**: one `mc_udp` sender `<res>_<upstream>_mcast-tx_l3` on `--upstream` at
`--mcast_rate`, a receiver `<res>_<port>_mcast_l3` on every client (`--mcast_group` 224.9.9.9, `--mcast_port` 9999;
first `--tos` value). There is no CX: they are started / stopped with `start_endp` / `stop_endp`.

**PASS/FAIL (per endpoint, `--pass_pct`, default 80)**, counted from the endpoint's first to its last sample:
- L4 checks that bytes moved in the configured direction. When URL counters are available, it compares successful
  URLs against attempted URLs using `--pass_pct`. Video can report bytes without URLs. When URL traffic is reported
  for video, the application must also show playback evidence.
- The L4 summary and per-client tables show the final byte and URL counters and the amounts accumulated between
  samples. Average download or upload rate is the transferred byte count × 8 divided by elapsed sample time.
  `--max_speed` limits configured traffic. `--l4 "<suite> min_rate=<bps>"` adds an explicit rate requirement.

- L3: per direction with a rate set, realtime received rate / (sender's rate × its configured `--multicon`
  connections; 'cx active' jumps between 0 and N from sample to sample, so it is used only as a fallback); the worse
  direction counts. Realtime = the `rx rate (last)` field of `/endp/all` (`tx rate (last)` for the multicast sender),
  averaged over the run from its first non-zero sample (L4's `rx/tx rate (last)` from `/layer4/all` is reported too).
- Multicast: receivers: realtime received rate / sender rate; the sender: realtime sent rate / its rate.
- Ping: replies / pings sent over the whole run, capped by running %; port_reset: share of its resets it came back from.
- Nothing to count (Android video, all rates 0): share of samples with `rx rate (last)` or `tx rate (last)` > 0.

The log shows each endpoint's basis and success %, then pass/fail counts per (test token, SSID).

On Android the WE-CAN app plays browser/video itself (real browser / video player). It plays one at a time, so the
phones are split between browser and video. **browser / video run only on Android phones**: on virtual stations and
laptops the L4 engine would only fetch the URL (for video just the ~750 B HLS playlist), so they are left out (log:
`video runs in the Android app: N phone(s) ..., M other client(s) left out`); a suite with no phone is skipped.
Reports of older runs leave such endpoints out too (OS from the run log's `Targets:` line). Windows clients get `NUL`
instead of `/dev/null`.

**Android clients = the Interop tab (`/adb/all`).**

| ADB entry | Configured (`--connect`, port reset) | Traffic |
|---|---|---|
| phantom | never (not even listed) | no |
| not phantom, WE-CAN app online | yes, over ADB | yes |
| not phantom, WE-CAN app / resource offline | yes — configuring starts the app; `connect` waits until it reports back with a live port + IP (`--timeout`, default 120 s), else logs `WE-CAN app not back on LANforge` | once it is back |
| none (resource only, e.g. 1.30 on .117) | no — LANforge reaches Android WiFi only over ADB (as py-json `interop_connectivity.Android`) | yes, if already on the SSID |

The WE-CAN app must report to a LANforge address the phone can reach: `--server_ip`, default the `--upstream` port's
IP (LANforge on the phones' network), else `--mgr`. With `--mgr` on a management network the phones cannot reach
(192.168.245.117 vs 172.16.x on .117), they get configured but stay phantom. `/interop/all` is not served by 5.5.4.

**`--device_list` (same in both scripts; `--clients` / `--ports` are aliases).** Comma-separated, mix freely:

| Selector | Example | Matches |
|---|---|---|
| port | `1.1.sta0001`, `1.30.wlan0`, `1.154.en0` | that WiFi port, virtual or real alike |
| `all` / kind | `all`, `virtual`, `real` | every client / by kind |
| OS | `android`, `linux`, `windows`, `macos`, `lanforge` | by OS (case-insensitive) |
| SSID | `Testing_wpa2` | clients currently on that SSID (**case-sensitive**) |
| resource | `1.30` | all clients on that resource |
| name / serial / user | `lin-16`, `vivo23` | hostname, Android serial or user name |

Only connected clients (port up with an IP) are tested; any others are listed as skipped.
`--num N --ssid ... --security ... --passwd ...` creates N new virtual stations for the run. `--num max` fills every
currently free slot on the radios selected by `--radio` and preserves stations already using those slots. The radio
plan is shown and needs `y`, or `--yes`. Nothing is deleted by default: `--pre_cleanup` clears the LANforge before the
run (every CX / endpoint and every virtual station except the `--device_list` clients), `--post_cleanup_cx` deletes the
run's CXs afterwards, `--post_cleanup_all` also deletes every virtual client it used and removes the real clients'
WiFi profiles (Android: stop WE-CAN, clear profiles, WiFi off; laptops: WiFi port down).
`--connect` also moves the `--device_list` clients onto `--ssid` first. By default they are tested as they are.

Use `--pre_cleanup --device_list real --num max` to delete and rebuild all virtual stations with the supplied
credentials while preserving real clients. Omit `--pre_cleanup`, `--connect`, and `--post_cleanup_all` to fill only
unused slots without changing any existing client configuration.

When `--num max` finds zero free slots, station creation is a successful no-op. The suite continues with the existing
clients matched by `--device_list`. For example, `--num max --device_list all` runs all connected clients even when
every radio is full.

**Connection events (every run).** Per client and sample: a non-MAC `ap` (`Not-Associated`) = a **disconnect**;
back on the same BSSID = a **reconnect**; a move is judged against the last real BSSID / channel. Without DUT
BSSIDs: a new channel = **band steering**, same channel + new BSSID = **roam**. With both BSSIDs in DUT profiles
(`dut --dut_name ... --bssid ...`, read from `--profile_file` / `toolbox_profiles.csv`): another DUT = roam, same
DUT = band steering; events then show `(DUT A -> B)`.

**Realtime logging vs reporting.** `lf_l3_l4_toolbox.py` only does the realtime part: it samples every second and
writes the combined CSV, `_ping.csv`, `_port_reset.csv`, the run log and `_run.json` (endpoint names, configured TCP
connections, DUT BSSIDs, pass %, each client's radio · driver, each L4 suite's URL / FTP file size / video target) as
the run goes. `lf_l3_l4_report.py` reads those files and writes `_summary.csv`
(every verdict, per-client / per-test results, client totals, SSID / channel segments, connection events, port reset);
the toolbox calls it at the end of every round (`Monitor.evaluate` → `summarize`). Run it on its own to report a
finished run again, e.g. with another threshold (checked: the 41-client 2026-11-12 run gives the same 452 endpoint
verdicts and 41 client totals as the original summary, in 0.4 s):

Normal terminal output filters repetitive multiline `LFRequest.py` API response blocks. Every complete ERROR record
is still written to the run's `.log` file. Global `--debug` shows the full responses and verbose data in the terminal.

```bash
python3 lf_l3_l4_report.py toolbox_results/<run folder>/                    # every run in the folder
python3 lf_l3_l4_report.py toolbox_results/<run folder>/<tests>_parallel.csv --pass_pct 90
python3 lf_l3_l4_report.py toolbox_results/<run folder>/ --detailed_csv   # + the by-suite / by-client files
```

**Results.** Each run gets a new folder `codex_toolbox/toolbox_results/<date_time>_<cmd>_<tests>/` with:
- `<csv-stem>_faults.csv` when expected endpoints are missing from LANforge stats. One bounded row per endpoint lists
  client, Resource Manager name, traffic, layer, reason, occurrence/streak counts, and recovery state/time.
- A dynamically named CSV from the command, suites, and execution mode (or the explicit `--csv` name), one row per
  client per sample (`--interval`, default 1 s):
  `timestamp, client, tests`, then for each endpoint `<token>.endpoint` + `<token>.l4.*` (`/layer4` fields) or
  `<token>.l3.a.*` / `<token>.l3.b.*` (both sides of a CX) / `<token>.l3.*` (multicast) (`/endp` fields) or
  `<token>.gen.*` (Generic tab), then the client's `port.*` once. Extended Port Manager (`probe.*`) stats are not collected for now: the code is
  commented out in `Monitor.sample` (two lines to uncomment), so no probe thread and no `/probe` requests run.
  Written fields (2026-11-17, the rest is commented out in the code, uncomment to add back):
  - L3 (`L3_FIELDS`): `tx rate (last)`, `rx rate (last)`, `type`, plus what the report reads: `name`, `run`, `delay`
    (RTT), `rx drop %`. PASS/FAIL targets come from `_run.json` (configured rate x connections; multicast sender rate),
    so `min rate` / `cx active` are not needed.
  - `port.*` (`Monitor.PORT_FIELDS`): ssid, status, security, phantom, mode, mac, key/phrase, ipv6 address, ip, device,
    channel, ap (BSSID), 4way time (us), plus what the report reads: down, signal, noise (SNR), wifi retries.
    Commented out: alias, chain rssi, avg chain rssi. `key/phrase` is the WiFi passphrase: treat the results as
    sensitive outside the lab.
  - Extended Port Manager (`probe.*`): not collected (commented out in `Monitor.sample`).
  - L4 (`SKIP_FIELDS["l4"]` left out): `ftp-host`, `ftp-port`, `ftp-stor`, `tx rate`, `rx rate`, the 1-minute
    averages, `rslv-p`, `eid`, `entity id`, `elapsed`, `write`, `fb-avg/max/min`, `frame-rate`, `http-p/r/t`,
    `dns-avg/max/min`; 32 fields stay, incl. `total-urls`, `total-err`, `bytes-rd`, `rx/tx rate (last)`, `status`
    (PASS/FAIL and the client totals) and the failure reasons `rslv-h` (DNS), `!conn` (connection), `acc. denied`,
    `login-denied`.
  - Generic: all fields except 1-minute averages.
- `l3_l4_<cmd>_run.json`: what the report needs besides the CSV.
- With `--detailed_csv` only (default: the combined CSV alone; also `lf_l3_l4_report.py <run> --detailed_csv`
  afterwards): `l3_l4_<cmd>_by_test/<suite>.csv`: one file per test suite, all clients, each row
  `timestamp, group, client, test, endpoint`, the suite's own API fields (`tcp` / `udp` / `qos` / `mcast` …: Layer-3
  `/endp`; `http` / `ftp` / `browser` / `video`: Layer-4 `/layer4`; `ping` / `generic`: Generic `/generic`), then the
  client's `port.*`. ToS / multi-endpoint variants (`qos-VO`, `tcp-VO-c2`) stay in their suite's file;
  the multicast sender is in `mcast.csv`. `port_reset.csv`: only `port.*` of the reset clients, every
  second (the reset clients are sampled even when `port_reset` runs alone).
- `l3_l4_<cmd>_by_client/<client>.csv`: one client, every API merged (its rows of the combined CSV).
  Size: `_by_test` repeats a client's port stats on each of its endpoint rows (~2.5-3.7x the combined CSV in
  the 2026-11 runs); `_by_client` ~1x.
- `l3_l4_<cmd>_summary.csv` (by `lf_l3_l4_report.py`), `level` =
  `endpoint` (connections, got / set Mbps per direction or URLs / errors or sent / recv, success %, live %, result),
  `client` (per client and test: endpoints / connections added up, result),
  `test` (per test token and SSID: endpoints, passed, result),
  `client-total` (as webGUI wifi_capacity: dl / ul avg + peak Mbps over all its L3 + L4 endpoints - download received
  at the client, upload received at the upstream (side B), only while the endpoint runs; RTT avg / worst (side A + B
  delay of its running L3 CXs); RSSI avg / worst; SNR (when the noise is a real floor); worst rx / tx drop %; state
  phantom / down / with_ip / associated / scanning; ip, mac, wifi retries, channel; first / last seen; down /
  phantom seconds; disconnects, roams, band steering; state / ssid / channel / bssid / mac change counts; events),
  `ssid` and `channel` (per value and BSSID: clients, samples, dl / ul per client-sample, RTT, RSSI, drops),
  `client` rows with test `port_reset` (resets, reconnected, avg / max reconnect and down-to-back s), when run.
- `l3_l4_<cmd>_ping.csv` (every ping once) and `l3_l4_<cmd>_port_reset.csv` (one row per reset per client), when run.
- `l3_l4_<cmd>.log`: the exact command, then the whole run with the same tables.
A sample in which LANforge left out some endpoints is skipped (no false 0 Mbps), at most 3 in a row.
An HTML report of a run folder: `lf_l4_toolbox_work/make_l3l4_report.py <run folder>` (outside the toolbox): tiles;
Suites table (clients passing per suite: a client passes when all its endpoints of it pass); Clients table (radio ·
chipset under each client, cell % = success, hover = basis); Ping table (whole-run sent / recv / loss, RTT min / avg /
max); port reset table; one full-width download chart per suite, one after another, on clock time, with what the
suite fetched underneath (FTP: file, URL, complete transfers × file size + bytes of failed transfers; http / browser:
URL, bytes per URL; video: stream, quality, target, player stats; L3: rate set per client); qos (one line per AC) last.

Rows are written to the CSV every `--flush` seconds (default 60) and then freed from memory. If a sample fails, the rows
so far are written and sampling continues. `--csv` with a directory (e.g. `/tmp/x/a.csv`) is used as given instead.

## Radios, virtual APs, VLANs and WiFi capture

Four lab-setup commands, taken from the webGUI's `lf_modify_radio.py`, `create_vap.py` and `lf_sniff_radio.py`
(VLANs from lanforge-scripts' `create_qvlan.py`). They live in `lf_create_station.py`. They are also
commands of `lf_l3_l4_toolbox.py`, steps of a JSON scenario and of a workflow, and calls in `lf_l3_l4_suites.py` and
`toolbox_workflow.Workflow`. Not yet run on a lab: checked against a fake LANforge (`tools/toolbox_check.py`).

| Command | What it does | LANforge commands |
|---|---|---|
| `set_radio` | channel (`36`, `37e` for 6 GHz, `AUTO`), `--antenna` 1x1..8x8 / all, `--txpower`, `--country`, `--radio_mode` on one or more radios | `set_wifi_radio` |
| `vap` | `--num` VAPs per `--radio`: `--ssid`, `--security` open/wep/wpa/wpa2/wpa3, `--channel`, `--bandwidth` 20..320, static `--ip`; `--delete` removes | `set_wifi_radio`, `add_vap`, `set_port` |
| `vlan` | 802.1Q VLANs `--vid 10,20` on `--port 1.1.eth1`, `--dhcp` or static `--ip`; `--delete` removes | `add_vlan`, `set_port` |
| `sniff` | monitor port on `--radio`, `--channel` + `--bandwidth` (center frequency worked out, or `--center_freq`), `--duration` s capture, `--local_outfile` copy; monitor removed after | `set_wifi_radio`, `add_monitor`, `sniff_port`, `iw` over SSH |

VAP flags follow `create_vap.py`: the security flag, 802.11d on 5/6 GHz, 802.11h + 802.11u on DFS channels 52-144,
the bandwidth's HT flags, and PMF required (`ieee80211w` 2) for WPA3. For widths over 20 MHz, `sniff` needs SSH to the
radio's resource (`--ssh_user` / `--ssh_passwd`, default lanforge/lanforge; needs `pip install paramiko`).
`--no_ssh` captures at 20 MHz on the radio's channel.

```bash
# the same options for lf_create_station.py and lf_l3_l4_toolbox.py
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 set_radio --radio 1.1.wiphy0 --channel 36 --antenna 2x2
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 vap --radio 1.1.wiphy0 --ssid lab-ap --security wpa2 \
    --passwd '<wifi-password>' --channel 36 --bandwidth 80
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 vlan --port 1.1.eth1 --vid 10,20 --dhcp
python3 lf_l3_l4_toolbox.py --mgr 192.168.1.10 sniff --radio 1.1.wiphy3 --channel 36 --bandwidth 80 \
    --duration 30 --local_outfile ./capture.pcap

# workflow: saved as setup #N / capture #N under the run ID (a sniff's pcap goes into its step folder)
python3 lf_l3_l4_toolbox.py workflow --run-id lab-004 --mgr 192.168.1.10 vap --radio 1.1.wiphy0 --ssid lab-ap \
    --security wpa2 --password-env VAP_PASSWORD
python3 lf_l3_l4_toolbox.py workflow --run-id lab-004 sniff --radio 1.1.wiphy3 --channel 36 --duration 30
```

JSON scenario steps take the command's options in `args`. A VAP passphrase can come from `{"password_env": "NAME"}`:

```json
{"id": "radio", "action": "set_radio", "args": ["--radio", "1.1.wiphy0", "--channel", "36"]},
{"id": "ap", "action": "vap", "args": ["--radio", "1.1.wiphy0", "--ssid", "lab-ap", "--security", "wpa2",
                                      "--passwd", {"password_env": "VAP_PASSWORD"}]},
{"id": "vlans", "action": "vlan", "args": ["--port", "1.1.eth1", "--vid", "10,20", "--dhcp"]},
{"id": "capture", "action": "sniff", "args": ["--radio", "1.1.wiphy3", "--channel", "36", "--duration", "30"]}
```

Python: `lf_l3_l4_suites.set_radio(mgr, radio, channel=...)`, `.vap(mgr, radio=..., ssid=...)`, `.vlan(...)`,
`.sniff(mgr, radio, channel, ...)`; `Workflow(run_id).set_radio(...)` / `.vap(...)` / `.vlan(...)` / `.sniff(...)`;
`examples/workflow_api_example.py ... radio | vap | vlan | sniff`.

## Extended Port Manager stats: Wi-Fi stats and MLO links

Every monitored run also reads the extended Port Manager data the webGUI's eMLSR, MLMR and Wi-Fi capacity scripts
use. This is on by default; `--no_extended_stats` turns it off.

- `GET /wifi-stats/all/`: bandwidth (20-320 MHz), MCS 0-13, NSS 1-4 and A-MPDU length counters, received (`v_rx_*`,
  `rx_ampdu_*`) and sent (`v_tx_*`, `tx_ampdu_*`), per client. A client without its own row gets its parent radio's,
  and the `source` column says which. Written to `<csv stem>_wifi_stats.csv`.
- `GET /mlo/all`: per MLO link of each client: active, channel, bandwidth, NSS, RSSI, noise, rx / tx rate (last),
  bytes, packets, link MACs. Written to `<csv stem>_mlo.csv`.

A file is written only when LANforge returns data for the run's clients. When one has rows, the report adds the
following charts by itself:
- **Wi-Fi stats:** the share of frames per bandwidth, MCS, NSS and A-MPDU length, for download and upload. The
  counters are cumulative, so the chart uses last minus first per client. A radio shared by several clients is
  counted once, and a counter that reset is handled.
- **MLO links:** each link's rx and tx rate over time, plus a table per link with channel, bandwidth, NSS, share of
  time active, average RSSI, average rates and MB moved.

Not yet run on a lab: checked with fake LANforge replies (`tools/toolbox_check.py`).

## Verified commands

Run from `lanforge-scripts/py-scripts/`. Lab: 192.168.245.117, upstream `1.1.eth2`, SSIDs `Testing_wpa2` / `Testing_wpa3`.
Clients used: virtual `1.1.sta0001`; Android `1.30.wlan0`, `1.13.wlan0`; Linux `1.91.wlan0`; Windows `1.124.wlan0`; macOS `1.154.en0`.

### All tests at the same time

```bash
# 4 tests on 7 existing clients (virtual + Android, Linux, Windows, macOS), 5 minutes
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video \
  --device_list 1.1.sta0001,1.1.sta0002,1.30.wlan0,1.13.wlan0,1.91.wlan0,1.124.wlan0,1.154.en0 \
  --upstream 1.1.eth2 --duration 5m
```
2026-11-07 — exit 0. http 7/7, ftp 7/7 PASS (5 on Testing_wpa2, 2 on Testing_wpa3); browser + video PASS. Ran on the
earlier browser/video code; the 1 m run below confirms the current code.

```bash
# same, 1 minute
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video \
  --device_list 1.1.sta0001,1.1.sta0002,1.30.wlan0,1.13.wlan0,1.91.wlan0,1.124.wlan0,1.154.en0 \
  --upstream 1.1.eth2 --duration 1m
```
2026-11-07 — exit 0. http 7/7, ftp 7/7, browser (1.30: 8 → 35 page loads), video (1.13: 80 MB, 1920×1080) PASS.

```bash
# create 2 new virtual stations + existing clients; every test on real and virtual clients; stations removed after
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video \
  --num 2 --ssid Testing_wpa2 --security wpa2 --passwd lanforge --yes \
  --device_list 1.1.sta0001,1.30.wlan0,1.13.wlan0,1.91.wlan0,1.124.wlan0,1.154.en0 \
  --upstream 1.1.eth2 --duration 30s
```
2026-11-07 — exit 0, 98 s. 30 CXs: http 8/8, ftp 8/8, browser 7/7, video 7/7 PASS (6 clients on Testing_wpa2, 2 on Testing_wpa3).
sta0003/sta0004 were created, tested and deleted.

```bash
# 4 tests, 4 clients, CSV written every 10 s
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video \
  --device_list 1.1.sta0001,1.30.wlan0,1.13.wlan0,1.91.wlan0 --upstream 1.1.eth2 --duration 30s --flush 10
```
2026-11-07 — exit 0 (twice). All PASS. 3 CSV writes, one row per client per timestamp.

```bash
# two tests on a virtual + a Linux client
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp --device_list 1.1.sta0001,1.91.wlan0 \
  --upstream 1.1.eth2 --duration 15s
```
2026-11-07 — exit 0. http 2/2, ftp 2/2 PASS. CSV 30 rows × 380 columns (83 port, 184 probe columns, once per client row).

```bash
# PASS on URL success >= 90 % instead of the default 80 %
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video \
  --device_list 1.1.sta0001,1.30.wlan0,1.13.wlan0,1.154.en0 --upstream 1.1.eth2 --duration 30s --pass_pct 90
```
2026-11-07 — exit 0. 14/14 PASS: every URL test 100 % (0 errors); Android 1.13 video (counts no URLs) live data in 93 % of samples.

```bash
# a URL that does not exist -> every request is a 404 -> FAIL (shows failed URLs are part of total-urls)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http --device_list 1.1.sta0001,1.91.wlan0 \
  --upstream 1.1.eth2 --path /does_not_exist.html --duration 20s
```
2026-11-07 — exit 1 as expected. Both endpoints `urls +15 err +15` (all `nf (4xx)`) → 0 % success → FAIL.

### Step by step

```bash
# 1. L4 endpoints on a virtual + a Linux client -> 1_sta0001_http_l4, 91_wlan0_http_l4 (stay until deleted)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 create --device_list 1.1.sta0001,1.91.wlan0 --upstream 1.1.eth2 --proto http --dir dl
# 2. endpoint stats
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 list --fields name,status,urls/s,bytes-rd,total-err
# 3. start (restarts endpoints that stay idle after the first start)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 start 1_sta0001_http_l4 91_wlan0_http_l4
# 4. per-second CSV of every L4 + Port Manager + probe field
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 monitor 1_sta0001_http_l4 91_wlan0_http_l4 --duration 10s
# 5. PASS if >= 80 % of the URLs each already-running endpoint tried completed
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 test 1_sta0001_http_l4 91_wlan0_http_l4 --no_start --duration 10s --pass_pct 80
# 6. stop, 7. delete
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 stop 1_sta0001_http_l4 91_wlan0_http_l4
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 delete 1_sta0001_http_l4 91_wlan0_http_l4
```
2026-11-07 — all 7 worked. Monitor: 20 rows (2 clients × 10 s). Test: 1_sta0001_http_l4 (Testing_wpa2) and
91_wlan0_http_l4 (Testing_wpa3) PASS. Both endpoints deleted afterwards.

### All tests through one AP (10.28.3.23, SSID Test_Wifi)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,ftp,browser,video --device_list Test_Wifi --upstream 1.1.eth3 --duration 2m
```
2026-11-09 — ran on 17 virtual stations, 68 endpoints, all deleted afterwards. http 16/17, browser 11/17, video 4/17 PASS
(failures: DNS `rslv-h` on internet URLs and timeouts on resource 1.2). ftp 0/17 because `/ftp_test.txt` was missing;
the ftp test now checks for the file by default (next entry).

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite ftp --device_list 1.1.sta0000,1.2.sta17 --upstream 1.1.eth3 --duration 20s --path /ftp_default_check.txt
```
2026-11-09 — no `--file_size`: 1st run "ftp file ~/ftp_default_check.txt: created" (2,000,000 bytes), 2nd run "kept";
2/2 PASS both times. `--file_size 10MB` recreated `~/ftp_test.txt` at 10 MB (8/17 PASS, the rest timeouts on 1.2 stations).

### Layer 3 + multicast (10.28.3.23, Test_Wifi)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp,udp,mcast --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 20s --download 3M --upload 1M
```
2026-11-09 — 9/9 PASS: udp dl 3.02-3.09/3 Mbps, ul 1.00-1.02/1; tcp (10 connections each) dl 29.5-30.2/30, ul 10.1-10.5/10;
multicast sender 1.02/1, receivers 0.96-0.98/1; http 20 URLs each. Everything deleted afterwards.

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,ftp,tcp,udp,mcast --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 40s --tos BE,VO --cx_cnt 2 --multicon 2 --upload 1M-3M --download 20M --download_pdu 512-1472 --load_mode intended --payload_pattern increasing --mcast_rate 2M
```
2026-11-09 — (since 2026-11-17 `--payload_pattern increasing` is written `--l3 "tcp payload_pattern=increasing"
--l3 "udp payload_pattern=increasing"`) (run before the load-mode change: TCP rates were not yet divided by --multicon) L4 + L3 + multicast together on the same 2 clients: 23 endpoints. Checked in the CSV: ToS BE/VO on both
sides, side B 512-1472 random, side A 125K-375K bursty (1M-3M / 8 CXs), INCREASING payload, 2 TCP connections.
PASS: http 2/2, ftp 2/2, tcp-BE 4/4, tcp-VO 4/4, udp-BE 4/4, udp-VO 4/4, multicast sender. FAIL: both multicast receivers
at 70 % of 2 Mbps under that load. Exit 1; everything deleted.

### Load modes, multi-conn, multi-endpoint (10.28.3.23, 1.1.sta0000 + 1.2.sta10, 30 s)

Same split as webGUI `wifi_capacity.py` (`_redistribute_iteration_load`): client rate / (CXs × TCP connections).

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite tcp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --multicon 4 --cx_cnt 3 --download 12M --upload 3M --load_mode per_client
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --cx_cnt 3 --tos BE,VI --download 6M --upload 0 --load_mode per_client
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --cx_cnt 2 --download 8M --upload 0 --load_mode intended
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite tcp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --download 1M --upload 0 --load_mode per_cx
```
2026-11-09 — all PASS, exit 0, everything deleted. Endpoint rates and connections read back from the CSV:

| Run | Per endpoint | Per client got / set |
|---|---|---|
| tcp, multicon 4, cx_cnt 3, per_client 12M / 3M | B 1M, A 250K, 4 connections, 3 CXs | dl 11.87-12.08 / 12, ul 3.05 / 3 Mbps |
| udp, cx_cnt 3 × ToS BE,VI, per_client 6M | B 1M on 6 CXs, ToS BE/VI | dl 6.07-6.11 / 6 Mbps |
| udp, cx_cnt 2, intended 8M | B 2M on 4 CXs | dl 4.05-4.06 / 4 (all 8.11 / 8) Mbps |
| tcp, default multicon 10, per_cx 1M | B 1M, 10 connections | dl 9.58-9.94 / 10 Mbps |

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 20s --multicon 2 --cx_cnt 2 --download 4M --upload 1M
```
2026-11-09 — after the rename: 6/6 PASS (tcp 2.00/2 dl, 0.50/0.5 ul per CX = 4M / 1M per client); results in
`toolbox_results/2026-11-09_11-41-22_suite_http-tcp/`.

### Multi-conn + multi-endpoint output (10.28.3.23, multicast as part of L3)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp,udp,mcast --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --tos BE,VI --cx_cnt 2 --multicon 4 --download 8M --upload 2M
```
2026-11-09 — 21/21 PASS, exit 0, everything deleted. Per-client lines (log + `_summary.csv`, level `client`):

| Client | Test | Endpoints | Connections | dl got / set | ul got / set |
|---|---|---|---|---|---|
| 1.1.sta0000 | tcp | 4 (BE,VI × 2) | 16 | 7.97 / 8 Mbps | 2.02 / 2 Mbps |
| 1.1.sta0000 | udp | 4 | 4 | 8.04 / 8 Mbps | 1.99 / 2 Mbps |
| 1.2.sta10 | tcp | 4 | 16 | 7.93 / 8 Mbps | 2.02 / 2 Mbps |
| 1.2.sta10 | udp | 4 | 4 | 8.06 / 8 Mbps | 2.00 / 2 Mbps |

Multicast: sender `1_eth3_mcast-tx_l3` 1.01 / 1, receivers 0.91 and 0.96 / 1 Mbps; http 31 and 27 URLs, 0 errors.

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto mcast
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 list --kind l3
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 delete 1_eth3_mcast-tx_l3 1_sta0000_mcast_l3
```
2026-11-09 — created `1_eth3_mcast-tx_l3` and `1_sta0000_mcast_l3`, listed both, deleted both (nothing left).

### After the cleanup (small helpers folded into their callers), 10.28.3.23

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,ftp,tcp,udp,mcast --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 20s --tos BE,VI --cx_cnt 2 --multicon 2 --download 4M --upload 1M
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto http
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto udp --download 2M --upload 0
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 test 1_sta0000_http_l4 1_sta0000_udp_l3 --duration 20s
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 delete 1_sta0000_http_l4 1_sta0000_udp_l3
```
2026-11-09 — suite: all PASS (per client tcp 4 endpoints / 8 connections 3.89-3.98 of 4 Mbps, udp 3.92-4.04 of 4,
http 19, ftp 9-10 URLs, multicast 0.91-0.98 of 1). create + test + delete twice: http 18 and 19 URLs, udp 2.00 and 2.05
of 2 Mbps, nothing left. `monitor` with no names picked up exactly the toolbox's endpoints.
Fixed on the way: L4 counters now refresh every 1 s (report timer, default 5 s), and a counter reset after a
(re)start is detected, so a restarted endpoint is counted from zero.

### Realtime rates ('(last)' fields) for PASS/FAIL, 10.28.3.23

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp,udp,mcast --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 30s --cx_cnt 2 --multicon 2 --download 6M --upload 2M
```
2026-11-09 — 13/13 PASS. Per client: tcp 2 endpoints / 4 connections dl 5.94-5.98 of 6, ul 1.97-2.04 of 2 Mbps; udp
dl 5.93-6.00 of 6, ul 1.99-2.00 of 2; multicast 0.94 / 0.96 of 1; http 29 URLs (dl 0.01 Mbps, small page).
Cross-check from the CSV, 1_sta0000_tcp-c1: mean of `a.rx rate (last)` 2.97 Mbps vs rx bytes / elapsed 3.03 Mbps.

### Parallel vs series execution (10.28.3.23, 1.1.sta0000 + 1.2.sta10)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp,udp,mcast --execution series --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 15s --cx_cnt 2 --multicon 2 --download 4M --upload 1M
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,tcp,udp,mcast --execution parallel --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 15s --cx_cnt 2 --multicon 2 --download 4M --upload 1M
```
2026-11-09 — series: 4 rounds in order (http → tcp → udp → mcast), 1 min 46 s, exit 0, all PASS: http 13 / 14 URLs,
tcp 3.92-3.98 of 4 Mbps (4 connections), udp 3.99-4.00 of 4, multicast 0.98 of 1; files x_<test>.csv,
x_<test>_summary.csv and x_summary.csv (27 rows). Parallel: all PASS, one x.csv + x_summary.csv. Nothing left.
Found on the way: a just-started endpoint's /endp stats stay old (run False, zeros) for ~15 s; every start now sends
`show_endpoints` for its endpoints, so stats are live from the first second (this also ends the false "idle" L4 restarts).

### toolbox_roaming_standalone.py (10.28.3.23)

2026-11-09 — offline: roam detection (A → disconnected → B: roam 2 s, traffic gap 3 s; B → A: 1 s, 0 s) and the
attenuator ramp (0/30 → 10/20 → 20/10 → 30/0 with --step_db 10) checked. Live with a stand-in mover (no RF change, 20 s
"sweep"): `--tests http,udp` parallel (1 sweep) and series (2 sweeps) on 1.1.sta0000 + 1.2.sta10: traffic ran during
the sweep, track every second (AP 2E:B7:7C:E1:BC:4B, -44 / -37 dBm, 2.0 Mbps udp), 0 roams, all PASS, all files
written, nothing left. Real attenuator and robot runs: see below.

### Real attenuator moves (10.28.3.23, user's go-ahead 2026-11-09)

Attenuator map found by raising each to 50 dB (signal of one station per radio): 1.1.3253 → 1.2 wiphy0/1,
1.1.3257 → 1.2 wiphy2/3, 1.1.3264 → 1.2 wiphy4/5, 1.1.3266 → 1.1 wiphy0-3,5-7, 1.1.3269 → 1.1 wiphy8-11.
One AP only (2E:B7:7C:E1:BC:4B ch 40 / 2E:B7:7C:E1:BC:4A ch 6), so no AP-to-AP roam is possible on this testbed.

```bash
python3 toolbox_roaming_standalone.py --mgr 10.28.3.23 attenuators --ap_atten "AP1=1.1.3253;AP2=1.1.3257" --roam_path AP1,AP2 --min_db 0 --max_db 50 --step_db 10 --step_time 2 --dwell 10 --min_roams 0 --tests http,udp --device_list 1.2.sta0110,1.2.sta0011 --upstream 1.1.eth3 --download 5M --upload 0 --settle 10s
```
2026-11-09 — sweep under traffic: sta0011 -77 → -31 dBm as AP2 went 40 → 0 dB (track every second), udp 4.8-5.3 Mbps
all along, 0 roams (single AP), all PASS, attenuators restored, nothing left.

### Hops, min/max, step up/down, cycles (10.28.3.23)

```bash
python3 toolbox_roaming_standalone.py --mgr 10.28.3.23 attenuators --hop "hop1=1.1.3253:0-1,1.1.3257:0-1" --hop "hop2=1.1.3253:2-3,1.1.3257:2-3" --hop "hop3=1.1.3264" --cycles 2 --max_db 60 --step_db 30 --step_time 1 --dwell 2 --min_roams 0 --tests udp --device_list 1.2.sta0110,1.2.sta0054 --upstream 1.1.eth3 --download 2M --upload 0 --settle 5s
```
2026-11-09 — path hop1 > hop2 > hop3 > hop1 twice (6 legs); each leg the left hop 0 → 30 → 60 dB while the next
60 → 30 → 0 dB. sta0054 (behind 3264) -29/-31 dBm whenever hop3 = 0 dB, -83/-92 otherwise; sta0110 (3253) -31/-32 dBm
at hop1 / hop2 = 0 dB, -78/-85 at hop3. udp PASS, 0 roams (single AP), all attenuators back at 7.0 dB, nothing left.
Same with `--max_db 60 --step_db 20` and the 3 clients sta0110/sta0011/sta0054: all PASS. Offline: `--step_up_db 30
--step_down_db 10` → 0/60, 30/50, 60/40, 60/30, 60/20, 60/10, 60/0; shared module and unknown module refused.

### Robot (10.28.3.238, Reeman; clients on 10.28.3.23)

```bash
python3 toolbox_roaming_standalone.py --mgr 10.28.3.23 robot --robot_ip 10.28.3.238 --waypoints 1,2 --cycles 1 --dwell 5 --max_wait_time 90 --tests udp --device_list 1.1.sta0000,1.2.sta0110 --upstream 1.1.eth3 --download 2M --upload 0 --settle 5s
python3 toolbox_roaming_standalone.py --mgr 10.28.3.23 robot --robot_ip 10.28.3.238 --waypoints "10.11:-3.09,7.03:-2.43:90" --dwell 3 --max_wait_time 90 --tests udp --device_list 1.1.sta0000 --upstream 1.1.eth3 --download 2M --upload 0 --settle 3s
```
2026-11-09 — robot at DockingStation (battery 46 %, charging). Names: dock > 1 (10.15,-3.09) > 2 (7.08,-2.43) > 1
(10.12,-3.10) > back to DockingStation; coordinates: same spots reached within ~5 cm (after requiring nav_status res 3).
Track has the live pose every second; udp 2.00 of 2 Mbps, all PASS, exit 0, nothing left; robot back on the dock and
charging again (charge flag 8 for ~10 s after docking, then 2). The clients were LANforge virtual stations, not on the
robot, so signal did not change (control-path check only).

### Roaming from the toolbox (`lf_l3_l4_toolbox.py roam`), 10.28.3.23 + robot 10.28.3.238

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators --hop "hop1=1.1.3253" --hop "hop2=1.1.3257" --max_db 40 --step_db 20 --step_time 1 --dwell 2 --min_roams 0 --tests udp --device_list 1.2.sta0110,1.2.sta0011 --upstream 1.1.eth3 --download 2M --upload 0 --settle 3s
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot --robot_ip 10.28.3.238 --waypoints 1,2 --dwell 3 --max_wait_time 90 --tests udp --device_list 1.1.sta0000 --upstream 1.1.eth3 --download 2M --upload 0 --settle 3s
```
2026-11-09 — both exit 0, all PASS: hop1 > hop2 > hop1 (attenuators back to 7.0 dB); robot dock > 1 > 2 > 1 > dock
(charging again). `roam robot|attenuators --help` lists exactly the standalone script's options (92 / 97).

### Robot cycles (`--waypoints` + `--cycles`), 10.28.3.238

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot --robot_ip 10.28.3.238 --waypoints 1,2 --cycles 2 --dwell 3 --max_wait_time 90 --tests udp --device_list 1.1.sta0000,1.2.sta0110 --upstream 1.1.eth3 --download 2M --upload 0 --settle 3s
```
2026-11-09 — path 1 > 2 > 1 > 2 > 1, every point reached (within ~0.1 m), udp PASS on both clients, exit 0, robot
back on the dock and charging. Fixed on the way: a waypoint list that already ends on its first point (1,2,1) was
closed a second time (1 > 1 leg); now kept as is. Paths: `1,2` x3 = 1>2>1>2>1>2>1; `1,2,3` x2 = 1>2>3>1>2>3>1;
`1,2,3,2,1` x2 = 1>2>3>2>1>2>3>2>1.

### Toolbox folder (`py-scripts/toolbox/`), 2026-11-10

```bash
cd lanforge-scripts/py-scripts/toolbox
tools/toolbox_check.py --mgr 10.28.3.23 --robot_ip 10.28.3.238
LANFORGE_SCRIPTS=/path/to/lanforge-scripts tools/toolbox_check.py --mgr 10.28.3.23     # folder copied outside the repo
LANFORGE_SCRIPTS=/path/to/lanforge-scripts ./lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,udp --device_list 1.1.sta0000 --upstream 1.1.eth3 --duration 10s --download 2M --upload 0
```
2026-11-10 — in place: 9/9 checks (3 imports, 23 `--help`, logic, 126 clients / 125 connected, 0 endpoints, 5
attenuators, robot pose + battery 42 %). Copied outside lanforge-scripts: without LANFORGE_SCRIPTS the scripts stop
with the hint; with it 8/8 checks and the suite ran (http 9 URLs, udp 2.00 of 2 Mbps, PASS), results written inside the
copied folder.

### Threads: no worker per client — offline only, 2026-11-10 (replaced 2026-11-12 by `--workers`, see below)

Worker pools removed (`parallel` -> `each`, one after another); station IPs waited for once for all radios; groups
configured one after another, then waited for; a reset = timed steps (0 s reset_port / admin down / WE-CAN stop,
1 s WiFi off, 2 s admin up / WiFi on, 3 s WE-CAN start) in the reset thread; probes = `probe_ports` (all) every 10 s
+ one `GET /probe/<list>`, per-client GET fallback. Stand-in run: 0 extra threads during a reset, steps at
0.0 / 1.0 / 2.0 / 3.0 s; 8/8 checks. The `GET /probe/<list>` form is still to be confirmed on a LANforge (the
fallback is the form verified before).

### Generic tab: ping / any command — offline 2026-11-10, live 2026-11-12 (see below)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite ping --device_list 1.1.sta0000,1.2.sta10 --upstream 1.1.eth3 --duration 1m
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,udp,ping,port_reset --device_list 1.1.sta0000 \
    --upstream 1.1.eth3 --ping_dest 8.8.8.8 --ping_interval 0.5 --duration 5m      # ping during traffic + resets
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ping --device_list real --upstream 1.1.eth2 --duration 2m
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite generic --device_list 1.1.sta0000 --upstream 1.1.eth3 \
    --gen_cmd "iperf3 -c {dest} -t 0 -B {ip}" --duration 1m
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto ping
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 test 1_sta0000_ping_gen --duration 20s
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 delete 1_sta0000_ping_gen
```
2026-11-10 — offline only: `toolbox_check.py` 8/8 (ping commands for virtual / Android / Windows / macOS match
gen_cxprofile, `--gen_cmd` placeholders, ping verdict 57 of 60 = 95 %, rtt 3.0 ms).

### Port reset — offline 2026-11-10, live 2026-11-12 (see below)

```bash
# during the traffic: resets every 20 s (up to 10) while http + udp run 5 min
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,udp,port_reset --device_list 1.1.sta0000,1.2.sta10 \
    --upstream 1.1.eth3 --duration 5m --reset_count 10 --reset_interval 20
# one after another: udp first, then 5 resets alone
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp,port_reset --device_list 1.1.sta0000 --upstream 1.1.eth3 \
    --duration 1m --execution series --reset_count 5 --reset_interval 10
# real clients, only the phones reset (webGUI names --iterations / --time_int work too)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,port_reset --device_list real --upstream 1.1.eth2 \
    --duration 3m --iterations 5 --time_int 20 --reset_clients android
# only one group resets
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp --group_name g1,g2 --profile_name AP1 \
    --group_tests g1=udp,port_reset --upstream 1.1.eth3 --duration 2m --yes
```
2026-11-10 — offline only: `toolbox_check.py` 7/7 (port reset on a fake LANforge: virtual back in ~1 s, a laptop
never back = FAIL, one never dropping = "no drop seen"); `run_rounds` with stand-ins: parallel = resets during the
3 s of traffic, stopped at the end (2 of 5); series = udp round, then all 5 resets alone; roam refuses port_reset.

### Groups and profiles — not yet run on a LANforge (labs unreachable 2026-11-10)

```bash
# profiles = DUT radios / SSIDs, groups = sets of clients; saved in toolbox_profiles.csv / toolbox_groups.csv
python3 lf_create_station.py --mgr 10.28.3.23 profiles --save \
    --profile "dut5g ssid=Test_Wifi security=wpa2 passwd=<passwd> bssid=2E:B7:7C:E1:BC:4B" \
    --profile "dut2g ssid=Test_Wifi security=wpa2 passwd=<passwd> bssid=2E:B7:7C:E1:BC:4A"
python3 lf_create_station.py --mgr 10.28.3.23 groups --save --group "g5=1.1.sta0000,+2@1.2" --group "g2=1.2.sta10"
python3 lf_create_station.py --mgr 10.28.3.23 groups                        # members + clients they match now
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 groups --create               # numbered clients -> name -> numbers -> --group
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 groups --pick g1=1-2 --pick phones=android --save
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 dut                            # asks DUT name, SSID, encryption, password, BSSID
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 dut --dut_name AP1 --ssid Test_Wifi --passwd <passwd> --security wpa2 \
    --bssid 2E:B7:7C:E1:BC:4B [--lanforge]                                 # profile AP1 (+ LANforge DUT AP1)
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 dut --dut_name AP1 --ssid Test_Wifi --passwd <passwd> --security wpa2 \
    --bssid 2E:B7:7C:E1:BC:4A --ssid_idx 1                                 # profile AP1-1 (2.4 GHz radio)
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp --group_name g1,phones --profile_name AP1,AP1-1 --yes \
    --use_bssid g1 --upstream 1.1.eth3 --duration 30s                       # only g1 locked to the DUT's BSSID
python3 lf_create_station.py --mgr 10.28.3.23 connect --group_name g5,g2 --profile_name dut5g,dut2g --yes  # any AP
python3 lf_create_station.py --mgr 10.28.3.23 connect --group_name g5,g2 --profile_name dut5g,dut2g --yes \
    --use_bssid                                                            # each group locked to its profile's BSSID

# each group on its DUT radio, its own tests, at the same time / one test after another
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite --group_name g5,g2 --profile_name dut5g,dut2g --yes \
    --group_tests g5=http,udp --group_tests g2=tcp --upstream 1.1.eth3 --duration 30s
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite udp --group_name g5,g2 --profile_name dut5g,dut2g --yes \
    --group_tests g2=tcp,mcast --execution series --upstream 1.1.eth3 --duration 30s     # g5 runs the common udp
# DeviceConfig's files as they are (real clients on 192.168.245.117)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,udp --file_name gr204 \
    --profile_file ../profile.csv --group_name g3,g4 --profile_name n1,n1 --upstream 1.1.eth2
# roaming with groups
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators --hop AP1=1.1.3253 --hop AP2=1.1.3257 \
    --group_name g5 --profile_name dut5g --group_tests g5=udp --upstream 1.1.eth3 --yes
```
2026-11-10 — offline only: `toolbox_check.py` 6/6 (inline + file groups / profiles, DeviceConfig profile.csv,
per-group test targets, numbered picks, DUT profiles, all 30 `--help`s; interactive `groups --create` and `dut`
prompts run with scripted answers on stand-in clients); every line above parses. Not yet run against a LANforge.

### All 12 suites in parallel on real + virtual clients (192.168.245.117, 2026-11-12)

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video,tcp,udp,tcp6,udp6,mcast,ping,generic,port_reset \
  --num 32 --ssid Testing_wpa2 --security wpa2 --passwd lanforge --yes --connect \
  --device_list 1.1.open0,1.1.open1,1.86.wlan0,1.91.wlan0,1.96.wlan0,1.124.wlan0,1.235.wlan0,1.154.en0,1.159.en0 \
  --upstream 1.1.eth2 --duration 2m --execution parallel --gen_cmd "ping {dest}" --post_cleanup_cx
```
2026-11-12 17:12 — 41 clients (32 new stations = all free slots of both radios, 18 + 14; 2 virtual + 7 real
existing: Linux, Windows, macOS), 388 s in total (21 min before the request workers). http 40/41, browser 39, ftp 38,
video 38, generic 37, port_reset 41/41 (3 of 5 resets fit in 2 min; outage median: virtual 29 s, Linux 17 s, Windows
16 s), ping 5/41 and L3 3/41 or less: real losses during the resets (~25-30 pings per reset). 94 disconnects,
6 band steering (4 clients moved to ch 7 BSSID …:1B). Files: combined CSV, `_summary.csv` (endpoint, client, test,
client-total, ssid, channel rows), `_ping.csv`, `_port_reset.csv`, log; 7 samples (~19 s apart under this load).
The 32 stations were deleted afterwards with `lf_create_station.py delete --device_list 1.1.sta0000,...,1.1.sta0031`
(cleanup is opt-in). Bugs found and fixed in these runs: TCP verdict used the observed `cx active` (641 % PASS),
ping used the Generic tab's `rx pkts` (stays 0), `Not-Associated` was taken as a BSSID (false roams), macOS late
drops gave negative outages, `--connect` sent a MAC pattern to existing ports (refused, -22).

```bash
# --connect on existing virtual / Linux / macOS clients (MAC kept)
python3 lf_create_station.py --mgr 192.168.245.117 connect --device_list 1.1.open0,1.86.wlan0,1.154.en0 \
  --ssid Testing_wpa2 --security wpa2 --passwd lanforge
```
2026-11-12 — 0 errors (12 "Cannot change MAC address" errors before the fix); all three back with an IP (macOS ~20 s).

```bash
# robot: saved point names, always ends on the charging dock (--dock, default DockingStation)
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot --robot_ip 10.28.3.238 --waypoints 1,2,3 --dwell 5 \
  --max_wait_time 90 --tests udp,ping --device_list 1.2.wlan0 --upstream 1.1.eth2 --download 2M --upload 0 \
  --settle 5s --post_cleanup_cx
```
2026-11-12 — parses; robot read-only: saved points DockingStation, 1..15, battery 33 %, docked. Dock-at-end
behaviour checked against a fake robot API (start at 5 -> dock + charging; dock not reached -> warning; unknown
dock refused). NOT yet driven on the robot. 10.28.3.23 now has only 1.2.wlan0 (deco-test) and upstream 1.1.eth2.

### Background scan (192.168.245.117, 2026-11-13)

```bash
# default (learn:30:-65:300) on a new station, and one with it off
python3 lf_create_station.py --mgr 192.168.245.117 create --num 1 --radio 1.1 --ssid Testing_wpa2 --security wpa2 \
  --passwd lanforge --prefix bgs --start 900 --yes
python3 lf_create_station.py --mgr 192.168.245.117 create --num 1 --radio 1.1.wiphy0 --ssid Testing_wpa2 \
  --security wpa2 --passwd lanforge --prefix bgs --start 901 --bgscan off --yes
```
2026-11-13, wiphy0 (mt7915e), same station reset with each value, 50-70 s each:

| bgscan | connects | self-drops | end state |
|---|---|---|---|
| none | 1 | 0 | connected, IP |
| `simple:30:-65:300` | 5 | 6 | not associated (connect, drop ~50 ms later, loop; the radio's other station dropped with it) |
| `learn:30:-65:300` | 1 | 0 | connected, IP |
| `learn:10:-10:300` (threshold above the signal) | 1 | 0 | connected, scans every ~11 s |

Hence the default is `learn`. Log line: `Background scan learn:30:-65:300 on N port(s)`. Test stations deleted.

### Generic suites + report script, live (192.168.245.117, 2026-11-17)

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite qos,mcast,tcp,udp,http,ping \
  --device_list 1.1.open0,1.1.open1,1.86.wlan0,1.96.wlan0,1.154.en0,1.11.wlan0 --upstream 1.1.eth2 \
  --upload 1M --download 2M --duration 1m --l3 "tcp tos=VO multiconn=4 multiendp=2 payload_pattern=increasing" \
  --l4 "http timeout=5000" --post_cleanup_cx
```
2026-11-17 13:32 — 6 clients (2 virtual, Android, Linux, Windows, macOS), 62 endpoints; summary written by
lf_l3_l4_report.py. tcp-VO c1/c2 x 4 connections: 10/12 PASS at 85-102 % (the 2 FAIL = 1.96); multicast VO 6/6 + sender;
ping 5/6; qos VO 5/6, VI 5/6, BE 4/6, BK 2/6 (upload of BE / BK lowest under load, as WMM priorities should do);
udp (no ToS) upload 11-16 % on open0 / open1 / macOS. 1.96 (Windows) ran nothing: its L4 / Generic endpoints stayed
WAITING, side A sent 0 packets (client-side LANforge agent). CSV: payload pattern INCREASING on both tcp sides. The run
before (13:28) showed the Android multi-conn verdict bug (25 %: Android runs 1 connection at the total rate); fixed via
_run.json per-side totals -> 101 % / 98 %.

### Scale on every client + port reset on real clients (192.168.245.117, 2026-11-18)

```bash
# all 13 suites on every connected client: 31 new stations (radios full) + open0-4 + 8 real, 10 min, light rates
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,browser,video,tcp,udp,tcp6,udp6,qos,mcast,ping,port_reset \
  --device_list all --upstream 1.1.eth2 --upload 100K --download 250K --max_speed 1000000 --duration 10m \
  --reset_clients virtual --reset_count 3 --reset_interval 60 --post_cleanup_cx --yes
# re-score / split an existing run without rerunning it
python3 lf_l3_l4_report.py toolbox_results/<run>/<tests>_parallel.csv --detailed_csv
# real clients: connect them first, then reset (Android over ADB, WE-CAN server = --upstream IP)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset --device_list real --connect --ssid Testing_wpa2 \
  --security wpa2 --passwd lanforge --upstream 1.1.eth2 --reset_count 3 --reset_interval 30 --yes
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset --device_list android --connect --ssid Testing_wpa2 \
  --security wpa2 --passwd lanforge --upstream 1.1.eth2 --reset_count 3 --reset_interval 30 --yes
```
2026-11-18 — scale (11:04): 44 clients, endpoints up in 119 s, 762 s in all (10 min traffic). Re-scored with the
whole-run verdicts (clients passing): http 42/44, ftp 30/44, tcp 26/44, ping 14/44, udp 10/44, qos 6/44, mcast 2/45,
port_reset 23/36; browser 2/2 and video 0/1 once limited to Android. Found and fixed on the way: `1.1.open0..open4`
is not `--device_list` syntax (no ranges; list them or use `all`); `all` missed Android resources without ADB; ping
scored 0 % after a port reset / 96 % for a ping stopped after 1 min; generic with `--gen_cmd "ping {dest}"` repeated
ping; non-Android video passed on the playlist URL count.
Real-client reset (17:57): 1.86, 1.91, 1.96, 1.121, 1.124, 1.154, 1.159 3/3 (reconnect 17-32 s; 1.154 never dropped);
1.235 Windows had left the SSID. Android (18:08): 1.11 vivo23 3/3 — down ~6 s after the reset, back ~21 s; it had
stayed phantom while the app reported to `--mgr` 192.168.245.117. 1.10 GalaxyTabA9 registered once with
`--server_ip`/upstream 172.16.0.1, then not back within 120 s; 1.30 (no ADB) skipped.

### HTTP + FTP + ping at max clients, real devices configured (192.168.245.117, 2026-11-24)

```bash
# 31 new stations (both radios full) + every existing client; --connect configures real devices (Android over ADB)
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http,ftp,ping \
  --num 31 --device_list all --connect --ssid Testing_wpa2 --security wpa2 --passwd lanforge \
  --upstream 1.1.eth2 --file_size 1MB --duration 10m --post_cleanup_cx --yes
```
2026-11-24 11:05 — exit 1 (some endpoints FAIL), 48 clients (31 new + 17 existing), ~13.5 min in all. Clients
passing: http 46/48, ftp 45/48, ping 46/48. Failures: Windows 1.96 / 1.124 ran nothing (agent WAITING quirk) and
1.1.open2 ftp 56 URLs + 13 errors = 76.8 % (< 80 %). Channel 36: 46 clients ~3.1 Mbps each; real laptops/phones
6-8 Mbps; 1.11 band-steered ch 36 -> 7; 0 disconnects. Android: of 3 Interop phones only vivo23 (1.11) got back
with an IP within 120 s (Pixel4a_1, GalaxyTabA9 skipped "WE-CAN app offline"); 1.30 (no ADB) used as connected;
1.95 skipped (no WiFi port). Seen: ~10 rejected set_endp_flag / set_endp_report_timer posts while the 48 ping
endpoints were created in parallel ("item is not numberic: 1"; endpoints still ran); 62 samples skipped (~280 kept)
when /layer4 briefly listed only part of the L4 endpoints (two ~6 s bursts) and 11_wlan0_ping_gen kept dropping out
of /generic near the end; 1.11 ping counted only 160 sent in 10 min. 31 stations left on .117.

### Attenuation steps: all 12 suites at each dB level on every client (10.28.3.23, 2026-11-23)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http,ftp,browser,video,tcp,udp,tcp6,udp6,qos,mcast,ping,port_reset \
  --num 124 --ssid Asus_2G --security wpa2 --passwd <passphrase> --device_list 1.2.sta0000 --upstream 1.1.eth3 \
  --upload 32K --download 80K --max_speed 300000 --file_size 1MB --duration 5m \
  --atten_steps 20,55 --atten all --atten_settle 30 \
  --reset_clients virtual --reset_count 3 --reset_interval 60 --post_cleanup_cx --yes
```
What the command does, option by option:
- Clients = `--num` new stations + `--device_list` existing ones: 124 new (radio plan from the Resource Manager,
  every free slot) + 1.2.sta0000 = 125 clients, all on `--ssid`. The run log says "Clients ready: 125 (124 new
  stations, 1 existing)". The new stations are made once and used for every level.
- `--atten_steps 20,55` = the levels (steps / hops in dB): every module of every `--atten` attenuator is set to 20 dB,
  the clients settle `--atten_settle` 30 s, all suites run for `--duration`; then the same at 55 dB. `--atten all`
  (default) = every attenuator on the LANforge (here 1.1.3253, 1.1.3257, 1.1.3264, 1.1.3266, 1.1.3269); list
  them to use only some, e.g. `--atten 1.1.3253,1.1.3257`. At the end they go back to their starting levels.
- Files per level: `<tests>_parallel_atten<dB>dB.csv`, `_summary.csv`, `_port_reset.csv`, `_run.json`; one `.log` for
  the whole run.
- Not the same as `roam attenuators --hop ...`: hops there are named groups of attenuators (one per AP) that are
  faded against each other to make clients roam; `--atten_steps` sets ALL the listed attenuators to the same level.

2026-11-23 11:54 — 125 clients, 2 levels x 5 min, ~25 min in total, exit 1 (FAILs), attenuators restored. browser /
video left out (no Android on .23). Clients passing at 20 dB: http 100/125, ftp 66, port_reset 61, tcp6 24, mcast
14/126, udp 10, tcp 5, ping / qos / udp6 0 (not yet investigated); at 55 dB: http 7, ftp 10, port_reset 16, mcast 6,
the rest 0; 11 disconnects.

### Step by step with L4 + L3 names (10.28.3.23)

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto http
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 create --device_list 1.1.sta0000 --upstream 1.1.eth3 --proto udp --download 3M --upload 0
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 list
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 test 1_sta0000_http_l4 1_sta0000_udp_l3 --duration 15s
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 delete 1_sta0000_http_l4 1_sta0000_udp_l3
```
2026-11-09 — all worked: create made 1_sta0000_http_l4 and 1_sta0000_udp_l3, list showed both, test ran both,
delete left nothing.

### Clients (lf_create_station.py)

```bash
python3 lf_create_station.py --mgr 192.168.245.117 list                              # every client, virtual + real
python3 lf_create_station.py --mgr 192.168.245.117 list --device_list Testing_wpa2   # clients on one SSID
python3 lf_create_station.py --mgr 192.168.245.117 radios                            # radios with max / used / free slots
```
2026-11-07 — all three worked (read-only).

## Options reference

Generated from the argument parsers (`gen_cli_ref.py`).

### `lf_l3_l4_toolbox.py` — global options

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--mgr` | localhost | str |  | LANforge manager IP/hostname (GUI JSON API) |
| `--mgr_port` | 8080 | int |  | LANforge JSON API port |
| `--log_level` | info | str |  | debug \| info \| warning \| error |
| `--debug` | off | flag |  | shorthand for `--log_level debug`; show verbose diagnostic data |
| `--workers` | auto | str |  | LANforge requests sent at the same time (create / configure / start / delete). auto (default) = decided before every parallel step: 4 per free hardware thread of this machine, 2-24; a number = at most that many, still capped by what is free |

#### `stations` — new virtual stations (radio plan + confirm)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--num` | 0 | number or max | yes | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--pre_cleanup`, `--precleanup` | off | flag |  | remove existing virtual stations and their traffic on the selected radios before creating |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str | yes | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |

#### `groups` — list groups and the clients they match now; --create picks clients by number (or --pick NAME=1,3-5); --group + --save stores, --delete removes

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--create` | off | flag |  | show every client on the system numbered, ask a group name (next free gN suggested) and the numbers; prints the inline --group options, saves on --save or 'y' |
| `--pick` |  | str |  | same without questions (repeat), e.g. g1=1,3-5 g2=android,+4@1.2 |
| `--save` | off | flag |  | write the groups / inline --group / --profile to the files |
| `--delete` |  | str |  | comma list of groups to remove from the file |

#### `profiles` — list profiles (SSID / BSSID / security); --profile + --save stores, --delete removes

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--save` | off | flag |  | write the inline --group / --profile into the files |
| `--delete` |  | str |  | comma list of profiles to remove from the file |

#### `dut` — add a DUT network as a profile: --dut_name --ssid --passwd --security [--bssid] (asks for what is missing); --lanforge also creates it in LANforge; --list

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--dut_name` |  | str |  | DUT name, e.g. AP1 |
| `--ssid` |  | str |  | the DUT's SSID |
| `--passwd` |  | str |  | its password (not needed for open / owe) |
| `--security`, `--encryption` |  | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | its encryption |
| `--bssid` |  | str |  | the radio's BSSID (optional: clients then join only that radio) |
| `--ssid_idx` | 0 | int |  | SSID slot of the DUT, 0-7 (one per band / SSID); profile name <DUT> for 0, <DUT>-<slot> otherwise |
| `--as_profile` |  | str |  | profile name instead of <DUT>[-<slot>] |
| `--lanforge` | off | flag |  | also add / update the DUT in LANforge's DUT database (add_dut + add_dut_ssid) |
| `--list` | off | flag |  | list the DUT profiles |

#### `create` — create endpoints of --proto on clients (virtual or real)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` |  | str | yes | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--url` |  | str |  | raw L4 url, e.g. 'dl http://host/ /dev/null' |
| `--upstream` |  | str |  | server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1 |
| `--proto` | http | str |  | create/run: http\|https\|ftp\|sftp\|scp\|tftp\|smtp ... or an L3 / multicast test: tcp\|udp\|tcp6\|udp6\|qos\|mcast |
| `--dir` | dl | dl, ul |  | dl = download to client, ul = upload |
| `--path` |  | str |  | every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt) |
| `--dest` |  | str |  | local file (default /dev/null) |
| `--ftp_user` | lanforge | str |  | FTP/SSH user on the LANforge serving the file |
| `--ftp_passwd` | lanforge | str |  | FTP/SSH password |
| `--file_size` |  | str |  | ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or create a 2MB one if it is missing) |
| `--url_rate` | 600 | int |  | URLs per 10 minutes |
| `--max_speed` | 0 | int |  | bps, 0 = unlimited |
| `--browser_url` | www.google.com | str |  | browser: site the app opens |
| `--video_url` | https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 | str |  | video: stream the app plays |
| `--media_source` | hls | dash, smooth_streaming, hls, progressive, rtsp |  | video |
| `--media_quality` | 1080p | 4k, 8k, 1080p, 720p, 360p |  | video |
| `--l4` |  | str |  | settings of one L4 suite only (repeat per suite; wins over the common options): keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent, dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ssl_cert_fname, quiesce_after, quiesce_after_sec, block_size, smtp_from, e.g. --l4 "ftp path=/big.bin url_rate=60" --l4 "http dir=ul" --l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000" --l4 "https url='dl https://example.com/ /dev/null'". Suites: http, ftp, browser, video or any curl proto |
| `--upload` | 1M | str |  | side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none |
| `--download` | 1M | str |  | side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none |
| `--load_mode` | per_client | per_client, intended, per_cx |  | per_client = --upload/--download are each client's total per test, split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all clients; per_cx = every CX connection runs at the full rate |
| `--upload_pdu` | -1 | str |  | side A payload bytes, -1 = MTU; MIN-MAX = random size |
| `--download_pdu` | -1 | str |  | side B payload bytes (multicast sender too) |
| `--multicon`, `--multiconn` |  | int |  | every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi Capacity; UDP runs 1) |
| `--cx_cnt`, `--multiendp` |  | int |  | every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1) |
| `--tos` |  | str |  | CX suites (tcp, udp, tcp6, udp6, qos): BE \| BK \| VI \| VO \| Voice \| Video \| number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK |
| `--multicast_tos` |  | str |  | mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a list; default VO) |
| `--l3` |  | str |  | settings of one L3 suite only (repeat per suite; wins over the common options above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl, send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" --l3 "mcast tos=VO ttl=8" --l3 "qos proto=tcp" --l3 "tcp payload_pattern=increasing". Suites: tcp, udp, tcp6, udp6, qos, mcast |
| `--ip_port` |  | int |  | side A port, -1 = any (default; 0 for tcp with --multicon > 1) |
| `--mcast_group` | 224.9.9.9 | str |  | multicast group |
| `--mcast_port` | 9999 | int |  | multicast destination port |
| `--mcast_rate` | 1M | str |  | multicast sender rate |
| `--ping_dest` |  | str |  | ping target (default: the --upstream port's IP) |
| `--ping_interval` | 1 | float |  | seconds between pings (Windows: fixed by lfping.py) |
| `--gen_cmd` |  | str |  | generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "iperf3 -c {dest} -t 0 -B {ip}" |

#### `start` — start endpoints (none = all)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `names` (positional) |  | str (list) |  | endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all) |

#### `stop` — stop endpoints (none = all)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `names` (positional) |  | str (list) |  | endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all) |

#### `delete` — delete endpoints (none = all)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `names` (positional) |  | str (list) |  | endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all) |

#### `list` — show endpoint stats

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--kind` | all | all, l4, l3, gen |  | l4 \| l3 (incl. multicast) \| all |
| `--fields` |  | str |  | comma separated (default: a few per layer) |

#### `monitor` — CSV of all endpoint + Port Manager + probe stats (none = all)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `names` (positional) |  | str (list) |  | endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all) |
| `--duration` |  | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |

#### `test` — monitor endpoints, PASS/FAIL per endpoint (--pass_pct)

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `names` (positional) |  | str (list) |  | endpoint names, e.g. 1_sta0000_http_l4 1_sta0000_udp_l3 (none = all) |
| `--no_start` | off | flag |  | assume they are already running |
| `--duration` | 1m | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |
| `--pass_pct` | 80 | float |  | PASS threshold. L4 requires transferred bytes and checks the URL success percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the multicast sender rate. Generic commands can use the percentage of running samples. |

#### `run` — [new stations] + [existing clients] -> --proto -> test -> cleanup

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` |  | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--num` | 0 | number or max |  | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str |  | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--reset_count`, `--iterations` | 5 | int |  | resets per client (default 5) |
| `--reset_interval`, `--time_int` | 10 | float |  | seconds to wait before each reset (default 10) |
| `--reset_timeout` | 60 | float |  | seconds a client has to come back up with an IP after a reset (default 60) |
| `--reset_clients` |  | str |  | reset only these of the port_reset clients (--device_list words: virtual, android, 1.1.sta0000, ...); default all of them |
| `--group_tests` |  | str |  | tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group without it runs the common tests. Parallel = all at once, series = one test at a time on its groups |
| `--url` |  | str |  | raw L4 url, e.g. 'dl http://host/ /dev/null' |
| `--upstream` |  | str |  | server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1 |
| `--proto` | http | str |  | create/run: http\|https\|ftp\|sftp\|scp\|tftp\|smtp ... or an L3 / multicast test: tcp\|udp\|tcp6\|udp6\|qos\|mcast |
| `--dir` | dl | dl, ul |  | dl = download to client, ul = upload |
| `--path` |  | str |  | every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt) |
| `--dest` |  | str |  | local file (default /dev/null) |
| `--ftp_user` | lanforge | str |  | FTP/SSH user on the LANforge serving the file |
| `--ftp_passwd` | lanforge | str |  | FTP/SSH password |
| `--file_size` |  | str |  | ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or create a 2MB one if it is missing) |
| `--url_rate` | 600 | int |  | URLs per 10 minutes |
| `--max_speed` | 0 | int |  | bps, 0 = unlimited |
| `--browser_url` | www.google.com | str |  | browser: site the app opens |
| `--video_url` | https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 | str |  | video: stream the app plays |
| `--media_source` | hls | dash, smooth_streaming, hls, progressive, rtsp |  | video |
| `--media_quality` | 1080p | 4k, 8k, 1080p, 720p, 360p |  | video |
| `--l4` |  | str |  | settings of one L4 suite only (repeat per suite; wins over the common options): keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent, dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ssl_cert_fname, quiesce_after, quiesce_after_sec, block_size, smtp_from, e.g. --l4 "ftp path=/big.bin url_rate=60" --l4 "http dir=ul" --l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000" --l4 "https url='dl https://example.com/ /dev/null'". Suites: http, ftp, browser, video or any curl proto |
| `--upload` | 1M | str |  | side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none |
| `--download` | 1M | str |  | side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none |
| `--load_mode` | per_client | per_client, intended, per_cx |  | per_client = --upload/--download are each client's total per test, split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all clients; per_cx = every CX connection runs at the full rate |
| `--upload_pdu` | -1 | str |  | side A payload bytes, -1 = MTU; MIN-MAX = random size |
| `--download_pdu` | -1 | str |  | side B payload bytes (multicast sender too) |
| `--multicon`, `--multiconn` |  | int |  | every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi Capacity; UDP runs 1) |
| `--cx_cnt`, `--multiendp` |  | int |  | every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1) |
| `--tos` |  | str |  | CX suites (tcp, udp, tcp6, udp6, qos): BE \| BK \| VI \| VO \| Voice \| Video \| number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK |
| `--multicast_tos` |  | str |  | mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a list; default VO) |
| `--l3` |  | str |  | settings of one L3 suite only (repeat per suite; wins over the common options above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl, send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" --l3 "mcast tos=VO ttl=8" --l3 "qos proto=tcp" --l3 "tcp payload_pattern=increasing". Suites: tcp, udp, tcp6, udp6, qos, mcast |
| `--ip_port` |  | int |  | side A port, -1 = any (default; 0 for tcp with --multicon > 1) |
| `--mcast_group` | 224.9.9.9 | str |  | multicast group |
| `--mcast_port` | 9999 | int |  | multicast destination port |
| `--mcast_rate` | 1M | str |  | multicast sender rate |
| `--ping_dest` |  | str |  | ping target (default: the --upstream port's IP) |
| `--ping_interval` | 1 | float |  | seconds between pings (Windows: fixed by lfping.py) |
| `--gen_cmd` |  | str |  | generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "iperf3 -c {dest} -t 0 -B {ip}" |
| `--duration` | 1m | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |
| `--pass_pct` | 80 | float |  | PASS threshold. L4 requires transferred bytes and checks the URL success percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the multicast sender rate. Generic commands can use the percentage of running samples. |
| `--connect` | off | flag |  | also move the --device_list clients onto --ssid first (default: test them as they are) |
| `--pre_cleanup` | off | flag |  | before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic) and every virtual station except the --device_list clients this run uses. Default: no cleanup |
| `--post_cleanup_cx` | off | flag |  | after the run: delete the run's CXs / endpoints |
| `--post_cleanup_all` | off | flag |  | after the run: delete the run's CXs, every virtual client it used and the real clients' WiFi profiles (Android: forget networks + WiFi off; laptops: WiFi port down). Default: no cleanup |
| `--execution` | parallel | parallel, series |  | parallel = all tests at the same time; series = one test after another (given order), each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv |
| `--atten_steps` |  | str |  | dB levels, e.g. 20,50: every module of --atten set to each level in turn, then the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); the attenuators go back to their starting levels at the end |
| `--atten` | all | str |  | attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 (default all on the LANforge) |
| `--atten_settle` | 20 | float |  | seconds after each attenuation change before the tests start (default 20) |

#### `suite` — run tests by name at the same time on every client: http | ftp | browser | video | tcp | udp | tcp6 | udp6 | qos | mcast | ping | generic | port_reset

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `test` (positional) |  | str |  | one test or a comma list, e.g. http,ftp,tcp,udp,mcast: at the same time, or one after another with --execution series (optional when every group has --group_tests) |
| `--device_list`, `--clients`, `--ports` |  | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--num` | 0 | number or max |  | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str |  | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--reset_count`, `--iterations` | 5 | int |  | resets per client (default 5) |
| `--reset_interval`, `--time_int` | 10 | float |  | seconds to wait before each reset (default 10) |
| `--reset_timeout` | 60 | float |  | seconds a client has to come back up with an IP after a reset (default 60) |
| `--reset_clients` |  | str |  | reset only these of the port_reset clients (--device_list words: virtual, android, 1.1.sta0000, ...); default all of them |
| `--group_tests` |  | str |  | tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group without it runs the common tests. Parallel = all at once, series = one test at a time on its groups |
| `--url` |  | str |  | raw L4 url, e.g. 'dl http://host/ /dev/null' |
| `--upstream` |  | str |  | server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1 |
| `--proto` | http | str |  | create/run: http\|https\|ftp\|sftp\|scp\|tftp\|smtp ... or an L3 / multicast test: tcp\|udp\|tcp6\|udp6\|qos\|mcast |
| `--dir` | dl | dl, ul |  | dl = download to client, ul = upload |
| `--path` |  | str |  | every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt) |
| `--dest` |  | str |  | local file (default /dev/null) |
| `--ftp_user` | lanforge | str |  | FTP/SSH user on the LANforge serving the file |
| `--ftp_passwd` | lanforge | str |  | FTP/SSH password |
| `--file_size` |  | str |  | ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or create a 2MB one if it is missing) |
| `--url_rate` | 600 | int |  | URLs per 10 minutes |
| `--max_speed` | 0 | int |  | bps, 0 = unlimited |
| `--browser_url` | www.google.com | str |  | browser: site the app opens |
| `--video_url` | https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 | str |  | video: stream the app plays |
| `--media_source` | hls | dash, smooth_streaming, hls, progressive, rtsp |  | video |
| `--media_quality` | 1080p | 4k, 8k, 1080p, 720p, 360p |  | video |
| `--l4` |  | str |  | settings of one L4 suite only (repeat per suite; wins over the common options): keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent, dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ssl_cert_fname, quiesce_after, quiesce_after_sec, block_size, smtp_from, e.g. --l4 "ftp path=/big.bin url_rate=60" --l4 "http dir=ul" --l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000" --l4 "https url='dl https://example.com/ /dev/null'". Suites: http, ftp, browser, video or any curl proto |
| `--upload` | 1M | str |  | side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none |
| `--download` | 1M | str |  | side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none |
| `--load_mode` | per_client | per_client, intended, per_cx |  | per_client = --upload/--download are each client's total per test, split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all clients; per_cx = every CX connection runs at the full rate |
| `--upload_pdu` | -1 | str |  | side A payload bytes, -1 = MTU; MIN-MAX = random size |
| `--download_pdu` | -1 | str |  | side B payload bytes (multicast sender too) |
| `--multicon`, `--multiconn` |  | int |  | every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi Capacity; UDP runs 1) |
| `--cx_cnt`, `--multiendp` |  | int |  | every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1) |
| `--tos` |  | str |  | CX suites (tcp, udp, tcp6, udp6, qos): BE \| BK \| VI \| VO \| Voice \| Video \| number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK |
| `--multicast_tos` |  | str |  | mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a list; default VO) |
| `--l3` |  | str |  | settings of one L3 suite only (repeat per suite; wins over the common options above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl, send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" --l3 "mcast tos=VO ttl=8" --l3 "qos proto=tcp" --l3 "tcp payload_pattern=increasing". Suites: tcp, udp, tcp6, udp6, qos, mcast |
| `--ip_port` |  | int |  | side A port, -1 = any (default; 0 for tcp with --multicon > 1) |
| `--mcast_group` | 224.9.9.9 | str |  | multicast group |
| `--mcast_port` | 9999 | int |  | multicast destination port |
| `--mcast_rate` | 1M | str |  | multicast sender rate |
| `--ping_dest` |  | str |  | ping target (default: the --upstream port's IP) |
| `--ping_interval` | 1 | float |  | seconds between pings (Windows: fixed by lfping.py) |
| `--gen_cmd` |  | str |  | generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "iperf3 -c {dest} -t 0 -B {ip}" |
| `--duration` | 1m | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |
| `--pass_pct` | 80 | float |  | PASS threshold. L4 requires transferred bytes and checks the URL success percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the multicast sender rate. Generic commands can use the percentage of running samples. |
| `--connect` | off | flag |  | also move the --device_list clients onto --ssid first (default: test them as they are) |
| `--pre_cleanup` | off | flag |  | before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic) and every virtual station except the --device_list clients this run uses. Default: no cleanup |
| `--post_cleanup_cx` | off | flag |  | after the run: delete the run's CXs / endpoints |
| `--post_cleanup_all` | off | flag |  | after the run: delete the run's CXs, every virtual client it used and the real clients' WiFi profiles (Android: forget networks + WiFi off; laptops: WiFi port down). Default: no cleanup |
| `--execution` | parallel | parallel, series |  | parallel = all tests at the same time; series = one test after another (given order), each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv |
| `--atten_steps` |  | str |  | dB levels, e.g. 20,50: every module of --atten set to each level in turn, then the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); the attenuators go back to their starting levels at the end |
| `--atten` | all | str |  | attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 (default all on the LANforge) |
| `--atten_settle` | 20 | float |  | seconds after each attenuation change before the tests start (default 20) |

#### `roam` — roaming under traffic (toolbox_roaming_standalone.py): move clients hop to hop by attenuators or a robot while the tests run

`roam attenuators` / `roam robot` take exactly the options of `toolbox_roaming_standalone.py attenuators` / `robot` (same parser code, `add_parsers`); see that script's tables below.

### `toolbox_roaming_standalone.py` — global options

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--mgr` | localhost | str |  | LANforge manager IP/hostname (GUI JSON API) |
| `--mgr_port` | 8080 | int |  | LANforge JSON API port |
| `--log_level` | info | str |  | debug \| info \| warning \| error |
| `--debug` | off | flag |  | shorthand for `--log_level debug`; show verbose diagnostic data |
| `--workers` | auto | str |  | LANforge requests sent at the same time (create / configure / start / delete). auto (default) = decided before every parallel step: 4 per free hardware thread of this machine, 2-24; a number = at most that many, still capped by what is free |

#### `attenuators` — roam by attenuation: every hop (AP / place) behind its own modules

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--hop`, `--ap_atten` |  | str | yes | hop name = attenuators[:modules], repeat --hop (or ';' between hops), modules 0-based N, N-M, N+M (none = all), each module in one hop only, e.g. --hop 'hop1=1.1.3253:0-1,1.1.3257:0+2' --hop 'hop2=1.1.3264:2-3' --hop 'hop3=1.1.3266' |
| `--roam_path` |  | str |  | hops to roam to in turn (first = start), default one cycle in --hop order back to the first: hop1,hop2,..,hopN,hop1 (2 hops: hop1,hop2,hop1) |
| `--cycles` | 1 | int |  | times round the roam path, e.g. 3 = hop1>hop2>hop3>hop1 three times (default 1) |
| `--min_db` | 0.0 | float |  | Attenuation in dB for the destination hop. |
| `--max_db` | 95.0 | float |  | Attenuation in dB for every other hop. |
| `--step_db` | 5 | float |  | attenuation change per step, dB (default 5) |
| `--step_up_db` |  | float |  | dB added per step to a hop going far (default --step_db) |
| `--step_down_db` |  | float |  | dB taken per step from the hop coming near (default --step_db) |
| `--step_time` | 1 | float |  | seconds between steps (default 1) |
| `--tests` |  | str |  | toolbox tests running during the sweep, e.g. http,tcp,udp (--execution series = one sweep per test, parallel = all in one sweep); optional when every group has --group_tests |
| `--dwell` | 15 | float |  | seconds to stay after each leg / waypoint (default 15) |
| `--settle` | 10s | str |  | wait at the start position before traffic starts |
| `--max_roam_time` | 5 | float |  | FAIL if a roam takes longer, s (default 5) |
| `--min_roams` |  | int |  | roams every client must make per sweep (attenuators default: legs of --roam_path, robot default: 0) |
| `--device_list`, `--clients`, `--ports` |  | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--num` | 0 | number or max |  | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str |  | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--reset_count`, `--iterations` | 5 | int |  | resets per client (default 5) |
| `--reset_interval`, `--time_int` | 10 | float |  | seconds to wait before each reset (default 10) |
| `--reset_timeout` | 60 | float |  | seconds a client has to come back up with an IP after a reset (default 60) |
| `--reset_clients` |  | str |  | reset only these of the port_reset clients (--device_list words: virtual, android, 1.1.sta0000, ...); default all of them |
| `--group_tests` |  | str |  | tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group without it runs the common tests. Parallel = all at once, series = one test at a time on its groups |
| `--url` |  | str |  | raw L4 url, e.g. 'dl http://host/ /dev/null' |
| `--upstream` |  | str |  | server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1 |
| `--proto` | http | str |  | create/run: http\|https\|ftp\|sftp\|scp\|tftp\|smtp ... or an L3 / multicast test: tcp\|udp\|tcp6\|udp6\|qos\|mcast |
| `--dir` | dl | dl, ul |  | dl = download to client, ul = upload |
| `--path` |  | str |  | every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt) |
| `--dest` |  | str |  | local file (default /dev/null) |
| `--ftp_user` | lanforge | str |  | FTP/SSH user on the LANforge serving the file |
| `--ftp_passwd` | lanforge | str |  | FTP/SSH password |
| `--file_size` |  | str |  | ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or create a 2MB one if it is missing) |
| `--url_rate` | 600 | int |  | URLs per 10 minutes |
| `--max_speed` | 0 | int |  | bps, 0 = unlimited |
| `--browser_url` | www.google.com | str |  | browser: site the app opens |
| `--video_url` | https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 | str |  | video: stream the app plays |
| `--media_source` | hls | dash, smooth_streaming, hls, progressive, rtsp |  | video |
| `--media_quality` | 1080p | 4k, 8k, 1080p, 720p, 360p |  | video |
| `--l4` |  | str |  | settings of one L4 suite only (repeat per suite; wins over the common options): keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent, dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ssl_cert_fname, quiesce_after, quiesce_after_sec, block_size, smtp_from, e.g. --l4 "ftp path=/big.bin url_rate=60" --l4 "http dir=ul" --l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000" --l4 "https url='dl https://example.com/ /dev/null'". Suites: http, ftp, browser, video or any curl proto |
| `--upload` | 1M | str |  | side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none |
| `--download` | 1M | str |  | side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none |
| `--load_mode` | per_client | per_client, intended, per_cx |  | per_client = --upload/--download are each client's total per test, split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all clients; per_cx = every CX connection runs at the full rate |
| `--upload_pdu` | -1 | str |  | side A payload bytes, -1 = MTU; MIN-MAX = random size |
| `--download_pdu` | -1 | str |  | side B payload bytes (multicast sender too) |
| `--multicon`, `--multiconn` |  | int |  | every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi Capacity; UDP runs 1) |
| `--cx_cnt`, `--multiendp` |  | int |  | every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1) |
| `--tos` |  | str |  | CX suites (tcp, udp, tcp6, udp6, qos): BE \| BK \| VI \| VO \| Voice \| Video \| number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK |
| `--multicast_tos` |  | str |  | mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a list; default VO) |
| `--l3` |  | str |  | settings of one L3 suite only (repeat per suite; wins over the common options above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl, send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" --l3 "mcast tos=VO ttl=8" --l3 "qos proto=tcp" --l3 "tcp payload_pattern=increasing". Suites: tcp, udp, tcp6, udp6, qos, mcast |
| `--ip_port` |  | int |  | side A port, -1 = any (default; 0 for tcp with --multicon > 1) |
| `--mcast_group` | 224.9.9.9 | str |  | multicast group |
| `--mcast_port` | 9999 | int |  | multicast destination port |
| `--mcast_rate` | 1M | str |  | multicast sender rate |
| `--ping_dest` |  | str |  | ping target (default: the --upstream port's IP) |
| `--ping_interval` | 1 | float |  | seconds between pings (Windows: fixed by lfping.py) |
| `--gen_cmd` |  | str |  | generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "iperf3 -c {dest} -t 0 -B {ip}" |
| `--duration` | 1m | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |
| `--pass_pct` | 80 | float |  | PASS threshold. L4 requires transferred bytes and checks the URL success percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the multicast sender rate. Generic commands can use the percentage of running samples. |
| `--connect` | off | flag |  | also move the --device_list clients onto --ssid first (default: test them as they are) |
| `--pre_cleanup` | off | flag |  | before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic) and every virtual station except the --device_list clients this run uses. Default: no cleanup |
| `--post_cleanup_cx` | off | flag |  | after the run: delete the run's CXs / endpoints |
| `--post_cleanup_all` | off | flag |  | after the run: delete the run's CXs, every virtual client it used and the real clients' WiFi profiles (Android: forget networks + WiFi off; laptops: WiFi port down). Default: no cleanup |
| `--execution` | parallel | parallel, series |  | parallel = all tests at the same time; series = one test after another (given order), each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv |
| `--atten_steps` |  | str |  | dB levels, e.g. 20,50: every module of --atten set to each level in turn, then the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); the attenuators go back to their starting levels at the end |
| `--atten` | all | str |  | attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 (default all on the LANforge) |
| `--atten_settle` | 20 | float |  | seconds after each attenuation change before the tests start (default 20) |

#### `robot` — roam by driving a robot carrying the clients

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--robot_ip` |  | str | yes | robot IP (Reeman API) |
| `--waypoints` |  | str | yes | waypoint names the robot knows and / or x:y[:theta] (metres, degrees), e.g. p1,p2,3.2:1.5:90; one cycle = p1 > p2 > .. > p1 (a list already ending on its first point is kept as is) |
| `--cycles` | 1 | int |  | times round the waypoints, e.g. --waypoints 1,2,3 --cycles 2 = 1>2>3>1>2>3>1 (default 1) |
| `--max_wait_time` | 60 | int |  | Maximum seconds to wait for arrival on each robot move, including the dock. |
| `--dock` | DockingStation | str |  | the robot's charging dock (a saved point): every run ends there, also after an error / Ctrl+C (default DockingStation) |
| `--tests` |  | str |  | toolbox tests running during the sweep, e.g. http,tcp,udp (--execution series = one sweep per test, parallel = all in one sweep); optional when every group has --group_tests |
| `--dwell` | 15 | float |  | seconds to stay after each leg / waypoint (default 15) |
| `--settle` | 10s | str |  | wait at the start position before traffic starts |
| `--max_roam_time` | 5 | float |  | FAIL if a roam takes longer, s (default 5) |
| `--min_roams` |  | int |  | roams every client must make per sweep (attenuators default: legs of --roam_path, robot default: 0) |
| `--device_list`, `--clients`, `--ports` |  | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--num` | 0 | number or max |  | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str |  | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--reset_count`, `--iterations` | 5 | int |  | resets per client (default 5) |
| `--reset_interval`, `--time_int` | 10 | float |  | seconds to wait before each reset (default 10) |
| `--reset_timeout` | 60 | float |  | seconds a client has to come back up with an IP after a reset (default 60) |
| `--reset_clients` |  | str |  | reset only these of the port_reset clients (--device_list words: virtual, android, 1.1.sta0000, ...); default all of them |
| `--group_tests` |  | str |  | tests of one --group_name group (repeat), e.g. g5=http,ftp g2=tcp,udp; a group without it runs the common tests. Parallel = all at once, series = one test at a time on its groups |
| `--url` |  | str |  | raw L4 url, e.g. 'dl http://host/ /dev/null' |
| `--upstream` |  | str |  | server port: L4 URL host, L3 side B, multicast sender, e.g. 1.1.eth1 |
| `--proto` | http | str |  | create/run: http\|https\|ftp\|sftp\|scp\|tftp\|smtp ... or an L3 / multicast test: tcp\|udp\|tcp6\|udp6\|qos\|mcast |
| `--dir` | dl | dl, ul |  | dl = download to client, ul = upload |
| `--path` |  | str |  | every L4 suite: path on the server (suite default: / , ftp /ftp_test.txt) |
| `--dest` |  | str |  | local file (default /dev/null) |
| `--ftp_user` | lanforge | str |  | FTP/SSH user on the LANforge serving the file |
| `--ftp_passwd` | lanforge | str |  | FTP/SSH password |
| `--file_size` |  | str |  | ftp: recreate the download file at this size, e.g. 10MB (default: keep it, or create a 2MB one if it is missing) |
| `--url_rate` | 600 | int |  | URLs per 10 minutes |
| `--max_speed` | 0 | int |  | bps, 0 = unlimited |
| `--browser_url` | www.google.com | str |  | browser: site the app opens |
| `--video_url` | https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 | str |  | video: stream the app plays |
| `--media_source` | hls | dash, smooth_streaming, hls, progressive, rtsp |  | video |
| `--media_quality` | 1080p | 4k, 8k, 1080p, 720p, 360p |  | video |
| `--l4` |  | str |  | settings of one L4 suite only (repeat per suite; wins over the common options): keys proto, url, dir, path, url_rate, max_speed, min_rate, timeout, ip_addr, user_agent, dns_cache_timeout, proxy_server, proxy_port, proxy_userpwd, proxy_auth_type, http_auth_type, ssl_cert_fname, quiesce_after, quiesce_after_sec, block_size, smtp_from, e.g. --l4 "ftp path=/big.bin url_rate=60" --l4 "http dir=ul" --l4 "http proxy_server=10.0.0.1 proxy_port=3128 timeout=5000" --l4 "https url='dl https://example.com/ /dev/null'". Suites: http, ftp, browser, video or any curl proto |
| `--upload` | 1M | str |  | side A rate, e.g. 2M; MIN-MAX = bursty, 0 = none |
| `--download` | 1M | str |  | side B rate, e.g. 10M; MIN-MAX = bursty, 0 = none |
| `--load_mode` | per_client | per_client, intended, per_cx |  | per_client = --upload/--download are each client's total per test, split over its CXs (ToS x --cx_cnt) and TCP connections (as WiFi Capacity); intended = totals for all clients; per_cx = every CX connection runs at the full rate |
| `--upload_pdu` | -1 | str |  | side A payload bytes, -1 = MTU; MIN-MAX = random size |
| `--download_pdu` | -1 | str |  | side B payload bytes (multicast sender too) |
| `--multicon`, `--multiconn` |  | int |  | every L3 suite: TCP connections per endpoint (suite default: 10 for tcp / tcp6, as WiFi Capacity; UDP runs 1) |
| `--cx_cnt`, `--multiendp` |  | int |  | every L3 suite: CXs per client per ToS value, multi-endpoint (suite default 1) |
| `--tos` |  | str |  | CX suites (tcp, udp, tcp6, udp6, qos): BE \| BK \| VI \| VO \| Voice \| Video \| number; comma list = one CX per value, e.g. --tos VO,VI,BE,BK. Suite default: none, qos = VO,VI,BE,BK |
| `--multicast_tos` |  | str |  | mcast: ToS of the multicast sender and receivers, e.g. VI (first value of a list; default VO) |
| `--l3` |  | str |  | settings of one L3 suite only (repeat per suite; wins over the common options above): keys proto, tos, multiconn, multiendp, upload, download, payload_pattern, use_checksum, ttl, send_bad_crc_per_million, e.g. --l3 "tcp tos=VO multiconn=4 multiendp=10" --l3 "qos tos=VO,VI,BE,BK" --l3 "mcast tos=VO ttl=8" --l3 "qos proto=tcp" --l3 "tcp payload_pattern=increasing". Suites: tcp, udp, tcp6, udp6, qos, mcast |
| `--ip_port` |  | int |  | side A port, -1 = any (default; 0 for tcp with --multicon > 1) |
| `--mcast_group` | 224.9.9.9 | str |  | multicast group |
| `--mcast_port` | 9999 | int |  | multicast destination port |
| `--mcast_rate` | 1M | str |  | multicast sender rate |
| `--ping_dest` |  | str |  | ping target (default: the --upstream port's IP) |
| `--ping_interval` | 1 | float |  | seconds between pings (Windows: fixed by lfping.py) |
| `--gen_cmd` |  | str |  | generic: command on every client, {port} {ip} {dest} {interval} filled in, e.g. "iperf3 -c {dest} -t 0 -B {ip}" |
| `--duration` | 1m | str |  | e.g. 30s, 5m (monitor default: until Ctrl+C) |
| `--interval` | 1 | int |  | seconds between samples |
| `--multithread` | off | flag |  | poll WiFi messages on their own thread alongside Layer 3, Layer 4, Generic, and Port Manager |
| `--csv` | dynamic | str |  | optional name/path; when omitted, generate the name from command, suites, and execution mode inside the dated result folder |
| `--detailed_csv` | on | flag |  | write combined, per-suite, and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write only the combined CSV |
| `--no_probe` | off | flag |  | skip extended probe_port stats (they are not collected for now: the code is commented out in Monitor.sample) |
| `--no_wifi_msgs` | off | flag |  | do not collect WiFi messages (default: every supplicant / driver message of the run's clients, GET /wifi-msgs, once into <csv stem>_wifi_msgs.csv, for debugging) |
| `--flush` | 60 | int |  | seconds between CSV writes; memory is freed after each (0 = write only at the end) |
| `--pass_pct` | 80 | float |  | PASS threshold. L4 requires transferred bytes and checks the URL success percentage when counted, plus any explicit min_rate. L3 compares received bps with the rate set or the multicast sender rate. Generic commands can use the percentage of running samples. |
| `--connect` | off | flag |  | also move the --device_list clients onto --ssid first (default: test them as they are) |
| `--pre_cleanup` | off | flag |  | before the run: delete every CX / endpoint on the LANforge (L3, L4, Generic) and every virtual station except the --device_list clients this run uses. Default: no cleanup |
| `--post_cleanup_cx` | off | flag |  | after the run: delete the run's CXs / endpoints |
| `--post_cleanup_all` | off | flag |  | after the run: delete the run's CXs, every virtual client it used and the real clients' WiFi profiles (Android: forget networks + WiFi off; laptops: WiFi port down). Default: no cleanup |
| `--execution` | parallel | parallel, series |  | parallel = all tests at the same time; series = one test after another (given order), each for --duration, own CSV <csv>_<test>.csv + one combined _summary.csv |
| `--atten_steps` |  | str |  | dB levels, e.g. 20,50: every module of --atten set to each level in turn, then the tests run (own CSV <csv>_atten<dB>dB.csv + summary per level); the attenuators go back to their starting levels at the end |
| `--atten` | all | str |  | attenuators for --atten_steps, e.g. 1.1.3253,1.1.3257 (default all on the LANforge) |
| `--atten_settle` | 20 | float |  | seconds after each attenuation change before the tests start (default 20) |

### `lf_create_station.py` — global options

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--mgr` | localhost | str |  | LANforge manager IP/hostname (GUI JSON API) |
| `--mgr_port` | 8080 | int |  | LANforge JSON API port |
| `--log_level` | info | str |  | debug \| info \| warning \| error |
| `--debug` | off | flag |  | shorthand for `--log_level debug`; show verbose diagnostic data |
| `--workers` | auto | str |  | LANforge requests sent at the same time (create / configure / start / delete). auto (default) = decided before every parallel step: 4 per free hardware thread of this machine, 2-24; a number = at most that many, still capped by what is free |

#### `list` — virtual + real clients

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` | all | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |

#### `radios` — LANforge radios and free station slots

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|

#### `create` — new virtual stations on auto-picked LANforge radios

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--num` | 0 | number or max | yes | total new virtual stations, or max to fill every currently free slot |
| `--radio` | auto | str |  | dynamically use all radios by free capacity, or limit creation to resources/radios |
| `--prefix` | sta | str |  | station name prefix (default sta) -> <prefix>NNNN |
| `--start` | auto | auto or int |  | automatically choose first unused numbers, or set the lowest permitted number |
| `--mode` | 0 | int |  | add_sta mode: 0 auto, 1 a, 2 b, 3 g, 5 abgn, 8 abgnAC, 12 abgnAX, 13 bgnAX ... |
| `--pre_cleanup`, `--precleanup` | off | flag |  | remove existing virtual stations and their traffic on the selected radios before creating |
| `--yes` | on | flag |  | accept the radio plan automatically (default) |
| `--confirm` | off | flag |  | ask before accepting the radio plan |
| `--ssid` |  | str | yes | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |

#### `connect` — put selected clients (virtual or real) on a network, or each --group_name group on its --profile_name profile

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` |  | str |  | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |
| `--ssid` |  | str |  | network name (case-sensitive) |
| `--security` | open | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | same value for every client kind; *_enterprise uses the options below |
| `--passwd` | [BLANK] | str |  | passphrase (personal) or EAP password (enterprise) |
| `--bssid` |  | str |  | join only this AP radio (BSSID, e.g. the DUT's 5 GHz radio); default any AP of --ssid. Android cannot lock it: checked after connect |
| `--eap_method` |  | str |  | EAP method: TTLS \| PEAP \| TLS \| ... (EAP- prefix optional) |
| `--eap_identity` |  | str |  | EAP identity / user name |
| `--key_mgmt` |  | str |  | key management, e.g. WPA-EAP, WPA-EAP-SHA256, SAE, FT-EAP |
| `--pairwise` |  | str |  | pairwise (and group) cipher, e.g. CCMP, GCMP-256 |
| `--anonymous_identity` |  | str |  | outer anonymous identity (TTLS/PEAP) |
| `--phase1` |  | str |  | phase1 (outer) options, e.g. peapver=0 |
| `--phase2` |  | str |  | phase2 (inner) auth, e.g. auth=MSCHAPV2 |
| `--ca_cert` |  | str |  | CA certificate path on the client |
| `--private_key` |  | str |  | private key path on the client (TLS) |
| `--client_cert` |  | str |  | client certificate path on the client (TLS) |
| `--pk_passwd` |  | str |  | private key password (TLS) |
| `--pac_file` |  | str |  | PAC file path (EAP-FAST) |
| `--bgscan` |  | str |  | background scan while connected, for virtual stations and Linux laptops (wpa_supplicant bgscan): default "learn:30:-65:300" = scan every 30 s below -65 dBm, every 300 s above (learn also remembers the channels it saw), so clients roam / band-steer on their own; also e.g. "learn:10:-70:120"; "simple:..." works on some radios but loops connect/drop on mt7915e; off = none (clears it) |
| `--server_ip` |  | str |  | LANforge IP the Android WE-CAN app reports to, reachable from the phones' network (default: the --upstream port's IP, else --mgr) |
| `--ieee80211w` | 1 | int |  | 0 disabled, 1 optional, 2 required |
| `--ieee80211u` | off | flag |  | enable 802.11u (Interworking) |
| `--enable_pkc` | off | flag |  | enable PMKSA / opportunistic key caching |
| `--bss_transition` | off | flag |  | enable BSS transition (802.11v) |
| `--power_save` | off | flag |  | enable power save |
| `--disable_ofdma` | off | flag |  | disable OFDMA |
| `--roam_ft_ds` | off | flag |  | roam with FT over DS (802.11r) |
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--timeout` | 120 | int |  | seconds to wait for IPs |

#### `groups` — list groups and the clients they match now; --create picks clients by number (or --pick NAME=1,3-5); --group + --save stores, --delete removes

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--create` | off | flag |  | show every client on the system numbered, ask a group name (next free gN suggested) and the numbers; prints the inline --group options, saves on --save or 'y' |
| `--pick` |  | str |  | same without questions (repeat), e.g. g1=1,3-5 g2=android,+4@1.2 |
| `--save` | off | flag |  | write the groups / inline --group / --profile to the files |
| `--delete` |  | str |  | comma list of groups to remove from the file |

#### `profiles` — list profiles (SSID / BSSID / security); --profile + --save stores, --delete removes

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--save` | off | flag |  | write the inline --group / --profile into the files |
| `--delete` |  | str |  | comma list of profiles to remove from the file |

#### `dut` — add a DUT network as a profile: --dut_name --ssid --passwd --security [--bssid] (asks for what is missing); --lanforge also creates it in LANforge; --list

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--group_file`, `--file_name` |  | str |  | groups CSV: one column per group, one member per cell (DeviceConfig's --file_name works, name with or without .csv); default toolbox/toolbox_groups.csv |
| `--profile_file` |  | str |  | profiles CSV: one row per profile, columns profile,ssid,security,passwd,bssid,mode,... (DeviceConfig's py-scripts/profile.csv works); default toolbox/toolbox_profiles.csv |
| `--group` |  | str |  | define a group here (repeat): members = any --device_list items, +N[@radio\|resource] = N new virtual stations, e.g. 'g5=1.1.sta0000,android,+4@1.2' |
| `--profile` |  | str |  | define a profile here (repeat): ssid= security= passwd= bssid= mode= and any enterprise option, e.g. "dut5g ssid=lab security=wpa2 passwd=secret bssid=2e:b7:7c:e1:bc:4b" |
| `--group_name` |  | str |  | groups to use, comma list, e.g. g5,g2 |
| `--profile_name` |  | str |  | profile of each --group_name group, same order (one = every group; none = the groups' clients are used as they are) |
| `--use_bssid` |  | str |  | also use the profile's / DUT's BSSID: lock the clients to that AP radio and check it after connecting; alone = every group, or a comma list of groups. Default: the BSSID is stored but not used (clients join any AP of the SSID) |
| `--dut_name` |  | str |  | DUT name, e.g. AP1 |
| `--ssid` |  | str |  | the DUT's SSID |
| `--passwd` |  | str |  | its password (not needed for open / owe) |
| `--security`, `--encryption` |  | open, owe, owe_advanced, psk, psk2, psk3, wpa, wpa2, wpa2_enterprise, wpa2_personal, wpa3, wpa3_enterprise, wpa3_personal, wpa_enterprise, wpa_personal, wep |  | its encryption |
| `--bssid` |  | str |  | the radio's BSSID (optional: clients then join only that radio) |
| `--ssid_idx` | 0 | int |  | SSID slot of the DUT, 0-7 (one per band / SSID); profile name <DUT> for 0, <DUT>-<slot> otherwise |
| `--as_profile` |  | str |  | profile name instead of <DUT>[-<slot>] |
| `--lanforge` | off | flag |  | also add / update the DUT in LANforge's DUT database (add_dut + add_dut_ssid) |
| `--list` | off | flag |  | list the DUT profiles |

#### `disconnect` — take selected clients off the network

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` |  | str | yes | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |

#### `delete` — delete selected virtual stations

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `--device_list`, `--clients`, `--ports` |  | str | yes | WiFi port IDs, same form for virtual and real clients, e.g. 1.1.sta0001,1.30.wlan0,1.154.en0; or all \| virtual \| real \| OS \| SSID \| resource \| hostname \| serial (comma separated) |

### `lf_l3_l4_report.py` — options

| Option | Default | Choices / type | Required | Description |
|---|---|---|---|---|
| `path` (positional) |  | str | yes | a run's combined CSV, or a results folder (every run in it) |
| `--pass_pct` |  | float |  | PASS threshold %% (default: the one the run used, else 80) |
| `--detailed_csv` | on | flag |  | write per-suite and per-client CSV files (default) |
| `--no_detailed_csv` | off | flag |  | write the summary without per-suite and per-client CSV files |
| `--log_level` | info | str |  | debug \| info \| warning \| error |
| `--debug` | off | flag |  | shorthand for `--log_level debug`; show verbose diagnostic data |

