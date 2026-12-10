# Robot roaming

Select the Wi-Fi client carried by the robot before starting the run. [Choose a test case with a robot example](test-house.md#choose-a-test-case).

The robot returns to the first waypoint at the end of each cycle and heads to the charging dock after the last cycle.

## Robot options

- `--robot_ip` — Required. The Reeman robot's IP address, such as `10.28.3.238`.
- `--waypoints` — Required. Comma-separated saved point names or coordinates in visiting order. Coordinates such as `3.2:1.5:90` use metres and degrees.
- `--rotations` — Comma-separated headings in degrees, such as `0,90`. By default, the toolbox requests no extra turns. When set, `--dwell` applies at each heading.
- `--max_wait_time` — Maximum seconds to wait for arrival on each move, including the return to the dock. The default is 60 seconds.
- `--dock` — Saved charging point. The default is `DockingStation`.
- `--floorplan_json` — Optional path to a Candela Assist `coordinates.json` export. The toolbox uses it to plot the route and roam markers. No floor plan file is selected by default.

See [shared roaming options and defaults](test-house.md#shared-roaming-options) for `--tests`, `--cycles`, timing, and roam scoring. With rotations enabled, open `*_positions.csv` to see results by heading. Use `suite` for port resets.

```bash
python3 lf_l3_l4_toolbox.py roam robot --help
```

See `add_parsers()` for the flag definitions and `RobotSweep` for the navigation behavior. [`toolbox_roaming_standalone.py`](../toolbox_roaming_standalone.py)
