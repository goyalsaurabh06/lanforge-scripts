# Test House

## Setup

The examples use manager `10.28.3.23`, attenuators `1.1.3253` and `1.1.3257`, and robot `10.28.3.238` with saved waypoints `1` and `2`. Replace the WPA2 passphrase and confirm the SSID, client ports, and hardware before running a command. For browser and video, register `vivo23` through ADB on the manager. For a robot route, use a client carried by the robot. [Shell setup](testcase_options/common.md#shell-setup) · [Named real devices](clients-and-groups.md#configure-real-devices-by-name)

## Choose a test case

Each page has separate commands for its supported Test House modes.

- [TCP](testcase_options/tcp.md#test-house-examples), [UDP](testcase_options/udp.md#test-house-examples), [TCP over IPv6](testcase_options/tcp6.md#test-house-examples), [UDP over IPv6](testcase_options/udp6.md#test-house-examples), [QoS](testcase_options/qos.md#test-house-examples), and [multicast](testcase_options/mcast.md#test-house-examples)
- [HTTP](testcase_options/http.md#test-house-examples), [FTP](testcase_options/ftp.md#test-house-examples), [browser](testcase_options/browser.md#test-house-examples), and [video](testcase_options/video.md#test-house-examples)
- [Ping](testcase_options/ping.md#test-house-examples) and [Generic command](testcase_options/generic.md#test-house-examples)
- [Port reset](testcase_options/port_reset.md#test-house-examples) at fixed attenuation levels

## Run a suite at fixed attenuation levels

Use `suite` with `--atten_steps` to run the selected test at each dB level. `--atten` selects whole attenuators, and `--atten_settle` controls the wait before the test starts at each level. The toolbox restores the starting levels at the end. [Attenuation options](attenuation.md#run-tests-at-each-db-level)

## Fade between RF paths using attenuators

Use `roam attenuators` to change the signal while the chosen traffic test is running. The recorded setup used one AP, so these examples allow zero roams. For AP-to-AP roaming, map each hop to a separate AP advertising the same SSID and set a positive `--min_roams`. [Attenuator roaming options](attenuation.md#roam-between-aps)

## Drive the robot through the Test House

Use `roam robot` to run the chosen traffic test while the robot drives through its saved waypoints and returns to the dock. Use `--floorplan_json ./coordinates.json` with a Candela Assist floor plan export to plot the route and roam markers. [Robot options](robot.md)

## Shared roaming options

- `--tests` — Comma-separated traffic tests to run during the route. Supply this flag or assign tests to every selected group with `--group_tests`.
- `--cycles` — Number of trips around the route. The default is `1`.
- `--execution` — `parallel` runs the tests together on one route and is the default. `series` runs the route once for each test.
- `--settle` — Wait at the starting position before traffic starts. The default is `10s`.
- `--dwell` — Seconds to wait after each leg. The default is 15 seconds. With robot rotations, the wait applies at each heading.
- `--max_roam_time` — Maximum time allowed for one client roam. The default is 5 seconds.
- `--min_roams` — Minimum number of roams per client per sweep. Robot roaming defaults to `0`. Attenuator roaming defaults to the number of legs in the path, including repeats from `--cycles`.

A roaming sweep ends when its route finishes. Stationary suite duration is set with `--duration`. [Connection and run defaults](testcase_options/common.md#run-and-client-options) · [Sampling and report defaults](testcase_options/common.md#sampling-and-results)
