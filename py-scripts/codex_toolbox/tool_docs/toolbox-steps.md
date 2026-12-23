# One step per command, with name files

`examples/toolbox_steps.py` runs one LANforge step per call: create stations, create CXs, start, sample, stop, and clean up. Each step that creates something saves the names to a plain text file with `--out_file`. Later steps read that file with `@file`. You can make your own changes to the AP or the environment between any two steps.

There is no run ID, numbering, or saved state; the text files are the only link between steps. Use [Script example and testcase arguments](script-walkthrough.md) instead when you want numbered suites, several rounds, and one overall report.

## Example

Run from `lanforge-scripts/py-scripts/codex_toolbox`.

```bash
TB="python3 examples/toolbox_steps.py --mgr 192.168.50.103"

# Step 1: create a station and save its name
$TB create_stations --radio 1.1.wiphy3 --num_stations 1 --ssid ax1800_2g \
    --passwd '<wifi-password>' --security wpa2 --replace --out_file stations.txt

# Step 2: your own changes to the AP / environment go here

# Step 3: create UDP CXs from the upstream port to the stations
$TB create_cx --upstream 1.1.eth2 --stations @stations.txt \
    --traffic_type lf_udp --rate_down 10M --rate_up 1M --out_file cxs.txt

# Step 4: run traffic and collect 20 seconds of stats to CSV
$TB start_cx --cx @cxs.txt
$TB monitor --cx @cxs.txt --stations @stations.txt --duration 20 --csv_dir ./out --tag run1
$TB stop_cx --cx @cxs.txt

# Optional cleanup
$TB del_cx --cx @cxs.txt
$TB del_stations --stations @stations.txt
```

After step 1, `stations.txt` holds one name per line, such as `1.1.sta0000`. After step 3, `cxs.txt` holds the CX names, such as `1_sta0000_udp_l3`. Step 4 writes `./out/run1.csv` and its HTML report in `./out`.

## Name lists

`--stations` and `--cx` take any of these:

| Form | Example |
| --- | --- |
| Names separated by commas | `--stations 1.1.sta0000,1.1.sta0001` |
| A file, one name per line (`#` starts a comment) | `--stations @stations.txt` |
| Both | `--stations @stations.txt,1.1.sta0009` |

Every step acts only on the names given. No step starts, stops, or deletes anything else on the manager.

## Steps and options

Options common to all steps go before the step name:

| Option | Default | What it sets |
| --- | --- | --- |
| `--mgr` | `localhost` | LANforge manager |
| `--mgr_port` | `8080` | LANforge JSON API port |
| `--log_level` | `info` | `debug`, `info`, or `warning` |

### create_stations

| Option | Default | What it sets |
| --- | --- | --- |
| `--radio` | the radio plan picks | Radio or radios, such as `1.1.wiphy3` or `1.1.wiphy0,1.1.wiphy1` |
| `--num_stations` | `1` | How many stations to create |
| `--ssid` | required | Network to join |
| `--passwd` | none | Wi-Fi password; leave it out for `open` |
| `--security` | `wpa2` | `open`, `wpa2`, `wpa3`, and the other toolbox security names |
| `--replace` | off | First delete the stations that `--out_file` lists from the last run, by exact name, with their traffic |
| `--out_file` | none | File to save the station names in, one per line |

Station names are the next free ones on the radio, such as `sta0000`. The script prints them either way.

```bash
python3 examples/toolbox_steps.py --mgr 192.168.50.103 create_stations --radio 1.1.wiphy0,1.1.wiphy1 \
    --num_stations 8 --ssid ax1800_5g --passwd '<wifi-password>' --security wpa3 --out_file stations.txt
```

### create_cx

| Option | Default | What it sets |
| --- | --- | --- |
| `--stations` | required | Clients to create traffic on: names or `@file`. Real clients work too, by port or device name. |
| `--upstream` | none | Wired port on the AP side, such as `1.1.eth2` |
| `--traffic_type` | `lf_udp` | `lf_udp`, `lf_tcp`, `lf_udp6`, `lf_tcp6`, or a toolbox test: `qos`, `mcast`, `http`, `ftp`, `ping` |
| `--rate_down` | `1M` | Upstream-to-station rate per station |
| `--rate_up` | `1M` | Station-to-upstream rate per station; `0` turns it off |
| `--out_file` | none | File to save the CX names in, one per line |

Any other option is passed to the toolbox's traffic settings, such as `--multicon 4`, `--tos VO,VI`, `--cx_cnt 2`, `--url_rate 60`, or `--ping_dest 192.168.50.1`. The CXs are created stopped.

```bash
python3 examples/toolbox_steps.py --mgr 192.168.50.103 create_cx --upstream 1.1.eth2 --stations @stations.txt \
    --traffic_type lf_tcp --rate_down 20M --rate_up 2M --multicon 4 --out_file tcp_cxs.txt
python3 examples/toolbox_steps.py --mgr 192.168.50.103 create_cx --upstream 1.1.eth2 --stations @stations.txt \
    --traffic_type qos --rate_down 2M --tos VO,VI,BE,BK --out_file qos_cxs.txt
python3 examples/toolbox_steps.py --mgr 192.168.50.103 create_cx --upstream 1.1.eth2 --stations @stations.txt \
    --traffic_type http --url_rate 60 --out_file http_cxs.txt
```

### start_cx, stop_cx, del_cx

| Step | Option | What it does |
| --- | --- | --- |
| `start_cx` | `--cx` (required) | Starts the CXs |
| `stop_cx` | `--cx` (required) | Stops the CXs |
| `del_cx` | `--cx` (required) | Stops, then deletes the CXs |

Several CX files can run together: `--cx @tcp_cxs.txt,@qos_cxs.txt`.

### monitor

| Option | Default | What it sets |
| --- | --- | --- |
| `--cx` | required | CXs to sample |
| `--stations` | none | Stations to sample too, for Port Manager and Wi-Fi stats |
| `--duration` | `30` | Seconds, or `30s` / `5m` |
| `--interval` | `2` | Seconds between samples |
| `--csv_dir` | `.` | Folder for the CSV and the report |
| `--tag` | `monitor` | CSV name: `<tag>.csv` |
| `--no_report` | off | Write the CSV only, without the HTML report |

`monitor` samples only; it does not start or stop the CXs. Other toolbox sampling options pass through, such as `--no_probe` or `--detailed_csv`.

```bash
python3 examples/toolbox_steps.py --mgr 192.168.50.103 monitor --cx @tcp_cxs.txt,@qos_cxs.txt \
    --stations @stations.txt --duration 2m --interval 1 --csv_dir ./out --tag tcp_qos
```

### del_stations

| Option | What it does |
| --- | --- |
| `--stations` (required) | Deletes these virtual stations and every CX on them, by exact name |

`del_stations` refuses anything that is not a virtual station, such as a real laptop's `1.93.wlan0`. It deletes nothing in that case.
