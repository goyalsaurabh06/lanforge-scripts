# Port reset test case

Disconnect selected clients and measure how long they take to return with an IP. Android clients need ADB. A reset-only round runs until its attempts finish. For resets during traffic or in a separate round, see the [mixed-suite examples](../testcases.md#port-reset-with-traffic).

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--reset_count` / `--iterations` — Attempts per client. The default is `5`.
- `--reset_interval` / `--time_int` — Seconds to wait before each reset. The default is `10`.
- `--reset_timeout` — Seconds allowed to reconnect with an IP. The default is `60`.
- `--reset_clients` — Filter the selected clients by port, OS, or another `--device_list` selector. Default uses all selected clients.
- `--pass_pct` — Required percentage of successful reconnects per client. The default is `80`.

## Expected outputs

Look for one row per recorded reset attempt in `*_port_reset.csv`. The report shows how many attempts reconnected and the reconnect times for successful attempts. The client’s success percentage is the share of its attempts that reconnected within the timeout. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command. The toolbox joins the named laptop to the SSID, then resets its Wi-Fi port once.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset \
  --device_list lin-16 --connect \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --reset_count 1 --reset_interval 5 --reset_timeout 30
```

### One reset on a single port

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset \
  --device_list 1.1.open0 \
  --reset_count 1 --reset_interval 5 --reset_timeout 20
```

### Select two ports and reset only the first one

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset \
  --device_list 1.1.open0,1.1.open1 \
  --reset_clients 1.1.open0 --reset_count 2 --reset_interval 5 --reset_timeout 10
```

### Use the alternative flag names on one test phone

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite port_reset \
  --device_list vivo23 \
  --iterations 1 --time_int 5 --reset_timeout 20 --pass_pct 100
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level)

[Test House setup and hardware references](../test-house.md).

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite port_reset \
  --device_list 1.2.sta0000 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --reset_count 1 --reset_interval 5 --reset_timeout 30
```

Use `suite port_reset` for this test. The roaming commands require a traffic test such as [UDP](udp.md#test-house-examples).

## LANforge API references

The toolbox uses `reset_port` for virtual stations and can use `set_port` to bring other LANforge ports down and back up. The reset count, wait interval, and reconnect timeout are toolbox settings.

- **Python source.** See `post_reset_port()` and `post_set_port()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `reset_port` and `set_port` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `reset_port` and `set_port` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
