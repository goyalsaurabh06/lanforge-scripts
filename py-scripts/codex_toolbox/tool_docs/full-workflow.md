# Full station-to-report workflow

Run the complete LANforge test from one terminal block. It discovers real and virtual clients, creates virtual stations, configures selected real devices, creates TCP, UDP, and ping CXs, and reports on two timed rounds. Each command reuses the same run ID. The run ID is the only name you choose: client sets, suites, and rounds are numbered under it (`#1`, `#2`, …), and later commands refer to them by those numbers.

## Set up your run

From the Toolbox directory, copy the block below into a terminal running zsh or Bash. Replace the example manager, radio, SSID, client names, and upstream port with your lab values. Use a fresh run ID. The block prompts for the Wi-Fi password and keeps it in a shell variable.

Customize these options at the top of the block.

| Setting | Action |
| --- | --- |
| `station_cleanup=yes` | Replace virtual stations and their traffic on the selected radio. The CLI asks for confirmation with the deletion list. |
| `client_cleanup=yes` | Remove CXs attached to the selected real clients before connecting them to Wi-Fi. |
| `wecan_server_ip` | Set a manager IP reachable by Android devices if their Wi-Fi network needs a different address. |

## Run the complete workflow

```bash
run_lanforge_workflow() (
  set -e
  run_id=robot-full-001
  manager=10.28.3.103
  radio=1.1.wiphy0
  station_count=4
  ssid=Robot_Testing
  real_devices=lin-16,vivo23
  upstream=1.1.eth2
  wecan_server_ip=''
  station_cleanup=no
  client_cleanup=no

  lf() {
    python3 lf_l3_l4_toolbox.py workflow --run-id "$run_id" --mgr "$manager" "$@"
  }

  run_round() {
    local exit_code
    if lf run "$@"; then
      return 0
    else
      exit_code=$?
    fi
    [ "$exit_code" -eq 1 ] || return "$exit_code"
    # A completed round can return 1 when a traffic verdict misses its threshold.
    lf status | tail -n 1 | awk '$1 == "round" && $4 == "done" { done = 1 } END { exit !done }'
  }

  # Query the manager for real and virtual clients.
  lf clients --available

  printf 'Wi-Fi password: ' >/dev/tty
  IFS= read -rs wifi_password </dev/tty
  printf '\n' >/dev/tty

  station_options=()
  connect_options=()
  if [ "$station_cleanup" = yes ]; then
    station_options+=(--precleanup --confirm)
  fi
  if [ "$client_cleanup" = yes ]; then
    connect_options+=(--precleanup)
  fi
  if [ -n "$wecan_server_ip" ]; then
    connect_options+=(--server_ip "$wecan_server_ip")
  fi

  # Client set #1: new virtual stations. Client set #2: the selected real devices.
  lf stations --num "$station_count" --radio "$radio" \
    --ssid "$ssid" --security wpa2 --passwd "$wifi_password" "${station_options[@]}"
  lf connect --names "$real_devices" \
    --ssid "$ssid" --security wpa2 --passwd "$wifi_password" "${connect_options[@]}"
  lf clients

  # Suites #1 tcp, #2 udp, #3 ping on client sets 1 and 2 (CXs saved, kept stopped).
  lf suite tcp,udp,ping --clients 1,2 --upstream "$upstream" --upload 1M \
    --l3 'tcp download=5M' --l3 'udp download=2M'
  lf suites

  # Round #1: TCP and ping. Round #2: UDP alone, 30 seconds later.
  run_round tcp,ping --duration 60s --interval 2
  run_round udp --delay 30 --duration 45s --interval 1

  # Report #1 on rounds 1 and 2, then everything saved under the run ID.
  lf report --rounds 1,2
  lf info
)

run_lanforge_workflow
```

## Find your results

Run `lf info` at any time to see everything saved under the run ID, by number: each client set with its numbered ports and device names, each suite with its testcase, client sets, endpoints, and the rounds that ran it, each round with its success percentage and sample CSV, and each report. Add `--json` for the same data as JSON.

