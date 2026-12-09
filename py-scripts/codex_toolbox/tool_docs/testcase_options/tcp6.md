# TCP over IPv6 test case

Measure TCP throughput over IPv6 between each client and the wired port selected with `--upstream`. Both ends need working IPv6 connectivity.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--download` / `--upload` — Bits per second. Each direction defaults to `1M`. Set a direction to `0` to disable it, or use a range such as `500K-2M`.
- `--load_mode` — `per_client` (default), `intended` (shared total), or `per_cx` (full rate per connection).
- `--upload_pdu` / `--download_pdu` — Payload size in bytes. Use a fixed size such as `1200` or a range such as `64-1472` for random sizes. The default is `-1` (use the MTU).
- `--multicon` / `--multiconn` — Number of TCP connections per endpoint. The default is `10`.
- `--cx_cnt` / `--multiendp` — Number of endpoints per client for each ToS value. The default is `1`.
- `--tos` — Comma-separated names `BE,BK,VI,VO` or numeric ToS values such as `184`. By default, the endpoint uses its normal marking.
- `--ip_port` — Client-side port. Defaults to `0` with multiple TCP connections and `-1` otherwise.

## Test-specific overrides

Use `--l3` to override shared settings for this test case. See the [Layer 3 override keys](common.md#layer-3-overrides).

## CLI examples

### Bidirectional per-client rate

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp6 \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --download 10M --upload 1M \
  --multicon 4 \
  --post_cleanup_cx
```

### Download only with fixed payload size

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp6 \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --download 5M --upload 0 --download_pdu 1200 \
  --post_cleanup_cx
```

### Upload only with variable rate and payload size

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp6 \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --download 0 --upload 500K-2M --upload_pdu 64-1472 \
  --post_cleanup_cx
```

### Share a total rate across two clients, two markings and two endpoints per marking

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp6 \
  --device_list "$client,$client2" --upstream "$upstream" --duration 30s \
  --load_mode intended --download 20M --upload 2M \
  --tos BE,VO --cx_cnt 2 --multicon 4 \
  --post_cleanup_cx
```

### Apply the full rate to each connection and override the payload pattern

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp6 \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --load_mode per_cx \
  --l3 'tcp6 download=2M upload=500K multiconn=2 payload_pattern=increasing' \
  --post_cleanup_cx
```

## LANforge API references

The `add_endp` entry lists `lf_tcp6` as an endpoint type. It also covers packet sizes, rates, and multiple connections.

- **Python source.** See `post_add_endp()` and `post_set_endp_tos()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_endp` and `set_endp_tos` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_endp` and `set_endp_tos` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
