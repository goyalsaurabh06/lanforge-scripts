# Video test case

Play a reachable stream on Android clients running WE-CAN. Match `--media_source` to the stream format.

[Set up your shell and review the shared options.](common.md#shell-setup)

## CLI options

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results)

- `--video_url` — URL of a stream that clients can reach. The default is `https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8`.
- `--media_source` — `dash`, `smooth_streaming`, `hls` (default), `progressive`, `rtsp`.
- `--media_quality` — `4k`, `8k`, `1080p` (default), `720p`, `360p`.
- `--url_rate` — Requests per 10 minutes. The default is `600`.
- `--max_speed` — Speed limit in bits per second. The default is `0` (unlimited).
- `--l4 'video key=value …'` — Per-test endpoint settings. Use `url=` here for an explicit Layer 4 request.

## Test-specific overrides

Use `--l4` to override shared settings for this test case. Use `--media_source` and `--media_quality` for playback settings. See the [Layer 4 override keys](common.md#layer-4-overrides).

## Expected outputs

Look for transferred bytes, attempted URLs, and errors. Check the summary CSV’s `basis` column for playback diagnostics, including `URL traffic without video playback` when URL activity is detected without playback. [Run files and terminal output](common.md#expected-outputs)

## CLI examples

### Configure an SSID and run the test

Replace the [Wi-Fi passphrase](common.md#configure-an-ssid) before running the command. Select the Android phone by its Interop name. The phone needs an ADB connection, WE-CAN, and a reachable stream URL.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list vivo23 --connect --upstream 1.1.eth2 --duration 30s \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --video_url https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 --media_source hls --media_quality 720p --post_cleanup_cx
```

### HLS at 720p

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --video_url https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 --media_source hls --media_quality 720p \
  --post_cleanup_cx
```

### DASH at 1080p

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --video_url https://example.com/manifest.mpd --media_source dash --media_quality 1080p \
  --post_cleanup_cx
```

### Smooth Streaming at 4k

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --video_url https://example.com/video.ism/Manifest --media_source smooth_streaming --media_quality 4k \
  --post_cleanup_cx
```

### Progressive MP4 at 360p with endpoint timeout

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --video_url https://example.com/video.mp4 --media_source progressive --media_quality 360p \
  --l4 'video timeout=5000' \
  --post_cleanup_cx
```

### RTSP at 8k. Use a stream and client that support the selected quality

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite video \
  --device_list android --upstream 1.1.eth2 --duration 30s \
  --video_url rtsp://192.0.2.50/live --media_source rtsp --media_quality 8k \
  --post_cleanup_cx
```

## Test House examples

[Fixed attenuation defaults](../attenuation.md#run-tests-at-each-db-level) · [Attenuator roaming defaults](../attenuation.md#roam-between-aps) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test House setup and hardware references](../test-house.md). Register `vivo23` through ADB on `10.28.3.23` before using these commands.

### Run at fixed attenuation levels

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 suite video \
  --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --video_url https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 \
  --media_source hls --media_quality 720p --post_cleanup_cx
```

### Fade between attenuator paths

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam attenuators \
  --hop 'path1=1.1.3253' --hop 'path2=1.1.3257' --roam_path path1,path2,path1 \
  --min_db 0 --max_db 60 --step_db 5 --step_time 1 --dwell 15 --min_roams 0 \
  --tests video --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth3 \
  --video_url https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 \
  --media_source hls --media_quality 720p --post_cleanup_cx
```

### Run along the robot route

```bash
python3 lf_l3_l4_toolbox.py --mgr 10.28.3.23 roam robot \
  --robot_ip 10.28.3.238 --waypoints 1,2 --dock DockingStation \
  --rotations 0,90 --dwell 10 --max_wait_time 90 --settle 10s \
  --tests video --device_list vivo23 --connect \
  --ssid Asus_2G --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 \
  --video_url https://test-streams.mux.dev/x36xhzz/x36xhzz.m3u8 \
  --media_source hls --media_quality 720p --post_cleanup_cx
```

## LANforge API references

Look up the video stream flag under `proxy_auth_type` in `add_l4_endp`. The `set_l4_endp` entry lists the codes for media source and quality.

- **Python source.** See `post_add_l4_endp()` and `post_set_l4_endp()`. [`lanforge_api.py`](../../../../lanforge_client/lanforge_api.py)
- **CLI User Guide.** Find `add_l4_endp` and `set_l4_endp` for the native command syntax and field descriptions. [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
- **LANforge GUI.** Open **Info → API** and look up `add_l4_endp` and `set_l4_endp` for your installation.

[Test case index](README.md) · [Combined examples](../testcases.md#combine-test-cases)
