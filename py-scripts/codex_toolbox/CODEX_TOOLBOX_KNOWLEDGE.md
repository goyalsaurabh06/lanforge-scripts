# Codex LANforge Toolbox Knowledge and Agent Handoff

Last updated 2026-12-14 in Asia/Kolkata.

This file is the durable context for any developer or coding agent continuing work on the Codex LANforge Toolbox. Read this file first, then inspect the source and the CLI reference before changing behavior.

The active checkout is `/Users/mac/Projects/sg/lanforge-scripts`. The toolbox lives in `py-scripts/codex_toolbox`
and uses the LANforge dependencies in that checkout. Historical run artifacts cited below are in the previous
checkout at `/Users/mac/Projects/lanforge-scripts/py-scripts/codex_toolbox/toolbox_results`.

## Scope and non-negotiable requirements

- Work only in `py-scripts/codex_toolbox` unless the user explicitly asks to change the original toolbox.
- The original `py-scripts/toolbox` directory is the backup/reference copy. Do not synchronize changes into it automatically.
- Keep the implementation verbose, modular, and easy for an end user to follow.
- Prefer simple loops and direct control flow over compressed expressions or deeply nested helper calls.
- Keep reusable functions small and clearly named.
- Keep commented function-call examples in the source and user-facing command examples in the CLI guide.
- Virtual client names should use the short generic `sta` prefix.
- `--prefix` defaults to `sta`, `--radio` defaults to dynamic `auto`, and `--start` defaults to `auto`. Automatic
  numbering starts from zero internally and selects the first unused station numbers on each resource.
- `--execution` defaults to `parallel`, `--workers` defaults to dynamic `auto`, detailed CSV output is enabled by
  default, and station plans are accepted automatically. Use `--no_detailed_csv` for combined CSV only and
  `--confirm` to request an interactive station-plan prompt.
- `--csv` is optional. When omitted, the toolbox generates a readable filename from the command, suites, and
  execution mode inside the already timestamped result folder. An explicit filename or path still overrides it.
- `--num max` fills every currently free slot on the radios selected by `--radio`. It must preserve stations that
  already occupy radio slots.
- When `--num max` finds no free slots, station creation returns an empty list and the run continues with existing
  clients selected by `--device_list`. This is expected behavior, not an error.
- Real clients should be displayed with Resource Manager device names when those names are available. Raw LANforge ports such as `1.10.wlan0` remain the stable internal identifiers.
- All supported suites must work with virtual clients, real clients, or a mixture selected by `--device_list`.
- Reports display success percentages instead of PASS/FAIL words. Internal boolean verdicts remain available for automation, logs, CSV grouping, and exit status.

## Important files

| File | Responsibility |
| --- | --- |
| `lf_l3_l4_toolbox.py` | Main CLI, client selection, station setup, endpoint creation, traffic control, port reset, monitoring, orchestration, and cleanup |
| `toolbox_interactive.py` | Numbered terminal suite selection and client setup, input validation, and review of editable defaults before handing off to the standard suite runner |
| `toolbox_scenario.py` | Resumable CLI workflows and JSON steps for saving station and CX IDs, scheduling traffic rounds, indexing their CSVs by run ID, and generating per-round and combined reports |
| `toolbox_workflow.py` | Python API for the workflow: `Workflow(run_id)` creates numbered client sets, suites and rounds through `run_workflow` and reads everything back from the run ID (`workflow_info`); `examples/workflow_api_example.py` triggers scenarios on them |
| `lf_l3_l4_monitor.py` | Common monitoring helpers and LANforge query/CSV collection logic |
| `lf_l3_l4_report.py` | Summary calculations, CSV output, HTML graphs, expandable client tables, labels, and percentages |
| `lf_l3_l4_suites.py` | Importable Python API with one function per suite and wrappers for toolbox/station operations |
| `lf_l3_l4_decorators.py` | Reusable synchronous Python decorators for suite, endpoint creation, start, stop, and monitor |
| `lf_create_station.py` | Station, group, profile, DUT, Resource Manager, and client naming support |
| `toolbox_roaming_standalone.py` | Robot and attenuator roaming while traffic is active |
| `lf_l3_l4_toolbox_CLI.md` | Full CLI reference and runnable examples |
| `cli_guide.html` and `workflow_guide.html` | Generated offline HTML guides. Both include the script example and testcase arguments (`tool_docs/script-walkthrough.md`) and the step-by-step command page `tool_docs/workflow-commands.md` (quick reference, every workflow command with options, the runnable script, example results). |
| `tools/toolbox_check.py` | Offline regression and import checks |
| `tools/gen_suites_docs.py` | Generates or refreshes suite API documentation from the CLI parser |
| `toolbox_results/` | Local test artifacts, CSVs, logs, summaries, run metadata, and HTML reports |

