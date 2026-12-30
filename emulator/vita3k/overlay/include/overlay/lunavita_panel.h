// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "lunavita_caption_options.h"
#include <stdexcept>
#include <overlay/controls.h>
#include <overlay/display_manager.h>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <iterator>
#include <memory>
#include <string>
#include <vector>

namespace lunavita {
// The launcher rasterizes CJK labels and font samples. Image storage stays alive
// for the entire overlay lifetime, including when the renderer caches textures.
struct FontPanel final : ::overlay::overlay {
    using Image = ::overlay::image_info;
    std::vector<std::unique_ptr<Image>> samples;
    std::vector<std::unique_ptr<Image>> labels;
    std::unique_ptr<Image> saved;
    std::unique_ptr<Image> failed;
#ifdef LUNAVITA_UNIVERSAL
    std::vector<std::unique_ptr<Image>> covers;
    std::vector<std::unique_ptr<Image>> waits;
#endif
    std::atomic<int> selected{ 0 };
    std::atomic<int> notice{ 0 };

    static std::unique_ptr<Image> load(const std::filesystem::path &path) {
        std::ifstream file(path, std::ios::binary);
        std::vector<uint8_t> bytes(std::istreambuf_iterator<char>(file), {});
        if (bytes.empty())
            throw std::runtime_error("Missing LunaVita menu image");
        auto result = std::make_unique<Image>(bytes);
        if (!result->get_data())
            throw std::runtime_error("Invalid LunaVita menu image");
        return result;
    }
    explicit FontPanel(const std::filesystem::path &dir, size_t count) {
        for (size_t i = 0; i < count; ++i)
            samples.push_back(load(dir / (std::to_string(i) + ".png")));
        if (caption_options().enabled) {
            for (int i = 0; i < 14; ++i)
                labels.push_back(load(dir / ("label"+std::to_string(i)+".png")));
#ifdef LUNAVITA_UNIVERSAL
            for (int i=0;i<8;++i)
                covers.push_back(load(dir / ("cover"+std::to_string(i)+".png")));
            for (int i=0;i<4;++i)
                waits.push_back(load(dir / ("wait"+std::to_string(i)+".png")));
#endif
        } else {
            saved = load(dir / "saved.png");
        }
        failed = load(dir / "failed.png");
        min_refresh_duration_us = 0;
    }
    ::overlay::compiled_resource get_compiled() override {
        ::overlay::compiled_resource result;
        auto draw = [&](Image *image, int x, int y) {
            ::overlay::image_view view;
            view.set_size(image->w, image->h);
            view.set_pos(x, y);
            view.set_raw_image(image);
            result.add(view.get_compiled());
        };
        auto &opt = caption_options();
        if (opt.enabled) {
            auto v = opt.read();
#ifdef LUNAVITA_UNIVERSAL
            auto control=opt.cover.read();
            if (control.picking) {
                draw(covers[control.failed?7:6].get(),240,10);
                return result;
            }
            if (control.hidden) return result;
#endif
            draw(samples[v.font].get(), 80, 10);
            auto number = [&](int value, int x, bool sign,int y=69) {
                std::string digits = (sign && value > 0 ? "+" : "") + std::to_string(value);
                x -= static_cast<int>(digits.size())*5;
                for (char c : digits) {
                    draw(labels[c=='+'?10:c=='-'?11:c-'0'].get(), x, y);
                    x+=10;
                }
            };
            bool dialogue = opt.dialogue.load();
            draw(labels[dialogue?12:13].get(), 305, 23);
            number(v.size,458,false);
            number(dialogue?v.x:v.nx,615,true);
            number(dialogue?v.y:v.ny,773,true);
#ifdef LUNAVITA_UNIVERSAL
            if (std::getenv("LUNAVITA_AUTO_LAYOUT")) {
                if (notice<0) draw(failed.get(),100,118);
                return result;
            }
            const auto &c=control.box;
            draw(covers[c.mode+(control.edit?3:0)].get(),80,158);
            ::overlay::overlay_element chip;
            chip.set_pos(421,175);
            chip.set_size(20,20);
            chip.back_color={((c.rgb>>16)&255)/255.f,((c.rgb>>8)&255)/255.f,(c.rgb&255)/255.f,1.f};
            result.add(chip.get_compiled());
            number(c.w,752,false,173);
            number(c.h,824,false,173);
            if (!control.edit) {
                const int ms=opt.wait_ms.load();
                draw(waits[ms==0?0:ms==50?1:ms==110?2:3].get(),80,248);
                number(ms,556,false,263);
                auto bar=[&](int x,int y,int w,int h) {
                    ::overlay::overlay_element part;
                    part.set_pos(x,y);
                    part.set_size(w,h);
                    part.back_color={.54f,.94f,.85f,1.f};
                    result.add(part.get_compiled());
                };
                int width=ms*8/5;
                if (width) bar(196,273,width,4);
                bar(190+width,264,12,22);
            }
#endif
            if (notice < 0)
                draw(failed.get(),100,118);
            return result;
        }
        draw(samples[selected.load()].get(), 0, 0);
        const auto status = notice.load();
        if (status)
            draw(status > 0 ? saved.get() : failed.get(), 98, 449);
        return result;
    }
};

} // namespace lunavita
