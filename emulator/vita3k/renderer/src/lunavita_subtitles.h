// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <gxm/functions.h>
#include <mem/functions.h>
#include <renderer/types.h>
#include <overlay/controls.h>
#include <overlay/display_manager.h>
#include "../../overlay/include/overlay/lunavita_caption_options.h"
#include "lunavita_qr_marker.h"
#include "lunavita_qr_canvas.h"
#include <util/log.h>
#include <algorithm>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <map>
#include <set>
#include <vector>

namespace lunavita {
// Guest pages can be mapped to unrelated host allocations. Borrow a direct
// pointer only for a single host run, otherwise leave the game draw intact.
inline bool contiguous_guest(const MemState &mem,uint32_t addr,uint32_t bytes) {
    return is_valid_addr_len(mem,addr,bytes) && host_run_len(mem,addr,bytes)==bytes;
}
}

#ifdef LUNAVITA_UNIVERSAL
#include "lunavita_universal.h"
#else
#include "lunavita_native.h"
namespace lunavita {
struct Caption {
    int order;
    int x;
    int y;
    std::vector<std::unique_ptr<overlay::image_info>> images;
};

struct CaptionLayer final : ::overlay::overlay {
    std::unique_ptr<QrCanvas> canvas;
    std::map<int, Caption> captions;
    std::vector<int> display;

    ::overlay::compiled_resource get_compiled() override {
        ::overlay::compiled_resource frame;
        const auto &opt = caption_options();
        const auto v = opt.read();
        if (canvas) {
            const bool preview=display.empty();
            if (preview && !opt.menu)
                return frame;
            try {
                canvas->update(preview ? 1 : display.front(),v.font);
            } catch (const std::exception &e) {
                LOG_ERROR_ONCE("LunaVita QR subtitle unavailable: {}",e.what());
                return frame;
            }
            const int width=(canvas->w*v.size+30)/60;
            const int height=(canvas->h*v.size+30)/60;
            ::overlay::image_view view;
            view.set_size(width,height);
            view.set_pos(preview ? (960-width)/2 : std::clamp(218+v.x,0,856-width),
                preview ? 174 : std::clamp(419-18*v.size/30+v.y,0,538-height));
            view.set_raw_image(canvas.get());
            frame.add(view.get_compiled());
            return frame;
        }
        const bool sample = display.empty() && opt.menu && !captions.empty();
        auto render = [&](int tag) {
            const auto &caption = captions.at(tag);
            auto *image = caption.images.at(v.font).get();
            const bool dialogue = caption.order >= 16;
            const int width = (image->w*v.size+30)/60;
            const int height = (image->h*v.size+30)/60;
            int x = dialogue ? caption.x + v.x : (960-width)/2 + v.nx;
            int y = caption.y - (36*v.size/30)/2 + (dialogue ? v.y : v.ny);
            if (sample) {
                x = (960-width)/2;
                y = 174;
            }
            ::overlay::image_view view;
            view.set_size(width, height);
            view.set_pos(std::clamp(x,0,std::max(0,(dialogue ? 856 : 960)-width)),
                std::clamp(y,0,std::max(0,538-height)));
            view.set_raw_image(image);
            frame.add(view.get_compiled());
        };
        if (sample)
            render(captions.begin()->first);
        for (int tag : display)
            render(tag);
        return frame;
    }
};

// Only used on the render thread, from GXM command dispatch to presentation.
struct FontDraws {
    std::filesystem::path folder;
    struct Binding {
        uint32_t addr = 0, width = 0, height = 0;
    };
    std::map<const void *, Binding> fonts;
    bool qr = false;
    int total = 0;
    std::set<int> pending;
    unsigned frame = 0;
    bool failed = false;
    bool drawn = false;

    FontDraws() {
#ifdef _WIN32
        const auto value = _wgetenv(L"LUNAVITA_SUBTITLES");
#else
        const auto value = std::getenv("LUNAVITA_SUBTITLES");
#endif
        if (value && *value)
            folder = value;
        qr = !folder.empty() && std::getenv("VITA3K_QR_SESSION") != nullptr;
    }

