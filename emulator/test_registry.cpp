// SPDX-License-Identifier: GPL-3.0-only
// Synthetic guest buffers. No Vita3K, game resources or DLLs required.
#include "vita3k/cpu/src/lunavita_hook.h"
#include <cassert>
#include <string>

int main() {
    using namespace lunavita;
    static_assert(std::size(catalog::sites)==330);
    unsigned channel=catalog::first;
    for (const auto &s:catalog::sites) {
        const auto token=std::to_string(channel);
        assert(s.reg<=14 && !(s.pc&1) && s.pc>=0x80004000);
        assert(catalog::select(s.title.data(),token.c_str())==channel);
        assert(!catalog::select("PCSG99999",token.c_str()));
        assert(!catalog::select(s.title.data(),(token+"x").c_str()));
        assert(!dynamic(Channel(channel++)));
    }
    assert(!catalog::site(channel));
    constexpr uint32_t base=0x81000000;
    std::array<unsigned char,2048> bytes{};
    auto copy=[&](void *dst,uint32_t p,unsigned n) {
        if (p<base || n>bytes.size() || p-base>bytes.size()-n) return false;
        std::memcpy(dst,bytes.data()+p-base,n);
        return true;
    };
    HookEvent e{};
    catalog::Site s{"test",0,0,8,8,"0","0",""};
    bytes[8]='x';
    assert(catalog::read(s,e,base,copy)==1 && e.bytes[0]=='x');
    assert(!catalog::read(s,e,0xfffffff0,copy));
    bytes.fill(1);
    assert(!catalog::read(s,e,base,copy));
    bytes.fill(0);
    s.reader="ReadU16TextAndLenDW";
    s.padding=0;
    s.codec=16;
    bytes[8]=2;
    bytes[12]='x';
    bytes[14]='y';
    assert(catalog::read(s,e,base,copy)==4 && e.bytes[2]=='y');
    bytes[11]=0xff;
    assert(!catalog::read(s,e,base,copy));
    s.reader="PCSG01124";
    s.codec=932;
    bytes={0xaa,27,0xb5,0,0xaa,'a',0,0xaa,'b',0};
    assert(catalog::read(s,e,base,copy)==2 && !std::memcmp(e.bytes.data(),"ab",2));
    s.reader="TPCSG00366";
    bytes={0x80,0xff,0x0c,0xff,0xff,0x81,0,0xff};
    assert(catalog::read(s,e,base,copy)==4 && uint8_t(e.bytes[1])==255);
    bytes.fill(0x80);
    assert(!catalog::read(s,e,base,copy));
    s.reader="TGlyphLog_page<0>";
    auto page=[](void *dst,uint32_t p,unsigned n) {
        const auto &g=catalog::pages[0];
        std::memset(dst,p==g.count?3:1,n);
        return true;
    };
    assert(catalog::read(s,e,0,page)==54);
    assert(!catalog::read(s,e,0,copy));
    HookMailbox box;
    e.channel=Channel(catalog::first);
    e.started=std::chrono::steady_clock::now()-std::chrono::seconds(1);
    e.length=2;
    box.append(e,1,1);
    box.append(e,1,2);
    HookEvent got{};
    assert(box.receive(got) && got.length==4);
    assert(!box.receive(got));
    box.append(e,2,1);
    assert(box.receive(got) && got.length==2);
}