| Command | Shows |
| --- | --- |
| `lf info` | Everything below in one view |
| `lf status` | Every step in order: `client set #1`, `suite #2 (udp)`, `round #1`, … with its status |
| `lf clients` | Client set numbers, client numbers, ports, and device names |
| `lf suites` | Suite numbers, testcases, clients, endpoints, and the rounds that ran them |
| `lf discard` | Drops an incomplete step you do not want to retry, so the run can go on. Its folder is kept |

Refer to saved items by number: `--clients 1,2`, `lf run 1,3` or `lf run tcp,ping` (a testcase name works when one suite runs it), `--select 1,2` for clients by position, and `lf report --rounds 1,2`.

The files are under `l3_l4_toolbox_results/workflows/robot-full-001/` or the directory matching your run ID. Each step's folder is named by its number, such as `steps/set-1`, `steps/suite-2`, and `steps/round-1`.

- `runs.csv` maps each round to the testcases, client ports, timestamps, and sample CSVs.
- Each testcase's `cx.json` records the suite number, client sets, and CX names.
- The `report` command writes one overall report on its rounds and prints its path: overall success %, each test's success % per round (chart and table), each client's success % per test, a rounds table with links, each round's full report embedded, and `overall_by_test.csv` / `overall_by_client.csv`. See [The overall report](workflow-commands.md#the-overall-report).

For the same flow with the script, step by step, see [Script example and testcase arguments](script-walkthrough.md). Every command used here, with a quick-reference table and the options explained, is in [Workflow commands, step by step](workflow-commands.md).

## Drive the workflow from Python

`toolbox_workflow.py` runs the same workflow commands from a Python script, on the same run ID folder, numbering, CSVs, and reports. The run ID is the only name: a later script that knows only the run ID finds every client set, suite, and round by number.

Each method takes the workflow command's own options without the dashes: `num=4`, `download="5M"`, `pre_cleanup=True`. A list becomes a comma list. Pass `retry=True` to repeat an interrupted step.

```python
import os
from toolbox_workflow import Workflow

password = os.environ["WIFI_PASSWORD"]
wf = Workflow("robot-full-001", mgr="10.28.3.103")

# Client sets #1 and #2.
wf.available_clients("real")
wf.stations(num=4, radio="1.1.wiphy0", ssid="Robot_Testing", security="wpa2", passwd=password)
wf.connect(names=["lin-16", "vivo23"], ssid="Robot_Testing", security="wpa2", passwd=password)

# Suites #1 tcp, #2 udp, #3 ping on both sets. Their CXs stay stopped until a round runs them.
wf.suite("tcp,udp,ping", clients=[1, 2], upstream="1.1.eth2", upload="1M",
         l3={"tcp": {"download": "5M"}, "udp": {"download": "2M"}})

# Rounds: choose suites by testcase name or number, clients by position.
wf.run("tcp,ping", duration="60s", interval=2)                                     # round #1
wf.run_rounds([
    {"suites": "udp", "delay": 30, "duration": "45s"},                             # round #2
    {"suites": [1, 3], "select": [1, 2], "reset_clients": [2], "reset_count": 2,
     "duration": "90s"},                                                           # round #3
])
wf.report()                                                                        # report #1

# Later, from the run ID alone.
wf = Workflow("robot-full-001")
wf.client_sets()   # number, ports [{number, port, name}], SSID or radio
wf.suites()        # number, test, client sets, ports, endpoints, CX names, rounds that ran it
wf.suite_of("udp") # one suite by number or testcase name
wf.rounds()        # number, suites, ports, passed/failed endpoints, success_pct, CSV paths
wf.info()          # everything, the same data as `workflow info --json`
```

