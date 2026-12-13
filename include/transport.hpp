#pragma once
#include "engine.hpp"
#include <memory>
#include <string>

namespace tradert {

constexpr int max_safe_sched_priority = 31; // Starvation safeguard below critical QNX system threads

enum class SchedPolicy { Default, Fifo, Rr };

struct SchedConfig {
    SchedPolicy policy = SchedPolicy::Default;
    int priority = -1; // -1 = system default
};

struct SchedReport {
    std::string requested_policy = "default";
    int requested_priority = -1;
    std::string effective_policy = "default";
    int effective_priority = -1;
    bool applied = false;
    std::string note;
};

class Transport {
public:
    virtual ~Transport() = default;
    virtual Result submit(const Order&) = 0;
    virtual void set_kill_switch(bool active) = 0;
    virtual SchedReport sched_report() const = 0;
};

std::unique_ptr<Transport> make_transport(bool native, Limits limits = {}, const SchedConfig& sched = {});
bool native_available();
const char* platform_name();
const char* sched_policy_name(SchedPolicy p);
SchedPolicy parse_sched_policy(const std::string& s);
}
