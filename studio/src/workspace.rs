use crate::audio::Wave;
use serde::{Deserialize, Serialize};
use std::{
    collections::{HashMap, HashSet, VecDeque},
    fs::{self, File, OpenOptions},
    io::{self, BufReader, BufWriter, Write},
    os::windows::fs::OpenOptionsExt,
    path::{Path, PathBuf},
    sync::{Arc, Mutex},
    time::{SystemTime, UNIX_EPOCH},
};
use uuid::Uuid;

#[cfg(test)]
mod tests;

pub type Shared = Arc<Mutex<Store>>;
pub type Result<T> = std::result::Result<T, String>;
const SCHEMA: u32 = 1;
const TAKES: usize = 5;
const ARCHIVED: usize = 128;

fn now() -> u64 {
    SystemTime::now()
        .duration_since(UNIX_EPOCH)
        .unwrap_or_default()
        .as_millis() as u64
}

fn normal_speed() -> f64 {
    1.0
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq)]
#[serde(default)]
pub struct Settings {
    pub voice: String,
    pub speed: f64,
}

impl Default for Settings {
    fn default() -> Self {
        Self {
            voice: String::new(),
            speed: normal_speed(),
        }
    }
}

#[derive(Clone, Debug, Deserialize, Serialize, PartialEq)]
pub struct Input {
    pub text: String,
    #[serde(flatten)]
    pub settings: Settings,
}

#[derive(Clone, Deserialize, Serialize)]
pub struct Take {
    pub id: Uuid,
    pub input: Input,
    pub frames: u64,
    #[serde(default)]
    pub created: u64,
    #[serde(default)]
    pub application: String,
    #[serde(default)]
    pub voice_version: String,
    #[serde(default)]
    pub preferred: bool,
}

impl Take {
    pub fn completed(input: Input, frames: u64, voice_version: String) -> Self {
        Self {
            id: Uuid::new_v4(),
            input,
            frames,
            created: now(),
            application: crate::build_version().into(),
            voice_version,
            preferred: true,
        }
    }
}

#[derive(Clone, Debug, Deserialize, Serialize)]
pub struct Span {
    pub start: usize,
    pub end: usize,
    pub text: String,
}

#[derive(Clone, Deserialize, Serialize)]
struct Segment {
    id: Uuid,
    #[serde(flatten)]
    span: Span,
    #[serde(default, skip_serializing_if = "Vec::is_empty")]
    takes: Vec<Take>,
}

impl Segment {
    fn selected(&self, settings: &Settings) -> Option<&Take> {
        self.takes.iter().find(|take| {
            take.preferred && take.input.text == self.span.text && &take.input.settings == settings
        })
    }

    fn add(&mut self, take: Take, settings: &Settings) {
        let preserve = self
            .selected(settings)
            .filter(|prior| prior.input != take.input)
            .map(|prior| prior.id);
        for prior in &mut self.takes {
            if prior.input == take.input {
                prior.preferred = false;
            }
        }
        self.takes.insert(0, take);
        if self.takes.len() > TAKES {
            let index = self
                .takes
                .iter()
                .rposition(|prior| Some(prior.id) != preserve)
                .unwrap();
            self.takes.remove(index);
        }
    }
}

#[derive(Clone, Deserialize, Serialize)]
struct Document {
    schema: u32,
    id: Uuid,
    #[serde(default)]
    title: String,
    #[serde(default)]
    script: String,
    #[serde(default)]
    settings: Settings,
    #[serde(default)]
    created: u64,
    #[serde(default)]
    modified: u64,
    #[serde(default)]
    segments: Vec<Segment>,
    #[serde(default)]
    archived: Vec<Segment>,
    #[serde(skip)]
    revision: u64,
}

impl Document {
    fn new(voice: String) -> Self {
        let timestamp = now();
        Self {
            schema: SCHEMA,
            id: Uuid::new_v4(),
            title: String::new(),
            script: String::new(),
            settings: Settings { voice, speed: 1.0 },
            created: timestamp,
            modified: timestamp,
            segments: Vec::new(),
            archived: Vec::new(),
            revision: 0,
        }
    }

