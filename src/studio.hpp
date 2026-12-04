#pragma once
#include <windows.h>

#include <array>
#include <vector>

#include "core.h"

class Studio {
    struct Item {
        int id;
        RECT rect;
    };
    std::vector<Item> items;
    HWND window{};
    SIZE base{}, minimum{};
    HFONT title{}, brand{}, small{}, strong{}, editor{};
    HBRUSH paper{}, rail{}, white{}, mint{};
    std::array<float, 64> waveform{};
    bool has_audio = false;
    RECT units(int x, int y, int w, int h) const;

   public:
    Studio() = default;
    ~Studio();
    void init(HWND window);
    void layout();
    void min_size(MINMAXINFO& info) const;
    void draw(HDC dc) const;
    void button(const DRAWITEMSTRUCT& item) const;
    HBRUSH color(HDC dc, HWND child) const;
    void preview(em_core* core, const em_state& state);
};
