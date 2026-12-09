# Ping test case

Measure reachability and packet loss from each client. Show the **Generic** tab in the LANforge GUI to collect these statistics.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--ping_dest` — Destination hostname or IP address. The default is the IP address of the upstream port.
- `--ping_interval` — Seconds between pings. The default is `1`. The Windows ping wrapper uses its own interval.
- `--pass_pct` — Required percentage of replies. The default is `80`.

## CLI examples

### Ping the upstream port

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ping \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --post_cleanup_cx
```

### Ping a specific destination at a half-second interval

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ping \
  --device_list "$client" --duration 30s \
  --ping_dest 192.0.2.1 --ping_interval 0.5 --pass_pct 95 \
  --post_cleanup_cx
```

### Measure reachability at three attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ping \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253 --atten_settle 10 \
  --post_cleanup_cx
```

## LANforge API references

The toolbox creates a Generic endpoint and sets its command for the client's operating system. The endpoint's setup is documented under `add_gen_endp` and `set_gen_cmd`.

- **Python source.** See `post_add_gen_endp()` and `post_set_gen_cmd()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_gen_endp` and `set_gen_cmd` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_gen_endp` and `set_gen_cmd` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
