#!/usr/bin/env bash
# MSS clamping for double-encapsulated VPN traffic on an entry/relay node.
#
# A client packet is wrapped twice (client -> AWG/VLESS -> tunnel -> egress), so
# a full 1500-byte segment fragments. TSPU often drops or throttles fragments.
# Clamping the MSS of forwarded SYN segments to the path MTU (PMTU) keeps the
# tunnel MTU honest without a hard-coded guess.
#
#   bash scripts/mss_clamp.sh            report: applied or not
#   bash scripts/mss_clamp.sh --apply    add the mangle FORWARD rule (idempotent)
#   bash scripts/mss_clamp.sh --check    exit 0 when the rule is present, else 1
#
# Touches only the mangle FORWARD chain (one TCPMSS rule). Set MSS_HARD to a
# fixed value (1280-1460) to clamp to that size instead of PMTU.
set -euo pipefail

IPT="${IPTABLES_BIN:-iptables}"
MSS_HARD="${MSS_HARD:-}"

rule_args=(FORWARD -p tcp --tcp-flags SYN,RST SYN -j TCPMSS)
if [[ -n "$MSS_HARD" ]]; then
  [[ "$MSS_HARD" =~ ^[0-9]{3,4}$ ]] || { echo "MSS_HARD must be 1280-1460" >&2; exit 2; }
  rule_args+=(--set-mss "$MSS_HARD")
else
  rule_args+=(--clamp-mss-to-pmtu)
fi

has_rule() { "$IPT" -t mangle -C "${rule_args[@]}" >/dev/null 2>&1; }

apply() {
  if has_rule; then
    echo "MSS clamp rule already present."
    return 0
  fi
  "$IPT" -t mangle -A "${rule_args[@]}"
  echo "MSS clamp rule added."
}

check() { has_rule; }

MODE=report
case "${1:-}" in
  "") ;;
  --apply) MODE=apply ;;
  --check) MODE=check ;;
  *) echo "usage: mss_clamp.sh [--apply | --check]" >&2; exit 2 ;;
esac

case "$MODE" in
  report) if has_rule; then echo "MSS clamp: on"; else echo "MSS clamp: off"; fi ;;
  apply) apply ;;
  check) if has_rule; then echo "MSS clamp: on"; exit 0; else echo "MSS clamp: off"; exit 1; fi ;;
esac
