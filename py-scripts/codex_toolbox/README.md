# Toolbox for LANforge

[Browse the HTML CLI guide](cli_guide.html) to search test cases, look up defaults, and copy commands.

## Setup for your first test

From the `lanforge-scripts` repository root, open a shell and change to the Toolbox directory.

```bash
cd py-scripts/codex_toolbox
```

Use the manager IP for the LANforge system you want to test. These examples use `192.168.245.117`. List the clients on your manager and look for a client on the test SSID with an IP address. Copy its full ID from the `port` column.

```bash
python3 lf_create_station.py --mgr 192.168.245.117 list --device_list all
```

If you need a new client, check the available radio slots and create one virtual station. This example uses a WPA2-Personal SSID. Substitute your test SSID and passphrase. With `--radio auto`, the Toolbox chooses a radio with capacity, and `--confirm` shows the allocation before creating the station.

```bash
python3 lf_create_station.py --mgr 192.168.245.117 radios

python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 stations \
  --num 1 --radio auto --ssid Testing_wpa2 --security wpa2 \
  --passwd '<Wi-Fi passphrase>' --confirm
```

Run the list command again. Find the new `sta` entry on your SSID, verify that it has an IP address, and copy its full port ID. [Station creation options](tool_docs/clients-and-groups.md#find-clients-and-create-stations) · [Configure real devices](tool_docs/clients-and-groups.md#configure-real-devices-by-name) · [Enterprise Wi-Fi](tool_docs/clients-and-groups.md#configure-enterprise-wi-fi)

## Run your first test

Use the client port ID from [Setup for your first test](#setup-for-your-first-test) in `--device_list`. Replace the example port `1.1.open0` and wired upstream port `1.1.eth2` with the ports on your manager.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

The terminal prints the CSV path on its `Results:` line and the HTML path on its `report:` line when the report is generated. Open the report to see TCP throughput against the configured rates, plus ping reply percentage and latency. [Expected outputs and result files](tool_docs/testcase_options/common.md#expected-outputs)

## Choose where results are saved

By default, the Toolbox creates a timestamped folder under `l3_l4_toolbox_results/` in the Toolbox directory. For the first-test command, the folder is named `<YYYY-MM-DD_HH-MM-SS>_suite_tcp-ping` and the samples go to `l3_l4_suite_tcp-ping_parallel.csv`.

| Output option | Where the files are saved |
| --- | --- |
| Omit `--csv` | The Toolbox chooses the CSV filename and timestamped folder. |
| `--csv samples.csv` | The Toolbox saves `samples.csv` in its timestamped folder. |
| `--csv ./results/tcp-ping-01/samples.csv` | The Toolbox saves the CSV at that path, relative to your working directory. You can also give an absolute path. The Toolbox creates the parent directories as needed. |

For `suite`, `run`, and `roam`, the Toolbox automatically writes `report.html` in the same folder when it has reportable data. Use `--no_report` to skip HTML generation or `--no_detailed_csv` to skip the per-test and per-client sample CSVs. Use a separate folder for each run when choosing your own path so each run gets its own `report.html`.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s --post_cleanup_cx \
  --csv ./results/tcp-ping-01/samples.csv
```

This example saves `samples.csv`, `samples_summary.csv`, `samples.log`, and `report.html` under `./results/tcp-ping-01/` when the run completes with data. [Full list of result files](tool_docs/testcase_options/common.md#expected-outputs)

## Choose and configure clients

| Task | CLI options and examples |
| --- | --- |
| Test existing clients on their current Wi-Fi | Use `--device_list` with a port ID, hostname, or selector such as `all`. [Run your first test](#run-your-first-test) |
| Move existing clients to a test SSID | Use `--device_list … --connect --ssid …` with the network's security settings. [Configure existing clients](tool_docs/clients-and-groups.md#configure-existing-clients) |
| Fill the available station slots | Use `--num max --device_list all` to add virtual stations and test them alongside connected clients. [Run at maximum client count](tool_docs/clients-and-groups.md#run-at-maximum-client-count) |
| Replace existing virtual stations with all-new stations | Use `--pre_cleanup --num max` with `--device_list` omitted. This deletes the manager's existing virtual stations and traffic endpoints before creating new stations. [Replace virtual stations](tool_docs/clients-and-groups.md#replace-virtual-stations) |
| Configure real laptops and Android phones | Select laptops by hostname and Android phones by Interop name or ADB serial. [Configure real devices](tool_docs/clients-and-groups.md#configure-real-devices-by-name) · [Enterprise Wi-Fi](tool_docs/clients-and-groups.md#configure-enterprise-wi-fi) |
| Create and use groups and profiles | Save clients with `groups` and Wi-Fi settings with `profiles`. Run a suite with `--group_name` and `--profile_name`. [Create a group](tool_docs/clients-and-groups.md#create-a-group) · [Create a Wi-Fi profile](tool_docs/clients-and-groups.md#create-a-wi-fi-profile) · [Use both in a suite](tool_docs/clients-and-groups.md#use-a-saved-group-and-profile) |

## Pick a workflow

| Task | Command | Examples |
| --- | --- | --- |
| Look up options for a test case | `suite TEST` | [Test case CLI options](tool_docs/testcase_options/README.md) |
| Run several test cases in parallel or in series | `suite tcp,ping` | [Combined CLI examples](tool_docs/testcases.md) |
| Assign different tests to each group | `suite --group_name … --group_tests …` | [Run different tests per group](tool_docs/clients-and-groups.md#run-different-tests-per-group) |
| Run the same tests at several dB levels | `suite udp --atten_steps 20,40,60` | [Attenuation](tool_docs/attenuation.md#run-tests-at-each-db-level) |
| Fade between APs while traffic runs | `roam attenuators --hop …` | [Attenuator roaming](tool_docs/attenuation.md#roam-between-aps) |
| Drive a robot through waypoints while traffic runs | `roam robot --robot_ip … --waypoints …` | [Robot roaming](tool_docs/robot.md) |
| Set up named clients and run a Test House workflow | `suite --atten_steps …`, `roam attenuators`, `roam robot` | [Test House examples](tool_docs/test-house.md) |

## Suite plans

A *plan* describes one run before it starts. It identifies the LANforge unit, selected tests, clients, duration, and any changes the run makes to the lab.

### Test Suite Plan

A **Test Suite Plan** specifies which tests to run on existing clients, newly created virtual stations, or both. Use `--num max` to fill available radio slots while preserving existing stations by default.

### Station Replacement Plan

A **Station Replacement Plan** adds a *pre-run cleanup* phase to the test suite. With `--pre_cleanup` and `--num max`, and with `--device_list` omitted, the toolbox deletes all existing virtual stations and traffic endpoints on the selected unit, fills the available radio slots, and tests the new stations that connect. If you supply `--device_list`, cleanup protects the virtual stations it selects and the suite includes the selected clients.

### Approval in chat and at the CLI

In Candela Assist, the chat shows a preview of the plan. Reply “Run it” to approve it, or request changes and review the updated plan. Approval of a Station Replacement Plan covers the deletion, station creation, and tests together.

At the CLI, executing `suite` starts the run. The `--confirm` option prompts for the radio allocation before station creation. If you also pass `--pre_cleanup`, cleanup runs before that prompt.

## Common options

- `--device_list` — Select clients by port, SSID, or a selector such as `all`, `virtual`, `real`, or `android`. Separate multiple selectors with commas.
- `--upstream` — Specify the wired server-side port, such as `1.1.eth2`.
- `--duration` — Set the run time for a stationary suite, such as `30s` or `5m`.
- `--execution` — `parallel` runs tests together by default. `series` gives each test its own round or roam sweep.
- `--interval`, `--pass_pct` — Set the sampling interval in seconds and the success threshold as a percentage.
- `--post_cleanup_cx` — Remove the run's traffic endpoints.
- `--csv`, `--no_detailed_csv` — Set the CSV filename or write only the combined CSVs.

For manual traffic control, create an endpoint and use `list` to find its name.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 create --proto udp \
  --device_list 1.1.open0 --upstream 1.1.eth2
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 list
```

Pass endpoint names to `start`, `monitor`, `test`, `stop`, or `delete`. These commands target all endpoints when you omit the names.

## Command help

```bash
python3 lf_l3_l4_toolbox.py --help
python3 lf_l3_l4_toolbox.py suite --help
python3 lf_l3_l4_toolbox.py roam robot --help
python3 tools/toolbox_check.py
```

[Full CLI and Python reference](lf_l3_l4_toolbox_CLI.md)
