// SPDX-License-Identifier: GPL-2.0-or-later
#define LUNAVITA_UNIVERSAL
#include "vita3k/overlay/include/overlay/lunavita_caption_options.h"
#include <cassert>
#include <sstream>
#include <vector>
#include "vita3k/renderer/src/lunavita_draws.h"

int main(int argc,char **argv) {
    using namespace lunavita;
    struct Item { int key; };
    std::vector<Item> stream;
    for (int i=0;i<36;++i) stream.push_back({i%18});
    assert(unique_draw_count(stream)==18);
    stream.back().key=92;
    assert(unique_draw_count(stream)==36);
    stream.pop_back();
    assert(unique_draw_count(stream)==35);
    assert(CaptionOptions::slider_wait(0)==0);
    assert(CaptionOptions::slider_wait(276)==50);
    assert(CaptionOptions::slider_wait(372)==110);
    assert(CaptionOptions::slider_wait(960)==200);
    for (auto bad: {"", "wait-ms -1", "wait-ms 201", "other 0"}) {
        std::istringstream input(bad);
        assert(CaptionOptions::read_wait(input)==110);
    }
    for (int i=0;i<=200;i+=5) {
        std::istringstream input("wait-ms "+std::to_string(i));
        assert(CaptionOptions::read_wait(input)==i);
    }
    Cover c;
    assert(!c.covers(c.x,c.y,20,20));
    c.mode=1;
    assert(c.covers(c.x-10,c.y-10,11,11));
    assert(!c.covers(c.x-10,c.y-10,10,10));
    assert(!c.covers(100,120,500,100));
    c.mode=2;
    assert(c.covers(10,10,2,2));

    CoverDrag drag;
    drag.begin(c,c.x+30,c.y+30);
    auto moved=drag.update(-300,600);
    assert(moved.x==0 && moved.y==544-c.h);
    assert(moved.w==c.w && moved.h==c.h);
    drag.begin(c,c.x,c.y);
    auto bigger=drag.update(-10,-10);
    assert(bigger.x==0 && bigger.y==0);
    assert(bigger.w==c.w+c.x && bigger.h==c.h+c.y);
    drag.begin(c,c.x+c.w,c.y+c.h);
    auto smaller=drag.update(0,0);
    assert(smaller.w==Cover::min_w && smaller.h==Cover::min_h);
    drag.begin(c,c.x,c.y+50);
    auto edge=drag.update(c.x-25,c.y-35);
    assert(edge.w==c.w+25 && edge.x==c.x-25 && edge.h==c.h);
    drag.begin(c,800,320);
    auto box=drag.update(140,220);
    assert(box.x==140 && box.y==220 && box.w==660 && box.h==100);
    assert(drag.update(801,318).x==c.x);
    std::stringstream saved;
    box.rgb=0x102030;
    box.save(saved);
    Cover restored;
    restored.load(saved);
    assert(restored.rgb==box.rgb && restored.mode==2 && restored.w==660);
    for (auto bad: {"", "cover-v1 3 0 0 0 120 30", "cover-v1 2 16777216 0 0 128 128",
                    "cover-v1 2 0 950 0 100 80", "cover-v1 1 0 0 0 0 -1"}) {
        std::istringstream in(bad);
        Cover defaults;
        defaults.load(in);
        assert(defaults.mode==0);
    }
    // Optional fresh-process check using a real or synthetic game settings folder.
    if (argc==2) {
        const auto dir=std::filesystem::absolute(argv[1]);
        _wputenv_s(L"LUNAVITA_SUBTITLES",dir.c_str());
        const auto &opts=caption_options();
        assert(opts.enabled);
        auto control=opts.cover.read();
        std::ifstream config(dir/"settings.txt");
        std::string first,second;
        std::getline(config,first);
        std::getline(config,second);
        std::ostringstream persisted;
        control.box.save(persisted);
        assert(second+"\n"==persisted.str());
        assert(opts.wait_ms.load()==CaptionOptions::read_wait(config));
        assert(!control.picking && !control.edit && !control.hidden);
    }
}
