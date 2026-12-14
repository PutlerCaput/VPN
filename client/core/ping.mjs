// Active latency measurement for failover ordering: TCP connect time to a
// config's host:port, then ranking from fastest to slowest.
import net from "node:net";

/** Resolves to connect latency in ms, or null when unreachable/timeout. */
export function measureLatency(host, port, timeoutMs = 3000) {
  return new Promise((resolve) => {
    const start = Date.now();
    const socket = net.connect({ host, port, timeout: timeoutMs });
    let settled = false;
    const done = (value) => {
      if (settled) return;
      settled = true;
      socket.destroy();
      resolve(value);
    };
    socket.once("connect", () => done(Date.now() - start));
    socket.once("timeout", () => done(null));
    socket.once("error", () => done(null));
  });
}

/**
 * Order configs by measured latency (fastest first). Unreachable configs go to
 * the end. `measure` is injectable for tests.
 */
export async function rankByLatency(
  configs,
  { timeoutMs = 3000, measure = measureLatency } = {},
) {
  const measured = await Promise.all(
    configs.map(async (config) => ({
      config,
      latency: await measure(config.host, config.port, timeoutMs),
    })),
  );
  return measured
    .sort((a, b) => (a.latency ?? Infinity) - (b.latency ?? Infinity))
    .map((entry) => entry.config);
}
