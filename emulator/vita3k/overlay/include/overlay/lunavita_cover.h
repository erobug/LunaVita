// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <cmath>
#include <istream>
#include <mutex>
#include <ostream>
#include <string>

namespace lunavita {
// All positions are in the same 960 x 544 space as the subtitle canvas.
struct Cover {
    int mode=0, rgb=0x162238;
    int x=206, y=399, w=642, h=116;
    static constexpr int min_w=32, min_h=24;

    bool covers(int left,int top,int width,int height) const {
        return mode==2 || (mode==1 && x<left+width && left<x+w && y<top+height && top<y+h);
    }
    void load(std::istream &in) {
        Cover next;
        std::string tag;
        if (in>>tag>>next.mode>>next.rgb>>next.x>>next.y>>next.w>>next.h &&
            tag=="cover-v1" && next.mode>=0 && next.mode<=2 && next.rgb>=0 && next.rgb<=0xffffff &&
            next.w>=min_w && next.w<=960 && next.h>=min_h && next.h<=544 &&
            next.x>=0 && next.x<=960-next.w && next.y>=0 && next.y<=544-next.h)
            *this=next;
    }
    void save(std::ostream &out) const {
        out<<"cover-v1 "<<mode<<' '<<rgb<<' '<<x<<' '<<y<<' '<<w<<' '<<h<<'\n';
    }
    void move(int dx,int dy) {
        x=std::clamp(x+dx,0,960-w);
        y=std::clamp(y+dy,0,544-h);
    }
};

struct CoverDrag {
    enum { Left=1, Right=2, Top=4, Bottom=8, Move=16, Draw=32 };
    int op=0, sx=0, sy=0;
    Cover start;
    void begin(Cover c,int x,int y) {
        start=c; sx=x; sy=y;
        const int r=c.x+c.w,b=c.y+c.h;
        constexpr int radius=10;
        if (x<c.x-radius || x>r+radius || y<c.y-radius || y>b+radius) {
            op=Draw;
            return;
        }
        op=0;
        if (std::abs(x-c.x)<=radius) op|=Left;
        if (std::abs(x-r)<=radius) op|=Right;
        if (std::abs(y-c.y)<=radius) op|=Top;
        if (std::abs(y-b)<=radius) op|=Bottom;
        if (!op) op=Move;
    }
    Cover update(int x,int y) const {
        Cover c=start;
        if (op==Move) c.move(x-sx,y-sy);
        else if (op==Draw) {
            x=std::clamp(x,0,960); y=std::clamp(y,0,544);
            if (std::abs(x-sx)>=Cover::min_w && std::abs(y-sy)>=Cover::min_h) {
                c.x=std::min(sx,x); c.y=std::min(sy,y);
                c.w=std::abs(x-sx); c.h=std::abs(y-sy);
            }
        } else {
            const int r=c.x+c.w,b=c.y+c.h;
            if (op&Left) { c.x=std::clamp(c.x+x-sx,0,r-Cover::min_w); c.w=r-c.x; }
            if (op&Top) { c.y=std::clamp(c.y+y-sy,0,b-Cover::min_h); c.h=b-c.y; }
            if (op&Right) c.w=std::clamp(c.w+x-sx,Cover::min_w,960-c.x);
            if (op&Bottom) c.h=std::clamp(c.h+y-sy,Cover::min_h,544-c.y);
        }
        return c;
    }
};

struct CoverView {
    Cover box;
    bool edit=false, picking=false, hidden=false, failed=false;
};

class CoverState {
    mutable std::mutex mutex;
    CoverView view;
public:
    CoverView read() const {
        std::lock_guard guard(mutex);
        return view;
    }
    void apply(CoverView value) {
        std::lock_guard guard(mutex);
        view=value;
    }
};
} // namespace lunavita
