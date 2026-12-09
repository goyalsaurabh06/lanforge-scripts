# HTTP test case

Run HTTP transfers against the LANforge upstream service or a server you specify by URL.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--path` — Path on the upstream server. The default is `/`.
- `--dir` — Transfer direction. Use `dl` to download to the client or `ul` to upload from it. The default is `dl`.
- `--dest` — Local file path on the client when the toolbox builds the request from `--upstream`. The default is `/dev/null`.
- `--url` — Full Layer 4 request, such as `dl https://example.com/ /dev/null`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).

## Test-specific overrides

Use `--l4` to override shared settings for this test case. See the [Layer 4 override keys](common.md#layer-4-overrides).

## CLI examples

### Download from the LANforge upstream port

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --dir dl --path / \
  --post_cleanup_cx
```

### Upload a client file to an HTTP server that accepts uploads

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --dir ul --path /upload/test.bin --dest /tmp/test.bin --url_rate 60 \
  --post_cleanup_cx
```

### Download from an explicit HTTPS URL

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --duration 30s \
  --url 'dl https://example.com/ /dev/null' --url_rate 60 \
  --post_cleanup_cx
```

### Set a connection timeout and minimum transfer rate

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --path /lab-test.bin --max_speed 10000000 \
  --l4 'http timeout=5000 min_rate=1000000' \
  --post_cleanup_cx
```

### Use a lab proxy for a reachable URL

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http \
  --device_list "$client" --duration 30s \
  --url 'dl https://example.com/ /dev/null' \
  --l4 'http proxy_server=192.0.2.40 proxy_port=3128' \
  --post_cleanup_cx
```

## LANforge API references

The toolbox passes `--url` to the endpoint's `url` field. To build the request from `--upstream`, it uses `--dir`, `--path`, and `--dest`. The `min_rate` override sets the minimum transfer rate used to evaluate the test.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
