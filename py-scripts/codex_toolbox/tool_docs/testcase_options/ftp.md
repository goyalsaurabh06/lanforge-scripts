# FTP test case

Transfer files through the LANforge upstream FTP service or an FTP server you specify by URL.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--path` — Path on the FTP server. The default is `/ftp_test.txt`.
- `--dir` — Transfer direction. Use `dl` to download to the client or `ul` to upload from it. The default is `dl`.
- `--dest` — Local file path on the client when the toolbox builds the request from `--upstream`. The default is `/dev/null`.
- `--url` — Full Layer 4 request, such as `dl ftp://192.0.2.50/lab.bin /dev/null`.
- `--file_size` — Size of the file the toolbox recreates on the upstream host, such as `10MB`. By default, the toolbox keeps the existing file or creates a 2 MB file if needed.
- `--ftp_user` / `--ftp_passwd` — Login for the LANforge FTP service and SSH test-file setup.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).

## Test-specific overrides

Use `--l4` to override shared settings for this test case. `--file_size` applies when the toolbox prepares the upstream server. See the [Layer 4 override keys](common.md#layer-4-overrides).

## CLI examples

### Download the default FTP file

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ftp \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --post_cleanup_cx
```

### Download a dedicated test file at a capped rate

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ftp \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --dir dl --path /lab-download.bin --file_size 10MB \
  --url_rate 60 --max_speed 5000000 \
  --post_cleanup_cx
```

### Upload a client file to an FTP account with write access

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ftp \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --dir ul --path /lab-upload.bin --dest /tmp/test.bin \
  --ftp_user '<ftp-user>' --ftp_passwd '<ftp-password>' \
  --post_cleanup_cx
```

### Use an external FTP server with a connection timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite ftp \
  --device_list "$client" --duration 30s \
  --url 'dl ftp://<ftp-user>:<ftp-password>@192.0.2.50/lab.bin /dev/null' \
  --l4 'ftp timeout=5000' \
  --post_cleanup_cx
```

## LANforge API references

The `add_l4_endp` entry documents FTP URL syntax and endpoint fields. The toolbox uses `--file_size` during file setup on the upstream host.

- **Python source.** See `post_add_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
