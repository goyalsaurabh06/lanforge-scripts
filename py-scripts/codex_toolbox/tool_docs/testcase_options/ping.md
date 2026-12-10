# Ping test case

Measure reachability and packet loss from each client. Show the **Generic** tab in the LANforge GUI to collect these statistics.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--ping_dest` — Destination hostname or IP address. The default is the IP address of the upstream port.
- `--ping_interval` — Seconds between pings. The default is `1`. The Windows ping wrapper uses its own interval.
- `--pass_pct` — Required percentage of replies. The default is `80`.

## Expected outputs

Look for sent and received counts, reply percentage, and round-trip latency when replies are measured. A destination with packet loss shows fewer replies than requests. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ping \
  --device_list lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --ping_interval 1 --post_cleanup_cx
```

### Ping the upstream port

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ping \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --post_cleanup_cx
```

### Ping a specific destination at a half-second interval

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ping \
  --device_list 1.1.open0 --duration 30s \
  --ping_dest 172.16.0.1 --ping_interval 0.5 --pass_pct 95 \
  --post_cleanup_cx
```

### Measure reachability at three attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ping \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253 --atten_settle 10 \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite ping \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --ping_interval 1 --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests ping --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --ping_interval 1 --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests ping --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --ping_interval 1 --post_cleanup_cx
```

## LANforge API references

The toolbox creates a Generic endpoint and sets its command for the client's operating system. The endpoint's setup is documented under `add_gen_endp` and `set_gen_cmd`.

- **Python source.** See `post_add_gen_endp()` and `post_set_gen_cmd()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_gen_endp` and `set_gen_cmd` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_gen_endp` and `set_gen_cmd` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
