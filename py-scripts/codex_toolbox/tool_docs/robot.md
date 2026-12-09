# Robot roaming

Set `mgr` and `upstream` as shown in the [README](../README.md#run-your-first-test). Replace the robot IP, waypoint names, and client port with the values for your lab. Select a Wi-Fi client carried by the robot.

```bash
robot_ip=192.0.2.30
robot_client=1.12.wlan0

python3 lf_l3_l4_toolbox.py --mgr "$mgr" roam robot \
  --robot_ip "$robot_ip" --waypoints LabStart,Hallway,LabEnd \
  --cycles 2 --rotations 0,90,180,270 --dwell 10 --time_to_reach 60 \
  --tests udp,ping --device_list "$robot_client" --upstream "$upstream" \
  --post_cleanup_cx
```

The robot returns to the first waypoint at the end of each cycle and heads to the charging dock after the last cycle.

- `--waypoints` — Saved point names in visiting order. Coordinates like `3.2:1.5:90` use metres and degrees.
- `--cycles` — Number of trips around the waypoints.
- `--rotations`, `--dwell` — Set optional headings in degrees and how many seconds to wait at each heading or waypoint.
- `--time_to_reach`, `--settle` — Set the time allowed to reach each waypoint and the wait before traffic starts, respectively.
- `--dock` — Saved charging point. The default is `DockingStation`.
- `--max_roam_time`, `--min_roams` — Set the maximum time in seconds for a roam and the minimum number of roams per client.
- `--floorplan_json` — Use the `coordinates.json` file from Candela Assist to add the robot's route and roam markers to a floor plan.
- `--execution series` — Drive the route once per traffic test.

With rotations enabled, open `*_positions.csv` to see results by heading. Use `suite` if you need to test port resets.

```bash
python3 lf_l3_l4_toolbox.py roam robot --help
```
