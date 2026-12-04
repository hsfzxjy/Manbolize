"use strict";

const { invoke } = window.__TAURI__.core;
const ui = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const flags = { loading: 1, ready: 2, httpBusy: 128, intel: 256 };
const rate = 32000;
const mirror = ui.decorations.appendChild(document.createTextNode(""));
let state = { flags: flags.loading, profile: {} };
let workspace, settings, profilePath, catalog;
let job = {};
let notice = "", error = "";
let busy = false, changing = false, composing = false, closing = false;
let draft = 0, saved = 0, submitted, anchor, before, saving;
let debounce, deadline, catalogPending;
let decorated = [], selected = [], clipById = new Map();
let clips = [], clipWidth = 0, totalFrames = 0, validCount = 0;
let decorationFrame = 0, drawFrame = 0, renderedCursor, seek, dialogAction;
let takeListKey = "", catalogKey = "";
let autoStarted = true, hasText = false;
const envelope = new Map();
const inFlight = new Set();

const has = flag => Boolean(state.flags & flag);
const running = () => ["running", "cancelling"].includes(job.phase);
const generatingHere = () => running() && job.workspace === workspace?.id;
const exact = () => Boolean(workspace && draft === saved && !composing);
const currentSegment = () => selected.length === 1 ? clipById.get(selected[0])?.segment : null;
const takeFor = (segment, id) => segment?.takes.find(take => take.id === id && take.available);
const selectedTake = segment => takeFor(segment, segment?.selected);

const playback = new SegmentPlayback({
    audio: take => invoke("take_audio", { id: workspace.id, take }),
    resolve: (id, alternate) => {
        if (!exact() && !decorated.some(segment => segment.id === id)) return null;
        const segment = clipById.get(id)?.segment;
        if (!segment || settings.speed !== workspace.settings.speed || settings.voice !== workspace.settings.voice) return null;
        return (alternate ? takeFor(segment, alternate) : selectedTake(segment))?.id;
    },
    generating: generatingHere,
    gap: () => {
        const speed = workspace?.settings.speed;
        return (catalog?.gap_ms ?? 150) / 1000 / (speed >= 0.75 && speed <= 1.5 ? speed : 1);
    },
    update: () => {
        const cursor = playback.cursor?.id;
        if (cursor !== renderedCursor) {
            renderedCursor = cursor;
            updateHighlights();
            revealClip(cursor);
        }
        renderTransport();
        requestDraw();
    },
    error: report,
});

function report(message) {
    error = String(message);
    render();
}

async function perform(work) {
    error = notice = "";
    try {
        await work();
    } catch (failure) {
        report(failure);
    } finally {
        render();
    }
}

function time(frames) {
    const tenths = Math.floor(frames * 10 / rate);
    const minutes = String(Math.floor(tenths / 600)).padStart(2, "0");
    const seconds = String(Math.floor(tenths / 10) % 60).padStart(2, "0");
    return `${minutes}:${seconds}.${tenths % 10}`;
}

function renderTransport() {
    const cursor = playback.active ? playback.cursor : seek ?? playback.cursor;
    const clip = clipById.get(cursor?.id);
    ui.position.textContent = time((clip?.framesBefore ?? 0) + (cursor?.seconds ?? 0) * rate);
    ui.available.textContent = exact() ? time(totalFrames) : "—";
    ui.play.disabled = !playback.active && (!exact() || !clips[0]?.take && !seek && !generatingHere());
    ui.play.textContent = playback.state === "paused" ? "继续播放" : playback.active ? "暂停" : "播放全文";
    ui.stop.disabled = !playback.cursor && !seek;
    const label = {
        playing: "播放中", waiting: "等待下一段音频", paused: "已暂停",
        ended: "播放完毕", gap: "在缺失文段处停止", stopped: totalFrames ? "已停止" : "无音频",
    }[playback.state];
    if (ui["transport-state"].textContent !== label) ui["transport-state"].textContent = label;
}

