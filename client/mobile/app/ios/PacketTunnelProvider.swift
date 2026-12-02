import NetworkExtension
import os

/// Packet Tunnel Provider for the iOS Network Extension.
///
/// Lives in a separate target that shares an App Group with the main app.
/// The main app writes the sing-box client config into the shared container;
/// this provider reads it and starts the tunnel via the sing-box engine
/// (flutter_sing_box native side) or NEPacketTunnelNetworkSettings.
final class PacketTunnelProvider: NEPacketTunnelProvider {

    private let log = OSLog(subsystem: "com.cyberdefency.vpn", category: "tunnel")

    override func startTunnel(options: [String: NSObject]?, completionHandler: @escaping (Error?) -> Void) {
        os_log("startTunnel", log: log, type: .info)

        // App Group: same identifier as in the main app entitlements.
        let defaults = UserDefaults(suiteName: "group.com.cyberdefency.vpn")
        let config = defaults?.string(forKey: "singbox_config") ?? "{}"
        _ = config

        // sing-box (flutter_sing_box) is started from the main app before the
        // extension runs; here we install the tunnel settings and report ready.
        let settings = NEPacketTunnelNetworkSettings(tunnelRemoteAddress: "172.19.0.1")
        settings.mtu = 1400

        let proxySettings = NEProxySettings()
        proxySettings.httpEnabled = false
        proxySettings.httpsEnabled = false
        settings.proxySettings = proxySettings

        setTunnelNetworkSettings(settings) { error in
            completionHandler(error)
        }
    }

    override func stopTunnel(with reason: NEProviderStopReason, completionHandler: @escaping () -> Void) {
        os_log("stopTunnel: %{public}ld", log: log, type: .info, reason.rawValue)
        completionHandler()
    }

    override func handleAppMessage(_ messageData: Data, completionHandler: ((Data?) -> Void)?) {
        completionHandler?(messageData)
    }
}
