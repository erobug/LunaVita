// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <cstddef>

namespace lunavita {
// Only fold complete repetitions. A partial suffix or one different
// screen position must still trigger a new recognition decision.
template<class Draws>
size_t unique_draw_count(const Draws &draws) {
    for (size_t n=2;n<=draws.size()/2;++n) {
        if (draws.size()%n || draws[n].key!=draws[0].key) continue;
        bool same=true;
        for (size_t i=n;i<draws.size();++i)
            if (draws[i].key!=draws[i%n].key) { same=false; break; }
        if (same) return n;
    }
    return draws.size();
}
} // namespace lunavita
