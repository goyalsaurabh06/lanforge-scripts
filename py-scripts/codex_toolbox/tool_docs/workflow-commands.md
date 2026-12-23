# Workflow commands, step by step

These are the commands used on 2026-12-14 to run every L3, L4, ping, and port-reset combination under one run ID. The run ID is the only name you give. Client sets, suites, rounds, and reports are numbered under it, and every later command refers to them by number.

Lab used: LANforge `192.168.245.117`, SSID `ASUS_70_GT6` (WPA2), upstream `1.1.eth3` (192.168.50.148), run ID `asus-num-001`. Replace these with your own values. The Wi-Fi password goes in an environment variable, so it never appears on the command line or in the saved files.

## Quick reference

Every command runs under one run ID. After the first command, refer to saved items by number.

| To do this | Run |
| --- | --- |
| See the manager's clients | `lf --mgr <manager> clients --available` |
| Create new stations (next client set) | `lf stations --num 4 --radio 1.1.wiphy0 --ssid <ssid> --security wpa2 --password-env WIFI_PASSWORD` |
| Save connected clients (next client set) | `lf clients --device_list <ports>` or `lf clients --names <device names>` |
| Configure real devices on Wi-Fi (next client set) | `lf connect --names <device names> --ssid <ssid> --security wpa2 --password-env WIFI_PASSWORD` |
| List client sets | `lf clients` |
| Create CXs for tests (next suites) | `lf suite tcp,udp,ping --clients 1,2 --upstream <port>` |
| List suites | `lf suites` |
| Run suites together (next round) | `lf run 1,3 --duration 30s` or `lf run tcp,ping --duration 30s` |
| Run with port reset | `lf run 3 --duration 90s --reset_clients 1,5` |
| Overall report on rounds | `lf report --rounds 1,2` or `lf report` (every completed round) |
| See everything under the run ID | `lf info` (`--json` for JSON) |
| Repeat an interrupted step | `lf --retry <same command>` |
| Drop an interrupted step | `lf discard` |
| Do it all from one script | `python3 examples/workflow_api_example.py --run-id <id> … clients suites combinations report` |
| Create CXs of chosen tests from the script | `python3 examples/workflow_api_example.py --run-id <id> --upstream <port> tcp udp multicast --create_only` |
| Run single tests from the script | `python3 examples/workflow_api_example.py --run-id <id> tcp udp multicast --parallel` (or `--series`) |

## 0. Setup

Run from the Toolbox directory. The `lf` function saves typing: every command below is `python3 lf_l3_l4_toolbox.py workflow --run-id asus-num-001 …`.

```bash
cd lanforge-scripts/py-scripts/codex_toolbox
export WIFI_PASSWORD='<wifi-password>'
lf() { python3 lf_l3_l4_toolbox.py workflow --run-id asus-num-001 "$@"; }
```

## 1. Look at the manager (read-only)

```bash
lf --mgr 192.168.245.117 clients --available
```

Lists every real and virtual Wi-Fi client with OS, port, SSID, BSSID, IP, and device name. Nothing is saved. Use it to choose the clients for the next steps.

## 2. Client sets

**Option A: create new virtual stations.** These become the next client set.

```bash
lf --mgr 192.168.245.117 stations --num 4 --radio 1.1.wiphy0 \
  --ssid ASUS_70_GT6 --security wpa2 --password-env WIFI_PASSWORD
```

Creates 4 stations on `1.1.wiphy0`, joins them to the SSID, and saves them as the next client set. `--mgr` is needed only on the first command of a run ID, which saves the manager. Add `--precleanup --confirm` to replace the existing stations on that radio.

**Option B: save clients that are already connected.** This is what this run used. Wi-Fi settings are not changed.

```bash
lf --mgr 192.168.245.117 clients --device_list 1.1.sta0000,1.1.sta0001,1.1.sta0002,1.1.sta0003
lf clients --names test99-Latitude-5480,user-HP-ProBook-445R-G6,mackbooir02sAir,lanforges-MBP
```

The first command saves 4 existing virtual stations as **client set #1**, selected by port. The second saves 4 real laptops as **client set #2**, selected by device name (a hostname, port, or serial also works).

**Option C: configure existing clients on the SSID, then save them.**

