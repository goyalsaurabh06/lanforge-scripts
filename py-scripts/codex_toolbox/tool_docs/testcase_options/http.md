# HTTP test case

Run HTTP transfers against the LANforge upstream service or a server you specify by URL.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--path` — Path on the upstream server. The default is `/`.
- `--dir` — Transfer direction. Use `dl` to download to the client or `ul` to upload from it. The default is `dl`.
- `--dest` — Local file path on the client when the toolbox builds the request from `--upstream`. The default is `/dev/null`.
- `--url` — Full Layer 4 request, such as `dl https://example.com/ /dev/null`. By default, the toolbox builds it from `--upstream`, `--dir`, `--path`, and `--dest`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).

## Test-specific overrides

Use `--l4` to override shared settings for this test case. See the [Layer 4 override keys](common.md#layer-4-overrides).

## Expected outputs

Look for attempted URLs, errors, transferred bytes, and average throughput in the requested direction. The `basis` column in the summary CSV records the measurements used to score each endpoint. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --dir dl --path / --post_cleanup_cx
```

### Download from the LANforge upstream port

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --dir dl --path / \
  --post_cleanup_cx
```

### Upload a client file to an HTTP server that accepts uploads

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --dir ul --path /upload/test.bin --dest /tmp/test.bin --url_rate 60 \
  --post_cleanup_cx
```

### Download from an explicit HTTPS URL

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --duration 30s \
  --url 'dl https://example.com/ /dev/null' --url_rate 60 \
  --post_cleanup_cx
```

### Set a connection timeout and minimum transfer rate

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --path /lab-test.bin --max_speed 10000000 \
  --l4 'http timeout=5000 min_rate=1000000' \
  --post_cleanup_cx
```

### Use a lab proxy for a reachable URL

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite http \
  --device_list 1.1.open0 --duration 30s \
  --url 'dl https://example.com/ /dev/null' \
  --l4 'http proxy_server=192.0.2.40 proxy_port=3128' \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite http \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --dir dl --path / --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests http --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --dir dl --path / --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests http --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --dir dl --path / --post_cleanup_cx
```

## LANforge API references

The toolbox passes `--url` to the endpoint's `url` field. To build the request from `--upstream`, it uses `--dir`, `--path`, and `--dest`. The `min_rate` override sets the minimum transfer rate used to evaluate the test.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
