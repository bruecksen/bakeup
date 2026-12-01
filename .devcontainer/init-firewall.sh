#!/bin/bash
# Default-deny outbound firewall for the dev container, adapted from
# https://github.com/anthropics/claude-code/tree/main/.devcontainer
#
# Allowed: DNS, loopback, the bakeup network (postgres), GitHub, and the
# domains in ALLOWED_DOMAINS. Everything else is rejected. Runs on every
# container start (postStartCommand); re-run with
#   sudo /usr/local/bin/init-firewall.sh
# to refresh IPs of CDN-backed registries if installs start failing.
set -euo pipefail
IFS=$'\n\t'

ALLOWED_DOMAINS=(
  # Claude Code
  api.anthropic.com
  statsig.com
  sentry.io
  claude.ai
  console.anthropic.com
  platform.claude.com
  # GitHub also serves from IPs outside its published /meta ranges
  github.com
  api.github.com
  codeload.github.com
  # Package registries
  registry.npmjs.org
  pypi.org
  files.pythonhosted.org
  # VS Code server and extensions
  marketplace.visualstudio.com
  vscode.blob.core.windows.net
  update.code.visualstudio.com
)

# Keep Docker's embedded DNS (127.0.0.11) NAT rules across the flush
DOCKER_DNS_RULES=$(iptables-save -t nat | grep "127\.0\.0\.11" || true)

iptables -F
iptables -X
iptables -t nat -F
iptables -t nat -X
iptables -t mangle -F
iptables -t mangle -X
ipset destroy allowed-domains 2>/dev/null || true

if [ -n "$DOCKER_DNS_RULES" ]; then
  iptables -t nat -N DOCKER_OUTPUT 2>/dev/null || true
  iptables -t nat -N DOCKER_POSTROUTING 2>/dev/null || true
  echo "$DOCKER_DNS_RULES" | xargs -L 1 iptables -t nat
fi

iptables -A OUTPUT -p udp --dport 53 -j ACCEPT
iptables -A INPUT -p udp --sport 53 -j ACCEPT
iptables -A OUTPUT -p tcp --dport 53 -j ACCEPT
iptables -A INPUT -p tcp --sport 53 -j ACCEPT
iptables -A INPUT -i lo -j ACCEPT
iptables -A OUTPUT -o lo -j ACCEPT

ipset create allowed-domains hash:net

echo "Fetching GitHub IP ranges..."
gh_ranges=$(curl -sf https://api.github.com/meta)
if [ -z "$gh_ranges" ] || ! echo "$gh_ranges" | jq -e '.web and .api and .git' >/dev/null; then
  echo "ERROR: could not fetch GitHub IP ranges"
  exit 1
fi
while read -r cidr; do
  ipset add allowed-domains "$cidr" -exist
done < <(echo "$gh_ranges" | jq -r '(.web + .api + .git)[]' | grep -v ':' | aggregate -q)

for domain in "${ALLOWED_DOMAINS[@]}"; do
  ips=$(dig +short A "$domain" | grep -E '^[0-9]+\.[0-9]+\.[0-9]+\.[0-9]+$' || true)
  if [ -z "$ips" ]; then
    echo "WARNING: could not resolve $domain, skipping"
    continue
  fi
  while read -r ip; do
    ipset add allowed-domains "$ip" -exist
  done <<< "$ips"
done

# The bakeup network: postgres lives here
CONTAINER_NET=$(ip -o -f inet addr show eth0 | awk '{print $4}')
if [ -z "$CONTAINER_NET" ]; then
  echo "ERROR: could not detect container network"
  exit 1
fi
echo "Allowing container network $CONTAINER_NET"
iptables -A INPUT -s "$CONTAINER_NET" -j ACCEPT
iptables -A OUTPUT -d "$CONTAINER_NET" -j ACCEPT

iptables -P INPUT DROP
iptables -P FORWARD DROP
iptables -P OUTPUT DROP

iptables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
iptables -A OUTPUT -m set --match-set allowed-domains dst -j ACCEPT
iptables -A OUTPUT -j REJECT --reject-with icmp-admin-prohibited

# No IPv6 egress at all, apart from loopback
if ip6tables -L >/dev/null 2>&1; then
  ip6tables -F
  ip6tables -A INPUT -i lo -j ACCEPT
  ip6tables -A OUTPUT -o lo -j ACCEPT
  ip6tables -A INPUT -m state --state ESTABLISHED,RELATED -j ACCEPT
  ip6tables -P INPUT DROP
  ip6tables -P FORWARD DROP
  ip6tables -P OUTPUT DROP
fi

echo "Verifying firewall..."
if curl --connect-timeout 5 -s https://example.com >/dev/null 2>&1; then
  echo "ERROR: firewall check failed, example.com is reachable"
  exit 1
fi
if ! curl --connect-timeout 5 -s https://api.github.com/zen >/dev/null 2>&1; then
  echo "ERROR: firewall check failed, api.github.com is not reachable"
  exit 1
fi
echo "Firewall active."
