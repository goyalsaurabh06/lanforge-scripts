# Toolbox for LANforge

[Browse the HTML CLI guide](cli_guide.html) to search test cases, look up defaults, and copy commands.

Open the [standalone workflow HTML](workflow_guide.html) for an end-to-end script example from client setup to the overall report, every argument for each testcase, and every workflow command. The [script example](tool_docs/script-walkthrough.md) is also included in the main guide.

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

## Run a suite interactively

```bash
python3 lf_l3_l4_toolbox.py interactive
```

In the terminal, enter a suite number or a comma-separated selection such as `5,11`. The menu shows the name beside each number and also accepts names such as `tcp,ping`. Enter the manager address, choose how to select or create clients, and enter the upstream port or destination when prompted. The prompts show examples and ask again when an input is invalid.

### Client selection menu

| Enter | Action |
| --- | --- |
| `1` | List connected real devices on the selected manager and pick by number. |
| `2` | List connected virtual stations and pick by number. |
| `3` | Pick a radio by number, then enter how many virtual stations to create. |
| `4` | Pick real devices that can be configured remotely and connect them to the test SSID when the suite starts. |
| `5` | Use connected clients and fill every free station slot on the selected radios. |
| `6` | Enter specific port IDs, hostnames, or selectors such as `real` or `virtual`. |
| `7` | Enter existing clients and add a specific number of new virtual stations. |
| `8` | Use saved groups and Wi-Fi profiles. |
| `9` | Go back. |

In a device list, enter a selection such as `1,3-5`, `all` for every listed device, or `back` to choose another client option. The Toolbox reads the lists from the manager and applies Wi-Fi changes or creates stations only after you start the suite.

#### Create clients on a specific radio

Choose **3** to use new virtual stations, or **7** to add them alongside existing clients. The terminal lists each radio's maximum, used, and free station slots. Select a radio by its menu number or enter an exact ID such as `1.1.wiphy0`. Enter the number of new stations to create. The prompt defaults to one station and asks again if the count exceeds the available slots.

