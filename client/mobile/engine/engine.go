// Package engine wraps Xray-core for Android through gomobile.
//
// The Android VpnService creates the TUN interface; Xray's Android tun driver
// reads its descriptor from the XRAY_TUN_FD environment variable, so the value
// is exported here right before the core starts.
package engine

import (
	"bytes"
	"fmt"
	"os"
	"strconv"
	"sync"

	"github.com/xtls/xray-core/core"
	"github.com/xtls/xray-core/features/stats"
	"github.com/xtls/xray-core/infra/conf/serial"
	_ "github.com/xtls/xray-core/main/distro/all"
)

var (
	mu       sync.Mutex
	instance *core.Instance
)

// Start launches Xray with the given JSON configuration, TUN descriptor and
// directory that holds geoip.dat / geosite.dat.
func Start(configJSON string, tunFd int32, assetDir string) error {
	if tunFd <= 0 {
		return fmt.Errorf("invalid tun fd %d", tunFd)
	}
	if err := os.Setenv("XRAY_TUN_FD", strconv.Itoa(int(tunFd))); err != nil {
		return err
	}
	if assetDir != "" {
		if err := os.Setenv("XRAY_LOCATION_ASSET", assetDir); err != nil {
			return err
		}
	}
	configuration, err := serial.LoadJSONConfig(bytes.NewReader([]byte(configJSON)))
	if err != nil {
		return err
	}
	server, err := core.New(configuration)
	if err != nil {
		return err
	}
	if err := server.Start(); err != nil {
		return err
	}
	mu.Lock()
	defer mu.Unlock()
	if instance != nil {
		_ = instance.Close()
	}
	instance = server
	return nil
}

// Stop shuts the running instance down.
func Stop() error {
	mu.Lock()
	defer mu.Unlock()
	if instance == nil {
		return nil
	}
	err := instance.Close()
	instance = nil
	return err
}

// Traffic returns cumulative uplink and downlink bytes for the tun inbound.
func Traffic() string {
	mu.Lock()
	server := instance
	mu.Unlock()
	if server == nil {
		return "err:noinstance"
	}
	feature := server.GetFeature(stats.ManagerType())
	if feature == nil {
		return "err:nostatsmanager"
	}
	manager, ok := feature.(stats.Manager)
	if !ok {
		return "err:wrongtype"
	}
	upCounter := manager.GetCounter("outbound>>>proxy>>>traffic>>>uplink")
	downCounter := manager.GetCounter("outbound>>>proxy>>>traffic>>>downlink")
	if upCounter == nil || downCounter == nil {
		return "err:nocounter"
	}
	uplink := upCounter.Value()
	downlink := downCounter.Value()
	return strconv.FormatInt(uplink, 10) + "," + strconv.FormatInt(downlink, 10)
}

// Version reports the bundled Xray-core version.
func Version() string {
	return core.Version()
}
