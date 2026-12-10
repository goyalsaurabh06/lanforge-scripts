# TCP over IPv6 test case

Measure TCP throughput over IPv6 between each client and the wired port selected with `--upstream`. Both ends need working IPv6 connectivity.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--download` / `--upload` — Bits per second. Each direction defaults to `1M`. Set a direction to `0` to disable it, or use a range such as `500K-2M`.
- `--load_mode` — `per_client` (default), `intended` (shared total), or `per_cx` (full rate per connection).
- `--upload_pdu` / `--download_pdu` — Payload size in bytes. Use a fixed size such as `1200` or a range such as `64-1472` for random sizes. The default is `-1` (use the MTU).
- `--multicon` / `--multiconn` — Number of TCP connections per endpoint. The default is `10`.
- `--cx_cnt` / `--multiendp` — Number of endpoints per client for each ToS value. The default is `1`.
- `--tos` — Comma-separated names `BE,BK,VI,VO` or numeric ToS values such as `184`. By default, the endpoint uses its normal marking.
- `--ip_port` — Client-side port. Defaults to `0` with multiple TCP connections and `-1` otherwise.

## Test-specific overrides

Use `--l3` to override shared settings for this test case. See the [Layer 3 override keys](common.md#layer-3-overrides).

## Expected outputs

Look for IPv6 TCP throughput in Mbps against the configured rates for each active direction. The client and upstream need usable IPv6 addresses to produce traffic samples. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --download 10M --upload 1M --multicon 4 --post_cleanup_cx
```

### Bidirectional per-client rate

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --download 10M --upload 1M \
  --multicon 4 \
  --post_cleanup_cx
```

### Download only with fixed payload size

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --download 5M --upload 0 --download_pdu 1200 \
  --post_cleanup_cx
```

### Upload only with variable rate and payload size

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --download 0 --upload 500K-2M --upload_pdu 64-1472 \
  --post_cleanup_cx
```

### Share a total rate across two clients, two markings and two endpoints per marking

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list 1.1.open0,1.1.open1 --upstream 1.1.eth2 --duration 30s \
  --load_mode intended --download 20M --upload 2M \
  --tos BE,VO --cx_cnt 2 --multicon 4 \
  --post_cleanup_cx
```

### Apply the full rate to each connection and override the payload pattern

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp6 \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --load_mode per_cx \
  --l3 'tcp6 download=2M upload=500K multiconn=2 payload_pattern=increasing' \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite tcp6 \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --download 10M --upload 1M --multicon 4 --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests tcp6 --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --download 10M --upload 1M --multicon 4 --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests tcp6 --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --download 10M --upload 1M --multicon 4 --post_cleanup_cx
```

## LANforge API references

The `add_endp` entry lists `lf_tcp6` as an endpoint type. It also covers packet sizes, rates, and multiple connections.

- **Python source.** See `post_add_endp()` and `post_set_endp_tos()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_endp` and `set_endp_tos` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_endp` and `set_endp_tos` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
