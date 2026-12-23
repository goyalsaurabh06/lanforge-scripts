# Clients and groups

These commands use the lab manager `192.168.245.117`. Run them from the [toolbox directory](testcase_options/common.md#shell-setup).

## Find clients and create stations

```bash
python3 lf_create_station.py --mgr 192.168.245.117 list --device_list all
python3 lf_create_station.py --mgr 192.168.245.117 radios

python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 stations \
  --num 2 --radio 1.1.wiphy0 --ssid Testing_wpa2 --security wpa2 \
  --passwd '<Wi-Fi passphrase>' --confirm
```

With `--confirm`, the toolbox prints the radio allocation and asks you to approve it. After creation it logs the number of stations created on each radio and warns if any station failed to get an IP address. Run the `list` command above again and look for the new `sta` entries on your SSID. Use a connected station with an IP address and copy its full value from the `port` column, for example `1.1.sta0000`. [Run your first test](../README.md#run-your-first-test)

Add `--pre_cleanup` (also spelled `--precleanup`) to `stations` or `workflow … stations` to remove the existing virtual stations and their traffic on the selected radios before creating new stations. Use an exact radio ID such as `1.1.wiphy0` for a single-radio cleanup. With `--confirm`, the command shows the station IDs it will remove before starting cleanup.

```zsh
read -rs 'wifi_password?Wi-Fi password: '
printf '\n'

python3 lf_l3_l4_toolbox.py --mgr 10.28.3.103 stations \
  --num 4 --radio 1.1.wiphy0 --ssid Robot_Testing --security wpa2 \
  --passwd "$wifi_password" --precleanup --confirm
```

Add the same station options to `suite` to create and test stations in one run. Use the [radio picker or copyable suite command](../README.md#create-clients-on-a-specific-radio) to choose the radio and station count. By default, `--num max` fills the free slots on the selected radios and preserves existing stations. With `--radio auto`, the toolbox selects radios by available capacity. A [Station Replacement Plan](../README.md#station-replacement-plan) uses `--pre_cleanup` before the toolbox counts those free slots.

## Select virtual stations

Use full LANforge port IDs to select specific virtual stations. You can combine them with real device names in the same `--device_list`. The `virtual` selector matches every existing virtual station on the manager. These examples use the `lf` shortcut from [Run staged traffic from the CLI](../README.md#run-staged-traffic-from-the-cli).

```bash
# Select two virtual stations.
lf suite tcp,udp --device_list 1.1.sta0000,1.1.sta0001 --upstream 1.1.eth2

# Mix a virtual station with a real device.
lf suite tcp,ping --device_list 1.1.sta0000,vivo23 --upstream 1.1.eth2

# Select all existing virtual stations.
lf suite tcp --device_list virtual --upstream 1.1.eth2
```

For stations saved under the same run ID, `lf clients` shows their set and position numbers. Use `--clients 1 --select 1,3` to choose stations 1 and 3 from client set 1.

## Configure existing clients

Use `suite --connect` to move selected clients to the test SSID before running traffic. This example reconfigures one existing virtual station and one Linux laptop. Pick ports or names from the client list. To use their current Wi-Fi configuration, supply `--device_list` with your test options as in [Run your first test](../README.md#run-your-first-test).

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list 1.1.open0,lin-16 --connect \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

## Run at maximum client count

Use `--num max` to fill the currently free slots on the selected radios while preserving existing stations. `--radio auto` considers all LANforge radios. Add `--device_list all` to test new stations alongside existing connected clients. With full radios, the suite continues on the existing connected clients.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --num max --radio auto --device_list all \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

## Replace virtual stations

Use `--pre_cleanup --num max` with `--device_list` omitted to test only newly created virtual stations. The command deletes all existing virtual stations and traffic endpoints on the selected manager before counting the free slots. `--confirm` prompts for the radio allocation after that cleanup. [Station Replacement Plan](../README.md#station-replacement-plan)

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --pre_cleanup --num max --radio auto \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

## Configure real devices by name

Real devices include laptops and Android phones running WE-CAN. List them with `--device_list real` and copy their names from the `name` column.

For 802.1X authentication, see [Configure Enterprise Wi-Fi](#configure-enterprise-wi-fi).

```bash
python3 lf_create_station.py --mgr 192.168.245.117 list --device_list real
```

- For a laptop, use its full hostname, such as `lin-16`.
- For an Android phone, use its Interop user name, such as `vivo23`, or its ADB serial. Remote Wi-Fi configuration uses ADB and clears saved Wi-Fi profiles before restarting WE-CAN.
- Names match exactly, ignoring case. Use a LANforge port ID or an ADB serial if two devices share a name.
- Separate names with commas to select multiple devices. Selectors are combined, so `real` selects every real device and `android` selects every Android device.

To configure the devices before testing, use `connect`. For the Android phone running WE-CAN, set `--server_ip` to the LANforge address the phone can reach from the test network. This lab used `172.16.0.1`. [SSID configuration](testcase_options/common.md#configure-an-ssid)

```bash
python3 lf_create_station.py --mgr 192.168.245.117 connect \
  --device_list lin-16,vivo23 --server_ip 172.16.0.1 \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>'
```

Use `suite --connect` to configure the laptop and Android phone and run tests on both in one command. On the Android phone, WE-CAN reports to the upstream port's IP when available and falls back to the manager's address. Set `--server_ip` if WE-CAN needs a different LANforge address. Laptop selection uses the hostname.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list lin-16,vivo23 --connect \
  --ssid Testing_wpa2 --security wpa2 --passwd '<Wi-Fi passphrase>' \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

### Configure Enterprise Wi-Fi

Choose the Enterprise security mode for your SSID with `--security wpa_enterprise`, `--security wpa2_enterprise`, or `--security wpa3_enterprise`. Use your network's EAP method and identity. For password-based EAP, `--passwd` is the EAP password. [Full Wi-Fi and Enterprise flag reference](testcase_options/common.md#wi-fi-and-enterprise-flags)

**Linux laptops and virtual stations.** The toolbox applies the 802.1X settings, including inner authentication, anonymous identity, and certificates when supplied. This WPA2-Enterprise example joins the network using PEAP with MSCHAPv2 and then runs TCP and ping. The CA path is on the client.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list lin-16 --connect --ssid '<Enterprise SSID>' \
  --security wpa2_enterprise --eap_method PEAP --eap_identity '<EAP identity>' \
  --passwd '<EAP password>' --key_mgmt WPA-EAP --pairwise CCMP \
  --phase2 'auth=MSCHAPV2' --ca_cert '<client path to CA certificate>' \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

For EAP-TLS, use `--eap_method TLS`, `--ca_cert`, `--client_cert`, and `--private_key`. Add `--pk_passwd` if the private key is encrypted. Keep the network's EAP identity and key-management settings and omit the PEAP inner-authentication and EAP-password options. The same Enterprise flags work with the standalone `connect` command and when creating virtual stations.

**Android phones running WE-CAN.** The toolbox passes the security mode, EAP method, identity, and password to WE-CAN over ADB. Use the command below for a network that works with those settings. For a network that requires additional 802.1X settings, such as certificate selection or a specified inner method, join it on the phone first and run the suite on the connected device.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite tcp,ping \
  --device_list vivo23 --connect --ssid '<Enterprise SSID>' \
  --security wpa2_enterprise --eap_method PEAP --eap_identity '<EAP identity>' \
  --passwd '<EAP password>' --server_ip 172.16.0.1 \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

**Windows and macOS laptops.** Join the Enterprise SSID using the operating system's Wi-Fi profile. Once connected, run the suite with the laptop hostname in `--device_list` and omit `--connect`.

## Run different tests per group

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite udp \
  --group 'stations=1.1.open0' --group 'phones=vivo23' \
  --group_name stations,phones --group_tests phones=http,ping \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

Station `1.1.open0` runs UDP, and `vivo23` runs HTTP and ping. Repeat `--group_tests` to assign different tests to more groups. The same options work with both roaming commands.

## Save a group and a Wi-Fi profile

A group names the clients to test. A profile names the Wi-Fi settings those clients should use. Save each with its own command, then reference both in a suite.

### Create a group

To pick clients interactively, run the numbered picker. Enter a group name, select client numbers such as `1,3-5`, and enter `q` when you finish. The command prints the selected members and an inline `--group` argument. With `--save`, it writes your selections to `toolbox_groups.csv` in the toolbox directory.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups --create --save
```

To save a group by name or port ID, pass `--group 'NAME=member,member'`. In the second example, `+2@1.1.wiphy0` tells the suite to create two virtual stations when it uses the group with a profile.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups --save --group 'stations=1.1.open0'
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups --save \
  --group 'mixed=lin-16,vivo23,+2@1.1.wiphy0'
```

Use `--pick` with `--save` to save selections by number without prompts. Replace the example numbers with the ones shown by `groups --create` on your manager.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups --pick 'picked=1,3-5' --save
```

List the saved groups to see their selectors and the clients those selectors currently match.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups
```

### Use a saved group in a workflow

Save a virtual-only group or a mixed group using the station ports and real device names you want. Use the same manager as your workflow.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 groups --save \
  --group 'robot-virtual=1.1.sta0000,1.1.sta0001' \
  --group 'robot-mixed=1.1.sta0000,1.1.sta0001,vivo23'
```

Use the [workflow shortcut](../README.md#run-staged-traffic-from-the-cli) to save the mixed group's current ports under the run ID. Then use its client set number for suite creation. The example assumes it is client set #1. `lf clients` shows the number.

```bash
lf clients --group robot-mixed
lf clients
lf suite tcp,udp --clients 1 --upstream 1.1.eth2
lf run tcp,udp --duration 60s --interval 2
```

Use `--group robot-virtual` to save only the virtual stations. `lf suites` lists the suite numbers.

### Create a Wi-Fi profile

Pass `--profile 'NAME key=value …'` with `--save`. Keep the profile definition in one shell argument. The examples save a WPA2-Personal profile named `lab` and a WPA2-Enterprise PEAP profile named `lab-enterprise`. Replace the placeholders with your lab values and use the Enterprise settings supported by your clients. [Configure Enterprise Wi-Fi](#configure-enterprise-wi-fi)

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 profiles --save \
  --profile 'lab ssid=Testing_wpa2 security=wpa2 passwd="<Wi-Fi passphrase>"'

python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 profiles --save \
  --profile 'lab-enterprise ssid="<Enterprise SSID>" security=wpa2_enterprise eap_method=PEAP eap_identity="<EAP identity>" passwd="<EAP password>" key_mgmt=WPA-EAP pairwise=CCMP phase2=auth=MSCHAPV2 ca_cert="<client path to CA certificate>"'
```

Saved profiles, including their passwords, are stored in `toolbox_profiles.csv` in the toolbox directory. This command lists the saved profile names, SSIDs, security modes, and BSSIDs.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 profiles
```

### Save and use a profile BSSID

Add `bssid=AP_RADIO_MAC` inside the quoted `--profile` value. Replace the example BSSID with the MAC address of the AP radio advertising your SSID.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 profiles --save \
  --profile 'lab-ap1 ssid=Testing_wpa2 security=wpa2 passwd="<Wi-Fi passphrase>" bssid=02:11:22:33:44:55'
```

The BSSID is saved with the profile. Add `--use_bssid` when running the suite to apply it to every selected group, or pass group names as in this example. With the default options, clients can join any AP advertising the SSID.

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite udp,ping \
  --group_name stations --profile_name lab-ap1 --use_bssid stations \
  --upstream 1.1.eth2 --duration 30s --post_cleanup_cx
```

On Android, WE-CAN chooses the AP. The Toolbox then checks the connected BSSID and includes only clients on the requested AP in the test group.

### Use a saved group and profile

```bash
python3 lf_l3_l4_toolbox.py --mgr 192.168.245.117 suite udp,ping \
  --group_name stations --profile_name lab --upstream 1.1.eth2 \
  --duration 30s --post_cleanup_cx
```

- `dut --list` — List saved DUT profiles.
- `--profile_name lab5g,lab2g` — Connect each group to its corresponding profile in `--group_name` order. A single profile applies to every group.
- `--use_bssid [GROUPS]` — Apply saved profile BSSIDs to every selected group or a comma-separated list. [Save and use a profile BSSID](#save-and-use-a-profile-bssid)
- `--group_file`, `--profile_file` — Specify alternate CSV paths. Use the same paths when saving, listing, and running tests.
- `--connect --ssid … --security … --passwd …` — Join selected `--device_list` clients to a network before testing.
- `connect --timeout` — Seconds to wait for client IP addresses when using the standalone `connect` command. The default is 120 seconds.
- `--pre_cleanup` — Delete all traffic endpoints on the manager and virtual stations outside the selected `--device_list`.
- `--post_cleanup_all` — Delete the run's endpoints and any virtual stations it used, and disconnect the real clients it used.

```bash
python3 lf_create_station.py connect --help
python3 lf_l3_l4_toolbox.py groups --help
python3 lf_l3_l4_toolbox.py profiles --help
python3 lf_l3_l4_toolbox.py dut --help
```
