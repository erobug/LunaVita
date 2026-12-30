// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "lunavita_effects.h"
#include <cstring>

namespace lunavita {
// QR expands GOF into individual top-left aligned 4-bit coverage maps.
// Preserve every game draw. Only shade the uncovered parts of the overlay.
struct NativeInk final : ::overlay::image_info_base {
    std::vector<uint8_t> pixels;
    const uint8_t *get_data() const override {return pixels.data();}
    NativeInk() {w=960;h=544;channels=bpp=4;}
};
struct NativeLayer final : ::overlay::overlay {
    NativeInk ink;
    ::overlay::compiled_resource get_compiled() override {
        ::overlay::compiled_resource out;
        ::overlay::image_view image;
        image.set_pos(0,0);image.set_size(960,544);image.set_raw_image(&ink);
        out.add(image.get_compiled());
        return out;
    }
};
struct NativeStyle {
    struct Binding {uint32_t addr=0,w=0,h=0,stride=0;float rect[24]{};bool valid=false;};
    std::map<const void *,Binding> bindings;
    std::filesystem::path folder;
    StyleWatch fx;
    bool drawn=false,has_text=false;
    std::vector<uint8_t> mask,last;
    NativeStyle() {
#ifdef _WIN32
        const auto path=_wgetenv(L"LUNAVITA_MENU");
#else
        const auto path=std::getenv("LUNAVITA_MENU");
#endif
        if(path && *path && std::getenv("VITA3K_QR_SESSION") && !std::getenv("LUNAVITA_SUBTITLES"))
            folder=path;
    }
    bool active() const {return fx.custom && fx.style.enabled();}
    void draw(const renderer::Context *ctx,const MemState &mem,unsigned count) {
        drawn=true;
        const auto &r=ctx->record;
        if(count!=6 || r.color_surface.width!=960 || r.color_surface.height!=544 || r.is_maskupdate) return;
        auto &s=bindings[ctx];
        const auto *p=s.rect;
        if(!s.addr || !s.valid || p[0]!=1 || p[5]!=1 || p[10]!=1 || p[15]!=1 ||
            p[18]!=s.w || p[19]!=s.h || p[20]!=0 || p[21]!=0 || p[22]!=1 || p[23]!=1 ||
            !(p[16]>=0 && p[17]>=0 && p[16]+s.w<=960 && p[17]+s.h<=544)) return;
        const unsigned stride=s.stride;
        if(!contiguous_guest(mem,s.addr,stride*(s.h-1)+s.w)) return;
        auto src=Ptr<const uint8_t>(s.addr).get(mem);
        unsigned high=0;
        for(unsigned j=0;j<s.h;++j) for(unsigned i=0;i<s.w;++i){
            auto v=src[j*stride+i];
            if(v>15) return;
            high+=v>8;
        }
        if(!high || high>s.w*s.h*3/4) return;
        if(!has_text) {mask.assign(960*544,0);has_text=true;}
        auto dst=mask.data()+int(p[17])*960+int(p[16]);
        for(unsigned j=0;j<s.h;++j) for(unsigned i=0;i<s.w;++i) {
            auto &v=dst[j*960+i];
            v=std::max(v,uint8_t(src[j*stride+i]*17));
        }
    }
    void frame(overlay::display_manager *manager) {
        if(folder.empty()) return;
        bool changed=fx.poll(folder);
        if(!active() && !changed) return;
        auto layer=manager->get<NativeLayer>();
        if(!active() || (drawn && !has_text)) {
            if(layer) layer->visible=false;
            last.clear();
        } else if(has_text && (changed || mask!=last)) {
            if(!layer) layer=manager->create<NativeLayer>();
            composite_text(layer->ink.pixels,mask,960,544,fx.style,1,true);
            layer->ink.dirty=true;
            layer->needs_redraw=true;
            layer->visible=true;
            last.swap(mask);
            LOG_INFO_ONCE("LunaVita native GOF effects active");
        }
        has_text=drawn=false;
    }
};
inline NativeStyle &native_style() {static NativeStyle value;return value;}
inline void native_uniform(const void *ctx,const MemState &mem,Ptr<uint8_t> data,unsigned size,int block) {
    auto &flow=native_style();
    if(!flow.active() || block!=0) return;
    auto &s=flow.bindings[ctx];
    s.valid=data && size>=sizeof(s.rect) && copy_from_guest(mem,s.rect,data.address(),sizeof(s.rect));
}
inline void native_texture(const void *ctx,const SceGxmTexture &tex) {
    auto &s=native_style().bindings[ctx];
    s.w=gxm::get_width(tex);s.h=gxm::get_height(tex);
    s.addr=0;
    const auto type=tex.texture_type();
    if(s.w<8 || s.w>64 || s.h<8 || s.h>64 ||
        (type!=SCE_GXM_TEXTURE_LINEAR && type!=SCE_GXM_TEXTURE_LINEAR_STRIDED) ||
        gxm::get_format(tex)!=SCE_GXM_TEXTURE_FORMAT_P8_ARGB) return;
    s.stride=type==SCE_GXM_TEXTURE_LINEAR_STRIDED ? gxm::get_stride_in_bytes(tex) : (s.w+7)&~7u;
    if(s.stride>=s.w && s.stride<=4096) s.addr=unsigned(tex.data_addr<<2);
}
} // namespace lunavita
