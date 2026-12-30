// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "../../overlay/include/overlay/lunavita_panel.h"
#include <app/session_controller.h>
#include <SDL3/SDL.h>

namespace lunavita {
#ifdef LUNAVITA_UNIVERSAL
int sample_client(void *native,float u,float v);
#endif
class FontMenu {
    std::filesystem::path dir;
    std::vector<std::string> ids;
    std::shared_ptr<FontPanel> panel;
    app::AppSessionController &session;
    ::overlay::display_manager *manager;
    int saved_index = 0;
    bool wait_release = false;
    static constexpr int page_size = 7;
    CaptionOptions::Values initial{};
    bool dragging = false;
    float last_x = 0, last_y = 0;
    void effects_window() {
        const char *python=SDL_getenv("LUNAVITA_PANEL_PY"), *app=SDL_getenv("LUNAVITA_PANEL_APP");
        const char *title=SDL_getenv("LUNAVITA_PANEL_GAME"), *mode=SDL_getenv("LUNAVITA_PANEL_MODE");
        if (!python || !app || !title || !mode) return;
        const char *argv[]={python,"-B","-X","utf8",app,"--editor",title,mode,nullptr};
        if (auto process=SDL_CreateProcess(argv,false)) {
            SDL_DestroyProcess(process);
            // Return to live rendering so the colour picker sees the game.
            if (caption_options().enabled) finish_caption(true);
            else toggle();
        } else SDL_Log("LunaVita: %s",SDL_GetError());
    }
#ifdef LUNAVITA_UNIVERSAL
    Cover saved_cover;
    CoverDrag cover_drag;
    int saved_wait=CaptionOptions::default_wait;
    bool sliding=false;

    void set_wait(int value) {
        caption_options().wait_ms=value;
        panel->notice=0;
        panel->refresh();
    }

    void set_cover(CoverView view) {
        caption_options().cover.apply(view);
        panel->refresh();
    }

    bool cover_input(const SDL_Event &e,SDL_Window *window) {
        if (std::getenv("LUNAVITA_AUTO_LAYOUT")) return false;
        auto view=caption_options().cover.read();
        auto &box=view.box;
        if (e.type==SDL_EVENT_KEY_DOWN) {
            auto key=e.key.scancode;
            if (view.picking) {
                if (key==SDL_SCANCODE_ESCAPE) {
                    view.picking=view.failed=false;
                    set_cover(view);
                }
                return true;
            }
            if (!view.edit) return false;
            const int step=(e.key.mod&SDL_KMOD_SHIFT)?10:1;
            switch (key) {
            case SDL_SCANCODE_TAB: if (!e.key.repeat) view.hidden=!view.hidden; break;
            case SDL_SCANCODE_LEFT: box.move(-step,0); break;
            case SDL_SCANCODE_RIGHT: box.move(step,0); break;
            case SDL_SCANCODE_UP: box.move(0,-step); break;
            case SDL_SCANCODE_DOWN: box.move(0,step); break;
            default: return false;
            }
            set_cover(view);
            return true;
        }
        bool motion=e.type==SDL_EVENT_MOUSE_MOTION;
        bool up=e.type==SDL_EVENT_MOUSE_BUTTON_UP;
        if (!motion && !up && e.type!=SDL_EVENT_MOUSE_BUTTON_DOWN) return view.picking;
        if (!motion && e.button.button!=SDL_BUTTON_LEFT) return view.picking;
        int w,h;
        if (!SDL_GetWindowSize(window,&w,&h) || w<=0 || h<=0) return true;
        float px=motion?e.motion.x:e.button.x,py=motion?e.motion.y:e.button.y;
        float scale=std::min(w/960.f,h/544.f);
        int x=int(std::lround((px-w/2.f)/scale+480)),y=int(std::lround((py-h/2.f)/scale+272));
        if (motion || up) {
            if (sliding) {
                if (up || (e.motion.state&SDL_BUTTON_LMASK))
                    set_wait(CaptionOptions::slider_wait(x));
                if (up || !(e.motion.state&SDL_BUTTON_LMASK)) sliding=false;
                return true;
            }
            if (!cover_drag.op) return view.picking;
            if (up || (e.motion.state&SDL_BUTTON_LMASK)) {
                box=cover_drag.update(x,y);
                set_cover(view);
            }
            if (up || !(e.motion.state&SDL_BUTTON_LMASK)) cover_drag.op=0;
            return true;
        }
        if (x<0 || x>=960 || y<0 || y>=544) return true;
        if (view.picking) {
            if (x>=240 && x<720 && y>=10 && y<54) {
                view.picking=view.failed=false;
            } else {
                void *native=SDL_GetPointerProperty(SDL_GetWindowProperties(window),SDL_PROP_WINDOW_WIN32_HWND_POINTER,nullptr);
                int color=sample_client(native,px/w,py/h);
                view.failed=color<0;
                if (!view.failed) {
                    box.rgb=color;
                    if (!box.mode) { box.mode=1; view.edit=true; }
                    view.picking=false;
                }
            }
            set_cover(view);
            return true;
        }
        if (!view.edit && x>=80 && x<880 && y>=248 && y<302) {
            if (x>=184 && x<=528) {
                sliding=true;
                set_wait(CaptionOptions::slider_wait(x));
            } else if (x>=620 && x<=694) set_wait(0);
            else if (x>=702 && x<=776) set_wait(50);
            else if (x>=784 && x<=858) set_wait(CaptionOptions::default_wait);
            return true;
        }
        if (!view.hidden && x>=80 && x<880 && y>=158 && y<246) {
            if (y<166 || y>204) return true;
            if (x>=160 && x<=212) { box.mode=0; view.edit=false; }
            else if (x>=220 && x<=304) { box.mode=1; view.edit=true; }
            else if (x>=312 && x<=392) { box.mode=2; view.edit=true; }
            else if (x>=410 && x<=506) { view.picking=true; view.failed=false; }
            else if (x>=516 && x<=620) {
                if (!box.mode) box.mode=1;
                view.edit=!view.edit;
            } else if (x>=630 && x<=714) {
                int mode=box.mode;
                box=Cover{};
                box.mode=mode;
            }
            dragging=false;
            cover_drag.op=0;
            set_cover(view);
            return true;
        }
        if (view.edit && (view.hidden || y>156 || x<80 || x>=880)) {
            cover_drag.begin(box,x,y);
            return true;
        }
        return false;
    }
#endif

