#![windows_subsystem = "windows"]

mod audio;
mod commands;
mod workspace;

use commands::{Profile, Studio};
use serde::Serialize;
use std::{
    ffi::{c_char, c_void, CStr, CString},
    path::{Path, PathBuf},
    ptr::NonNull,
    sync::Arc,
};
use tauri::{Emitter, Manager, State, WebviewWindow};

#[repr(C)]
struct RawState {
    take: u64,
    segments: u64,
    available: u64,
    position: u64,
    stride: u64,
    bins: u64,
    first_pcm_us: u64,
    first_device_us: u64,
    synthesis_us: u64,
    underruns: u64,
    flags: u32,
    transport: u32,
    port: u32,
    npu_runs: u32,
    gpu_runs: u32,
    cpu_requests: u32,
    voice: [c_char; 96],
    devices: [c_char; 128],
    fallback: [c_char; 256],
    message: [c_char; 1024],
}

#[link(name = "ManbolizeCore")]
extern "C" {
    fn em_create_studio() -> *mut c_void;
    fn em_destroy(core: *mut c_void);
    fn em_load(core: *mut c_void, index: *const c_char, intel: i32) -> i32;
    fn em_snapshot(core: *mut c_void, state: *mut RawState) -> i32;
    fn em_http(core: *mut c_void, port: u32) -> i32;
    fn em_studio_begin(core: *mut c_void, contexts: *mut u32) -> *mut c_void;
    fn em_studio_render(
        job: *mut c_void,
        source: *const c_char,
        speed: f64,
        seed: u32,
        path: *const c_char,
        cancelled: extern "C" fn(*const c_void) -> i32,
        context: *const c_void,
        message: *mut c_char,
    ) -> i32;
    fn em_studio_end(job: *mut c_void);
    fn em_segment_spans(source: *const c_char, capacity: u64, pairs: *mut u64) -> i32;
    fn em_segment_silence_ms() -> u32;
}

struct Core(NonNull<c_void>);

// Tauri commands and the generation worker share the serialized C ABI handle.
unsafe impl Send for Core {}
unsafe impl Sync for Core {}

impl Drop for Core {
    fn drop(&mut self) {
        unsafe { em_destroy(self.0.as_ptr()) };
    }
}

impl Core {
    fn snapshot(&self) -> Result<RawState, String> {
        let mut raw = std::mem::MaybeUninit::<RawState>::uninit();
        accepted(unsafe { em_snapshot(self.0.as_ptr(), raw.as_mut_ptr()) })?;
        Ok(unsafe { raw.assume_init() })
    }
}

fn path_arg(path: &Path) -> Result<CString, String> {
    let text = path.to_str().ok_or("文件路径含有不可转换的字符。")?;
    CString::new(text).map_err(|_| "文件路径无效。".into())
}

fn accepted(code: i32) -> Result<(), String> {
    match code {
        1 => Ok(()),
        0 => Err("当前无法执行该操作。".into()),
        _ => Err("本地引擎出错。".into()),
    }
}

fn text(buffer: &[c_char]) -> String {
    // The native snapshot always NUL terminates fixed-size strings.
    unsafe { CStr::from_ptr(buffer.as_ptr()) }
        .to_string_lossy()
        .into_owned()
}

#[derive(Serialize)]
struct Snapshot {
    flags: u32,
    port: u32,
    voice: String,
    devices: String,
    fallback: String,
    message: String,
    npu_runs: u32,
    gpu_runs: u32,
    cpu_requests: u32,
    profile: Profile,
}

#[tauri::command]
fn snapshot(core: State<'_, Arc<Core>>, studio: State<'_, Studio>) -> Result<Snapshot, String> {
    let profile = studio.profile.lock().unwrap().clone();
    let raw = core.snapshot()?;
    Ok(Snapshot {
        flags: raw.flags,
        port: raw.port,
        voice: text(&raw.voice),
        devices: text(&raw.devices),
        fallback: text(&raw.fallback),
        message: text(&raw.message),
        npu_runs: raw.npu_runs,
        gpu_runs: raw.gpu_runs,
        cpu_requests: raw.cpu_requests,
        profile,
    })
}

#[tauri::command]
fn load(
    core: State<'_, Arc<Core>>,
    studio: State<'_, Studio>,
    path: PathBuf,
    intel: bool,
) -> Result<(), String> {
    let job = studio.job.lock().unwrap();
    if job.running() {
        return Err("请先完成或取消当前生成。".into());
    }
    let mut profile = studio.profile.lock().unwrap();
    let selected = Profile::read(&path)?;
    accepted(unsafe { em_load(core.0.as_ptr(), path_arg(&path)?.as_ptr(), intel.into()) })?;
    *profile = selected;
    Ok(())
}