function render() {
    const ready = has(flags.ready), loading = has(flags.loading), apiOn = Boolean(state.port);
    const canGenerate = ready && !running() && !changing && !busy && hasText && !composing;
    ui.generate.disabled = !canGenerate;
    ui["regenerate-selected"].disabled = !canGenerate || !selected.length;
    ui["regenerate-all"].disabled = !canGenerate;
    ui.cancel.disabled = job.phase !== "running";
    ui.cancel.textContent = job.phase === "cancelling" ? "正在取消…" : "取消生成";
    ui.open.disabled = !workspace || busy || changing;
    ui.export.disabled = busy || changing || !exact() || !clips.length || validCount !== clips.length;
    ui.export.title = ui.export.disabled ? "所有文段生成后可导出全文" : "保存 WAV（Ctrl+S）";
    ui.profile.disabled = ui.device.disabled = loading || running() || apiOn || has(flags.httpBusy) || busy;
    ui.device.value = has(flags.intel) || loading && !state.voice ? "intel" : "cpu";
    ui.profile.textContent = loading ? "载入中…" : state.voice || "选择音色…";
    ui.speed.disabled = !workspace || changing;
    ui["use-voice"].hidden = !ready || !settings?.voice || settings.voice === state.profile.id;
    ui["use-voice"].title = settings?.voice ? `工作区音色：${settings.voice}` : "";
    ui.port.disabled = apiOn || has(flags.httpBusy);
    ui.http.disabled = has(flags.httpBusy) || (!ready && !apiOn);
    ui.http.textContent = apiOn ? "停止" : "启动";
    ui["api-status"].textContent = has(flags.httpBusy) ? "处理中" : apiOn ? "监听中" : "关闭";
    ui["api-address"].textContent = apiOn ? `127.0.0.1:${state.port}` : "";
    const segment = currentSegment();
    ui.audition.disabled = !selectedTake(segment);
    ui.takes.hidden = !segment?.takes.length;
    ui["rename-workspace"].disabled = !workspace || changing;
    ui["delete-workspace"].disabled = !workspace || changing || generatingHere();
    ui["new-workspace"].disabled = changing;
    ui.segments.textContent = `${validCount} / ${clips.length} 段`;
    ui.empty.hidden = Boolean(clips.length);
    const progress = job.total ? `${job.done} / ${job.total} 段` : "";
    const message = error || (job.phase === "cancelling" ? "正在等待当前推理停止…" :
        running() ? `正在生成 ${progress}${generatingHere() ? "" : " · 另一工作区"}` :
        notice || (job.workspace === workspace?.id && job.failed?.length ?
            `${job.failed.length} 段生成失败 · ${job.message}` :
            job.workspace === workspace?.id && job.phase === "cancelled" ? `生成已取消 · 已保存 ${job.done} 段` :
            !exact() && hasText ? "正在更新分段…" : loading ? "正在载入音色…" :
            !ready ? state.message || "音色不可用" : "就绪"));
    if (ui.status.textContent !== message) ui.status.textContent = message;
    ui.status.title = message;
    ui.status.classList.toggle("error", Boolean(error || !running() && job.failed?.length && job.workspace === workspace?.id));
    ui.backend.textContent = !has(flags.intel) ? "仅 CPU · 32 kHz 单声道" : state.devices ? `${state.devices} · 32 kHz 单声道` : "离线 · 32 kHz 单声道";
    ui.backend.title = state.fallback || `AI Boost ${state.npu_runs ?? 0} · Arc ${state.gpu_runs ?? 0}`;
    renderTransport();
    if (ui.takes.open) renderTakes();
}

function syncMirror() {
    ui.decorations.style.width = `${ui.text.clientWidth}px`;
    ui.decorations.scrollTop = ui.text.scrollTop;
    ui.decorations.scrollLeft = ui.text.scrollLeft;
}

function setHighlights(name, segments) {
    const registry = CSS.highlights;
    if (!registry) return;
    const hilite = new Highlight();
    for (const { start, end } of segments) {
        if (start >= end || end > mirror.length) continue;
        const range = new Range();
        range.setStart(mirror, start);
        range.setEnd(mirror, end);
        hilite.add(range);
    }
    registry.set(`segment-${name}`, hilite);
}

function updateHighlights() {
    const ids = new Set(selected);
    setHighlights("generating", decorated.filter(segment => generatingHere() && segment.id === job.segment));
    setHighlights("selection", decorated.filter(segment => ids.has(segment.id)));
    setHighlights("playing", decorated.filter(segment => segment.id === playback.cursor?.id));
}

