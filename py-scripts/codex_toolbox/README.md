# Codex Toolbox for LANforge

## Run your first test

From the `lanforge-scripts` repository root, open a shell and substitute your manager address, wired upstream port, and Wi-Fi client port. The client must be connected and have an IP address.

```bash
cd py-scripts/codex_toolbox
mgr=192.0.2.20
upstream=1.1.eth2
client=1.1.sta0000

python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp,ping \
  --device_list "$client" --upstream "$upstream" --duration 30s --post_cleanup_cx
```

The command prints the results directory. Open `report.html` to view the results, or use the CSV files and log in the same directory.

## Pick a workflow

| Task | Command | Examples |
| --- | --- | --- |
| Look up options for a test case | `suite TEST` | [Test case CLI options](tool_docs/testcase_options/README.md) |
| Run several test cases in parallel or in series | `suite tcp,ping` | [Combined CLI examples](tool_docs/testcases.md) |
| Select clients, create stations, or run different tests per group | `stations`, `groups`, `suite --group_name …` | [Clients and groups](tool_docs/clients-and-groups.md) |
| Run the same tests at several dB levels | `suite udp --atten_steps 20,40,60` | [Attenuation](tool_docs/attenuation.md#run-tests-at-each-db-level) |
| Fade between APs while traffic runs | `roam attenuators --hop …` | [Attenuator roaming](tool_docs/attenuation.md#roam-between-aps) |
| Drive a robot through waypoints while traffic runs | `roam robot --robot_ip … --waypoints …` | [Robot roaming](tool_docs/robot.md) |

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
python3 lf_l3_l4_toolbox.py --mgr "$mgr" create --proto udp \
  --device_list "$client" --upstream "$upstream"
python3 lf_l3_l4_toolbox.py --mgr "$mgr" list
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
