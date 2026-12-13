#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/.."
: "${QNX_TARGET:?Source the SDP 8.0 qnxsdp-env.sh first}"
arch="${1:-gcc_ntox86_64}"
mkdir -p build/qnx
q++ -V "$arch" -std=c++17 -O2 -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp src/main.cpp -o build/qnx/tradert
q++ -V "$arch" -std=c++17 -O2 -Iinclude src/engine.cpp src/transport.cpp src/stress.cpp tests/engine_test.cpp -o build/qnx/engine_test
q++ -V "$arch" -std=c++17 -O2 -Iinclude src/engine.cpp src/transport.cpp src/riskd.cpp -o build/qnx/tradert_riskd
printf 'Cross-build completed; target execution still required.\n'
