#include <windows.h>

#include <array>
#include <commctrl.h>
#include <commdlg.h>
#include <cstring>
#include <filesystem>
#include <format>
#include <fstream>
#include <memory>
#include <shellapi.h>

#include "build_version.h"
#include "core.h"
#include "resource.h"
#include "studio.hpp"
#include "unicode.hpp"

namespace {
constexpr std::array rates{0.75, 0.90, 1.00, 1.10, 1.25, 1.50};
using Core = std::unique_ptr<em_core, decltype(&em_destroy)>;
struct Window {
    Core core{em_create(), em_destroy};
    em_state state{};
    bool intel = true;
    int rate_index = 2;
    Studio studio;
    std::filesystem::path index, manuscript;
    std::wstring draft, shown;
};
std::wstring value(HWND h, int id) {
    auto c = GetDlgItem(h, id);
    std::wstring s(GetWindowTextLengthW(c) + 1, 0);
    s.resize(GetWindowTextW(c, s.data(), static_cast<int>(s.size())));
    return s;
}
void status(HWND h, const std::wstring& s) { SetDlgItemTextW(h, ID_STATUS, s.c_str()); }
void show_count(HWND h) {
    SetDlgItemTextW(h, ID_COUNT,
                    std::format(L"{} 字符", GetWindowTextLengthW(GetDlgItem(h, ID_TEXT))).c_str());
}
void source_controls(HWND h, Window& w) {
    EnableWindow(GetDlgItem(h, ID_TEXT), w.manuscript.empty());
    SetDlgItemTextW(h, ID_OPEN, w.manuscript.empty() ? L"打开文稿…" : L"返回编辑");
    if (w.manuscript.empty())
        show_count(h);
    else
        SetDlgItemTextW(h, ID_COUNT, w.manuscript.filename().c_str());
}
bool playing(const em_state& s) { return s.transport == EM_PLAYING || s.transport == EM_BUFFERING; }
void refresh(HWND h, Window& w) {
    em_state s{};
    if (!em_snapshot(w.core.get(), &s)) return;
    bool running = s.flags & EM_GENERATING, loading = s.flags & EM_LOADING;
    bool http_busy = s.flags & EM_HTTP_BUSY, ready = s.flags & EM_READY;
    bool cancelling = s.flags & EM_CANCELLING;
    EnableWindow(GetDlgItem(h, ID_GENERATE), ready && !running);
    EnableWindow(GetDlgItem(h, ID_CANCEL), running && !cancelling);
    EnableWindow(GetDlgItem(h, ID_SPEED), !running);
    EnableWindow(GetDlgItem(h, ID_OPEN), !running);
    EnableWindow(GetDlgItem(h, ID_PROFILE), !running && !loading && !s.port && !http_busy);
    EnableWindow(GetDlgItem(h, ID_HTTP), !http_busy && (ready || s.port));
    EnableWindow(GetDlgItem(h, ID_PORT), !s.port && !http_busy);
    CheckDlgButton(h, ID_HTTP, s.port ? BST_CHECKED : BST_UNCHECKED);
    EnableWindow(GetDlgItem(h, ID_PLAY), !cancelling && (s.available || playing(s)));
    EnableWindow(GetDlgItem(h, ID_STOP), !cancelling && s.transport != EM_STOPPED);
    EnableWindow(GetDlgItem(h, ID_SAVE), (s.flags & EM_COMPLETE) && !(s.flags & EM_EXPORTING));
    if (running != static_cast<bool>(w.state.flags & EM_GENERATING)) {
        ShowWindow(GetDlgItem(h, ID_PROGRESS), running ? SW_SHOW : SW_HIDE);
        SendDlgItemMessageW(h, ID_PROGRESS, PBM_SETMARQUEE, running, 50);
    }
    if (s.transport != w.state.transport)
        SetDlgItemTextW(h, ID_PLAY,
                        playing(s)                 ? L"暂停(&P)"
                        : s.transport == EM_PAUSED ? L"继续(&P)"
                                                   : L"播放(&P)");
    if (loading != static_cast<bool>(w.state.flags & EM_LOADING) ||
        std::strcmp(s.voice, w.state.voice) != 0)
        SetDlgItemTextW(h, ID_VOICE_LABEL,
                        loading ? L"正在载入…"
                        : ready ? wide(s.voice).c_str()
                                : L"音色不可用");
    if (s.take != w.state.take || s.bins != w.state.bins || s.stride != w.state.stride)
        w.studio.preview(w.core.get(), s);
    std::wstring line;
    if (cancelling)
        line = L"正在取消…";
    else if (*s.message)
        line = wide(s.message);
    else if (loading)
        line = L"正在载入音色…";
    else if (s.flags & EM_EXPORTING)
        line = L"正在保存…";
    else if (running)
        line = std::format(L"已生成 {} 段\r\n{:.1f} / {:.1f} 秒", s.segments, s.position / 32000.0,
                           s.available / 32000.0);
    else if (s.flags & EM_COMPLETE)
        line = std::format(L"{:.2f} 秒  ·  {:.2f} ×", s.available / 32000.0, rates[w.rate_index]);
    else if (s.port)
        line = L"本地服务已开启。";
    else if (ready)
        line = L"就绪";
    if (w.shown != line) {
        status(h, line);
        w.shown = std::move(line);
    }
    w.state = s;
}
LRESULT CALLBACK editor_keys(HWND edit, UINT m, WPARAM wp, LPARAM lp, UINT_PTR, DWORD_PTR) {
    if (m == WM_KEYDOWN && (GetKeyState(VK_CONTROL) & 0x8000)) {
        if (wp == 'A') {
            SendMessageW(edit, EM_SETSEL, 0, -1);
            return 0;
        }
        if (wp == VK_RETURN) {
            auto parent = GetParent(edit);
            if (IsWindowEnabled(GetDlgItem(parent, ID_GENERATE)))
                PostMessageW(parent, WM_COMMAND, ID_GENERATE, 0);
            return 0;
        }
    }
    if (m == WM_CHAR && (wp == 1 || wp == 10) && (GetKeyState(VK_CONTROL) & 0x8000)) return 0;
    return DefSubclassProc(edit, m, wp, lp);
}
INT_PTR CALLBACK dialog(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    auto* w = reinterpret_cast<Window*>(GetWindowLongPtrW(h, DWLP_USER));
    if (m == WM_INITDIALOG) {
        w = reinterpret_cast<Window*>(lp);
        SetWindowLongPtrW(h, DWLP_USER, lp);
        SetWindowSubclass(GetDlgItem(h, ID_TEXT), editor_keys, 1, 0);
        auto instance = GetModuleHandleW(nullptr);
        auto menu = GetSystemMenu(h, FALSE);
        AppendMenuW(menu, MF_SEPARATOR, 0, nullptr);
        AppendMenuW(menu, MF_STRING, ID_ABOUT, L"关于曼波话…");
        for (int size : {ICON_SMALL, ICON_BIG}) {
            auto icon =
                LoadImageW(instance, MAKEINTRESOURCEW(IDI_APP), IMAGE_ICON,
                           GetSystemMetrics(size == ICON_SMALL ? SM_CXSMICON : SM_CXICON),
                           GetSystemMetrics(size == ICON_SMALL ? SM_CYSMICON : SM_CYICON), LR_SHARED);
            SendMessageW(h, WM_SETICON, size, reinterpret_cast<LPARAM>(icon));
        }
        w->studio.init(h);
        for (auto rate : rates) {
            auto label = std::format(L"{:.2f} ×", rate);
            SendDlgItemMessageW(h, ID_SPEED, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(label.c_str()));
        }
        SendDlgItemMessageW(h, ID_SPEED, CB_SETCURSEL, w->rate_index, 0);
        SendDlgItemMessageW(h, ID_TEXT, EM_SETLIMITTEXT, 0x7ffffffe, 0);
        SetDlgItemInt(h, ID_PORT, 9880, FALSE);
        SetDlgItemTextW(h, ID_TEXT, w->manuscript.empty() ? w->draft.c_str() : w->manuscript.c_str());
        source_controls(h, *w);
        ShowWindow(GetDlgItem(h, ID_PROGRESS), SW_HIDE);
        em_load(w->core.get(), utf8(w->index.wstring()).c_str(), w->intel);
        refresh(h, *w);
        SetTimer(h, 1, 75, nullptr);
        SetFocus(GetDlgItem(h, w->manuscript.empty() ? ID_TEXT : ID_OPEN));
        return FALSE;
    }
    if (!w) return FALSE;
    switch (m) {
        case WM_SYSCOMMAND:
            if ((wp & 0xfff0) == ID_ABOUT) {
                TASKDIALOGCONFIG about{sizeof(about)};
                about.hwndParent = h;
                about.hInstance = GetModuleHandleW(nullptr);
                about.pszWindowTitle = L"关于曼波话";
                about.pszMainIcon = MAKEINTRESOURCEW(IDI_APP);
                about.pszMainInstruction = L"Manbolize（曼波话）";
                about.pszContent = L"本地普通话语音合成\n" MANBOLIZE_VERSION_WIDE;
                about.dwCommonButtons = TDCBF_CLOSE_BUTTON;
                TaskDialogIndirect(&about, nullptr, nullptr, nullptr);
                return TRUE;
            }
            return FALSE;
        case WM_PAINT: {
            PAINTSTRUCT ps;
            auto dc = BeginPaint(h, &ps);
            w->studio.draw(dc);
            EndPaint(h, &ps);
            return TRUE;
        }
        case WM_DRAWITEM:
            w->studio.button(*reinterpret_cast<DRAWITEMSTRUCT*>(lp));
            return TRUE;
        case WM_CTLCOLORSTATIC:
        case WM_CTLCOLOREDIT:
        case WM_CTLCOLORBTN:
            return reinterpret_cast<INT_PTR>(
                w->studio.color(reinterpret_cast<HDC>(wp), reinterpret_cast<HWND>(lp)));
        case WM_SIZE:
            w->studio.layout();
            return TRUE;
        case WM_GETMINMAXINFO:
            w->studio.min_size(*reinterpret_cast<MINMAXINFO*>(lp));
            return TRUE;
    }
    if (m == WM_TIMER) {
        refresh(h, *w);
    } else if (m == WM_COMMAND) {
        switch (LOWORD(wp)) {
            case ID_TEXT:
                if (HIWORD(wp) == EN_CHANGE) show_count(h);
                break;
            case ID_SPEED:
                if (HIWORD(wp) == CBN_SELCHANGE) {
                    auto index = SendDlgItemMessageW(h, ID_SPEED, CB_GETCURSEL, 0, 0);
                    if (index >= 0 && static_cast<size_t>(index) < rates.size())
                        w->rate_index = static_cast<int>(index);
                }
                break;
            case ID_PROFILE: {
                if (w->state.flags & (EM_LOADING | EM_GENERATING | EM_HTTP_BUSY) || w->state.port) break;
                wchar_t file[32768] = L"files.json";
                OPENFILENAMEW picker{sizeof(picker)};
                picker.hwndOwner = h;
                picker.lpstrFile = file;
                picker.nMaxFile = 32768;
                picker.lpstrFilter = L"曼波话音色清单 (files.json)\0files.json\0\0";
                picker.lpstrTitle = L"选择已获授权的本地音色包中的 files.json";
                picker.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
                if (GetOpenFileNameW(&picker)) em_load(w->core.get(), utf8(file).c_str(), w->intel);
                break;
            }
            case ID_OPEN: {
                if (w->state.flags & EM_GENERATING) break;
                if (w->manuscript.empty()) {
                    wchar_t path[32768] = L"*.txt";
                    OPENFILENAMEW f{sizeof(f)};
                    f.hwndOwner = h;
                    f.lpstrFile = path;
                    f.nMaxFile = 32768;
                    f.lpstrFilter = L"UTF-8 文稿 (*.txt)\0*.txt\0所有文件\0*.*\0";
                    f.lpstrTitle = L"打开 UTF-8 文稿";
                    f.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
                    if (!GetOpenFileNameW(&f)) break;
                    w->manuscript = path;
                    w->draft = value(h, ID_TEXT);
                    SetDlgItemTextW(h, ID_TEXT, path);
                } else {
                    w->manuscript.clear();
                    SetDlgItemTextW(h, ID_TEXT, w->draft.c_str());
                }
                source_controls(h, *w);
                break;
            }
            case ID_GENERATE: {
                auto input = w->manuscript.empty() ? value(h, ID_TEXT) : w->manuscript.wstring();
                em_generate(w->core.get(), utf8(input).c_str(), !w->manuscript.empty(),
                            rates[w->rate_index], true);
                break;
            }
            case ID_CANCEL:
                em_cancel(w->core.get());
                break;
            case ID_PLAY:
                em_control(w->core.get(), playing(w->state) ? EM_PAUSE : EM_PLAY, 0);
                break;
            case ID_STOP:
                em_control(w->core.get(), EM_STOP, 0);
                break;
            case ID_SAVE: {
                wchar_t path[32768] = L"朗读.wav";
                OPENFILENAMEW f{sizeof(f)};
                f.hwndOwner = h;
                f.lpstrFilter = L"WAV 音频\0*.wav\0";
                f.lpstrFile = path;
                f.nMaxFile = 32768;
                f.lpstrDefExt = L"wav";
                f.Flags = OFN_OVERWRITEPROMPT | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
                if (GetSaveFileNameW(&f)) em_export(w->core.get(), utf8(path).c_str());
                break;
            }
            case ID_HTTP: {
                auto port = GetDlgItemInt(h, ID_PORT, nullptr, FALSE);
                if (IsDlgButtonChecked(h, ID_HTTP) == BST_CHECKED) {
                    if (port > 0 && port <= 65535) em_http(w->core.get(), port);
                } else {
                    em_http(w->core.get(), 0);
                }
                break;
            }
            case IDCANCEL:
                PostMessageW(h, WM_CLOSE, 0, 0);
                break;
            default:
                return FALSE;
        }
    } else if (m == WM_CLOSE) {
        KillTimer(h, 1);
        EndDialog(h, 0);
        return TRUE;
    } else {
        return FALSE;
    }
    if (m == WM_COMMAND) refresh(h, *w);
    return TRUE;
}
}  // namespace
int WINAPI wWinMain(HINSTANCE instance, HINSTANCE, LPWSTR, int) {
    try {
        wchar_t path[32768];
        if (!GetModuleFileNameW(nullptr, path, 32768)) return 1;
        std::filesystem::current_path(std::filesystem::path(path).parent_path());
        SetDefaultDllDirectories(LOAD_LIBRARY_SEARCH_APPLICATION_DIR | LOAD_LIBRARY_SEARCH_SYSTEM32);
        int argc = 0;
        auto argv = CommandLineToArgvW(GetCommandLineW(), &argc);
        bool intel = true, serve = false;
        std::filesystem::path index = L"files.json";
        int port = 9880;
        std::wstring text, output;
        for (int i = 1; i < argc; ++i) {
            std::wstring a = argv[i];
            if (a == L"--intel")
                intel = true;
            else if (a == L"--cpu")
                intel = false;
            else if (a == L"--profile" && i + 1 < argc)
                index = argv[++i];
            else if (a == L"--serve")
                serve = true;
            else if (a == L"--port" && i + 1 < argc)
                port = std::stoi(argv[++i]);
            else if (a == L"--text" && i + 1 < argc)
                text = argv[++i];
            else if (a == L"--output" && i + 1 < argc)
                output = argv[++i];
            else
                return 2;
        }
        LocalFree(argv);
        index = std::filesystem::absolute(index);
        Window w;
        if (!w.core) return 1;
        w.intel = intel;
        w.index = index;
        if (serve || !text.empty()) {
            auto core = w.core.get();
            auto wait = [core](uint32_t mask) {
                em_state s{};
                while (em_snapshot(core, &s) == 1 && (s.flags & mask)) Sleep(20);
                return s;
            };
            if (em_load(core, utf8(index.wstring()).c_str(), intel) != 1) return 3;
            auto state = wait(EM_LOADING);
            if (!(state.flags & EM_READY)) {
                std::ofstream("engine-error.log") << state.message;
                return 3;
            }
            if (serve) {
                if (port < 1 || port > 65535 || em_http(core, port) != 1 || !wait(EM_HTTP_BUSY).port)
                    return 4;
                Sleep(INFINITE);
            }
            if (output.empty()) return 2;
            auto destination = std::filesystem::absolute(output);
            if (em_generate(core, utf8(text).c_str(), false, 1.0, false) != 1 ||
                !(wait(EM_GENERATING).flags & EM_COMPLETE) ||
                em_export(core, utf8(destination.wstring()).c_str()) != 1 ||
                std::string(wait(EM_EXPORTING).message) != "音频已保存。")
                return 1;
            return 0;
        }
        INITCOMMONCONTROLSEX ic{sizeof(ic), ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES};
        InitCommonControlsEx(&ic);
        return static_cast<int>(DialogBoxParamW(instance, MAKEINTRESOURCEW(ID_MAIN), nullptr, dialog,
                                                reinterpret_cast<LPARAM>(&w)));
    } catch (const std::exception& e) {
        std::ofstream("engine-error.log") << e.what();
        return 1;
    }
}
