// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <array>
#include <cmath>
#include <cstdint>
#include <cstring>
#include <vector>

namespace lunavita::glyphs {
// Three observed ways of submitting textured quads, independent of title or shader ID.
// Coordinates are converted to the unscaled 960x544 guest screen.
enum class Layout { unknown, translated, clip, pixel, paired, paletted };
struct Sheet {
    unsigned addr=0,w=0,h=0,format=0;
    bool mono=false;
};
struct Region { int x,y,w,h; };
struct Lane {
    Layout layout{};
    unsigned vp=0,fp=0,format=0,w=0,h=0;
    bool operator==(const Lane &) const = default;
};
struct Glyph {
    unsigned addr;
    int x,y,u,v;
    int w=0,h=0;
    bool same_tile(const Glyph &g) const { return addr==g.addr && u==g.u && v==g.v; }
};
inline bool close_float(float a,float b) { return std::abs(a-b)<.001f; }
inline Layout layout(unsigned stride,const Sheet &s,const float *m,bool automatic=false) {
    if (!s.addr || s.w<128 || s.h<128 || s.w>4096 || s.h>4096) return {};
    if (stride==20 && (s.mono || automatic) && close_float(480*m[0],1) && close_float(272*m[5],-1) &&
        close_float(m[1],0) && close_float(m[4],0) && close_float(m[15],1))
        return s.mono?Layout::translated:Layout::paletted;
    if (stride==24 && !s.mono) return Layout::clip;
    if (stride==32 && !s.mono && close_float(480*m[16],1) && close_float(272*m[21],-1) &&
        close_float(m[28],-1) && close_float(m[29],1) && close_float(m[0],1) && close_float(m[5],1) &&
        close_float(m[1],0) && close_float(m[4],0)) return Layout::pixel;
    return {};
}

inline bool indices_ok(const uint16_t *idx,unsigned quads) {
    // Complete independent quads only. Never drop part of a mixed primitive.
    for (unsigned i=0;i<quads;++i,idx+=6) {
        const unsigned b=4*i;
        if (idx[0]!=b || idx[1]!=b+1 || idx[2]!=b+2) return false;
        if (!((idx[3]==b+1 && idx[4]==b+3 && idx[5]==b+2) ||
              ((idx[3]==b || idx[3]==b+1) && idx[4]==b+2 && idx[5]==b+3))) return false;
    }
    return true;
}

inline bool quad(Glyph &g,Layout kind,const Region &a,const Sheet &sheet,const float *m,
                 const float *p,unsigned floats) {
    float x[4],y[4],u[4],v[4];
    for (unsigned i=0;i<4;++i,p+=floats) {
        switch (kind) {
        case Layout::paletted:
        case Layout::translated:
            x[i]=p[0]+480*(1+m[12]); y[i]=p[1]+272*(1-m[13]); u[i]=p[3]; v[i]=p[4]; break;
        case Layout::clip:
            if (!close_float(p[5],1)) return false;
            x[i]=480*(1+p[3]); y[i]=272*(1-p[4]); u[i]=p[0]; v[i]=p[1]; break;
        case Layout::pixel:
            x[i]=p[0]+m[12]; y[i]=p[1]+m[13]; u[i]=p[2]; v[i]=p[3]; break;
        default: return false;
        }
        if (!(x[i]>=a.x-3 && x[i]<=a.x+a.w+3 && y[i]>=a.y-3 && y[i]<=a.y+a.h+3 &&
              u[i]>=0 && u[i]<=1 && v[i]>=0 && v[i]<=1)) return false;
    }
    auto extent=[](const float *q){return *std::max_element(q,q+4)-*std::min_element(q,q+4);};
    const float w=extent(x),h=extent(y);
    // Some engines emit an in-box one-pixel placeholder at line breaks.
    const bool spacer=kind==Layout::pixel && close_float(w,1) && close_float(h,1);
    // A tightly cropped interpunct may have a 3x3 ink rectangle.
    if (w<1 || h<1 || (!spacer && std::max(w,h)<(kind==Layout::paletted?2:6)) || w>56 || h>56 ||
        std::abs(w-extent(u)*sheet.w)>2 || std::abs(h-extent(v)*sheet.h)>2) return false;
    // Require four distinct corners and matching, non-mirrored UV directions.
    unsigned corners=0;
    for (unsigned i=0;i<4;++i) {
        const float dx=x[i]-x[0],dy=y[i]-y[0];
        if ((std::abs(dx)>.1f && std::abs(dx-w)>.1f) ||
            (std::abs(dy)>.1f && std::abs(dy-h)>.1f) ||
            std::abs(dx-(u[i]-u[0])*sheet.w)>2 || std::abs(dy-(v[i]-v[0])*sheet.h)>2) return false;
        corners|=1u<<unsigned((dx>.5f)+2*(dy>.5f));
    }
    if (corners!=15) return false;
    auto round=[](float f){return int(std::lround(f));};
    g={spacer ? 0u : sheet.addr,round(x[0]),round(y[0]+h/2),round(u[0]*sheet.w),round(v[0]*sheet.h),round(w),round(h)};
    return true;
}

// Pattern entries identify the first occurrence of each non-space character.
// Only a geometrically coherent prefix with repeated outline passes may arm
// a lane. Never carry a lane or its first glyph into a different text event.
struct Frame {
    Lane lane{};
    std::vector<Glyph> letters;
    unsigned quads=0,hidden=0;
    bool mixed=false;
    void add(const Lane &l,const Glyph &g) {
        if (mixed || !g.addr) return;
        if (!quads) lane=l;
        if (lane!=l || ++quads>8192) { mixed=true; return; }
        // Thick atlas outlines can extend five pixels from the first shadow.
        const int spread=l.layout==Layout::clip ? 6 : 4;
        for (const auto &old:letters)
            if (old.same_tile(g) && std::abs(g.x-old.x)<=spread && std::abs(g.y-old.y)<=spread) return;
        if (letters.size()>=256) { mixed=true; return; }
        letters.push_back(g);
    }
    bool matches(const std::vector<unsigned> &pattern) const {
        const size_t n=letters.size();
        if (mixed || n<2 || n>pattern.size() || quads<2*n) return false;
        // Palette pages can be submitted out of reading order. Group
        // by line centre before sorting each row from left to right.
        std::array<Glyph,256> sorted;
        const Glyph *line=letters.data();
        if (lane.layout==Layout::pixel) {
            std::copy(letters.begin(),letters.end(),sorted.begin());
            auto end=sorted.begin()+n;
            std::sort(sorted.begin(),end,[](auto a,auto b){return a.y<b.y;});
            for (auto start=sorted.begin();start!=end;) {
                auto stop=start+1;
                while (stop!=end && stop->y-start->y<=13) ++stop;
                std::sort(start,stop,[](auto a,auto b){return a.x<b.x;});
                start=stop;
            }
            line=sorted.data();
        }
        for (size_t i=0;i<n;++i) {
            auto &g=line[i];
            if (i) {
                auto &prev=line[i-1];
                int dx=g.x-prev.x,dy=g.y-prev.y;
                if (!((dx>=4 && dx<=64 && std::abs(dy)<=22) ||
                      (dy>=10 && dy<=78 && g.x<=line[0].x+48))) return false;
            }
            size_t j=0;
            while (j<i && !line[j].same_tile(g)) ++j;
            if (j!=pattern[i]) return false;
        }
        return true;
    }
    void clear() {
        lane={}; letters.clear(); quads=hidden=0; mixed=false;
    }
};
struct Tracker {
    Frame frame;
    Lane armed{};
    Glyph anchor{};
    bool ready=false;
    bool accept(const Lane &lane,const Glyph &first) const {
        return ready && armed==lane && (frame.hidden ||
            (anchor.same_tile(first) && std::abs(first.x-anchor.x)<=4 && std::abs(first.y-anchor.y)<=4));
    }
    void finish(const std::vector<unsigned> &pattern) {
        ready=frame.matches(pattern);
        if (ready) { armed=frame.lane; anchor=frame.letters.front(); }
        frame.clear();
    }
};
} // namespace lunavita::glyphs
