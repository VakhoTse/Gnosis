#!/usr/bin/env bash
set -euo pipefail
cd ./web
exec npm start -- --port 4321 --proxy-config proxy.conf.json

