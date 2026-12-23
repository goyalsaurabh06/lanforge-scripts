# Script example and testcase arguments

This page has two sections:

- [End-to-end example](#end-to-end-example): the `examples/workflow_api_example.py` commands used for run `lab-002`, in order.
- [Arguments for each testcase](#arguments-for-each-testcase): every argument for each test, what the script sends, the toolbox defaults, and the script option that changes it.

## End-to-end example

These are the commands used for run `lab-002` on 192.168.245.117 (SSID `ASUS_70_GT6`, upstream `1.1.eth3`) on 2026-12-14, in order: create and configure the clients, create CXs in two sets, start each set, and write the overall report. Run them from `lanforge-scripts/py-scripts/codex_toolbox`. Every command uses the same run ID. Only the first needs `--mgr` and the Wi-Fi password.

`--run-id` is optional:

- Without it, a call with the `clients` action starts a new run named by date and time, such as `run-20261214-213000`.
- Every other call continues the latest run.
- Each call prints `Run ID: …` first.

These commands name the run `lab-002` so you can find it later.

### 1. Create and configure the clients

```bash
python3 examples/workflow_api_example.py --run-id lab-002 --mgr 192.168.245.117 \
  --stations 4 --radio 1.1.wiphy0 --ssid ASUS_70_GT6 --password '<wifi-password>' \
  --real test99-Latitude-5480,user-HP-ProBook-445R-G6 --connect_real \
  clients
```

Replace `<wifi-password>` with the SSID's password. The commands the script prints show it masked. This command saved two client sets:

- Client set #1: 4 new virtual stations, `1.1.sta0004` to `1.1.sta0007`, on `1.1.wiphy0`.
- Client set #2: the two laptops, configured on `ASUS_70_GT6`: `1.93.wlan0` (test99-Latitude-5480) and `1.110.wlan0` (user-HP-ProBook-445R-G6).

### 2. Create CX set A

```bash
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 tcp udp multicast --create_only
```

This command created suites #1 tcp, #2 udp, and #3 mcast on both client sets, and kept them stopped.

### 3. Create CX set B

```bash
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 qos ftp http ping --create_only
```

This command created suites #4 qos, #5 ftp, #6 http, and #7 ping on both client sets, and kept them stopped.

### 4. Start set B

```bash
python3 examples/workflow_api_example.py --run-id lab-002 --upstream 1.1.eth3 qos ftp http ping
```

The CXs already existed, so this only ran them. Round #1 ran qos, ftp, http, and ping together for 30 s and passed 40 of 42 verdicts (95.2%). The test99 laptop completed no ftp or http URLs.

### 5. Start set A

```bash
python3 examples/workflow_api_example.py --run-id lab-002 tcp udp multicast
```

Round #2 ran tcp, udp, and mcast together for 30 s and passed 19 of 19 verdicts (100%).

### 6. Create the overall report

```bash
python3 examples/workflow_api_example.py --run-id lab-002 report
```

```text
Report #3 written
.../l3_l4_toolbox_results/workflows/lab-002/steps/report-3/attempt-1/report.html
```

The overall report covers rounds #1 and #2: 59 of 61 verdicts passed (96.7%). The report folder also holds `overall_by_test.csv`, `overall_by_client.csv`, and `scenario_summary.csv`.

To see everything saved under the run ID, run `python3 examples/workflow_api_example.py --run-id lab-002 info`.

## Arguments for each testcase

Every example here is a `workflow_api_example.py` command. A test's settings apply when the script creates its suite. The tables below show:

- **Script sends**: what the script uses when you give no option.
- **Toolbox default**: what applies when nothing sets the argument.
- **Change it with**: the script option that sets it.

The examples leave out `--run-id`, so they apply to the latest run. Add `--run-id NAME` to choose one.

Two script options carry the per-test settings, and both can be repeated:

- `--l3 'TEST key=value ...'` for tcp, udp, qos, mcast, tcp6, and udp6.
- `--l4 'TEST key=value ...'` for http and ftp.

Their values replace the script's own for that test only. A test that is already saved is not created again. To create it again with other settings, add `--again`: the test gets a new suite number, and its round runs the new suite.

### Options for every test

| Script option | Default | What it sets |
| --- | --- | --- |
| `--upstream PORT` | none (required to create a suite) | The wired LANforge port on the AP side, such as `1.1.eth3`. It is the traffic peer for L3 tests, the server for http and ftp, the default ping destination, and the multicast sender. |
| `--upload RATE` | `1M` | Client-to-upstream rate per client for tcp, udp, qos, tcp6, and udp6 (unless `--l3` sets `upload`) |
| `--mcast_rate RATE` | `1M` | Multicast sender rate |
| `--clients SETS` | every client set | Client set numbers to create the suites on, such as `2` |
| `--again` | off | Create the tests named as new suites even when they are saved |
| `--create_only` | off | Create the CXs of the tests named and run nothing |
| `--parallel` / `--series` | `--parallel` | All tests named in one call as one round, or one round per test |
| `run` with `--suites NUMBERS` | every suite | Action: one round of the saved suites by number, such as `--suites 1,8 run` |
| `--duration TIME` | `30s` (`90s` with `--port_reset`) | Sampling time per round |
| `--interval SECONDS` | `2` | Seconds between samples |
| `--select POSITIONS` | every client | Client positions for the round, as numbered by `info` (such as `1,5`) |
| `--pass_pct PERCENT` | `80` | Success threshold for each endpoint in the round |
| `--port_reset` | off | Port-reset `--reset_clients` while the round runs |
| `--reset_clients POSITIONS` | `1` | Client positions to reset |
| `--reset_count N` | `2` | Resets per client |
| `--reset_interval SECONDS` | `20` | Seconds before each reset |
| `--reset_timeout SECONDS` | `60` | Seconds a client has to reconnect; later counts as a failed reset |

### tcp

IPv4 TCP traffic between each client and `--upstream`: 1 endpoint per client.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `download` | `5M` | `1M` | `--l3 'tcp download=20M'` | Upstream-to-client rate per client. `0` turns the direction off; a range such as `500K-2M` varies it. |
| `upload` | `--upload` (`1M`) | `1M` | `--upload 2M` or `--l3 'tcp upload=2M'` | Client-to-upstream rate per client |
| `multiconn` | not set | `10` | `--l3 'tcp multiconn=4'` | TCP connections per endpoint |
| `multiendp` | not set | `1` | `--l3 'tcp multiendp=2'` | Endpoints per client for each ToS value |
| `tos` | not set | normal marking | `--l3 'tcp tos=VI'` | `BE,BK,VI,VO` or numeric values such as `184` |
| `ttl`, `payload_pattern`, `use_checksum` | not set | unset | `--l3 'tcp ttl=64'` | Endpoint settings passed to LANforge |

Scored on received rate against configured rate in each direction; the worse direction counts.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 tcp                                         # script settings
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l3 'tcp download=20M upload=2M multiconn=4' tcp --again
```

### udp

IPv4 UDP traffic between each client and `--upstream`: 1 endpoint per client.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `download` | `2M` | `1M` | `--l3 'udp download=10M'` | Upstream-to-client rate per client |
| `upload` | `--upload` (`1M`) | `1M` | `--upload 0` or `--l3 'udp upload=0'` | Client-to-upstream rate per client; `0` turns it off |
| `multiendp` | not set | `1` | `--l3 'udp multiendp=2'` | Endpoints per client for each ToS value |
| `tos` | not set | normal marking | `--l3 'udp tos=VO'` | `BE,BK,VI,VO` or numeric values |
| `ttl`, `payload_pattern`, `use_checksum` | not set | unset | `--l3 'udp payload_pattern=random'` | Endpoint settings passed to LANforge |

Scored on received rate against offered rate in each direction; the worse direction counts.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 udp
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l3 'udp download=10M upload=0 tos=VO' udp --again
```

### qos

UDP traffic in four Wi-Fi access categories: 4 endpoints per client, one for each ToS value.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `tos` | `VO,VI,BE,BK` | `VO,VI,BE,BK` | `--l3 'qos tos=VO,VI'` | Access categories; one endpoint for each |
| `download` | `2M` | `1M` | `--l3 'qos download=8M'` | Upstream-to-client rate per client |
| `upload` | `--upload` (`1M`) | `1M` | `--l3 'qos upload=1M'` | Client-to-upstream rate per client |
| `multiendp` | not set | `1` | `--l3 'qos multiendp=2'` | Endpoints per client for each ToS value |
| `proto` | not set | `udp` | `--l3 'qos proto=tcp'` | Traffic protocol for the access categories |
| `multiconn` | not set | `1` | `--l3 'qos multiconn=2'` | TCP connections per endpoint, with `proto=tcp` |

Each access category is scored on its own endpoint. The report shows `qos-VO`, `qos-VI`, `qos-BE`, and `qos-BK` separately.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 qos
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l3 'qos tos=VO,VI multiendp=2 download=8M' qos --again
```

### mcast (or multicast)

One multicast sender on `--upstream` and one receiver on each client. The sender is counted as an endpoint and shown as the multicast sender in the overall report.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `mcast_rate` | `--mcast_rate` (`1M`) | `1M` | `--mcast_rate 2M` | Sender rate, fixed or a range such as `1M-4M` |
| `mcast_group` | not set | `224.9.9.9` | `--mcast_group 239.1.2.3` | Multicast group |
| `mcast_port` | not set | `9999` | `--mcast_port 5000` | UDP destination port |
| `multicast_tos` | not set | `VO` | `--multicast_tos VI` | One marking for the sender and receivers |
| `ttl` | not set | `32` | `--l3 'mcast ttl=8'` | Multicast time to live |

Scored on each receiver's rate against the sender rate.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 multicast
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --mcast_rate 2M --mcast_group 239.1.2.3 --mcast_port 5000 --multicast_tos VI multicast --again
```

### http

HTTP transfers from the LANforge upstream web service: 1 endpoint per client.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `url_rate` | `120` | `600` | `--l4 'http url_rate=60'` | Requests per 10 minutes |
| `dir` | not set | `dl` | `--l4 'http dir=ul'` | `dl` downloads to the client, `ul` uploads from it |
| `path` | not set | `/` | `--l4 'http path=/index.html'` | Path on the upstream server |
| `url` | not set | built from `--upstream` and `path` | `--l4 "http url='dl https://example.com/ /dev/null'"` | A full request; quote a value that has spaces |
| `max_speed` | not set | `0` (unlimited) | `--l4 'http max_speed=5000000'` | Speed limit in bits per second |
| `min_rate` | not set | none | `--l4 'http min_rate=1000000'` | Minimum bits per second used to score the endpoint |
| `timeout` | not set | `10000` | `--l4 'http timeout=5000'` | Connection timeout in milliseconds |

Scored on completed URLs and transferred bytes; the `basis` column of the summary CSV shows what was used.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 http
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l4 'http url_rate=60 path=/index.html' http --again
```

### ftp

FTP transfers from the LANforge upstream FTP service: 1 endpoint per client.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `url_rate` | `60` | `600` | `--l4 'ftp url_rate=30'` | Requests per 10 minutes |
| `file_size` | not set | keeps the existing file, or creates 2 MB | `--file_size 10MB` | Recreates the test file on the upstream host at this size |
| `dir` | not set | `dl` | `--l4 'ftp dir=ul'` | `dl` downloads to the client, `ul` uploads from it |
| `path` | not set | `/ftp_test.txt` | `--l4 'ftp path=/big.bin'` | File on the FTP server |
| `url` | not set | built from the upstream address, login, and path | `--l4 "ftp url='dl ftp://192.0.2.50/lab.bin /dev/null'"` | A full request |
| `max_speed` | not set | `0` (unlimited) | `--l4 'ftp max_speed=5000000'` | Speed limit in bits per second |
| `timeout` | not set | `10000` | `--l4 'ftp timeout=5000'` | Connection timeout in milliseconds |

Scored on completed URLs and transferred bytes (bytes read for a download, bytes written for an upload).

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 ftp
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --file_size 10MB --l4 'ftp url_rate=30' ftp --again
```

### ping

Ping from each client: 1 endpoint per client, shown in the Generic tab of the LANforge GUI.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `ping_dest` | not set | the IP address of `--upstream` | `--ping_dest 192.168.50.1` | Destination host or IP address |
| `ping_interval` | not set | `1` | `--ping_interval 0.5` | Seconds between pings |
| `pass_pct` | not set | `80` | `--pass_pct 95` (on the round) | Required percentage of replies |

Scored on replies against pings sent; the report also gives the round-trip time.

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 ping
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --ping_dest 192.168.50.1 --ping_interval 0.5 --pass_pct 95 ping --again
```

### tcp6

Same as tcp, over IPv6: 1 endpoint per client. The clients and the upstream port need usable IPv6 addresses; on lab-002's network they had link-local addresses only.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `download` | `5M` | `1M` | `--l3 'tcp6 download=10M'` | Upstream-to-client rate per client |
| `upload` | `--upload` (`1M`) | `1M` | `--l3 'tcp6 upload=2M'` | Client-to-upstream rate per client |
| `multiconn` | not set | `10` | `--l3 'tcp6 multiconn=4'` | TCP connections per endpoint |
| `multiendp`, `tos`, `ttl` | not set | as tcp | `--l3 'tcp6 tos=VI'` | As tcp |

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 tcp6
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l3 'tcp6 download=10M multiconn=4' tcp6 --again
```

### udp6

Same as udp, over IPv6: 1 endpoint per client. It has the same IPv6 address requirement as tcp6.

| Argument | Script sends | Toolbox default | Change it with | What it sets |
| --- | --- | --- | --- | --- |
| `download` | `2M` | `1M` | `--l3 'udp6 download=5M'` | Upstream-to-client rate per client |
| `upload` | `--upload` (`1M`) | `1M` | `--l3 'udp6 upload=0'` | Client-to-upstream rate per client |
| `multiendp`, `tos`, `ttl` | not set | as udp | `--l3 'udp6 tos=VO'` | As udp |

```bash
python3 examples/workflow_api_example.py --upstream 1.1.eth3 udp6
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --l3 'udp6 download=5M upload=0' udp6 --again
```

### Several tests, client sets, and suite numbers

```bash
# Settings for several tests at once: repeat --l3 / --l4, one per test
python3 examples/workflow_api_example.py --upstream 1.1.eth3 \
  --l3 'tcp download=20M' --l3 'udp download=10M' --l4 'http url_rate=60' tcp udp http --again --create_only

# CXs on client set #2 only (the real laptops), then run them
python3 examples/workflow_api_example.py --upstream 1.1.eth3 --clients 2 tcp --again

# One round of chosen saved suites by number, on clients 1 and 5 only, with a 90% threshold
python3 examples/workflow_api_example.py --suites 1,8 --select 1,5 --pass_pct 90 run

# Several tests in one round, one round each, or with port reset
python3 examples/workflow_api_example.py tcp udp multicast
python3 examples/workflow_api_example.py tcp udp multicast --series
python3 examples/workflow_api_example.py ping --port_reset --reset_clients 1,5
```

After `--again`, two suites run the same test. Run either one by its number with `--suites N run`; `info` lists every suite number.
