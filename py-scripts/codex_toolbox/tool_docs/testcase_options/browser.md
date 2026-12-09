# Browser test case

Open a reachable page on Android clients running WE-CAN.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--browser_url` — Page URL. The default is `www.google.com`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).
- `--l4 'browser key=value …'` — Per-test endpoint settings. Use `url=` here for an explicit Layer 4 request.

## Test-specific overrides

Use `--l4` to override shared settings for this test case. `--browser_url` supplies the page by default. See the [Layer 4 override keys](common.md#layer-4-overrides).

## CLI examples

### Open an HTTPS page on the selected Android clients

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite browser \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --browser_url https://example.com/ \
  --post_cleanup_cx
```

### Set the request rate and endpoint timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite browser \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --browser_url https://example.com/ --url_rate 60 \
  --l4 'browser timeout=5000' \
  --post_cleanup_cx
```

### Supply an explicit browser endpoint request

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite browser \
  --device_list "android" --duration 30s \
  --l4 "browser url='dl https://example.com/ /dev/null' timeout=5000" \
  --post_cleanup_cx
```

## LANforge API references

Look up the `proxy_auth_type` bit field in `add_l4_endp` for the real-browser setting. The toolbox enables that setting by default for `browser`.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