function requestDecorations() {
    if (decorationFrame || composing) return;
    decorationFrame = requestAnimationFrame(() => {
        decorationFrame = 0;
        if (composing) return;
        const script = ui.text.value;
        const content = script.endsWith("\n") ? script + "\n" : script;
        if (mirror.data !== content) mirror.data = content;
        setHighlights("even", decorated.filter(segment => !segment.odd));
        setHighlights("odd", decorated.filter(segment => segment.odd));
        setHighlights("stale", decorated.filter(segment => segment.stale));
        syncMirror();
        updateHighlights();
    });
}

// An edit can move soft breaks as far as the neighboring hard sentence boundaries.
// Keep only ranges safely outside that interval until the native pass answers.
function preserveDecorations(old, start, end) {
    if (!old || !decorated.length) return [];
    const text = ui.text.value;
    const shift = text.length - old.length;
    const insertedEnd = end + shift;
    if (insertedEnd < start || old.slice(0, start) !== text.slice(0, start) ||
            old.slice(end) !== text.slice(insertedEnd)) return [];
    const stops = "。！？!?…\r\n";
    let left = start - 1;
    while (left >= 0 && !stops.includes(old[left])) left -= 1;
    let right = end;
    while (right < old.length && !stops.includes(old[right])) right += 1;
    while (right < old.length && stops.includes(old[right])) right += 1;
    return decorated.flatMap(segment => {
        if (segment.end <= left) return [segment];
        if (segment.start >= right) return [{ ...segment, start: segment.start + shift, end: segment.end + shift }];
        return [];
    });
}

function updateSelection() {
    if (composing || !workspace) return;
    const { selectionStart: start, selectionEnd: end } = ui.text;
    const ids = decorated.filter(segment => start === end ?
        start >= segment.start && (start < segment.end || start === segment.end && end === ui.text.value.length) :
        start < segment.end && end > segment.start).map(segment => segment.id);
    if (ids.length === selected.length && ids.every((id, i) => id === selected[i])) return;
    selected = ids;
    updateHighlights();
    if (selected.length === 1 && document.activeElement === ui.text) revealClip(selected[0]);
    requestDraw();
    render();
}

function revealText(index) {
    const segment = clips[index]?.segment;
    const range = decorated.find(item => item.id === segment?.id);
    if (!range) return;
    ui.text.setSelectionRange(range.start, range.end);
    if (mirror.length >= range.end) {
        const marker = new Range();
        marker.setStart(mirror, range.start);
        marker.setEnd(mirror, range.end);
        const top = marker.getBoundingClientRect().top - ui.text.getBoundingClientRect().top;
        if (top < 0 || top > ui.text.clientHeight - 32) ui.text.scrollTop += top - ui.text.clientHeight / 3;
    }
    updateSelection();
}

function applyView(view, replace = false) {
    workspace = view;
    if (replace) {
        ui.text.value = view.script;
        ui.text.scrollTop = 0;
        ui.text.setSelectionRange(0, 0);
        ui["track-scroll"].scrollLeft = 0;
        settings = { ...view.settings };
        ui.speed.querySelector("[data-old]")?.remove();
        const standard = [...ui.speed.options].find(option => Number(option.value) === settings.speed);
        if (!standard) {
            const option = new Option(`${settings.speed} ×`, String(settings.speed), true, true);
            option.dataset.old = "";
            ui.speed.append(option);
        }
        ui.speed.value = standard?.value ?? String(settings.speed);
        draft = saved = 0;
        anchor = before = undefined;
        selected = [];
        ui.takes.open = false;
        seek = null;
        autoStarted = true;
        hasText = /\S/.test(view.script);
    }
    decorated = view.segments.map((segment, index) => ({ ...segment, odd: index % 2 !== 0 }));
    ui.text.disabled = false;
    ui.count.textContent = `${ui.text.value.length} 字符`;
    requestDecorations();
    layoutTrack();
    updateSelection();
    render();
}

function schedule() {
    if (composing || closing) return;
    clearTimeout(debounce);
    debounce = setTimeout(backgroundSave, 250);
    deadline ??= setTimeout(backgroundSave, 1000);
}

