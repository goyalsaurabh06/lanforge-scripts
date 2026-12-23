# Test case CLI options

[Open the searchable HTML guide](../../cli_guide.html).

[Set up your shell and find shared flags](common.md#shell-setup), then choose a test case.

Each test case includes a command that [configures an SSID](common.md#configure-an-ssid) and selects an existing device by name.

See [Test House setup](../test-house.md) for the hardware shared by the individual test case examples. Each test case page lists its supported attenuation and robot modes separately.

[Connection and run defaults](common.md#run-and-client-options) · [Sampling and report defaults](common.md#sampling-and-results) · [Expected outputs](common.md#expected-outputs) · [Attenuation defaults](../attenuation.md) · [Robot defaults](../robot.md#robot-options) · [Shared roaming defaults](../test-house.md#shared-roaming-options)

[Test Suite Plan](../../README.md#test-suite-plan) · [Station Replacement Plan](../../README.md#station-replacement-plan)

## Client creation and configuration

- [Create a virtual station](../clients-and-groups.md#find-clients-and-create-stations) · [Choose a specific radio and station count](../../README.md#create-clients-on-a-specific-radio) · [Fill available station slots](../clients-and-groups.md#run-at-maximum-client-count) · [Replace existing virtual stations](../clients-and-groups.md#replace-virtual-stations)
- [Configure existing clients](../clients-and-groups.md#configure-existing-clients) · [Configure real laptops and phones](../clients-and-groups.md#configure-real-devices-by-name) · [Configure Enterprise Wi-Fi](../clients-and-groups.md#configure-enterprise-wi-fi)
- [Create a group](../clients-and-groups.md#create-a-group) · [Create a Wi-Fi profile](../clients-and-groups.md#create-a-wi-fi-profile) · [Use a saved group and profile](../clients-and-groups.md#use-a-saved-group-and-profile)

## Choose a test case

| Layer or task | Test cases |
| --- | --- |
| Layer 3 throughput | [TCP](tcp.md), [UDP](udp.md), [TCP over IPv6](tcp6.md), [UDP over IPv6](udp6.md), [QoS](qos.md), [Multicast](mcast.md) |
| Layer 4 traffic | [HTTP](http.md), [FTP](ftp.md), [Browser](browser.md), [Video](video.md) |
| Generic | [Ping](ping.md), [Generic command](generic.md) |
| Port operations | [Port reset](port_reset.md) |

[Combine test cases, groups, and movement](../testcases.md#combine-test-cases) · [Toolbox quick start](../../README.md)
