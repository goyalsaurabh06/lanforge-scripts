# FTP test case

Transfer files through the LANforge upstream FTP service or an FTP server you specify by URL.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--path` — Path on the FTP server. The default is `/ftp_test.txt`.
- `--dir` — Transfer direction. Use `dl` to download to the client or `ul` to upload from it. The default is `dl`.
- `--dest` — Local file path on the client when the toolbox builds the request from `--upstream`. The default is `/dev/null`.
- `--url` — Full Layer 4 request, such as `dl ftp://192.0.2.50/lab.bin /dev/null`. By default, the toolbox builds it from the upstream address, FTP login, and path options.
- `--file_size` — Size of the file the toolbox recreates on the upstream host, such as `10MB`. By default, the toolbox keeps the existing file or creates a 2 MB file if needed.
- `--ftp_user` — User for the LANforge FTP service and SSH test-file setup. The built-in default is `lanforge`.
- `--ftp_passwd` — Password for that login. The built-in default is `lanforge`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).

## Test-specific overrides

Use `--l4` to override shared settings for this test case. `--file_size` applies when the toolbox prepares the upstream server. See the [Layer 4 override keys](common.md#layer-4-overrides).

## Expected outputs

Look for attempted URLs, errors, transferred bytes, and average throughput. Use bytes read for a download and bytes written for an upload. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ftp \
  --device_list lin-16 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --dir dl --path /ftp_test.txt --post_cleanup_cx
```

### Download the default FTP file

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ftp \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --post_cleanup_cx
```

### Download a dedicated test file at a capped rate

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ftp \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --dir dl --path /lab-download.bin --file_size 10MB \
  --url_rate 60 --max_speed 5000000 \
  --post_cleanup_cx
```

### Upload a client file to an FTP account with write access

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ftp \
  --device_list 1.1.open0 --upstream 1.1.eth2 --duration 30s \
  --dir ul --path /lab-upload.bin --dest /tmp/test.bin \
  --ftp_user '<ftp-user>' --ftp_passwd '<ftp-password>' \
  --post_cleanup_cx
```

### Use an external FTP server with a connection timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite ftp \
  --device_list 1.1.open0 --duration 30s \
  --url 'dl ftp://<ftp-user>:<ftp-password>@192.0.2.50/lab.bin /dev/null' \
  --l4 'ftp timeout=5000' \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite ftp \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --dir dl --path /ftp_test.txt --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests ftp --device_list 1.2.sta0110,1.2.sta0011 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --dir dl --path /ftp_test.txt --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests ftp --device_list 1.2.wlan0 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --dir dl --path /ftp_test.txt --post_cleanup_cx
```

## LANforge API references

The `add_l4_endp` entry documents FTP URL syntax and endpoint fields. The toolbox uses `--file_size` during file setup on the upstream host.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