function clearSchedule() {
    clearTimeout(debounce);
    clearTimeout(deadline);
    debounce = deadline = undefined;
}

function changed() {
    draft += 1;
    hasText = /\S/.test(ui.text.value);
    notice = "";
    error = "";
    ui.count.textContent = `${ui.text.value.length} 字符`;
    schedule();
    requestDecorations();
    requestDraw();
    updateSelection();
    render();
}

async function saveOnce() {
    if (saving) return saving;
    if (exact() || !workspace || composing) return;
    clearSchedule();
    const version = draft;
    submitted = version;
    const id = workspace.id;
    const args = { id, script: ui.text.value, settings: { ...settings }, anchor };
    anchor = undefined;
    saving = invoke("save_workspace", args).then(view => {
        if (workspace?.id !== id) return;
        saved = version;
        if (draft === version && !composing) applyView(view);
        workspace = view;
        refreshCatalogSoon();
    }).finally(() => { saving = undefined; });
    return saving;
}

function backgroundSave() {
    clearSchedule();
    if (saving) {
        saving.then(() => { if (!exact()) schedule(); }, report);
    } else {
        saveOnce().catch(report);
    }
}

async function flush() {
    if (composing) throw new Error("请先完成输入法选字。");
    while (workspace && (!exact() || saving)) await saveOnce();
}

function refreshCatalogSoon() {
    if (catalogPending) return;
    catalogPending = setTimeout(() => {
        catalogPending = undefined;
        refreshCatalog().catch(report);
    }, 300);
}

async function refreshCatalog() {
    catalog = await invoke("catalog");
    const key = JSON.stringify([workspace?.id, catalog.workspaces]);
    if (key !== catalogKey) {
        catalogKey = key;
        const focused = document.activeElement?.dataset.workspace;
        const rows = catalog.workspaces.map(entry => {
            const button = document.createElement("button");
            button.textContent = button.title = entry.title;
            button.dataset.workspace = entry.id;
            button.setAttribute("aria-current", String(entry.id === workspace?.id));
            button.onclick = () => perform(() => switchWorkspace(() => invoke("activate_workspace", { id: entry.id })));
            return button;
        });
        ui["workspace-list"].replaceChildren(...rows);
        rows.find(row => row.dataset.workspace === focused)?.focus({ preventScroll: true });
    }
}

async function switchWorkspace(open) {
    if (changing) return;
    changing = true;
    try {
        await flush();
        ui.text.readOnly = true;
        const view = await open();
        playback.stop();
        envelope.clear();
        applyView(view, true);
        await refreshCatalog();
    } finally {
        changing = false;
        ui.text.readOnly = false;
        render();
    }
}

function newWorkspace() {
    return invoke("create_workspace", { voice: state.profile.id ?? "" });
}

function workspaceDialog(action) {
    dialogAction = action;
    const deleting = action === "delete";
    ui["workspace-dialog-title"].textContent = deleting ? `删除「${workspace.title}」？` : "重命名工作区";
    ui["workspace-delete-note"].hidden = !deleting;
    ui["workspace-name"].hidden = deleting;
    ui["workspace-name"].value = workspace.title;
    ui["workspace-confirm"].textContent = deleting ? "删除工作区" : "保存名称";
    ui["workspace-dialog"].returnValue = "";
    ui["workspace-dialog"].showModal();
    if (deleting) ui["workspace-form"].querySelector('[value="cancel"]').focus();
    else ui["workspace-name"].select();
}

function renderTakes() {
    const segment = currentSegment();
    const key = JSON.stringify(segment);
    if (key === takeListKey) return;
    takeListKey = key;
    const rows = (segment?.takes ?? []).map(take => {
        const row = document.createElement("div");
        row.className = "take-row";
        row.classList.toggle("current", take.id === segment.selected);
        const label = document.createElement("span");
        label.textContent = `${time(take.frames)} · ${take.id === segment.selected ? "已选" : !take.available ? "文件缺失" : take.applicable ? "备选" : "历史样本"}`;
        label.title = `${new Date(take.created).toLocaleString()} · Studio ${take.application || "未标记"} · 音色 ${take.voice_version || "未标记"}`;
        const buttons = [
            ["试听", !take.available, () => playback.start([segment.id], 0, take.id)],
            ["选用", !take.applicable || !take.available || take.id === segment.selected, () => changeTake(segment, take, false)],
            ["删除", take.id === segment.selected, () => changeTake(segment, take, true)],
        ].map(([label, disabled, click]) => {
            const button = document.createElement("button");
            button.textContent = label;
            button.disabled = disabled;
            button.onclick = click;
            return button;
        });
        row.append(label, ...buttons);
        return row;
    });
    ui["take-list"].replaceChildren(...rows);
}

