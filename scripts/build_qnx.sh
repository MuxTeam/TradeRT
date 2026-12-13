#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${QNX_TARGET:?Source the SDP 8.0 qnxsdp-env.sh first}"
arch="${1:-gcc_ntox86_64}"
mkdir -p build/qnx
q++ -V "$arch" -std=c++17 -D_QNX_SOURCE -O2 -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/journal.cpp src/main.cpp -o build/qnx/tradert
q++ -V "$arch" -std=c++17 -D_QNX_SOURCE -O2 -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/journal.cpp tests/engine_test.cpp -o build/qnx/engine_test
q++ -V "$arch" -std=c++17 -D_QNX_SOURCE -O2 -Iinclude src/engine.cpp src/transport.cpp src/riskd.cpp -o build/qnx/tradert_riskd
q++ -V "$arch" -std=c++17 -D_QNX_SOURCE -O2 -Iinclude src/engine.cpp src/transport.cpp src/watchdog.cpp -o build/qnx/tradert_watchdog
q++ -V "$arch" -std=c++17 -D_QNX_SOURCE -O2 -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp examples/ipc_ping_demo.cpp -o build/qnx/ipc_ping_demo
printf 'Cross-build completed (tradert, engine_test, tradert_riskd, tradert_watchdog, ipc_ping_demo).\n'
