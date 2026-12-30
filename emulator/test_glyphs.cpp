// Synthetic geometry. No emulator headers or game assets.
#include "vita3k/renderer/src/lunavita_page.h"
#include "vita3k/renderer/src/lunavita_auto.h"
#include <cassert>
#include <limits>

int main() {
    using namespace lunavita::glyphs;
    Sheet s{123,1024,1024,0,true};
    float m[64]{};
    m[0]=1.f/480; m[5]=-1.f/272; m[15]=1;
    m[12]=-0.6f; m[13]=-0.6f;
    assert(layout(20,s,m)==Layout::translated);
    assert(layout(24,s,m)==Layout::unknown);
    Region a{180,430,660,110};
    Glyph g;
    constexpr float d=24.f/1024;
    float verts[]={0,0,0,0,0, 0,24,0,0,d, 24,0,0,d,0, 24,24,0,d,d};
    assert(quad(g,Layout::translated,a,s,m,verts,5));
    assert(g.x==192 && g.y==447);
    assert(!quad(g,Layout::translated,{0,0,960,400},s,m,verts,5));
    verts[3]=std::numeric_limits<float>::quiet_NaN();
    assert(!quad(g,Layout::translated,a,s,m,verts,5));
    verts[3]=0;
    verts[15]+=14;
    assert(!quad(g,Layout::translated,a,s,m,verts,5));
    s.mono=false;
    assert(layout(20,s,m)==Layout::unknown);
    assert(layout(20,s,m,true)==Layout::paletted);
    constexpr float tiny=3.f/1024;
    float dot[]={0,0,0,0,0, 3,0,0,tiny,0, 3,3,0,tiny,tiny, 0,3,0,0,tiny};
    assert(quad(g,Layout::paletted,a,s,m,dot,5));
    assert(!quad(g,Layout::translated,a,s,m,dot,5));
    assert(layout(24,s,m)==Layout::clip);
    float clip[]={0,0,0,-.6f,-.6f,1, d,0,0,-.55f,-.6f,1,
                  0,d,0,-.6f,-.6f-24.f/272,1, d,d,0,-.55f,-.6f-24.f/272,1};
    assert(quad(g,Layout::clip,a,s,m,clip,6));
    uint16_t idx[]={0,1,2,1,2,3,4,5,6,4,6,7};
    assert(indices_ok(idx,2));
    idx[11]=8;
    assert(!indices_ok(idx,2));
    Tracker t;
    Lane l{Layout::clip,1,2,0,1024,1024};
    auto b=g; b.x+=24; b.u=80;
    auto c=g; c.x+=48;
    assert(!t.accept(l,g));
    for (auto letter:{g,b,c}) {
        t.frame.add(l,letter);
        letter.x+=2;
        t.frame.add(l,letter);
    }
    assert(!t.frame.matches({0,1,2}));
    assert(!t.frame.matches({0,1}));
    assert(t.frame.matches({0,1,0}));
    t.finish({0,1,0});
    assert(t.accept(l,g) && !t.accept(l,b));
    t.finish({0,1,0});
    assert(!t.accept(l,g));
    t.frame.add(l,g); t.frame.add(l,b);
    assert(!t.frame.matches({0,1})); // lacks outline evidence
    l.fp++;
    t.frame.add(l,b);
    assert(t.frame.mixed);
    t.frame.clear();
    for (auto tile:{g,b,c}) {
        t.frame.add(l,tile);
        tile.x-=5;
        t.frame.add(l,tile);
    }
    assert(t.frame.matches({0,1,0}) && t.frame.letters.size()==3);
    t.frame.clear();
    l.layout=Layout::pixel;
    for (auto tile:{g,c,b}) {
        t.frame.add(l,tile);
        t.frame.add(l,tile);
    }
    // Texture order differs from reading order.
    assert(t.frame.matches({0,1,0}));
    assert(!t.frame.matches({0,0,2}));
    t.frame.add(l,{0,422,445,1,1});
    assert(t.frame.letters.size()==3);

    // A shared batch starts with the last name character. Preserve the
    // original indices for that pair and suppress only the dialogue suffix.
    Region box{169,430,731,102};
    Pair line[]={{{1,180,401,22,0},21,23},{{2,170,434,0,0},24,26},
                 {{3,190,434,0,0},24,26},{{2,211,434,0,0},24,26},
                 {{4,231,434,0,0},24,26}};
    Page page;
    assert(page.draw(line,4,true).count==4);
    page.finish(7,{0,1,0,3},U"字幕",box,false);
    assert(page.visible.empty());
    auto slice=page.draw(line,5,true);
    assert(slice.start==0 && slice.count==1);
    page.finish(7,{0,1,0,3},U"字幕",box,false);
    assert(page.visible.size()==1 && page.complete);
    assert(page.draw(line,5,false).count==5);
    page.finish(0,{},U"",box,true);
    assert(page.visible.empty() && page.locked.empty());

    Pair body[]={{{1,115,35,0,1},24,26},{{2,136,35,0,1},24,26},
                 {{3,136,24,0,1},14,15},{{4,115,81,0,1},24,26},
                 {{5,136,81,0,1},24,26}};
    page.draw(body,3,true);
    page.finish(8,{0,1},U"第一段",box,false);
    body[0].tile.y++;
    slice=page.draw(body,5,false);
    assert(slice.start==3 && slice.count==2);
    page.finish(0,{},U"",box,true);
    assert(page.visible.size()==1 && page.visible[0].id==8);
    page.draw(body,5,true);
    page.finish(9,{0,1},U"第二段",box,false);
    assert(!page.draw(body,5,true).count);
    page.finish(9,{0,1},U"第二段",box,false);
    assert(page.visible.size()==2 && page.complete);
    body[0].tile.u=20;
    assert(page.draw(body,3,false).count==3);
    page.finish(0,{},U"",box,true);
    assert(page.visible.empty() && page.locked.empty());

    // A moving ruby can be inserted after the first three base glyphs
    // have already armed a prefix. It must not consume a pattern entry.
    Pair opening[]={body[0],body[1],{{8,156,35,0,1},24,26}};
    Pair typed[]={body[0],body[1],body[2],opening[2],{{9,177,35,0,1},24,26}};
    page.draw(opening,3,true);
    page.finish(11,{0,1,2,3},U"读音",box,false);
    assert(page.draw(typed,5,true).count==0);
    page.finish(11,{0,1,2,3},U"读音",box,false);
    assert(page.visible.size()==1 && page.complete && page.hidden==10);

    // A custom region cutting off the end of a long line cannot arm
    // early suppression for the part that fits.
    Page narrow;
    narrow.draw(line,4,true);
    narrow.finish(12,{0,1,0,3,4,5},U"测试",{169,430,72,102},false);
    assert(narrow.locked.empty());

    // Both paragraphs arrived between frames. The previous translation
    // survives even if the newest paragraph has no translation.
    for (bool translated:{false,true}) {
        Page skip;
        for (int i=0;i<3;++i) {
            skip.draw(body,5,true);
            skip.finish(23,{0,1},translated?U"末段":U"",box,false,{{U"前段",{0,1}}});
        }
        assert(skip.visible.size()==(translated?2:1) && skip.visible.front().text==U"前段");
        if (translated) assert(skip.visible.back().text==U"末段");
        skip.finish(0,{},U"",box,true);
        assert(skip.visible.empty() && skip.locked.empty());
    }
    // A previous online request finishes after the current paragraph has
    // already been translated locally, without a new hook event.
    Page delayed;
    for (int i=0;i<3;++i) {
        delayed.draw(body,5,true);
        delayed.finish(23,{0,1},U"末段",box,false,{{U"",{0,1}}});
    }
    assert(delayed.visible.size()==1 && delayed.visible.front().text==U"末段");
    for (int i=0;i<3;++i) {
        delayed.draw(body,5,true);
        delayed.finish(23,{0,1},U"末段",box,false,{{U"前段",{0,1}}});
    }
    assert(delayed.visible.size()==2 && delayed.visible.front().text==U"前段");
    assert(delayed.visible.back().text==U"末段" && delayed.locked.size()==2);
    Page mismatch;
    for (int i=0;i<3;++i) {
        mismatch.draw(body,5,true);
        mismatch.finish(24,{0,1},U"末段",box,false,{{U"错段",{0,0}}});
    }
    assert(mismatch.visible.size()==1 && mismatch.visible.front().text==U"末段");

    // No outline pass. A static label with the same pattern must not arm
    // suppression. Only a growing text batch can become the target.
    for (int y:{100,370}) {
        Automatic d;
        Lane face{Layout::paletted,11,22,0,512,512};
        Automatic::Source src{U"译文",{0,1,2,1,4},{}};
        Glyph line[]={{1,90,y,0,0,20,22},{1,115,y,32,0,22,22},{1,148,y,64,0,3,3},
                      {1,164,y,32,0,22,22},{1,189,y,96,0,20,22}};
        Glyph name[]={{1,94,y-41,0,0,20,22},{1,118,y-41,32,0,22,22}};
        for (int i=0;i<3;++i) {
            assert(d.draw(face,line,5,true).count==5);
            d.finish(2,src,{},false);
            assert(d.targets.empty());
        }
        for (unsigned i:{2u,3u}) {
            assert(d.draw(face,line,i,true).count==i);
            assert(d.draw(face,name,2,true).count==2);
            d.finish(2,src,{},false);
        }
        assert(d.targets.size()==1);
        line[3].u=128;
        assert(d.draw(face,line,4,true).count==4);
        line[3].u=32;
        d.clear_frame();
        for (int i=0;i<3;++i) {
            assert(!d.draw(face,line,5,true).count);
            assert(d.draw(face,name,2,true).count==2);
            d.finish(2,src,{},false);
            assert(d.visible.size()==1);
            if (i) assert(d.complete && d.hidden==5 && d.letters==5);
        }
        assert(d.draw(face,line,5,false).count==5);
        d.finish(0,{},{},true);
        assert(d.visible.empty());
    }
    // A slow translator arrives after the last tile. Pending source patterns
    // can establish motion but must leave every original glyph untouched.
    for (int changed:{0,1,2,3}) {
        Automatic d;
        Lane face{Layout::paletted,11,22,0,512,512};
        Automatic::Source src{U"",{0,1,2,1},{}};
        Glyph line[]={{1,90,400,0,0,20,22},{1,115,400,32,0,22,22},
                      {1,140,400,64,0,20,22},{1,165,400,32,0,22,22}};
        for (unsigned n:{2u,3u,4u,4u,4u}) {
            assert(d.draw(face,line,n,true).count==n);
            d.finish(2,src,{},false);
            assert(d.targets.empty() && d.visible.empty());
        }
        if (changed==1) line[2].u=96;
        if (changed==2) d.finish(0,{}, {},true);
        src.text=U"新译文";
        assert(d.draw(face,line,4,true).count==4);
        d.finish(changed==3?3:2,src,{},false);
        assert(d.draw(face,line,4,true).count==(changed?4:0));
    }
    // Translate the same three tiles at unrelated screen positions.
    // A nearby speaker label belongs to the same texture and must survive.
    for (int y:{68,253,421}) {
        Lane face{Layout::paired,42,21,0,1024,1024};
        Automatic d;
        Glyph run[]={{11,70,y-30,1,1,18,18},{11,88,y-30,2,1,18,18},
                     {12,49,y,1,1,22,22},{12,73,y,2,1,22,22},{12,97,y,1,1,22,22}};
        Automatic::Source line{U"字幕",{0,1,0},{}};
        assert(d.draw(face,run,5,true).count==5);
        d.finish(6,line,{},false);
        assert(d.targets.empty());
        assert(d.draw(face,run,5,true).count==5);
        d.finish(6,line,{},false);
        assert(d.targets.size()==1 && d.visible.empty());
        auto kept=d.draw(face,run,5,true);
        assert(!kept.start && kept.count==2);
        d.finish(6,line,{},false);
        assert(d.visible.size()==1 && d.complete && d.hidden==6);
        assert(d.visible[0].y==y-13 && d.visible[0].x==47);
        for (auto &g:run) ++g.y;
        for (int i=0;i<2;++i) {
            assert(d.draw(face,run,5,true).count==2);
            d.finish(6,line,{},false);
            assert(d.complete && d.visible.size()==1);
        }
        d.finish(0,{}, {},true);
        assert(d.visible.empty() && d.targets.empty());
        // Two matching regions are ambiguous.
        d.draw(face,run+2,3,true);
        for (auto &g:run) g.y+=70;
        d.draw(face,run+2,3,true);
        d.finish(7,line,{},false);
        d.draw(face,run+2,3,true);
        for (auto &g:run) g.y-=70;
        d.draw(face,run+2,3,true);
        d.finish(7,line,{},false);
        assert(d.targets.empty());
    }
    {
        Automatic d;
        Lane face{Layout::paired,3,4,0,256,256};
        Automatic::Source src{U"前缀",{0,1,2,1,4},{}};
        Glyph word[]={{1,120,92,2,1,20,23},{1,141,92,3,1,20,23},{1,162,92,4,1,20,23},
                      {1,183,92,3,1,20,23},{1,204,92,5,1,20,23}};
        d.draw(face,word,2,true);
        d.finish(2,src,{},false);
        assert(d.targets.empty());
        d.draw(face,word,3,true);
        d.finish(2,src,{},false);
        assert(d.targets.size()==1 && !d.targets[0].complete);
        assert(!d.draw(face,word,4,true).count);
        d.finish(2,src,{},false);
        assert(d.visible.size()==1 && !d.complete);
        assert(!d.draw(face,word,5,true).count);
        d.finish(2,src,{},false);
        assert(!d.draw(face,word,5,true).count);
        d.finish(2,src,{},false);
        assert(d.complete);
        // A missed reply must stop suppressing the text.
        assert(d.draw(face,word,5,false).count==5);
        d.finish(0,{}, {},false);
        assert(d.targets.empty() && d.visible.empty());
    }
}