    void adjust(int dx, int dy, int scale = 0, int font = 0, bool reset = false) {
        auto &o = caption_options();
        auto v = o.read();
        if (reset) {
            v.size = 24;
            if (o.dialogue) v.x = v.y = 0;
            else v.nx = v.ny = 0;
        }
        (o.dialogue ? v.x : v.nx) += dx;
        (o.dialogue ? v.y : v.ny) += dy;
        v.font = (v.font + font + o.count) % o.count;
        v.size += scale;
        o.apply(v);
        panel->notice = 0;
        panel->refresh();
    }

    void finish_caption(bool save) {
        auto &o = caption_options();
        if (save) {
            auto v = o.read();
            auto tmp = dir / "settings.tmp";
            std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
            out << ids.at(v.font) << ' ' << v.size << ' ' << v.x << ' ' << v.y << ' ' << v.nx << ' ' << v.ny << '\n';
#ifdef LUNAVITA_UNIVERSAL
            o.cover.read().box.save(out);
            out<<"wait-ms "<<o.wait_ms.load()<<'\n';
#endif
            out.close();
            std::error_code ec;
            if (out)
                std::filesystem::rename(tmp,dir / "settings.txt",ec);
            if (!out || ec) {
                panel->notice = -1;
                panel->refresh();
                return;
            }
        } else {
            o.apply(initial);
        }
#ifdef LUNAVITA_UNIVERSAL
        o.cover.apply(CoverView{save ? o.cover.read().box : saved_cover});
        cover_drag.op=0;
        if (!save) o.wait_ms=saved_wait;
        sliding=false;
#endif
        dragging = false;
        wait_release = true;
    }

