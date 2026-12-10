# Generic test case

Run a command on each selected client. Install the command on those clients and keep it running for the sample period. Show the **Generic** tab in the LANforge GUI to collect statistics.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--gen_cmd` — Required command. The toolbox substitutes the client interface name for `{port}`, its IP address for `{ip}`, the destination for `{dest}`, and the interval in seconds for `{interval}`.
- `--ping_dest` — Address substituted for `{dest}`. The default is the IP address of the upstream port.
- `--ping_interval` — Value of `{interval}` in seconds. The default is `1`.
- `--pass_pct` — Success threshold as a percentage. The default is `80`. Generic can use the percentage of samples with the command running.

## Expected outputs

Look for the endpoint’s `live %` and `basis` in the summary CSV. The raw samples can include output in `gen.last results` when LANforge supplies it. For an `iperf3` command, look there for the command’s interval results. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command. Start an `iperf3` server on the upstream host and install `iperf3` on the named client.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite generic \
  --device_list lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' --post_cleanup_cx
```

### Run an iperf3 client. Start an iperf3 server on the upstream host first

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite generic \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' \
  --post_cleanup_cx
```

### Set an explicit server and a reporting interval

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite generic \
  --device_list 1.1.open0 --duration 30s \
  --ping_dest 192.0.2.50 --ping_interval 2 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip} -i {interval}' \
  --post_cleanup_cx
```

### Run iperf3 in reverse mode from a client bound to its Wi-Fi IP

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite generic \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --gen_cmd 'iperf3 -c {dest} -R -t 0 -B {ip}' --pass_pct 90 \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md). Run an `iperf3` server on the upstream host and install `iperf3` on the selected clients.

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite generic \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests generic --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests generic --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' --post_cleanup_cx
```

## LANforge API references

The `set_gen_cmd` entry documents the command field. The toolbox expands `{port}`, `{ip}`, `{dest}`, and `{interval}` before sending the command.

- **Python source.** See `post_add_gen_endp()` and `post_set_gen_cmd()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_gen_endp` and `set_gen_cmd` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_gen_endp` and `set_gen_cmd` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
