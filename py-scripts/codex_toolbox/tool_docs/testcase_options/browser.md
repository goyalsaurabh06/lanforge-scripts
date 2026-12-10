# Browser test case

Open a reachable page on Android clients running WE-CAN.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--browser_url` — Page URL. The default is `www.google.com`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).
- `--l4 'browser key=value …'` — Per-test endpoint settings. Use `url=` here for an explicit Layer 4 request.

## Test-specific overrides

Use `--l4` to override shared settings for this test case. `--browser_url` supplies the page by default. See the [Layer 4 override keys](common.md#layer-4-overrides).

## Expected outputs

Look for attempted URLs, request errors, and bytes read on each selected Android client. The results show request and transfer measurements. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command. Select the Android phone by its Interop name. The phone needs an ADB connection and WE-CAN.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite browser \
  --device_list vivo23 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --browser_url https://example.com/ --post_cleanup_cx
```

### Open an HTTPS page on the selected Android clients

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite browser \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --browser_url https://example.com/ \
  --post_cleanup_cx
```

### Set the request rate and endpoint timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite browser \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --browser_url https://example.com/ --url_rate 60 \
  --l4 'browser timeout=5000' \
  --post_cleanup_cx
```

### Supply an explicit browser endpoint request

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite browser \
  --device_list android --duration 30s \
  --l4 "browser url='dl https://example.com/ /dev/null' timeout=5000" \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md). Register `vivo23` through ADB on `10.28.3.23` before using these commands.

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite browser \
  --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --browser_url https://example.com/ --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests browser --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --browser_url https://example.com/ --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests browser --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --browser_url https://example.com/ --post_cleanup_cx
```

## LANforge API references

Look up the `proxy_auth_type` bit field in `add_l4_endp` for the real-browser setting. The toolbox enables that setting by default for `browser`.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