    void load(CaptionLayer &layer) {
        if (qr) {
            auto canvas=std::make_unique<QrCanvas>();
            canvas->open(folder,caption_options().count,caption_options().read().font);
            total=canvas->lines.total;
            layer.canvas=std::move(canvas);
            return;
        }
        std::ifstream in(folder/"subtitles.txt");
        int tag, order, x, y;
        while (in >> tag >> order >> x >> y) {
            if (tag < 1 || tag > 255 || order < 0 || layer.captions.contains(tag))
                throw std::runtime_error("invalid subtitle tag");
            Caption caption{order,x,y,{}};
            for (int i=0;i<caption_options().count;++i) {
                auto path = folder/("face"+std::to_string(i))/(std::to_string(tag)+".png");
                std::ifstream file(path, std::ios::binary);
                std::vector<uint8_t> bytes(std::istreambuf_iterator<char>(file), {});
                if (bytes.empty())
                    throw std::runtime_error("missing subtitle");
                auto image = std::make_unique<overlay::image_info>(bytes);
                if (!image->get_data() || image->w > 1920 || image->h > 512 ||
                    x < 0 || y < 0 || x > 960 || y > 544)
                    throw std::runtime_error("bad subtitle image");
                caption.images.push_back(std::move(image));
            }
            layer.captions.emplace(tag, std::move(caption));
        }
        if (layer.captions.empty())
            throw std::runtime_error("missing subtitle table");
        LOG_INFO("LunaVita loaded {} transparent subtitles", layer.captions.size());
    }
};

inline FontDraws &draws() {
    static FontDraws session;
    return session;
}

inline void caption_texture(const void *ctx, unsigned index, const SceGxmTexture &texture) {
    if (!index && native_style().active()) native_texture(ctx,texture);
    auto &s = draws();
    if (s.folder.empty() || index || s.failed)
        return;
    const auto w = gxm::get_width(texture), h = gxm::get_height(texture);
    const bool glyph = s.qr ? (w>=24 && w<=64 && h>=8 && h<=64 &&
        gxm::get_format(texture)==SCE_GXM_TEXTURE_FORMAT_P8_ARGB) : (w==24 && h==24);
    s.fonts[ctx] = {glyph ? uint32_t(texture.data_addr << 2) : 0u,w,h};
}

// Signature is encoded in a 24px mask with alpha values 0 and 1. Test each
// draw, as a texture binding may span multiple glyphs or presentations.
inline bool caption_draw(const renderer::Context *ctx, const MemState &mem, Ptr<const void>,
    unsigned count, SceGxmIndexFormat, int) {
    if (native_style().active()) native_style().draw(ctx,mem,count);
    auto &s = draws();
    if (s.folder.empty() || s.failed)
        return false;
    s.drawn = true;
    const auto [addr,w,h] = s.fonts[ctx];
    if (s.qr) {
        const unsigned stride = (w+7u)&~7u;
        if (!addr || count!=6 || !contiguous_guest(mem,addr,stride*h))
            return false;
        const int id = qr_marker({Ptr<const uint8_t>(addr).get(mem),stride*h},w,stride);
        if (!id || !s.total || id>512+(s.total+511)/512)
            return false;
        s.pending.insert(id);
        return true;
    }
    if (!addr || !contiguous_guest(mem, addr, 24))
        return false;
    const auto *p = Ptr<const uint8_t>(addr).get(mem);
    static constexpr uint8_t sig[] = { 1,0,1,1,0,1,0,0,1,1,1,0,0,1,0,1 };
    if (!std::equal(std::begin(sig), std::end(sig), p))
        return false;
    int id = 0;
    for (int i = 0; i < 8; ++i) {
        if (p[16+i] > 1)
            return false;
        id |= p[16+i] << i;
    }
    if (id)
        s.pending.insert(id);
    return false;
}

inline void caption_frame(overlay::display_manager *manager) {
    native_style().frame(manager);
    auto &s = draws();
    if (s.folder.empty() || s.failed || !caption_options().enabled)
        return;
    auto layer = manager->get<CaptionLayer>();
    if (!layer) {
        try {
            layer = manager->create<CaptionLayer>();
            s.load(*layer);
        } catch (const std::exception &e) {
            LOG_ERROR("LunaVita subtitles disabled: {}", e.what());
            s.failed = true;
            return;
        }
    }
    if (layer->canvas && layer->canvas->reload()) layer->needs_redraw=true;
    if (caption_options().menu) {
        layer->visible = true;
        s.pending.clear();
        s.drawn = false;
        return;
    }
    layer->visible = !layer->display.empty();
    if (!s.drawn)
        return;
    s.drawn = false;
    ++s.frame;
    std::vector<int> display;
    if (s.qr) {
        if (s.pending.size()==2) {
            int tag=qr_pair(*s.pending.begin(),*s.pending.rbegin(),s.total);
            if (tag)
                display.push_back(tag);
        }
        s.pending.clear();
    }
    for (int id : s.pending) {
        if (layer->captions.contains(id))
            display.push_back(id);
    }
    s.pending.clear();
    // Only the most recent caption in the dialogue box. A narration page
    // can include several distinct rows of text.
    if (!s.qr && !display.empty() && layer->captions.at(display.back()).order >= 16)
        display.erase(display.begin(),display.end()-1);
    if (display.size() > 5)
        display.erase(display.begin(),display.end()-5);
    if (layer->display == display)
        return;
    LOG_INFO("LunaVita subtitles frame {} lines {} last {}", s.frame, display.size(), display.empty()?0:display.back());
    layer->display = std::move(display);
    if (!layer->display.empty())
        caption_options().dialogue = s.qr || layer->captions.at(layer->display.back()).order >= 16;
    layer->visible = !layer->display.empty();
    layer->needs_redraw = true;
}
} // namespace lunavita
#endif
