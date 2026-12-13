#ifdef __QNXNTO__
#ifndef _QNX_SOURCE
#define _QNX_SOURCE
#endif
#endif
#include "journal.hpp"
#include <fstream>
#include <iomanip>
#include <sstream>
#include <stdexcept>
#ifdef _WIN32
#include <io.h>
#else
#include <unistd.h>
#endif

namespace tradert {

std::uint32_t StateJournal::crc32(const std::string& data) {
    std::uint32_t crc = 0xFFFFFFFFu;
    for (unsigned char b : data) {
        crc ^= b;
        for (int i = 0; i < 8; ++i) {
            crc = (crc >> 1) ^ (0xEDB88320u & (0u - (crc & 1u)));
        }
    }
    return ~crc;
}

static std::string format_hex(std::uint32_t v) {
    std::ostringstream oss;
    oss << std::hex << std::setfill('0') << std::setw(8) << v;
    return oss.str();
}

StateJournal::StateJournal(const std::string& path) : path_(path) {
    fp_ = std::fopen(path.c_str(), "ab");
    if (!fp_) throw std::runtime_error("Cannot open state journal for durable append: " + path);
}

StateJournal::~StateJournal() {
    if (fp_) {
        std::fflush(fp_);
        std::fclose(fp_);
        fp_ = nullptr;
    }
}

void StateJournal::write_synced_record(const std::string& payload) {
    if (!fp_) throw std::runtime_error("State journal is closed");
    std::string line = payload + " " + format_hex(crc32(payload)) + "\n";
    if (std::fwrite(line.data(), 1, line.size(), fp_) != line.size() || std::fflush(fp_) != 0) {
        throw std::runtime_error("State journal write failed: " + path_);
    }
#ifdef _WIN32
    if (_commit(_fileno(fp_)) != 0) throw std::runtime_error("State journal _commit sync failed");
#else
    if (fsync(fileno(fp_)) != 0) throw std::runtime_error("State journal fsync failed");
#endif
}

void StateJournal::append_intent(std::int64_t order_id, int side, std::int64_t qty) {
    std::ostringstream payload;
    payload << "INTENT " << order_id << ' ' << side << ' ' << qty;
    write_synced_record(payload.str());
}

void StateJournal::append_commit(std::int64_t order_id, int side, std::int64_t qty, std::int64_t fill_price, std::int64_t new_pos) {
    std::ostringstream payload;
    payload << "COMMIT " << order_id << ' ' << side << ' ' << qty << ' ' << fill_price << ' ' << new_pos;
    write_synced_record(payload.str());
}

void StateJournal::append_reject(std::int64_t order_id, const std::string& reason) {
    std::ostringstream payload;
    payload << "REJECT " << order_id << ' ' << reason;
    write_synced_record(payload.str());
}

void StateJournal::append_uncertain(std::int64_t order_id) {
    std::ostringstream payload;
    payload << "UNCERTAIN " << order_id;
    write_synced_record(payload.str());
}

void StateJournal::append_reconciled(std::int64_t reconciled_pos, const std::string& note) {
    std::ostringstream payload;
    payload << "RECONCILED " << reconciled_pos << ' ' << note;
    write_synced_record(payload.str());
}

void StateJournal::flush() {
    if (fp_) std::fflush(fp_);
}

JournalRecovery StateJournal::recover(const std::string& path) {
    JournalRecovery r;
    std::ifstream in(path);
    if (!in) {
        r.fail_closed = true;
        r.detail = "Journal file not found or unreadable";
        return r;
    }
    std::string line;
    size_t line_no = 0;
    while (std::getline(in, line)) {
        ++line_no;
        if (!line.empty() && line.back() == '\r') line.pop_back();
        if (line.empty()) continue;
        auto sp = line.rfind(' ');
        if (sp == std::string::npos || sp == 0) {
            r.fail_closed = true;
            r.has_corruption = true;
            r.detail = "Corrupt/truncated journal entry at line " + std::to_string(line_no);
            return r;
        }
        std::string payload = line.substr(0, sp);
        std::string hex_crc = line.substr(sp + 1);
        if (hex_crc != format_hex(crc32(payload))) {
            r.fail_closed = true;
            r.has_corruption = true;
            r.detail = "CRC mismatch at line " + std::to_string(line_no);
            return r;
        }
        std::istringstream iss(payload);
        std::string kind;
        iss >> kind;
        if (kind == "INTENT") {
            std::int64_t oid = 0, qty = 0;
            int side = 0;
            if (!(iss >> oid >> side >> qty) || oid <= 0 || (side != 1 && side != -1) || qty <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed INTENT at line " + std::to_string(line_no);
                return r;
            }
            if (r.pending_intent_id > 0) {
                r.fail_closed = true;
                r.has_uncertain = true;
                r.detail = "Overlapping unresolved INTENT at line " + std::to_string(line_no);
                return r;
            }
            r.pending_intent_id = oid;
        } else if (kind == "COMMIT") {
            std::int64_t oid = 0, qty = 0, fill = 0, pos = 0;
            int side = 0;
            if (!(iss >> oid >> side >> qty >> fill >> pos) || oid <= 0 || (side != 1 && side != -1) || qty <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed COMMIT fields at line " + std::to_string(line_no);
                return r;
            }
            if (r.pending_intent_id > 0 && r.pending_intent_id != oid) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "COMMIT order_id mismatch against pending INTENT at line " + std::to_string(line_no);
                return r;
            }
            if (r.committed_ids.count(oid) > 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Duplicate committed order_id in journal at line " + std::to_string(line_no);
                return r;
            }
            if (r.recovered_position + side * qty != pos) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Position transition invariant mismatch at line " + std::to_string(line_no);
                return r;
            }
            r.pending_intent_id = 0;
            r.recovered_position = pos;
            r.last_order_id = oid;
            r.committed_ids.insert(oid);
            ++r.committed_entries;
        } else if (kind == "REJECT") {
            std::int64_t oid = 0;
            std::string reason;
            if (!(iss >> oid >> reason) || oid <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed REJECT at line " + std::to_string(line_no);
                return r;
            }
            if (r.pending_intent_id == oid) r.pending_intent_id = 0;
        } else if (kind == "UNCERTAIN") {
            std::int64_t oid = 0;
            if (!(iss >> oid) || oid <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed UNCERTAIN entry at line " + std::to_string(line_no);
                return r;
            }
            r.pending_intent_id = 0;
            r.has_uncertain = true;
            r.fail_closed = true;
            r.detail = "Uncertain execution outcome for order_id=" + std::to_string(oid) + "; explicit reconciliation required";
        } else if (kind == "RECONCILED") {
            std::int64_t rec_pos = 0;
            if (!(iss >> rec_pos)) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed RECONCILED entry at line " + std::to_string(line_no);
                return r;
            }
            r.recovered_position = rec_pos;
            r.pending_intent_id = 0;
            r.has_uncertain = false;
            r.fail_closed = false;
            r.detail = "Explicitly reconciled";
        } else {
            r.fail_closed = true;
            r.has_corruption = true;
            r.detail = "Unknown journal entry type at line " + std::to_string(line_no);
            return r;
        }
    }
    if (r.pending_intent_id > 0) {
        r.fail_closed = true;
        r.has_uncertain = true;
        r.detail = "Unresolved INTENT for order_id=" + std::to_string(r.pending_intent_id) + " (crash mid-transaction); explicit reconciliation required";
        return r;
    }
    if (r.fail_closed) return r;
    r.ok = true;
    if (r.detail.empty()) r.detail = "Journal validated cleanly";
    return r;
}

}