Scenario plans accept full-line `//` comments. Comments are ignored before parsing and do not affect step fingerprints.

The CLI-first entry point is `workflow --run-id ID`. Its stages use the normal station, traffic, and monitor arguments.
The saved manager and outputs live under `toolbox_results/workflows/ID/`. It uses the same stage executor,
output locking, and CSV and report functions as the JSON scenario. Steps are numbered, not named (see below).
On a retry, the caller supplies the options again. Raw CLI arguments, including Wi-Fi passwords, are not serialized
in workflow checkpoints.

**One name per CLI workflow (user requirement, 2026-12-14).** Without a JSON plan, the run ID is the only name the
user gives. Workflow commands take no `--id` (and `run` has no `--profiles`). Each kind of step is numbered 1-based
in checkpoint order: client sets (`stations`, `connect`, `clients`), suites (`create`, `suite`), rounds (`run`), and
reports. The checkpoint key is generated as `set-N`, `suite-N`, `round-N`, or `report-N` (`WORKFLOW_KINDS`,
`workflow_id()`), and the step folder uses the same key. Users refer to saved items by number only: `--clients 1,2`,
`run 1,3` (or a testcase name when exactly one suite runs it), `--select`/`--reset_clients` by client position, and
`report --rounds 1,2`. `workflow_number_refs()` and `workflow_suite_refs()` also accept an exact saved key, so runs
saved before numbering, with names such as `tcp-ping`, still resolve. Named step IDs exist only in JSON scenario
plans. Do not reintroduce user-chosen step names in the CLI or Python workflow.

`workflow info [--json]` (`workflow_info()` / `print_workflow_info()`) shows everything mapped from the run ID:
client sets with numbered ports and device names, suites with testcase, client-set numbers, endpoints, CX names,
upstream, and the rounds that ran them, rounds with suite numbers, passed/failed endpoints, success percentage, and
CSV paths, reports with their round numbers, and any incomplete step. `status` lists steps by label (`client set #1`,
`suite #2 (udp)`, `round #1`), `suites` and `clients` list by number, and finished steps print the same labels.
`workflow discard` drops the incomplete step (for example an Android that never came back) so later steps are
not blocked. Its number is reused and its `steps/<key>` folder is kept. New virtual stations are saved with short `sta` names. A report result records its round keys in `runs`.
**Example script testcase settings (2026-12-14, user requirement: documentation shows Python script examples only).**
`examples/workflow_api_example.py` takes `--l3`/`--l4 'TEST key=value ...'` (`overrides()`: shlex-split, values
re-quoted so a `url` with spaces stays one value; merged over `L3_SETTINGS`/`L4_SETTINGS` for that test),
`PASS_THROUGH` options (`--ping_dest`, `--ping_interval`, `--mcast_group`, `--mcast_port`, `--multicast_tos`,
`--file_size`), `--clients` (client sets for new suites), `--again` (create saved tests again as new suites; the
round runs them by number), `--password`, round options `--select` and `--pass_pct`, and the `run` action with
`--suites NUMBERS`. `tool_docs/script-walkthrough.md` has the lab-002 end-to-end example and every argument per
testcase with script commands only; do not add `lf …` or toolbox CLI examples there.
`--run-id` is optional in the example script (`choose_run_id()`): given, it is used; otherwise `clients` (without
`--retry`) starts `run-YYYYMMDD-HHMMSS`, and any other call uses `workflows/.latest_run_id` (written on every call),
falling back to the newest `scenario_state.json`. The workflow CLI itself still requires `--run-id`.

**Step script with name files (2026-12-14).** `examples/toolbox_steps.py` runs one step per call (`create_stations`,
`create_cx`, `start_cx`, `monitor`, `stop_cx`, `del_cx`, `del_stations`) on the toolbox functions (`create_station`,
`target_ports` + `create_traffic`, `start/stop/delete_traffic`, `monitor`, `lf_create_station.delete_traffic` +
`delete_stations`). `--out_file` saves names one per line; `--stations` / `--cx` take names, `@file`, or both.
Unknown options of `create_cx` / `monitor` / `create_stations` pass to the toolbox command. `--replace` deletes the
stations the previous `--out_file` listed (exact names, never radio-wide pre-cleanup); `del_stations` refuses
non-virtual ports. No run ID or state. Docs: `tool_docs/toolbox-steps.md` (script examples only).