    void edit_caption(const SDL_Event &event, SDL_Window *window) {
        if (wait_release) return;
#ifdef LUNAVITA_UNIVERSAL
        if (cover_input(event,window)) return;
#endif
        if (event.type == SDL_EVENT_KEY_DOWN) {
            const int step = (event.key.mod & SDL_KMOD_SHIFT) ? 10 : 1;
            switch (event.key.scancode) {
            case SDL_SCANCODE_UP: adjust(0,-step); break;
            case SDL_SCANCODE_DOWN: adjust(0,step); break;
            case SDL_SCANCODE_LEFT: adjust(-step,0); break;
            case SDL_SCANCODE_RIGHT: adjust(step,0); break;
            case SDL_SCANCODE_PAGEUP: adjust(0,0,0,-1); break;
            case SDL_SCANCODE_PAGEDOWN: adjust(0,0,0,1); break;
            case SDL_SCANCODE_MINUS: case SDL_SCANCODE_KP_MINUS: adjust(0,0,-1); break;
            case SDL_SCANCODE_EQUALS: case SDL_SCANCODE_KP_PLUS: adjust(0,0,1); break;
            case SDL_SCANCODE_HOME: adjust(0,0,0,0,true); break;
            case SDL_SCANCODE_ESCAPE: finish_caption(false); break;
            case SDL_SCANCODE_RETURN: case SDL_SCANCODE_KP_ENTER: finish_caption(true); break;
            default: break;
            }
        } else if (event.type == SDL_EVENT_MOUSE_WHEEL) {
            if (event.wheel.y) adjust(0,0,event.wheel.y > 0 ? 1 : -1);
        } else if (event.type == SDL_EVENT_MOUSE_BUTTON_UP) {
            dragging = false;
        } else if (event.type == SDL_EVENT_MOUSE_BUTTON_DOWN || event.type == SDL_EVENT_MOUSE_MOTION) {
            int w=0,h=0;
            SDL_GetWindowSize(window,&w,&h);
            if (w<=0 || h<=0) return;
            const float scale = std::min(w/960.f,h/544.f);
            if (event.type == SDL_EVENT_MOUSE_MOTION) {
                if (dragging && (event.motion.state & SDL_BUTTON_LMASK)) {
                    const int dx = static_cast<int>((event.motion.x-last_x)/scale);
                    const int dy = static_cast<int>((event.motion.y-last_y)/scale);
                    if (dx || dy) {
                        last_x += dx*scale;
                        last_y += dy*scale;
                        adjust(dx,dy);
                    }
                }
                return;
            }
            if (event.button.button != SDL_BUTTON_LEFT) return;
            float x=(event.button.x-w/2.f)/scale+480, y=(event.button.y-h/2.f)/scale+272;
            if (x>=424 && x<=613 && y>=16 && y<=54) effects_window();
            else if (y>=58 && y<=102) {
                if (x>=100 && x<=138) adjust(0,0,0,-1);
                else if (x>=316 && x<=354) adjust(0,0,0,1);
                else if (x>=374 && x<=412) adjust(0,0,-1);
                else if (x>=478 && x<=516) adjust(0,0,1);
                else if (x>=535 && x<=573) adjust(-4,0);
                else if (x>=636 && x<=674) adjust(4,0);
                else if (x>=693 && x<=731) adjust(0,-4);
                else if (x>=817 && x<=855) adjust(0,4);
            } else if (x>=728 && x<=860 && y>=16 && y<=54) finish_caption(true);
            else if (x>=628 && x<=720 && y>=16 && y<=54) finish_caption(false);
            else if (x>=742 && x<=860 && y>=110 && y<=150) adjust(0,0,0,0,true);
            else if (y>156) {
                dragging = true;
                last_x = event.button.x;
                last_y = event.button.y;
            }
        }
    }

    void choose(int n) {
        const int count = static_cast<int>(ids.size());
        panel->selected = (n + count) % count;
        panel->notice = 0;
        panel->refresh();
    }

    void save() {
        auto index = panel->selected.load();
        auto tmp = dir / "choice.tmp";
        std::ofstream out(tmp, std::ios::binary | std::ios::trunc);
        out << ids[index] << '\n';
        out.close();
        std::error_code ec;
        if (out)
            std::filesystem::rename(tmp, dir / "choice", ec);
        if (!out || ec) {
            panel->notice = -1;
        } else {
            saved_index = index;
            panel->notice = 1;
        }
        panel->refresh();
    }

    void toggle() {
        if (is_open()) {
            if (caption_options().enabled) {
                finish_caption(true);
                return;
            }
            wait_release = true;
            return;
        }
        if (!panel) {
            try {
                panel = manager->create<FontPanel>(dir, ids.size());
            } catch (const std::exception &e) {
                SDL_Log("LunaVita menu: %s", e.what());
                return;
            }
        }
        if (session.is_paused())
            return;
        if (caption_options().enabled) {
            if (ids.size() != static_cast<size_t>(caption_options().count)) return;
            initial = caption_options().read();
#ifdef LUNAVITA_UNIVERSAL
            saved_cover=caption_options().cover.read().box;
            saved_wait=caption_options().wait_ms.load();
#endif
            caption_options().menu = true;
        }
        choose(saved_index);
        panel->visible = true;
        if (!session.set_pause_reason(app::AppSessionPauseReason::Menu, true)) {
            caption_options().menu = false;
            panel->visible = false;
            return;
        }
        panel->refresh();
    }

    void click(float x, float y) {
        const int index = panel->selected.load();
        if (x>=480 && x<=660 && y>=47 && y<=91) {effects_window();return;}
        if ((x >= 813 && x <= 865 && y >= 44 && y <= 95)
            || (x >= 584 && x < 710 && y >= 448 && y <= 492)) {
            toggle();
        } else if (x >= 721 && x <= 858 && y >= 448 && y <= 492) {
            save();
        } else if (x >= 102 && x <= 355 && y >= 140 && y < 427) {
            int row = (index / page_size) * page_size + static_cast<int>((y - 140) / 41);
            if (row < static_cast<int>(ids.size()))
                choose(row);
        } else if (ids.size() > page_size && y >= 98 && y < 140) {
            if (x >= 264 && x < 310)
                change_page(-1);
            else if (x >= 310 && x <= 355)
                change_page(1);
        }
    }

