#pragma once
#include <cstdint>
#include <fstream>
#include <string>
#include <unordered_set>

namespace tradert {

struct JournalRecovery {
    bool ok = false;
    bool fail_closed = false;
    bool has_uncertain = false;
    bool has_corruption = false;
    std::int64_t recovered_position = 0;
    std::int64_t last_order_id = 0;
    size_t committed_entries = 0;
    std::unordered_set<std::int64_t> committed_ids;
    std::string detail;
};

class StateJournal {
    std::string path_;
    std::ofstream out_;
public:
    explicit StateJournal(const std::string& path);
    void append_commit(std::int64_t order_id, int side, std::int64_t qty, std::int64_t fill_price, std::int64_t new_pos);
    void append_uncertain(std::int64_t order_id);
    void append_reconciled(std::int64_t reconciled_pos, const std::string& note);
    void flush();

    static std::uint32_t crc32(const std::string& data);
    static JournalRecovery recover(const std::string& path);
};

}