| Method | Workflow command | Returns |
| --- | --- | --- |
| `stations(**options)` | `stations` | The new client set with its number and numbered ports |
| `connect(names=, device_list=, group=, **wifi)` | `connect` | The new client set, configured on the SSID |
| `save_clients(names=, device_list=, group=)` | `clients` | The new client set, Wi-Fi unchanged |
| `create(proto, clients=, device_list=, select=, **traffic)` | `create --proto` | The new suite with its number, endpoints, and CX names |
| `suite("tcp,udp", ...)` | `suite` | The new suites, numbered in that order |
| `run(suites, select=, delay=, start_at=, reset_clients=, **monitor)` | `run` | The new round with passed, failed, `success_pct`, and CSV paths |
| `run_rounds([run options, ...])` | `run` per round | The new rounds |
| `report(rounds)` | `report` | The new report with its rounds and path |
| `info()`, `client_sets()`, `suites()`, `suite_of(ref)`, `rounds()`, `reports()` | `info` (read only) | Saved data as dictionaries with full file paths |

A step that does not finish raises `WorkflowError`. A round that runs but misses its success threshold is a measurement, not an error. It returns normally with its `failed` count.

### Run it as a script

[`examples/workflow_api_example.py`](../examples/workflow_api_example.py) is a ready-to-run script built on these calls. Pass lab values as options and steps as actions:

```bash
export WIFI_PASSWORD='<wifi-password>'

# Everything in one go: existing stations + real laptops, all 9 suites, all 6 combination rounds, report
python3 examples/workflow_api_example.py --run-id asus-002 --mgr 192.168.245.117 --upstream 1.1.eth3 \
  --existing 1.1.sta0000,1.1.sta0001,1.1.sta0002,1.1.sta0003 \
  --real test99-Latitude-5480,user-HP-ProBook-445R-G6,mackbooir02sAir,lanforges-MBP \
  clients suites combinations report

# Step by step under one run ID
python3 examples/workflow_api_example.py --run-id asus-003 --mgr 192.168.245.117 --upstream 1.1.eth3 \
  --stations 4 --radio 1.1.wiphy0 --ssid ASUS_70_GT6 clients
python3 examples/workflow_api_example.py --run-id asus-003 --upstream 1.1.eth3 suites
python3 examples/workflow_api_example.py --run-id asus-003 l3 l4 --duration 60s
python3 examples/workflow_api_example.py --run-id asus-003 ping-reset --reset_clients 1,2
python3 examples/workflow_api_example.py --run-id asus-003 report info
```

| Action | What it does |
| --- | --- |
| `clients` | Client set #1 from `--stations N` (new, on `--ssid`) or `--existing PORTS`, and the next set from `--real NAMES` (`--connect_real` configures them on `--ssid` first). Skipped if the run ID already has client sets. |
| `suites` | Creates whichever of tcp, udp, ping, qos, mcast, http, ftp, tcp6, udp6 the run ID does not have yet, on every client set. |
| `tcp` `udp` `ping` `qos` `mcast` (or `multicast`) `http` `ftp` `tcp6` `udp6` | Single tests. With `--parallel` (the default), all tests named in the call run together as one round. With `--series`, each test gets its own round, in the order given. `--port_reset` port-resets `--reset_clients` during those rounds. `--create_only` only creates the CXs of the named tests, kept stopped, and runs nothing. A missing suite is created first, which needs `--upstream`. |
| `tcp-ping`, `l3`, `l4`, `ping-reset`, `ipv6`, `all` | One round each. `ping-reset` and `all` port-reset `--reset_clients` (positions, default 1) and default to 90 s. |
| `combinations` | All six rounds, one after another. |
| `report`, `info` | The overall report on every completed round, or everything saved under the run ID. |
| `discard` | Drops an incomplete step. Add `--retry` instead to repeat it after fixing the cause. |

Before each step the script prints the workflow command it runs (passwords masked), the same commands as in the sections above. `python3 examples/workflow_api_example.py -h` lists every option.

Named step IDs belong to JSON scenario plans only. A CLI or Python workflow has just the run ID.

[Main Toolbox CLI guide](../cli_guide.html#overview)
