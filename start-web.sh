#!/usr/bin/env bash
set -euo pipefail
cd ./web
exec npm start -- --proxy-config proxy.conf.json
