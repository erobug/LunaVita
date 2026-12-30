// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <array>
#include <chrono>
#include <cstring>
#include <bit>
#include "lunavita_draws.h"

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
};

struct UniversalLayer final : ::overlay::overlay {
    QrCanvas canvas;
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
        if (c.mode==2 || (c.mode && opt.menu) || (r.mode==2 && c.covers(r.x,r.y,r.w,r.h))) {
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
        if (sample && !opt.menu) return result;
        std::u32string text=sample ? U"LunaVita \u5b57\u5e55\u9884\u89c8" : r.text;
        if (canvas.active!=v.font && canvas.requested!=v.font) {
            canvas.requested=v.font;
            try { canvas.select(v.font); painted.clear(); }
            catch (...) { LOG_WARN("Universal font unavailable"); }
        }
        if (painted!=text) { canvas.paint(text); painted=text; }
        int width=(canvas.w*v.size+30)/60, height=(canvas.h*v.size+30)/60;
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
        uint32_t addr=0,w=0,h=0,stride=0,step=1,format=0,block=0;
        std::array<float,64> uniform{};
    };
    std::map<const void *,State> states;
    std::filesystem::path folder;
    std::vector<Candidate> draws;
    std::vector<uint64_t> previous;
    using Clock=std::chrono::steady_clock;
    Clock::time_point deadline{},poll{},change{};
    bool screen=std::getenv("LUNAVITA_SCREEN")!=nullptr;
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
        uint32_t header[]={sequence,screen ? 0xffffffffu : uint32_t(draws.size())};
        write(header,sizeof(header));
        if (screen) {
            uint32_t rect[]={unsigned(area.x),unsigned(area.y),unsigned(area.w),unsigned(area.h)};
            write(rect,sizeof(rect));
            write(pixels.data(),pixels.size());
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
        if (screen) {
            if (count || r.x!=area.x || r.y!=area.y || r.w!=area.w || r.h!=area.h) return {};
        } else if (count<2) return {};
        for (unsigned i=0,k;i<count;i++) {
            if (!(in>>k) || k>=previous.size() || !r.selected.insert(k).second) return {};
        }
        unsigned len;
        if (!(in>>len) || len>96 || (r.mode==2 && len==0)) return {};
        for (unsigned i=0,c;i<len;i++) {
            if (!(in>>c) || c<32 || c>0x10ffff || (c>=0xd800 && c<=0xdfff)) return {};
            r.text.push_back(char32_t(c));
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
                last_serial=r.serial;
                deadline=now+std::chrono::milliseconds(1800);
                active=std::move(r);
            }
            const bool urgent=!active.id && now-change<std::chrono::milliseconds(500);
            poll=now+std::chrono::milliseconds(urgent ? 3 : 35);
        }
        if (active.id && now>=deadline) active={};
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
    if (!u.screen || u.failed || u.folder.empty() || caption_options().menu) return false;
    auto now=Universal::Clock::now();
    if (now<u.next_sample) return false;
    u.next_sample=now+std::chrono::milliseconds(120);
    return true;
}
inline void submit_ocr(std::vector<uint32_t> frame,unsigned width,unsigned height) {
    if (!width || !height || width>4096 || height>4096 || frame.size()!=size_t(width)*height) return;
    auto &u=universal();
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
    if (u.screen || u.folder.empty() || u.failed || size<8 || !data) return;
    auto &s=u.states[ctx];
    const unsigned n=std::min(size,256u);
    if (!is_valid_addr_len(mem,data.address(),n)) return;
    s.block=uint32_t(block);
    s.uniform.fill(0);
    std::memcpy(s.uniform.data(),data.get(mem),n);
}
inline void caption_texture(const void *ctx,unsigned index,const SceGxmTexture &t) {
    auto &u=universal();
    if (u.screen || index || u.folder.empty() || u.failed) return;
    auto &s=u.states[ctx];
    s.addr=0;
    unsigned w=gxm::get_width(t),h=gxm::get_height(t);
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

inline bool caption_draw(const renderer::Context *ctx,const MemState &mem,Ptr<const void>,
                         unsigned count,SceGxmIndexFormat,int) {
    auto &u=universal();
    if (u.screen || u.folder.empty() || u.failed) return false;
    ++u.order;
    const auto &s=u.states[ctx];
    if (!s.addr || (count!=4 && count!=6) || !is_valid_addr_len(mem,s.addr,(s.h-1)*s.stride+s.w*s.step))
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
    if (n && st.data && is_valid_addr_len(mem,st.data.address(),uint32_t(n)))
        std::memcpy(c.vertices.data(),st.data.get(mem),n);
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
            LOG_INFO("Universal: observing unmodified GXM draws");
        } catch (...) {
            LOG_ERROR("Universal: font setup failed, leaving draws intact");
            u.failed=true; return;
        }
    }
    if (caption_options().menu) {
        layer->visible=true;
        layer->needs_redraw=true;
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