function changeTake(segment, take, remove) {
    perform(async () => {
        await flush();
        const version = draft;
        const view = await invoke("take_action", { id: workspace.id, segment: segment.id, take: take.id, delete: remove });
        if (version === draft) applyView(view);
        refreshCatalogSoon();
    });
}

function layoutTrack() {
    const viewport = ui["track-scroll"].clientWidth;
    const segments = workspace?.segments ?? [];
    const frames = segments.reduce((sum, segment) => sum + (selectedTake(segment)?.frames ?? 0), 0);
    const scale = Math.min(138, Math.max(68, (viewport - segments.length) * rate / Math.max(rate, frames)));
    const gap = Math.round(playback.gap() * rate);
    let left = 0, framesBefore = 0, count = 0;
    clips = segments.map(segment => {
        const take = selectedTake(segment);
        const width = take ? Math.max(60, Math.ceil(take.frames / rate * scale)) : 80;
        const clip = { segment, take, left, width, framesBefore };
        left += width;
        if (take) {
            framesBefore += take.frames + gap;
            count += 1;
        }
        return clip;
    });
    clipById = new Map(clips.map((clip, index) => [clip.segment.id, { ...clip, index }]));
    clipWidth = left;
    totalFrames = frames + Math.max(0, count - 1) * gap;
    validCount = count;
    ui["track-width"].style.width = `${Math.max(viewport, left)}px`;
    ui.wave.style.width = `${viewport}px`;
    requestDraw();
}

function clipIndex(x) {
    let low = 0, high = clips.length;
    while (low < high) {
        const mid = Math.floor((low + high) / 2);
        if (clips[mid].left + clips[mid].width <= x) low = mid + 1;
        else high = mid;
    }
    return low;
}

function revealClip(id) {
    const clip = clipById.get(id);
    if (!clip) return;
    const scroller = ui["track-scroll"];
    if (clip.left < scroller.scrollLeft) scroller.scrollLeft = clip.left;
    else if (clip.left + clip.width > scroller.scrollLeft + scroller.clientWidth) {
        scroller.scrollLeft = Math.max(clip.left + clip.width - scroller.clientWidth, 0);
    }
}

function requestDraw() {
    if (drawFrame) return;
    drawFrame = requestAnimationFrame(() => {
        drawFrame = 0;
        draw();
    });
}

function requestPeaks(id, take) {
    if (inFlight.size >= 3 || inFlight.has(take)) return;
    inFlight.add(take);
    invoke("take_peaks", { id, take }).then(peaks => {
        if (workspace?.id !== id) return;
        envelope.set(take, peaks);
        if (envelope.size > 200) envelope.delete(envelope.keys().next().value);
    }).catch(() => envelope.set(take, null)).finally(() => {
        inFlight.delete(take);
        requestDraw();
    });
}