#[tauri::command]
fn http(core: State<'_, Arc<Core>>, port: u32) -> Result<(), String> {
    accepted(unsafe { em_http(core.0.as_ptr(), port) })
}

#[tauri::command]
async fn pick(window: WebviewWindow, kind: String) -> Result<Option<PathBuf>, String> {
    tauri::async_runtime::spawn_blocking(move || {
        let dialog = rfd::FileDialog::new().set_parent(&window);
        match kind.as_str() {
            "manuscript" => Ok(dialog.add_filter("UTF-8 文稿", &["txt"]).pick_file()),
            "profile" => Ok(dialog
                .add_filter("曼波话音色清单", &["json"])
                .set_file_name("files.json")
                .pick_file()),
            "wav" => Ok(dialog
                .add_filter("WAV 音频", &["wav"])
                .set_file_name("朗读.wav")
                .save_file()),
            _ => Err("无效的文件类型。".into()),
        }
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
async fn read_script(path: PathBuf) -> Result<String, String> {
    tauri::async_runtime::spawn_blocking(move || {
        std::fs::read_to_string(path)
            .map(|script| {
                script
                    .trim_start_matches('\u{feff}')
                    .replace("\r\n", "\n")
                    .replace('\r', "\n")
            })
            .map_err(|e| format!("无法读取 UTF-8 文稿。{e}"))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
fn bundled_profile() -> Result<PathBuf, String> {
    let exe = std::env::current_exe().map_err(|e| e.to_string())?;
    Ok(exe.with_file_name("files.json"))
}

#[tauri::command]
fn build_version() -> &'static str {
    option_env!("MANBOLIZE_VERSION").unwrap_or("dev")
}

#[tauri::command]
fn close_ready(studio: State<'_, Studio>) {
    studio
        .listening
        .store(true, std::sync::atomic::Ordering::Relaxed);
}

#[tauri::command]
async fn finish_close(window: WebviewWindow, studio: State<'_, Studio>) -> Result<(), String> {
    let studio = studio.inner().clone();
    tauri::async_runtime::spawn_blocking(move || studio.close())
        .await
        .map_err(|e| e.to_string())?;
    window.destroy().map_err(|e| e.to_string())
}

fn main() {
    if let Err(error) = run() {
        #[link(name = "user32")]
        extern "system" {
            fn MessageBoxW(
                parent: isize,
                message: *const u16,
                title: *const u16,
                flags: u32,
            ) -> i32;
        }
        let wide = |s: &str| s.encode_utf16().chain([0]).collect::<Vec<u16>>();
        let title = wide("曼波话 Studio");
        let message = wide(&error);
        unsafe { MessageBoxW(0, message.as_ptr(), title.as_ptr(), 0x10) };
    }
}

fn run() -> Result<(), String> {
    tauri::webview_version().map_err(|_| {
        "Studio 需要 Microsoft Edge WebView2 Runtime。可先使用 Manbolize.exe，或从微软获取 WebView2 Evergreen 离线安装包。".to_string()
    })?;
    let core = Core(NonNull::new(unsafe { em_create_studio() }).ok_or("无法启动曼波话本地引擎。")?);
    tauri::Builder::default()
        .manage(Arc::new(core))
        .setup(|app| {
            let mut root = app.path().app_local_data_dir()?.join("workspaces");
            if build_version() == "dev" {
                if let Some(path) = std::env::var_os("MANBOLIZE_WORKSPACES_DIR").map(PathBuf::from)
                {
                    if path.is_absolute() {
                        root = path;
                    }
                }
            }
            app.manage(Studio::open(root)?);
            Ok(())
        })
        .on_window_event(|window, event| {
            if let tauri::WindowEvent::CloseRequested { api, .. } = event {
                api.prevent_close();
                let studio = window.state::<Studio>();
                if !studio.listening.load(std::sync::atomic::Ordering::Relaxed)
                    || window.emit("studio-close", ()).is_err()
                {
                    let studio = studio.inner().clone();
                    let window = window.clone();
                    tauri::async_runtime::spawn_blocking(move || {
                        studio.close();
                        let _ = window.destroy();
                    });
                }
            }
        })
        .invoke_handler(tauri::generate_handler![
            snapshot,
            load,
            http,
            pick,
            read_script,
            bundled_profile,
            build_version,
            close_ready,
            finish_close,
            commands::catalog,
            commands::create_workspace,
            commands::activate_workspace,
            commands::workspace_view,
            commands::save_workspace,
            commands::rename_workspace,
            commands::delete_workspace,
            commands::job_status,
            commands::start_job,
            commands::cancel_job,
            commands::take_action,
            commands::take_audio,
            commands::take_peaks,
            commands::export_workspace
        ])
        .run(tauri::generate_context!())
        .map_err(|e| e.to_string())
}
