#include <windows.h>

#include <commctrl.h>
#include <commdlg.h>
#include <filesystem>
#include <fstream>
#include <mmsystem.h>
#include <shellapi.h>
#include <thread>

#include "resource.h"
#include "service.hpp"
#include "speech.hpp"

namespace {
constexpr UINT loaded = WM_APP + 1, finished = WM_APP + 2;
struct Window {
    Speech speech;
    Service service{speech};
    std::thread loading, worker;
    std::atomic_bool cancel{};
    bool intel = true, closing = false;
    std::filesystem::path index = L"files.json", next_index;
    std::wstring draft;
    std::string wav, result, error;
};
std::wstring value(HWND h, int id) {
    auto c = GetDlgItem(h, id);
    std::wstring s(GetWindowTextLengthW(c) + 1, 0);
    s.resize(GetWindowTextW(c, s.data(), static_cast<int>(s.size())));
    return s;
}
void status(HWND h, const std::wstring& s) { SetDlgItemTextW(h, ID_STATUS, s.c_str()); }
void controls(HWND h, Window& w, bool running) {
    EnableWindow(GetDlgItem(h, ID_GENERATE), w.speech.ready && !running);
    EnableWindow(GetDlgItem(h, ID_CANCEL), running);
    EnableWindow(GetDlgItem(h, ID_PROFILE),
                 !running && !w.loading.joinable() && IsDlgButtonChecked(h, ID_HTTP) != BST_CHECKED);
    for (int id : {ID_PLAY, ID_SAVE}) EnableWindow(GetDlgItem(h, id), !w.wav.empty() && !running);
    SendDlgItemMessageW(h, ID_PROGRESS, PBM_SETMARQUEE, running, 50);
}
void failure(HWND h, const std::string& message) {
    try {
        MessageBoxW(h, wide(message).c_str(), L"EasyManbo", MB_ICONWARNING);
    } catch (...) {
        MessageBoxW(h, L"本地引擎出错。", L"EasyManbo", MB_ICONWARNING);
    }
}
INT_PTR CALLBACK dialog(HWND h, UINT m, WPARAM wp, LPARAM lp) {
    auto* w = reinterpret_cast<Window*>(GetWindowLongPtrW(h, DWLP_USER));
    if (m == WM_INITDIALOG) {
        w = reinterpret_cast<Window*>(lp);
        SetWindowLongPtrW(h, DWLP_USER, lp);
        SendDlgItemMessageW(h, ID_TEXT, EM_SETLIMITTEXT, 500, 0);
        SetDlgItemInt(h, ID_PORT, 9880, FALSE);
        SetDlgItemTextW(h, ID_TEXT, w->draft.c_str());
        controls(h, *w, false);
        EnableWindow(GetDlgItem(h, ID_PROFILE), FALSE);
        w->loading = std::thread([w, h] {
            w->speech.load(w->intel, w->index);
            PostMessageW(h, loaded, 0, 0);
        });
        return TRUE;
    }
    if (!w) return FALSE;
    if (m == loaded) {
        w->loading.join();
        controls(h, *w, false);
        if (!w->speech.ready) {
            status(h, L"载入失败。请检查程序目录中的 voice 音色包。");
            if (!w->closing) failure(h, w->speech.load_error);
        } else {
            SetDlgItemTextW(h, ID_VOICE_LABEL, (L"音色：" + wide(w->speech.voice_label)).c_str());
            status(h, L"就绪");
        }
    } else if (m == finished) {
        w->worker.join();
        if (w->error.empty()) {
            w->wav = std::move(w->result);
            status(h, L"生成完成，可播放或保存。");
        } else {
            status(h, L"生成已停止。");
            if (!w->cancel && !w->closing) failure(h, w->error);
        }
        controls(h, *w, false);
    } else if (m == WM_COMMAND) {
        switch (LOWORD(wp)) {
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
                    w->draft = value(h, ID_TEXT);
                    PostMessageW(h, WM_CLOSE, 0, 0);
                }
                break;
            }
            case ID_GENERATE: {
                if (!w->speech.ready || w->worker.joinable()) break;
                auto text = value(h, ID_TEXT);
                w->cancel = false;
                w->error.clear();
                w->result.clear();
                PlaySoundW(nullptr, nullptr, 0);
                controls(h, *w, true);
                status(h, L"正在生成语音…");
                w->worker = std::thread([w, h, text] {
                    try {
                        w->result = w->speech.synth(utf8(text), [w] { return w->cancel.load(); });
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
                if (!PlaySoundW(reinterpret_cast<LPCWSTR>(w->wav.data()), nullptr,
                                SND_MEMORY | SND_ASYNC | SND_NODEFAULT))
                    status(h, L"播放失败，请检查音频设备。");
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
                    std::ofstream out(std::filesystem::path(path), std::ios::binary);
                    out.write(w->wav.data(), w->wav.size());
                    out.close();
                    status(h, out ? L"音频已保存。" : L"无法保存文件。");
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
        PlaySoundW(nullptr, nullptr, 0);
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
            auto audio = w.speech.synth(utf8(text), [] { return false; });
            std::ofstream out(std::filesystem::path(output), std::ios::binary);
            out.write(audio.data(), audio.size());
            return out ? 0 : 5;
        }
        INITCOMMONCONTROLSEX ic{sizeof(ic), ICC_PROGRESS_CLASS | ICC_STANDARD_CLASSES};
        InitCommonControlsEx(&ic);
        std::wstring draft;
        std::string last_audio;
        for (;;) {
            Window w;
            w.index = index;
            w.intel = intel;
            w.draft = std::move(draft);
            w.wav = std::move(last_audio);
            auto result = DialogBoxParamW(instance, MAKEINTRESOURCEW(ID_MAIN), nullptr, dialog,
                                          reinterpret_cast<LPARAM>(&w));
            if (w.next_index.empty()) return static_cast<int>(result);
            index = std::move(w.next_index);
            draft = std::move(w.draft);
            last_audio = std::move(w.wav);
        }
    } catch (const std::exception& e) {
        std::ofstream("engine-error.log") << e.what();
        return 1;
    }
}
