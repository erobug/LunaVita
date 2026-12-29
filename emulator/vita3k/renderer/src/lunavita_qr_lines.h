// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <map>
#include <stdexcept>
#include <string>
#include <string_view>
#include <vector>

namespace lunavita {
// A low and high marker can arrive in either draw order. The pair is unique
// across the entire title, including after a load or an out-of-order prefetch.
inline int qr_pair(int low, int high, int total) {
    if (low<1 || low>512 || high<513 || high>1024)
        return 0;
    int n = (high-513)*512 + low;
    return n<=total ? n : 0;
}

// LVS2: a small sorted directory followed by independent UTF-32LE scene blocks.
// Windows and the supported desktop Vita3K targets are little endian.
class QrLines {
    struct Entry {
        uint32_t scene, count, bytes;
        std::streamoff offset;
    };
    std::map<uint32_t,Entry> index;
    std::ifstream file;
    std::vector<char32_t> block;
    std::vector<uint32_t> offsets;
    uint32_t first = 0;
    static void check(bool ok) {
        if (!ok)
            throw std::runtime_error("invalid QR subtitle data");
    }
    uint32_t word() {
        uint32_t n;
        check(bool(file.read(reinterpret_cast<char *>(&n),4)));
        return n;
    }
public:
    int total = 0;
    uint32_t scene = 0;
    size_t resident() const { return block.capacity()*4 + offsets.capacity()*4; }
    void open(const std::filesystem::path &path) {
        file.open(path,std::ios::binary);
        check(word()==0x3253564c);
        auto count = word(), lines = word();
        check(count && count<=65536 && lines>=count && lines<=512*512);
        std::streamoff pos = 12+16*count;
        uint32_t start = 1;
        for (uint32_t i=0; i<count; ++i) {
            auto id = word(), base = word(), n = word(), bytes = word();
            check(base==start && id<65536 && n && n<=lines+1-start);
            check(bytes%4==0 && bytes>=8*n && bytes<=4*97*n && bytes<=16*1024*1024);
            index.emplace(start,Entry{id,n,bytes,pos});
            start += n;
            pos += bytes;
        }
        file.seekg(0,std::ios::end);
        check(lines+1==start && file.tellg()==pos);
        total = int(lines);
    }
    std::u32string_view get(int tag) {
        check(tag>0 && tag<=total);
        auto it = std::prev(index.upper_bound(uint32_t(tag)));
        if (it->first!=first) {
            const auto &e = it->second;
            std::vector<char32_t> next(e.bytes/4);
            file.clear();
            check(bool(file.seekg(e.offset).read(reinterpret_cast<char *>(next.data()),e.bytes)));
            std::vector<uint32_t> starts;
            starts.reserve(e.count+1);
            starts.push_back(0);
            for (uint32_t i=0; i<next.size(); ++i) {
                auto c = next[i];
                if (!c) {
                    check(i>starts.back() && i-starts.back()<=96 && starts.size()<=e.count);
                    starts.push_back(i+1);
                } else
                    check(c>=32 && c<=0x10ffff && !(c>=0xd800 && c<=0xdfff));
            }
            check(starts.size()==e.count+1 && starts.back()==next.size());
            block.swap(next);
            offsets.swap(starts);
            first = it->first;
            scene = e.scene;
        }
        auto i = uint32_t(tag)-first;
        return {block.data()+offsets[i],offsets[i+1]-offsets[i]-1};
    }
};
} // namespace lunavita