    void change_page(int delta) {
        int pages = (static_cast<int>(ids.size()) + page_size - 1) / page_size;
        choose(((panel->selected.load() / page_size + delta + pages) % pages) * page_size);
    }

public:
    FontMenu(app::AppSessionController &session, ::overlay::display_manager *manager)
        : session(session), manager(manager) {
#ifdef _WIN32
        const auto path = _wgetenv(L"LUNAVITA_MENU");
#else
        const auto path = std::getenv("LUNAVITA_MENU");
#endif
        if (!path || !*path || !manager)
            return;
        dir = path;
        std::ifstream in(dir / "items.txt");
        std::string id, selected;
        in >> selected;
        while (ids.size() < 28 && in >> id) {
            if (id == selected)
                saved_index = static_cast<int>(ids.size());
            ids.push_back(id);
        }
    }

    bool is_open() const { return panel && panel->visible.load(); }
    bool block_input() {
        if (wait_release && !(SDL_GetMouseState(nullptr, nullptr) & SDL_BUTTON_LMASK)) {
            const auto keys = SDL_GetKeyboardState(nullptr);
            if (!keys[SDL_SCANCODE_ESCAPE] && !keys[SDL_SCANCODE_F8] && !keys[SDL_SCANCODE_RETURN]) {
                session.set_pause_reason(app::AppSessionPauseReason::Menu, false);
                caption_options().menu = false;
                panel->visible = false;
                wait_release = false;
                if (panel->flip_request)
                    panel->flip_request();
            }
        }
        return is_open() || wait_release;
    }

    bool handle(const SDL_Event &event, SDL_Window *window) {
        if (ids.empty())
            return false;
        if (event.type == SDL_EVENT_KEY_DOWN && event.key.scancode == SDL_SCANCODE_F8) {
            if (!event.key.repeat)
                toggle();
            return true;
        }
        if (!is_open())
            return false;
        if (caption_options().enabled && (event.type == SDL_EVENT_KEY_DOWN ||
                event.type == SDL_EVENT_MOUSE_MOTION || event.type == SDL_EVENT_MOUSE_WHEEL ||
                event.type == SDL_EVENT_MOUSE_BUTTON_DOWN || event.type == SDL_EVENT_MOUSE_BUTTON_UP ||
                event.type == SDL_EVENT_GAMEPAD_BUTTON_DOWN)) {
            edit_caption(event,window);
            return true;
        }
        int index = panel->selected.load();
        switch (event.type) {
        case SDL_EVENT_KEY_DOWN:
            switch (event.key.scancode) {
            case SDL_SCANCODE_ESCAPE: toggle(); break;
            case SDL_SCANCODE_UP: choose(index - 1); break;
            case SDL_SCANCODE_DOWN: choose(index + 1); break;
            case SDL_SCANCODE_HOME: choose(0); break;
            case SDL_SCANCODE_LEFT: change_page(-1); break;
            case SDL_SCANCODE_RIGHT: change_page(1); break;
            case SDL_SCANCODE_RETURN:
            case SDL_SCANCODE_KP_ENTER: if (!event.key.repeat) save(); break;
            default: break;
            }
            return true;
        case SDL_EVENT_MOUSE_WHEEL:
            if (event.wheel.y != 0)
                choose(index + (event.wheel.y > 0 ? -1 : 1));
            return true;
        case SDL_EVENT_MOUSE_BUTTON_DOWN: {
            int w = 0, h = 0;
            SDL_GetWindowSize(window, &w, &h);
            if (event.button.button == SDL_BUTTON_LEFT && w > 0 && h > 0) {
                float scale = std::min(w / 960.f, h / 544.f);
                click((event.button.x - w / 2.f) / scale + 480, (event.button.y - h / 2.f) / scale + 272);
            }
            return true;
        }
        case SDL_EVENT_GAMEPAD_BUTTON_DOWN:
            switch (event.gbutton.button) {
            case SDL_GAMEPAD_BUTTON_DPAD_UP: choose(index - 1); break;
            case SDL_GAMEPAD_BUTTON_DPAD_DOWN: choose(index + 1); break;
            case SDL_GAMEPAD_BUTTON_SOUTH: save(); break;
            case SDL_GAMEPAD_BUTTON_EAST: toggle(); break;
            default: break;
            }
            return true;
        case SDL_EVENT_FINGER_DOWN:
        case SDL_EVENT_FINGER_MOTION:
        case SDL_EVENT_FINGER_UP:
        case SDL_EVENT_TEXT_EDITING:
        case SDL_EVENT_TEXT_INPUT:
            return true;
        default: return false;
        }
    }
};
} // namespace lunavita