**Overall report (2026-12-14).** `Scenario.report()` builds each round's report, then
`lf_l3_l4_report.write_overall()` writes one `report.html` for all its rounds plus `overall_by_test.csv` and
`overall_by_client.csv` (`overall_tables()`: long form from each round's per-client summary rows, so endpoint
and port-reset verdicts each count once and the total matches the rounds' passed/failed). `build_overall()` shows
overall success, a per-test dumbbell chart and table per round, a per-client table with device names (the
multicast sender from `mcast-tx` endpoints is labelled and not counted as a client), a rounds table with suite
numbers, local start time and links, and each round's full report embedded (`report_frames()`, with a `<base>`
so its links resolve). The chart and switch script `SWITCH_JS` is shared with the attenuation comparison page,
which uses `level_frames()` on `report_frames()`. Rounds are labelled `Round #N` (`Scenario.round_label()`).
Workflow CSVs include the suite numbers for the endpoints sampled in each round. `clients.json` stores the set
number and ports (no `port_numbers`: positions are
computed from the saved port order when needed), and `cx.json` stores the run ID, suite number, and the client sets that supplied its ports.

`workflow clients --available` queries the real and virtual client inventory without writing a checkpoint.
`workflow connect` configures supported existing clients selected by name, selector, or group and saves their
connected ports as a numbered client set. Its optional `--pre_cleanup` or `--precleanup` removes traffic attached
to the selected ports after validating the selection and before applying Wi-Fi settings. This path reuses the
existing client configuration functions and omits Wi-Fi credentials from workflow artifacts.

`toolbox_workflow.Workflow(run_id, mgr=...)` drives the same workflow from Python. Each method builds the
workflow command line from keyword options with `lf_l3_l4_suites.option_argv()` (checked against the parser) and runs
it through `lf_l3_l4_suites._execute()`, which routes `workflow` and `scenario` to `toolbox_scenario`. The methods are
`stations`, `connect`, `save_clients`, `create`, `suite`, `run`, `run_rounds` (a list of run options), and `report`.
They return the new item's `workflow_info()` entry with its number. Read-back methods are `info`, `client_sets`,
`suites`, `suite_of(ref)`, `rounds`, and `reports`. A later script needs only the run ID. `retry=True` repeats an
interrupted step. `WorkflowError` is raised only when a step does not finish. A completed round that misses its
threshold returns normally. Returned `argv` masks password values. `python3 toolbox_workflow.py --run-id ID [--json]`
is the same as `workflow info`. `examples/workflow_api_example.py` is a runnable CLI (user request: run a .py, not
copy function calls): lab values as options, actions `clients suites tcp-ping l3 l4 ping-reset ipv6 all
combinations report info discard`, `--retry`. It prints each workflow command (`Workflow(echo=True)`) and skips
`clients` when the run ID already has client sets. Single-test actions (`tcp udp ping qos mcast|multicast http
ftp tcp6 udp6`) run as one round with `--parallel` (the default) or one round each with `--series`, and
`--port_reset` adds port reset. `--create_only` creates only the named tests' CXs and runs no round. Every round creates only its missing suites, so no suite is created twice.
Arguments are parsed with `parse_intermixed_args()`, so actions and options can be mixed. `Workflow(retry_incomplete=True)` makes the next command
retry an interrupted step. The `workflow Python API` check runs the script end to end against the fake manager.

Scenario output directories are bound to one run ID and manager. Use `--through ID` to stop after a stage and use
`cx: "all"` or named create steps for individual rounds. A round can use a relative `delay` from the preceding step's
checkpointed finish time or an absolute `start_at` with a timezone offset. Scheduling runs in the foreground.
Scenario profile aliases carry a stable per-create tag so matching protocols can use the same clients independently.
The report parser accepts tagged aliases and aliases from earlier Toolbox versions.

The checkpoint is the source of truth for `runs.csv`. It records the run ID and the profile-to-endpoint mapping for
each completed round. Scenario invocations rebuild the CSV index from the checkpoint, including after interruption
between saving a result and writing the index. A report step with `manual: true` waits for `--step ID`. Append new
rounds before that pending step to include them in the same report.

## Supported suites

| Layer | Suites | Creation path |
| --- | --- | --- |
| Layer 4 | `http`, `ftp`, `browser`, `video` | `create_l4()` and `L4Test` |
| Layer 3 | `tcp`, `udp`, `tcp6`, `udp6`, `qos`, `mcast` | `create_l3()` and `L3Test` |
| Generic | `ping`, `generic` | `create_generic()` and `GenTest` |
| Port operation | `port_reset` | `port_reset()` and `PortReset` |

