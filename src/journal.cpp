#include "journal.hpp"
#include <iomanip>
#include <sstream>
#include <stdexcept>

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

StateJournal::StateJournal(const std::string& path) : path_(path), out_(path, std::ios::app) {
    if (!out_) throw std::runtime_error("Cannot open state journal: " + path);
}

void StateJournal::append_commit(std::int64_t order_id, int side, std::int64_t qty, std::int64_t fill_price, std::int64_t new_pos) {
    std::ostringstream payload;
    payload << "COMMIT " << order_id << ' ' << side << ' ' << qty << ' ' << fill_price << ' ' << new_pos;
    std::string s = payload.str();
    out_ << s << ' ' << format_hex(crc32(s)) << '\n';
    out_.flush();
    if (!out_) throw std::runtime_error("Journal commit write failed");
}

void StateJournal::append_uncertain(std::int64_t order_id) {
    std::ostringstream payload;
    payload << "UNCERTAIN " << order_id;
    std::string s = payload.str();
    out_ << s << ' ' << format_hex(crc32(s)) << '\n';
    out_.flush();
    if (!out_) throw std::runtime_error("Journal uncertain write failed");
}

void StateJournal::append_reconciled(std::int64_t reconciled_pos, const std::string& note) {
    std::ostringstream payload;
    payload << "RECONCILED " << reconciled_pos << ' ' << note;
    std::string s = payload.str();
    out_ << s << ' ' << format_hex(crc32(s)) << '\n';
    out_.flush();
    if (!out_) throw std::runtime_error("Journal reconcile write failed");
}

void StateJournal::flush() {
    out_.flush();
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
            r.detail = "Corrupt journal entry (missing CRC) at line " + std::to_string(line_no);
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
        if (kind == "COMMIT") {
            std::int64_t oid = 0, qty = 0, fill = 0, pos = 0;
            int side = 0;
            if (!(iss >> oid >> side >> qty >> fill >> pos) || oid <= 0 || (side != 1 && side != -1) || qty <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed COMMIT fields at line " + std::to_string(line_no);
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
            r.recovered_position = pos;
            r.last_order_id = oid;
            r.committed_ids.insert(oid);
            ++r.committed_entries;
        } else if (kind == "UNCERTAIN") {
            std::int64_t oid = 0;
            if (!(iss >> oid) || oid <= 0) {
                r.fail_closed = true;
                r.has_corruption = true;
                r.detail = "Malformed UNCERTAIN entry at line " + std::to_string(line_no);
                return r;
            }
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
    if (r.fail_closed) return r;
    r.ok = true;
    if (r.detail.empty()) r.detail = "Journal validated cleanly";
    return r;
}

}
