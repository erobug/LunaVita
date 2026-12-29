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
            draw(samples[v.font].get(), 80, 10);
            auto number = [&](int value, int x, bool sign) {
                std::string digits = (sign && value > 0 ? "+" : "") + std::to_string(value);
                x -= static_cast<int>(digits.size())*5;
                for (char c : digits) {
                    draw(labels[c=='+'?10:c=='-'?11:c-'0'].get(), x, 69);
                    x+=10;
                }
            };
            bool dialogue = opt.dialogue.load();
            draw(labels[dialogue?12:13].get(), 305, 23);
            number(v.size,458,false);
            number(dialogue?v.x:v.nx,615,true);
            number(dialogue?v.y:v.ny,773,true);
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
