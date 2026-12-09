# Attenuation

Set `mgr`, `upstream`, and `client` as shown in the [README](../README.md#run-your-first-test). Use the attenuator IDs and module numbers from the **Attenuators** tab in the LANforge GUI.

## Run tests at each dB level

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite udp,ping \
  --device_list "$client" --upstream "$upstream" --duration 30s \
  --atten_steps 20,40,60 --atten 1.1.3253,1.1.3257 --atten_settle 15 \
  --post_cleanup_cx
```

- `--atten_steps 20,40,60` runs the full suite on the same clients at 20, 40, and 60 dB.
- `--atten 1.1.3253,1.1.3257` applies those levels to every module on the two listed attenuators. Omit `--atten` to use all attenuators.
- `--atten_settle 15` waits 15 seconds after each change before starting traffic.

The toolbox writes a separate CSV for each level and restores the starting attenuation when the run ends.

## Roam between APs

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" roam attenuators \
  --hop 'ap1=1.1.3253:0-1' --hop 'ap2=1.1.3257:0+2' \
  --roam_path ap1,ap2,ap1 --cycles 2 --min 0 --max 60 \
  --step_db 5 --step_time 1 --dwell 15 --settle 10s \
  --tests udp,ping --device_list "$client" --upstream "$upstream" \
  --post_cleanup_cx
```

- `--hop NAME=ID:MODULES` — Define one AP's modules. `0-1` is a range, `0+2` selects two modules, and an ID alone selects all its modules. Use each module in one hop.
- `--roam_path`, `--cycles` — Set the AP order and number of trips through it.
- `--min`, `--max` — Set attenuation in dB for the target AP and for the other APs, respectively.
- `--step_db`, `--step_time` — dB per fade step and seconds between steps. Use `--step_up_db` and `--step_down_db` for different step sizes.
- `--settle`, `--dwell` — Set how long to wait before traffic starts and after each leg, respectively.
- `--max_roam_time`, `--min_roams` — Set the maximum time in seconds for a roam and the minimum number of roams per client.

Traffic runs while the toolbox changes attenuation to encourage clients to roam between APs. The toolbox restores the starting levels afterward. Use `suite` if you need to test port resets.

```bash
python3 lf_l3_l4_toolbox.py roam attenuators --help
```

## LANforge API references

Look up `set_attenuator` in **Info → API** in the LANforge GUI for the hardware parameters. The same command is documented in the CLI guide. The Python client lists those parameters in `post_set_attenuator()`. [`lanforge_api.py`](../../../lanforge_client/lanforge_api.py) · [LANforge CLI User Guide](https://www.candelatech.com/lfcli_ug.php)
