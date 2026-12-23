# Shared CLI options

## Shell setup

From the repository root, change to the toolbox directory.

```bash
cd py-scripts/codex_toolbox
```

LANforge addresses, ports, and device names come from the lab notes. Most test case examples use manager `192.168.245.117` and wired upstream port `1.1.eth2`. Substitute your own lab values and replace sample service URLs and file paths with ones your clients can reach.

## Configure an SSID

The WPA2 examples use SSID `Testing_wpa2`, laptop hostname `lin-16`, and Android Interop name `vivo23`. Replace `'<Wi-Fi passphrase>'` before running them. [Find and configure real devices by name.](../clients-and-groups.md#configure-real-devices-by-name)

- `--device_list lin-16 --connect` moves the named client to the SSID before testing.
- `--num 2 --radio 1.1.wiphy0` creates two virtual stations on the specified radio and joins them to the SSID.
- For an open network, use `--security open` and omit `--passwd`. For Enterprise networks, see [Enterprise Wi-Fi examples by client type](../clients-and-groups.md#configure-enterprise-wi-fi) and the [Wi-Fi and enterprise flags](#wi-fi-and-enterprise-flags).

To create and test two new stations on the WPA2 network in one run, use this command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --num 2 --radio 1.1.wiphy0 --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --post_cleanup_cx
```

## Run and client options

| Argument | Description | Default |
| --- | --- | --- |
| `--help` / `-h` | Show help and exit. Put it after a subcommand to see that subcommand's flags. | Off |
| `--mgr` | LANforge manager address. Put it before the subcommand. | `localhost` |
| `--mgr_port` | LANforge JSON API port. Put it before the subcommand. | `8080` |
| `--workers` | Limit concurrent LANforge requests. Put it before the subcommand. | `auto`, recalculated for each parallel step |
| `--log_level` | Choose `debug`, `info`, `warning`, or `error`. Put it before the subcommand. | `info` |
| `--debug` | Set `--log_level debug`. Put it before the subcommand. | Off |
| `suite TESTS` | Run a comma-separated list of test cases. `--group_tests` can specify tests per group. | No suite-wide list |
| `--proto` | Protocol for the `run` and `create` commands. | `http` |
| `--device_list` / `--clients` / `--ports` | Select existing clients by port ID, OS, SSID, resource, hostname, or serial number. Use commas for multiple selectors. `all`, `virtual`, and `real` are also accepted. Use `--num` to create stations or `--group_name` to use groups. | No existing clients selected for a suite or roam |
| `--upstream` | Wired server-side port, such as `1.1.eth2`. Supply it for Layer 3 traffic and tests that use the LANforge upstream service. | No port selected |
| `--duration` | Traffic time per stationary suite round. A reset-only round ends when reset attempts finish. A roaming sweep ends when the route finishes. | `1m` per stationary suite round |
| `--execution` | Run tests together with `parallel` or in separate rounds with `series`. | `parallel` |
| `--num` | Create this many virtual stations. Use `max` to fill available slots on the selected radios. | `0` for suite runs |
| `--radio` | Select radios or resources for new stations. | `auto`, select by available capacity |
| `--prefix` | Name prefix for new stations. | `sta` |
| `--start` | Lowest station number to use. | `auto`, first free station numbers |
| `--mode` | Wi-Fi mode for new stations. | `0` (automatic) |
| `--confirm` / `--yes` | Prompt for the radio allocation or accept it automatically. [When the CLI prompts](../../README.md#approval-in-chat-and-at-the-cli) | `--yes` |
| `--connect` | Move existing clients selected by `--device_list` to the specified SSID before testing. | Off |
| `--ssid` | Case-sensitive network name. Required with `--connect` or `--num`. | No SSID selected |
| `--security` | [Wi-Fi security mode](#wi-fi-and-enterprise-flags). | `open` |
| `--passwd` | Wi-Fi passphrase or EAP password. | `[BLANK]` |
| `--bssid` | Target AP radio on the selected SSID. | Any AP advertising the SSID |
| `--bgscan` | Set background scanning for virtual stations and Linux clients. Use `off` to disable it. | `learn:30:-65:300` |
| `--server_ip` | LANforge address reachable by Android clients running WE-CAN. | Upstream port IP if available, otherwise the manager address |
| `--group` | Define an inline group. Repeat for multiple groups. | No inline groups |
| `--group_name` | Select groups by name. | No groups selected |
| `--group_tests` | Override the test list for a group. | The common test list |
| `--profile` | Define an inline Wi-Fi profile. | No inline profiles |
| `--profile_name` | Choose a Wi-Fi profile for each selected group. | Groups keep their current Wi-Fi configuration |
| `--use_bssid` | Apply each selected profile's stored BSSID to all groups or a named subset. | Off |
| `--group_file` / `--file_name` | Path to the groups CSV. | `toolbox_groups.csv` in the Toolbox directory |
| `--profile_file` | Path to the Wi-Fi profiles CSV. | `toolbox_profiles.csv` in the Toolbox directory |
| `--pre_cleanup` | Before the run, remove all manager traffic endpoints and virtual stations outside `--device_list`. | Off |
| `--post_cleanup_cx` | After the run, remove its traffic endpoints. | Off |
| `--post_cleanup_all` | After the run, remove its traffic endpoints, delete the virtual stations it used, and disconnect the real clients it used. | Off |

With `--group_name`, define existing client selectors and new station counts such as `+2@1.1.wiphy0` in the groups. Omit the top-level `--device_list` and `--num`.

[Client and group examples](../clients-and-groups.md) · [Attenuation defaults](../attenuation.md) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

### Wi-Fi and enterprise flags

- `--security` — `open`, `owe`, `owe_advanced`, `wep`, `wpa`, `wpa2`, `wpa3`, `wpa_personal`, `wpa2_personal`, `wpa3_personal`, `psk`, `psk2`, `psk3`, `wpa_enterprise`, `wpa2_enterprise`, `wpa3_enterprise`.
- `--eap_method`, `--eap_identity`, `--anonymous_identity` — EAP method such as PEAP or TLS, login identity, and optional outer identity.
- `--key_mgmt`, `--pairwise` — Key management and cipher, such as `WPA-EAP` and `CCMP`.
- `--phase1`, `--phase2` — Outer and inner authentication settings, such as `peapver=0` and `auth=MSCHAPV2`.
- `--ca_cert`, `--client_cert`, `--private_key`, `--pk_passwd`, `--pac_file` — Client-side certificate, key, and PAC file paths plus the key password where needed.
- `--ieee80211w` — Protected management frames (`0` off, `1` optional by default, `2` required).
- `--ieee80211u`, `--enable_pkc`, `--bss_transition`, `--power_save`, `--disable_ofdma`, `--roam_ft_ds` — Wi-Fi feature switches. Each is off by default and takes no value.

Enterprise identity, key, and certificate fields are unset until supplied. For field meanings, see the options under `suite --help`.

## Sampling and results

- `--interval` — Seconds between samples. The default is `1`.
- `--flush` — Seconds between CSV writes. The default is `60`. Set `0` to write at the end.
- `--pass_pct` — Success threshold as a percentage. The default is `80`. Each test case applies it to its own measurement, such as throughput, completed requests, or successful reconnects.
- `--csv` — Set the CSV filename or path. A filename uses the timestamped results folder. A path with a directory uses that directory for both the CSV and automatic HTML report. [Choose where results are saved](../../README.md#choose-where-results-are-saved)
- `--detailed_csv`, `--no_detailed_csv` — Write combined, per-client, and per-test CSVs (default), or combined CSVs only.
- `--no_wifi_msgs` — Skip Wi-Fi message collection. Off by default.
- `--multithread` — Poll Wi-Fi messages on a separate thread. Off by default.
- `--no_probe` — Skip extended probe statistics. Off by default. Extended probe collection is currently disabled.
- `--no_report` — Skip HTML reports. Off by default.

## CSV data collection

The Toolbox samples during the monitoring window. By default it aims for one sample per second and writes buffered rows about every 60 seconds and at the end. The actual spacing can be longer when a LANforge statistics query takes longer than the sampling interval. Use the `timestamp` column to check the spacing.

| CSV | What it records |
| --- | --- |
| `<stem>.csv` | Combined samples, normally one row per client and timestamp. `client` is the LANforge port ID and `client name` is the display label. Traffic fields are prefixed by test, such as `tcp.l3.*` for endpoint throughput and `http.l4.*` for URL and transfer counters. `port.*` fields include SSID, BSSID (`port.ap`), IP, channel, signal, and Wi-Fi retries when LANforge supplies them. Some managers also return `port.key/phrase`. |
| `<stem>_by_test/<suite>.csv` and `<stem>_by_client/<client>.csv` | Separate sample files for each test or client. Enabled by default. Use `--no_detailed_csv` to skip these split files. |
| `<stem>_summary.csv` | Calculated results such as measured rates, success percentages, and the basis for each verdict. |
| `<stem>_monitor_log.csv` and `<stem>_faults.csv` | Sampling events and warnings. The faults file appears when expected endpoints are missing from LANforge statistics and records occurrences and recovery. |
| `<stem>_wifi_msgs.csv` | Wi-Fi messages supplied by LANforge during monitoring. This can include Android logcat lines forwarded to LANforge. The file appears when messages are collected. Collection is enabled by default. |
| `<stem>_ping.csv` and `<stem>_port_reset.csv` | Ping reply timing and counters, or one row per recorded port reset with reconnect timing. These files depend on the tests selected and the data available. |

For a custom CSV path, set `--csv` to a filename with its directory. Use `--interval` to change the sampling cadence and `--flush` to change how often buffered CSV rows are written. Set `--flush 0` to disable periodic writes and flush at the end. Use `--no_wifi_msgs` to skip the Wi-Fi message feed.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --interval 2 --flush 10 --csv ./results/csv-collection/samples.csv --post_cleanup_cx
```

This example targets one sample every two seconds and writes buffered rows about every ten seconds. The `Results:` line shows the CSV path. The automatic HTML report and available diagnostic files are saved in the same directory. [Rebuild a report from saved CSVs](#rebuild-a-report-from-saved-csvs) · [Run a suite interactively](../../README.md#run-a-suite-interactively)

## Rebuild a report from saved CSVs

From the Toolbox directory, pass the folder containing the saved run files to `lf_l3_l4_report.py`. Keep each combined sample CSV and its matching `<stem>_run.json` together, along with any diagnostic CSVs. The script finds the runs directly inside that folder using their `_run.json` files and rebuilds their summary CSVs and `report.html` there. It reads the saved data without connecting to LANforge or rerunning traffic.

```bash
python3 lf_l3_l4_report.py ./results/csv-collection
```

To recalculate the summary for a single sample CSV, pass its file path. The HTML report is still written in the CSV's folder.

```bash
python3 lf_l3_l4_report.py ./results/csv-collection/samples.csv --pass_pct 90 --no_detailed_csv
```

| Argument | Description | Default |
| --- | --- | --- |
| `--pass_pct` | Re-score using this success threshold as a percentage. | Saved run threshold, or `80` if unavailable |
| `--no_detailed_csv` | Skip rebuilding the per-test and per-client sample CSVs. | Rebuild the split CSVs |
| `--no_report` | Skip HTML generation when rebuilding the CSV output. | Rebuild `report.html` |
| `--floorplan_json` | Use a saved floor plan for a robot roaming report. | Plot the robot track on a grid |
| `--debug` | Show detailed report calculations. | Off |

Open the path shown on the terminal's `report:` line. The script can exit with code `1` even when it writes the report, such as when a measured result falls below the threshold.

## Expected outputs

The CLI prints the sample CSV path on its `Results:` line and the generated HTML path on its `report:` line. By default the files are under `l3_l4_toolbox_results/` in a timestamped folder. Suite runs log client selection, sampling progress, and the final counts as `Run complete with N passed and M failed`. A completed suite returns exit code `0` when all recorded results meet the threshold and `1` when a recorded result fails. Check the log for skipped tests, missing clients, or setup errors.

| File | What to look for |
| --- | --- |
| `report.html` | Charts and per-client measurements. A suite's success percentage is the share of eligible clients that met the threshold on every endpoint in that suite. |
| `<stem>.csv` | Timestamped traffic and client samples. Detailed per-client and per-test CSVs are enabled by default. |
| `<stem>_summary.csv` | Measurements, scoring basis, success percentages, and verdicts. |
| `<stem>.log` | Run progress, warnings, and errors. |

Parallel suites share one set of samples. With `--execution series`, each test gets its own sample CSV and the toolbox writes a combined summary when multiple rounds produce results. Fixed attenuation steps add `_atten<dB>dB` to the CSV names so you can compare levels in the report. Roaming runs save traffic samples by sweep and add `*_track.csv` for client position and signal, `*_roams.csv` for detected AP changes, and `*_roam_summary.csv` for roam counts, timing, and traffic gaps.

The report is generated by default when the run has reportable data. The exact scores and the availability of diagnostic files depend on the clients, the test settings, and the samples collected. [Full results file reference](../../lf_l3_l4_toolbox_CLI.md#results-files)

## Layer 3 overrides

Use `--l3` after the test command to override shared settings for a named test case. Repeat `--l3` to configure additional cases. No overrides are applied by default.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,udp \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --l3 'tcp multiconn=4' --l3 'udp tos=VI' --post_cleanup_cx
```

- `proto` — Defaults to the test name for TCP, UDP, and multicast, and to `udp` for QoS. Unicast overrides can use `tcp`, `udp`, `tcp6`, or `udp6`. Multicast uses `mcast`.
- `tos` — A traffic marking such as `184` or a comma-separated list such as `VO,VI,BE,BK`. Defaults to the test case marking unless set with the shared flag. QoS defaults to `VO,VI,BE,BK`, and multicast defaults to `VO` and uses the first entry.
- `multiconn` — Connections per TCP endpoint. Defaults to `10` for TCP and TCP over IPv6, and `1` for QoS when it uses TCP. UDP and multicast use one connection per endpoint.
- `multiendp` — Unicast endpoints per client per ToS. The default is `1`. Multicast has one receiver per client.
- `upload`, `download` — Override the unicast rate for each direction. Without an override, the shared rates apply and default to `1M` each. Multicast uses `--mcast_rate`.
- `payload_pattern` — LANforge payload pattern, such as `increasing`, `decreasing`, `random`, `zeros`, `ones`.
- `use_checksum` — `YES` or `NO`.
- `ttl` — Integer time to live. Multicast defaults to `32`.
- `send_bad_crc_per_million` — Integer count of deliberate CRC errors per million packets for lab testing.

The toolbox leaves `payload_pattern`, `use_checksum`, and `send_bad_crc_per_million` unset unless supplied. For unicast, it also leaves `ttl` unset unless supplied. See `add_endp` in the LANforge CLI User Guide for endpoint settings. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)

**Rate allocation.** `per_client` divides each client's total across its endpoints and TCP connections. `intended` first divides the total across clients. `per_cx` applies the full rate to each connection. Payload sizes stay shared through `--upload_pdu` and `--download_pdu`.

## Layer 4 overrides

Use `--l4` after the test command to override shared settings for a named test case. Quote the entire override and put a second pair of quotes around any value containing spaces. No overrides are applied by default.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --duration 30s \
  --l4 "http url='dl https://example.com/ /dev/null' timeout=5000" --post_cleanup_cx
```

- `proto` — Endpoint protocol. HTTP, browser, and video start with `http`. FTP starts with `ftp`. Use an explicit `url` when using a different protocol from the built-in HTTP or FTP upstream service.
- `url` — Full Layer 4 request. By default, the toolbox uses the upstream port or the test's browser or video URL.
- `dir`, `path` — Transfer direction and server path for upstream requests. Defaults are `dl` and `/` for HTTP or `/ftp_test.txt` for FTP.
- `url_rate` — Number of requests per 10 minutes. The default is `600`.
- `max_speed` — Speed cap in integer bits per second. The default is `0` (unlimited).
- `min_rate` — Minimum integer bits per second used to evaluate the test. The toolbox applies no minimum rate by default.
- `timeout` — Connection timeout in milliseconds. The default is `10000` for HTTP and FTP, and `1000` for browser and video.
- `dns_cache_timeout` — DNS cache lifetime in seconds. The toolbox leaves it unset by default.
- `ip_addr`, `user_agent` — Local or secondary IP, and HTTP user agent (or SMTP recipient list).
- `proxy_server`, `proxy_port`, `proxy_userpwd` — Proxy host, integer port, and `USER:PASSWORD`.
- `proxy_auth_type` — Proxy authentication and app selection bit field. The defaults are `0x200` for HTTP and FTP, `0x2200` for browser, and `0x12200` for video.
- `http_auth_type` — HTTP authentication bit field in decimal or hexadecimal. The toolbox leaves it unset by default.
- `ssl_cert_fname` — TLS certificate bundle filename. The default is `ca-bundle.crt` for HTTPS and for the video app.
- `quiesce_after`, `quiesce_after_sec` — Stop issuing requests after an integer URL count or time in seconds.
- `block_size`, `smtp_from` — TFTP block size or SMTP sender, for the corresponding protocol.

The toolbox sends the remaining optional endpoint fields only when supplied. Video also sets `proxy_port` to `0` by default. See `add_l4_endp` in the LANforge CLI User Guide for endpoint settings. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)

```bash
python3 lf_l3_l4_toolbox.py suite --help
```

For the parser and test-specific fallbacks, see `add_run_args()`, `add_traffic_args()`, and `build_parser()`. [`lf_l3_l4_toolbox.py`](../../lf_l3_l4_toolbox.py)
