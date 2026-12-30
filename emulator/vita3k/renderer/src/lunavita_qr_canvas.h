// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "lunavita_qr_lines.h"
#include "lunavita_effects.h"
#include <overlay/controls.h>
#include <overlay/font.h>
#include <util/log.h>
#include <cmath>

namespace lunavita {
// Keep one stable raw-image address and extent. Both overlay backends cache
// textures by address and upload again when dirty is set.
struct QrCanvas final : ::overlay::image_info_base {
    QrLines lines;
    StyleWatch fx;
    std::filesystem::path folder;
    std::vector<std::string> keys;
    std::vector<std::filesystem::path> faces;
    std::vector<uint8_t> pixels, mask, outline, font;
    stbtt_fontinfo info{};
    int active = -1, current = 0, requested = -1;
    int rows = 1;
    const uint8_t *get_data() const override { return pixels.data(); }

    void select(int index) {
        const auto &path = faces.at(index);
        std::ifstream file(path,std::ios::binary|std::ios::ate);
        auto size = file.tellg();
        if (size<1024 || size>128*1024*1024)
            throw std::runtime_error("invalid local font size");
        std::vector<uint8_t> data(static_cast<size_t>(size));
        if (!file.seekg(0).read(reinterpret_cast<char *>(data.data()),size))
            throw std::runtime_error("cannot read local font");
        const int offset = stbtt_GetFontOffsetForIndex(data.data(),0);
        stbtt_fontinfo next{};
        if (offset<0 || size_t(offset)>=data.size() || !stbtt_InitFont(&next,data.data(),offset)
            || !stbtt_FindGlyphIndex(&next,0x4e2d))
            throw std::runtime_error("unsupported Chinese font");
        font.swap(data);
        info = next;
        active = index;
        LOG_INFO("LunaVita QR font {} bytes {}",index,font.size());
    }

    void open(const std::filesystem::path &folder, int count, int initial) {
        lines.open(folder/"qr-lines.bin");
        open_fonts(folder/"qr-fonts.txt",count,initial);
        LOG_INFO("LunaVita QR index {} captions, canvas {} bytes",lines.total,
            pixels.size()+mask.size()+outline.size());
    }

    void open_fonts(const std::filesystem::path &path, int count, int initial) {
        folder=path.parent_path();
        fx.poll(folder);
        std::ifstream items(folder/"items.txt");
        std::string key;
        items>>key;
        while(items>>key) keys.push_back(key);
        std::ifstream list(path);
        std::string line;
        while (std::getline(list,line)) {
            if (!line.empty() && line.back()=='\r')
                line.pop_back();
            faces.emplace_back(std::u8string(line.begin(),line.end()));
        }
        if (int(faces.size())!=count)
            throw std::runtime_error("invalid QR font list");
        w=1220; h=216; channels=bpp=4;
        pixels.resize(w*h*4);
        mask.resize(w*h);
        outline.resize(w*h);
        try { select(initial); }
        catch (const std::exception &) { select(0); }
    }

    static bool closing(char32_t c) {
        return std::u32string_view(U"。，！？、：；」』）”…,!?").find(c)!=std::u32string_view::npos;
    }

    // The launcher reserves the same custom index even before a font
    // has been selected. A panel save publishes effects.txt last.
    bool reload() {
        if (!fx.poll(folder)) return false;
        current=0;
        std::ifstream settings(folder/"settings.txt");
        std::string key;
        if (!(settings>>key) || keys.size()!=faces.size()) return true;
        auto it=std::find(keys.begin(),keys.end(),key);
        if (it==keys.end()) return true;
        const int index=int(it-keys.begin());
        try {
            if (key=="custom") {
                std::ifstream path(folder/"custom-font.txt",std::ios::binary);
                std::string value;
                if (!std::getline(path,value)) return true;
                if (!value.empty() && value.back()=='\r') value.pop_back();
                faces[index]=std::filesystem::path(std::u8string(value.begin(),value.end()));
            }
            if (index!=active || key=="custom") select(index);
            requested=index;
            caption_options().font=index;
        } catch (const std::exception &) { LOG_WARN("LunaVita: font reload failed"); }
        return true;
    }

