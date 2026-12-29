// SPDX-License-Identifier: GPL-2.0-or-later
#include "../src/lunavita_qr_marker.h"
#include "../src/lunavita_qr_lines.h"
#include <iostream>
#include <array>
#include <cassert>

int main(int argc,char **argv) {
    for (auto width : {28u,29u}) {
        const unsigned offset = width == 28 ? 128 : 65;
        for (unsigned tag=1; tag<=1024; ++tag) {
            std::array<uint8_t,32*30> pixels{};
            const uint8_t sig[] = {15,0,15,15,0,15,0,0,15,15,15,0};
            for (int i=0; i<4; ++i) {
                auto p = pixels.begin()+offset+32*i;
                std::copy(sig,sig+12,p);
                for (int j=0; j<12; ++j)
                    p[12+j] = tag&(1<<j) ? 15 : 0;
            }
            assert(lunavita::qr_marker(pixels,width,32)==int(tag));
            assert(!lunavita::qr_marker(pixels,width,20));
            assert(!lunavita::qr_marker(std::span(pixels).first(offset+96),width,32));
            pixels[offset+96] = 1;
            assert(!lunavita::qr_marker(pixels,width,32));
        }
    }
    assert(!lunavita::qr_pair(1,1,900));
    assert(!lunavita::qr_pair(2,514,513));
    for (int i=1;i<=262144;++i)
        assert(lunavita::qr_pair((i-1)%512+1,(i-1)/512+513,262144)==i);
    for (int i=1;i<argc;++i) {
        lunavita::QrLines lines;
        lines.open(argv[i]);
        size_t peak=0;
        std::vector<size_t> hashes;
        std::hash<std::u32string_view> hash;
        for (int k=1;k<=lines.total;++k) {
            hashes.push_back(hash(lines.get(k)));
            peak=std::max(peak,lines.resident());
        }
        for (int k=lines.total;k>0;--k)
            assert(hash(lines.get(k))==hashes[k-1]);
        std::cout<<argv[i]<<" count="<<lines.total<<" peak_scene_bytes="<<peak<<" reverse=OK\n";
    }
}
