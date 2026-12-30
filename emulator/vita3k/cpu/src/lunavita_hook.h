// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once
#include <array>
#include <atomic>
#include <sstream>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <mutex>
#include <string_view>
#include "lunavita_registry.h"

namespace lunavita {
// Source of title/PC/argument observations: erobug/LunaTranslator 0266c84,
// LunaHook/emulators/vita3k_1.cpp. Normalize the loaded main segment before lookup.
inline bool guest_entry(bool thumb, uint32_t op) {
    // Common PUSH/STMDB prologues saving LR. The first Thumb halfword is low.
    if (!thumb) return (op & 0xffff4000u) == 0xe92d4000u;
    return (op & 0xff00u) == 0xb500u || (op & 0x4000ffffu) == 0x4000e92du;
}
enum class Channel : uint32_t { text1=1, text2, choice, qr, tsuki, kenka, kenka_alt, flowers };
struct HookRule {
    std::string_view title;
    uint32_t pc;
    unsigned reg;
    Channel channel;
};
inline constexpr HookRule rules[] = {
    // FLOWERS v1.00: local observations, centered narration and dialogue box.
    {"PCSG00459",0x8000a33c,3,Channel::flowers},
    {"PCSG00459",0x8008eccc,1,Channel::flowers},
    {"PCSG00648",0x8002aefa,2,Channel::tsuki},
    {"PCSG00829",0x80009722,0,Channel::kenka},
    {"PCSG00829",0x800086c0,0,Channel::kenka_alt},
    {"PCSG00696",0x8008bd1a,1,Channel::text1},
    {"PCSG00696",0x8008cd48,0,Channel::text2},
    {"PCSG00696",0x8008f75a,0,Channel::choice},
    // Alice's alternate entry marked 手动解压 is not used.
    {"PCSG00614",0x8001290a,1,Channel::qr},
    {"PCSG00619",0x8002c640,1,Channel::qr},
    {"PCSG00481",0x800125ae,1,Channel::qr},
    {"PCSG00526",0x80027140,1,Channel::qr},
    {"PCSG00561",0x8001701c,1,Channel::qr},
    {"PCSG00580",0x8001733c,1,Channel::qr},
};
inline auto configured_rules(const char *arg) {
    // Preserve each title's codec and special channel when trying another
    // argument. The launcher clears this override between game sessions.
    auto table=std::to_array(rules);
    if (arg && *arg>='0' && *arg<='3' && !arg[1])
        for (auto &rule:table) rule.reg=unsigned(*arg-'0');
    return table;
}
inline const HookRule *find_rule(std::string_view game, uint32_t pc) {
    static const auto active=configured_rules(std::getenv("LUNAVITA_REGISTER"));
    const HookRule *match=nullptr;
    for (const auto &rule:active) {
        if (rule.title!=game || pc!=rule.pc+0xffc000u) continue;
        if (match) return nullptr;
        match=&rule;
    }
    return match;
}

// Channels 16..24 encode three filters per codec (CP932, UTF-8, UTF-16LE).
// A second site uses the same table at 32..40, so Pilot can verify both.
inline bool dynamic(Channel c) { return uint32_t(c)>=16 && uint32_t(c)<catalog::first; }
inline bool wide_channel(Channel c) {
    return c==Channel::kenka || c==Channel::kenka_alt || (dynamic(c) && uint32_t(c)%16>=6);
}

struct Trial {
    std::array<HookRule,2> sites{};
    unsigned base=0,size=0,count=0;
    bool valid=false;
    explicit Trial(const char *raw) {
        if (!raw) return;
        std::istringstream in(raw);
        if (!(in>>base>>size>>count) || !base || size<4 || size>UINT32_MAX-base || !count || count>2) return;
        for (unsigned i=0;i<count;++i) {
            auto &r=sites[i];
            unsigned profile;
            if (!(in>>r.pc>>r.reg>>profile) || r.pc<base || r.pc>base+size-4 ||
                r.pc%2 || r.reg>3 || profile>8 || (i && r.pc==sites[0].pc)) return;
            r.channel=Channel(16*(i+1)+profile);
        }
        valid=(in>>std::ws).eof();
    }
};

struct HookEvent {
    std::array<char,1024> bytes{};
    std::chrono::steady_clock::time_point started{};
    // Each fragment invalidates stale replies, but only a new paragraph
    // advances the history ring.
    uint32_t id=0, paragraph=0, length=0;
    Channel channel{};
};

// Byte-oriented strncpy would stop at the first ASCII character's high byte.
// Read whole little-endian code units, never walking past a missing terminator.
template<class Copy>
inline uint32_t read_wide(HookEvent &event, Copy copy) {
    for (uint32_t offset=0; offset<event.bytes.size(); offset+=2) {
        auto dst=event.bytes.data()+offset;
        if (!copy(dst,offset)) return 0;
        if (!dst[0] && !dst[1]) return offset;
    }
    return 0;
}

// FLOWERS also calls its text routine with non-text arguments. Never let
// an empty or binary value overwrite a line within the same rendered frame.
inline bool flowers_line(const HookEvent &e) {
    bool japanese=false;
    for (unsigned i=0;i<e.length;++i) {
        const uint8_t c=e.bytes[i];
        if (c>=0x20 && c<=0x7e) continue;
        if (c>=0xa1 && c<=0xdf) {
            japanese=true;
            continue;
        }
        if (!((c>=0x81 && c<=0x9f) || (c>=0xe0 && c<=0xfc)) || ++i>=e.length)
            return false;
        const uint8_t trail=e.bytes[i];
        if (trail<0x40 || trail==0x7f || trail>0xfc) return false;
        japanese=true;
    }
    return japanese;
}

// Latest value only. For append-only pages keep a bounded snapshot of
// preceding paragraphs, never a queue of pending display operations.
// Never hold the lock across a guest read, file operation or translation.
class HookMailbox {
    std::mutex lock;
    HookEvent latest;
    HookEvent pending;
    uint32_t last_index=0;
    int pending_thread=0;
    bool overflow=false;
    static constexpr auto gap=std::chrono::milliseconds(180);
public:
    using History=std::array<HookEvent,12>;
private:
    History recent{};
    const bool auto_layout;
    int last_thread=0;
public:
    explicit HookMailbox(bool automatic=std::getenv("LUNAVITA_AUTO_LAYOUT")!=nullptr)
        :auto_layout(automatic) {}
    const Trial trial{std::getenv("LUNAVITA_TRIAL")};
    const uint32_t selection=catalog::select(std::getenv("LUNAVITA_HOOK"),std::getenv("LUNAVITA_SITE"));
    const HookRule selected=[this]() -> HookRule {
        if (const auto s=catalog::site(selection))
            return {s->title,s->pc+0xffc000u,s->reader=="PCSG00912"?1u:s->reg,Channel(selection)};
        return {};
    }();
    // Newer Vita3K may add a guard page before a relocatable main
    // segment. Keep the actual range together, including on game restart.
    std::atomic<uint64_t> segment{0};
    void bind(uint32_t addr,uint32_t bytes) {
        segment.store(addr && bytes>=4 && bytes<=UINT32_MAX-addr
                      ? (uint64_t(addr)<<32)|bytes : 0);
    }
    const HookRule *lookup(uint32_t pc) const {
        const auto span=segment.load();
        const uint32_t base=uint32_t(span>>32), size=uint32_t(span);
        if (!span || pc<base || pc-base>size-4) return nullptr;
        const uint32_t offset=pc-base;
        if (trial.valid && !selection) {
            // A saved candidate is only portable across the known page shift.
            if (size!=trial.size || (base!=trial.base &&
                !((base==0x81001000u && trial.base==0x81000000u) ||
                  (base==0x81000000u && trial.base==0x81001000u)))) return nullptr;
            for (unsigned i=0;i<trial.count;++i)
                if (trial.sites[i].pc-trial.base==offset) return &trial.sites[i];
            return nullptr;
        }
        if (offset>UINT32_MAX-0x81000000u) return nullptr;
        const auto canonical=0x81000000u+offset;
        if (selection) return selected.pc==canonical ? &selected : nullptr;
        return find_rule(title,canonical);
    }
    const bool alternate=std::getenv("LUNAVITA_HOOK_ALT")!=nullptr;
    const std::string_view title=[this]() -> std::string_view {
        const auto value=std::getenv("LUNAVITA_HOOK");
        if (std::getenv("LUNAVITA_SITE"))
            return !std::getenv("LUNAVITA_TRIAL") ? selected.title : std::string_view{};
        if (std::getenv("LUNAVITA_TRIAL"))
            return value && trial.valid && std::strlen(value)==9 ? value : "";
        if (value) for (const auto &r:rules) if (r.title==value) return r.title;
        return {};
    }();
    std::atomic<uint32_t> watched{0};
    void append(const HookEvent &unit,int thread,uint32_t index) {
        if (!unit.length || index>0x1000) return;
        std::lock_guard guard(lock);
        if (thread!=pending_thread || unit.started-pending.started>=gap ||
            (index && index<=last_index)) {
            flush_locked();
            overflow=false;
        }
        pending.started=unit.started;
        pending_thread=thread;
        last_index=index;
        if (overflow || pending.length+unit.length>=pending.bytes.size()) {
            overflow=true;
            pending.length=0;
            return;
        }
        pending.channel=unit.channel;
        std::memcpy(pending.bytes.data()+pending.length,unit.bytes.data(),unit.length);
        pending.length+=unit.length;
    }
    void post(HookEvent &event, int thread) {
        if ((event.channel==Channel::flowers || (dynamic(event.channel) && uint32_t(event.channel)%16==1))
            && !flowers_line(event)) return;
        std::lock_guard guard(lock);
        if (selection && watched.load() && event.length==latest.length &&
            !std::memcmp(event.bytes.data(),latest.bytes.data(),event.length)) return;
        put_locked(event,thread);
    }
private:
    void flush_locked() {
        if (pending.length) put_locked(pending,pending_thread);
        pending.length=0;
    }
    void put_locked(HookEvent &event,int thread) {
        event.id=latest.id+1;
        if (!event.id) ++event.id;
        // QR may issue three calls for an open quote, a player name and
        // a closing quote. Only join an unfinished quote in the same burst.
        if (event.channel==Channel::qr && latest.channel==Channel::qr &&
            thread==last_thread && event.length && latest.length &&
            event.started>=latest.started && event.started-latest.started<std::chrono::milliseconds(40) &&
            latest.length+event.length<latest.bytes.size()) {
            const std::string_view prev(latest.bytes.data(),latest.length);
            const std::string_view next(event.bytes.data(),event.length);
            if (prev.starts_with("「") && prev.find("」")==prev.npos && !next.starts_with("「")) {
                std::memcpy(latest.bytes.data()+latest.length,event.bytes.data(),event.length);
                latest.length+=event.length;
                latest.id=event.id;
                if (auto_layout) recent[latest.paragraph%recent.size()]=latest;
                return;
            }
        }
        last_thread=thread;
        event.paragraph=latest.paragraph+1;
        if (!event.paragraph) ++event.paragraph;
        if (auto_layout || event.channel==Channel::tsuki) recent[event.paragraph%recent.size()]=event;
        latest=event;
    }
public:
    bool current(uint32_t id) {
        std::lock_guard guard(lock);
        return latest.id==id;
    }
    bool receive(HookEvent &event,History *history=nullptr) {
        std::lock_guard guard(lock);
        if (pending.length && std::chrono::steady_clock::now()-pending.started>=gap) flush_locked();
        if (event.id==latest.id) return false;
        event=latest;
        if (history) *history=recent;
        return true;
    }
};
inline HookMailbox &hook_mailbox() {
    static HookMailbox box;
    return box;
}

// Look for several short, high-contrast strokes on adjacent scanlines.
// The background estimate comes from the first F8 rectangle, not the
// composited frame. This is a visibility guard, not recognition.
inline bool dialogue_visible(const uint32_t *frame,unsigned width,unsigned height,
                             int x,int y,int w,int h,int rgb) {
    if (!frame || !width || !height || w<32 || h<24 || w>960 || h>544 ||
        x<0 || y<0 || x>960-w || y>544-h) return false;
    auto luma=[](uint32_t p) { return int(((p&255)+2*((p>>8)&255)+((p>>16)&255))/4); };
    const int bg=luma(rgb);
    int rows=0, background=0,total=0;
    for (int j=y+2;j<y+h-2;j+=2) {
        const auto row=frame+size_t(j*height/544)*width;
        int strokes=0,edge=-10,last=0;
        for (int i=x+2;i<x+w-2;++i) {
            int v=luma(row[i*width/960]);
            background+=std::abs(v-bg)<58;
            ++total;
            if (std::abs(v-last)>64) {
                if (i-edge<=5) ++strokes;
                edge=i;
            }
            last=v;
        }
        rows+=strokes>=4;
    }
    return rows>=3 && background*2>total;
}

// PCSG00696 v1.00: check that the pale lower panel and dark text are
// present. Fixed guest coordinates are independent of the user's F8 crop.
// Only a visibility test. No character recognition or frame export.
inline bool angelique_visible(const uint32_t *frame, unsigned width, unsigned height) {
    if (!frame || !width || !height) return false;
    unsigned light=0, ink=0, total=0;
    for (unsigned y=418;y<510;y+=2) {
        auto row=frame+size_t(y*height/544)*width;
        for (unsigned x=232;x<680;x+=2) {
            const auto pixel=row[x*width/960];
            unsigned v=((pixel&255)+2*((pixel>>8)&255)+((pixel>>16)&255))/4;
            light+=v>=188;
            ink+=y<448 && x<535 && v<150;
            ++total;
        }
    }
    return light*5>total*4 && ink>=12;
}
} // namespace lunavita
