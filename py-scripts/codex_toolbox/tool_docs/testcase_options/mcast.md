# Multicast test case

Send multicast traffic from the port selected with `--upstream` to one receiver on each selected client.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--mcast_group` / `--mcast_port` — Multicast group and UDP destination port. Defaults `224.9.9.9` and `9999`.
- `--mcast_rate` — Sender rate in bps, such as `2M` or `1M-4M`. The default is `1M`.
- `--multicast_tos` — One marking for the sender and receivers. The default is `VO`. A list uses its first value.
- `--upload_pdu` / `--download_pdu` — Payload size in bytes. Use a fixed size such as `1200` or a range such as `64-1472` for random sizes. The default is `-1` (use the MTU).

## Test-specific overrides

Use `--l3` to override shared settings for this test case. See the [Layer 3 override keys](common.md#layer-3-overrides). The sender rate comes from `--mcast_rate`. Use `--download_pdu` for the sender and `--upload_pdu` for the receiver endpoint.

## Expected outputs

Look for the upstream sender’s transmit rate and each client receiver’s measured rate against the configured multicast rate. Receiver rows show how much of the offered stream reached each client. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite mcast \
  --device_list 1.1.open0,lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --post_cleanup_cx
```

### Default multicast group

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite mcast \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --post_cleanup_cx
```

### Custom group, port and video marking

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite mcast \
  --device_list 1.1.open0,1.1.open1 --upstream 1.1.eth2 --duration 30s \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --multicast_tos VI \
  --post_cleanup_cx
```

### Variable sender rate and payload size with a custom TTL

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite mcast \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --mcast_rate 1M-4M --download_pdu 64-1200 \
  --l3 'mcast tos=BE ttl=8 payload_pattern=increasing' \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite mcast \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests mcast --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests mcast --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --post_cleanup_cx
```

## LANforge API references

Look up the multicast group, destination port, TTL, and receiver setting under `set_mc_endp`.

- **Python source.** See `post_add_endp()`, `post_set_mc_endp()`, and `post_set_endp_tos()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_endp`, `set_mc_endp`, and `set_endp_tos` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_endp`, `set_mc_endp`, and `set_endp_tos` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