    fn title(&self) -> String {
        if !self.title.is_empty() {
            return self.title.clone();
        }
        let mut title = String::new();
        let mut remaining = 24;
        for word in self.script.split_whitespace() {
            if !title.is_empty() {
                title.push(' ');
                remaining -= 1;
            }
            let mut written = 0;
            title.extend(word.chars().take(remaining).inspect(|_| written += 1));
            remaining -= written;
            if remaining == 0 {
                break;
            }
        }
        if title.is_empty() {
            "未命名工作区".into()
        } else {
            title
        }
    }

    fn asset_ids(&self) -> HashSet<Uuid> {
        self.segments
            .iter()
            .chain(&self.archived)
            .flat_map(|segment| segment.takes.iter().map(|take| take.id))
            .collect()
    }

    fn reconcile(&mut self, script: String, spans: Vec<Span>, anchor: Option<usize>) {
        let (prefix, old_suffix, new_suffix) = edit_edges(&self.script, &script, anchor);
        let mut old: Vec<_> = std::mem::take(&mut self.segments)
            .into_iter()
            .map(Some)
            .collect();
        let mut positions = HashMap::new();
        for (index, segment) in old.iter().flatten().enumerate() {
            let span = &segment.span;
            if span.end <= prefix {
                positions.insert((span.start, span.end), index);
            } else if span.start >= old_suffix {
                positions.insert(
                    (
                        new_suffix + span.start - old_suffix,
                        new_suffix + span.end - old_suffix,
                    ),
                    index,
                );
            }
        }
        let mut next: Vec<_> = spans
            .iter()
            .map(|span| {
                let index = *positions.get(&(span.start, span.end))?;
                let matched = old[index].as_ref()?;
                (matched.span.text == span.text)
                    .then(|| old[index].take())
                    .flatten()
            })
            .collect();
        let mut matching: HashMap<String, VecDeque<Segment>> = HashMap::new();
        let original: HashSet<_> = old.iter().flatten().map(|segment| segment.id).collect();
        for segment in old.into_iter().flatten().chain(self.archived.drain(..)) {
            matching
                .entry(segment.span.text.clone())
                .or_default()
                .push_back(segment);
        }
        for (result, span) in next.iter_mut().zip(&spans) {
            if result.is_none() {
                *result = matching.get_mut(&span.text).and_then(VecDeque::pop_front);
            }
        }
        // A one-for-one replacement keeps the slot and its old takes. Split,
        // merge and multi-segment edits claim only exact occurrences.
        let mut unmatched = next.iter_mut().filter(|slot| slot.is_none());
        if let Some(slot) = unmatched.next() {
            if unmatched.next().is_none() {
                let mut remaining = matching
                    .values()
                    .flatten()
                    .filter(|segment| original.contains(&segment.id));
                if let Some(prior) = remaining.next() {
                    if remaining.next().is_none() {
                        let (text, id) = (prior.span.text.clone(), prior.id);
                        let choices = matching.get_mut(&text).unwrap();
                        let index = choices.iter().position(|segment| segment.id == id).unwrap();
                        *slot = choices.remove(index);
                    }
                }
            }
        }
        self.segments = next
            .into_iter()
            .zip(spans)
            .map(|(segment, span)| {
                let mut segment = segment.unwrap_or_else(|| Segment {
                    id: Uuid::new_v4(),
                    span: span.clone(),
                    takes: Vec::new(),
                });
                segment.span = span;
                segment
            })
            .collect();
        self.archived = matching
            .into_values()
            .flatten()
            .filter(|segment| !segment.takes.is_empty())
            .collect();
        self.archived
            .sort_by_key(|segment| (std::cmp::Reverse(segment.takes[0].created), segment.id));
        self.archived.truncate(ARCHIVED);
        self.script = script;
    }
}

// Work in the browser's UTF-16 coordinate system, accumulating only at scalar boundaries.
fn edit_edges(old: &str, new: &str, anchor: Option<usize>) -> (usize, usize, usize) {
    let old_len = old.encode_utf16().count();
    let new_len = new.encode_utf16().count();
    if old == new {
        return (old_len, old_len, new_len);
    }
    let mut prefix = 0;
    for (a, b) in old.chars().zip(new.chars()) {
        if a != b || prefix + a.len_utf16() > anchor.unwrap_or(usize::MAX) {
            break;
        }
        prefix += a.len_utf16();
    }
    let mut suffix = 0;
    for (a, b) in old.chars().rev().zip(new.chars().rev()) {
        if a != b || prefix + suffix + a.len_utf16() > old_len.min(new_len) {
            break;
        }
        suffix += a.len_utf16();
    }
    (prefix, old_len - suffix, new_len - suffix)
}

