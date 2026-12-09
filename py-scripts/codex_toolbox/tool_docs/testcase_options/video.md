# Video test case

Play a reachable stream on Android clients running WE-CAN. Match `--media_source` to the stream format.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

- `--video_url` — URL of a stream that clients can reach. The default is the toolbox's HLS demo stream.
- `--media_source` — `dash`, `smooth_streaming`, `hls` (default), `progressive`, `rtsp`.
- `--media_quality` — `4k`, `8k`, `1080p` (default), `720p`, `360p`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).
- `--l4 'video key=value …'` — Per-test endpoint settings. Use `url=` here for an explicit Layer 4 request.

## Test-specific overrides

Use `--l4` to override shared settings for this test case. Use `--media_source` and `--media_quality` for playback settings. See the [Layer 4 override keys](common.md#layer-4-overrides).

## CLI examples

### HLS at 720p

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite video \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --video_url https://example.com/live.m3u8 --media_source hls --media_quality 720p \
  --post_cleanup_cx
```

### DASH at 1080p

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite video \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --video_url https://example.com/manifest.mpd --media_source dash --media_quality 1080p \
  --post_cleanup_cx
```

### Smooth Streaming at 4k

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite video \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --video_url https://example.com/video.ism/Manifest --media_source smooth_streaming --media_quality 4k \
  --post_cleanup_cx
```

### Progressive MP4 at 360p with endpoint timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite video \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --video_url https://example.com/video.mp4 --media_source progressive --media_quality 360p \
  --l4 'video timeout=5000' \
  --post_cleanup_cx
```

### RTSP at 8k. Use a stream and client that support the selected quality

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite video \
  --device_list "android" --upstream "$upstream" --duration 30s \
  --video_url rtsp://192.0.2.50/live --media_source rtsp --media_quality 8k \
  --post_cleanup_cx
```

## LANforge API references

Look up the video stream flag under `proxy_auth_type` in `add_l4_endp`. The `set_l4_endp` entry lists the codes for media source and quality.

- **Python source.** See `post_add_l4_endp()` and `post_set_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` and `set_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` and `set_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
