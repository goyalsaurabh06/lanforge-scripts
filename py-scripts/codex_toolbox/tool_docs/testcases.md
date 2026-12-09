# Test cases

[Pick a test case for its CLI options and examples](testcase_options/README.md). Set your manager, upstream, and client ports using the [shell setup](testcase_options/common.md#shell-setup).

## Combine test cases

List the test names after `suite`, separated by commas. By default, the toolbox runs them together. Use `--execution series` to run each test in the order listed, one round at a time. Repeat `--l3` or `--l4` to set options for individual tests.

### Run HTTP, FTP, TCP, UDP, multicast, and ping in parallel

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite http,ftp,tcp,udp,mcast,ping \
  --device_list "$client,$client2" --upstream "$upstream" --duration 1m \
  --upload 500K --download 5M --mcast_rate 2M --ping_interval 2 \
  --l3 'tcp multiconn=4 tos=BE' --l3 'udp tos=VI' \
  --l4 'http path=/ url_rate=120' --l4 'ftp url_rate=60' \
  --post_cleanup_cx
```

### Compare IPv4, IPv6, and QoS in separate rounds

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp,udp,tcp6,udp6,qos \
  --device_list "$client" --upstream "$upstream" --duration 30s --execution series \
  --download 10M --upload 1M --download_pdu 512-1472 \
  --l3 'tcp multiconn=4' --l3 'tcp6 multiconn=4' --l3 'qos tos=VO,VI,BE,BK' \
  --post_cleanup_cx
```

### Run browser and video tests on the same Android client

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite browser,video \
  --device_list "$phone" --upstream "$upstream" --execution series --duration 30s \
  --browser_url https://example.com/ --media_source hls --media_quality 720p \
  --video_url https://example.com/live.m3u8 --post_cleanup_cx
```

To run both tests with `--execution parallel`, select at least two eligible phones. The toolbox assigns one app test per phone in each round.

### Run a Generic command and ping together

Start an `iperf3` server on the upstream host for this example.

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite generic,ping \
  --device_list "$client" --upstream "$upstream" --duration 1m \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' --ping_interval 1 --post_cleanup_cx
```

## Port reset with traffic

### Reset during UDP and ping

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite udp,ping,port_reset \
  --device_list "$client,$client2" --upstream "$upstream" --duration 2m \
  --reset_clients "$client" --reset_count 2 --reset_interval 15 --reset_timeout 30 \
  --post_cleanup_cx
```

The toolbox starts reset attempts while traffic is running. A reset already in progress can finish after the traffic duration expires.

### Finish UDP before starting resets

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite udp,port_reset \
  --device_list "$client" --upstream "$upstream" --duration 30s --execution series \
  --reset_count 2 --reset_interval 5 --reset_timeout 20 --post_cleanup_cx
```

## Run all 13 test cases in series

Select IPv6-capable test clients, including an Android phone running WE-CAN, and provide a reachable stream. Install `iperf3` on the selected clients and start an `iperf3` server on the upstream host. The reset round targets the port in `client`.

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" \
  suite tcp,udp,tcp6,udp6,qos,mcast,http,ftp,browser,video,ping,generic,port_reset \
  --device_list "$client,$phone" --upstream "$upstream" --duration 30s --execution series \
  --browser_url https://example.com/ --video_url https://example.com/live.m3u8 \
  --gen_cmd 'iperf3 -c {dest} -t 0 -B {ip}' \
  --reset_clients "$client" --reset_count 1 --reset_timeout 20 --post_cleanup_cx
```

## Combine client groups with attenuation or movement

### Create stations and run a suite at each dB level

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite tcp,ping \
  --num 2 --radio 1.1.wiphy0 --ssid 'Lab Wi-Fi' --security wpa2 --passwd '<password>' \
  --upstream "$upstream" --duration 30s --atten_steps 20,40,60 --atten 1.1.3253 \
  --atten_settle 10 --post_cleanup_cx
```

### Run different tests for each group while fading between APs

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" roam attenuators \
  --hop 'ap1=1.1.3253:0-1' --hop 'ap2=1.1.3257:0-1' --cycles 2 \
  --group "first=$client" --group "second=$client2" --group_name first,second \
  --group_tests first=tcp --group_tests second=udp,ping \
  --upstream "$upstream" --l3 'udp download=5M' --post_cleanup_cx
```

### Drive the same robot route once for each test case

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" roam robot \
  --robot_ip 192.0.2.30 --waypoints LabStart,Hallway --rotations 0,90 --dwell 10 \
  --device_list "$phone" --upstream "$upstream" --tests udp,ping --execution series \
  --l3 'udp download=5M' --post_cleanup_cx
```

Use saved waypoints and a client that the robot carries. Both roaming commands accept traffic test names through `--tests` or `--group_tests`. Use `suite` for port resets.

[Clients and groups](clients-and-groups.md) · [Attenuation options](attenuation.md) · [Robot options](robot.md)
