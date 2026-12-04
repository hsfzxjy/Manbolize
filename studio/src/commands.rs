use crate::{
    accepted, audio, em_render_segment, em_segment_spans, path_arg, text,
    workspace::{Result, Settings, Shared, Span, Store, Summary, Take, Target, View},
    Core,
};
use serde::Serialize;
use std::{
    ffi::CString,
    fs::{self, File},
    path::{Path, PathBuf},
    sync::{atomic::AtomicBool, Arc, Mutex},
    thread,
    time::Duration,
};
use tauri::{ipc::Response, State};
use uuid::Uuid;

const READY: u32 = 2;
const GENERATING: u32 = 4;

#[derive(Clone, Default, Serialize)]
pub struct Profile {
    pub id: String,
    version: String,
}

impl Profile {
    pub fn read(path: &Path) -> Result<Self> {
        let voice = path.parent().ok_or("音色清单没有上级目录。")?.join("voice");
        let manifest: serde_json::Value = serde_json::from_reader(
            File::open(voice.join("manifest.json"))
                .map_err(|e| format!("无法打开音色清单。{e}"))?,
        )
        .map_err(|e| format!("无效的音色清单。{e}"))?;
        let id = manifest["name"]
            .as_str()
            .ok_or("音色清单缺少名称。")?
            .to_owned();
        let release = File::open(voice.join("release.json"))
            .ok()
            .and_then(|file| serde_json::from_reader::<_, serde_json::Value>(file).ok());
        let version = release
            .as_ref()
            .and_then(|data| data["version"].as_str())
            .unwrap_or("未标记")
            .to_owned();
        Ok(Self { id, version })
    }
}

#[derive(Clone, Default, Serialize)]
pub struct Job {
    id: Option<Uuid>,
    workspace: Option<Uuid>,
    segment: Option<Uuid>,
    phase: &'static str,
    done: usize,
    total: usize,
    failed: Vec<Uuid>,
    message: String,
}

impl Job {
    pub fn running(&self) -> bool {
        matches!(self.phase, "running" | "cancelling")
    }
}

#[derive(Clone)]
pub struct Studio {
    store: Shared,
    pub job: Arc<Mutex<Job>>,
    pub profile: Arc<Mutex<Profile>>,
    pub listening: Arc<AtomicBool>,
}

impl Studio {
    pub fn open(root: PathBuf) -> Result<Self> {
        Ok(Self {
            store: Arc::new(Mutex::new(Store::open(root)?)),
            job: Arc::new(Mutex::new(Job::default())),
            profile: Arc::new(Mutex::new(Profile::default())),
            listening: Arc::new(AtomicBool::new(false)),
        })
    }

    pub fn stop(&self, core: &Core) {
        let mut job = self.job.lock().unwrap();
        if job.running() {
            job.phase = "cancelling";
            core.cancel();
        }
    }
}

pub(crate) fn spans(script: &str) -> Result<Vec<Span>> {
    let cstr = CString::new(script).map_err(|_| "文稿含有空字符。")?;
    let mut pairs = vec![0; 2 * (16 + script.len() / 32)];
    let split = |pairs: &mut [u64]| unsafe {
        em_segment_spans(cstr.as_ptr(), (pairs.len() / 2) as u64, pairs.as_mut_ptr())
    };
    let count = usize::try_from(split(&mut pairs)).map_err(|_| "无法分段。")?;
    if count > pairs.len() / 2 {
        pairs.resize(count * 2, 0);
        if split(&mut pairs) as usize != count {
            return Err("无法分段。".into());
        }
    }
    let mut byte = 0;
    let mut end = 0;
    pairs[..count * 2]
        .chunks_exact(2)
        .map(|pair| {
            let first = pair[0] as usize;
            let last = pair[1] as usize;
            let skipped = script.get(byte..first).ok_or("无效的分段位置。")?;
            let raw = script.get(first..last).ok_or("无效的分段位置。")?;
            let start = end + skipped.encode_utf16().count();
            end = start + raw.encode_utf16().count();
            byte = last;
            Ok(Span {
                start,
                end,
                text: raw.to_owned(),
            })
        })
        .collect()
}

