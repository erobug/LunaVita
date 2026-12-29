// Vita3K emulator project
// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once

#include <algorithm>
#include <array>
#include <cstdlib>
#include <cstring>
#include <filesystem>
#include <fstream>
#include <map>
#include <memory>
#include <mutex>
#include <span>
#include <stdexcept>
#include <vector>

#define MINIZ_NO_ZLIB_COMPATIBLE_NAMES
#include <miniz.h>

// Opt-in, process-local read overlay. A session is immutable for its whole
// lifetime. No network, database or guest address is used by the renderer.
namespace qr {
using Path = std::filesystem::path;
using Bytes = std::vector<uint8_t>;
using View = std::span<const uint8_t>;

inline void require(bool ok) {
    if (!ok)
        throw std::runtime_error("invalid QR translation session");
}

inline Bytes load(const Path &path) {
    std::ifstream in(path, std::ios::binary | std::ios::ate);
    const auto size = in.tellg();
    require(size > 0 && size <= 128 * 1024 * 1024);
    Bytes data(static_cast<size_t>(size));
    require(!!in.seekg(0).read(reinterpret_cast<char *>(data.data()), size));
    return data;
}

inline uint32_t crc(View data) {
    return static_cast<uint32_t>(mz_crc32(0, data.data(), data.size()));
}

struct Reader {
    View data;
    View take(size_t n) {
        require(n <= data.size());
        auto bytes = data.first(n);
        data = data.subspan(n);
        return bytes;
    }
    uint32_t word() {
        const auto b = take(4);
        return b[0] | (b[1] << 8) | (b[2] << 16) | (uint32_t(b[3]) << 24);
    }
};

struct Scene {
    uint32_t index, offset, capacity, original, expected_crc, edits;
    uint32_t size;
    bool compressed;
    View instructions;
    Bytes result;

    void compose(View slot) {
        Bytes source(original);
        if (compressed) {
            Reader input{ slot };
            require(input.word() == 0x004C5A43); // CZL\0
            const auto n = input.word();
            require(input.word() == original);
            auto payload = input.take(n);
            mz_ulong bytes = original;
            require(mz_uncompress(source.data(), &bytes, payload.data(), n) == MZ_OK && bytes == original);
        } else {
            require(original <= slot.size());
            std::memcpy(source.data(), slot.data(), original);
        }

        Reader ops{ instructions };
        Bytes out;
        out.reserve(size);
        size_t last = 0;
        for (uint32_t i = 0; i < edits; ++i) {
            const auto begin = ops.word();
            const auto end = ops.word();
            auto insert = ops.take(ops.word());
            require(last <= begin && begin <= end && end <= original);
            require(out.size() + begin - last + insert.size() <= size);
            out.insert(out.end(), source.begin() + last, source.begin() + begin);
            out.insert(out.end(), insert.begin(), insert.end());
            last = end;
        }
        out.insert(out.end(), source.begin() + last, source.end());
        require(out.size() == size && crc(out) == expected_crc);
        if (!compressed) {
            result = std::move(out);
            return;
        }

        Bytes block(capacity);
        mz_ulong bytes = capacity - 12;
        require(mz_compress2(block.data() + 12, &bytes, out.data(), size, 3) == MZ_OK);
        std::memcpy(block.data(), "CZL", 4);
        for (unsigned i = 0; i < 4; ++i) {
            block[4 + i] = static_cast<uint8_t>(bytes >> (8 * i));
            block[8 + i] = static_cast<uint8_t>(size >> (8 * i));
        }
        block.resize(12 + bytes);
        result = std::move(block);
    }
};

class Session {
    static constexpr std::array names{ "KS.QPI", "KS.QPK", "GOF.QPI", "GOF.QPK" };
    Bytes plan, original_slots;
    std::map<uint32_t, Scene> scenes;
    std::mutex lock;
    Path source, root, archive;

public:
    Session(const Path &dir, const Path &data, const std::string &title)
        : source(data), root(dir), archive(dir / "KS.QPK") {
        plan = load(dir / "scenes.bin");
        require(plan.size() >= 53 && title.size() == 9);
        Reader trailer{ View(plan).last(4) };
        Reader r{ View(plan).first(plan.size() - 4) };
        require(crc(r.data) == trailer.word());
        require(r.word() == 0x314C5251 && std::memcmp(r.take(9).data(), title.data(), 9) == 0);
        // Check the entire input and output sets before redirecting even one file.
        for (auto name : names)
            require(crc(load(source / name)) == r.word());
        Bytes index;
        for (auto name : names) {
            auto file = load(root / name);
            require(crc(file) == r.word());
            if (name == names[0])
                index = std::move(file);
            else if (name == names[1])
                original_slots = std::move(file);
        }
        const uint32_t count = r.word();
        require(count && count <= 65536 && index.size() >= 28);
        uint64_t last = 20;
        for (uint32_t i = 0; i < count; ++i) {
            Scene s{};
            s.index = r.word();
            s.offset = r.word();
            s.capacity = r.word();
            s.original = r.word();
            s.expected_crc = r.word();
            s.edits = r.word();
            require(s.index < (index.size() - 20) / 8 && s.offset >= last && !(s.offset % 2048));
            last = uint64_t(s.offset) + s.capacity;
            require(last <= original_slots.size() && s.edits && s.edits <= 100000);
            Reader entry{ View(index).subspan(20 + 8 * s.index) };
            require(entry.word() == s.offset);
            uint32_t flags = entry.word();
            s.compressed = (flags & 0x40000000) != 0;
            s.size = flags & 0x3fffffff;
            require(!(flags >> 31) && s.size && s.original && s.original <= 16 * 1024 * 1024 && s.size <= s.capacity);
            require(!s.compressed || s.capacity >= 12 + mz_compressBound(s.size));
            auto start = r.data;
            for (uint32_t j = 0; j < s.edits; ++j) {
                r.take(8);
                r.take(r.word());
            }
            s.instructions = start.first(start.size() - r.data.size());
            scenes.emplace(s.offset, std::move(s));
        }
        require(r.data.empty());
    }

    Path resolve(const Path &path) const {
        if (path.parent_path() == source) {
            for (auto name : names)
                if (path.filename() == name)
                    return root / name;
        }
        return path;
    }

    bool is_archive(const Path &path) const { return path == archive; }

    // Called after both read and pread. Reads can start in the middle of a CZL
    // header, span several scenes or include alignment padding.
    template <class Trace>
    void overlay(void *dst, uint64_t pos, size_t n, Trace trace) {
        require(pos <= original_slots.size() && n <= original_slots.size() - pos);
        const std::lock_guard guard(lock);
        auto it = scenes.upper_bound(static_cast<uint32_t>(pos));
        if (it != scenes.begin())
            --it;
        for (; it != scenes.end() && it->first < pos + n; ++it) {
            Scene &s = it->second;
            const uint64_t first = std::max<uint64_t>(pos, s.offset);
            const uint64_t end = std::min<uint64_t>(pos + n, s.offset + s.capacity);
            if (first >= end)
                continue;
            if (s.result.empty()) {
                s.compose(View(original_slots).subspan(s.offset, s.capacity));
                trace(s.index, s.edits, s.original, s.size);
            }
            auto target = static_cast<uint8_t *>(dst) + (first - pos);
            const size_t from = first - s.offset;
            const size_t copy = from < s.result.size() ? std::min<size_t>(end - first, s.result.size() - from) : 0;
            if (copy)
                std::memcpy(target, s.result.data() + from, copy);
            std::memset(target + copy, 0, end - first - copy);
        }
    }
};
} // namespace qr
