// SPDX-License-Identifier: GPL-2.0-or-later
// Windows-only optional offline OCR. Only a private copy of the emulated frame crosses threads.
#if defined(_WIN32) && defined(_MSC_VER)
#include "lunavita_ocr.h"
#include "../../modules/lunavita_capture.h"
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Storage.Streams.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Media.Ocr.h>
#include <algorithm>
#include <future>
#include <iostream>
#pragma comment(lib, "windowsapp.lib")

namespace lunavita {
using namespace winrt::Windows;
static std::string recognize(const std::vector<uint32_t> &pixels, unsigned width, unsigned height, bool full) {
    using namespace Graphics::Imaging;
    using namespace Media::Ocr;
    auto engine = OcrEngine::TryCreateFromLanguage(Globalization::Language(L"ja-JP"));
    if (!engine)
        throw std::runtime_error("Japanese OCR pack unavailable");
    // For dialogue, skip the upper scene and enlarge small fonts at native resolution.
    const unsigned y0 = full ? 0 : height * 2 / 3;
    const unsigned scale = width <= 1100 ? 2 : 1;
    const unsigned w = width * scale, h = (height-y0) * scale;
    if (w > OcrEngine::MaxImageDimension() || h > OcrEngine::MaxImageDimension())
        throw std::runtime_error("OCR frame too large");
    std::vector<uint8_t> gray(size_t(w)*h);
    for (unsigned y = 0; y < h; ++y) {
        for (unsigned x = 0; x < w; ++x) {
            auto pixel = pixels[(y/scale+y0)*width + x/scale];
            const int luma = ((pixel & 255) + 2*((pixel >> 8)&255) + ((pixel >> 16)&255))/4;
            gray[y*w+x] = full ? luma : 255 - std::clamp((luma-110)*2, 0, 255);
        }
    }
    Storage::Streams::DataWriter writer;
    writer.WriteBytes(gray);
    auto bitmap = SoftwareBitmap::CreateCopyFromBuffer(writer.DetachBuffer(), BitmapPixelFormat::Gray8, w, h);
    auto result = engine.RecognizeAsync(bitmap).get();
    std::string out;
    for (auto const &line : result.Lines()) {
        for (auto const &word : line.Words())
            out += winrt::to_string(word.Text());
        out += '\n';
    }
    return out;
}

static std::future<void> &job() {
    static std::future<void> current;
    return current;
}

bool ocr_due() {
    static const bool enabled = std::getenv("LUNAVITA_OCR") && capture();
    if (!enabled)
        return false;
    static auto next = Clock::now();
    if (Clock::now() < next)
        return false;
    next = Clock::now() + std::chrono::milliseconds(1500);
    return !job().valid() || job().wait_for(std::chrono::seconds(0)) == std::future_status::ready;
}

void submit_ocr(std::vector<uint32_t> pixels, unsigned width, unsigned height) {
    if (!width || !height || width > 4096 || height > 4096 || pixels.size() != size_t(width)*height)
        return;
    const bool full = std::string(std::getenv("LUNAVITA_OCR")) == "full";
    job() = std::async(std::launch::async, [frame = std::move(pixels), width, height, full] {
        try {
            winrt::init_apartment();
            struct Uninit { ~Uninit() { winrt::uninit_apartment(); } } uninit;
            auto lines = recognize(frame, width, height, full);
            size_t begin = 0;
            while (begin < lines.size()) {
                auto end = lines.find('\n', begin);
                text(0, "ocr", lines.data()+begin, end-begin);
                begin = end+1;
            }
        } catch (...) {
            static std::once_flag once;
            std::call_once(once, [] { std::cerr << "LunaVita: Japanese OCR unavailable or frame unsupported\n"; });
        }
    });
}
} // namespace lunavita
#endif
