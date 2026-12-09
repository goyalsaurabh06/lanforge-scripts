# Shared CLI options

## Shell setup

From the repository root, change to the toolbox directory and replace the sample addresses and port IDs with values from your lab. Run one example at a time.

```bash
cd py-scripts/codex_toolbox
mgr=192.0.2.20
upstream=1.1.eth2
client=1.1.sta0000
client2=1.1.sta0001
phone=1.12.wlan0
```

Replace the sample URLs and file paths in each command with resources that your test clients can reach.

## Run and client options

- `--mgr`, `--mgr_port` — Set the manager host and API port. The defaults are `localhost` and `8080`. Put both options before the subcommand.
- `--workers`, `--debug`, `--log_level` — Put these global options before the subcommand. The worker count defaults to `auto`. The log levels are `debug`, `info` (default), `warning`, and `error`.
- `suite` — List the test cases as a comma-separated argument. To assign a list to a group, use `--group_tests`.
- `run`, `--proto` — Run one protocol with `run` and select it with `--proto`.
- `--device_list`, `--clients`, `--ports` — Select existing clients by port ID, operating system, SSID, resource, hostname, or serial number. You can also use `all`, `virtual`, or `real`. Separate multiple selectors with commas.
- `--upstream` — Set the wired server-side port, such as `1.1.eth2`.
- `--duration` — Set the traffic duration. The default is `1m`. A round that only resets ports runs until the reset attempts finish.
- `--execution` — Use `parallel` (default) to run tests together or `series` to run them in separate rounds.
- `--num`, `--radio`, `--prefix`, `--start`, `--mode` — Set the station count, radio selection, name prefix, starting number, and Wi-Fi mode. The defaults are `0`, `auto`, `sta`, `auto`, and `0` (automatic mode), respectively. Use `--num max` to fill the available radio slots.
- `--confirm`, `--yes` — Prompt for the radio allocation or accept it automatically (default). See [when the CLI prompts](../../README.md#approval-in-chat-and-at-the-cli).
- `--connect`, `--ssid`, `--security`, `--passwd`, `--bssid` — Connect existing clients or configure new stations. The default security is `open`. See [Wi-Fi and enterprise flags](#wi-fi-and-enterprise-flags).
- `--bgscan` — Set the background scan behavior for virtual stations and Linux clients. The default is `learn:30:-65:300`. Use `off` to disable scanning.
- `--server_ip` — Set the LANforge address reachable by Android clients running WE-CAN. The toolbox uses the upstream port's IP if available and the manager's address otherwise.
- `--group`, `--group_name`, `--group_tests` — Define groups, select groups, and set each group's test case list. Use group membership to combine existing and new clients.
- `--profile`, `--profile_name`, `--use_bssid` — Define or select Wi-Fi profiles for the groups and optionally apply their BSSID.
- `--group_file` / `--file_name`, `--profile_file` — Load groups and profiles from CSV.
- `--atten_steps`, `--atten`, `--atten_settle` — Run the suite at each listed attenuation level. By default, the toolbox changes `all` attenuators and waits 20 seconds before starting traffic.
- `--pre_cleanup` — Remove all manager traffic endpoints and virtual stations outside `--device_list` before the run.
- `--post_cleanup_cx`, `--post_cleanup_all` — Remove the run's traffic endpoints. `--post_cleanup_all` also deletes the virtual stations used in the run and disconnects its real clients.

With `--group_name`, define existing client selectors and new station counts such as `+2@1.1.wiphy0` in the groups. Omit the top-level `--device_list` and `--num`.

[Client and group examples](../clients-and-groups.md) · [Attenuation](../attenuation.md)

### Wi-Fi and enterprise flags

- `--security` — `open`, `owe`, `owe_advanced`, `wep`, `wpa`, `wpa2`, `wpa3`, `wpa_personal`, `wpa2_personal`, `wpa3_personal`, `psk`, `psk2`, `psk3`, `wpa_enterprise`, `wpa2_enterprise`, `wpa3_enterprise`.
- `--eap_method`, `--eap_identity`, `--anonymous_identity` — EAP method such as PEAP or TLS, login identity, and optional outer identity.
- `--key_mgmt`, `--pairwise` — Key management and cipher, such as `WPA-EAP` and `CCMP`.
- `--phase1`, `--phase2` — Outer and inner authentication settings, such as `peapver=0` and `auth=MSCHAPV2`.
- `--ca_cert`, `--client_cert`, `--private_key`, `--pk_passwd`, `--pac_file` — Client-side certificate, key, and PAC file paths plus the key password where needed.
- `--ieee80211w` — Protected management frames (`0` off, `1` optional by default, `2` required).
- `--ieee80211u`, `--enable_pkc`, `--bss_transition`, `--power_save`, `--disable_ofdma`, `--roam_ft_ds` — Wi-Fi feature switches. Each takes no value.

## Sampling and results

- `--interval`, `--flush` — Seconds between samples (`1`) and CSV writes (`60`, or `0` to write at the end).
- `--pass_pct` — Success threshold as a percentage. The default is `80`. Each test case applies it to its own measurement, such as throughput, completed requests, or successful reconnects.
- `--csv` — Output filename. Defaults to a name based on the command and selected tests in the timestamped results folder.
- `--detailed_csv`, `--no_detailed_csv` — Write combined, per-client, and per-test CSVs (default), or combined CSVs only.
- `--no_wifi_msgs`, `--multithread` — Skip Wi-Fi messages or poll them on a separate thread.
- `--no_probe`, `--no_report` — Skip extended probe statistics or HTML reports. Extended probe collection is currently disabled.

## Layer 3 overrides

Use `--l3` after `suite` to override shared settings for a named test case. Repeat `--l3` to configure additional cases.

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp,udp \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --l3 'tcp multiconn=4' --l3 'udp tos=VI' --post_cleanup_cx
```

- `proto` — `tcp`, `udp`, `tcp6`, `udp6` for unicast tests. Multicast uses `mcast`.
- `tos` — A traffic marking such as `184` or a comma-separated list such as `VO,VI,BE,BK`. Multicast uses the first entry.
- `multiconn` — Number of TCP connections per endpoint. UDP and multicast use one connection per endpoint.
- `multiendp` — Unicast endpoints per client per ToS. Multicast has one receiver per client.
- `upload`, `download` — Unicast rates, such as `500K`, `10M`, `1M-5M`, or `0`. Multicast uses `--mcast_rate`.
- `payload_pattern` — LANforge payload pattern, such as `increasing`, `decreasing`, `random`, `zeros`, `ones`.
- `use_checksum` — `YES` or `NO`.
- `ttl` — Integer time to live. Multicast defaults to `32`.
- `send_bad_crc_per_million` — Integer count of deliberate CRC errors per million packets for lab testing.

**Rate allocation.** `per_client` divides each client's total across its endpoints and TCP connections. `intended` first divides the total across clients. `per_cx` applies the full rate to each connection. Payload sizes stay shared through `--upload_pdu` and `--download_pdu`.

## Layer 4 overrides

Use `--l4` after `suite` to override shared settings for a named test case. Quote the entire override and put a second pair of quotes around any value containing spaces.

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --duration 30s \
  --l4 "http url='dl https://example.com/ /dev/null' timeout=5000" --post_cleanup_cx
```

- `proto` — curl protocol for the endpoint, such as `http`, `https`, `ftp`. Use an explicit `url` when using a different protocol from the built-in HTTP or FTP upstream service.
- `url`, `dir`, `path` — Full Layer 4 request, direction (`dl` or `ul`), or server path. A full request includes its own direction and paths.
- `url_rate` — Number of requests per 10 minutes.
- `max_speed`, `min_rate` — Speed cap and optional minimum rate used to evaluate the test. Both are integers in bits per second.
- `timeout`, `dns_cache_timeout` — Connection timeout in milliseconds and DNS cache lifetime in seconds.
- `ip_addr`, `user_agent` — Local or secondary IP, and HTTP user agent (or SMTP recipient list).
- `proxy_server`, `proxy_port`, `proxy_userpwd` — Proxy host, integer port, and `USER:PASSWORD`.
- `proxy_auth_type`, `http_auth_type` — Endpoint authentication bit fields in decimal or hexadecimal. The browser and video tests use preset `proxy_auth_type` flags to select the corresponding app workload.
- `ssl_cert_fname` — TLS certificate bundle filename, such as `ca-bundle.crt`.
- `quiesce_after`, `quiesce_after_sec` — Stop issuing requests after an integer URL count or time in seconds.
- `block_size`, `smtp_from` — TFTP block size or SMTP sender, for the corresponding protocol.

```bash
python3 lf_l3_l4_toolbox.py suite --help
```
