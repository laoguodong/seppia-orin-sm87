#include "models/qwen4/ple_hash.h"
#include <algorithm>
#include <array>
#include <cstdint>
#include <cstdio>
#include <random>

struct Params {
    int ngram_size = 4;
    int heads_per_ngram = 8;
    int n_heads = 24;
    int eos_token_id = 248044;
    std::array<uint64_t, 4> multipliers{};
    std::array<uint32_t, 24> head_vocab_sizes{};
    std::array<uint32_t, 24> head_offsets{};
};

int main() {
    using namespace seppia::models::qwen4;
    std::mt19937_64 rng(42);
    Params p;
    for (auto& m : p.multipliers) m = rng() | 1ULL;
    for (int i = 0; i < p.n_heads; ++i) {
        p.head_vocab_sizes[i] = 100003 + i;
        p.head_offsets[i] = i * 200000;
    }
    int checked = 0;
    for (int test = 0; test < 30000; ++test) {
        p.ngram_size = 2 + test % 3;
        p.n_heads = (p.ngram_size - 1) * p.heads_per_ngram;
        const int n = test % 2 == 0 ? 5 : 8;
        const int prev_count = (test / 6) % p.ngram_size;
        int8_t parent[8] = {-1};
        int32_t tokens[8]{}, prev[4]{}, rows[8 * 24]{};
        auto token = [&]() -> int32_t {
            const int v = static_cast<int>(rng() % 24);
            return v == 0 ? -1 : v == 1 ? p.eos_token_id : v;
        };
        for (auto& v : prev) v = token();
        for (int i = 0; i < n; ++i) {
            if (i) parent[i] = static_cast<int8_t>(rng() % i);
            tokens[i] = token();
        }
        ple_hash_rows(p, 248056, tokens, n, parent, prev, prev_count, rows);
        for (int i = 0; i < n; ++i) {
            int32_t linear[8]{}, expected[8 * 24]{};
            int depth = 0;
            for (int j = i; j >= 0; j = parent[j]) linear[depth++] = tokens[j];
            std::reverse(linear, linear + depth);
            ple_hash_rows(p, 248056, linear, depth, nullptr, prev, prev_count, expected);
            for (int h = 0; h < p.n_heads; ++h) {
                const auto actual = rows[i * p.n_heads + h];
                if (actual != expected[(depth - 1) * p.n_heads + h]) return 2;
                if (actual < 0 || static_cast<uint64_t>(actual) !=
                                      ple_hash_row(p, 248056, tokens, prev, prev_count, parent, i, h))
                    return 3;
                ++checked;
            }
        }
    }
    std::printf("PASS 30000 trees, %d row checks\n", checked);
}