```bash
lf connect --names GalaxyTabA9 --ssid ASUS_70_GT6 --security wpa2 \
  --password-env WIFI_PASSWORD --server_ip 192.168.50.148 --timeout 180
```

Configures real devices remotely (Linux laptops directly, Android over ADB) and saves them as the next client set once they have an IP. For Android, `--server_ip` must be a LANforge address the phone can reach on that network. In this run the tablet never came back on LANforge, so the step was dropped with `lf discard`, and Android was left out.

**Check the saved sets:**

```bash
lf clients
```

Prints each set number, its numbered clients (position 1, 2, …), ports, and device names. `--select` and `--reset_clients` use these positions.

## 3. Suites: create the CXs for each test (kept stopped)

```bash
# Suites #1 tcp, #2 udp, #3 ping on client sets 1 and 2
lf suite tcp,udp,ping --clients 1,2 --upstream 1.1.eth3 --upload 1M \
  --l3 'tcp download=5M' --l3 'udp download=2M'

# Suite #4 qos with four ToS levels
lf suite qos --clients 1,2 --upstream 1.1.eth3 --upload 1M --l3 'qos download=2M tos=VO,VI,BE,BK'

# Suites #5 mcast, #6 http, #7 ftp, #8 tcp6, #9 udp6
lf suite mcast,http,ftp,tcp6,udp6 --clients 1,2 --upstream 1.1.eth3 --upload 1M --mcast_rate 1M \
  --l3 'tcp6 download=5M' --l3 'udp6 download=2M' --l4 'http url_rate=120' --l4 'ftp url_rate=60'

lf suites
```

| Option | Meaning |
| --- | --- |
| `suite A,B,…` | Creates one numbered suite per testcase, in that order. The CXs are saved and not started. |
| `--clients 1,2` | Uses client sets 1 and 2. Omit it to use every saved set. Use `--device_list` for clients that are not in a set. |
| `--upload`, `--download` | The rate per client for every suite in the command. |
| `--l3 'TEST key=value …'` | Settings for one L3 suite: `download`, `upload`, `tos`, `multiconn`, `multiendp`, and so on. |
| `--l4 'TEST key=value …'` | Settings for one L4 suite, such as `url_rate`. |
| `--mcast_rate` | The multicast rate. This is a flag on the command, not an `--l3` key. |

`lf suites` lists each suite number with its testcase, clients, endpoint count, and the rounds that ran it.

Browser and video suites need Android clients, so they were not created in this run.

## 4. Rounds: run chosen suites on their CXs

Choose suites by number, or by testcase name when one suite runs it. A round starts the CXs, samples them, stops them, and writes the round's CSVs and report.

```bash
lf run 1,3 --duration 30s --interval 2                     # round #1: tcp + ping
lf run 2 --select 1,2,5,6 --duration 30s --interval 1      # round #2: udp on clients 1, 2, 5, 6 only
lf run 1,2,4,5 --duration 30s --interval 2                 # round #3: all L3 IPv4 (tcp, udp, qos, mcast)
lf run 6,7 --duration 30s --interval 2                     # round #4: all L4 (http, ftp)
lf run 3 --duration 60s --interval 2 \
  --reset_clients 1,5 --reset_count 2 --reset_interval 15 --reset_timeout 20   # round #5: ping + port reset
lf run 8,9 --duration 30s --interval 2                     # round #6: L3 IPv6 (tcp6, udp6)
lf run all --duration 90s --interval 2 \
  --reset_clients 1,5 --reset_count 2 --reset_interval 20 --reset_timeout 60   # round #7: every suite + port reset
```

Round #2 was started from Python, as shown in section 7. The CLI form above is equivalent.

| Option | Meaning |
| --- | --- |
| `run 1,3` / `run tcp,ping` / `run all` | The suites to run together in this round. |
| `--select 1,2,5,6` | Limits the round to these client positions. The default is every client of the selected suites. |
| `--duration`, `--interval` | How long to sample, and how often in seconds. |
| `--delay 30` / `--start-at 2026-12-14T15:00:00+05:30` | Start 30 s after the previous step, or at a fixed time. |
| `--reset_clients 1,5` | Port-resets these client positions while traffic runs. |
| `--reset_count`, `--reset_interval`, `--reset_timeout` | Resets per client, seconds before each reset, and seconds allowed to reconnect. |
| `--pass_pct` | The success threshold per endpoint. |