#[derive(Serialize)]
pub struct Summary {
    id: Uuid,
    title: String,
    modified: u64,
}

#[derive(Serialize)]
pub struct TakeView {
    id: Uuid,
    frames: u64,
    created: u64,
    application: String,
    voice_version: String,
    applicable: bool,
    available: bool,
}

#[derive(Serialize)]
pub struct SegmentView {
    id: Uuid,
    start: usize,
    end: usize,
    selected: Option<Uuid>,
    stale: bool,
    takes: Vec<TakeView>,
}

#[derive(Serialize)]
pub struct View {
    id: Uuid,
    title: String,
    script: String,
    settings: Settings,
    segments: Vec<SegmentView>,
    revision: u64,
}

#[derive(Clone)]
pub struct Target {
    pub segment: Uuid,
    pub input: Input,
    span: Span,
}

#[cfg(test)]
impl Target {
    pub(crate) fn for_segment(segment: Uuid) -> Self {
        let text = "早上好";
        Self {
            segment,
            input: Input {
                text: text.into(),
                settings: Settings::default(),
            },
            span: Span {
                start: 0,
                end: text.chars().count(),
                text: text.into(),
            },
        }
    }
}

pub struct Store {
    root: PathBuf,
    docs: HashMap<Uuid, Document>,
    broken: HashSet<Uuid>,
    checked: HashSet<Uuid>,
    pub active: Option<Uuid>,
    pub warnings: usize,
    _lock: File,
}

fn io_error(e: io::Error) -> String {
    format!("无法读写工作区文件。{e}")
}

pub fn atomic_write(
    path: &Path,
    write: impl FnOnce(&mut BufWriter<File>) -> io::Result<()>,
) -> io::Result<()> {
    let pending = path.with_file_name(format!(".manbolize-{}.tmp", Uuid::new_v4()));
    let result = (|| {
        let mut out = BufWriter::new(
            OpenOptions::new()
                .write(true)
                .create_new(true)
                .open(&pending)?,
        );
        write(&mut out)?;
        out.flush()?;
        out.get_ref().sync_all()?;
        drop(out);
        fs::rename(&pending, path)
    })();
    if result.is_err() {
        let _ = fs::remove_file(pending);
    }
    result
}

fn save_json(path: &Path, data: &impl Serialize) -> Result<()> {
    atomic_write(path, |out| Ok(serde_json::to_writer(out, data)?)).map_err(io_error)
}

fn read_document(path: &Path, id: Uuid) -> Option<Document> {
    let doc: Document = serde_json::from_reader(BufReader::new(File::open(path).ok()?)).ok()?;
    if doc.schema != SCHEMA || doc.id != id {
        return None;
    }
    let text: Vec<_> = doc.script.encode_utf16().collect();
    let mut last = 0;
    let mut ids = HashSet::new();
    for segment in &doc.segments {
        let span = &segment.span;
        if last > span.start
            || text
                .get(span.start..span.end)?
                .iter()
                .copied()
                .ne(span.text.encode_utf16())
            || !ids.insert(segment.id)
        {
            return None;
        }
        last = span.end;
    }
    Some(doc)
}

fn remove_partials(path: &Path) {
    for entry in fs::read_dir(path).into_iter().flatten().flatten() {
        let name = entry.file_name();
        let name = name.to_string_lossy();
        if name.ends_with(".tmp")
            && (name.starts_with(".manbolize-") || name.starts_with("Manbolize-{"))
        {
            let _ = fs::remove_file(entry.path());
        }
    }
}

