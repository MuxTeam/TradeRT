# Architecture — phase 0 baseline

One executable + two Python tools and one validation tool. No backend service.

```mermaid
flowchart LR
    MT5[MT5 tick CSV] --> IMPORT[Python normalization]
    FIX[Synthetic fixture] --> REPLAY[C++ replay CLI]
    IMPORT --> REPLAY
    REPLAY --> T{Transport}
    T --> DIRECT[Direct call]
    T --> IPC[QNX MsgSend / MsgReceive / MsgReply]
    DIRECT --> E[Same risk engine]
    IPC --> E
    E --> AUDIT[Event CSV]
    AUDIT --> VERIFY[Independent invariant check]
    AUDIT --> REPORT[Offline HTML dashboard]
```

- `engine.hpp/cpp`: shared domain types, deterministic risk and simulated fill; no I/O.
- `transport.hpp/cpp`: direct adapter or synchronous native QNX channel; same engine, one server thread and one caller. Not a multi-client exchange.
- `main.cpp`: CSV replay, fixed workload, timing, audit output; one instrument per run.
- `import_mt5.py`: exact integer quote conversion; explicit scale.
- `report.py`: offline report; no server or external scripts.
- `verify_run.py`: independent audit checker for **default limits** and equivalent deterministic results. Native and direct timing may differ; never require a speedup. If limits change, update checker and tests in the same PR.
- `scripts/verify_host.py`: cross-platform host acceptance gate; native must fail on host.

Phase 0 freezes the existing v1 CLI, types, risk policy and CSV. Do not rewrite components just to split files. Phase 1 starts only after common baseline review and approval. QNX SDK and real MT5 data are external inputs; no fake evidence.