#[derive(Serialize)]
pub struct Catalog {
    active: Option<Uuid>,
    workspaces: Vec<Summary>,
    warnings: usize,
    gap_ms: u32,
}

#[tauri::command]
pub fn catalog(studio: State<'_, Studio>) -> Catalog {
    let store = studio.store.lock().unwrap();
    Catalog {
        active: store.active,
        workspaces: store.summaries(),
        warnings: store.warnings,
        gap_ms: unsafe { crate::em_segment_silence_ms() },
    }
}

#[tauri::command]
pub fn create_workspace(studio: State<'_, Studio>, voice: String) -> Result<View> {
    studio.store.lock().unwrap().create(voice)
}

#[tauri::command]
pub async fn activate_workspace(studio: State<'_, Studio>, id: Uuid) -> Result<View> {
    let store = studio.store.clone();
    tauri::async_runtime::spawn_blocking(move || store.lock().unwrap().activate(id))
        .await
        .map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn workspace_view(studio: State<'_, Studio>, id: Uuid) -> Result<View> {
    studio.store.lock().unwrap().view(id)
}

#[tauri::command]
pub async fn save_workspace(
    studio: State<'_, Studio>,
    id: Uuid,
    script: String,
    settings: Settings,
    anchor: Option<usize>,
) -> Result<View> {
    let store = studio.store.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let split = spans(&script)?;
        store
            .lock()
            .unwrap()
            .edit(id, script, settings, split, anchor)
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub fn rename_workspace(studio: State<'_, Studio>, id: Uuid, title: String) -> Result<View> {
    studio.store.lock().unwrap().rename(id, title)
}

#[tauri::command]
pub async fn delete_workspace(studio: State<'_, Studio>, id: Uuid) -> Result<()> {
    let studio = studio.inner().clone();
    tauri::async_runtime::spawn_blocking(move || {
        let trash = {
            let job = studio.job.lock().unwrap();
            if job.running() && job.workspace == Some(id) {
                return Err("删除前请先取消此工作区的生成。".into());
            }
            studio.store.lock().unwrap().delete(id)?
        };
        fs::remove_dir_all(trash).map_err(|e| format!("工作区已关闭，音频清理未完成。{e}"))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[derive(Serialize)]
pub struct JobStatus {
    job: Job,
    revision: Option<u64>,
}

#[tauri::command]
pub fn job_status(studio: State<'_, Studio>, id: Option<Uuid>) -> JobStatus {
    let job = studio.job.lock().unwrap().clone();
    let revision = id.and_then(|id| studio.store.lock().unwrap().revision(id));
    JobStatus { job, revision }
}

#[tauri::command]
pub fn start_job(
    core: State<'_, Arc<Core>>,
    studio: State<'_, Studio>,
    id: Uuid,
    revision: u64,
    mode: String,
    segments: Vec<Uuid>,
) -> Result<Job> {
    let mut job = studio.job.lock().unwrap();
    if job.running() {
        return Err("正在生成其他文段。".into());
    }
    if core.snapshot()?.flags & READY == 0 {
        return Err("音色尚未载入。".into());
    }
    let profile = studio.profile.lock().unwrap().clone();
    let targets =
        studio
            .store
            .lock()
            .unwrap()
            .targets(id, revision, &mode, &segments, &profile.id)?;
    *job = Job {
        id: Some(Uuid::new_v4()),
        workspace: Some(id),
        phase: if targets.is_empty() {
            "done"
        } else {
            "running"
        },
        total: targets.len(),
        ..Job::default()
    };
    if !targets.is_empty() {
        let studio = studio.inner().clone();
        let core = core.inner().clone();
        tauri::async_runtime::spawn_blocking(move || {
            run_job(&studio, &core, id, targets, &profile.version)
        });
    }
    Ok(job.clone())
}

fn render(core: &Core, target: &Target, pending: &Path) -> Result<()> {
    let source = CString::new(target.input.text.as_str()).map_err(|_| "文稿含有空字符。")?;
    let path = path_arg(pending)?;
    accepted(unsafe {
        em_render_segment(
            core.0.as_ptr(),
            source.as_ptr(),
            target.input.settings.speed,
            path.as_ptr(),
        )
    })
}

fn await_render(core: &Core) -> Result<()> {
    loop {
        let raw = core.snapshot()?;
        if raw.flags & GENERATING == 0 {
            let message = text(&raw.message);
            return if message.is_empty() {
                Ok(())
            } else {
                Err(message)
            };
        }
        thread::sleep(Duration::from_millis(30));
    }
}

fn run_job(studio: &Studio, core: &Core, id: Uuid, targets: Vec<Target>, version: &str) {
    let pending = studio.store.lock().unwrap().pending(id);
    for target in targets {
        let started = {
            let mut job = studio.job.lock().unwrap();
            if job.phase == "cancelling" {
                break;
            }
            job.segment = Some(target.segment);
            let _ = fs::remove_file(&pending);
            render(core, &target, &pending)
        };
        let result = started.and_then(|_| await_render(core));
        let mut job = studio.job.lock().unwrap();
        if job.phase == "cancelling" {
            break;
        }
        let result = result.and_then(|_| {
            let wave = audio::Wave::open(&pending).map_err(|e| format!("音频未能保存。{e}"))?;
            let take = Take::completed(target.input.clone(), wave.frames, version.to_owned());
            drop(wave);
            studio
                .store
                .lock()
                .unwrap()
                .complete(id, &target, take, &pending)
        });
        match result {
            Ok(true) => job.done += 1,
            Ok(false) => {}
            Err(message) => {
                job.failed.push(target.segment);
                job.message = message;
            }
        }
        job.segment = None;
    }
    let _ = fs::remove_file(pending);
    let mut job = studio.job.lock().unwrap();
    job.segment = None;
    job.phase = if job.phase == "cancelling" {
        "cancelled"
    } else {
        "done"
    };
}

#[tauri::command]
pub fn cancel_job(core: State<'_, Arc<Core>>, studio: State<'_, Studio>) {
    studio.stop(&core);
}

#[tauri::command]
pub fn take_action(
    studio: State<'_, Studio>,
    id: Uuid,
    segment: Uuid,
    take: Uuid,
    delete: bool,
) -> Result<View> {
    studio.store.lock().unwrap().take(id, segment, take, delete)
}

#[tauri::command]
pub async fn take_audio(studio: State<'_, Studio>, id: Uuid, take: Uuid) -> Result<Response> {
    let store = studio.store.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let wave = store.lock().unwrap().wave(id, take)?;
        wave.wav()
            .map(Response::new)
            .map_err(|e| format!("无法播放此样本。{e}"))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn take_peaks(studio: State<'_, Studio>, id: Uuid, take: Uuid) -> Result<Vec<[i16; 2]>> {
    let store = studio.store.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let wave = store.lock().unwrap().wave(id, take)?;
        wave.peaks().map_err(|e| format!("无法读取波形。{e}"))
    })
    .await
    .map_err(|e| e.to_string())?
}

#[tauri::command]
pub async fn export_workspace(
    studio: State<'_, Studio>,
    id: Uuid,
    revision: u64,
    path: PathBuf,
) -> Result<()> {
    let store = studio.store.clone();
    tauri::async_runtime::spawn_blocking(move || {
        let (waves, speed) = {
            let mut store = store.lock().unwrap();
            store.check_export_path(&path)?;
            store.export(id, revision)?
        };
        audio::export(&path, waves, speed)
    })
    .await
    .map_err(|e| e.to_string())?
}
