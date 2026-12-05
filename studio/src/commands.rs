use crate::{
    audio, em_segment_spans, em_studio_begin, em_studio_end, em_studio_render, path_arg, text,
    workspace::{Result, Settings, Shared, Span, Store, Summary, Take, Target, View},
    Core,
};
use serde::Serialize;
use std::{
    collections::VecDeque,
    ffi::{c_void, CString},
    fs::{self, File},
    path::{Path, PathBuf},
    ptr::NonNull,
    sync::{
        atomic::{AtomicBool, Ordering},
        Arc, Condvar, Mutex,
    },
    thread,
};
use tauri::{ipc::Response, State};
use uuid::Uuid;

const READY: u32 = 2;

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
    active: Vec<Uuid>,
    queued: usize,
    phase: &'static str,
    done: usize,
    total: usize,
    failed: Vec<Uuid>,
    message: String,
}

#[derive(Default)]
pub struct Generation {
    status: Job,
    pending: VecDeque<Target>,
    active: Vec<(Uuid, Arc<AtomicBool>)>,
    closing: bool,
}

impl Generation {
    pub fn running(&self) -> bool {
        matches!(self.status.phase, "running" | "cancelling")
    }

    fn snapshot(&self) -> Job {
        Job {
            active: self.active.iter().map(|(segment, _)| *segment).collect(),
            queued: self.pending.len(),
            ..self.status.clone()
        }
    }

    fn claim(&mut self, operation: Uuid) -> Option<(Target, Arc<AtomicBool>)> {
        if self.status.id != Some(operation) || self.status.phase != "running" {
            return None;
        }
        let target = self.pending.pop_front()?;
        let cancelled = Arc::new(AtomicBool::new(false));
        self.active.push((target.segment, cancelled.clone()));
        Some((target, cancelled))
    }

    fn complete(&mut self, operation: Uuid, segment: Uuid, publish: impl FnOnce() -> Result<bool>) {
        if self.status.id != Some(operation) {
            return;
        }
        let Some(index) = self.active.iter().position(|(id, _)| *id == segment) else {
            return;
        };
        let (_, cancelled) = self.active.remove(index);
        if cancelled.load(Ordering::Relaxed) {
            return;
        }
        match publish() {
            Ok(true) => self.status.done += 1,
            Ok(false) => {}
            Err(message) => {
                self.status.failed.push(segment);
                self.status.message = message;
            }
        }
    }

    fn cancel(&mut self) {
        if self.status.phase == "running" && (!self.active.is_empty() || !self.pending.is_empty()) {
            self.status.phase = "cancelling";
            self.pending.clear();
            for (_, cancelled) in &self.active {
                cancelled.store(true, Ordering::Relaxed);
            }
        }
    }
}

#[derive(Clone)]
pub struct Studio {
    store: Shared,
    pub job: Arc<Mutex<Generation>>,
    drained: Arc<Condvar>,
    pub profile: Arc<Mutex<Profile>>,
    pub listening: Arc<AtomicBool>,
}

impl Studio {
    pub fn open(root: PathBuf) -> Result<Self> {
        Ok(Self {
            store: Arc::new(Mutex::new(Store::open(root)?)),
            job: Arc::new(Mutex::new(Generation::default())),
            drained: Arc::new(Condvar::new()),
            profile: Arc::new(Mutex::new(Profile::default())),
            listening: Arc::new(AtomicBool::new(false)),
        })
    }

