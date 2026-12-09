# QoS test case

Measure traffic across Wi-Fi access categories. The test uses UDP by default.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--download` / `--upload` — Bits per second. Each direction defaults to `1M`. Set a direction to `0` to disable it, or use a range such as `500K-2M`.
- `--load_mode` — `per_client` (default), `intended` (shared total), or `per_cx` (full rate per connection).
- `--upload_pdu` / `--download_pdu` — Payload size in bytes. Use a fixed size such as `1200` or a range such as `64-1472` for random sizes. The default is `-1` (use the MTU).
- `--multicon` / `--multiconn` — TCP connections per endpoint with `--l3 'qos proto=tcp …'`.
- `--cx_cnt` / `--multiendp` — Number of endpoints per client for each ToS value. The default is `1`.
- `--tos` — Comma-separated names `VO,VI,BE,BK` (default), or numeric ToS values such as `184`.
- `--ip_port` — Client-side port. Defaults to `0` with multiple TCP connections and `-1` otherwise.

## Test-specific overrides

Use `--l3` to override shared settings for this test case. See the [Layer 3 override keys](common.md#layer-3-overrides).

## CLI examples

### Default four access categories with a per-client load

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite qos \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --download 10M --upload 1M \
  --post_cleanup_cx
```

### Voice and video markings with two endpoints per marking

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite qos \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --tos VO,VI --cx_cnt 2 --download 8M --upload 2M \
  --post_cleanup_cx
```

### TCP QoS with separate endpoints and a shared rate

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite qos \
  --device_list "$client,$client2" --upstream "$upstream" --duration 30s \
  --load_mode intended \
  --l3 'qos proto=tcp tos=VO,VI multiconn=4 multiendp=2 download=20M upload=2M' \
  --post_cleanup_cx
```

### Numeric ToS and variable UDP payload size

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite qos \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --tos 184 --download_pdu 64-1472 --download 5M --upload 0 \
  --post_cleanup_cx
```

## LANforge API references

The `add_endp` entry covers endpoint settings. The `set_endp_tos` entry lists named access categories and numeric values.

- **Python source.** See `post_add_endp()` and `post_set_endp_tos()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_endp` and `set_endp_tos` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_endp` and `set_endp_tos` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
