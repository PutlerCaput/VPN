// One-tap network diagnostics for the client: probe the subscription URL, the
// site API and an external resource, and return a support-friendly report.
// Runs in the browser/Tauri webview (fetch-based; DNS is exercised implicitly).

/**
 * Probe a URL with a timeout. Resolves to { ok, status, ms, error? }.
 * @param {string} url
 * @param {{ timeoutMs?: number, method?: string }} [options]
 */
export async function probe(url, options = {}) {
  const timeoutMs = options.timeoutMs ?? 6000;
  const method = options.method ?? "GET";
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  const start = Date.now();
  try {
    const response = await fetch(url, {
      method,
      cache: "no-store",
      redirect: "follow",
      signal: controller.signal,
    });
    return { ok: response.ok, status: response.status, ms: Date.now() - start };
  } catch (error) {
    const name = error && error.name ? error.name : "error";
    return { ok: false, status: 0, ms: Date.now() - start, error: name };
  } finally {
    clearTimeout(timer);
  }
}

/**
 * Run the standard diagnostics and return a report.
 * @param {{ subscriptionUrl?: string, siteUrl?: string, externalUrl?: string }} [options]
 * @returns {Promise<Array<{ id: string, label: string, ok: boolean, detail: string }>>}
 */
export async function runDiagnostics(options = {}) {
  const subscriptionUrl = options.subscriptionUrl;
  const siteUrl = options.siteUrl ?? "https://cyberdefency.com/releases/latest.json";
  const externalUrl = options.externalUrl ?? "https://api.ipify.org";

  const checks = [];

  if (subscriptionUrl) {
    const r = await probe(subscriptionUrl);
    checks.push({
      id: "subscription",
      label: "Подписка",
      ok: r.ok,
      detail: r.ok ? `${r.ms} мс` : describe(r),
    });
  }

  const site = await probe(siteUrl);
  checks.push({
    id: "site",
    label: "Сайт Cyberdefency",
    ok: site.ok,
    detail: site.ok ? `${site.ms} мс` : describe(site),
  });

  const external = await probe(externalUrl);
  checks.push({
    id: "external",
    label: "Внешний ресурс",
    ok: external.ok,
    detail: external.ok ? `${external.ms} мс` : describe(external),
  });

  return checks;
}

function describe(result) {
  if (result.error === "AbortError") return "таймаут";
  if (result.error) return result.error;
  return `HTTP ${result.status}`;
}

/**
 * Render a report as a human-readable text block for support.
 * @param {Array<{ id: string, label: string, ok: boolean, detail: string }>} checks
 * @returns {string}
 */
export function formatDiagnostics(checks) {
  return checks
    .map((c) => `${c.ok ? "✓" : "✗"} ${c.label}: ${c.detail}`)
    .join("\n");
}
