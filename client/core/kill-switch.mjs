/**
 * Kill switch for the client.
 *
 * When enabled, traffic is only allowed while the tunnel is up; a dropped
 * tunnel blocks everything until either the tunnel recovers or the user
 * disables the switch. The UI subscribes via ``onChange`` to reflect the
 * ``connected`` / ``blocked`` / ``disabled`` state.
 */

/**
 * @typedef {{ enabled: boolean, tunnelUp: boolean }} KillSwitchOptions
 * @typedef {(state: 'disabled'|'connected'|'blocked') => void} StateListener
 */

export class KillSwitch {
  /** @type {boolean} */
  #enabled;
  /** @type {boolean} */
  #tunnelUp;
  /** @type {Set<StateListener>} */
  #listeners = new Set();

  /**
   * @param {Partial<KillSwitchOptions>} [options]
   */
  constructor(options = {}) {
    this.#enabled = options.enabled === true;
    this.#tunnelUp = options.tunnelUp === true;
  }

  /** @returns {boolean} */
  get enabled() {
    return this.#enabled;
  }

  /** @returns {boolean} */
  get tunnelUp() {
    return this.#tunnelUp;
  }

  /** Current state for the UI. */
  get state() {
    if (!this.#enabled) return "disabled";
    return this.#tunnelUp ? "connected" : "blocked";
  }

  /** Should outbound traffic be allowed right now? */
  get trafficAllowed() {
    return !this.#enabled || this.#tunnelUp;
  }

  /**
   * Subscribe to state transitions. Returns an unsubscribe function.
   * @param {StateListener} listener
   * @returns {() => void}
   */
  onChange(listener) {
    this.#listeners.add(listener);
    return () => this.#listeners.delete(listener);
  }

  /** @param {boolean} enabled */
  setEnabled(enabled) {
    const next = enabled === true;
    if (next === this.#enabled) return;
    this.#enabled = next;
    this.#emit();
  }

  /** @param {boolean} up */
  markTunnel(up) {
    const next = up === true;
    if (next === this.#tunnelUp) return;
    this.#tunnelUp = next;
    this.#emit();
  }

  #emit() {
    const state = this.state;
    for (const listener of this.#listeners) listener(state);
  }
}

/**
 * One-shot helper: decide whether traffic may leave the device.
 * @param {{ enabled: boolean, tunnelUp: boolean }} options
 * @returns {boolean}
 */
export function killSwitchAllowsTraffic(options) {
  return !options.enabled || options.tunnelUp;
}
