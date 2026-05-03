#!/usr/bin/env bash
set -euo pipefail
sudo firewall-cmd --permanent --add-port=8004/tcp
sudo firewall-cmd --permanent --add-port=8006/tcp
sudo firewall-cmd --reload
sudo firewall-cmd --list-ports
