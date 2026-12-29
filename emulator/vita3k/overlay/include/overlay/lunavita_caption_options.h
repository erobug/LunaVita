// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <atomic>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <string>
#ifdef LUNAVITA_UNIVERSAL
#include "lunavita_cover.h"
#endif

namespace lunavita {
struct CaptionOptions {
    struct Values {
        int font, size, x, y, nx, ny;
    };
    bool enabled = false;
    int count = 0;
    std::atomic<int> font{0}, size{24}, x{0}, y{0}, nx{0}, ny{0};
    std::atomic<bool> dialogue{true}, menu{false};
#ifdef LUNAVITA_UNIVERSAL
    CoverState cover;
    static constexpr int default_wait=110;
    std::atomic<int> wait_ms{default_wait};
    static int slider_wait(int x) {
        return (std::clamp(x,196,516)-196+4)/8*5;
    }
    static int read_wait(std::istream &in) {
        std::string key;
        int value;
        if (in>>key>>value && key=="wait-ms" && value>=0 && value<=200) return value;
        return default_wait;
    }
#endif

    CaptionOptions() {
#ifdef _WIN32
        auto dir = _wgetenv(L"LUNAVITA_SUBTITLES");
#else
        auto dir = std::getenv("LUNAVITA_SUBTITLES");
#endif
        if (!dir || !*dir)
            return;
        Values v{};
        std::ifstream in(std::filesystem::path(dir) / "live.txt");
        if (in >> count >> v.font >> v.size >> v.x >> v.y >> v.nx >> v.ny && count > 0 && count <= 8) {
            enabled = true;
            apply(v);
#ifdef LUNAVITA_UNIVERSAL
            std::ifstream settings(std::filesystem::path(dir)/"settings.txt");
            std::string first;
            std::getline(settings,first);
            CoverView saved;
            saved.box.load(settings);
            cover.apply(saved);
            wait_ms=read_wait(settings);
#endif
        }
    }

    Values read() const { return {font.load(), size.load(), x.load(), y.load(), nx.load(), ny.load()}; }

    void apply(Values v) {
        font = std::clamp(v.font,0,std::max(0,count-1));
        size = std::clamp(v.size,18,30);
        x = std::clamp(v.x,-100,60);
        y = std::clamp(v.y,-180,30);
        nx = std::clamp(v.nx,-72,72);
        ny = std::clamp(v.ny,-90,140);
    }
};

inline CaptionOptions &caption_options() {
    static CaptionOptions options;
    return options;
}
} // namespace lunavita
