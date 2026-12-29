// SPDX-License-Identifier: GPL-2.0-or-later
// Opt-in observation of data already handled by HLE. Never retain a guest pointer.
#pragma once
#include <atomic>
#include <chrono>
#include <condition_variable>
#include <cstdlib>
#include <deque>
#include <filesystem>
#include <fstream>
#include <mutex>
#include <stdexcept>
#include <string>
#include <thread>

namespace lunavita {
using Clock = std::chrono::steady_clock;
struct Event {
    long long ms;
    int thread;
    const char *api; // static literal
    std::string bytes;
};

class Sink {
    const Clock::time_point start = Clock::now();
    std::mutex mutex;
    std::condition_variable signal;
    std::deque<Event> queue;
    std::atomic<bool> full{ false };
    std::atomic<unsigned long long> dropped{ 0 };
    bool stop = false;
    std::ofstream file;
    std::thread worker;

    void drain() {
        constexpr char hex[] = "0123456789abcdef";
        size_t written = 0;
        for (;;) {
            std::deque<Event> batch;
            {
                std::unique_lock lock(mutex);
                signal.wait(lock, [&] { return stop || !queue.empty(); });
                if (queue.empty() && stop)
                    break;
                queue.swap(batch);
            }
            for (const auto &e : batch) {
                if (!file || written >= 8 * 1024 * 1024) {
                    full = true;
                    ++dropped;
                    continue;
                }
                file << e.ms << '\t' << e.thread << '\t' << e.api << '\t';
                for (unsigned char c : e.bytes)
                    file << hex[c >> 4] << hex[c & 15];
                file << '\n';
                written += 64 + e.bytes.size() * 2;
            }
            file.flush();
        }
        file << "# calls=" << calls << " dropped=" << dropped << '\n';
    }

public:
    std::atomic<unsigned long long> calls{ 0 };
    explicit Sink(const std::filesystem::path &path)
        : file(path, std::ios::binary | std::ios::app) {
        if (!file)
            throw std::runtime_error("capture file unavailable");
        file << "# LV1 ms thread api hex" << std::endl;
        worker = std::thread([this] { drain(); });
    }
    ~Sink() {
        {
            std::lock_guard lock(mutex);
            stop = true;
        }
        signal.notify_one();
        worker.join();
    }
    void push(int thread, const char *api, const char *p, size_t n) {
        std::unique_lock lock(mutex, std::try_to_lock);
        if (!lock || queue.size() >= 1024 || full) {
            ++dropped;
            return;
        }
        const auto ms = std::chrono::duration_cast<std::chrono::milliseconds>(Clock::now() - start);
        queue.push_back({ ms.count(), thread, api, std::string(p, n) });
        signal.notify_one();
    }
};

inline Sink *capture() noexcept {
    static Sink *sink = []() -> Sink * {
#ifdef _WIN32
        auto path = _wgetenv(L"LUNAVITA_TRACE");
#else
        auto path = std::getenv("LUNAVITA_TRACE");
#endif
        if (!path || !*path)
            return nullptr;
        try {
            static Sink output(path);
            return &output;
        } catch (...) {
            return nullptr;
        }
    }();
    return sink;
}

// For copied strings only inspect the destination up to the supplied bound and first NUL.
inline void text(int thread, const char *api, const char *p, size_t bound) noexcept {
    auto sink = capture();
    if (!sink || !p)
        return;
    ++sink->calls;
    bool high = false;
    size_t n = 0;
    while (n < bound && n <= 1024 && p[n]) {
        unsigned char c = p[n++];
        if (c < 32 && c != 10 && c != 13 && c != 9)
            return;
        high |= c >= 128;
    }
    if (high && n >= 4 && n <= 1024) {
        try {
            sink->push(thread, api, p, n);
        } catch (...) {
            // Diagnostics must never change the emulated API result.
        }
    }
}

inline void glyph(int thread, const char *api, unsigned int code) noexcept {
    auto sink = capture();
    if (!sink)
        return;
    ++sink->calls;
    if (code < 32 || code > 0xffff || (code >= 0xd800 && code <= 0xdfff))
        return;
    char pair[] = { static_cast<char>(code & 255), static_cast<char>(code >> 8) };
    try {
        sink->push(thread, api, pair, 2);
    } catch (...) {
    }
}
} // namespace lunavita
