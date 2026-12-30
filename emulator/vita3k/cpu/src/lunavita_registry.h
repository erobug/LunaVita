// SPDX-License-Identifier: GPL-3.0-only
// Bounded Vita3K guest readers adapted from LunaTranslator's vita3k_1.cpp.
// The launcher selects one compiled entry, never a caller-supplied address.
#pragma once
#include <charconv>
#include <cstring>
#include <iterator>
#include <cstdint>
#include <string_view>

namespace lunavita::catalog {
struct Site {
    std::string_view title;
    uint32_t pc,reg,padding,codec;
    std::string_view reader,filter,version;
};
inline constexpr Site sites[] = {
#include "lunavita_sites.inc"
};
constexpr uint32_t first=1024;
inline const Site *site(uint32_t channel) {
    return channel>=first && channel-first<std::size(sites) ? &sites[channel-first] : nullptr;
}
inline uint32_t select(const char *title,const char *raw) {
    if (!title || !raw) return 0;
    unsigned n=0;
    std::string_view token(raw);
    const auto end=raw+token.size();
    auto result=std::from_chars(raw,end,n);
    if (result.ec!=std::errc() || result.ptr!=end) return 0;
    const auto *s=site(n);
    return s && s->title==title ? n : 0;
}

// The five GlyphLog engines expose a page of u16 indices, not strings.
// Snapshot names only where the game defines a slot. Decode on the host.
struct GlyphPage { uint32_t flag,count,data,names[3]; };
constexpr GlyphPage pages[]={
    {0x81182EEC,0x811A38B0,0x811A38B4,{0x812C3450,0x812C345C,0x812C3478}},
    {0x8128BF2C,0x812AF448,0x812AF44C,{0x8140AFE8,0x8140AFF4,0x8140AFFA}},
    {0x811296E0,0x81151020,0x81151024,{0x811DBDC0,0,0}},
    {0x8117876C,0x811996A0,0x811996A4,{0x81200EC0,0x81200ECC,0}},
    {0x8113E784,0x81160580,0x81160584,{0x812C1B28,0x812C1B34,0}},
};
template<class Event,class Copy>
unsigned glyph_page(const Site &s,Event &e,Copy copy) {
    const unsigned index=s.reader[s.reader.size()-2]-'0';
    if (index>=std::size(pages)) return 0;
    const auto &g=pages[index];
    uint8_t enabled=0,count=0;
    if (!copy(&enabled,g.flag,1) || !enabled || !copy(&count,g.count,1) || !count) return 0;
    std::memset(e.bytes.data(),0xff,48);
    for (unsigned i=0;i<3;++i)
        if (g.names[i] && !copy(e.bytes.data()+16*i,g.names[i],16)) return 0;
    const unsigned size=count>128?256:count*2;
    return copy(e.bytes.data()+48,g.data,size)?48+size:0;
}
inline bool stream(const Site &s) {
    return s.reader=="unit16" || s.reader.starts_with("TGlyphLog_char") || s.reader=="TPCSG00397_char";
}

// PCSG00366: keep big-endian glyph pairs and structural delimiters. Skip
// operands in the guest, so bytes following the terminator never leave it.
template<class Event,class Copy>
unsigned read_mages(Event &e,uint32_t p,Copy copy) {
    unsigned n=0,used=0;
    uint8_t c=0;
    auto take=[&](){return used<2048 && copy(&c,p+used++,1);};
    while (n+2<e.bytes.size() && take()) {
        if (c==0xff) return n;
        if (c>=0xb0) continue;
        if (c>=0x80) {
            e.bytes[n++]=char(c);
            if (!take()) return 0;
            e.bytes[n++]=char(c);
        } else if (c==4 || c==0x15) {
            for (;;) {
                if (!take()) return 0;
                if (!c) break;
                used+=1+((c&0x80)?((c>>5)&3):0);
            }
        } else if (c==12 || (c>=17 && c<=19)) used+=2;
        else if (c<=2 || (c>=9 && c<=11)) e.bytes[n++]=char(c);
    }
    return 0;
}

// Copy is Vita3K's checked guest read. All scans, including multi-string
// readers, share a fixed budget. Never publish a partially read structure.
template<class Event,class Copy>
uint32_t read(const Site &s,Event &e,uint32_t source,Copy copy) {
    constexpr unsigned cap=1024;
    static_assert(sizeof(e.bytes)>=cap);
    if (s.reader.starts_with("TGlyphLog_page")) return glyph_page(s,e,copy);
    if (s.reader.starts_with("TGlyphLog_char")) {
        uint16_t index=uint16_t(source);
        std::memcpy(e.bytes.data(),&index,2);
        return index ? 2 : 0;
    }
    if (s.reader=="TPCSG00397_char") {
        if (source<32 || source==127 || source>0x10ffff || (source>=0xd800 && source<=0xdfff)) return 0;
        std::memcpy(e.bytes.data(),&source,4);
        return 4;
    }
    if (!source || source>UINT32_MAX-4096u) return 0;
    if (s.reader=="TPCSG00366") return read_mages(e,source,copy);
    if (s.reader=="unit16") {
        uint16_t unit=0;
        if (!copy(&unit,source,2) || !unit || (s.filter=="all_ascii_FilterW" && unit<128)) return 0;
        std::memcpy(e.bytes.data(),&unit,2);
        return 2;
    }
    auto p=source+s.padding;
    const auto kind=s.reader;
    auto word=[&](uint32_t a,uint32_t &v){return a && a<=UINT32_MAX-4 && copy(&v,a,4);};
    if (kind=="ReadU16TextAndLenDW" || kind=="PCSG01046" || kind=="TPCSG00903") {
        const bool utf8=kind=="TPCSG00903";
        uint32_t len=0;
        if (!word(p+(utf8?20:8),len) || !len || len>=(utf8?cap:cap/2)) return 0;
        const auto size=utf8?len:len*2;
        return copy(e.bytes.data(),p+(utf8?28:12),size)?size:0;
    }
    if (kind=="TPCSG00291") {
        uint32_t vm=0,len=0;
        if (!word(p+40,vm) || !word(vm,vm) || vm>UINT32_MAX-12 || !vm ||
            !word(vm+8,vm) || vm>UINT32_MAX-4096 || !vm || !word(vm+4,len)) return 0;
        p=vm+32;
        uint16_t second=0;
        if (!copy(&second,p+2,2)) return 0;
        if (len>4 && !second && (!word(vm,vm) || !vm || vm>UINT32_MAX-16 ||
            !word(vm+12,p) || !p || p>UINT32_MAX-4096)) return 0;
    }
    if (kind=="PCSG01235") {
        if (p<=3) return 0;
        p-=3;
    }
    unsigned budget=2048,n=0;
    auto byte=[&](uint32_t addr,uint8_t &v) {
        if (!budget || !addr) return false;
        --budget;
        return copy(&v,addr,1);
    };
    if (kind=="PCSG01011" || kind=="PCSG00769") {
        uint8_t c=0;
        // Find the start of the current run. 00769 uses a double NUL
        // between groups and a single NUL between fragments.
        while (true) {
            if (!byte(p-1,c)) return 0;
            if (!c) {
                if (kind=="PCSG01011") break;
                if (!byte(p-2,c)) return 0;
                if (!c) break;
            }
            --p;
        }
    }
    if (s.codec==16 || kind=="TPCSG00291") {
        for (;n<cap;n+=2) {
            auto dst=e.bytes.data()+n;
            if (!copy(dst,p+n,2)) return 0;
            if (!dst[0] && !dst[1]) return n;
        }
        return 0;
    }
    if (kind=="PCSG00912") {
        uint8_t header[80];
        if (!copy(header,p,sizeof header)) return 0;
        unsigned i=0;
        for (;i+2<sizeof header;++i)
            if (header[i]==0x47 && header[i+1]==255 && header[i+2]==255) break;
        if (i+2>=sizeof header) return 0;
        p+=i+5;
    }
    const bool list=kind=="PCSG00595" || kind=="PCSG00992" || kind=="PCSG00914" || kind=="PCSG00769";
    for (unsigned chunk=0;chunk<128;++chunk) {
        uint8_t c=0;
        if (kind=="PCSG01124") {
            if (!byte(p++,c)) return 0;
            if (c!=0xaa) return n;
            if (!byte(p,c)) return 0;
            if (c==0x1b) {
                if (!byte(p+1,c)) return 0;
                if (c==0xb4 || c==0xb5 || c==0xb6) {
                    p+=c==0xb5?3:7;
                    continue;
                }
            }
        }
        const unsigned start=n;
        for (;;) {
            if (!byte(p++,c)) return 0;
            if (!c) break;
            if (n>=cap-1) return 0;
            e.bytes[n++]=char(c);
        }
        if (kind=="PCSG00912") {
            if (!byte(p,c)) return 0;
            if (c!=0x48) return n;
            uint8_t marker[6];
            if (!copy(marker,p,6)) return 0;
            if (std::memcmp(marker,"\x48\xff\xff\x47\xff\xff",6)) return n;
            p+=8;
        } else if (list) {
            if (n==start) return n;
            if ((kind=="PCSG00914" || kind=="PCSG00595") && e.bytes[n-1]=='\n') --n;
        } else if (kind!="PCSG01124") return n;
    }
    return 0;
}
} // namespace lunavita::catalog
