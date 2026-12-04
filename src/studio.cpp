#include "studio.hpp"

#include <algorithm>
#include <cmath>
#include <commctrl.h>
#include <uxtheme.h>

#include "resource.h"

namespace {
constexpr COLORREF canvas = RGB(247, 246, 241), forest = RGB(26, 64, 54), ink = RGB(27, 49, 41),
                   muted = RGB(88, 111, 98), pale = RGB(230, 239, 228), cream = RGB(249, 250, 238),
                   gold = RGB(225, 193, 115), leaf = RGB(45, 104, 77), line = RGB(208, 217, 205);
void fill(HDC dc, RECT box, COLORREF color) {
    SetDCBrushColor(dc, color);
    FillRect(dc, &box, static_cast<HBRUSH>(GetStockObject(DC_BRUSH)));
}
void rounded(HDC dc, RECT box, int radius, COLORREF bg, COLORREF edge) {
    auto brush = SelectObject(dc, GetStockObject(DC_BRUSH));
    auto pen = SelectObject(dc, GetStockObject(DC_PEN));
    SetDCBrushColor(dc, bg);
    SetDCPenColor(dc, edge);
    RoundRect(dc, box.left, box.top, box.right, box.bottom, radius, radius);
    SelectObject(dc, pen);
    SelectObject(dc, brush);
}
HFONT font_from(LOGFONTW base, int percent, int weight) {
    base.lfHeight = MulDiv(base.lfHeight, percent, 100);
    base.lfWeight = weight;
    return CreateFontIndirectW(&base);
}
bool on_rail(int id) {
    return id == ID_BRAND || id == ID_VOICE_CAP || id == ID_VOICE_LABEL || id == ID_PROFILE ||
           id == ID_RATE_CAP || id == ID_NETWORK_CAP || id == ID_HTTP || id == ID_PORT_CAP;
}
}  // namespace
RECT Studio::units(int x, int y, int w, int h) const {
    RECT r{x, y, x + w, y + h};
    MapDialogRect(window, &r);
    return r;
}
void Studio::init(HWND h) {
    window = h;
    RECT r{};
    GetClientRect(h, &r);
    base = {r.right, r.bottom};
    GetWindowRect(h, &r);
    auto compact = units(0, 0, 432, 248);
    minimum = {r.right - r.left - base.cx + compact.right, r.bottom - r.top - base.cy + compact.bottom};
    paper = CreateSolidBrush(canvas);
    rail = CreateSolidBrush(forest);
    white = CreateSolidBrush(RGB(255, 255, 255));
    mint = CreateSolidBrush(pale);
    LOGFONTW lf{};
    GetObjectW(reinterpret_cast<HFONT>(SendMessageW(h, WM_GETFONT, 0, 0)), sizeof(lf), &lf);
    title = font_from(lf, 169, FW_BOLD);
    brand = font_from(lf, 126, FW_BOLD);
    small = font_from(lf, 94, FW_NORMAL);
    strong = font_from(lf, 110, FW_SEMIBOLD);
    editor = font_from(lf, 118, FW_NORMAL);
    for (auto child = GetWindow(h, GW_CHILD); child; child = GetWindow(child, GW_HWNDNEXT)) {
        auto id = GetDlgCtrlID(child);
        GetWindowRect(child, &r);
        MapWindowPoints(HWND_DESKTOP, h, reinterpret_cast<POINT*>(&r), 2);
        items.push_back({id, r});
        HFONT f = nullptr;
        if (id == ID_EDITOR_CAP)
            f = title;
        else if (id == ID_BRAND || id == ID_VOICE_LABEL)
            f = brand;
        else if (id == ID_TEXT)
            f = editor;
        else if (id == ID_AUDIO_CAP || id == ID_GENERATE)
            f = strong;
        else if (id == ID_COUNT || id == ID_VOICE_CAP || id == ID_NETWORK_CAP || id == ID_RATE_CAP)
            f = small;
        if (f) SendMessageW(child, WM_SETFONT, reinterpret_cast<WPARAM>(f), TRUE);
    }
    SendDlgItemMessageW(h, ID_TEXT, EM_SETMARGINS, EC_LEFTMARGIN | EC_RIGHTMARGIN, MAKELPARAM(3, 3));
    // The checkbox keeps native input/accessibility behavior. Classic rendering honors the rail colors.
    SetWindowTheme(GetDlgItem(h, ID_HTTP), L"", L"");
    MONITORINFO monitor{sizeof(monitor)};
    if (GetMonitorInfoW(MonitorFromWindow(h, MONITOR_DEFAULTTONEAREST), &monitor)) {
        RECT box;
        GetWindowRect(h, &box);
        const auto& area = monitor.rcWork;
        auto width = std::min(box.right - box.left, area.right - area.left);
        auto height = std::min(box.bottom - box.top, area.bottom - area.top);
        SetWindowPos(h, nullptr, area.left + (area.right - area.left - width) / 2,
                     area.top + (area.bottom - area.top - height) / 2, width, height,
                     SWP_NOZORDER | SWP_NOACTIVATE);
    }
    layout();
}
Studio::~Studio() {
    for (auto f : {title, brand, small, strong, editor})
        if (f) DeleteObject(f);
    for (auto b : {paper, rail, white, mint})
        if (b) DeleteObject(b);
}
void Studio::min_size(MINMAXINFO& info) const {
    if (minimum.cx) info.ptMinTrackSize = {minimum.cx, minimum.cy};
}
void Studio::layout() {
    if (!window) return;
    RECT client{};
    GetClientRect(window, &client);
    int dx = client.right - base.cx, dy = client.bottom - base.cy;
    for (auto& item : items) {
        auto r = item.rect;
        auto id = item.id;
        if (dy < 0 && (id == ID_VOICE_CAP || id == ID_VOICE_LABEL || id == ID_PROFILE))
            OffsetRect(&r, 0, dy / 4);
        if (dy < 0 && (id == ID_RATE_CAP || id == ID_SPEED)) OffsetRect(&r, 0, dy / 2);
        if (id == ID_TEXT) {
            r.right += dx;
            r.bottom += dy;
        }
        if (id == ID_COUNT || id == ID_STATUS) r.right += dx;
        if (id == ID_OPEN || id == ID_GENERATE || id == ID_CANCEL || id == ID_PLAY || id == ID_STOP ||
            id == ID_SAVE)
            OffsetRect(&r, dx, 0);
        if (id == ID_COUNT || id == ID_CANCEL || id == ID_GENERATE || id == ID_PROGRESS ||
            id == ID_AUDIO_CAP || id == ID_STATUS || id == ID_PLAY || id == ID_STOP || id == ID_SAVE ||
            id == ID_NETWORK_CAP || id == ID_HTTP || id == ID_PORT_CAP || id == ID_PORT)
            OffsetRect(&r, 0, dy);
        if (id == ID_SPEED) r.bottom = r.top + units(0, 0, 0, 106).bottom;
        MoveWindow(GetDlgItem(window, id), r.left, r.top, r.right - r.left, r.bottom - r.top, TRUE);
    }
    InvalidateRect(window, nullptr, TRUE);
}
HBRUSH Studio::color(HDC dc, HWND child) const {
    int id = GetDlgCtrlID(child);
    auto bg = canvas, fg = ink;
    HBRUSH b = paper;
    if (on_rail(id)) {
        bg = forest;
        b = rail;
        fg = (id == ID_BRAND || id == ID_VOICE_LABEL || id == ID_HTTP) ? cream : RGB(190, 214, 197);
    } else if (id == ID_TEXT || id == ID_PORT || id == ID_COUNT) {
        bg = RGB(255, 255, 255);
        b = white;
        fg = id == ID_COUNT ? muted : ink;
    } else if (id == ID_AUDIO_CAP || id == ID_STATUS) {
        bg = pale;
        b = mint;
        fg = id == ID_STATUS ? muted : ink;
    }
    SetBkColor(dc, bg);
    SetBkMode(dc, OPAQUE);
    SetTextColor(dc, fg);
    return b;
}
void Studio::preview(em_core* core, const em_state& state) {
    has_audio = state.bins != 0;
    waveform.fill(0);
    if (has_audio) {
        std::array<int16_t, 8192 * 2> peaks;
        auto n = em_waveform(core, state.take, state.stride, 0, 8192, peaks.data());
        for (int i = 0; i < n; ++i) {
            auto index = static_cast<size_t>(i) * waveform.size() / n;
            auto peak = std::max(-static_cast<float>(peaks[2 * i]),
                                 static_cast<float>(peaks[2 * i + 1])) / 32768.f;
            waveform[index] = std::max(waveform[index], std::sqrt(peak));
        }
    }
    if (window) InvalidateRect(window, nullptr, FALSE);
}
void Studio::draw(HDC dc) const {
    RECT client;
    GetClientRect(window, &client);
    auto dx = client.right - base.cx, dy = client.bottom - base.cy;
    fill(dc, client, canvas);
    auto sidebar = units(0, 0, 120, 310);
    sidebar.bottom = client.bottom;
    fill(dc, sidebar, forest);
    auto rule = units(14, 48, 92, 1);
    fill(dc, rule, RGB(58, 93, 78));
    rule = units(14, 218, 92, 1);
    OffsetRect(&rule, 0, dy);
    fill(dc, rule, RGB(58, 93, 78));
    // Audio mark in the sidebar, scaled using the dialog's font metrics.
    auto mark = units(13, 13, 21, 21);
    auto rad = units(0, 0, 7, 7).right;
    rounded(dc, mark, rad, gold, gold);
    const int lengths[]{5, 10, 15, 8, 4};
    for (int i = 0; i < 5; ++i) {
        int mid = (mark.top + mark.bottom) / 2, half = MulDiv(mark.bottom - mark.top, lengths[i], 44);
        int x = mark.left + (i + 1) * (mark.right - mark.left) / 6;
        RECT bar{x, mid - half, x + std::max(1L, (mark.right - mark.left) / 18), mid + half};
        fill(dc, bar, forest);
    }
    auto card = units(138, 45, 352, 134);
    card.right += dx;
    card.bottom += dy;
    rounded(dc, card, rad, RGB(255, 255, 255), line);
    auto audio = units(138, 224, 352, 70);
    audio.right += dx;
    OffsetRect(&audio, 0, dy);
    rounded(dc, audio, rad, pale, line);
    auto wave = units(319, 231, 159, 15);
    OffsetRect(&wave, dx, dy);
    auto mid = (wave.top + wave.bottom) / 2;
    for (size_t i = 0; i < waveform.size(); ++i) {
        auto x = wave.left +
                 static_cast<int>(i) * (wave.right - wave.left) / static_cast<int>(waveform.size());
        auto width = std::max(1L, (wave.right - wave.left) / 110);
        int height =
            has_audio ? std::max(1, static_cast<int>(waveform[i] * (wave.bottom - wave.top) / 2)) : 1;
        RECT bar{x, mid - height, x + width, mid + height};
        fill(dc, bar, has_audio ? leaf : RGB(173, 192, 170));
    }
}
void Studio::button(const DRAWITEMSTRUCT& item) const {
    auto id = static_cast<int>(item.CtlID);
    auto dc = item.hDC;
    auto box = item.rcItem;
    bool disabled = item.itemState & ODS_DISABLED, pressed = item.itemState & ODS_SELECTED;
    auto parent = id == ID_PROFILE ? forest : (id == ID_PLAY || id == ID_STOP || id == ID_SAVE ? pale : canvas);
    COLORREF bg = RGB(255, 255, 255), fg = ink, edge = line;
    if (id == ID_GENERATE) {
        bg = leaf;
        fg = cream;
        edge = bg;
    }
    if (id == ID_PROFILE) {
        bg = RGB(44, 82, 67);
        fg = cream;
        edge = RGB(81, 116, 97);
    }
    if (disabled) {
        bg = id == ID_PROFILE ? forest : RGB(236, 237, 230);
        fg = id == ID_PROFILE ? RGB(155, 175, 161) : RGB(113, 122, 112);
        edge = id == ID_PROFILE ? RGB(69, 99, 83) : line;
    } else if (pressed) {
        bg = forest;
        fg = cream;
    }
    fill(dc, box, parent);
    auto rad = units(0, 0, 6, 6).right;
    rounded(dc, box, rad, bg, edge);
    wchar_t text[96]{};
    GetWindowTextW(item.hwndItem, text, 96);
    if (auto hint = wcsstr(text, L"(&"); hint && !(GetKeyState(VK_MENU) & 0x8000)) *hint = 0;
    auto old = SelectObject(dc, reinterpret_cast<HFONT>(SendMessageW(item.hwndItem, WM_GETFONT, 0, 0)));
    SetTextColor(dc, fg);
    SetBkMode(dc, TRANSPARENT);
    auto flags = DT_CENTER | DT_VCENTER | DT_SINGLELINE;
    if (item.itemState & ODS_NOACCEL) flags |= DT_HIDEPREFIX;
    DrawTextW(dc, text, -1, &box, flags);
    if (item.itemState & ODS_FOCUS) {
        InflateRect(&box, -4, -4);
        DrawFocusRect(dc, &box);
    }
    SelectObject(dc, old);
}