Get the authoritative list from code with:

```bash
cd /Users/mac/Projects/sg/lanforge-scripts/py-scripts/codex_toolbox
python3 lf_l3_l4_suites.py --list
```

## Intended execution flow

The normal suite path is intentionally straightforward.

1. Parse the command and create the LANforge connection.
2. Resolve groups, profiles, and `--device_list` selectors.
3. Optionally create virtual stations with `create_station()`.
4. Wait for selected clients to be connected and have an IP address.
5. Split tests by layer and client eligibility.
6. Create traffic through `create_traffic()`.
7. `create_traffic()` dispatches to `create_l3()`, `create_l4()`, or `create_generic()`.
8. Start traffic through `start_traffic()` and the layer-specific start functions.
9. Run port reset concurrently when requested in a parallel suite run.
10. Use the common `monitor()` path to query L3 endpoints, L4 endpoints, Generic endpoints, Port Manager, probes, and port-reset state.
11. Write raw CSV and optional per-test/per-client CSV files.
12. Stop traffic through `stop_traffic()` and layer-specific stop functions.
13. Calculate summaries and write the HTML report.
14. Delete endpoints and perform requested client cleanup.

`--execution parallel` means eligible suites share one run and monitoring interval. `--execution series` creates a separate round and result set per suite. Endpoint creation uses the configured worker pool, so a parallel run can also create/configure multiple endpoints concurrently.

## Public modular functions

These functions are the preferred building blocks for other scripts.

- `create_station(lf, args)` creates planned virtual stations.
- `create_l3(lf, args, suite, clients, os_of=None, **settings)` creates Layer 3, QoS, or multicast traffic.
- `start_l3(lf, names, args=None)` starts Layer 3 traffic.
- `stop_l3(lf, names, args=None)` stops Layer 3 traffic.
- `create_l4(lf, args, suite, clients, os_of=None, **settings)` creates Layer 4 traffic.
- `start_l4(lf, names, args=None)` starts Layer 4 traffic.
- `stop_l4(lf, names, args=None)` stops Layer 4 traffic.
- `create_generic(lf, args, suite, clients, os_of=None, **settings)` creates Generic endpoints.
- `start_generic(lf, names, args=None)` starts Generic endpoints.
- `stop_generic(lf, names, args=None)` stops Generic endpoints.
- `create_traffic(...)` chooses the correct layer-specific creation function.
- `start_traffic(lf, names)` and `stop_traffic(lf, names)` group names by layer and call the appropriate functions.
- `port_reset(lf, args, ports, csv_file, deadline=None)` performs port resets and records reconnection results.
- `monitor(...)` is the common collection path across all endpoint layers and Port Manager.

Commented Python-call examples are kept near the end of `lf_l3_l4_toolbox.py`. The public convenience API in `lf_l3_l4_suites.py` exposes `http()`, `ftp()`, `browser()`, `video()`, `tcp()`, `udp()`, `tcp6()`, `udp6()`, `qos()`, `mcast()`, `ping()`, `generic()`, and `port_reset()`.

### Using decorators from another project

