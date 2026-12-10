# Attenuation

Find your attenuator IDs and module numbers in the **Attenuators** tab in the LANforge GUI. [Choose a test case with attenuation examples](test-house.md#choose-a-test-case).

## Run tests at each dB level

- `--atten_steps` — Comma-separated attenuation levels in dB, such as `20,40,60`. By default, the suite runs once at the current attenuation.
- `--atten` — Comma-separated attenuator IDs, such as `1.1.3253,1.1.3257`. The default is `all`. Each selected attenuator applies the same level to all its modules.
- `--atten_settle` — Seconds to wait after changing to each level before starting the test. The default is 20 seconds.

The toolbox writes a separate CSV for each level and restores the starting attenuation when the run ends.

## Roam between APs

To require AP-to-AP roaming, map the two hops to different APs and set the expected number of roams. [UDP attenuator roaming example](testcase_options/udp.md#fade-between-attenuator-paths)

- `--hop` / `--ap_atten` — Required. Define each hop with `NAME=ID:MODULES` and repeat the flag for each hop. Module numbers start at zero. `0-1` selects a range, `0+2` selects two modules, and an ID alone selects all its modules. Assign each module to one hop.
- `--roam_path` — Comma-separated hop names in visiting order. By default, the path follows the order of the `--hop` flags and returns to the first hop.
- `--min_db` — Attenuation for the destination AP. The default is 0 dB.
- `--max_db` — Attenuation for the other APs. The default is 95 dB. Use values that satisfy `0 ≤ min_db < max_db ≤ 95`.
- `--step_db` — Attenuation change per step. The default is 5 dB.
- `--step_up_db` — dB added per step to the hop being left. The default is the `--step_db` value.
- `--step_down_db` — dB removed per step from the destination hop. The default is the `--step_db` value.
- `--step_time` — Time between fade steps. The default is 1 second.

Traffic runs while the toolbox changes attenuation, and the toolbox restores the starting levels afterward. See [shared roaming options and defaults](test-house.md#shared-roaming-options) for `--tests`, `--cycles`, timing, and roam scoring. Use `suite` for port resets.

```bash
python3 lf_l3_l4_toolbox.py roam attenuators --help
```

## LANforge API references

See `add_run_args()` for fixed attenuation flags and `add_parsers()` for roaming flags. [`lf_l3_l4_toolbox.py`](../lf_l3_l4_toolbox.py) · [`toolbox_roaming_standalone.py`](../toolbox_roaming_standalone.py)

Look up `set_attenuator` in **Info → API** in the LANforge GUI for the hardware parameters. The same command is documented in the CLI guide. The Python client lists those parameters in `post_set_attenuator()`. [`lanforge_api.py`](../../../lanforge_client/lanforge_api.py) · [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