A round that runs but misses its threshold exits with code 1 and is still saved as done. That is a measurement, not an error.

## 5. Report and read back

```bash
lf report --rounds 1,2       # report #1: one overall report on rounds 1 and 2
lf report                    # the next overall report, on every completed round
lf status                    # every step in order: client set #1, suite #2 (udp), round #3 … and its status
lf info                      # everything mapped from the run ID: sets, ports, suites, CXs, rounds, CSVs, reports
lf info --json               # the same as JSON, for other tools
python3 toolbox_workflow.py --run-id asus-num-001     # the same view without the lf function
```

### The overall report

Each `report` writes one overall report for its rounds in `steps/report-N/attempt-1/`:

| File | What it holds |
| --- | --- |
| `report.html` | Overall success (verdicts passed out of all verdicts, endpoints and port resets together), rounds, clients, and port resets at the top. A chart and table give each test's success % in each round and over all rounds, with average download Mbps and ping RTT. A client table shows each device name's success % per test and its average RSSI; the multicast sender on the upstream is labelled and not counted as a client. A rounds table lists suite numbers, start time, duration, success %, and links to each round's report, samples, summary, and port-reset CSV. At the bottom, a round switch shows each round's full report, embedded in the same file. |
| `overall_by_test.csv` | One row per round and test: clients, passed, verdicts, success %, average download Mbps, average RTT ms |
| `overall_by_client.csv` | One row per round, test, and client: device name, passed, verdicts, success %, download Mbps, RTT ms, RSSI, and role (client or multicast sender) |
| `scenario_summary.csv` | One row per round: suite numbers, ports, timestamps, passed and failed, CSV paths |

The `report` command prints the path of `report.html`; `lf info` lists every report.

## 6. Recovery

```bash
lf --retry run 8,9 --duration 30s --interval 2
lf --retry suite qos --clients 1,2 --upstream 1.1.eth3 --upload 1M --l3 'qos download=2M tos=VO,VI,BE,BK'
lf discard
```

| Command | When to use it |
| --- | --- |
| `lf --retry <same command>` | A step stopped partway. Repeat it with the same or corrected options. Retry one suite at a time. |
| `lf discard` | Give up on the incomplete step, for example a device that never connects. The step is removed from the run ID, its number is reused, and its folder is kept. |

Later steps wait until the incomplete step is retried or discarded. In this run, round #6 first stopped with "Wait for these saved clients to reconnect" because the laptop reset in round #5 was still reconnecting. `--retry` ran it once the laptop was back.

## 7. The same steps from Python

```python
from toolbox_workflow import Workflow

wf = Workflow("asus-num-001")                                   # the run ID is all a later script needs
wf.run("udp", select=[1, 2, 5, 6], duration="30s", interval=1)  # round #2 of this run
wf.client_sets(); wf.suites(); wf.suite_of("udp"); wf.rounds(); wf.info()
```

Each method takes the CLI options without the dashes.

## 8. Run it all as a .py script

For one complete run in order, from stations to the overall report, see [Script example and testcase arguments](script-walkthrough.md).

`examples/workflow_api_example.py` runs the same steps from its command line. You pass lab values as options and steps as actions, with no Python to write. Before each step it prints the workflow command it runs, with passwords masked. `python3 examples/workflow_api_example.py -h` lists every option.

