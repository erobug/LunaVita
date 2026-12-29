// SPDX-License-Identifier: GPL-2.0-or-later
// Local integration test. Takes session directory, original DATA path and title ID.
#include "../src/qr_session.h"
#include <iostream>
#include <random>

using namespace qr;

int main(int argc, char **argv) try {
    require(argc == 4);
    const Path session = argv[1], data = argv[2];
    Session runtime(session, data, argv[3]);
    require(runtime.resolve(data / "GOF.QPI") == session / "GOF.QPI");
    require(runtime.resolve(data / "TGA.QPK") == data / "TGA.QPK");
    require(runtime.resolve(data.parent_path() / "KS.QPK") == data.parent_path() / "KS.QPK");
    const Bytes base = load(session / "KS.QPK");
    const Bytes idx = load(session / "KS.QPI");
    Bytes all = base;
    size_t composed = 0, edits = 0;
    auto trace = [&](auto, unsigned n, auto, auto) {
        ++composed;
        edits += n;
    };
    // First materialize even the scenes touched by a one-byte pread.
    std::mt19937 rand(17);
    for (size_t i = 0; i < 500; ++i) {
        size_t offset = rand() % all.size();
        runtime.overlay(all.data() + offset, offset, 1, trace);
    }
    runtime.overlay(all.data(), 0, all.size(), trace);
    require(composed > 0);
    auto once = composed;
    Bytes split = base;
    for (size_t pos = 0; pos < split.size();) {
        size_t len = std::min<size_t>(1 + (rand() % 4351), split.size() - pos);
        runtime.overlay(split.data() + pos, pos, len, trace);
        pos += len;
    }
    require(split == all && composed == once);
    Reader index{ idx };
    index.take(20);
    size_t verified = 0;
    while (!index.data.empty()) {
        auto off = index.word();
        auto flags = index.word();
        if (flags == 0 || (flags >> 31))
            continue;
        require(off < all.size() && (off % 2048) == 0);
        const auto expected = flags & 0x3fffffff;
        if (flags & 0x40000000) {
            Reader record{ View(all).subspan(off) };
            require(record.word() == 0x004c5a43);
            const auto n = record.word();
            require(record.word() == expected);
            const auto block = record.take(n);
            Bytes out(expected);
            mz_ulong length = expected;
            require(mz_uncompress(out.data(), &length, block.data(), n) == MZ_OK && length == expected);
        } else {
            require(off + expected <= all.size());
        }
        ++verified;
    }
    std::cout << argv[3] << " composed=" << composed << " edits=" << edits
              << " archive_entries=" << verified << " split_reads=OK\n";
    return 0;
} catch (const std::exception &e) {
    std::cerr << e.what() << '\n';
    return 1;
}