Add `lanforge-scripts/py-scripts/codex_toolbox` to the project's `PYTHONPATH`, then import from
`lf_l3_l4_decorators`. If the whole toolbox has moved outside the repository, set `LANFORGE_SCRIPTS` to the
repository root so its modules can find their LANforge dependencies. See the
[Python decorators examples](lf_l3_l4_toolbox_CLI.md#python-decorators) for a complete suite and a stacked workflow.

- `suite(names, mgr, ...)` uses `lf_l3_l4_suites.run()` and accepts its options, including `multithread=True`.
- `create(mgr, ...)` creates traffic endpoints using CLI options such as `proto`, `device_list`, and `upstream`.
- `start(mgr, names, ...)` and `monitor(mgr, names, ...)` run before the decorated function. Set `duration` for a
  timed monitor call. `stop(mgr, names, ...)` runs on exit, including after an exception. These three decorators
  accept a single endpoint name or a list. Omitting names selects all endpoints.
- Decorators support synchronous functions and preserve their return values. Suite, create, start, and monitor can
  pass the command result to a named keyword parameter via `result_arg`. A nonzero exit raises `ToolboxError` with
  the command result in `.result`. If cleanup also fails after the function raises, the original exception propagates
  and the cleanup failure is logged.
- A module-level lock serializes commands invoked through the decorators because the underlying toolbox changes
  process-wide logging and worker settings. The wrapped project function runs outside that lock.

## Minimal function-call examples

```python
import lf_l3_l4_suites as suites

# Run one suite on every connected client.
result = suites.http(
    "10.28.3.23",
    clients="all",
    upstream="1.1.eth2",
    duration="30s",
)

# Run multiple suites together.
result = suites.run(
    ["http", "ftp", "tcp", "udp", "ping"],
    "10.28.3.23",
    clients="all",
    upstream="1.1.eth2",
    duration="30s",
    execution="parallel",
)

# Give individual L3 suites different settings.
result = suites.run(
    ["tcp", "udp", "qos", "mcast"],
    "10.28.3.23",
    clients="all",
    upstream="1.1.eth2",
    duration="60s",
    l3={
        "tcp": {"multiconn": 4, "multiendp": 10, "tos": "VO"},
        "udp": {"multiendp": 4, "tos": "BE,VI,VO"},
        "qos": {"tos": "VO,VI,BE,BK"},
        "mcast": {"mcast_rate": "5M"},
    },
)
```

Use the exact keyword names documented by `help(lf_l3_l4_suites.run)` and `lf_l3_l4_toolbox.py suite -h`. The CLI parser is the source of truth.

## Monitoring and data ownership

The toolbox owns traffic lifecycle and raw data collection. The reporting module owns aggregation and presentation.

The common monitor queries and merges:

- Layer 3 endpoints and CX data
- Layer 4 endpoints
- Generic endpoints
- Port Manager client information
- Wi-Fi signal, channel, SSID, BSSID, rates, and relevant counters
- Probe or ping data when available
- Port-reset events and reconnection times

L3, L4, Generic, and Port Manager bulk queries run concurrently during each snapshot. Pass `--multithread` to
poll Wi-Fi messages on a separate worker in the same batch. By default, Wi-Fi messages are polled after the traffic
and port sample. With `--multithread`, the next snapshot starts after the slowest query in the batch and row merging.
The initial Wi-Fi baseline and final poll still run at the start and end of monitoring. Normal logging records one final sampling
summary with cycle count and average/minimum/maximum cycle and query times. Per-cycle timings, endpoint verdicts,
client rows, client lists, and endpoint commands are DEBUG-only to keep long-run logs small. Warnings and complete
  ERROR responses remain enabled at normal log levels. Pass global `--debug` before the subcommand as shorthand for
  `--log_level debug` when verbose diagnostic data is needed.
- In normal toolbox runs, multiline `LFRequest.py` API error-response blocks are filtered from the terminal only.
  The run's `.log` file retains every complete ERROR response. `--debug` shows those full responses in the terminal.

Raw monitor samples go to the main CSV. With detailed output enabled, data is also split into per-suite and per-client CSV directories. Wi-Fi messages and other diagnostic logging stay in logs or CSV inputs and are consumed by reporting functions rather than duplicating orchestration logic in the toolbox.

When LANforge omits expected endpoints from a stats response, the monitor writes `<csv-stem>_faults.csv`. It contains
one row per affected endpoint with the internal client port, Resource Manager display name, traffic suite, layer,
endpoint, reason, first/last occurrence, occurrence count, longest consecutive run, and recovery time/state. Repeated
misses update the same row instead of producing an unbounded event log.

A missing endpoint no longer discards the sample (changed 2026-12-17). Before, any missing endpoint skipped the
whole cycle up to 3 times in a row: on 192.168.245.117 one Android ping endpoint that never appeared (WE-CAN app
offline) threw away 4 of 5 cycles for all 41 clients, leaving 1 sample for a 1-minute run. Now only the missing
endpoint's row is left out of that cycle (its data is unavailable, not zero); every other endpoint and the
port-reset rows are kept. The warning is logged when the set of missing endpoints changes, not every second.
`tools/toolbox_check.py` covers this with a fake stats reply.

## Report behavior and percentage semantics

The HTML report is generated by `lf_l3_l4_report.py`.

- Visible result labels are percentages, not PASS/FAIL words.
- A suite-level percentage is the percentage of eligible clients that met the configured success threshold for that suite.
- A per-client percentage uses the measured suite result when a direct measurement exists.
- The overall percentage uses successful client-suite results divided by all eligible client-suite results, including port reset.
- Color still indicates whether the percentage met the configured threshold.
- Internal `pass` booleans are intentionally retained in summaries and APIs for programmatic use.
- Every graph has an expandable client table containing average information for each device.
- Tables use Resource Manager device names for real clients when available.
- Virtual clients use short `sta` names in user-facing output.

### Layer 4 evaluation

HTTP, FTP, real-browser, and video results cannot assume that a configured maximum speed is meaningful. Evaluation is based on work actually completed.

- Preserve the last cumulative `bytes-rd` value.
- Preserve URL counters and the requested URL/path from run metadata.
- Calculate average rate from transferred bytes divided by elapsed active time.
- Use URL success/completion counters where the LANforge endpoint provides them.
- Apply an explicit minimum-rate rule only when the user configured one.
- Show bytes, URL, average-rate, and related diagnostic values in the client table/report.

### Layer 3 evaluation

Layer 3 success is calculated from requested versus measured traffic over the active sample span. Multi-connection, multi-endpoint, QoS, IPv4, IPv6, and multicast endpoints all flow through the common Layer 3 creation and summary paths.

### Generic evaluation

Ping uses sent/received/lost counters and received percentage. A custom Generic command uses its endpoint counters and configured success threshold. When a direct aggregate is unavailable, report generation falls back to the minimum measured endpoint percentage for that client and suite.

### Port-reset evaluation

- One reset attempt per client produces either 0% or 100% for that client.
- Multiple attempts produce `reconnected attempts / attempted resets * 100`.
- The suite percentage is successful clients divided by eligible clients.
- The verified 10.28.3.23 parallel run reconnected 6 of 126 clients and displays 4.8%.

## Client selection and naming

`--device_list` accepts selectors supported by `lf_create_station.py`, including:

- `all`, `virtual`, or `real`
- operating system
- SSID
- resource
- exact port
- hostname
- serial or Resource Manager device information
- named groups and stored profiles

Only connected clients with an IP address are eligible for traffic. The stable internal key remains the full LANforge EID such as `1.2.sta0000`. Presentation code may shorten a virtual station to `sta0000` and should map a real client to its Resource Manager device name.

Do not replace internal identifiers with display names. Device names may be duplicated or temporarily missing, while the LANforge EID is required for API calls.

## Command examples

Run all traffic suites together on existing clients:

```bash
cd /Users/mac/Projects/sg/lanforge-scripts/py-scripts/codex_toolbox
python3 lf_l3_l4_toolbox.py \
  --mgr 10.28.3.23 \
  --workers 8 \
  suite http,ftp,browser,video,tcp,udp,tcp6,udp6,qos,mcast,ping,generic,port_reset \
  --device_list all \
  --upstream 1.1.eth2 \
  --duration 30s \
  --execution parallel \
  --post_cleanup_cx \
  --csv all_suites.csv
```

Create virtual stations with the generic `sta` prefix and run selected suites:

```bash
python3 lf_l3_l4_toolbox.py \
  --mgr 192.168.245.117 \
  suite http,tcp,ping \
  --num 38 \
  --prefix sta \
  --radio 1.1.wiphy0,1.1.wiphy1 \
  --ssid '<ssid>' \
  --security wpa2 \
  --passwd '<password>' \
  --yes \
  --device_list real \
  --upstream 1.1.eth2 \
  --duration 60s
```

Never place real passwords in this handoff file, committed command examples, or issue text.

### Rebuild or additive station creation

There are two intentionally different max-client workflows.

- Rebuild all virtual clients with new credentials by using `--pre_cleanup --device_list real --num max`. Pre-cleanup
  deletes all existing virtual stations because only real clients are protected. The new stations fill the selected
  radios and use the supplied SSID credentials. Pre-cleanup also deletes all existing traffic endpoints and CXs.
- Fill only unused slots with `--num max` and omit `--pre_cleanup`, `--connect`, and `--post_cleanup_all`. Existing
  virtual and real clients retain their configurations. The new stations use the supplied SSID credentials.

`--radio auto` considers every LANforge radio. A resource or radio list limits both the free-slot calculation and
station creation, for example `--radio 1.2` or `--radio 1.1.wiphy0,1.1.wiphy1`.

LANforge managers can return `/resource/all` as a single `resource` object keyed by its `eid` field or as a
`resources` list keyed by resource EIDs. Radio discovery, station discovery, and client display names use the same
normalization. A read-only check on 10.28.3.103 verified this manager returns the single-object form and that the
cleanup preview resolves `1.1.wiphy0` after normalization.

The `stations`, `workflow … stations`, and `lf_create_station.py create` commands also accept `--pre_cleanup` and
`--precleanup`. Standalone station cleanup selects virtual stations by their actual parent radio, checks the
projected station capacity, and honors `--confirm` before deleting anything. It removes attached CXs and traffic
endpoints before deleting those ports, then refreshes radio capacity for creation. The offline station cleanup
check covers full-radio replacement, scope, associated traffic, cancellation, and insufficient projected capacity.

## Verified lab runs from 2026-11-26

### LANforge 192.168.245.117

- A max-client run created 38 virtual stations and included existing real clients.
- The traffic run exercised HTTP, FTP, browser, video, TCP, UDP, TCP6, UDP6, QoS, multicast, ping, and Generic.
- A separate port-reset run selected 40 eligible clients.
- Artifacts are under `toolbox_results/2026-11-26_11-04-49_max_clients_all_suites` and the earlier adjacent max-client directories.
- Some historical logs contain the old `cdxall` prefix because they predate the requirement to use `sta`. New runs should use `sta`.
- A 2026-11-26 live concurrency check used 46 clients and 558 endpoints across HTTP, FTP, browser, video, TCP,
  UDP, TCP6, UDP6, QoS, multicast, and ping. Four concurrent snapshots averaged 15.68 seconds each. Average bulk
  query times were L3 14.80 seconds, Generic 3.70 seconds, L4 2.41 seconds, and Port Manager 0.28 seconds. L3 was
  the limiting query, so concurrency reduced cycle latency but did not increase the 60-second run beyond four
  complete snapshots. Artifacts are in
  `toolbox_results/2026-11-26_17-22-49_suite_http-ftp-browser-video-tcp-udp-tcp6-udp6-qos-mcast-ping`.

### LANforge 10.28.3.23

- The system exposed 126 connected existing clients during the verified run.
- All supported suites were exercised in series and in a combined parallel run.
- The latest combined run is under `toolbox_results/2026-11-26_11-40-53_10.28.3.23_all_suites_parallel/parallel`.
- The current percentage-based HTML report is `report.html` in that directory.
- The older series directory `2026-11-26_11-31-09_10.28.3.23_all_suites_existing_max` contains individual suite artifacts. Some older HTML snapshots still contain legacy PASS/FAIL presentation because they were generated before the report change. Rebuilding them with the current reporting module updates their presentation.

Test failures in these load runs are measurements of the lab state and requested thresholds. They do not by themselves mean the script failed. Inspect endpoint creation, sample count, logs, and summary data separately from the measured success percentage.

## Validation procedure

Run the offline checks after every source change:

```bash
cd /Users/mac/Projects/sg/lanforge-scripts/py-scripts/codex_toolbox
python3 tools/toolbox_check.py
python3 -m py_compile \
  lf_create_station.py \
  lf_l3_l4_decorators.py \
  lf_l3_l4_monitor.py \
  lf_l3_l4_report.py \
  lf_l3_l4_suites.py \
  lf_l3_l4_toolbox.py \
  toolbox_scenario.py \
  toolbox_workflow.py \
  toolbox_roaming_standalone.py
```

The 2026-11-30 validation completed 11 of 11 toolbox checks. It covered imports, help for every command, fixed-data
logic, groups and profiles, port reset with a fake LANforge, Generic/ping behavior, and all 13 suite API wrappers.
Additional offline tests verified that the decorators import from outside the toolbox through `PYTHONPATH`, pass
options through the real CLI parser, keep the wrapped return value, and preserve the original error if stopping also
fails. A fake-manager monitor run verified concurrent dispatch of all five polling requests and continued sampling
when Wi-Fi message collection failed. Live behavior of the decorator workflow and timing with `--multithread`
remain unverified.

After transfer to the `sg` checkout on 2026-11-30, all 11 offline checks and Python compilation passed again.
An external import using the new `PYTHONPATH` resolved the toolbox and its LANforge dependencies from that
checkout and passed a mocked suite invocation with `multithread=True`.

The 2026-12-14 offline scenario check covers staged setup, distinct TCP profiles on the same station, absolute and
relative scheduling, interruption while waiting, adding a later round, CSV indexing, and manual reporting using a
fake LANforge manager and clock. It also exercises the command-line workflow without a plan file, including saved
manager settings, directly selected existing clients, profile subsets, and a failed round retried under the same ID.

The 2026-12-14 checks (14 of 14) cover the numbered CLI workflow: generated `set-N`/`suite-N`/`round-N`/`report-N`
keys, number references, the ambiguous-testcase error, refusal of `--id`, `info` and `info --json`, and the
Python API: argv building and password masking, unknown-option rejection, read-back from the run ID alone,
`run_rounds`, `WorkflowError`, and report round numbers. A live workflow run on 192.168.245.117 (`asus-live-001`:
4 virtual stations and 4 real clients, TCP, UDP, and ping, both rounds 100%) predates numbered keys. `workflow info`
reads it correctly by number. The Python API's mutating calls have not run against a live manager.

The 2026-12-14 overall-report check (15 of 15) uses fixed summaries: qos 7/8, multicast with its sender, ping
1/2, and a port reset with no endpoint count. It checks the per-test and per-client rows, averages, sender role,
RSSI, both CSVs, the 83.3% overall, the tiles, and the embedded rounds. The report was also rebuilt from the saved
live runs and checked in headless Chrome. lab-002 report #2 gives 59 of 61 (96.7%), which matches 40/42 + 19/19.
asus-num-001 report #3 gives 114 of 218 (52.3%) with port resets at 3 of 4.

2026-12-22 report fix: `app_elsewhere` in `lf_l3_l4_report.py` dropped every browser / video endpoint once the run
log no longer had a `Targets:` line (live run on 192.168.245.117: vivo's 39 browser URLs were missing from the
report). It now filters only old runs that have that line. 16 of 16 offline checks; rebuilding that run's report
gives browser 1 of 1 for vivo. The same fix is in the standalone copy at `/Users/mac/Projects/lf_toolbox_standalone`.

For report changes, also verify in a real browser:

1. The page loads without JavaScript errors.
2. No visible standalone PASS or FAIL words remain in the main report.
3. Success cells contain percentages.
4. Every graph with client data has an expandable table.
5. The expandable table shows device, success percentage, average values, and relevant counters.
6. Port reset shows the correct numerator-derived percentage.
7. Old summary CSV verdict booleans remain readable by scripts.

The five reports regenerated after the percentage change passed browser checks. Historical HTML files are static snapshots and are not automatically rewritten.

## Safe live-test procedure

- Confirm the manager IP, upstream port, SSID/security inputs, and selected clients before mutation.
- Start with `--duration 30s` and a small client selector when validating new logic.
- Use `--post_cleanup_cx` so test endpoints are removed after the run.
- Keep station deletion separate from endpoint cleanup unless the run created those stations.
- Use `--workers 8` as a conservative known value for the verified large-client labs. The automatic worker setting is also supported.
- Run port reset only against the explicitly selected test clients because it intentionally disconnects them.
- Preserve logs and CSVs from failed runs. They are required to distinguish script defects from lab capacity or DUT behavior.

## Design guidance for future changes

- Add a new traffic suite to the appropriate `TESTS` table and reuse the layer implementation whenever possible.
- Add a public wrapper in `lf_l3_l4_suites.py` for every new suite.
- Route all start and stop operations through the common layer grouping functions.
- Add new monitor fields to the common query/merge path and let reporting consume the CSV.
- Keep unit conversions and cumulative-counter delta logic in one place.
- Preserve backward compatibility with older CSVs that may lack newer fields.
- Treat missing data as unavailable, not zero, unless the LANforge API explicitly returned zero.
- Avoid deriving throughput from a single cumulative sample without a valid elapsed interval.
- Keep user-facing percentage denominators explicit and tied to eligible clients or attempts.
- Keep diagnostic details visible even when they do not participate in the threshold verdict.
- Rebuild generated documentation when parser options or public suite wrappers change.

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

## Known limitations and follow-up checks

- Fault CSVs currently record `first seen`, `last seen`, and `recovered at`. The requested `started from` field for
  fault timing remains a follow-up. Repeated outages currently update the same endpoint row.
- Browser and video behavior depends on the client OS and installed capabilities. Android availability can limit a video run.
- Resource Manager names may be absent for some real clients. The report must fall back to the LANforge port identifier.
- IPv6 traffic requires usable IPv6 addressing on both sides.
- Static historical reports do not change when report code changes. Regenerate them explicitly if consistent archival presentation is required.
- Large parallel runs can expose DUT or LANforge capacity limits. Judge script health from creation/control/collection evidence before interpreting traffic percentages.
- A configured Generic command must remain alive for the requested monitoring duration or its endpoint result will reflect early completion.

## Starting point for another agent

Use this sequence when taking over:

1. Read this file completely.
2. Read `lf_l3_l4_toolbox_CLI.md` for exact options and command examples.
3. Run `python3 tools/toolbox_check.py` before editing.
4. Inspect the public functions around `create_station`, `create_l3`, `create_l4`, `create_generic`, start/stop functions, `port_reset`, and `monitor` in `lf_l3_l4_toolbox.py`.
5. Inspect `Summary`, percentage helpers, `build_page`, and `write_html` in `lf_l3_l4_report.py` before changing report behavior.
6. Make changes only in `codex_toolbox`.
7. Run offline checks and proportional browser/live validation.
8. Update this file when architecture, semantics, lab facts, or verification status changes.