impl Store {
    pub fn open(root: PathBuf) -> Result<Self> {
        fs::create_dir_all(&root).map_err(io_error)?;
        let lock = OpenOptions::new()
            .write(true)
            .create(true)
            .truncate(false)
            .share_mode(0)
            .open(root.join("studio.lock"))
            .map_err(|e| format!("无法打开工作区目录，请检查 Studio 是否已运行。{e}"))?;
        remove_partials(&root);
        let mut docs = HashMap::new();
        let mut warnings = 0;
        for entry in fs::read_dir(&root).map_err(io_error)?.flatten() {
            let name = entry.file_name();
            let name = name.to_string_lossy();
            let Some(id) = name
                .strip_prefix("workspace-")
                .and_then(|s| Uuid::parse_str(s).ok())
            else {
                continue;
            };
            if !entry.file_type().is_ok_and(|kind| kind.is_dir()) {
                continue;
            }
            let path = entry.path();
            if let Some(doc) = read_document(&path.join("workspace.json"), id) {
                remove_partials(&path);
                remove_partials(&path.join("audio"));
                let assets = doc.asset_ids();
                for file in fs::read_dir(path.join("audio"))
                    .into_iter()
                    .flatten()
                    .flatten()
                {
                    if file.file_name() == "render.pending" {
                        let _ = fs::remove_file(file.path());
                    }
                    // A WAV without committed metadata may be the only surviving result of a crash.
                    // Keep it available for manual recovery.
                    if file.path().extension().is_some_and(|ext| ext == "wav")
                        && file
                            .path()
                            .file_stem()
                            .and_then(|v| v.to_str())
                            .and_then(|v| Uuid::parse_str(v).ok())
                            .is_some_and(|id| !assets.contains(&id))
                    {
                        warnings += 1;
                    }
                }
                docs.insert(id, doc);
            } else {
                warnings += 1;
            }
        }
        let active = File::open(root.join("active.json"))
            .ok()
            .and_then(|file| serde_json::from_reader::<_, Uuid>(file).ok())
            .filter(|id| docs.contains_key(id))
            .or_else(|| {
                docs.values()
                    .max_by_key(|doc| doc.modified)
                    .map(|doc| doc.id)
            });
        Ok(Self {
            root,
            docs,
            broken: HashSet::new(),
            checked: HashSet::new(),
            active,
            warnings,
            _lock: lock,
        })
    }

    fn folder(&self, id: Uuid) -> PathBuf {
        self.root.join(format!("workspace-{id}"))
    }

    pub fn asset(&self, workspace: Uuid, id: Uuid) -> PathBuf {
        self.folder(workspace)
            .join("audio")
            .join(format!("{id}.wav"))
    }

    pub fn pending(&self, workspace: Uuid, task: Uuid) -> PathBuf {
        self.folder(workspace)
            .join("audio")
            .join(format!(".manbolize-render-{task}.tmp"))
    }

    pub fn revision(&self, id: Uuid) -> Option<u64> {
        self.docs.get(&id).map(|doc| doc.revision)
    }

    pub fn check_export_path(&self, path: &Path) -> Result<()> {
        let root = self.root.canonicalize().map_err(io_error)?;
        let parent = path
            .parent()
            .ok_or("请选择导出目录。")?
            .canonicalize()
            .map_err(io_error)?;
        if parent.starts_with(root) {
            return Err("请选择工作区数据目录之外的导出位置。".into());
        }
        Ok(())
    }

    fn doc(&self, id: Uuid) -> Result<&Document> {
        self.docs.get(&id).ok_or_else(|| "工作区不存在。".into())
    }

    fn commit(&mut self, mut next: Document, activity: bool) -> Result<()> {
        let id = next.id;
        let removed = self.docs.get(&id).map(|prior| {
            let referenced = next.asset_ids();
            prior
                .asset_ids()
                .into_iter()
                .filter(|id| !referenced.contains(id))
                .collect::<Vec<_>>()
        });
        next.revision += 1;
        if activity {
            next.modified = now();
        }
        save_json(&self.folder(id).join("workspace.json"), &next)?;
        self.docs.insert(id, next);
        for take in removed.into_iter().flatten() {
            let _ = fs::remove_file(self.asset(id, take));
            self.broken.remove(&take);
            self.checked.remove(&take);
        }
        Ok(())
    }

    pub fn summaries(&self) -> Vec<Summary> {
        let mut list: Vec<_> = self
            .docs
            .values()
            .map(|doc| Summary {
                id: doc.id,
                title: doc.title(),
                modified: doc.modified,
            })
            .collect();
        list.sort_by_key(|entry| (std::cmp::Reverse(entry.modified), entry.id));
        list
    }

