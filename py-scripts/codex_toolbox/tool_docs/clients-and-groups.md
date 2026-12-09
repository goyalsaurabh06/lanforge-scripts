# Clients and groups

Set `mgr`, `upstream`, and `client` as shown in the [README](../README.md#run-your-first-test).

## Find clients and create stations

```bash
python3 lf_create_station.py --mgr "$mgr" list --device_list all
python3 lf_create_station.py --mgr "$mgr" radios

python3 lf_l3_l4_toolbox.py --mgr "$mgr" stations \
  --num 2 --radio 1.1.wiphy0 --ssid 'Lab Wi-Fi' --security wpa2 \
  --passwd '<password>' --confirm
```

Add the same station options to `suite` to create and test stations in one run. By default, `--num max` fills the free slots on the selected radios and preserves existing stations. With `--radio auto`, the toolbox selects radios by available capacity. A [Station Replacement Plan](../README.md#station-replacement-plan) uses `--pre_cleanup` before the toolbox counts those free slots.

## Run different tests per group

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite udp \
  --group "stations=$client" --group 'phones=android' \
  --group_name stations,phones --group_tests phones=http,ping \
  --upstream "$upstream" --duration 30s --post_cleanup_cx
```

The selected station runs UDP, and the Android group runs HTTP and ping. Repeat `--group_tests` to assign different tests to more groups. The same options work with both roaming commands.

## Save a group and a Wi-Fi profile

```bash
python3 lf_l3_l4_toolbox.py --mgr "$mgr" groups --save --group "stations=$client"
python3 lf_l3_l4_toolbox.py --mgr "$mgr" profiles --save \
  --profile 'lab ssid="Lab Wi-Fi" security=wpa2 passwd=<password>'

python3 lf_l3_l4_toolbox.py --mgr "$mgr" suite udp,ping \
  --group_name stations --profile_name lab --upstream "$upstream" \
  --duration 30s --post_cleanup_cx
```

- `groups`, `profiles`, `dut --list` — List saved entries.
- `groups --create` — Pick clients from a numbered list and name the group.
- `--profile_name lab5g,lab2g` — Connect each group to its corresponding profile in `--group_name` order. A single profile applies to every group.
- `--group_file`, `--profile_file` — Read groups or profiles from specific CSV files.
- `--connect --ssid … --security … --passwd …` — Join selected `--device_list` clients to a network before testing.
- `--pre_cleanup` — Delete all traffic endpoints on the manager and virtual stations outside the selected `--device_list`.
- `--post_cleanup_all` — Delete the run's endpoints and any virtual stations it used, and disconnect the real clients it used.

```bash
python3 lf_create_station.py connect --help
python3 lf_l3_l4_toolbox.py groups --help
python3 lf_l3_l4_toolbox.py dut --help
```
