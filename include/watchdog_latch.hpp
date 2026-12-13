#pragma once
#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#endif
// Durable cross-platform fail-closed safety latch shared between watchdog, risk service, and client.
#include <cstdio>
#include <fstream>
#include <stdexcept>
#include <string>
#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif

namespace tradert {

class WatchdogLatch {
public:
    static void engage(const std::string& path, const std::string& reason) {
        if (path.empty()) return;
        std::string tmp = path + ".tmp";
        FILE* fp = std::fopen(tmp.c_str(), "wb");
        if (!fp) throw std::runtime_error("Cannot create watchdog latch file: " + tmp);
        std::string line = "HALTED_SAFE " + reason + "\n";
        if (std::fwrite(line.data(), 1, line.size(), fp) != line.size() || std::fflush(fp) != 0) {
            std::fclose(fp);
            std::remove(tmp.c_str());
            throw std::runtime_error("Failed writing watchdog latch: " + tmp);
        }
#ifdef _WIN32
        _commit(_fileno(fp));
#else
        fsync(fileno(fp));
#endif
        std::fclose(fp);
        std::remove(path.c_str());
        if (std::rename(tmp.c_str(), path.c_str()) != 0) {
            std::remove(tmp.c_str());
            throw std::runtime_error("Failed activating watchdog latch: " + path);
        }
    }

    // Fail-closed: returns false ONLY if latch file does not exist.
    static bool is_halted(const std::string& path) noexcept {
        if (path.empty()) return false;
        std::ifstream f(path);
        return f.good();
    }

    static void authorized_clear(const std::string& path, const std::string& auth_reason) {
        if (path.empty()) return;
        if (auth_reason.empty()) throw std::runtime_error("Explicit authorization reason required to clear watchdog latch");
        std::remove(path.c_str());
    }
};

}
