// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdint>
#include <filesystem>
#include <fstream>
#include <string>
#include <vector>

namespace lunavita {
// Values are in guest pixels, degrees clockwise from right, RGB and percent.
struct TextStyle {
    int edge=2, ink=0x0b101a, edge_alpha=90;
    int distance=2, angle=45, shade=0, opacity=0;
    int radius=5, light=0x75cbff, strength=0;
    bool operator==(const TextStyle &) const = default;
    bool enabled() const {return (edge && edge_alpha) || (opacity && distance) || (radius && strength);}
    bool load(std::istream &in) {
        std::string version,extra;
        TextStyle s;
        if (!(in>>version>>s.edge>>s.ink>>s.edge_alpha>>s.distance>>s.angle>>s.shade>>
                s.opacity>>s.radius>>s.light>>s.strength) || version!="effects-v1" || (in>>extra)) return false;
        auto ok=[](int x,int max){return x>=0 && x<=max;};
        if (!ok(s.edge,6) || !ok(s.ink,0xffffff) || !ok(s.edge_alpha,100) || !ok(s.distance,12)
            || !ok(s.angle,360) || !ok(s.shade,0xffffff) || !ok(s.opacity,100)
            || !ok(s.radius,12) || !ok(s.light,0xffffff) || !ok(s.strength,200)) return false;
        *this=s;
        return true;
    }
};
struct StyleWatch {
    TextStyle style;
    bool custom=false;
    std::filesystem::file_time_type stamp{};
    std::chrono::steady_clock::time_point next{};
    bool poll(const std::filesystem::path &dir) {
        auto now=std::chrono::steady_clock::now();
        if (now<next || dir.empty()) return false;
        next=now+std::chrono::milliseconds(220);
        std::error_code ec;
        auto path=dir/"effects.txt";
        auto t=std::filesystem::last_write_time(path,ec);
        if (ec || (custom && t==stamp)) return false;
        std::ifstream in(path);
        if (!style.load(in)) return false;
        stamp=t;
        custom=true;
        return true;
    }
};

// Straight-alpha output, matching Vita3K image_view. Work on a tight region
// so a short caption does not blur a full 960x544 texture per character.
inline void composite_text(std::vector<uint8_t> &rgba,const std::vector<uint8_t> &mask,
    int w,int h,const TextStyle &s,float scale=1,bool native=false) {
    rgba.assign(size_t(w)*h*4,0);
    int edge=int(std::round(scale*s.edge)),blur=int(std::round(scale*s.radius));
    double a=s.angle*3.141592653589793/180;
    int dx=int(std::round(std::cos(a)*scale*s.distance)),dy=int(std::round(std::sin(a)*scale*s.distance));
    int pad=edge+std::max({s.strength?blur*2:0,std::abs(dx),std::abs(dy)})+1;
    int l=w,t=h,r=0,b=0;
    for (int y=0;y<h;++y) for (int x=0;x<w;++x) if (mask[y*w+x]) {
        l=std::min(l,x);t=std::min(t,y);r=std::max(r,x+1);b=std::max(b,y+1);
    }
    if (l>=r) return;
    l=std::max(0,l-pad);t=std::max(0,t-pad);r=std::min(w,r+pad);b=std::min(h,b+pad);
    int width=r-l,height=b-t;
    std::vector<uint8_t> src(width*height),work(src.size());
    for (int y=0;y<height;++y)
        std::copy_n(mask.data()+(t+y)*w+l,width,src.data()+y*width);
    // Separable dilation for the outline and two running box filters for glow.
    auto pass=[&](int rad,bool vertical,bool mean){
        const int n=vertical?height:width,rows=vertical?width:height,step=vertical?width:1;
        for(int j=0;j<rows;++j) {
            int off=vertical?j:j*width,sum=0;
            auto at=[&](int k){return k>=0 && k<n?int(src[off+k*step]):0;};
            if(mean) for(int i=0;i<rad;++i) sum+=at(i);
            for(int i=0;i<n;++i) {
                int v=0;
                if(mean) {sum+=at(i+rad)-at(i-rad-1);v=(sum+rad)/(2*rad+1);}
                else for(int k=std::max(0,i-rad);k<std::min(n,i+rad+1);++k)
                    v=std::max(v,at(k));
                work[off+i*step]=uint8_t(v);
            }
        }
        src.swap(work);
    };
    if(edge && s.edge_alpha) {pass(edge,false,false);pass(edge,true,false);}
    const auto border=src;
    if(blur && s.strength) {
        int rad=(blur+1)/2;
        for(int i=0;i<2;++i) {pass(rad,false,true);pass(rad,true,true);}
    }
    for (int y=0;y<height;++y) for(int x=0;x<width;++x) {
        int i=(y+t)*w+x+l,k=y*width+x;
        auto p=rgba.data()+4*i;
        int fill=mask[i];
        auto over=[&](int color,int alpha) {
            if(!alpha) return;
            int behind=(p[3]*(255-alpha)+127)/255;
            for(int c=0;c<3;++c)
                p[c]=uint8_t((((color>>(16-8*c))&255)*alpha+p[c]*behind)/(alpha+behind));
            p[3]=uint8_t(alpha+behind);
        };
        if (s.opacity && s.distance && x>=dx && x-dx<width && y>=dy && y-dy<height)
            over(s.shade,border[(y-dy)*width+x-dx]*s.opacity/100);
        if (blur && s.strength) over(s.light,std::min(255,src[k]*s.strength/100));
        if (edge) over(s.ink,border[k]*s.edge_alpha/100);
        if (native) p[3]=uint8_t(p[3]*(255-fill)/255);
        else over(0xffffff,fill);
    }
}
} // namespace lunavita
