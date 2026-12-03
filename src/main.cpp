#include <windows.h>

#include <algorithm>
#include <array>
#include <commctrl.h>
#include <commdlg.h>
#include <filesystem>
#include <format>
#include <fstream>
#include <mmsystem.h>
#include <shellapi.h>
#include <thread>

#include "resource.h"
#include "service.hpp"
#include "speech.hpp"
#include "studio.hpp"

namespace {
constexpr UINT loaded = WM_APP + 1, finished = WM_APP + 2, progress = WM_APP + 3;
constexpr std::array rates{0.75, 0.90, 1.00, 1.10, 1.25, 1.50};
struct Window {
    Speech speech;
    Service service{speech};
    std::thread loading, worker;
    std::atomic_bool cancel{};
    bool intel = true, closing = false;
    HWAVEOUT playback = nullptr;
    struct Block {
        WAVEHDR header{};
        std::array<char, 16384> bytes;
    };
    std::array<Block, 2> blocks{};
    uint64_t play_pos = 0;
    int rate_index = 2;
    Studio studio;
    std::filesystem::path index = L"files.json", next_index;
    std::wstring draft;
    std::shared_ptr<Recording> wav, result;
    std::string error;
    std::filesystem::path manuscript;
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
void stop_playback(HWND h, Window& w) {
    if (!w.playback) return;
    waveOutReset(w.playback);
    for (auto& block : w.blocks)
        if (block.header.dwFlags & WHDR_PREPARED)
            waveOutUnprepareHeader(w.playback, &block.header, sizeof(WAVEHDR));
    waveOutClose(w.playback);
    w.playback = nullptr;
    SetDlgItemTextW(h, ID_PLAY, L"播放(&P)");
}
bool queue_audio(Window& w, Window::Block& block) {
    if (block.header.dwFlags & WHDR_PREPARED)
        waveOutUnprepareHeader(w.playback, &block.header, sizeof(WAVEHDR));
    block.header = {};
    if (w.play_pos >= w.wav->pcm.size()) return true;
    auto n = w.wav->pcm.read(w.play_pos, block.bytes.data(), block.bytes.size());
    block.header.lpData = block.bytes.data();
    block.header.dwBufferLength = static_cast<DWORD>(n);
    if (waveOutPrepareHeader(w.playback, &block.header, sizeof(WAVEHDR)) != MMSYSERR_NOERROR ||
        waveOutWrite(w.playback, &block.header, sizeof(WAVEHDR)) != MMSYSERR_NOERROR)
        return false;
    w.play_pos += n;
    return true;
}
void play(HWND h, Window& w) {
    if (w.playback) {
        stop_playback(h, w);
        return;
    }
    if (!w.wav) return;
    WAVEFORMATEX format{WAVE_FORMAT_PCM, 1, 32000, 64000, 2, 16, 0};
    w.play_pos = 0;
    if (waveOutOpen(&w.playback, WAVE_MAPPER, &format, reinterpret_cast<DWORD_PTR>(h), 0,
                    CALLBACK_WINDOW) == MMSYSERR_NOERROR &&
        queue_audio(w, w.blocks[0]) && queue_audio(w, w.blocks[1]))
        SetDlgItemTextW(h, ID_PLAY, L"停止播放(&P)");
    else {
        stop_playback(h, w);
        status(h, L"无法播放，请检查音频输出设备。");
    }
}
void source_controls(HWND h, Window& w) {
    EnableWindow(GetDlgItem(h, ID_TEXT), w.manuscript.empty());
    SetDlgItemTextW(h, ID_OPEN, w.manuscript.empty() ? L"打开文稿…" : L"返回编辑");
    if (w.manuscript.empty())
        show_count(h);
    else
        SetDlgItemTextW(h, ID_COUNT, w.manuscript.filename().c_str());
}
void controls(HWND h, Window& w, bool running) {
    EnableWindow(GetDlgItem(h, ID_GENERATE), w.speech.ready && !running);
    EnableWindow(GetDlgItem(h, ID_CANCEL), running);
    EnableWindow(GetDlgItem(h, ID_SPEED), !running);
    EnableWindow(GetDlgItem(h, ID_OPEN), !running);
    ShowWindow(GetDlgItem(h, ID_PROGRESS), running ? SW_SHOW : SW_HIDE);
    EnableWindow(GetDlgItem(h, ID_PROFILE),
                 !running && !w.loading.joinable() && IsDlgButtonChecked(h, ID_HTTP) != BST_CHECKED);
    for (int id : {ID_PLAY, ID_SAVE})
        EnableWindow(GetDlgItem(h, id), static_cast<bool>(w.wav) && !running);
    SendDlgItemMessageW(h, ID_PROGRESS, PBM_SETMARQUEE, running, 50);
}
void failure(HWND h, const std::string& message) {
    try {
        MessageBoxW(h, wide(message).c_str(), L"EasyManbo", MB_ICONWARNING);
    } catch (...) {
        MessageBoxW(h, L"本地引擎出错。", L"EasyManbo", MB_ICONWARNING);
    }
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
        for (int size : {ICON_SMALL, ICON_BIG}) {
            auto icon =
                LoadImageW(instance, MAKEINTRESOURCEW(IDI_APP), IMAGE_ICON,
                           GetSystemMetrics(size == ICON_SMALL ? SM_CXSMICON : SM_CXICON),
                           GetSystemMetrics(size == ICON_SMALL ? SM_CYSMICON : SM_CYICON), LR_SHARED);
            SendMessageW(h, WM_SETICON, size, reinterpret_cast<LPARAM>(icon));
        }
        w->studio.init(h);
        w->studio.preview(w->wav.get());
        for (auto rate : rates) {
            auto label = std::format(L"{:.2f} ×", rate);
            SendDlgItemMessageW(h, ID_SPEED, CB_ADDSTRING, 0, reinterpret_cast<LPARAM>(label.c_str()));
        }
        SendDlgItemMessageW(h, ID_SPEED, CB_SETCURSEL, w->rate_index, 0);
        SendDlgItemMessageW(h, ID_TEXT, EM_SETLIMITTEXT, 0x7ffffffe, 0);
        SetDlgItemInt(h, ID_PORT, 9880, FALSE);
        SetDlgItemTextW(h, ID_TEXT, w->manuscript.empty() ? w->draft.c_str() : w->manuscript.c_str());
        source_controls(h, *w);
        controls(h, *w, false);
        EnableWindow(GetDlgItem(h, ID_PROFILE), FALSE);
        w->loading = std::thread([w, h] {
            w->speech.load(w->intel, w->index);
            PostMessageW(h, loaded, 0, 0);
        });
        SetFocus(GetDlgItem(h, w->manuscript.empty() ? ID_TEXT : ID_OPEN));
        return FALSE;
    }
    if (!w) return FALSE;
    switch (m) {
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
    if (m == progress) {
        if (!w->cancel && w->worker.joinable()) status(h, std::format(L"正在朗读 · 已完成 {} 段", wp));
        return TRUE;
    }
    if (m == MM_WOM_DONE && w->playback && reinterpret_cast<HWAVEOUT>(wp) == w->playback) {
        for (auto& block : w->blocks)
            if (reinterpret_cast<LPARAM>(&block.header) == lp && (block.header.dwFlags & WHDR_DONE)) {
                if (!queue_audio(*w, block)) {
                    stop_playback(h, *w);
                    status(h, L"播放设备不可用。");
                }
                break;
            }
        if (std::none_of(w->blocks.begin(), w->blocks.end(),
                         [](const auto& b) { return b.header.dwFlags & WHDR_INQUEUE; }))
            stop_playback(h, *w);
        return TRUE;
    }
    if (m == loaded) {
        w->loading.join();
        controls(h, *w, false);
        if (!w->speech.ready) {
            status(h, L"载入失败。请检查程序目录中的 voice 音色包。");
            if (!w->closing) failure(h, w->speech.load_error);
        } else {
            SetDlgItemTextW(h, ID_VOICE_LABEL, wide(w->speech.voice_label).c_str());
            status(h, L"就绪");
        }
    } else if (m == finished) {
        w->worker.join();
        if (w->error.empty()) {
            w->wav = std::move(w->result);
            w->studio.preview(w->wav.get());
            status(h, std::format(L"{:.2f} 秒  ·  {:.2f} ×", w->wav->pcm.size() / 64000.0,
                                  rates[w->rate_index]));
        } else {
            status(h, L"生成已停止。");
            if (!w->cancel && !w->closing) failure(h, w->error);
        }
        controls(h, *w, false);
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
                if (w->loading.joinable() || w->worker.joinable() ||
                    IsDlgButtonChecked(h, ID_HTTP) == BST_CHECKED)
                    break;
                wchar_t file[32768] = L"files.json";
                OPENFILENAMEW picker{sizeof(picker)};
                picker.hwndOwner = h;
                picker.lpstrFile = file;
                picker.nMaxFile = 32768;
                picker.lpstrFilter = L"EasyManbo 音色清单 (files.json)\0files.json\0\0";
                picker.lpstrTitle = L"选择已获授权的本地音色包中的 files.json";
                picker.Flags = OFN_FILEMUSTEXIST | OFN_PATHMUSTEXIST | OFN_NOCHANGEDIR;
                if (GetOpenFileNameW(&picker)) {
                    w->next_index = file;
                    if (w->manuscript.empty()) w->draft = value(h, ID_TEXT);
                    PostMessageW(h, WM_CLOSE, 0, 0);
                }
                break;
            }
            case ID_OPEN: {
                if (w->worker.joinable()) break;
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
                if (!w->speech.ready || w->worker.joinable()) break;
                if (w->manuscript.empty()) show_count(h);
                auto text = value(h, ID_TEXT);
                w->cancel = false;
                w->error.clear();
                w->result.reset();
                stop_playback(h, *w);
                controls(h, *w, true);
                status(h, L"正在生成语音…");
                w->worker = std::thread([w, h, text, speed = rates[w->rate_index]] {
                    try {
                        std::string typed;
                        std::ifstream file;
                        TextReader read;
                        if (w->manuscript.empty()) {
                            typed = utf8(text);
                            read = from_text(typed);
                        } else {
                            file.open(w->manuscript, std::ios::binary);
                            if (!file) throw std::runtime_error("无法打开文稿，请检查文件位置。");
                            read = [&](char* out, size_t capacity) {
                                file.read(out, capacity);
                                if (file.bad()) throw std::runtime_error("无法读取文稿。");
                                return static_cast<size_t>(file.gcount());
                            };
                        }
                        w->result = w->speech.synth(
                            std::move(read), [w] { return w->cancel.load(); }, speed,
                            [h](size_t n) { PostMessageW(h, progress, n, 0); });
                    } catch (const std::exception& e) {
                        w->error = e.what();
                    }
                    PostMessageW(h, finished, 0, 0);
                });
                break;
            }
            case ID_CANCEL:
                w->cancel = true;
                status(h, L"正在取消…");
                break;
            case ID_PLAY:
                play(h, *w);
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
                if (GetSaveFileNameW(&f)) {
                    try {
                        w->wav->save(path);
                        status(h, L"音频已保存。");
                    } catch (const std::exception& e) {
                        failure(h, e.what());
                    }
                }
                break;
            }
            case ID_HTTP: {
                bool on = IsDlgButtonChecked(h, ID_HTTP) == BST_CHECKED;
                auto port = GetDlgItemInt(h, ID_PORT, nullptr, FALSE);
                if (on && (port < 1 || port > 65535 || !w->service.start(port))) {
                    CheckDlgButton(h, ID_HTTP, BST_UNCHECKED);
                    on = false;
                    status(h, L"无法监听该端口，请选择其他端口。");
                } else if (on)
                    status(h, L"本地服务已开启。");
                else {
                    w->service.stop();
                    status(h, L"本地服务已关闭。");
                }
                EnableWindow(GetDlgItem(h, ID_PORT), !on);
                EnableWindow(GetDlgItem(h, ID_PROFILE),
                             !on && !w->worker.joinable() && !w->loading.joinable());
                break;
            }
            case IDCANCEL:
                PostMessageW(h, WM_CLOSE, 0, 0);
                break;
            default:
                return FALSE;
        }
    } else if (m == WM_CLOSE) {
        w->closing = true;
        w->cancel = true;
        w->speech.stopping = true;
        ShowWindow(h, SW_HIDE);
    } else
        return FALSE;
    if (w->closing && !w->worker.joinable() && !w->loading.joinable()) {
        stop_playback(h, *w);
        w->service.stop();
        EndDialog(h, 0);
    }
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
        if (serve || !text.empty()) {
            Window w;
            w.speech.load(intel, index);
            if (!w.speech.ready) {
                std::ofstream("engine-error.log") << w.speech.load_error;
                return 3;
            }
            if (serve) {
                if (port < 1 || port > 65535 || !w.service.start(port)) return 4;
                Sleep(INFINITE);
            }
            if (output.empty()) return 2;
            auto input = utf8(text);
            auto audio = w.speech.synth(from_text(input), [] { return false; });
            audio->save(output);
            return 0;
        }
        INITCOMMONCONTROLSEX ic{sizeof(ic), ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES};
        InitCommonControlsEx(&ic);
        std::wstring draft;
        std::shared_ptr<Recording> last_audio;
        std::filesystem::path manuscript;
        int rate_index = 2;
        for (;;) {
            Window w;
            w.index = index;
            w.intel = intel;
            w.rate_index = rate_index;
            w.draft = std::move(draft);
            w.manuscript = std::move(manuscript);
            w.wav = std::move(last_audio);
            auto result = DialogBoxParamW(instance, MAKEINTRESOURCEW(ID_MAIN), nullptr, dialog,
                                          reinterpret_cast<LPARAM>(&w));
            if (w.next_index.empty()) return static_cast<int>(result);
            index = std::move(w.next_index);
            rate_index = w.rate_index;
            draft = std::move(w.draft);
            manuscript = std::move(w.manuscript);
            last_audio = std::move(w.wav);
        }
    } catch (const std::exception& e) {
        std::ofstream("engine-error.log") << e.what();
        return 1;
    }
}
