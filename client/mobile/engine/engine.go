// Package engine wraps Xray-core for Android through gomobile.
//
// The Android VpnService creates the TUN interface and passes its file
// descriptor inside the JSON configuration (`inbounds[].settings.fd`), so no
// inter-process FD transfer is involved.
package engine

import (
	"bytes"
	"sync"

	"github.com/xtls/xray-core/core"
	"github.com/xtls/xray-core/infra/conf/serial"
	_ "github.com/xtls/xray-core/main/distro/all"
)

var (
	mu       sync.Mutex
	instance *core.Instance
)

// Start launches Xray with the given JSON configuration.
func Start(configJSON string) error {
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

// Version reports the bundled Xray-core version.
func Version() string {
	return core.Version()
}
