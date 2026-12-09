# Multicast test case

Send multicast traffic from the port selected with `--upstream` to one receiver on each selected client.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--mcast_group` / `--mcast_port` — Multicast group and UDP destination port. Defaults `224.9.9.9` and `9999`.
- `--mcast_rate` — Sender rate in bps, such as `2M` or `1M-4M`. The default is `1M`.
- `--multicast_tos` — One marking for the sender and receivers. The default is `VO`. A list uses its first value.
- `--upload_pdu` / `--download_pdu` — Payload size in bytes. Use a fixed size such as `1200` or a range such as `64-1472` for random sizes. The default is `-1` (use the MTU).

## Test-specific overrides

Use `--l3` to override shared settings for this test case. See the [Layer 3 override keys](common.md#layer-3-overrides). The sender rate comes from `--mcast_rate`. Use `--download_pdu` for the sender and `--upload_pdu` for the receiver endpoint.

## CLI examples

### Default multicast group

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite mcast \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --post_cleanup_cx
```

### Custom group, port and video marking

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite mcast \
  --device_list "$client,$client2" --upstream "$upstream" --duration 30s \
  --mcast_group 239.1.2.3 --mcast_port 5000 --mcast_rate 2M --multicast_tos VI \
  --post_cleanup_cx
```

### Variable sender rate and payload size with a custom TTL

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite mcast \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --mcast_rate 1M-4M --download_pdu 64-1200 \
  --l3 'mcast tos=BE ttl=8 payload_pattern=increasing' \
  --post_cleanup_cx
```

## LANforge API references

Look up the multicast group, destination port, TTL, and receiver setting under `set_mc_endp`.

- **Python source.** See `post_add_endp()`, `post_set_mc_endp()`, and `post_set_endp_tos()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_endp`, `set_mc_endp`, and `set_endp_tos` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_endp`, `set_mc_endp`, and `set_endp_tos` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
