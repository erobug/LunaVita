// SPDX-License-Identifier: GPL-2.0-or-later
#include "vita3k/renderer/src/lunavita_effects.h"
#include <cassert>
#include <sstream>

int main() {
    using namespace lunavita;
    TextStyle s;
    std::istringstream in("effects-v1 1 16711680 100 5 90 255 50 3 65280 0\n");
    assert(s.load(in));
    const auto before=s;
    for (const char *bad : {"effects-v1 1 0 80 1 0 0 0 0 0 201",
        "effects-v1 1 0 80 1 0 0 0 0 0 0 x", "invalid", "effects-v1 -1 0 0 0 0 0 0 0 0 0"}) {
        std::istringstream row(bad);
        assert(!s.load(row) && s==before);
    }
    constexpr int w=25,h=25;
    std::vector<uint8_t> mask(w*h),out;
    mask[12*w+12]=255;
    auto px=[&](int x,int y,int c){return int(out[4*(y*w+x)+c]);};
    composite_text(out,mask,w,h,s);
    assert(px(12,12,0)==255 && px(12,12,1)==255 && px(12,12,2)==255 && px(12,12,3)==255);
    assert(px(11,12,0)==255 && px(11,12,1)==0 && px(11,12,3)==255);
    assert(px(12,17,2)==255 && px(12,17,3)==127 && !px(12,7,3));
    s.angle=180;
    composite_text(out,mask,w,h,s,1,true);
    assert(px(7,12,2)==255 && px(7,12,3)==127 && !px(12,12,3));
    s.opacity=0;
    s.strength=100;
    composite_text(out,mask,w,h,s);
    int a=px(14,12,3);
    assert(px(14,12,1)==255 && a>0 && a<128);
    s.strength=200;
    composite_text(out,mask,w,h,s);
    assert(px(14,12,3)==2*a);
    mask.assign(w*h,0);
    composite_text(out,mask,w,h,s);
    assert(std::all_of(out.begin(),out.end(),[](auto x){return !x;}));
    mask[0]=255;
    s.angle=225;
    s.distance=12;
    s.opacity=100;
    s.radius=12;
    composite_text(out,mask,w,h,s,2,true);
    assert(!px(0,0,3) && px(1,1,3)==255);
}
