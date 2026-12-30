// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "lunavita_glyphs.h"
#include <string>

namespace lunavita::glyphs {
// Scaled atlas layout: position, packed colour, UV. Each glyph consists
// of one black shadow and one lighter face, with the same atlas rectangle.
struct Pair {
    Glyph tile{};
    int width=0,height=0;
    bool same(const Pair &b) const {
        return tile.same_tile(b.tile) && std::abs(tile.x-b.tile.x)<=1 && std::abs(tile.y-b.tile.y)<=2 &&
            width==b.width && height==b.height;
    }
};
inline bool paired(Pair &p,const Sheet &sheet,const float *v,bool automatic=false) {
    if (sheet.mono || !sheet.addr || (!automatic && (sheet.w!=512 || sheet.h!=512))) return false;
    float x[2],y[2],w[2],h[2];
    for (unsigned j=0;j<2;++j) {
        auto q=v+j*24;
        x[j]=480*(1+q[0]); y[j]=272*(1-q[1]);
        w[j]=480*(q[6]-q[0]); h[j]=272*(q[1]-q[13]);
        if (!(x[j]>=0 && y[j]>=0 && x[j]+w[j]<=960 && y[j]+h[j]<=544 &&
            w[j]>=8 && w[j]<=44 && h[j]>=10 && h[j]<=46)) return false;
        for (unsigned i=0;i<4;++i) {
            auto a=q+6*i;
            if (!close_float(a[0],q[(i&1)*6]) || !close_float(a[1],q[(i&2)*6+1]) ||
                !close_float(a[4],v[(i&1)*6+4]) || !close_float(a[5],v[(i&2)*6+5]) ||
                !(a[4]>=0 && a[4]<=1 && a[5]>=0 && a[5]<=1)) return false;
        }
    }
    uint32_t shadow,face;
    std::memcpy(&shadow,v+3,4);
    std::memcpy(&face,v+27,4);
    const float tw=sheet.w*(v[10]-v[4]),th=sheet.h*(v[17]-v[5]);
    if ((shadow&0xffffffu) || !(face&0xffffffu) ||
        !close_float(w[0],w[1]) || !close_float(h[0],h[1]) ||
        std::abs(x[0]-x[1])>5 || std::abs(y[0]-y[1])>5 ||
        (automatic ? !(tw>=8 && th>=8 && tw<=96 && th<=96 && tw<=th*2 && th<=tw*2)
                   : (!close_float(tw,35) || !close_float(th,35)))) return false;
    auto round=[](float n){return int(std::lround(n));};
    p={{sheet.addr,round(x[1]),round(y[1]),round(sheet.w*v[4]),round(sheet.h*v[5])},round(w[1]),round(h[1])};
    return true;
}

struct Paragraph {
    unsigned id;
    int x,y,w,h;
    std::u32string text;
    bool bottom=false;
    bool operator==(const Paragraph &) const = default;
};

struct Prior {
    std::u32string text;
    std::vector<unsigned> pattern;
};

struct Page {
    struct Span {
        size_t first,last;
        Paragraph caption;
        bool bottom;
        Region area;
        std::vector<unsigned> pattern;
        std::vector<Glyph> body;
        size_t skipped=0;
        bool complete() const {return body.size()==pattern.size();}
        bool extend(const Pair &g) {
            if (g.width==14 && !body.empty() && std::abs(g.tile.y-body.back().y+11)<=3) {
                ++last; // ruby above a base glyph
                return true;
            }
            if (complete() || g.width!=24 || g.height!=26) return false;
            const auto &t=g.tile;
            if (bottom && (t.x<area.x-3 || t.y<area.y-3 ||
                t.x+24>area.x+area.w+3 || t.y+26>area.y+area.h+3)) return false;
            if (!body.empty()) {
                const int dx=t.x-body.back().x,dy=t.y-body.back().y;
                if (!((dx>=6 && dx<=36 && std::abs(dy)<=2) || (dy>=27 && dy<=33 && dx<0))) return false;
            }
            size_t j=0;
            while (j<body.size() && !t.same_tile(body[j])) ++j;
            if (j!=pattern[body.size()]) return false;
            body.push_back(t);
            ++last;
            return true;
        }
    };
    std::vector<Pair> previous,now;
    std::vector<Span> locked;
    std::vector<Paragraph> visible;
    unsigned recovered=0, recovered_history=0;
    bool menu_sprite=false,covered=false;
    bool prefix=true,overflow=false,complete=false,rebuilding=false;
    size_t hidden=0;
    bool has_text() const {
        return !locked.empty() || (!previous.empty() && previous.front().tile.y<400);
    }
    // A shared draw may straddle a speaker, two paragraphs, or ruby.
    // Keep only a contiguous slice of complete shadow/face pairs.
    struct Slice { unsigned start,count; };
    Slice draw(const Pair *pairs,unsigned n,bool current) {
        const auto start=now.size();
        if (overflow || start+n>640) {overflow=true;return {0,n};}
        now.insert(now.end(),pairs,pairs+n);
        if (!prefix || locked.empty()) return {0,n};
        auto &tail=locked.back();
        size_t common=start;
        if (!rebuilding) {
            while (common<now.size() && common<previous.size() && previous[common].same(now[common])) ++common;
            // Ruby is sometimes inserted between already visible characters.
            // Replay the active paragraph from its verified opening tiles,
            // independently of the number of ruby quads in the last frame.
            if (current && !tail.complete() && common>=tail.first+2 && common<now.size()) {
                tail.last=common=tail.first;
                tail.body.clear();
                rebuilding=true;
            } else if (common<previous.size() && common<now.size()) prefix=false;
        }
        if (rebuilding || common>=previous.size()) {
            while (current && common<now.size() && tail.last==common && tail.extend(now[common])) ++common;
            if (common<now.size()) prefix=false;
        }
        auto skip=[&](size_t i){
            if (i>=common) return false;
            for (auto &span:locked)
                if (i>=span.first && i<span.last && (current || !span.bottom)) {
                    ++span.skipped;
                    return true;
                }
            return false;
        };
        unsigned left=0,right=n;
        while (left<right && skip(start+left)) ++left;
        while (left<right && skip(start+right-1)) --right;
        return {left,right-left};
    }
    // R skip can advance several paragraphs between two presentations.
    // Walk backwards only within the currently drawn page, newest first.
    // A missing translation consumes a slot. Never guess across a mismatch.
    void recover(unsigned id,const std::vector<unsigned> &pattern,const std::vector<Prior> &history) {
        if (!id || history.empty() || overflow || now.empty() ||
            std::abs(now.front().tile.y-35)>1 || now.front().tile.x<90 || now.front().tile.x>125) return;
        // A late translation can fill a previously empty slot without
        // changing the active event. Include its availability in the key.
        unsigned available=1;
        for (const auto &prior:history) available=available*2+!prior.text.empty();
        if (id==recovered && available==recovered_history) return;
        size_t end=now.size();
        for (size_t i=0;i<=history.size() && end;++i) {
            if (i) while (end && now[end-1].width==21) --end;
            size_t begin=end;
            int y=0;
            while (begin) {
                const auto &g=now[begin-1];
                if (g.width==14) {--begin;continue;}
                if (g.width!=24 || g.height!=26 || y-g.tile.y>36) break;
                y=g.tile.y;
                --begin;
            }
            // A ruby trailing the preceding paragraph is above its own
            // baseline. Don't move it into the next paragraph.
            while (begin<end && now[begin].width==14) ++begin;
            if (begin==end || !y || y>515) return;
            const int x=now[begin].tile.x;
            const auto &keys=i?history[i-1].pattern:pattern;
            if (x<90 || x>125 || keys.size()<2) return;
            Span span{begin,begin,{},false,{},keys,{}};
            while (span.last<end && span.extend(now[span.last])) {}
            if (span.last!=end || !span.complete()) return;
            if (!i) {recovered=id;recovered_history=available;}
            else if (!history[i-1].text.empty()) {
                auto it=std::lower_bound(locked.begin(),locked.end(),begin,
                    [](const Span &s,size_t k){return s.first<k;});
                if (it!=locked.end() && it->first==begin) {
                    if (it->last!=end || it->caption.text!=history[i-1].text) return;
                } else {
                    if ((it!=locked.end() && it->first<end) ||
                        (it!=locked.begin() && (it-1)->last>begin) || locked.size()>=16) return;
                    // Zero marks a recovered block. It must never authorize a
                    // new reply or stand in for the current group's audit.
                    const int h=span.body.back().y-y+30;
                    span.caption={0,x,y,842-x,std::min(h,544-y),history[i-1].text,false};
                    locked.insert(it,std::move(span));
                }
            }
            end=begin;
        }
    }
    void finish(unsigned id,const std::vector<unsigned> &pattern,const std::u32string &text,
                const Region &area,bool fresh,const std::vector<Prior> &history={}) {
        visible.clear();
        size_t common=0;
        while (common<std::min(previous.size(),now.size()) && now[common].same(previous[common])) ++common;
        if (common==previous.size()) common=now.size();
        if (rebuilding) common=locked.back().last;
        complete=false;
        hidden=0;
        for (auto &s:locked) {
            if (s.skipped && s.last<=common) {
                visible.push_back(s.caption);
                hidden=s.skipped*2;
                complete=s.complete() && s.skipped==s.last-s.first;
            }
            s.skipped=0;
        }
        std::erase_if(locked,[&](const Span &s){
            return s.last>common || (fresh && (s.bottom || !s.complete())) || (s.bottom && !id);
        });
        if (id && !overflow && !text.empty() && pattern.size()>=2 && !now.empty() &&
            (locked.empty() || locked.back().caption.id!=id)) {
            // Only the latest paragraph may acquire the current reply.
            // A new paragraph starts after a name or a 46px baseline step.
            size_t begin=now.size();
            int baseline=-100;
            for (size_t i=0;i<now.size();++i) {
                auto &g=now[i];
                if (g.width==14) continue;
                if (g.width!=24 || g.height!=26) {begin=now.size(); baseline=-100;continue;}
                if (g.tile.y-baseline>36) begin=i;
                baseline=g.tile.y;
            }
            if (begin<now.size() && locked.size()<16 && (locked.empty() || begin>=locked.back().last)) {
                const int x=now[begin].tile.x,y=now[begin].tile.y;
                // Wait out the four-pixel entrance animation before arming.
                // A leading dialogue quote overhangs the indented baseline.
                const bool bottom=std::abs(y-434)<=1 && x>=166 && x<=200;
                const bool novel=std::abs(now.front().tile.y-35)<=1 &&
                    now.front().tile.x>=90 && now.front().tile.x<=125 && x>=90 && x<=125;
                if ((novel && y<=515) || bottom) {
                    const int h=30*int((pattern.size()+33)/34);
                    Paragraph caption{id,bottom?area.x:x,bottom?area.y:y,
                        bottom?area.w:842-x,bottom?area.h:std::min(h,544-y),text,bottom};
                    Span next{begin,begin,caption,bottom,area,pattern,{}};
                    while (next.last<now.size() && next.extend(now[next.last])) {}
                    const bool fits=!bottom || (area.x+area.w+3>=std::min(912,x+24+int(pattern.size()-1)*21)
                        && area.y+area.h+3>=y+26+30*int((pattern.size()-1)/35));
                    if (next.last==now.size() && (next.complete() || (fits && next.body.size()>=3)))
                        locked.push_back(std::move(next));
                }
            }
        }
        if (common<previous.size() || now.empty()) recovered=0;
        if (common==now.size() && !fresh) recover(id,pattern,history);
        previous.swap(now);
        now.clear();
        prefix=true; overflow=rebuilding=false;
    }
};
} // namespace lunavita::glyphs
