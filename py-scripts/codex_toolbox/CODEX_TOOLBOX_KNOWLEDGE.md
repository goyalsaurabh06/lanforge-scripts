# Codex LANforge Toolbox Knowledge and Agent Handoff

Last updated 2026-11-30 in Asia/Kolkata.

This file is the durable context for any developer or coding agent continuing work on the Codex LANforge Toolbox. Read this file first, then inspect the source and the CLI reference before changing behavior.

The active checkout is `/Users/mac/Projects/sg/lanforge-scripts`. The toolbox lives in `py-scripts/codex_toolbox`
and uses the LANforge dependencies in that checkout. Historical run artifacts cited below are in the previous
checkout at `/Users/mac/Projects/lanforge-scripts/py-scripts/codex_toolbox/l3_l4_toolbox_results`.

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
| `lf_l3_l4_monitor.py` | Common monitoring helpers and LANforge query/CSV collection logic |
| `lf_l3_l4_report.py` | Summary calculations, CSV output, HTML graphs, expandable client tables, labels, and percentages |
| `lf_l3_l4_suites.py` | Importable Python API with one function per suite and wrappers for toolbox/station operations |
| `lf_l3_l4_decorators.py` | Reusable synchronous Python decorators for suite, endpoint creation, start, stop, and monitor |
| `lf_create_station.py` | Station, group, profile, DUT, Resource Manager, and client naming support |
| `toolbox_roaming_standalone.py` | Robot and attenuator roaming while traffic is active |
| `lf_l3_l4_toolbox_CLI.md` | Full CLI reference and runnable examples |
| `tools/toolbox_check.py` | Offline regression and import checks |
| `tools/gen_suites_docs.py` | Generates or refreshes suite API documentation from the CLI parser |
| `l3_l4_toolbox_results/` | Local test artifacts, CSVs, logs, summaries, run metadata, and HTML reports |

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

## Verified lab runs from 2026-11-26

### LANforge 192.168.245.117

- A max-client run created 38 virtual stations and included existing real clients.
- The traffic run exercised HTTP, FTP, browser, video, TCP, UDP, TCP6, UDP6, QoS, multicast, ping, and Generic.
- A separate port-reset run selected 40 eligible clients.
- Artifacts are under `l3_l4_toolbox_results/2026-11-26_11-04-49_max_clients_all_suites` and the earlier adjacent max-client directories.
- Some historical logs contain the old `cdxall` prefix because they predate the requirement to use `sta`. New runs should use `sta`.
- A 2026-11-26 live concurrency check used 46 clients and 558 endpoints across HTTP, FTP, browser, video, TCP,
  UDP, TCP6, UDP6, QoS, multicast, and ping. Four concurrent snapshots averaged 15.68 seconds each. Average bulk
  query times were L3 14.80 seconds, Generic 3.70 seconds, L4 2.41 seconds, and Port Manager 0.28 seconds. L3 was
  the limiting query, so concurrency reduced cycle latency but did not increase the 60-second run beyond four
  complete snapshots. Artifacts are in
  `l3_l4_toolbox_results/2026-11-26_17-22-49_suite_http-ftp-browser-video-tcp-udp-tcp6-udp6-qos-mcast-ping`.

### LANforge 10.28.3.23

- The system exposed 126 connected existing clients during the verified run.
- All supported suites were exercised in series and in a combined parallel run.
- The latest combined run is under `l3_l4_toolbox_results/2026-11-26_11-40-53_10.28.3.23_all_suites_parallel/parallel`.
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

