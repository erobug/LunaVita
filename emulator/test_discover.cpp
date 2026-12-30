// Synthetic discovery fixtures. No Vita3K or game binaries needed.
#include "vita3k/cpu/src/lunavita_discover.h"
#include <cassert>
#include <cstring>
#include <string>

using namespace lunavita::discovery;

static bool detects(std::string s, bool wide) {
    bool found=false;
    sample([&](uint8_t *dst,unsigned off,unsigned n) {
        if (off+n>s.size()) return false;
        std::memcpy(dst,s.data()+off,n);
        return true;
    }, [&](bool is_wide,const Bytes &,unsigned n) {
        if (is_wide==wide && n==s.size()-(wide?2:1)) found=true;
    });
    return found;
}

int main() {
    assert(entry(true,0xb500));
    assert(entry(true,0x47f0e92d));
    assert(entry(false,0xe92d4001));
    assert(!entry(true,0xb400));
    assert(!entry(false,0x01020304));
    assert(!detects(std::string("\x82\xa0\x82\xa2\x81\0",6),false));
    // Unmapped page immediately following the terminator.
    assert(detects(std::string("\x82\xc5\xd3\xa4!\0",6),false));
    assert(detects(std::string("A\x82\xa0\x82\xa2\0",6),false));
    assert(detects(std::string("A\xe3\x81\x82\xe3\x81\x84\0",8),false));
    assert(detects(std::string("A\0\x42\x30\x44\x30\0\0",8),true));
    assert(!detects(std::string("\x44\x30\x42\x30",4),true));
    assert(!detects(std::string("\x24\x81\x32\x81\0\0",6),true));
    assert(!detects(std::string("header\0",7),false));
    assert(!detects(std::string(capacity,'A'),false));
    // A short read need not be the last one. Subsequent full-size reads
    // must still fit in the buffer even after an unaligned advance.
    for (unsigned first:{2u,4u,8u}) {
        unsigned end=0;
        sample([&](uint8_t *dst,unsigned off,unsigned n) {
            assert(off==end && n%2==0 && off+n<=capacity);
            if (!off && n>first) return false;
            std::memset(dst,'A',n);
            end+=n;
            return true;
        }, [](bool,const Bytes &,unsigned){assert(false);});
        assert(end==capacity);
    }
}
