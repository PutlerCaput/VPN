/**
 * Failover runner for the client.
 *
 * The UI calls :meth:`connect` once and :meth:`switchToNext` when a probe or the
 * sing-box sidecar reports the active transport is blocked. The runner never
 * throws: a failing ``connectFn`` just moves on to the next config.
 */

/**
 * @typedef {import('./subscription.mjs').LinkConfig} LinkConfig
 * @typedef {(config: LinkConfig) => Promise<boolean> | boolean} ConnectFn
 * @typedef {(event: { type: string, config?: LinkConfig, error?: unknown }) => void} EventFn
 */

export class FailoverRunner {
  /**
   * @param {LinkConfig[]} configs ordered by preference
   * @param {ConnectFn} connectFn installs a config, resolves ``true`` on success
   * @param {{ onEvent?: EventFn }} [options]
   */
  constructor(configs, connectFn, { onEvent } = {}) {
    this.configs = [...configs];
    this.connectFn = connectFn;
    this.onEvent = onEvent;
    this.activeIndex = -1;
    this.attempts = 0;
  }

  /** @returns {LinkConfig | null} */
  get current() {
    return this.activeIndex >= 0 ? (this.configs[this.activeIndex] ?? null) : null;
  }

  /**
   * @param {number} index
   * @returns {Promise<LinkConfig | null>}
   */
  async _tryAt(index) {
    const config = this.configs[index];
    if (!config) return null;
    this.attempts += 1;
    try {
      const ok = await this.connectFn(config);
      if (ok) {
        this.activeIndex = index;
        this.onEvent?.({ type: "connected", config });
        return config;
      }
      this.onEvent?.({ type: "failed", config });
    } catch (error) {
      this.onEvent?.({ type: "error", config, error });
    }
    return null;
  }

  /** Walk the list from the top; switches to the first working config. */
  async connect() {
    for (let index = 0; index < this.configs.length; index += 1) {
      const config = await this._tryAt(index);
      if (config) return config;
    }
    this.activeIndex = -1;
    return null;
  }

  /** Move to the next working config, wrapping around, skipping the active one. */
  async switchToNext() {
    const total = this.configs.length;
    if (total === 0) return null;
    const start = this.activeIndex < 0 ? 0 : (this.activeIndex + 1) % total;
    for (let offset = 0; offset < total; offset += 1) {
      const index = (start + offset) % total;
      if (index === this.activeIndex) continue;
      const config = await this._tryAt(index);
      if (config) return config;
    }
    return null;
  }
}
