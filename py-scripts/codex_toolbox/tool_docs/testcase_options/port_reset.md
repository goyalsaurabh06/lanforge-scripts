# Port reset test case

Disconnect selected clients and measure how long they take to return with an IP. Android clients need ADB. A reset-only round runs until its attempts finish. For resets during traffic or in a separate round, see the [mixed-suite examples](../testcases.md#port-reset-with-traffic).

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--reset_count` / `--iterations` — Attempts per client. The default is `5`.
- `--reset_interval` / `--time_int` — Seconds to wait before each reset. The default is `10`.
- `--reset_timeout` — Seconds allowed to reconnect with an IP. The default is `60`.
- `--reset_clients` — Filter the selected clients by port, OS, or another `--device_list` selector. Default uses all selected clients.
- `--pass_pct` — Required percentage of successful reconnects per client. The default is `80`.

## CLI examples

### One reset on a single port

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite port_reset \
  --device_list "$client" \
  --reset_count 1 --reset_interval 5 --reset_timeout 20
```

### Select two ports and reset only the first one

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite port_reset \
  --device_list "$client,$client2" \
  --reset_clients "$client" --reset_count 2 --reset_interval 5 --reset_timeout 10
```

### Use the alternative flag names on one test phone

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite port_reset \
  --device_list "$phone" \
  --iterations 1 --time_int 5 --reset_timeout 20 --pass_pct 100
```

## LANforge API references

The toolbox uses `reset_port` for virtual stations and can use `set_port` to bring other LANforge ports down and back up. The reset count, wait interval, and reconnect timeout are toolbox settings.

- **Python source.** See `post_reset_port()` and `post_set_port()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `reset_port` and `set_port` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `reset_port` and `set_port` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
