# Generic test case

Run a command on each selected client. Install the command on those clients and keep it running for the sample period. Show the **Generic** tab in the LANforge GUI to collect statistics.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--gen_cmd` — Required command. Templates can use `{port}`, `{ip}`, `{dest}`, and `{interval}`.
- `--ping_dest` — Address substituted for `{dest}`. The default is the IP address of the upstream port.
- `--ping_interval` — Value of `{interval}` in seconds. The default is `1`.
- `--pass_pct` — Required success percentage. Generic can use the percentage of samples with the command running.

## CLI examples

### Run an iperf3 client. Start an iperf3 server on the upstream host first

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite generic \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' \
  --post_cleanup_cx
```

### Set an explicit server and a reporting interval

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite generic \
  --device_list "$client" --duration 30s \
  --ping_dest 192.0.2.50 --ping_interval 2 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip} -i {interval}' \
  --post_cleanup_cx
```

### Run iperf3 in reverse mode from a client bound to its Wi-Fi IP

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite generic \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --gen_cmd 'iperf3 -c {dest} -R -t 0 -B {ip}' --pass_pct 90 \
  --post_cleanup_cx
```

## LANforge API references

The `set_gen_cmd` entry documents the command field. The toolbox expands `{port}`, `{ip}`, `{dest}`, and `{interval}` before sending the command.

- **Python source.** See `post_add_gen_endp()` and `post_set_gen_cmd()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_gen_endp` and `set_gen_cmd` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_gen_endp` and `set_gen_cmd` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
