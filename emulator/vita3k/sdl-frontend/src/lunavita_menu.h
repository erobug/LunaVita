// SPDX-License-Identifier: GPL-2.0-or-later
#pragma once
#include "../../overlay/include/overlay/lunavita_panel.h"
#include <app/session_controller.h>
#include <SDL3/SDL.h>

namespace lunavita {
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
        dragging = false;
        wait_release = true;
    }

    void edit_caption(const SDL_Event &event, SDL_Window *window) {
        if (wait_release) return;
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
            if (y>=58 && y<=102) {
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