function draw() {
    const { width, height } = ui.wave.getBoundingClientRect();
    if (!width || !height) return;
    const dpi = window.devicePixelRatio || 1;
    const w = Math.round(width * dpi), h = Math.round(height * dpi);
    if (ui.wave.width !== w) ui.wave.width = w;
    if (ui.wave.height !== h) ui.wave.height = h;
    const ctx = ui.wave.getContext("2d");
    ctx.setTransform(dpi, 0, 0, dpi, 0, 0);
    ctx.clearRect(0, 0, width, height);
    const ruler = 24;
    const mid = (height + ruler) / 2;
    const area = (height - ruler) * .43;
    ctx.fillStyle = "#222830";
    ctx.fillRect(0, 0, width, ruler);
    ctx.fillStyle = "#353b43";
    ctx.fillRect(0, ruler - 1, width, 1);
    const scroll = ui["track-scroll"].scrollLeft;
    const chosen = new Set(selected);
    const cursor = playback.active ? playback.cursor : seek ?? playback.cursor;
    const provisional = exact() ? null : new Set(decorated.map(segment => segment.id));
    const settingsChanged = settings?.speed !== workspace?.settings.speed || settings?.voice !== workspace?.settings.voice;
    const generating = generatingHere() ? job.segment : null;
    ctx.font = "11px 'Segoe UI', 'Microsoft YaHei UI'";
    for (let index = clipIndex(scroll); index < clips.length; index += 1) {
        const { segment, take, left, width: length } = clips[index];
        const updating = provisional && (settingsChanged || !provisional.has(segment.id));
        const x = left - scroll;
        if (x >= width) break;
        const playing = cursor?.id === segment.id;
        ctx.fillStyle = playing ? "#24413a" : chosen.has(segment.id) ? "#293944" :
            segment.id === generating ? "#39352a" : index % 2 ? "#1b2026" : "#171c21";
        ctx.fillRect(x, ruler, length, height - ruler);
        ctx.fillStyle = "#3a4650";
        ctx.fillRect(x, 0, 1, height);
        ctx.fillStyle = "#bdc7d1";
        ctx.fillText(`${index + 1}  ${updating ? "更新中" : take ? time(take.frames) : segment.id === generating ? "生成中" :
            job.workspace === workspace?.id && job.failed?.includes(segment.id) ? "失败" : segment.stale ? "待更新" : "缺失"}`,
            x + 5, 16, length - 10);
        if (!take || updating) continue;
        const peaks = envelope.get(take.id);
        if (!envelope.has(take.id)) requestPeaks(workspace.id, take.id);
        const position = playing ? Math.min(length, cursor.seconds * rate / take.frames * length) : 0;
        if (peaks?.length) {
            for (let px = Math.max(1, Math.ceil(-x)); px < Math.min(length, width - x); px += 1) {
                const start = Math.floor(px * peaks.length / length);
                const end = Math.ceil((px + 1) * peaks.length / length);
                let min = 32767, max = -32768;
                for (let bin = start; bin < Math.min(end, peaks.length); bin += 1) {
                    min = Math.min(min, peaks[bin][0]);
                    max = Math.max(max, peaks[bin][1]);
                }
                ctx.fillStyle = px < position ? "#9ee3ca" : "#758eab";
                ctx.fillRect(x + px, mid - max / 32768 * area, 1, Math.max(1, (max - min) / 32768 * area));
            }
        }
        if (playing) {
            ctx.fillStyle = "#c1f7e4";
            ctx.fillRect(x + position, ruler - 5, 1, height - ruler + 5);
        }
    }
}

function play() {
    if (playback.active) {
        playback.pause();
        return;
    }
    const index = seek ? clipById.get(seek.id)?.index ?? 0 : 0;
    playback.start(clips.slice(index).map(clip => clip.segment.id), seek?.seconds ?? 0);
    seek = null;
}

async function generate(mode) {
    if (busy || running() || !workspace) return;
    busy = true;
    render();
    try {
        if (!settings.voice && state.profile.id) {
            settings.voice = state.profile.id;
            changed();
        }
        await flush();
        job = await invoke("start_job", {
            id: workspace.id, revision: workspace.revision, mode, segments: selected,
        });
        autoStarted = !ui.auto.checked || playback.active || mode !== "missing";
        if (!job.total) notice = workspace.segments.length ? "音频已齐全，无需生成。" : "没有可朗读的文段。";
        ui["generation-menu"].open = false;
    } finally {
        busy = false;
        render();
    }
}

async function pick(kind, action) {
    if (busy || changing) return;
    busy = true;
    render();
    try {
        const path = await invoke("pick", { kind });
        if (path) await action(path);
    } finally {
        busy = false;
        render();
    }
}

async function loadProfile(path, intel) {
    await invoke("load", { path, intel });
    profilePath = path;
}

