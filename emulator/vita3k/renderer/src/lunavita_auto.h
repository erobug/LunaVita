// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "lunavita_page.h"

namespace lunavita::glyphs {
// No title, shader whitelist, reference screenshots or dialogue rectangle.
// Gather observations first. The next frame may suppress only those same
// tiles at the measured positions, in the same rendering lane.
struct Automatic {
    using Pattern=std::vector<unsigned>;
    struct Source {
        std::u32string text;
        Pattern normal,indented;
    };
    struct Mark {
        Glyph g;
        unsigned passes=0,hidden=0;
    };
    struct Line {
        int y=0,left=0,right=0,size=0;
        std::vector<size_t> cells,ruby;
    };
    struct Target {
        Lane lane;
        std::vector<Glyph> cells;
        Paragraph caption;
        bool complete=false;
        unsigned letters=0;
        Pattern remaining;
        // A typewriter may add one or more tiles before presentation.
        // A new tile needs both geometric and source-prefix confirmation.
        bool extend(const Glyph &g) {
            if (remaining.empty() || !letters || letters>=remaining.size()) return false;
            const auto &prev=cells[letters-1];
            const int dx=g.x-prev.x,dy=g.y-prev.y;
            int em=std::max(prev.w,prev.h);
            // A cropped comma is much narrower than the text advance.
            if (lane.layout==Layout::paletted)
                for (auto &a:cells) em=std::max({em,a.w,a.h});
            if (lane.layout==Layout::paired && g.h*4<prev.h*3 && dy<0 && dy>=-em &&
                g.x>=caption.x && g.x<=prev.x+em*2) {
                cells.push_back(g);
                return true;
            }
            if (!((dx>=4 && dx<=2*em && std::abs(dy)<=em/2) ||
                  (dy>=em*2/3 && dy<=em*2 && std::abs(g.x-cells.front().x)<=em*2))) return false;
            unsigned first=0;
            while (first<letters && !cells[first].same_tile(g)) ++first;
            if (remaining[letters]!=first) return false;
            cells.insert(cells.begin()+letters,g);
            ++letters;
            return true;
        }
    };
    struct Cluster {
        Lane lane;
        std::vector<Mark> marks;
        std::vector<Line> lines;
        bool paired() const {return lane.layout==Layout::paired;}
        bool single() const {return lane.layout==Layout::paletted;}
        unsigned min_passes() const {return single()?1:2;}
        bool same(const Glyph &a,const Glyph &b) const {
            int d=paired()?2:lane.layout==Layout::clip?6:4;
            return a.same_tile(b) && a.w==b.w && a.h==b.h &&
                std::abs(a.x-b.x)<=d && std::abs(a.y-b.y)<=d;
        }
        size_t find(const Glyph &g) const {
            for (size_t i=0;i<marks.size();++i) if (same(marks[i].g,g)) return i;
            return marks.size();
        }
        // Split by baseline, then separate detached labels and controls.
        // Ignore a smaller interlinear reading only when it has a base.
        void rows() {
            std::vector<size_t> order;
            for (size_t i=0;i<marks.size();++i)
                if (marks[i].passes>=min_passes()) order.push_back(i);
            std::sort(order.begin(),order.end(),[&](auto a,auto b){return marks[a].g.y<marks[b].g.y;});
            for (auto i:order) {
                auto &g=marks[i].g;
                if (lines.empty() || g.y-lines.back().y>(paired()?3:13)) {
                    lines.emplace_back();
                    lines.back().y=g.y;
                }
                auto &l=lines.back();
                l.size=std::max({l.size,g.h,g.w});
                l.cells.push_back(i);
            }
            std::vector<Line> runs;
            for (auto &l:lines) {
                std::sort(l.cells.begin(),l.cells.end(),[&](auto a,auto b){return marks[a].g.x<marks[b].g.x;});
                for (auto i:l.cells) {
                    auto &g=marks[i].g;
                    if (runs.empty() || runs.back().y!=l.y || g.x-runs.back().right>std::max(32,l.size*2)) {
                        runs.emplace_back();
                        runs.back().y=l.y;
                        runs.back().left=g.x;
                    }
                    auto &r=runs.back();
                    r.size=std::max({r.size,g.h,g.w});
                    r.right=std::max(r.right,g.x+g.w);
                    r.cells.push_back(i);
                }
            }
            lines.clear();
            for (size_t i=0;i<runs.size();++i) {
                auto &r=runs[i];
                bool reading=false;
                if (paired()) for (size_t j=i+1;j<runs.size();++j) {
                    auto &b=runs[j];
                    if (b.y-r.y>b.size || b.y==r.y || r.size*4>b.size*3 ||
                        r.left<b.left-b.size || r.right>b.right+b.size) continue;
                    b.ruby.insert(b.ruby.end(),r.cells.begin(),r.cells.end());
                    reading=true;
                    break;
                }
                if (!reading) lines.push_back(std::move(r));
            }
        }
        bool joined(size_t i) const {
            auto &a=lines[i-1],&b=lines[i];
            const int dy=b.y-a.y,em=std::max(a.size,b.size);
            return dy>=em*2/3 && dy<=em*5/3 && std::abs(a.left-b.left)<=em*2 &&
                (!paired() || std::abs(a.size-b.size)<=2);
        }
        // Validate entire rows. Never take a substring of a label just
        // because it has the same character count as the current line.
        bool match(size_t start,size_t end,const Pattern &keys,Target &t,bool growing=false) const {
            if (keys.size()<2 || start>=end) return false;
            int left=960,right=0,top=544,bottom=0,em=0;
            for (size_t i=start;i<end;++i) {
                auto &r=lines[i];
                if (i>start && !joined(i)) return false;
                em=std::max(em,r.size);
                left=std::min(left,r.left);
                right=std::max(right,r.right);
                for (auto k:r.cells) {
                    const auto &g=marks[k].g;
                    size_t j=0;
                    while (j<t.cells.size() && !g.same_tile(t.cells[j])) ++j;
                    if (t.cells.size()>=keys.size() || keys[t.cells.size()]!=j) return false;
                    top=std::min(top,g.y-g.h/2);
                    bottom=std::max(bottom,g.y+(g.h+1)/2);
                    t.cells.push_back(g);
                }
            }
            if (t.cells.size()!=keys.size() && !growing) return false;
            t.letters=unsigned(t.cells.size());
            for (size_t i=start;i<end;++i)
                for (auto k:lines[i].ruby) t.cells.push_back(marks[k].g);
            // Derive bounds from the actual run including its first indent.
            // Reserve one baseline per measured row for translated text.
            int rows=int(end-start);
            int x=std::max(0,left-2),y=std::max(0,top-2);
            int w=std::min(960-x,std::max(32,right-x+4));
            if (growing) {
                // A manual newline may follow a very short opening.
                // Don't treat that first line as the width of the box.
                const int advance=std::max(8,em);
                int limit=std::max(w,960-x-std::min(x,em*4));
                w=std::min(limit,advance*int(keys.size())+6);
                rows=std::max(rows,(int(keys.size())*advance+w-1)/w);
                t.remaining=keys;
            }
            int h=std::min(544-y,std::max(bottom-y+3,rows*std::clamp(em+5,26,42)));
            if (w<24 || h<16) return false;
            t.lane=lane;
            t.caption={0,x,y,w,h,{},y>=544/2};
            t.complete=!growing;
            return true;
        }
        bool block(size_t end,const Source &s,Target &out,size_t &begin) const {
            const auto &keys=paired() && !s.indented.empty()?s.indented:s.normal;
            size_t count=0;
            begin=end;
            while (begin && count<keys.size()) count+=lines[--begin].cells.size();
            if (count!=keys.size() || !match(begin,end,keys,out)) return false;
            out.caption.text=s.text;
            return true;
        }
    };
    std::vector<Cluster> groups;
    // A short unchanging menu label is not evidence of progressive text.
    struct Start {
        Lane lane; Glyph first; size_t count;
        unsigned id;
        // Retain proof of typewriter motion while a translation is pending.
        // These cells never enter targets and cannot suppress any draw.
        std::vector<Glyph> observed;
    };
    std::vector<Start> previous;
    std::vector<Target> targets;
    std::vector<Paragraph> visible;
    bool overflow=false,covered=false;
    unsigned total=0,hidden=0,letters=0;
    bool complete=false;
    void clear_frame() {groups.clear();overflow=false;total=0;covered=false;}
    // The unmodified remainder must be a contiguous range of indices.
    // If it isn't, leave the entire draw alone.
    Page::Slice draw(Lane lane,const Glyph *data,unsigned count,bool live,bool transition=false) {
        if (overflow || total+count>8192 || count>256) {overflow=true;return {0,count};}
        total+=count;
        auto it=std::find_if(groups.begin(),groups.end(),[&](auto &g){return g.lane==lane;});
        if (it==groups.end()) {
            if (groups.size()>=16) {overflow=true;return {0,count};}
            groups.push_back({lane});
            it=groups.end()-1;
        }
        auto &group=*it;
        // The single-pass path accepts only a whole batch in reading order.
        // Recheck the entire growing prefix before hiding even the first tile.
        bool matched=false;
        if (group.single() && live) for (const auto &target:targets) {
            if (target.lane!=lane || count<target.letters) continue;
            auto trial=target;
            unsigned i=0;
            while (i<count && (i<target.letters ? group.same(target.cells[i],data[i]) :
                trial.extend(data[i]))) ++i;
            if (i==count) {matched=true;break;}
        }
        unsigned step=group.paired()?2:1;
        size_t slots[256]{};
        bool remove[256]{};
        bool any=false;
        for (unsigned i=0;i<count;++i) {
            auto &g=data[i];
            if (!g.addr) {remove[i]=true;continue;}
            size_t k=group.find(g);
            if (k==group.marks.size()) {
                if (k>=640) {overflow=true;return {0,count};}
                group.marks.push_back({g});
            }
            slots[i]=k;
            group.marks[k].passes+=step;
            if (group.single()) {
                if (matched) any=remove[i]=true;
                continue;
            }
            for (auto &t:targets) {
                if (t.lane!=lane || (!live && !(transition && group.paired() && t.complete))) continue;
                if (std::any_of(t.cells.begin(),t.cells.end(),[&](auto &a){return group.same(a,g);}) ||
                    (live && t.extend(g))) {
                    any=remove[i]=true;
                    break;
                }
            }
        }
        if (!any) return {0,count};
        unsigned left=0,right=count;
        while (left<right && remove[left]) ++left;
        while (right>left && remove[right-1]) --right;
        for (unsigned i=left;i<right;++i)
            if (data[i].addr && remove[i]) return {0,count};
        for (unsigned i=0;i<count;++i)
            if (data[i].addr && remove[i]) group.marks[slots[i]].hidden+=step;
        return {left,right-left};
    }
    void finish(unsigned id,const Source &current,const std::vector<Source> &prior,bool fresh) {
        visible.clear();complete=false;hidden=letters=0;
        std::vector<Target> carried;
        if (!overflow) for (auto &t:targets) {
            for (auto &g:groups) if (g.lane==t.lane) {
                unsigned n=0;
                for (const auto &tile:t.cells) {
                    size_t k=g.find(tile);
                    if (k>=g.marks.size() || g.marks[k].passes<g.min_passes() || g.marks[k].passes!=g.marks[k].hidden) {n=0;break;}
                    n+=g.marks[k].hidden;
                }
                if (!n) continue;
                if (fresh || !id || !t.caption.id) {
                    if (!g.paired() || !t.complete) continue;
                    t.caption.id=0;
                    carried.push_back(t);
                }
                visible.push_back(t.caption);
                if (id && t.caption.id==id) {complete=t.complete;hidden=n;letters=t.letters;}
            }
        }
        if (covered) {visible.clear();complete=false;}
        auto old=std::move(targets);
        auto starts=std::move(previous);
        targets.clear();
        previous.clear();
        if (!id || overflow || fresh || current.normal.empty()) {
            targets=std::move(carried);
            clear_frame();
            return;
        }
        std::vector<Target> chosen;
        unsigned best=0;
        bool tie=false;
        for (auto &g:groups) {
            g.rows();
            if (g.lines.empty()) continue;
            size_t first=g.lines.size()-1;
            while (first && g.joined(first)) --first;
            const auto &anchor=g.marks[g.lines[first].cells.front()].g;
            size_t length=0;
            for (size_t i=first;i<g.lines.size();++i) length+=g.lines[i].cells.size();
            previous.push_back({g.lane,anchor,length,id,{}});
            // Wait until the row stops sliding into view. Test measured
            // motion, not a particular baseline or dialogue position.
            const auto same_run=std::find_if(old.begin(),old.end(),[&](auto &t){
                return t.caption.id==id && t.lane==g.lane && g.same(t.cells.front(),anchor);
            });
            // Keep a confirmed run through subpixel rounding at the end
            // of an entrance. Requiring exact y again blanks one frame.
            const bool moving=g.paired() && same_run==old.end() &&
                !std::any_of(starts.begin(),starts.end(),[&](auto &s){
                    return s.lane==g.lane && g.same(s.first,anchor) && s.first.y==anchor.y;
                });
            const bool continuing=same_run!=old.end() && !same_run->complete;
            bool growing=continuing || std::any_of(starts.begin(),starts.end(),[&](auto &s){
                return s.id==id && s.lane==g.lane && g.same(s.first,anchor) && s.count<length;
            });
            if (moving) continue;
            if (g.single() && !covered && length>=3 && length<=current.normal.size()) {
                Target sample;
                if (g.match(first,g.lines.size(),current.normal,sample,true)) {
                    if (!growing) growing=std::any_of(starts.begin(),starts.end(),[&](const auto &s){
                        return s.id==id && s.lane==g.lane && s.observed.size()==length &&
                            std::equal(s.observed.begin(),s.observed.end(),sample.cells.begin(),
                                [&](const Glyph &a,const Glyph &b){return g.same(a,b);});
                    });
                    if (growing && current.text.empty())
                        previous.back().observed=std::move(sample.cells);
                }
            }
            // With no outline or shadow, demand an observed typewriter
            // progression. A static speaker name on this atlas is insufficient.
            if (g.single() && !growing && same_run==old.end()) continue;
            for (size_t end=1;end<=g.lines.size();++end) {
                if (g.single() && (end!=g.lines.size() || length<3 || g.lines[first].size<10)) continue;
                Target t;
                size_t begin;
                if (!g.block(end,current,t,begin)) {
                    const auto &keys=g.paired() && !current.indented.empty()?current.indented:current.normal;
                    if (end!=g.lines.size() || g.lane.layout==Layout::pixel || !growing ||
                        length<3 || length>=keys.size() || current.text.empty()) continue;
                    t={};
                    begin=first;
                    if (!g.match(begin,end,keys,t,true)) continue;
                    t.caption.text=current.text;
                    for (auto &last:old)
                        if (last.caption.id==id && !last.complete && last.lane==t.lane &&
                            g.same(last.cells.front(),t.cells.front())) t.caption=last.caption;
                }
                // An unchanged, already translated paragraph cannot be
                // taken over by the next reply while a page is appending.
                if (std::any_of(carried.begin(),carried.end(),[&](auto &a){
                    return a.lane==t.lane && g.same(a.cells.front(),t.cells.front());
                })) continue;
                t.caption.id=id;
                std::vector<Target> chain;
                if (!t.caption.text.empty()) chain.push_back(std::move(t));
                unsigned score=1;
                for (auto &s:prior) {
                    if (!begin || g.single()) break;
                    // A smaller intervening row can be a speaker label.
                    if (begin>1 && g.lines[begin-1].size+2<g.lines[begin].size &&
                        g.lines[begin-2].size==g.lines[begin].size) --begin;
                    Target prev;
                    size_t earlier;
                    if (!g.block(begin,s,prev,earlier)) break;
                    if (g.lines[begin].y-g.lines[begin-1].y>g.lines[begin].size*5) break;
                    ++score;
                    if (!s.text.empty()) chain.push_back(std::move(prev));
                    begin=earlier;
                }
                if (score>best) {
                    chosen=std::move(chain);
                    best=score;
                    tie=false;
                } else if (score==best) tie=true;
            }
        }
        if (!tie && best) {
            targets.assign(chosen.rbegin(),chosen.rend());
            // Use the same F8 offset for the whole page even if its
            // last paragraph is below the centre of the viewport.
            if (!targets.empty()) for (auto &t:targets) t.caption.bottom=targets.front().caption.bottom;
        } else if (!best) targets=std::move(carried);
        clear_frame();
    }
};
} // namespace lunavita::glyphs