    void paint(std::u32string_view text) {
        std::fill(mask.begin(),mask.end(),0);
        std::vector<int> glyph, widths, cuts;
        for (auto c:text)
            glyph.push_back(stbtt_FindGlyphIndex(&info,int(c)));
        int n=int(text.size());
        float scale=0;
        // Choose the largest em that fits three rows. Wrap near punctuation
        // when possible, without making an extra short final row.
        for (int em=60; em>=12; em-=2) {
            scale = stbtt_ScaleForMappingEmToPixels(&info,float(em));
            widths.assign(1,0);
            for (auto g:glyph) {
                int advance;
                stbtt_GetGlyphHMetrics(&info,g,&advance,nullptr);
                widths.push_back(widths.back()+std::clamp(int(std::round(advance*scale)),1,120));
            }
            cuts.assign(1,0);
            while (cuts.back()<n && cuts.size()<=3) {
                int i=cuts.back(), j=i+1;
                while (j<n && widths[j+1]-widths[i]<=w-16)
                    ++j;
                if (j<n) {
                    int remaining=widths[n]-widths[i];
                    int goal=remaining/((remaining+w-17)/(w-16));
                    int best=100000, split=j;
                    for (int k=j; k>i; --k) {
                        if (widths[n]-widths[k]>(3-int(cuts.size()))*(w-16))
                            break;
                        int cost=std::abs(widths[k]-widths[i]-goal);
                        if (closing(text[k])) cost+=1000;
                        if (closing(text[k-1])) cost-=125;
                        if (cost<best) { best=cost; split=k; }
                    }
                    j=split;
                }
                cuts.push_back(j);
            }
            if (cuts.back()==n) break;
        }
        rows=int(cuts.size())-1;
        for (int r=0; r<rows; ++r) {
            for (int i=cuts[r]; i<cuts[r+1]; ++i) {
                int x0,y0,x1,y1;
                stbtt_GetGlyphBitmapBox(&info,glyph[i],scale,scale,&x0,&y0,&x1,&y1);
                const int gw=x1-x0, gh=y1-y0;
                if (gw<=0 || gh<=0 || gw>w || gh>h) continue;
                int x=std::clamp(8+widths[i]-widths[cuts[r]]+x0,0,w-gw);
                int y=std::clamp(72*r+36+int(0.37f*scale/stbtt_ScaleForMappingEmToPixels(&info,1.0f))+y0,0,h-gh);
                stbtt_MakeGlyphBitmap(&info,mask.data()+y*w+x,gw,gh,w,scale,scale,glyph[i]);
            }
        }
        if (fx.custom) {
            composite_text(pixels,mask,w,h,fx.style,60.f/caption_options().size.load());
            dirty=true;
            return;
        }
        // Separable dilation for a dark 1.5px outline on a transparent layer.
        for (int y=0; y<h; ++y)
            for (int x=0; x<w; ++x) {
                auto row=mask.data()+y*w;
                outline[y*w+x]=*std::max_element(row+std::max(0,x-3),row+std::min(w,x+4));
            }
        for (int y=0; y<h; ++y)
            for (int x=0; x<w; ++x) {
                int i=y*w+x, a=mask[i], edge=0;
                for (int k=std::max(0,y-3); k<std::min(h,y+4); ++k)
                    edge=std::max(edge,int(outline[k*w+x]));
                auto p=pixels.data()+4*i;
                p[0]=uint8_t(11+244*a/255);
                p[1]=uint8_t(16+239*a/255);
                p[2]=uint8_t(26+229*a/255);
                p[3]=uint8_t(std::max(a,edge*230/255));
            }
        dirty=true;
    }

    void update(int tag,int face) {
        if (tag==current && requested==face) return;
        if (face!=active && face!=requested) {
            try { select(face); }
            catch (const std::exception &e) { LOG_ERROR("LunaVita QR font {}: {}",face,e.what()); }
        }
        const auto old=lines.scene;
        auto text=lines.get(tag);
        if (old!=lines.scene || !current)
            LOG_INFO("LunaVita QR scene {} resident {} bytes",lines.scene,lines.resident());
        paint(text);
        current=tag;
        requested=face;
    }
};
} // namespace lunavita
