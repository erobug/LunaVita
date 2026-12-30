// SPDX-License-Identifier: GPL-3.0-or-later
// Bounded, read-only Japanese text observations for player searches and VitaPilot.
#pragma once
#include "lunavita_hook.h"
#include <array>
#include <atomic>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <string_view>

namespace lunavita::discovery {
inline std::atomic<uint64_t> segment{0};

inline bool entry(bool thumb,uint32_t op) { return guest_entry(thumb,op); }

constexpr unsigned capacity=384;
using Bytes=std::array<uint8_t,capacity>;

// Reject binary data before it reaches disk. Python performs strict decoding.
inline bool narrow(const Bytes &data, unsigned n) {
    if (n<3) return false;
    unsigned jp=0, kana=0, half=0;
    for (unsigned i=0;i<n;++i) {
        const auto c=data[i];
        if ((c>=32 && c<127) || c==9 || c==10 || c==13) continue;
        if (c>=0xa1 && c<=0xdf) { ++half; continue; }
        if (!((c>=0x81 && c<=0x9f) || (c>=0xe0 && c<=0xfc)) || ++i>=n ||
            data[i]<0x40 || data[i]==0x7f || data[i]>0xfc) return false;
        kana+=(c==0x82 && data[i]>=0x9f && data[i]<=0xf1) ||
              (c==0x83 && data[i]<=0x96) || (c==0x81 && data[i]<=0x49);
        ++jp;
    }
    return (kana && jp+half>=2) || half>=4 || (jp>=3 && jp*2+half==n);
}
inline bool utf8(const Bytes &data, unsigned n) {
    unsigned jp=0;
    for (unsigned i=0;i<n;) {
        auto c=data[i++];
        if ((c>=32 && c<127) || c==9 || c==10 || c==13) continue;
        if (c<0xc2 || c>0xf4) return false;
        const unsigned count=c<0xe0 ? 1 : c<0xf0 ? 2 : 3;
        if (i+count>n) return false;
        jp+=c>=0xe3 && c<=0xe9;
        for (unsigned j=0;j<count;++j) if ((data[i++]&0xc0)!=0x80) return false;
    }
    return jp>=2;
}
inline bool wide(const Bytes &data, unsigned n) {
    unsigned jp=0, kana=0;
    for (unsigned i=0;i<n;i+=2) {
        const auto c=unsigned(data[i])+(unsigned(data[i+1])<<8);
        kana+=(c>=0x3041 && c<=0x30ff) || (c>=0x3001 && c<=0x3002) ||
              (c>=0xff61 && c<=0xff9f);
        if ((c>=32 && c<127) || c==9 || c==10 || c==13) continue;
        if ((c>=0x3000 && c<=0x30ff) || (c>=0x4e00 && c<=0x9fff) ||
            (c>=0xff01 && c<=0xffef)) ++jp;
        else if (!(c>=0x2000 && c<=0x2fff) && !(c>=0xd800 && c<=0xdfff)) return false;
    }
    // A pair of arbitrary guest pointers often looks like four CJK characters.
    return kana && jp>=2;
}

class Capture {
    std::ofstream out;
    std::mutex mutex;
    unsigned total=0;
public:
    void enable(const std::filesystem::path &folder,uint32_t base,uint32_t size) {
        if (!base || !size || size>UINT32_MAX-base || segment.load()) return;
        out.open(folder/"samples.tsv",std::ios::binary|std::ios::trunc);
        out<<"LV1\t"<<base<<'\t'<<size<<'\n'<<std::flush;
        if (out) segment.store((uint64_t(base)<<32)|(base+size));
    }

    void emit(uint32_t pc,unsigned reg,bool is_wide,const Bytes &data,unsigned n) {
        // A small per-thread cache bounds the cost of repeatedly rendered text.
        struct Recent {
            uint64_t key=0;
            size_t hash=0;
            std::chrono::steady_clock::time_point start{};
            unsigned count=0;
        };
        static thread_local std::array<Recent,2048> cache{};
        uint64_t key=uint64_t(pc)*8+reg*2+is_wide;
        auto &last=cache[(key^(key>>11)^(key>>22))%cache.size()];
        const auto hash=std::hash<std::string_view>{}({reinterpret_cast<const char*>(data.data()),n});
        if (last.key==key && last.hash==hash) return;
        auto now=std::chrono::steady_clock::now();
        // Repeated A/B/A/B layouts otherwise exhaust the budget at the logos.
        struct Seen {
            uint64_t key=0;
            size_t hash=0;
            std::chrono::steady_clock::time_point time{};
        };
        static thread_local std::array<Seen,8192> seen{};
        auto &recent=seen[(hash^(key*2654435761u))%seen.size()];
        if (recent.key==key && recent.hash==hash && now-recent.time<std::chrono::seconds(2)) return;
        recent={key,hash,now};
        if (last.key!=key || now-last.start>=std::chrono::milliseconds(250)) {
            last.start=now;
            last.count=0;
        }
        last.key=key;
        last.hash=hash;
        if (last.count++>=24) return;
        std::array<char,capacity*2> encoded;
        constexpr char hex[]="0123456789abcdef";
        for (unsigned i=0;i<n;i++) {
            encoded[i*2]=hex[data[i]>>4];
            encoded[i*2+1]=hex[data[i]&15];
        }
        std::lock_guard guard(mutex);
        if (total>=40000) return;
        out<<pc<<'\t'<<reg<<'\t'<<is_wide<<'\t';
        out.write(encoded.data(),n*2);
        out<<'\n';
        if (++total==40000) out<<"LIMIT\n";
        out.flush();
    }
};

inline Capture &capture() {
    static Capture instance;
    return instance;
}

template<class Copy, class Emit>
inline void sample(Copy copy, Emit emit) {
    Bytes data;
    bool check_narrow=true, check_wide=true;
    for (unsigned off=0;off<capacity && (check_narrow || check_wide);) {
        // Short reads at the boundary of a mapped guest page.
        unsigned len=16;
        while (len>capacity-off || !copy(data.data()+off,off,len)) {
            if (len==2) return;
            len/=2;
        }
        for (unsigned i=off;i<off+len;i+=2) {
            const unsigned lo=data[i],hi=data[i+1];
            if (check_narrow && (!lo || !hi)) {
                const unsigned n=i+(lo!=0);
                if (narrow(data,n) || utf8(data,n)) emit(false,data,n);
                check_narrow=false;
            }
            if (check_wide && !(lo|hi)) {
                if (i>=4 && wide(data,i)) emit(true,data,i);
                check_wide=false;
            }
            if (i==0 && lo<32 && hi<32 && lo!=9 && lo!=10 && lo!=13) return;
            if (hi>0 && hi<0x20) check_wide=false;
            if ((lo<32 && lo!=9 && lo!=10 && lo!=13) ||
                (hi<32 && hi!=9 && hi!=10 && hi!=13)) check_narrow=false;
        }
        off+=len;
    }
}
} // namespace lunavita::discovery
