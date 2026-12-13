#pragma once
#include "engine.hpp"
#include <memory>
#include <string>

namespace tradert {

constexpr int max_safe_sched_priority = 31; // Starvation safeguard below critical QNX system threads

enum class SchedPolicy { Default, Fifo, Rr };
enum class SchedScope { Server, Client, Both };

struct SchedConfig {
    SchedPolicy policy = SchedPolicy::Default;
    int priority = -1; // -1 = system default
    SchedScope scope = SchedScope::Server;
};

struct SchedReport {
    std::string requested_policy = "default";
    int requested_priority = -1;
    std::string scope = "server";
    std::string effective_policy = "default";
    int effective_priority = -1;
    bool applied = false;
    std::string client_effective_policy = "default";
    int client_effective_priority = -1;
    bool client_applied = false;
    std::string note;
};

// Shared trivially-copyable IPC wire layout for thread-native and process-isolated QNX risk service.
enum class IpcCmd : int { Order = 0, KillSwitchOn = 1, KillSwitchOff = 2, Shutdown = 3 };
struct IpcRequest { IpcCmd cmd; Order order; };

class Transport {
public:
    virtual ~Transport() = default;
    virtual Result submit(const Order&) = 0;
    virtual void set_kill_switch(bool active) = 0;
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
