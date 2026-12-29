// SPDX-License-Identifier: GPL-2.0-or-later
// A local worker for grayscale strips reconstructed from GXM glyphs.
#include <winrt/Windows.Foundation.h>
#include <winrt/Windows.Foundation.Collections.h>
#include <winrt/Windows.Storage.Streams.h>
#include <winrt/Windows.Graphics.Imaging.h>
#include <winrt/Windows.Globalization.h>
#include <winrt/Windows.Media.Ocr.h>
#include <fcntl.h>
#include <io.h>
#include <iostream>
#include <vector>
#pragma comment(lib,"windowsapp.lib")
int main() {
    using namespace winrt::Windows;
    using namespace Media::Ocr;
    using namespace Graphics::Imaging;
    _setmode(_fileno(stdin),_O_BINARY);
    _setmode(_fileno(stdout),_O_BINARY);
    try {
        winrt::init_apartment();
        auto engine=OcrEngine::TryCreateFromLanguage(Globalization::Language(L"ja-JP"));
        if (!engine) return 2;
        uint32_t dim[2];
        while (std::cin.read(reinterpret_cast<char *>(dim),8)) {
            auto w=dim[0],h=dim[1];
            if (!w || !h || w>4096 || h>4096 || w>OcrEngine::MaxImageDimension() || h>OcrEngine::MaxImageDimension()) return 3;
            std::vector<uint8_t> data(w*h);
            if (!std::cin.read(reinterpret_cast<char *>(data.data()),data.size())) return 4;
            Storage::Streams::DataWriter writer;
            writer.WriteBytes(data);
            auto bitmap=SoftwareBitmap::CreateCopyFromBuffer(writer.DetachBuffer(),BitmapPixelFormat::Gray8,w,h);
            auto result=engine.RecognizeAsync(bitmap).get();
            for (auto const &line:result.Lines())
                for (auto const &word:line.Words())
                    std::cout<<winrt::to_string(word.Text());
            std::cout<<std::endl;
        }
    } catch (...) {return 5;}
}