    pub fn create(&mut self, voice: String) -> Result<View> {
        let doc = Document::new(voice);
        let id = doc.id;
        fs::create_dir_all(self.folder(id).join("audio")).map_err(io_error)?;
        self.commit(doc, false)?;
        self.activate(id)
    }

    pub fn activate(&mut self, id: Uuid) -> Result<View> {
        let doc = self.doc(id)?;
        if doc.segments.is_empty() && !doc.script.is_empty() {
            let spans = crate::commands::spans(&doc.script)?;
            if !spans.is_empty() {
                let mut next = doc.clone();
                next.reconcile(doc.script.clone(), spans, None);
                self.commit(next, false)?;
            }
        }
        let assets: Vec<_> = self
            .doc(id)?
            .segments
            .iter()
            .chain(&self.doc(id)?.archived)
            .flat_map(|segment| segment.takes.iter().map(|take| (take.id, take.frames)))
            .collect();
        for (take, frames) in assets {
            if self.checked.insert(take)
                && !Wave::open(&self.asset(id, take)).is_ok_and(|wave| wave.frames == frames)
            {
                self.broken.insert(take);
            }
        }
        save_json(&self.root.join("active.json"), &id)?;
        self.active = Some(id);
        self.view(id)
    }

    pub fn rename(&mut self, id: Uuid, title: String) -> Result<View> {
        let mut doc = self.doc(id)?.clone();
        doc.title = title.trim().chars().take(96).collect();
        self.commit(doc, true)?;
        self.view(id)
    }

    pub fn delete(&mut self, id: Uuid) -> Result<PathBuf> {
        let assets = self.doc(id)?.asset_ids();
        let trash = self.root.join(format!(".deleted-{id}"));
        fs::rename(self.folder(id), &trash).map_err(io_error)?;
        self.docs.remove(&id);
        for take in assets {
            self.checked.remove(&take);
            self.broken.remove(&take);
        }
        if self.active == Some(id) {
            self.active = None;
        }
        Ok(trash)
    }

    pub fn edit(
        &mut self,
        id: Uuid,
        script: String,
        settings: Settings,
        spans: Vec<Span>,
        anchor: Option<usize>,
    ) -> Result<View> {
        let prior = self.doc(id)?;
        if prior.script != script || prior.settings != settings {
            let mut doc = prior.clone();
            if doc.script != script {
                doc.reconcile(script, spans, anchor);
            }
            doc.settings = settings;
            self.commit(doc, true)?;
        }
        self.view(id)
    }

    pub fn view(&self, id: Uuid) -> Result<View> {
        let doc = self.doc(id)?;
        Ok(View {
            id,
            title: doc.title(),
            script: doc.script.clone(),
            settings: doc.settings.clone(),
            revision: doc.revision,
            segments: doc
                .segments
                .iter()
                .map(|segment| {
                    let selected = segment
                        .selected(&doc.settings)
                        .filter(|take| !self.broken.contains(&take.id))
                        .map(|take| take.id);
                    SegmentView {
                        id: segment.id,
                        start: segment.span.start,
                        end: segment.span.end,
                        selected,
                        stale: selected.is_none() && !segment.takes.is_empty(),
                        takes: segment
                            .takes
                            .iter()
                            .map(|take| TakeView {
                                id: take.id,
                                frames: take.frames,
                                created: take.created,
                                application: take.application.clone(),
                                voice_version: take.voice_version.clone(),
                                applicable: take.input.text == segment.span.text
                                    && take.input.settings == doc.settings,
                                available: !self.broken.contains(&take.id),
                            })
                            .collect(),
                    }
                })
                .collect(),
        })
    }

