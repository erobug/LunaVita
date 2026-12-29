// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <cstdint>
#include <span>

namespace lunavita {
// GOF: the game expands 4-bit coverage to palette indices in a P8 texture.
// Alignment varies across font sets. Verify all four rows before hiding a quad.
inline int qr_marker(std::span<const uint8_t> pixels, unsigned width, unsigned stride) {
    constexpr uint8_t signature[] = {15,0,15,15,0,15,0,0,15,15,15,0};
    if (width < 24 || width > 64 || stride < width || stride > 256 || pixels.size() < 4*stride)
        return 0;
    for (size_t y=0; y+4*stride<=pixels.size(); y+=stride) {
        for (unsigned x=0; x+24<=width; ++x) {
            const uint8_t *p = pixels.data()+y+x;
            if (*p!=15 || !std::equal(signature,signature+12,p))
                continue;
            int id = 0;
            for (int i=0; i<12; ++i) {
                if (p[12+i]!=0 && p[12+i]!=15)
                    return 0;
                if (p[12+i])
                    id |= 1<<i;
            }
            for (int j=1; j<4; ++j)
                if (!std::equal(p,p+24,p+j*stride))
                    return 0;
            return id;
        }
    }
    return 0;
}
} // namespace lunavita