    pub fn close(&self) {
        let mut generation = self.job.lock().unwrap();
        generation.closing = true;
        generation.cancel();
        drop(
            self.drained
                .wait_while(generation, |job| job.running())
                .unwrap(),
        );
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
            if job.running() && job.status.workspace == Some(id) {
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
    let job = studio.job.lock().unwrap().snapshot();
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
    if job.running() || job.closing {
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
    let operation = Uuid::new_v4();
    let native = if targets.is_empty() {
        None
    } else {
        Some(NativeJob::begin(core.inner().clone())?)
    };
    job.status = Job {
        id: Some(operation),
        workspace: Some(id),
        phase: if targets.is_empty() {
            "done"
        } else {
            "running"
        },
        total: targets.len(),
        ..Job::default()
    };
    job.pending = targets.into();
    if let Some(native) = native {
        let studio = studio.inner().clone();
        tauri::async_runtime::spawn_blocking(move || {
            run_job(&studio, native, operation, id, &profile.version)
        });
    }
    Ok(job.snapshot())
}

struct NativeJob {
    handle: NonNull<c_void>,
    contexts: usize,
    _core: Arc<Core>,
}

// The native lease pins the loaded engine; Rust joins all synchronous render calls
// before ending the lease. Each call owns its callback state and error buffer.
unsafe impl Send for NativeJob {}
unsafe impl Sync for NativeJob {}

impl Drop for NativeJob {
    fn drop(&mut self) {
        unsafe { em_studio_end(self.handle.as_ptr()) }
    }
}

impl NativeJob {
    fn begin(core: Arc<Core>) -> Result<Self> {
        let mut contexts = 0;
        let handle = NonNull::new(unsafe { em_studio_begin(core.0.as_ptr(), &mut contexts) })
            .ok_or("音色尚未载入，或其他朗读正在进行。")?;
        Ok(Self {
            handle,
            contexts: contexts as usize,
            _core: core,
        })
    }

    fn render(
        &self,
        target: &Target,
        task: Uuid,
        pending: &Path,
        cancelled: &AtomicBool,
    ) -> Result<()> {
        extern "C" fn check(context: *const c_void) -> i32 {
            i32::from(unsafe { &*context.cast::<AtomicBool>() }.load(Ordering::Relaxed))
        }
        let source = CString::new(target.input.text.as_str()).map_err(|_| "文稿含有空字符。")?;
        let path = path_arg(pending)?;
        let mut message = [0; 1024];
        let code = unsafe {
            em_studio_render(
                self.handle.as_ptr(),
                source.as_ptr(),
                target.input.settings.speed,
                (task.as_u128() >> 96) as u32,
                path.as_ptr(),
                check,
                std::ptr::from_ref(cancelled).cast(),
                message.as_mut_ptr(),
            )
        };
        match code {
            1 => Ok(()),
            -1 => Err(text(&message)),
            _ => Err("本地引擎出错。".into()),
        }
    }
}

fn run_job(studio: &Studio, native: NativeJob, operation: Uuid, workspace: Uuid, version: &str) {
    let next = || {
        let Some((target, cancelled)) = studio.job.lock().unwrap().claim(operation) else {
            return false;
        };
        let task = Uuid::new_v4();
        let pending = studio.store.lock().unwrap().pending(workspace, task);
        let rendered = native
            .render(&target, task, &pending, &cancelled)
            .and_then(|_| {
                let wave = audio::Wave::open(&pending).map_err(|e| format!("音频未能保存。{e}"))?;
                Ok(Take::completed(
                    target.input.clone(),
                    wave.frames,
                    version.to_owned(),
                ))
            });
        // The metadata commit and cancellation share one lock. A WAV written to a
        // temporary path is only a candidate, even if a model finished before cancel.
        studio
            .job
            .lock()
            .unwrap()
            .complete(operation, target.segment, || {
                studio
                    .store
                    .lock()
                    .unwrap()
                    .complete(workspace, &target, rendered?, &pending)
            });
        let _ = fs::remove_file(pending);
        true
    };
    run_segments(native.contexts, next, || {
        studio.job.lock().unwrap().pending.len()
    });
    drop(native);
    let mut job = studio.job.lock().unwrap();
    job.status.phase = if job.status.phase == "cancelling" {
        "cancelled"
    } else {
        "done"
    };
    studio.drained.notify_all();
}

fn run_segments(contexts: usize, next: impl Fn() -> bool + Sync, pending: impl FnOnce() -> usize) {
    // Let the first required take become playable before later segments use the sessions.
    next();
    let workers = contexts.min(pending());
    if workers > 0 {
        let drain = || while next() {};
        thread::scope(|scope| {
            for _ in 1..workers {
                // If the OS cannot start a thread, the remaining workers drain the queue.
                let _ = thread::Builder::new().spawn_scoped(scope, &drain);
            }
            drain();
        });
    }
}

#[tauri::command]
pub fn cancel_job(studio: State<'_, Studio>) {
    studio.job.lock().unwrap().cancel();
}

#[cfg(test)]
mod tests;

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
