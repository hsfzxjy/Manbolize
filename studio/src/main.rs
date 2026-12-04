#![windows_subsystem = "windows"]

use serde::Serialize;
use std::{
    ffi::{c_char, c_void, CStr, CString},
    path::{Path, PathBuf},
    ptr::NonNull,
};
use tauri::{Manager, State, WebviewWindow};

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
    fn em_create() -> *mut c_void;
    fn em_destroy(core: *mut c_void);
    fn em_load(core: *mut c_void, index: *const c_char, intel: i32) -> i32;
    fn em_generate(
        core: *mut c_void,
        source: *const c_char,
        file: i32,
        speed: f64,
        autoplay: i32,
    ) -> i32;
    fn em_cancel(core: *mut c_void) -> i32;
    fn em_snapshot(core: *mut c_void, state: *mut RawState) -> i32;
    fn em_control(core: *mut c_void, action: u32, frame: u64) -> i32;
    fn em_export(core: *mut c_void, path: *const c_char) -> i32;
    fn em_http(core: *mut c_void, port: u32) -> i32;
    fn em_waveform(
        core: *mut c_void,
        take: u64,
        stride: u64,
        offset: u64,
        capacity: u32,
        peaks: *mut i16,
    ) -> i32;
}

struct Core(NonNull<c_void>);

// The C ABI serializes calls. Tauri's managed state owns the handle until its commands end.
unsafe impl Send for Core {}
unsafe impl Sync for Core {}

impl Drop for Core {
    fn drop(&mut self) {
        unsafe { em_destroy(self.0.as_ptr()) };
    }
}

fn path_arg(path: &Path) -> Result<CString, String> {
    let text = path.to_str().ok_or("文件路径含有不可转换的字符。")?;
    CString::new(text).map_err(|_| "文件路径无效。".into())
}

fn result(code: i32) -> Result<(), String> {
    match code {
        1 => Ok(()),
        0 => Err("当前无法执行该操作。".into()),
        _ => Err("本地引擎出错。".into()),
    }
}

fn text(buffer: &[c_char]) -> String {
    // The native snapshot always NUL terminates every fixed-size string.
    unsafe { CStr::from_ptr(buffer.as_ptr()) }
        .to_string_lossy()
        .into_owned()
}

#[derive(Serialize)]
struct Snapshot {
    take: u64,
    segments: u64,
    available: u64,
    position: u64,
    stride: u64,
    offset: u64,
    peaks: Vec<i16>,
    flags: u32,
    transport: u32,
    port: u32,
    voice: String,
    devices: String,
    fallback: String,
    message: String,
    npu_runs: u32,
    gpu_runs: u32,
    first_pcm_us: u64,
    first_device_us: u64,
    synthesis_us: u64,
    underruns: u64,
}

#[tauri::command]
fn snapshot(
    core: State<'_, Core>,
    take: u64,
    stride: u64,
    offset: u64,
) -> Result<Snapshot, String> {
    let mut raw = std::mem::MaybeUninit::<RawState>::uninit();
    let handle = core.0.as_ptr();
    result(unsafe { em_snapshot(handle, raw.as_mut_ptr()) })?;
    let raw = unsafe { raw.assume_init() };
    let offset = if take == raw.take && stride == raw.stride {
        offset.min(raw.bins)
    } else {
        0
    };
    let count = (raw.bins - offset).min(2048) as u32;
    let mut peaks = vec![0; 2 * count as usize];
    if count != 0 {
        let read = unsafe {
            em_waveform(
                handle,
                raw.take,
                raw.stride,
                offset,
                count,
                peaks.as_mut_ptr(),
            )
        };
        peaks.truncate(2 * read.max(0) as usize);
    }
    Ok(Snapshot {
        take: raw.take,
        segments: raw.segments,
        available: raw.available,
        position: raw.position,
        stride: raw.stride,
        offset,
        peaks,
        flags: raw.flags,
        transport: raw.transport,
        port: raw.port,
        voice: text(&raw.voice),
        devices: text(&raw.devices),
        fallback: text(&raw.fallback),
        message: text(&raw.message),
        npu_runs: raw.npu_runs,
        gpu_runs: raw.gpu_runs,
        first_pcm_us: raw.first_pcm_us,
        first_device_us: raw.first_device_us,
        synthesis_us: raw.synthesis_us,
        underruns: raw.underruns,
    })
}

#[tauri::command]
fn load(core: State<'_, Core>, path: PathBuf, intel: bool) -> Result<(), String> {
    result(unsafe { em_load(core.0.as_ptr(), path_arg(&path)?.as_ptr(), intel.into()) })
}

#[tauri::command]
fn generate(
    core: State<'_, Core>,
    source: String,
    file: bool,
    speed: f64,
    autoplay: bool,
) -> Result<(), String> {
    let input = CString::new(source).map_err(|_| "文稿含有空字符。")?;
    result(unsafe {
        em_generate(
            core.0.as_ptr(),
            input.as_ptr(),
            file.into(),
            speed,
            autoplay.into(),
        )
    })
}

#[tauri::command]
fn cancel(core: State<'_, Core>) -> Result<(), String> {
    result(unsafe { em_cancel(core.0.as_ptr()) })
}

#[tauri::command]
fn transport(core: State<'_, Core>, action: u32, frame: u64) -> Result<(), String> {
    result(unsafe { em_control(core.0.as_ptr(), action, frame) })
}

#[tauri::command]
fn http(core: State<'_, Core>, port: u32) -> Result<(), String> {
    result(unsafe { em_http(core.0.as_ptr(), port) })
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
fn export(core: State<'_, Core>, path: PathBuf) -> Result<(), String> {
    result(unsafe { em_export(core.0.as_ptr(), path_arg(&path)?.as_ptr()) })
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
    let core = Core(NonNull::new(unsafe { em_create() }).ok_or("无法启动曼波话本地引擎。")?);
    tauri::Builder::default()
        .manage(core)
        .on_window_event(|window, event| {
            if matches!(event, tauri::WindowEvent::CloseRequested { .. }) {
                let core = window.state::<Core>();
                unsafe { em_cancel(core.0.as_ptr()) };
            }
        })
        .invoke_handler(tauri::generate_handler![
            snapshot,
            load,
            generate,
            cancel,
            transport,
            http,
            pick,
            export,
            bundled_profile,
            build_version
        ])
        .run(tauri::generate_context!())
        .map_err(|e| e.to_string())
}