| Action | What it does |
| --- | --- |
| `clients` | Client set #1 from `--stations N` (new, on `--ssid`) or `--existing PORTS`, and the next set from `--real NAMES` (`--connect_real` configures them on `--ssid` first). Skipped if the run ID already has client sets. |
| `suites` | Creates whichever of tcp, udp, ping, qos, mcast, http, ftp, tcp6, udp6 the run ID does not have yet, on every client set. |
| `tcp` `udp` `ping` `qos` `mcast` (or `multicast`) `http` `ftp` `tcp6` `udp6` | Single tests. With `--parallel` (the default), all tests named in the call run together as one round. With `--series`, each test gets its own round, in the order given. `--port_reset` port-resets `--reset_clients` during those rounds. `--create_only` only creates the CXs of the named tests, kept stopped, and runs nothing. A missing suite is created first, which needs `--upstream`. |
| `tcp-ping`, `l3`, `l4`, `ping-reset`, `ipv6`, `all` | One round each. `ping-reset` and `all` port-reset `--reset_clients` (positions, default 1) and default to 90 s. |
| `combinations` | All six rounds, one after another. |
| `--run-id` (optional) | Without it, `clients` starts a new run named by date and time and every other call continues the latest run; each call prints the run ID it uses. |
| `run` | One round of the saved suites given with `--suites 1,8` (default every suite). |
| `report`, `info` | The overall report on every completed round, or everything saved under the run ID. |
| Testcase settings | `--l3 'TEST key=value ...'` (tcp, udp, qos, mcast, tcp6, udp6) and `--l4 'TEST key=value ...'` (http, ftp) replace the script's own settings for that test; `--ping_dest`, `--ping_interval`, `--mcast_group`, `--mcast_port`, `--multicast_tos`, `--file_size`; `--clients 2` for chosen client sets; `--again` creates saved tests again as new suites. Round options `--select` and `--pass_pct`. Every argument per test: [Script example and testcase arguments](script-walkthrough.md#arguments-for-each-testcase). |
| `discard` | Drops an incomplete step. Add `--retry` instead to repeat it after fixing the cause. |

Give the Wi-Fi password with `--password '<wifi-password>'` on the `clients` command, or set it once in each terminal as below. If neither is given, the script asks for it.

```bash
cd lanforge-scripts/py-scripts/codex_toolbox
export WIFI_PASSWORD='<wifi-password>'
```

**Everything in one go**

```bash
# Existing virtual stations + real laptops already on the SSID → all suites → all combinations → report
python3 examples/workflow_api_example.py --run-id lab-001 --mgr 192.168.245.117 --upstream 1.1.eth3 \
  --existing 1.1.sta0000,1.1.sta0001,1.1.sta0002,1.1.sta0003 \
  --real test99-Latitude-5480,user-HP-ProBook-445R-G6,mackbooir02sAir,lanforges-MBP \
  clients suites combinations report

# New stations on the SSID + real laptops configured on the SSID first
python3 examples/workflow_api_example.py --run-id lab-002 --mgr 192.168.245.117 --upstream 1.1.eth3 \
  --stations 4 --radio 1.1.wiphy0 --ssid ASUS_70_GT6 \
  --real test99-Latitude-5480,user-HP-ProBook-445R-G6 --connect_real \
  clients suites combinations report
```

**Client sets only**

```bash
# 8 new virtual stations across two radios (client set #1)
python3 examples/workflow_api_example.py --run-id lab-003 --mgr 192.168.245.117 \
  --stations 8 --radio 1.1.wiphy0,1.1.wiphy1 --ssid ASUS_70_GT6 clients

# Real devices already connected, saved by name (client set #1 of a new run ID)
python3 examples/workflow_api_example.py --run-id lab-004 --mgr 192.168.245.117 \
  --real test99-Latitude-5480,lanforges-MBP clients
```

**Suites on the saved client sets**

```bash
# All 9 suites, with 2 Mbps upload per client and 5 Mbps multicast
python3 examples/workflow_api_example.py --run-id lab-003 --upstream 1.1.eth3 --upload 2M --mcast_rate 5M suites
```

**Single tests, in parallel or in series**

```bash
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 tcp udp multicast --create_only  # CXs only, run later
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 tcp udp multicast --parallel   # one round, all three together
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 tcp udp multicast --series     # three rounds, one test each
python3 examples/workflow_api_example.py --run-id lab-002 http ftp --series --duration 60s                     # each L4 test alone, 60 s
python3 examples/workflow_api_example.py --run-id lab-002 udp --port_reset --reset_clients 1,5 --duration 90s  # udp while clients 1 and 5 are reset
python3 examples/workflow_api_example.py --run-id lab-002 tcp udp qos mcast http ftp ping --series report      # every test alone, then a report
```

**Named combinations**