async function poll() {
    try {
        const id = workspace?.id;
        const previousJob = job.id;
        const [next, status] = await Promise.all([
            invoke("snapshot"),
            invoke("job_status", { id }),
        ]);
        state = next;
        const incoming = job.id === previousJob || job.id === status.job.id ? status.job : job;
        const jobChanged = job.segment !== incoming.segment || job.phase !== incoming.phase;
        if (!changing && id === workspace?.id && workspace && exact() && status.revision > workspace.revision) {
            const version = draft;
            const view = await invoke("workspace_view", { id });
            if (version === draft && exact() && id === workspace.id && view.revision > workspace.revision) {
                applyView(view);
                refreshCatalogSoon();
            }
        }
        if (job.id === previousJob || job.id === incoming.id) job = incoming;
        if (!autoStarted && ui.auto.checked && !playback.active && job.workspace === workspace?.id &&
                job.done && clips[0]?.take && job.phase !== "cancelled" && job.phase !== "cancelling") {
            autoStarted = true;
            play();
        }
        if (jobChanged) {
            updateHighlights();
            requestDraw();
        }
        render();
    } catch (failure) {
        report(failure);
    } finally {
        if (!closing) setTimeout(poll, document.hidden ? 400 : 180);
    }
}

ui.text.addEventListener("beforeinput", event => {
    if (composing || event.isComposing) return;
    before = { text: ui.text.value, start: ui.text.selectionStart, end: ui.text.selectionEnd, type: event.inputType };
});
ui.text.addEventListener("input", event => {
    if (composing || event.isComposing) return;
    if (before?.type === "deleteContentBackward" && before.start === before.end) {
        before.start -= Math.max(0, before.text.length - ui.text.value.length);
    } else if (before?.type === "deleteContentForward" && before.start === before.end) {
        before.end += Math.max(0, before.text.length - ui.text.value.length);
    }
    if ((exact() || saving && submitted === draft) && before?.start >= 0) anchor = before.start;
    decorated = preserveDecorations(before?.text, before?.start, before?.end);
    before = undefined;
    changed();
});
ui.text.addEventListener("compositionstart", () => {
    composing = true;
    clearSchedule();
    for (const name of ["even", "odd", "stale", "generating", "selection", "playing"]) {
        CSS.highlights?.delete(`segment-${name}`);
    }
});
ui.text.addEventListener("compositionend", () => {
    composing = false;
    decorated = [];
    before = undefined;
    changed();
});
ui.text.addEventListener("scroll", syncMirror);
ui.text.addEventListener("select", updateSelection);
document.addEventListener("selectionchange", () => {
    if (document.activeElement === ui.text) updateSelection();
});
ui.speed.onchange = () => {
    settings.speed = Number(ui.speed.value);
    changed();
};
ui["use-voice"].onclick = () => {
    settings.voice = state.profile.id;
    changed();
};
ui["sidebar-toggle"].onclick = () => {
    const hidden = !ui.workspaces.hidden;
    ui.workspaces.hidden = hidden;
    ui["sidebar-toggle"].setAttribute("aria-expanded", String(!hidden));
    document.querySelector("main").classList.toggle("sidebar-collapsed", hidden);
};
ui["new-workspace"].onclick = () => perform(() => switchWorkspace(newWorkspace));
ui["rename-workspace"].onclick = () => workspaceDialog("rename");
ui["delete-workspace"].onclick = () => workspaceDialog("delete");
ui["workspace-dialog"].onclose = () => {
    if (ui["workspace-dialog"].returnValue !== "confirm") return;
    perform(async () => {
        if (dialogAction === "delete") {
            await switchWorkspace(async () => {
                await invoke("delete_workspace", { id: workspace.id });
                await refreshCatalog();
                const id = catalog.workspaces[0]?.id;
                return id ? invoke("activate_workspace", { id }) : newWorkspace();
            });
        } else {
            await flush();
            const view = await invoke("rename_workspace", { id: workspace.id, title: ui["workspace-name"].value });
            if (exact()) applyView(view);
            await refreshCatalog();
        }
    });
};
ui.identity.onclick = () => perform(async () => {
    ui.about.showModal();
    ui.version.textContent = await invoke("build_version");
});
ui.open.onclick = () => perform(() => pick("manuscript", async path => {
    const id = workspace.id;
    const script = await invoke("read_script", { path });
    if (workspace.id !== id) return;
    decorated = [];
    ui.text.focus();
    ui.text.select();
    if (!document.execCommand("insertText", false, script)) {
        ui.text.setRangeText(script, 0, ui.text.value.length, "end");
        changed();
    }
}));
ui.export.onclick = () => perform(() => pick("wav", async path => {
    await flush();
    await invoke("export_workspace", { id: workspace.id, revision: workspace.revision, path });
    notice = "已导出全文。";
}));
ui.profile.onclick = () => perform(() => pick("profile", path => loadProfile(path, ui.device.value === "intel")));
ui.device.onchange = () => perform(() => loadProfile(profilePath, ui.device.value === "intel"));
ui.http.onclick = () => perform(async () => {
    if (!state.port && !ui.port.reportValidity()) return;
    await invoke("http", { port: state.port ? 0 : Number(ui.port.value) });
});
ui.generate.onclick = () => perform(() => generate("missing"));
ui["regenerate-selected"].onclick = () => perform(() => generate("selected"));
ui["regenerate-all"].onclick = () => perform(() => generate("all"));
ui.cancel.onclick = () => perform(async () => {
    autoStarted = true;
    await invoke("cancel_job");
    if (running()) job = { ...job, phase: "cancelling" };
});
ui.play.onclick = play;
ui.stop.onclick = () => { seek = null; playback.stop(); };
ui.audition.onclick = () => { seek = null; playback.start(selected); };
ui.takes.ontoggle = renderTakes;
ui["track-scroll"].addEventListener("scroll", requestDraw);
ui.wave.onpointerdown = event => {
    const x = event.offsetX + ui["track-scroll"].scrollLeft;
    if (x >= clipWidth) return;
    const index = clipIndex(x);
    const clip = clips[index];
    revealText(index);
    if (!clip?.take || event.offsetY < 24) return;
    const seconds = (x - clip.left) / clip.width * clip.take.frames / rate;
    if (playback.active) playback.start(clips.slice(index).map(item => item.segment.id), seconds);
    else {
        seek = { id: clip.segment.id, seconds };
        renderTransport();
        requestDraw();
    }
};
ui["track-scroll"].onkeydown = event => {
    const index = clipById.get(selected[0])?.index ?? 0;
    const move = { ArrowLeft: index - 1, ArrowRight: index + 1, Home: 0, End: clips.length - 1 }[event.key];
    if (move === undefined || !clips.length) return;
    event.preventDefault();
    const next = Math.min(clips.length - 1, Math.max(0, move));
    revealText(next);
    revealClip(clips[next]?.segment.id);
};
document.addEventListener("keydown", event => {
    if (event.isComposing || composing || document.querySelector("dialog[open]")) return;
    const key = event.key.toLowerCase();
    if (event.ctrlKey && ["o", "s", "enter"].includes(key)) {
        event.preventDefault();
        ({ o: ui.open, s: ui.export, enter: ui.generate })[key].click();
    } else if (key === " " && !event.target.closest("input, textarea, select, button, summary")) {
        event.preventDefault();
        ui.play.click();
    } else if (event.key === "Escape") {
        ui.takes.open = ui["generation-menu"].open = false;
    }
});
document.addEventListener("pointerdown", event => {
    for (const popup of [ui.takes, ui["generation-menu"]]) {
        if (!popup.contains(event.target)) popup.open = false;
    }
});
new ResizeObserver(() => { syncMirror(); layoutTrack(); }).observe(document.querySelector("main"));

async function init() {
    await window.__TAURI__.event.listen("studio-close", () => {
        if (closing) return;
        closing = true;
        perform(async () => {
            try {
                await flush();
                await invoke("finish_close");
            } catch (failure) {
                closing = false;
                poll();
                throw failure;
            }
        });
    });
    await invoke("close_ready");
    await refreshCatalog();
    const warnings = catalog.warnings;
    await switchWorkspace(() => catalog.active ? invoke("activate_workspace", { id: catalog.active }) : newWorkspace());
    if (warnings) notice = `${warnings} 个工作区文件需要检查，原始文件已保留。`;
    poll();
    await loadProfile(await invoke("bundled_profile"), true);
}

perform(init);
