// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <array>
#include <chrono>
#include <cstring>
#include <bit>
#include "lunavita_draws.h"
#include "lunavita_page.h"
#include "lunavita_auto.h"
#include "../../cpu/src/lunavita_hook.h"

// Independent of game scripts, archive decoders and tagged glyphs.
namespace lunavita {
struct Candidate {
    uint32_t w,h,format,indices,order,vp,fp,block;
    std::array<float,64> uniform;
    std::array<float,16> vertices;
    std::vector<uint8_t> mask;
    uint64_t key;
};
struct Response {
    unsigned id=0,serial=0;
    int mode=0,x=0,y=0,w=0,h=0;
    std::set<unsigned> selected;
    std::u32string text;
    std::vector<unsigned> pattern;
    std::vector<glyphs::Prior> history;
    glyphs::Automatic::Source source;
    std::vector<glyphs::Automatic::Source> earlier;
    bool transparent=false,complete=false;
};

// One stable texture for all the translated paragraphs on a page.
struct PageImage final : ::overlay::image_info_base {
    std::vector<uint8_t> pixels,mask;
    const uint8_t *get_data() const override { return pixels.data(); }
    void paint(const stbtt_fontinfo &font,const std::vector<glyphs::Paragraph> &blocks,CaptionOptions::Values v,const StyleWatch &fx) {
        w=960; h=544; channels=bpp=4;
        pixels.assign(w*h*4,0);
        mask.assign(w*h,0);
        for (auto &b:blocks) {
            // Keep the translated paragraph within its original vertical slot.
            const bool bottom=b.bottom;
            int x=std::clamp(b.x+(bottom?v.x:v.nx),0,960-b.w);
            int y=std::clamp(b.y+(bottom?v.y:v.ny),0,544-b.h);
            int em=std::min({v.size,b.h-3,42});
            while (em>6 && (b.w-4)/em * (b.h/(em+3))<int(b.text.size())) --em;
            if (em<1) continue;
            const float scale=stbtt_ScaleForMappingEmToPixels(&font,float(em));
            const int columns=std::max(1,(b.w-4)/em);
            int left=x+2,top=y,cut=0;
            for (int i=0;i<int(b.text.size());++i) {
                if (i==cut) {
                    if (i) {left=x+2; top+=em+3;}
                    const int remaining=int(b.text.size())-i;
                    const int rows=(remaining+columns-1)/columns;
                    cut=i+(remaining+rows-1)/rows;
                    // Keep punctuation with its preceding character.
                    if (rows>1) {
                        int lo=std::max(i+1,int(b.text.size())-(rows-1)*columns);
                        int hi=std::min(i+columns,int(b.text.size())-1);
                        int best=10000,split=cut;
                        for (int j=lo;j<=hi;++j) {
                            int cost=std::abs(j-cut)+(QrCanvas::closing(b.text[j])?100:0)-
                                (QrCanvas::closing(b.text[j-1])?5:0);
                            if (cost<best) {best=cost;split=j;}
                        }
                        cut=split;
                    }
                }
                auto c=b.text[i];
                const int g=stbtt_FindGlyphIndex(&font,int(c));
                int x0,y0,x1,y1;
                stbtt_GetGlyphBitmapBox(&font,g,scale,scale,&x0,&y0,&x1,&y1);
                int gw=x1-x0,gh=y1-y0;
                if (gw>0 && gh>0 && gw<=w && gh<=h) {
                    int dx=std::clamp(left+x0,0,w-gw);
                    int dy=std::clamp(top+int(em*.88)+y0,0,h-gh);
                    stbtt_MakeGlyphBitmap(&font,mask.data()+dy*w+dx,gw,gh,w,scale,scale,g);
                }
                left+=em;
            }
        }
        if (fx.custom) {
            composite_text(pixels,mask,w,h,fx.style);
            dirty=true;
            return;
        }
        for (int y=0;y<h;++y) for (int x=0;x<w;++x) {
            int i=y*w+x,a=mask[i];
            if (!a) continue;
            for (int j=std::max(0,y-2);j<=std::min(h-1,y+2);++j)
                for (int k=std::max(0,x-2);k<=std::min(w-1,x+2);++k) {
                    if ((k-x)*(k-x)+(j-y)*(j-y)>5) continue;
                    auto &alpha=pixels[4*(j*w+k)+3];
                    alpha=std::max(alpha,uint8_t(a*220/255));
                }
            auto p=pixels.data()+4*i;
            p[0]=p[1]=p[2]=uint8_t(a);
            p[3]=std::max(p[3],uint8_t(a));
        }
        dirty=true;
    }
};

struct UniversalLayer final : ::overlay::overlay {
    QrCanvas canvas;
    PageImage sheet;
    bool complete=false;
    std::vector<glyphs::Paragraph> paragraphs;
    Response reply;
    std::u32string painted;
    ::overlay::compiled_resource get_compiled() override {
        ::overlay::compiled_resource result;
        const auto &opt=caption_options();
        auto v=opt.read();
        auto &r=reply;
        const auto control=opt.cover.read();
        const auto &c=control.box;
        if (opt.menu && control.picking) return result;
        if ((c.mode==2 && !std::getenv("LUNAVITA_HOOK_OVERLAY")) || (c.mode && opt.menu && !std::getenv("LUNAVITA_AUTO_LAYOUT")) || (r.mode==2 && !r.transparent && c.covers(r.x,r.y,r.w,r.h))) {
            auto rect=[&](int x,int y,int w,int h,int color) {
                ::overlay::overlay_element box;
                box.set_pos(x,y);
                box.set_size(w,h);
                box.back_color={((color>>16)&255)/255.f,((color>>8)&255)/255.f,(color&255)/255.f,1.f};
                result.add(box.get_compiled());
            };
            rect(c.x,c.y,c.w,c.h,c.rgb);
            if (opt.menu && control.edit) {
                constexpr int mint=0x8af0d9;
                rect(c.x,c.y,c.w,2,mint);
                rect(c.x,c.y+c.h-2,c.w,2,mint);
                rect(c.x,c.y,2,c.h,mint);
                rect(c.x+c.w-2,c.y,2,c.h,mint);
                for (int i=0;i<=2;++i) for (int j=0;j<=2;++j) {
                    if (i==1 && j==1) continue;
                    const int x=std::clamp(c.x+c.w*i/2-6,0,948);
                    const int y=std::clamp(c.y+c.h*j/2-6,0,532);
                    rect(x,y,12,12,0x10233c);
                    rect(x+2,y+2,8,8,mint);
                }
            }
        }
        if (r.mode==1 && !opt.menu) {
            ::overlay::overlay_element box;
            box.set_pos(r.x,r.y);
            box.set_size(r.w,r.h);
            box.back_color={0.04f,0.92f,0.72f,0.36f};
            result.add(box.get_compiled());
            return result;
        }
        const bool sample=r.mode!=2;
        if (sample && !opt.menu && paragraphs.empty()) return result;
        std::u32string text=sample ? U"LunaVita \u5b57\u5e55\u9884\u89c8" : r.text;
        if (canvas.active!=v.font && canvas.requested!=v.font) {
            canvas.requested=v.font;
            try { canvas.select(v.font); painted.clear(); }
            catch (...) { LOG_WARN("Universal font unavailable"); }
        }
        if (!paragraphs.empty() && !opt.menu) {
            sheet.paint(canvas.info,paragraphs,v,canvas.fx);
            ::overlay::image_view view;
            view.set_size(960,544);
            view.set_pos(0,0);
            view.set_raw_image(&sheet);
            result.add(view.get_compiled());
            return result;
        }
        if (painted!=text) { canvas.paint(text); painted=text; }
        int width=(canvas.w*v.size+30)/60, height=(canvas.h*v.size+30)/60;
        if (!sample && std::getenv("LUNAVITA_HOOK_OVERLAY")) {
            // Keep the full canvas inside the adjustable box, preserving aspect ratio.
            const double fit=std::min({1.,double(r.w)/width,double(r.h)/height});
            width=std::max(1,int(width*fit));
            height=std::max(1,int(height*fit));
        }
        int x=sample ? (960-width)/2 : r.x+(opt.dialogue ? v.x : v.nx);
        // Leave the font sample below both rows of F8 controls.
        int y=sample ? 313 : r.y+(opt.dialogue ? v.y : v.ny);
        ::overlay::image_view view;
        view.set_size(width,height);
        view.set_pos(std::clamp(x,0,960-width),std::clamp(y,0,544-height));
        view.set_raw_image(&canvas);
        result.add(view.get_compiled());
        return result;
    }
};

struct Universal {
    struct State {
        glyphs::Sheet sheet;
        uint32_t addr=0,w=0,h=0,stride=0,step=1,format=0,block=0;
        std::array<float,64> uniform{};
    };
    std::map<const void *,State> states;
    std::filesystem::path folder;
    std::vector<Candidate> draws;
    std::vector<uint64_t> previous;
    using Clock=std::chrono::steady_clock;
    Clock::time_point deadline{},poll{},change{};
    const bool hook=!hook_mailbox().title.empty();
    const bool generic=hook && std::getenv("LUNAVITA_HOOK_OVERLAY");
    const bool hide=generic && std::getenv("LUNAVITA_HIDE_GLYPHS");
    const bool automatic=hide && std::getenv("LUNAVITA_AUTO_LAYOUT");
    const bool pages=hide && !automatic && std::getenv("LUNAVITA_PAIRED_PAGES");
    glyphs::Automatic detector;
    glyphs::Page page;
    glyphs::Tracker atlas;
    const bool observe_only=hook && (std::getenv("LUNAVITA_OBSERVE") ||
        (!generic && (hook_mailbox().title!="PCSG00696" || hook_mailbox().trial.valid)));
    bool body() const {
        return !observe_only && event.length && (event.channel==Channel::text1 ||
            (generic && event.channel!=Channel::choice && event.channel!=Channel::text2));
    }
    const bool screen=!hook && std::getenv("LUNAVITA_SCREEN")!=nullptr;
    HookEvent event;
    HookMailbox::History history{};
    bool panel_visible=false,retired=false;
    unsigned blank_frames=0;
    Clock::time_point next_sample{},last_sample{};
    Cover area;
    std::vector<uint8_t> pixels;
    Response active;
    unsigned sequence=0, order=0, last_serial=0;
    bool changed=false,sent=false,failed=false,overflow=false;
    Universal() {
#ifdef _WIN32
        auto dir=_wgetenv(L"LUNAVITA_UNIVERSAL");
#else
        auto dir=std::getenv("LUNAVITA_UNIVERSAL");
#endif
        if (dir && *dir) folder=dir;
    }
    void publish() {
        std::ofstream out(folder/"frame.part",std::ios::binary|std::ios::trunc);
        auto write=[&](const void *p,size_t size){out.write(static_cast<const char *>(p),size);};
        uint32_t header[]={sequence,hook ? 0xfffffffeu : screen ? 0xffffffffu : uint32_t(draws.size())};
        write(header,sizeof(header));
        if (hook || screen) {
            uint32_t rect[]={unsigned(area.x),unsigned(area.y),unsigned(area.w),unsigned(area.h)};
            write(rect,sizeof(rect));
            if (hook) {
                uint32_t fields[]={uint32_t(event.channel),event.length};
                write(fields,sizeof(fields));
                write(event.bytes.data(),event.length);
                if (automatic || (pages && event.channel==Channel::tsuki)) {
                    if (automatic) write("AUTO",4);
                    for (unsigned i=1;i<history.size() && i<event.paragraph;++i) {
                        const auto &prior=history[(event.paragraph-i)%history.size()];
                        if (prior.paragraph!=event.paragraph-i || prior.channel!=event.channel || !prior.length) break;
                        write(&prior.length,sizeof(prior.length));
                        write(prior.bytes.data(),prior.length);
                    }
                }
            } else write(pixels.data(),pixels.size());
        }
        for (const auto &c:draws) {
            uint32_t desc[]={c.w,c.h,c.format,c.indices,c.order,c.vp,c.fp,c.block};
            write(desc,sizeof(desc));
            write(c.uniform.data(),sizeof(c.uniform));
            write(c.vertices.data(),sizeof(c.vertices));
            write(c.mask.data(),c.mask.size());
        }
        out.close();
        if (!out) return;
        std::error_code ec;
        std::filesystem::rename(folder/"frame.part",folder/"frame.bin",ec);
        sent=!ec;
    }
    Response read() {
        Response r;
        std::ifstream in(folder/"reply.txt");
        unsigned count;
        if (!(in>>r.id>>r.serial>>r.mode>>r.x>>r.y>>r.w>>r.h>>count) ||
            r.id!=sequence || r.mode<1 || r.mode>2 || r.x<0 || r.y<0 ||
            r.w<=0 || r.h<=0 || r.w>960 || r.h>544 || r.x>960-r.w || r.y>544-r.h ||
            count>previous.size()) return {};
        if (hook || screen) {
            if (hook && (!body() || (r.mode!=2 && !pages && !automatic))) return {};
            if (count || r.x!=area.x || r.y!=area.y || r.w!=area.w || r.h!=area.h) return {};
        } else if (count<2) return {};
        for (unsigned i=0,k;i<count;i++) {
            if (!(in>>k) || k>=previous.size() || !r.selected.insert(k).second) return {};
        }
        auto keys=[&](auto &pattern) {
            unsigned n;
            if (!(in>>n) || n>256) return false;
            for (unsigned i=0,k;i<n;++i) {
                if (!(in>>k) || k>i) return false;
                pattern.push_back(k);
            }
            return true;
        };
        auto paragraph=[&](auto &text,auto &pattern) {
            unsigned len;
            if (!(in>>len) || len>96) return false;
            for (unsigned i=0,c;i<len;i++) {
                if (!(in>>c) || c<32 || c>0x10ffff || (c>=0xd800 && c<=0xdfff)) return false;
                text.push_back(char32_t(c));
            }
            return !hide || keys(pattern);
        };
        if (!paragraph(r.text,r.pattern) || (r.mode==2)==r.text.empty()) return {};
        if (automatic) {
            r.source.text=r.text;
            r.source.normal=r.pattern;
            unsigned size;
            if (!keys(r.source.indented) || !(in>>size) || size>=history.size()) return {};
            r.earlier.resize(size);
            for (auto &prior:r.earlier)
                if (!paragraph(prior.text,prior.normal) || !keys(prior.indented)) return {};
        } else if (pages) {
            unsigned size;
            if (!(in>>size) || size>=history.size()) return {};
            r.history.resize(size);
            for (auto &prior:r.history)
                if (!paragraph(prior.text,prior.pattern)) return {};
        }
        return r;
    }
    // Check the reply once, before suppressing any draw on this frame.
    // Use the published frame's bounds, since this frame is still being built.
    void latch() {
        auto now=Clock::now();
        if (now>=poll) {
            auto r=read();
            if (r.id && r.serial>last_serial) {
                if (hook && !last_serial)
                    LOG_INFO("Universal: hook group {} reply {} ms",sequence,
                        std::chrono::duration_cast<std::chrono::milliseconds>(now-change).count());
                last_serial=r.serial;
                deadline=now+std::chrono::milliseconds(1800);
                active=std::move(r);
            }
            const bool urgent=!active.id && now-change<std::chrono::milliseconds(500);
            poll=now+std::chrono::milliseconds(urgent ? 3 : 35);
        }
        if (active.id && now>=deadline) active={};
    }
    void update_hook() {
        const auto box=automatic?Cover{0,0,0,0,960,544}:caption_options().cover.read().box;
        bool fresh=hook_mailbox().receive(event,(pages || automatic)?&history:nullptr);
        if (!event.id) return;
        if (fresh || box.x!=area.x || box.y!=area.y || box.w!=area.w || box.h!=area.h || (generic && box.rgb!=area.rgb)) {
            ++sequence;
            area=box;
            change=event.started;
            active={};
            panel_visible=retired=false;
            atlas.ready=false;
            blank_frames=0;
            next_sample={};
            sent=false;
            last_serial=0;
            poll={};
        }
        if (!sent) publish();
        if (sent && body()) latch();
    }
};

inline Universal &universal() {
    static Universal u;
    return u;
}
// This path samples the emulator's own frame before overlay composition.
// Never capture the desktop or feed translated text back into recognition.
inline bool ocr_due() {
    auto &u=universal();
    if (u.automatic || (!u.screen && !u.hook) || u.failed || u.folder.empty() || caption_options().menu) return false;
    if (u.hook && (u.active.mode!=2 || u.retired || u.atlas.ready || (u.pages && u.page.has_text()))) return false;
    auto now=Universal::Clock::now();
    if (now<u.next_sample) return false;
    u.next_sample=now+std::chrono::milliseconds(!u.hook ? 120 :
        !u.panel_visible && now-u.change<std::chrono::milliseconds(500) ? 16 : 50);
    return true;
}
inline void submit_ocr(std::vector<uint32_t> frame,unsigned width,unsigned height) {
    if (!width || !height || width>4096 || height>4096 || frame.size()!=size_t(width)*height) return;
    auto &u=universal();
    if (u.hook) {
        if (u.generic) {
            const auto &a=u.area;
            const bool visible=dialogue_visible(frame.data(),width,height,a.x,a.y,a.w,a.h,a.rgb);
            if (visible) u.blank_frames=0;
            else if (u.panel_visible || u.blank_frames) u.retired=++u.blank_frames>=2;
            u.panel_visible=visible && !u.retired;
        } else u.panel_visible=angelique_visible(frame.data(),width,height);
        u.last_sample=Universal::Clock::now();
        return;
    }
    auto c=caption_options().cover.read().box;
    std::vector<uint8_t> crop(c.w*c.h);
    for (int y=0;y<c.h;++y) {
        const unsigned row=(c.y+y)*height/544*width;
        for (int x=0;x<c.w;++x) {
            uint32_t p=frame[row+(c.x+x)*width/960];
            crop[y*c.w+x]=uint8_t(((p&255)+2*((p>>8)&255)+((p>>16)&255))/4);
        }
    }
    u.last_sample=Universal::Clock::now();
    if (u.area.x==c.x && u.area.y==c.y && u.area.w==c.w && u.area.h==c.h && crop.size()==u.pixels.size()) {
        // Ignore low contrast background motion, compare with the last submitted image.
        unsigned changed=0;
        for (size_t i=0;i<crop.size();++i)
            changed+=std::abs(int(crop[i])-int(u.pixels[i]))>48;
        if (changed<24) return;
    }
    u.area=c;
    u.pixels.swap(crop);
    u.change=u.last_sample;
    ++u.sequence;
    u.active={};
    u.sent=false;
    u.last_serial=0;
}
inline void observe_uniform(const void *ctx,const MemState &mem,Ptr<uint8_t> data,uint32_t size,int block) {
    auto &u=universal();
    if ((u.hook && !u.hide) || u.screen || u.folder.empty() || u.failed || size<8 || !data) return;
    auto &s=u.states[ctx];
    const unsigned n=std::min(size,256u);
    s.uniform.fill(0);
    if (!copy_from_guest(mem,s.uniform.data(),data.address(),n)) return;
    s.block=uint32_t(block);
}
inline void caption_texture(const void *ctx,unsigned index,const SceGxmTexture &t) {
    auto &u=universal();
    if ((u.hook && !u.hide) || u.screen || index || u.folder.empty() || u.failed) return;
    auto &s=u.states[ctx];
    s.addr=0;
    unsigned w=gxm::get_width(t),h=gxm::get_height(t);
    if (u.hide) {
        const auto fmt=gxm::get_format(t);
        const auto base=gxm::get_base_format(fmt);
        const bool mono=base==SCE_GXM_TEXTURE_BASE_FORMAT_U8;
        const bool palette=base==SCE_GXM_TEXTURE_BASE_FORMAT_P4 || base==SCE_GXM_TEXTURE_BASE_FORMAT_P8;
        if (u.automatic && !u.detector.groups.empty() && w==960 && h==544 &&
            base==SCE_GXM_TEXTURE_BASE_FORMAT_U8U8U8U8) u.detector.covered=true;
        // Config composites a full-screen window over the story and draws
        // its cursor afterwards. Retain the paragraphs underneath it.
        if (u.pages && !u.page.now.empty()) {
            if (w==128 && h==128 && base==SCE_GXM_TEXTURE_BASE_FORMAT_P8) u.page.menu_sprite=true;
            if (w==960 && h==544 && base==SCE_GXM_TEXTURE_BASE_FORMAT_U8U8U8U8)
                u.page.covered=true;
        }
        s.sheet={mono || palette ? unsigned(t.data_addr<<2) : 0u,w,h,unsigned(fmt),mono};
        return;
    }
    if (w<8 || w>80 || h<8 || h>80 || w>h*3 || h>w*3) return;
    auto type=t.texture_type();
    if (type!=SCE_GXM_TEXTURE_LINEAR && type!=SCE_GXM_TEXTURE_LINEAR_STRIDED) return;
    auto fmt=gxm::get_format(t);
    auto base=gxm::get_base_format(fmt);
    if (base!=SCE_GXM_TEXTURE_BASE_FORMAT_P8 && base!=SCE_GXM_TEXTURE_BASE_FORMAT_U8 &&
        base!=SCE_GXM_TEXTURE_BASE_FORMAT_U8U8U8U8) return;
    s.step=base==SCE_GXM_TEXTURE_BASE_FORMAT_U8U8U8U8 ? 4 : 1;
    s.stride=type==SCE_GXM_TEXTURE_LINEAR_STRIDED ? gxm::get_stride_in_bytes(t) : ((w+7)&~7u)*s.step;
    if (s.stride<w*s.step || s.stride>32768) return;
    s.w=w; s.h=h; s.format=uint32_t(fmt); s.addr=t.data_addr<<2;
}

// Hook overlay: identify a run of glyph quads, then inhibit color writes
// through the backend's existing pipeline. Depth, stencil and stream cleanup
// remain the renderer's responsibility, even for multi-glyph batches.
inline bool hide_glyphs(const renderer::Context *ctx,const MemState &mem,Ptr<const void> &indices,
                        unsigned &count,SceGxmIndexFormat format,int base) {
    auto &u=universal();
    if (!u.hide || u.failed || !u.body() || (!u.pages && u.retired) || u.folder.empty() ||
        !caption_options().enabled || caption_options().menu || base || !indices ||
        !count || count%6 || count>6*4096 || format!=SCE_GXM_INDEX_FORMAT_U16) return false;
    const auto &r=ctx->record;
    const auto &st=r.vertex_streams[0];
    if (r.color_surface.width!=960 || r.color_surface.height!=544 || !st.data ||
        !r.vertex_program || !r.fragment_program || r.vertex_program.get(mem)->streams.empty()) return false;
    const auto &s=u.states[ctx];
    const auto &sheet=s.sheet;
    const unsigned stride=r.vertex_program.get(mem)->streams[0].stride;
    const auto kind=glyphs::layout(stride,sheet,s.uniform.data(),u.automatic);
    if (kind==glyphs::Layout::unknown || renderer::may_store_to_memory(r,mem)) return false;
    const unsigned n=count/6,bytes=n*stride*4;
    if ((st.size && st.size<bytes) || !contiguous_guest(mem,st.data.address(),bytes) ||
        !contiguous_guest(mem,indices.address(),count*2) || (indices.address()&1) ||
        !glyphs::indices_ok(indices.cast<const uint16_t>().get(mem),n)) return false;
    glyphs::Lane lane{kind,0,0,unsigned(sheet.mono),sheet.w,sheet.h};
    std::memcpy(&lane.vp,&r.vertex_program_hash,4);
    std::memcpy(&lane.fp,&r.fragment_program_hash,4);
    const auto &a=u.area;
    const glyphs::Region box{a.x,a.y,a.w,a.h};
    const auto *src=st.data.get(mem);
    if (u.automatic) {
        if (n>256) return false;
        std::array<glyphs::Glyph,256> items;
        bool pairs=kind==glyphs::Layout::clip && n%2==0;
        for (unsigned i=0;pairs && i<n/2;++i) {
            float v[48];
            std::memcpy(v,src+i*sizeof(v),sizeof(v));
            glyphs::Pair p;
            pairs=glyphs::paired(p,sheet,v,true);
            if (pairs) {
                auto &g=items[i]=p.tile;
                g.w=p.width;g.h=p.height;g.y+=p.height/2;
            }
        }
        if (pairs) lane.layout=glyphs::Layout::paired;
        else for (unsigned i=0;i<n;++i) {
            float v[32];
            std::memcpy(v,src+i*stride*4,stride*4);
            if (!glyphs::quad(items[i],kind,{0,0,960,544},sheet,s.uniform.data(),v,stride/4)) return false;
        }
        const bool live=u.active.id && u.active.id==u.sequence && Universal::Clock::now()<u.deadline &&
            hook_mailbox().current(u.event.id);
        const unsigned step=pairs?2:1;
        const bool transition=u.active.id ? Universal::Clock::now()<u.deadline :
            Universal::Clock::now()-u.change<std::chrono::milliseconds(180);
        auto slice=u.detector.draw(lane,items.data(),n/step,live,transition);
        if (!slice.count) return true;
        indices=Ptr<const void>(indices.address()+12*step*slice.start);
        count=6*step*slice.count;
        return false;
    }
    if (u.pages) {
        if (stride!=24 || n%2 || n>256 || !sheet.addr || sheet.mono ||
            gxm::get_base_format(SceGxmTextureFormat(sheet.format))!=SCE_GXM_TEXTURE_BASE_FORMAT_P4)
            return false;
        std::array<glyphs::Pair,128> pairs;
        for (unsigned i=0;i<n/2;++i) {
            float vertices[48];
            std::memcpy(vertices,src+i*sizeof(vertices),sizeof(vertices));
            if (!glyphs::paired(pairs[i],sheet,vertices)) return false;
        }
        const bool current=u.active.id && u.active.id==u.sequence && Universal::Clock::now()<u.deadline &&
            hook_mailbox().current(u.event.id);
        auto slice=u.page.draw(pairs.data(),n/2,current);
        if (!slice.count) return true;
        // The backend reads the remaining original indices, still relative to
        // the same vertex stream. No guest index or vertex buffer is edited.
        indices=Ptr<const void>(indices.address()+24*slice.start);
        count=slice.count*12;
        return false;
    }
    auto &frame=u.atlas.frame;
    glyphs::Glyph first{};
    unsigned tiles=0;
    for (unsigned i=0;i<n;++i) {
        float vertices[32];
        std::memcpy(vertices,src+i*stride*4,stride*4);
        glyphs::Glyph g;
        if (!glyphs::quad(g,kind,box,sheet,s.uniform.data(),vertices,stride/4)) {
            if (i) frame.mixed=true;
            return false;
        }
        if (!g.addr) continue;
        if (!tiles++) first=g;
        frame.add(lane,g);
    }
    if (!tiles || frame.mixed || !u.atlas.accept(lane,first) || u.active.mode!=2 ||
        u.active.id!=u.sequence || Universal::Clock::now()>=u.deadline) return false;
    if (!frame.hidden && !hook_mailbox().current(u.event.id)) return false;
    frame.hidden+=tiles;
    return true;
}

inline bool caption_draw(const renderer::Context *ctx,const MemState &mem,Ptr<const void>,
                         unsigned count,SceGxmIndexFormat,int) {
    auto &u=universal();
    if (u.hook && hook_mailbox().selection) {
        auto &box=hook_mailbox();
        if (const uint32_t watched=box.watched.load()) {
            // Two titles update a persistent string list after the initial call.
            // Sample it from the render thread only, without retaining a host pointer.
            static thread_local Universal::Clock::time_point next{};
            const auto now=Universal::Clock::now();
            if (now>=next) {
                next=now+std::chrono::milliseconds(60);
                HookEvent text;
                text.channel=Channel(box.selection);
                text.started=now;
                text.length=catalog::read(*catalog::site(box.selection),text,watched,
                    [&](void *dst,uint32_t p,unsigned n){return copy_from_guest(mem,dst,p,n);});
                box.post(text,0);
            }
        }
    }
    if (u.hook || u.screen || u.folder.empty() || u.failed) return false;
    ++u.order;
    const auto &s=u.states[ctx];
    if (!s.addr || (count!=4 && count!=6) || !contiguous_guest(mem,s.addr,(s.h-1)*s.stride+s.w*s.step))
        return false;
    if (u.draws.size()>=256) {u.overflow=true;return false;}
    auto k=unsigned(u.draws.size());
    auto &c=u.draws.emplace_back();
    c.w=s.w; c.h=s.h; c.indices=count; c.format=s.format; c.order=u.order;
    const auto &rec=ctx->record;
    std::memcpy(&c.vp,&rec.vertex_program_hash,4);
    std::memcpy(&c.fp,&rec.fragment_program_hash,4);
    c.uniform=s.uniform; c.block=s.block;
    const auto &st=rec.vertex_streams[0];
    auto n=std::min(sizeof(c.vertices),st.size);
    if (!n && rec.vertex_program && !rec.vertex_program.get(mem)->streams.empty())
        n=std::min(sizeof(c.vertices),size_t(rec.vertex_program.get(mem)->streams[0].stride)*4);
    if (n && st.data)
        copy_from_guest(mem,c.vertices.data(),st.data.address(),uint32_t(n));
    const auto *p=Ptr<const uint8_t>(s.addr).get(mem);
    c.mask.resize(s.w*s.h);
    uint64_t key=uint64_t(c.vp)<<32 | c.fp;
    key=(key ^ (s.w<<8 | s.h) ^ s.format)*1099511628211ULL;
    // Track location and scale, but ignore animated opacity / depth.
    for (size_t i : {0,1,9,10})
        key=(key^std::bit_cast<uint32_t>(c.vertices[i]))*1099511628211ULL;
    for (size_t i=0;i+3<c.uniform.size();++i)
        if (c.uniform[i+2]==s.w && c.uniform[i+3]==s.h) {
            key=(key^std::bit_cast<uint32_t>(c.uniform[i]))*1099511628211ULL;
            key=(key^std::bit_cast<uint32_t>(c.uniform[i+1]))*1099511628211ULL;
        }
    for (unsigned y=0;y<s.h;++y)
        for (unsigned x=0;x<s.w;++x) {
            auto b=p[y*s.stride+(x+1)*s.step-1];
            c.mask[y*s.w+x]=b;
            key=(key^b)*1099511628211ULL;
        }
    c.key=key;
    // Several identical guest frames can land in one host presentation.
    // Map repeated draws to the same slots, including their screen positions.
    const auto slot=u.previous.empty() ? 0 : k%u.previous.size();
    if (u.previous.empty() || key!=u.previous[slot]) u.changed=true;
    if (!k && !u.changed && u.sent) u.latch();
    // A reply can suppress only the same ordered draw on a subsequent frame.
    return !u.changed && u.active.mode==2 && u.active.selected.contains(unsigned(slot));
}

inline void caption_frame(overlay::display_manager *manager) {
    auto &u=universal();
    if (u.folder.empty() || u.failed || !caption_options().enabled) return;
    auto layer=manager->get<UniversalLayer>();
    if (!layer) {
        try {
            layer=manager->create<UniversalLayer>();
            layer->canvas.open_fonts(u.folder/"fonts.txt",caption_options().count,caption_options().read().font);
            LOG_INFO("Universal: source {}",u.hook ? "LunaHook" : u.screen ? "screen" : "GXM");
        } catch (...) {
            LOG_ERROR("Universal: font setup failed, leaving draws intact");
            u.failed=true; return;
        }
    }
    if (layer->canvas.reload()) {
        layer->painted.clear();
        layer->needs_redraw=true;
    }
    if (caption_options().menu) {
        if (u.automatic) {u.detector.clear_frame();u.detector.targets.clear();}
        if (u.pages) u.page.now.clear();
        layer->visible=true;
        layer->needs_redraw=true;
    } else if (u.hook) {
        const auto drawn=u.sequence;
        const auto hidden=u.atlas.frame.hidden;
        const auto letters=u.atlas.frame.letters.size();
        u.update_hook();
        const auto now=Universal::Clock::now();
        if (u.automatic) {
            auto &d=u.detector;
            const bool current=u.body() && u.active.id==u.sequence && now<u.deadline;
            d.finish(current?u.sequence:0,u.active.source,u.active.earlier,drawn!=u.sequence);
            if (layer->paragraphs!=d.visible || layer->complete!=d.complete) {
                bool was=layer->visible;
                layer->complete=d.complete;
                layer->paragraphs=d.visible;
                layer->needs_redraw=true;
                layer->visible=!d.visible.empty();
                const auto elapsed=std::chrono::duration_cast<std::chrono::milliseconds>(now-u.change).count();
                unsigned id=layer->visible?d.visible.back().id:0;
                LOG_INFO("Universal: page group {} visible {} blocks {} elapsed {} ms",u.sequence,id,d.visible.size(),elapsed);
                if (was || layer->visible)
                    LOG_INFO("Universal: auto group {} visible {} elapsed {} ms",u.sequence,layer->visible.load(),elapsed);
                if (layer->visible) {
                    const auto &p=d.visible.back();
                    caption_options().dialogue=p.bottom;
                    LOG_INFO("Universal: auto group {} rect {} {} {} {} blocks {}",u.sequence,p.x,p.y,p.w,p.h,d.visible.size());
                }
                if (d.complete && id==u.sequence)
                    LOG_INFO("Universal: glyph group {} hidden {} letters {} complete true",id,d.hidden,d.letters);
            }
            layer->visible=!d.visible.empty();
            return;
        }
        const bool valid=u.hide && drawn==u.sequence && u.active.mode==2 && (u.pages || !u.retired);
        if (u.pages) {
            auto &page=u.page;
            const auto &a=u.area;
            const bool current=drawn==u.sequence && u.active.id==drawn && now<u.deadline;
            page.finish(current?u.sequence:0,u.active.pattern,u.active.text,
                {a.x,a.y,a.w,a.h},drawn!=u.sequence,u.active.history);
            if (page.covered && page.menu_sprite) page.visible.clear();
            if (page.has_text() || !page.visible.empty() || page.menu_sprite) {u.panel_visible=false; u.blank_frames=0;}
            page.menu_sprite=page.covered=false;
            const bool changed=layer->paragraphs!=page.visible;
            if (changed || layer->complete!=page.complete) {
                layer->complete=page.complete;
                layer->paragraphs=page.visible;
                layer->needs_redraw=true;
                const auto id=page.visible.empty()?0u:page.visible.back().id;
                LOG_INFO("Universal: page group {} visible {} blocks {} elapsed {} ms",u.sequence,id,page.visible.size(),
                    std::chrono::duration_cast<std::chrono::milliseconds>(now-u.change).count());
                if (id==u.sequence && id && page.complete)
                    LOG_INFO("Universal: glyph group {} hidden {} letters {} complete true",id,
                        page.hidden,u.active.pattern.size());
            }
            caption_options().dialogue=page.visible.empty() || page.visible.front().bottom;
        }
        const bool complete=valid && letters==u.active.pattern.size();
        const bool all_hidden=hidden && hidden==u.atlas.frame.quads;
        if (valid) u.atlas.finish(u.active.pattern);
        const bool transparent=valid && all_hidden && u.atlas.ready;
        if (valid) {
            if (transparent) {
                u.panel_visible=false; // Suppressed strokes cannot be measured on the framebuffer.
                u.blank_frames=0;
            }
        } else if (u.hide) {
            u.atlas.ready=false;
            u.atlas.frame.clear();
        }
        const bool show=u.active.mode==2 && ((valid && hidden) || (u.panel_visible &&
            now-u.last_sample<std::chrono::milliseconds(250) &&
            (!u.hide || (!u.atlas.ready && now-u.change>std::chrono::milliseconds(240)))));
        if (transparent && (!layer->reply.transparent || (complete && !layer->reply.complete)))
            LOG_INFO("Universal: glyph group {} hidden {} letters {} complete {}",u.sequence,hidden,letters,complete);
        layer->reply.complete=complete;
        if (layer->reply.id!=(show ? u.active.id : 0u) || layer->reply.transparent!=transparent) {
            layer->reply=show ? u.active : Response{};
            layer->reply.transparent=transparent;
            layer->reply.complete=complete;
            if (show) caption_options().dialogue=true;
            layer->needs_redraw=true;
            LOG_INFO("Universal: hook group {} visible {} elapsed {} ms",u.sequence,show,
                std::chrono::duration_cast<std::chrono::milliseconds>(now-u.change).count());
        }
        layer->visible=!layer->paragraphs.empty() || show || (!u.generic && !u.observe_only && caption_options().cover.read().box.mode==2);
    } else if (u.order || u.screen) {
        auto now=Universal::Clock::now();
        if (!u.screen && !u.overflow && !u.draws.empty() &&
            (u.changed || u.previous.size()!=u.draws.size())) {
            u.draws.resize(unique_draw_count(u.draws));
        }
        if (u.changed || u.overflow || u.previous.size()!=u.draws.size()) {
            ++u.sequence;
            u.change=now;
            u.sent=false;
            u.last_serial=0;
            u.active={};
            u.previous.clear();
            for (const auto &c:u.draws) u.previous.push_back(c.key);
        }
        const auto wait=std::chrono::milliseconds(caption_options().wait_ms.load());
        // Zero delay publishes the first complete candidate list immediately.
        if (u.sequence && !u.sent && !u.overflow && now-u.change>=wait) {
            u.publish();
            u.poll=now;
        }
        if (u.screen && u.sent) {
            if (now-u.last_sample>std::chrono::milliseconds(600)) u.active={};
            else u.latch();
        }
        // The overlay follows the decision used for this frame's draws.
        if (layer->reply.id!=u.active.id || layer->reply.mode!=u.active.mode ||
            layer->reply.text!=u.active.text || layer->reply.selected!=u.active.selected) {
            layer->reply=u.active;
            if (u.active.mode==2) caption_options().dialogue=u.active.y>=544/2;
            layer->needs_redraw=true;
            LOG_INFO("Universal: frame group {} mode {} draws {}",u.sequence,u.active.mode,u.active.selected.size());
            if (u.active.mode==2)
                LOG_INFO("Universal: wait {} ms, group {} to caption {} ms",wait.count(),u.sequence,
                    std::chrono::duration_cast<std::chrono::milliseconds>(now-u.change).count());
        }
        layer->visible=u.active.mode!=0 || caption_options().cover.read().box.mode==2;
    } else layer->visible=layer->reply.mode!=0 || caption_options().cover.read().box.mode==2;
    u.order=0; u.changed=false; u.overflow=false;
    u.draws.clear();
}
} // namespace lunavita
