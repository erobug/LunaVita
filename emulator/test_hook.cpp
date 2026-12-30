// Synthetic input, no emulator or game data required.
#include "vita3k/cpu/src/lunavita_hook.h"
#include <cassert>
#include <vector>

int main() {
    using namespace lunavita;
    assert(!find_rule("PCSG01183",0x81087d1a));
    assert(!find_rule("PCSG00696",0x8008bd1a));
    assert(find_rule("PCSG00696",0x81087d1a)->reg==1);
    assert(find_rule("PCSG00614",0x8100e90a)->channel==Channel::qr);
    assert(find_rule("PCSG00648",0x81026efa)->reg==2);
    assert(find_rule("PCSG00829",0x81005722)->channel==Channel::kenka);
    assert(find_rule("PCSG00829",0x810046c0)->channel==Channel::kenka_alt);
    assert(find_rule("PCSG00459",0x8100633c)->reg==3);
    assert(find_rule("PCSG00459",0x8108accc)->reg==1);
    for (const auto &r:rules) {
        const auto *selected=find_rule(r.title,r.pc+0xffc000);
        assert(selected && selected->reg==r.reg && selected->channel==r.channel);
    }
    for (const auto &r:configured_rules("3")) assert(r.reg==3);
    for (auto bad:{"4","-1","10",""}) assert(configured_rules(bad)[1].reg==rules[1].reg);
    Trial pair("2164260864 1024 2 2164260864 2 4 2164260964 0 7");
    assert(pair.valid && pair.count==2);
    assert(!wide_channel(pair.sites[0].channel) && wide_channel(pair.sites[1].channel));
    assert(!Trial("2164260864 1024 1 2164260864 4 1").valid);
    assert(!Trial("2164260864 1024 1 2164260864 1 9").valid);
    assert(!Trial("2164260864 1024 1 2164261886 2 0").valid);
    assert(!Trial("2164260864 1024 1 2164260865 2 0").valid);
    assert(!Trial("2164260864 1024 2 2164260864 0 1 2164260864 1 2").valid);
    assert(!Trial("2164260864 1024 1 2164260864 1 1 extra").valid);
    HookMailbox box(true);
    {
        HookMailbox skip;
        HookEvent posted,snapshot;
        HookMailbox::History recent{};
        posted.channel=Channel::tsuki;
        posted.length=1;
        for (int i=1;i<=32;i++) {
            posted.bytes[0]=char(i);
            skip.post(posted,1);
        }
        assert(skip.receive(snapshot,&recent) && snapshot.id==32);
        for (unsigned i=21;i<=32;i++)
            assert(recent[i%recent.size()].id==i && recent[i%recent.size()].bytes[0]==char(i));
        assert(!skip.receive(snapshot,&recent));
    }
    HookEvent push, read;
    const char wide[]={'A',0,0,0x30,0,0};
    assert(read_wide(push,[&](char *dst,unsigned off) {
        assert(off<=4);
        std::memcpy(dst,wide+off,2);
        return true;
    })==4);
    assert(!read_wide(push,[](char *,unsigned){return false;}));
    assert(!read_wide(push,[](char *p,unsigned){p[0]='a';p[1]=0;return true;}));
    assert(!flowers_line(push));
    push.bytes[0]=char(0x82);
    push.length=1;
    assert(!flowers_line(push));
    push.bytes[1]=char(0xa0);
    push.length=2;
    assert(flowers_line(push));
    assert(!box.receive(read));
    for (unsigned i=0;i<10000;++i) {
        push.bytes[0]=char(i%100);
        push.length=1;
        box.post(push,1);
    }
    assert(box.receive(read) && read.id==10000 && read.bytes[0]==99);
    assert(!box.receive(read));
    push.length=0;
    box.post(push,1);
    assert(box.receive(read) && !read.length);
    auto post=[&](std::string_view s,int thread=1,int ms=0) {
        HookEvent e;
        e.channel=Channel::qr;
        e.started+=std::chrono::milliseconds(ms);
        e.length=uint32_t(s.size());
        std::memcpy(e.bytes.data(),s.data(),s.size());
        box.post(e,thread);
        assert(box.receive(read));
        return std::string_view(read.bytes.data(),read.length);
    };
    post("前段");
    post("「"); post("青空");
    const auto fragment=read.id;
    assert(post("」")=="「青空」");
    assert(!box.current(fragment));
    const auto merged=read.id;
    HookMailbox::History history{};
    HookEvent snapshot=read;
    assert(post("次")=="次");
    assert(box.receive(snapshot,&history));
    const auto &prior=history[(snapshot.paragraph-1)%history.size()];
    const auto &earlier=history[(snapshot.paragraph-2)%history.size()];
    assert(prior.id==merged && prior.paragraph==snapshot.paragraph-1);
    assert(std::string_view(prior.bytes.data(),prior.length)=="「青空」");
    assert(earlier.paragraph==snapshot.paragraph-2);
    assert(std::string_view(earlier.bytes.data(),earlier.length)=="前段");
    post("「"); assert(post("雨",2)=="雨");
    post("「"); assert(post("風",1,50)=="風");
    post("「"); assert(post("「次」")=="「次」");
    std::vector<uint32_t> frame(960*544,0);
    assert(!angelique_visible(frame.data(),960,544));
    for (unsigned y=417;y<513;++y)
        for (unsigned x=230;x<700;++x) frame[960*y+x]=0xf4f4f4;
    assert(!angelique_visible(frame.data(),960,544));
    for (unsigned x=240;x<330;x+=2) frame[960*430+x]=0x402020;
    assert(angelique_visible(frame.data(),960,544));
    assert(!angelique_visible(nullptr,0,0));
    const auto visible=[&](unsigned color) {
        return dialogue_visible(frame.data(),960,544,180,430,680,110,color);
    };
    std::fill(frame.begin(),frame.end(),0xd5a869);
    assert(!visible(0xd5a869));
    for (int j=440;j<459;++j)
        for (int i=190;i<220;i+=4) frame[960*j+i]=0;
    assert(visible(0xd5a869));
    assert(!visible(0));
    assert(!dialogue_visible(frame.data(),960,544,920,450,100,110,0));
    std::fill(frame.begin(),frame.end(),0);
    assert(!visible(0xd5a869));
}