    pub fn targets(
        &self,
        id: Uuid,
        revision: u64,
        mode: &str,
        ids: &[Uuid],
        voice: &str,
    ) -> Result<Vec<Target>> {
        let doc = self.doc(id)?;
        if doc.revision != revision {
            return Err("文稿已更新，请重试。".into());
        }
        if doc.settings.voice != voice || voice.is_empty() {
            return Err("请载入与工作区相同的音色，或在合成设置中更改工作区音色。".into());
        }
        if !(0.75..=1.5).contains(&doc.settings.speed) {
            return Err("此工作区的语速无法用于合成，请选择支持的语速。".into());
        }
        if !matches!(mode, "missing" | "selected" | "all") {
            return Err("无效的生成方式。".into());
        }
        let ids: HashSet<_> = ids.iter().copied().collect();
        Ok(doc
            .segments
            .iter()
            .filter(|segment| match mode {
                "all" => true,
                "selected" => ids.contains(&segment.id),
                _ => segment
                    .selected(&doc.settings)
                    .is_none_or(|take| self.broken.contains(&take.id)),
            })
            .map(|segment| Target {
                segment: segment.id,
                span: segment.span.clone(),
                input: Input {
                    text: segment.span.text.clone(),
                    settings: doc.settings.clone(),
                },
            })
            .collect())
    }

    pub fn complete(
        &mut self,
        id: Uuid,
        target: &Target,
        take: Take,
        pending: &Path,
    ) -> Result<bool> {
        let mut doc = self.doc(id)?.clone();
        let settings = doc.settings.clone();
        if let Some(segment) = doc
            .segments
            .iter_mut()
            .chain(&mut doc.archived)
            .find(|segment| segment.id == target.segment)
        {
            segment.add(take.clone(), &settings);
        } else {
            doc.archived.insert(
                0,
                Segment {
                    id: target.segment,
                    span: target.span.clone(),
                    takes: vec![take.clone()],
                },
            );
            doc.archived.truncate(ARCHIVED);
        }
        let path = self.asset(id, take.id);
        let take_id = take.id;
        fs::rename(pending, &path).map_err(io_error)?;
        // A completed WAV survives for recovery if metadata cannot be committed.
        self.commit(doc, true)?;
        self.checked.insert(take_id);
        Ok(true)
    }

    pub fn take(
        &mut self,
        id: Uuid,
        segment_id: Uuid,
        take_id: Uuid,
        delete: bool,
    ) -> Result<View> {
        let mut doc = self.doc(id)?.clone();
        let segment = doc
            .segments
            .iter_mut()
            .find(|segment| segment.id == segment_id)
            .ok_or("找不到这个文段。")?;
        let index = segment
            .takes
            .iter()
            .position(|take| take.id == take_id)
            .ok_or("找不到这个样本。")?;
        if delete {
            if segment
                .selected(&doc.settings)
                .is_some_and(|take| take.id == take_id)
            {
                return Err("请先选择另一条样本。".into());
            }
            segment.takes.remove(index);
        } else {
            let input = segment.takes[index].input.clone();
            if input.settings != doc.settings
                || input.text != segment.span.text
                || self.broken.contains(&take_id)
            {
                return Err("此样本不适用于当前文稿和设置。".into());
            }
            for take in &mut segment.takes {
                if take.input == input {
                    take.preferred = take.id == take_id;
                }
            }
        }
        self.commit(doc, true)?;
        self.view(id)
    }

    pub fn wave(&mut self, id: Uuid, take: Uuid) -> Result<Wave> {
        let frames = self
            .doc(id)?
            .segments
            .iter()
            .flat_map(|segment| &segment.takes)
            .find(|item| item.id == take)
            .ok_or("找不到这个样本。")?
            .frames;
        match Wave::open(&self.asset(id, take)) {
            Ok(wave) if wave.frames == frames => Ok(wave),
            _ => {
                self.broken.insert(take);
                self.docs.get_mut(&id).unwrap().revision += 1;
                Err("样本文件丢失或损坏。".into())
            }
        }
    }

    pub fn export(&mut self, id: Uuid, revision: u64) -> Result<(Vec<Wave>, f64)> {
        let doc = self.doc(id)?;
        if doc.revision != revision || doc.segments.is_empty() {
            return Err("请先完成当前文稿的分段和生成。".into());
        }
        let selected: Option<Vec<_>> = doc
            .segments
            .iter()
            .map(|segment| segment.selected(&doc.settings).map(|take| take.id))
            .collect();
        let selected = selected.ok_or("还有文段缺少可用于导出的音频。")?;
        let speed = doc.settings.speed;
        let waves = selected
            .into_iter()
            .map(|take| self.wave(id, take))
            .collect::<Result<Vec<_>>>()?;
        Ok((waves, speed))
    }
}