You can also enter a resource ID or use `auto` to let the Toolbox allocate stations across available radios. Choose **5** to fill the free slots on the selected radios and test alongside existing connected clients. The plan shows the selected radio and station count before execution. [Station creation CLI options](tool_docs/clients-and-groups.md#find-clients-and-create-stations)

From the Toolbox CLI, set `--radio 1.1.wiphy0` and `--num 2` to create two stations on that radio and run TCP and ping on them. Replace the manager, radio, SSID, passphrase, and upstream port with your lab values. The `--confirm` flag shows the radio allocation before station creation.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --radio 1.1.wiphy0 --num 2 --ssid Testing_wpa2 --security wpa2 \
  --passwd '<Wi-Fi passphrase>' --upstream 1.1.eth2 --duration 30s \
  --confirm --post_cleanup_cx
```

### Review menu

After you enter the inputs, the terminal shows the test plan and its defaults. Use this menu to edit the plan or start the test.

| Enter | Action |
| --- | --- |
| `1` | Change which tests to run. |
| `2` | Change the LANforge manager IP address or hostname. |
| `3` | Change which clients to use, configure, or create. |
| `4` | Change the wired upstream port or ping/Generic destination. |
| `5` | Enter advanced CLI flags for test-specific settings, such as `--l3 "tcp download=5M"`. These flags override guided settings. |
| `6` | Change duration, execution mode, sampling, success threshold, or output. |
| `r` | Start the test with the settings shown. This choice appears once the inputs are valid. |
| `q` | Exit without running the test. |

For CSV collection, choose **6** to change the sampling interval, output path, detailed CSVs, or Wi-Fi messages. Use **5** for advanced collection settings such as `--flush 10`. [CSV data collection](tool_docs/testcase_options/common.md#csv-data-collection) · [Run and client options](tool_docs/testcase_options/common.md#run-and-client-options)

## Run staged traffic from the CLI

Use `workflow --run-id` to pass station, traffic, and timing options directly on the command line. The first command saves the manager. Later commands use the same run ID to find the clients, traffic suites, rounds, and results. The run ID is the only name you choose. Client sets, suites, rounds, and reports are numbered under it in creation order, and later commands refer to them by number. `lf info` shows everything saved under the run ID.

Run this example from the Toolbox directory in zsh. Adjust the manager, SSID, radio, client names, and upstream port for your lab. The prompt saves your Wi-Fi password in a shell variable.

```zsh
read -rs 'wifi_password?Wi-Fi password: '
printf '\n'

lf() { python3 lf_l3_l4_toolbox.py workflow --run-id mixed-001 "$@"; }

# Client set #1: four new virtual stations.
lf --mgr 192.168.245.117 stations --num 4 --radio 1.1.wiphy0 \
  --ssid Testing_wpa2 --security wpa2 --passwd "$wifi_password"

# Client set #2: two already connected devices.
lf clients --names lin-16,vivo23

# List client set numbers and the ports in each set.
lf clients

# Create TCP and UDP suites on both client sets.
lf suite tcp,udp --clients 1,2 --upstream 1.1.eth2 --upload 1M \
  --l3 "tcp download=5M" --l3 "udp download=2M"

# List suite numbers and see which suites have completed a round.
lf suites

# Run only TCP for 60 seconds.
lf run tcp --duration 60s --interval 2

# Run only UDP, starting 30 seconds after the preceding round finishes.
lf run udp --delay 30 --duration 45s --interval 1

# When the combinations are complete, generate the report.
lf report
```

The workflow's `suite tcp,udp` command creates and saves traffic without starting it. Pass common traffic settings such as `--upload` or `--download` once. Use `--l3` or `--l4` to supply settings for individual suites. Pass duration and sampling options to `run`.

Use `lf run tcp,udp` to start both saved suites, or `lf run --suites 1,2` to select them by number. With no suite selection, `run` starts all saved suites. Suite numbers start at 1 for each run ID and follow creation order. List them with `lf suites`. The **Completed rounds** column shows which rounds sampled each suite.

Use `lf info` to see everything saved under the run ID, or `lf status` for every step in order. Client sets, suites, rounds, and reports are numbered in the order they are created. `lf clients` lists each set number with its numbered ports and device names. Use `--clients 1,2` to select the sets, `lf run 1,3` or `lf run tcp,ping` to select suites, and `lf report --rounds 1,2` to select rounds. CLI workflows take no step IDs. Named step IDs exist only in JSON scenario plans.

With neither `--device_list` nor `--clients`, `suite` uses all saved client sets for the run ID. Use `--select 1,2` or exact port IDs to narrow the clients for a suite or a round. [Select existing virtual stations](tool_docs/clients-and-groups.md#select-virtual-stations) · [Use a saved group in a workflow](tool_docs/clients-and-groups.md#use-a-saved-group-in-a-workflow)

Set `--start-at` to an ISO 8601 timestamp with a timezone offset for an absolute start. The command stays open while it waits. Add more `create` or `run` commands as needed. Use `lf report --rounds 1,2` to report on selected rounds.

Find `runs.csv` and the individual round artifacts under `toolbox_results/workflows/mixed-001/`. Each station set's `clients.json` records its run ID, set number, and numbered ports. Each suite's `cx.json` records its run ID, suite number, endpoint names, and any saved client sets it used. The CSV lists the numbers of the suites each round ran in the `suite_numbers` column.

The report command prints the path to its HTML index. To retry an incomplete step after reviewing its artifacts, repeat its options with `lf --retry` before the stage name. If a multi-suite setup stops partway through, retry the incomplete suite by itself, then create any remaining suites. To give up on an incomplete step instead, run `lf discard`. It removes that step from the run ID, frees its number, and keeps its folder.

### Discover and configure workflow clients

Query the manager for real and virtual clients, then use the names or ports shown in the inventory. Supply the manager to the first setup command for a new run ID.

```zsh
lf() { python3 lf_l3_l4_toolbox.py workflow --run-id robot-002 "$@"; }

lf --mgr 10.28.3.103 clients --available
lf --mgr 10.28.3.103 clients --available --device_list real

read -rs 'wifi_password?Wi-Fi password: '
printf '\n'

# Configure a real client and an existing virtual station.
lf --mgr 10.28.3.103 connect --names lin-16,1.1.sta0000 \
  --ssid Robot_Testing --security wpa2 --passwd "$wifi_password" --timeout 120

# See the saved client set (#1) and create CXs for it.
lf clients
lf suite tcp,ping --clients 1 --upstream 1.1.eth2
```

You can select devices for `connect` by exact names with `--names`, by LANforge selectors with `--device_list`, or by saved group with `--group`. For Android devices using WE-CAN, use `--server_ip` when the phone needs a different reachable address for the LANforge manager.

Add `--precleanup` (or `--pre_cleanup`) to `connect` to remove the CXs and traffic endpoints attached to the selected ports before configuring Wi-Fi. Use it before creating the new suites. Add the same flag to `stations --radio 1.1.wiphy0 --confirm` to replace existing virtual stations and their traffic on that radio.

### Create CXs and run by testcase name

Use a fresh run ID, `cx-demo-001`. Replace the manager, two connected station ports, and upstream port with your lab values. The `suite` command below creates six CXs in total and leaves them stopped.

| Suite number | Testcase | Traffic | Expected CXs | Round |
| --- | --- | --- | --- | --- |
| 1 | `tcp` | TCP at 5 Mbps down and 1 Mbps up per station | 2 | #1 |
| 2 | `udp` | UDP at 2 Mbps down and 1 Mbps up per station | 2 | #2 |
| 3 | `ping` | Ping to the upstream port's IP | 2 | #1 |

```bash
lfcx() { python3 lf_l3_l4_toolbox.py workflow --run-id cx-demo-001 "$@"; }

# Create TCP, UDP, and ping CXs on the two existing stations.
lfcx --mgr 10.28.3.103 suite tcp,udp,ping \
  --device_list 1.1.sta0000,1.1.sta0001 --upstream 1.1.eth2 --upload 1M \
  --l3 'tcp download=5M' --l3 'udp download=2M'

# Check the saved suites before starting traffic.
lfcx suites

# Start TCP and ping by testcase name.
lfcx run tcp,ping --duration 60s --interval 2

# Start UDP 30 seconds after the first round finishes.
lfcx run udp --delay 30 --duration 45s --interval 1

# Check which suites ran in each round and generate one report.
lfcx suites
lfcx report
```

A testcase name selects a suite when only one saved suite runs that testcase. If there are several TCP suites, `lfcx suites` lists their numbers. Select the one you want by number.

Under `toolbox_results/workflows/cx-demo-001/`, each suite's `cx.json` lists the exact CX names and their client ports. For example, find suite #1 (TCP) under `steps/suite-1/attempt-1/cx.json`. `lfcx info` prints every path. The `runs.csv` index maps each round to the suites it started and to its sample CSV.

### Run other suites in a workflow

These examples use the `lf` function above. Use `lf clients` to find your client set number and `lf suites` to find the suite numbers before running a round.

**QoS, multicast, and ping**

```bash
lf suite qos --clients 1 --upstream 1.1.eth2 \
  --tos VO,VI,BE,BK --download 2M --upload 500K
lf suite mcast --clients 1 --upstream 1.1.eth2 \
  --mcast_group 224.9.9.9 --mcast_rate 1M
lf suite ping --clients 1 --upstream 1.1.eth2
lf run qos,mcast,ping --duration 60s --interval 2
```

**HTTP and FTP with different request rates**

```bash
lf suite http,ftp --clients 1 --upstream 1.1.eth2 \
  --l4 "http url_rate=120" --l4 "ftp url_rate=60"
lf run http,ftp --duration 60s --interval 2
```

**TCP and UDP over IPv6**

Use clients and an upstream port with IPv6 connectivity.

```bash
lf suite tcp6,udp6 --clients 1 --upstream 1.1.eth2 --download 5M --upload 1M
lf run tcp6,udp6 --duration 60s --interval 2
```

**Browser and video on an Android client**

Use the connected Android device's name in `--device_list`. Run browser and video in separate rounds when they share a device.

```bash
lf suite browser,video --device_list vivo23 --upstream 1.1.eth2
lf run browser --duration 60s
lf run video --delay 30 --duration 60s
```

## Run a staged JSON scenario

A scenario saves client ports and traffic profiles as cross-connects (CXs). Later rounds reuse them by step ID. Each round writes its own samples, summary CSV, and log. The output folder holds the scenario checkpoint and a `runs.csv` index for all completed rounds under one run ID.

Start with the [example scenario](examples/staged-scenario.json). It creates two virtual stations, pauses for an optional AP change, runs TCP on both stations, runs UDP on the second station, and builds the final report. Set the manager, radio, SSID, and upstream port for your lab. The example reads the Wi-Fi password from the `TOOLBOX_WIFI_PASSWORD` environment variable.

```bash
python3 lf_l3_l4_toolbox.py scenario examples/staged-scenario.json --output ./results/staged-test
```

Run the same command again to resume from the first unfinished step. Use the same output folder to reuse `scenario_state.json`.

| Option | Action |
| --- | --- |
| `--status` | List completed and pending steps. |
| `--next` | Run only the next unfinished step. Use this to make environment changes or edit future steps between runs. |
| `--step ID` | Run the named step when it is next in the plan. |
| `--through ID` | Resume through the named step, then stop. Manual pauses and reports still take effect. |
| `--step ID --ack` | Acknowledge the next manual pause without an interactive prompt. |
| `--retry` | Retry an incomplete step in a new attempt folder. Check its previous output and any partially created stations or CXs first. |
| `--run-id ID` | Name the scenario in its CSV index and reports. By default, the output directory name becomes the run ID. Use a separate output directory for each run ID. |

```bash
python3 lf_l3_l4_toolbox.py scenario examples/staged-scenario.json --output ./results/staged-test --status
python3 lf_l3_l4_toolbox.py scenario examples/staged-scenario.json --output ./results/staged-test --next
```

### Mixed traffic with ping and port resets

The [mixed-traffic scenario](examples/mixed-traffic-scenario.json) selects the laptop `lin-16` and Android phone `vivo23` by name, configures them on the test SSID, then creates four virtual stations. Replace the names, manager, SSID, and upstream port with your lab values. Set `--server_ip` to an address the Android phone can reach from the test network. If both devices are already on the right SSID, remove the `configure` object to save their existing port IDs.

Set `TOOLBOX_WIFI_PASSWORD` in the terminal before running the example. Both Wi-Fi steps use `"--passwd", {"password_env": "TOOLBOX_WIFI_PASSWORD"}` in their `args` arrays to read it when needed.

The station step uses `"--radio", "ask"`. Choose a radio by its list number or its LANforge ID. The list shows free slots and the driver or chipset name for reference, such as MT7996 or BE200 if the manager reports it. To run without that prompt, replace `"ask"` with an exact radio ID such as `"1.1.wiphy0"`.

| Round | Tests and clients |
| --- | --- |
| `mixed-traffic-with-ping` | Runs TCP and ping on all six clients for 60 seconds. UDP and multicast run on the four virtual stations, QoS runs on stations 1 and 2, FTP runs on stations 3 and 4, and HTTP runs on the named real devices. |
| `traffic-with-port-resets` | Reuses TCP, UDP, and ping on stations 1 and 2 for 90 seconds. It schedules two resets of station 2 while the traffic runs. |

```bash
python3 lf_l3_l4_toolbox.py scenario examples/mixed-traffic-scenario.json --output ./results/mixed-traffic
```

Each round writes its own `samples.csv` and `samples_summary.csv`. The reset round also writes `samples_port_reset.csv`, with reconnect results for each recorded attempt. The final report links to both rounds and their CSVs.

#### Mixed traffic using a saved Wi-Fi profile

The profile example uses the saved `mixed-wifi` Wi-Fi profile for four new virtual stations and the existing `lin-16` and `vivo23` devices. To use an existing `mixed-real` group, comment out `names` and uncomment `group` in the `named-real-clients` step. Remove that step's `configure` block if those devices are already connected. [Profile example](examples/mixed-traffic-profile-scenario.jsonc)

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 profiles --save \
  --profile 'mixed-wifi ssid=Testing_wpa2 security=wpa2 passwd="<Wi-Fi passphrase>"'

plan=examples/mixed-traffic-profile-scenario.jsonc
output=./results/mixed-001

# Create the virtual stations with the plan's Wi-Fi settings.
python3 lf_l3_l4_toolbox.py scenario "$plan" --output "$output" --run-id mixed-001 --step clients

# Save the existing clients and create all seven traffic profiles.
python3 lf_l3_l4_toolbox.py scenario "$plan" --output "$output" --through ping-cx

# Run all seven profiles, then wait 30 seconds and run TCP, UDP, and ping with port resets.
python3 lf_l3_l4_toolbox.py scenario "$plan" --output "$output"

# When the last combination is complete, generate the HTML reports and combined CSV.
python3 lf_l3_l4_toolbox.py scenario "$plan" --output "$output" --step final-report
```

When the QoS step displays the available stations, enter `1,2` to select the first two by number. Use `"select": [1, 2]` in the JSON to make the same selection automatically every time. [Create and use groups and profiles](tool_docs/clients-and-groups.md#save-a-group-and-a-wi-fi-profile)

To run just one round, use `--step` with the next run step ID. Add more `create` or `run` steps before the pending `final-report` step, then resume with the same output directory. Each new round needs a unique step ID. The final report includes all completed rounds unless you specify `runs`.

The updated profile example starts with virtual stations and demonstrates a 30-second delay. Use a new output directory for this example, or resume an existing checkpoint with its original completed steps in the original order.

Read `$output/runs.csv` between rounds. Each row records the shared run ID, round ID, profile IDs, profile-to-endpoint mapping, client ports, timestamps in UTC, and paths to the round's CSVs relative to the output directory. The report writes its combined summary under `steps/final-report/attempt-1/`.

### Write a scenario

Use `.jsonc` for plans with comments so editors can recognize them as JSON with Comments. The Toolbox supports `//` comments on their own lines.

Give each step a unique `id` and an `action`. List the steps in execution order. Use the same arguments you would pass to the corresponding Toolbox command in the step's `args` array. References such as `"clients": "clients"` or `"cx": ["tcp-cx"]` point to the IDs of earlier steps.

| Action | Inputs and saved outputs |
| --- | --- |
| `stations` | Use `stations` arguments such as `--num`, `--radio`, `--ssid`, and `--security`. In a scenario, `--radio ask` opens the radio picker. Use `profile` to load saved Wi-Fi settings or a `password_env` reference to read a password from the environment. Saves the port IDs and radio selection in `clients.json`. |
| `clients` | Capture an exact set of existing devices with `names`, a saved `group`, or a selector such as `"select": "real"`. Add `configure` with a saved `profile` or explicit `connect` options to join the selected real devices to Wi-Fi before saving their ports in `clients.json`. |
| `pause` | Show an optional `message` and wait for the operator. Insert it between any steps or omit it. Combined execution pauses at this step in a terminal and leaves it pending when no terminal is available. |
| `create` | Reference one or more earlier client steps with `clients`. Use `create` arguments such as `--proto`, `--upstream`, and `--download`. Saves endpoint names, CX names, and traffic targets in `cx.json`. |
| `run` | Set `"cx": "all"` or list earlier `create` step IDs. Use `test` arguments such as `--duration`, `--interval`, and `--pass_pct`. Add `delay` or `start_at` to schedule the round, and `port_reset` to reset selected clients while traffic runs. |
| `report` | List earlier round IDs in `runs` or omit it to include all completed rounds. Use `"manual": true` to wait for `--step ID`. Generates each round's HTML report and an index with a combined summary CSV. |

The schedule controls the earliest start of a round. Set `"delay": 30` to start at least 30 seconds after the preceding step finishes, or set `"start_at": "2026-12-14T15:00:00+05:30"` for an absolute start with a timezone offset. Use one of these fields per round. Keep the scenario process running while it waits. Resuming after the scheduled time starts the pending round immediately. Rounds run in plan order and finish before the next round begins.

Profiles with different settings for the same Layer 4 test run in separate rounds. Browser and video also need separate rounds when they share an Android client.

On a `create` or `run` step, use `"select": "all"` (the default), `"select": [1, 3]` for positions in the saved client list, `"select": ["1.1.sta0000"]` for exact ports, or `"select": "ask"` to pick at the terminal. Edit unfinished steps to change the selection, test, or duration between runs. Reuse an existing CX set if you want to run the same traffic again. The Toolbox keeps the stations and stopped CXs available for later steps.

Use `group_file` or `profile_file` to load a different CSV from the Toolbox defaults. Explicit Wi-Fi values in `args` override the saved profile's values, and `password_env` overrides the password. To target a specific AP radio, include `--bssid` in `args`.

With `configure`, the step waits for each selected real device to get an IP on the requested SSID before saving the group. Android configuration uses ADB, clears saved Wi-Fi profiles, and restarts WE-CAN. [Real-device configuration and Enterprise options](tool_docs/clients-and-groups.md#configure-real-devices-by-name)

When you add `port_reset`, specify `select` using the run's selected clients. For example, `"port_reset": {"select": [2], "count": 2, "interval": 15, "timeout": 20}` resets the second client in that run. The interval and reconnect timeout are in seconds. If omitted, the defaults are five attempts, a 10-second interval, and a 60-second reconnect timeout. The run only starts reset attempts within its time limit.

Scenario runs support TCP, UDP, IPv6 traffic, QoS, multicast, HTTP, FTP, Android browser/video, ping, and port reset during traffic. Use the standard `suite` command for Generic commands or standalone port resets. Failed verdicts are recorded and combined execution continues into reporting. Execution errors leave the step pending for review.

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

## Choose where results are saved

By default, the Toolbox creates a timestamped folder under `toolbox_results/` in the Toolbox directory. For the first-test command, the folder is named `<YYYY-MM-DD_HH-MM-SS>_suite_tcp-ping` and the samples go to `tcp-ping_parallel.csv`.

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

This example saves `samples.csv`, `samples_summary.csv`, `samples.log`, and `report.html` under `./results/tcp-ping-01/` when the run completes with data. [CSV data collection](tool_docs/testcase_options/common.md#csv-data-collection) · [Rebuild a report from saved CSVs](tool_docs/testcase_options/common.md#rebuild-a-report-from-saved-csvs) · [Full list of result files](tool_docs/testcase_options/common.md#expected-outputs)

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