```bash
python3 examples/workflow_api_example.py --run-id lab-003 tcp-ping                              # tcp + ping
python3 examples/workflow_api_example.py --run-id lab-003 l3 l4 --duration 60s --interval 1     # two rounds, 60 s each
python3 examples/workflow_api_example.py --run-id lab-003 ipv6                                  # tcp6 + udp6
python3 examples/workflow_api_example.py --run-id lab-003 ping-reset \
  --reset_clients 1,5 --reset_count 3 --reset_interval 20 --reset_timeout 60 --duration 120s    # reset clients 1 and 5 three times
python3 examples/workflow_api_example.py --run-id lab-003 all --duration 5m --interval 5        # every suite + port reset, 5 minutes
python3 examples/workflow_api_example.py --run-id lab-003 combinations                          # all six rounds in order
```

**Report, read back, and recovery**

```bash
python3 examples/workflow_api_example.py --run-id lab-003 report info     # report every round, then show everything saved
python3 examples/workflow_api_example.py --run-id lab-003 --retry l3      # a round stopped partway: fix the cause, repeat it
python3 examples/workflow_api_example.py --run-id lab-003 discard         # or drop the stopped step and go on
python3 examples/workflow_api_example.py --run-id asus-num-001 info       # read back any earlier run ID
```

Notes:
- `--mgr` is needed only on the first call of a run ID. `--upstream` is needed for `suites`.
- `clients` is skipped when the run ID already has client sets, and a suite is never created twice, so a command can be rerun safely. Each rerun adds new rounds.
- Actions and options can be given in any order.
- `--duration` applies to every round in that call. Port-reset rounds default to 90 s. Keep `--reset_interval` shorter than `--duration`.
- `--reset_clients` are client positions in the round, as `lf clients` numbers them across the sets (1–4 = set #1, 5–8 = set #2 in these examples).

## 9. Example results

These are the results of the run above on `192.168.245.117`, on 2026-12-14.

| Round | Combination | Clients | Passed | Notes |
| --- | --- | --- | --- | --- |
| #1 | tcp + ping | 8 | 16/16 (100%) | |
| #2 | udp, clients 1, 2, 5, 6 | 4 | 4/4 (100%) | |
| #3 | L3 IPv4: tcp, udp, qos, mcast | 8 | 29/57 (50.9%) | 57 endpoints at once: virtual-station uploads starved, QoS BK and BE lost to VO and VI, multicast 9/9 |
| #4 | L4: http, ftp | 8 | 14/16 (87.5%) | Only the test99 laptop completed no URLs |
| #5 | ping + port reset | 8 | 8/10 (80%) | sta0000 reconnected in 6.6 s and 9.8 s. The test99 laptop took longer than `--reset_timeout 20` |
| #6 | L3 IPv6: tcp6, udp6 | 8 | 11/16 (68.8%) | Clients have link-local IPv6 only |
| #7 | every suite + port reset | 8 | 32/99 (32.3%) | 97 endpoints at once. VO and VI 6/8, mcast 6/8, http 4/8; tcp, ftp, ping, and tcp6 0/8. Both port-reset clients reconnected every time (sta0000 in 19.3 s and 25.6 s, test99 laptop in 21.8 s and 37.7 s) |

Report #3, the overall report, covers all seven rounds: 114 of 218 verdicts passed (52.3%), port resets 3 of 4. It is at `l3_l4_toolbox_results/workflows/asus-num-001/steps/report-3/attempt-1/report.html`. `lf info` prints every path.

Each suite passes when it runs alone or with a few others (rounds #1, #2, #4). The low scores in rounds #3 and #7 measure what one AP can carry when 57 or 97 endpoints run at the same time. They are not script errors.

## Other managers checked on 2026-12-14

| Manager | Commands | Result |
| --- | --- | --- |
| `10.28.3.103`, Robot_Testing | `clients --available`, then `stations --num 4 --radio 1.1.wiphy0,1.1.wiphy1 …` (run ID `robot-live-001`) | 4 stations created, but Robot_Testing was not broadcast (`CTRL-EVENT-NETWORK-NOT-FOUND`). The upstream there is `1.1.eth1`. |
| `10.28.3.23`, NETGEAR | `clients --available` | The host was unreachable, then its API was slow to come back. Its upstream is now `1.1.eth2`. |
