#pragma once
#include "engine.hpp"
#include <cstdint>
#include <memory>
#include <string>
#include <vector>

namespace tradert {

constexpr int max_safe_sched_priority = 31; // Starvation safeguard below critical QNX system threads
constexpr std::int64_t max_ipc_timeout_ms = 30000;

enum class SchedPolicy { Default, Fifo, Rr };
enum class SchedScope { Server, Client, Both };

struct SchedConfig {
    SchedPolicy policy = SchedPolicy::Default;
    int priority = -1;               // -1 = system default
    SchedScope scope = SchedScope::Server;
    bool fixed_priority = false;     // FR-36: opt-in _NTO_CHF_FIXED_PRIORITY (disables QNX priority inheritance)
    std::int64_t ipc_timeout_ms = 0; // FR-35: 0 = disabled; 1..30000 bounded TimerTimeout
    size_t dedup_window = 0;         // FR-37: 0 = disabled; bounded duplicate order_id detection
    std::string latch_file;          // FR-34: optional durable watchdog safety latch path
    std::int64_t initial_position = 0; // FR-38: restored verified position from journal
    std::vector<std::int64_t> initial_committed_ids; // FR-37/38: restored committed order IDs
};

struct SchedReport {
    std::string requested_policy = "default";
    int requested_priority = -1;
    std::string scope = "server";
    bool fixed_priority = false;
    std::string effective_policy = "default";
    int effective_priority = -1;
    bool applied = false;
    std::string client_effective_policy = "default";
    int client_effective_priority = -1;
    bool client_applied = false;
    int observed_server_prio_min = -1;
    int observed_server_prio_max = -1;
    std::string note;
};

enum class OutcomeClass {
    ConfirmedExecution,
    ConfirmedRejection,
    UnknownOutcome,
    ServiceUnavailable
};

const char* outcome_class_name(OutcomeClass c);

struct SubmitOutcome {
    Result result{Reason::Invalid, 0, 0};
    OutcomeClass outcome = OutcomeClass::ServiceUnavailable;
    std::string detail;
};

// Shared trivially-copyable IPC wire layout for thread-native, process-isolated, and watchdog QNX IPC.
enum class IpcCmd : int {
    Order = 0,
    KillSwitchOn = 1,
    KillSwitchOff = 2,
    Shutdown = 3,
    Heartbeat = 4,
    InjectDelay = 5, // order.ts_ms = delay_ms (bounded 0..5000)
    InjectHang = 6   // order.ts_ms = hang_ms (bounded 0..10000)
};
struct IpcRequest { IpcCmd cmd; Order order; };

class Transport {
public:
    virtual ~Transport() = default;
    virtual Result submit(const Order&) = 0;
    virtual SubmitOutcome submit_checked(const Order& o) {
        auto r = submit(o);
        return SubmitOutcome{
            r,
            r.reason == Reason::Filled ? OutcomeClass::ConfirmedExecution : OutcomeClass::ConfirmedRejection,
            ""
        };
    }
    virtual void set_kill_switch(bool active) = 0;
    virtual void inject_delay_ms(std::int64_t delay_ms) { (void)delay_ms; }
    virtual void inject_hang_ms(std::int64_t hang_ms, bool after_exec = false) { (void)hang_ms; (void)after_exec; }
    virtual bool uncertain_halted() const noexcept { return false; }
    virtual SchedReport sched_report() const = 0;
};

std::unique_ptr<Transport> make_transport(bool native, Limits limits = {}, const SchedConfig& sched = {});
std::unique_ptr<Transport> make_proc_transport(const std::string& service_name, const SchedConfig& sched = {});
bool native_available();
const char* platform_name();
const char* sched_policy_name(SchedPolicy p);
const char* sched_scope_name(SchedScope s);
SchedPolicy parse_sched_policy(const std::string& s);
SchedScope parse_sched_scope(const std::string& s);
}
