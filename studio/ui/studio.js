"use strict";

const { invoke } = window.__TAURI__.core;
const elements = Object.fromEntries([...document.querySelectorAll("[id]")].map(node => [node.id, node]));
const ui = elements;
const flags = { loading: 1, ready: 2, generating: 4, cancelling: 8, complete: 16, cancelled: 32, exporting: 64, httpBusy: 128, intel: 256 };
const transport = { stopped: 0, playing: 1, paused: 2, buffering: 3, ended: 4 };
const action = { play: 0, pause: 1, stop: 2, seek: 3 };
const rate = 32000;
let state = { take: 0, stride: 0, flags: flags.loading, available: 0, position: 0 };
let peaks = [];
let profile;
let manuscript;
let picking = false;
let pressingSeek = false;
let commandError = "";
const has = flag => Boolean(state.flags & flag);
const playing = () => state.transport === transport.playing || state.transport === transport.buffering;

function time(frames, decimals = true) {
  const tenths = Math.floor(frames * 10 / rate);
  const minutes = String(Math.floor(tenths / 600)).padStart(2, "0");
  const seconds = String(Math.floor(tenths / 10) % 60).padStart(2, "0");
  return `${minutes}:${seconds}${decimals ? `.${tenths % 10}` : ""}`;
}

function draw() {
  const canvas = ui.wave;
  const { width, height } = canvas.getBoundingClientRect();
  if (!width || !height) return;
  const dpi = window.devicePixelRatio || 1;
  const pixelWidth = Math.round(width * dpi), pixelHeight = Math.round(height * dpi);
  if (canvas.width !== pixelWidth) canvas.width = pixelWidth;
  if (canvas.height !== pixelHeight) canvas.height = pixelHeight;
  const ctx = canvas.getContext("2d");
  ctx.setTransform(dpi, 0, 0, dpi, 0, 0);
  ctx.clearRect(0, 0, width, height);
  const ruler = 24;
  const mid = (height + ruler) / 2;
  ctx.fillStyle = "#222830";
  ctx.fillRect(0, 0, width, ruler);
  ctx.fillStyle = "#353b43";
  ctx.fillRect(0, ruler - 1, width, 1);
  ctx.fillRect(0, Math.round(mid), width, 1);
  if (!state.available) return;

  const spacing = state.available / rate / Math.max(1, width / 82);
  const scale = 10 ** Math.floor(Math.log10(spacing));
  const tick = Math.max(0.1, scale * ([1, 2, 5, 10].find(value => value * scale >= spacing) ?? 10));
  ctx.font = "11px Consolas, monospace";
  for (let i = 0; i * tick * rate <= state.available; i += 1) {
    const at = i * tick * rate;
    const x = Math.round(at / state.available * width);
    ctx.fillStyle = "#3b454f";
    ctx.fillRect(x, ruler - 6, 1, height - ruler + 6);
    ctx.fillStyle = "#bdc7d1";
    const label = time(at + .001, tick < 1);
    if (x + ctx.measureText(label).width + 8 < width) ctx.fillText(label, x + 5, 14);
  }

  const cursor = Math.min(width - 1, state.position / state.available * width);
  ctx.fillStyle = "#1e3732";
  ctx.fillRect(0, ruler, cursor, height - ruler);
  const steps = Math.max(1, Math.floor(width));
  const area = (height - ruler) * .45;
  for (let x = 0; x < steps; x += 1) {
    const start = Math.floor(x * state.available / steps / state.stride);
    const end = Math.min(peaks.length / 2, Math.ceil((x + 1) * state.available / steps / state.stride));
    if (start >= end) break;
    let min = 32767, max = -32768;
    for (let bin = start; bin < end; bin += 1) {
      min = Math.min(min, peaks[bin * 2]);
      max = Math.max(max, peaks[bin * 2 + 1]);
    }
    ctx.fillStyle = x < cursor ? "#9ee3ca" : "#758eab";
    ctx.fillRect(x, mid - max / 32768 * area, 1, Math.max(1, (max - min) / 32768 * area));
  }
  ctx.fillStyle = "#c1f7e4";
  ctx.fillRect(Math.floor(cursor), ruler - 6, 1, height - ruler + 6);
}

function render(waveChanged = false) {
  const running = has(flags.generating), loading = has(flags.loading), cancelling = has(flags.cancelling);
  const httpBusy = has(flags.httpBusy), apiOn = Boolean(state.port);
  ui.generate.disabled = !has(flags.ready) || running || (!manuscript && !ui.text.value.trim());
  ui.cancel.disabled = !running || cancelling;
  ui.device.disabled = loading || running || apiOn || httpBusy || picking;
  ui.device.value = has(flags.intel) || loading && !state.voice && !profile ? "intel" : "cpu";
  ui.profile.disabled = ui.device.disabled;
  ui.profile.textContent = loading ? "载入中…" : state.voice || "选择音色…";
  ui.speed.disabled = running;
  ui.auto.disabled = running;
  ui.open.disabled = running || picking;
  ui["close-file"].disabled = running;
  ui.export.disabled = !has(flags.complete) || has(flags.exporting) || picking;
  ui.port.disabled = apiOn || httpBusy;
  ui.http.disabled = httpBusy || (!has(flags.ready) && !apiOn);
  ui.http.textContent = apiOn ? "停止" : "启动";
  ui["api-status"].textContent = httpBusy ? "处理中" : apiOn ? "监听中" : "关闭";
  ui["api-address"].textContent = apiOn ? `127.0.0.1:${state.port}` : "";
  ui.play.disabled = cancelling || (!playing() && !state.available);
  ui.play.textContent = playing() ? "暂停" : state.transport === transport.paused ? "继续" : "播放";
  ui.stop.disabled = cancelling || ((!state.available || !state.position) && state.transport === transport.stopped);
  ui["transport-state"].textContent = [state.available ? "已停止" : "无音频", "播放中", "已暂停", running ? "等待音频" : "缓冲中", "播放完毕"][state.transport] || "无音频";
  ui.seek.disabled = !state.available || cancelling;
  ui.seek.max = state.available;
  if (!pressingSeek) ui.seek.value = state.position;
  ui.seek.setAttribute("aria-valuetext", time(Number(ui.seek.value)));
  ui.empty.hidden = Boolean(state.available);
  ui.position.textContent = time(state.position);
  ui.available.textContent = time(state.available);
  ui.segments.textContent = `${state.segments || 0} 段`;
  const message = commandError || state.message;
  ui.status.textContent = message || (loading ? "正在载入音色…" : cancelling ? "正在取消…" : running ? "正在生成语音…" : has(flags.exporting) ? "正在导出…" : has(flags.complete) ? "生成完成" : has(flags.ready) ? "就绪" : "音色不可用");
  ui.status.title = ui.status.textContent;
  ui.status.classList.toggle("error", Boolean(commandError || (state.message && !has(flags.cancelled) && state.message !== "音频已保存。")));
  ui.backend.textContent = !has(flags.intel) ? "仅 CPU · 32 kHz 单声道" : state.devices ? `${state.devices} · 32 kHz 单声道` : "离线 · 32 kHz 单声道";
  ui.backend.title = state.fallback || `AI Boost ${state.npu_runs || 0} · Arc ${state.gpu_runs || 0}`;
  if (waveChanged) draw();
}

async function run(command, args = {}) {
  commandError = "";
  try {
    return await invoke(command, args);
  } catch (error) {
    commandError = String(error);
    render();
    return undefined;
  }
}

async function poll() {
  try {
    const next = await invoke("snapshot", { take: state.take, stride: state.stride, offset: peaks.length / 2 });
    const reset = next.take !== state.take || next.stride !== state.stride || next.offset * 2 < peaks.length;
    if (reset) peaks.length = next.offset * 2;
    if (next.offset * 2 === peaks.length) peaks.push(...next.peaks);
    const changed = reset || next.peaks.length || next.position !== state.position || next.available !== state.available;
    state = next;
    render(changed);
  } catch (error) {
    commandError = String(error);
    render();
  } finally {
    setTimeout(poll, document.hidden ? 300 : 67);
  }
}

function setFile(path) {
  manuscript = path;
  ui.file.hidden = !path;
  ui.text.hidden = Boolean(path);
  ui.filename.textContent = path || "";
  ui.filename.title = path || "";
  ui.count.textContent = path ? path.split(/[\\/]/).pop() : `${Array.from(ui.text.value).length} 字符`;
  if (!path) ui.text.focus();
  render();
}

async function choose(kind, done) {
  if (picking) return;
  picking = true;
  render();
  try {
    const path = await run("pick", { kind });
    if (path) await done(path);
  } finally {
    picking = false;
    render();
  }
}

function selectProfile(path, intel) {
  return run("load", { path, intel }).then(() => { profile = path; });
}

function send(action, frame = 0) { return run("transport", { action, frame }); }

ui.open.onclick = () => choose("manuscript", setFile);
ui.identity.onclick = () => {
  ui.about.showModal();
  run("build_version").then(version => { ui.version.textContent = version || ""; });
};
ui["close-file"].onclick = () => setFile(null);
ui.profile.onclick = () => choose("profile", path => selectProfile(path, ui.device.value === "intel"));
ui.device.onchange = () => selectProfile(profile, ui.device.value === "intel");
ui.text.oninput = () => {
  ui.count.textContent = `${Array.from(ui.text.value).length} 字符`;
  render();
};
ui.generate.onclick = () => run("generate", { source: manuscript || ui.text.value, file: Boolean(manuscript), speed: Number(ui.speed.value), autoplay: ui.auto.checked });
ui.cancel.onclick = () => run("cancel");
ui.play.onclick = () => send(playing() ? action.pause : action.play);
ui.stop.onclick = () => send(action.stop);
ui.export.onclick = () => choose("wav", path => run("export", { path }));
ui.http.onclick = () => {
  if (state.port || ui.port.reportValidity()) run("http", { port: state.port ? 0 : Number(ui.port.value) });
};
ui.seek.addEventListener("pointerdown", event => {
  if (!state.available || event.button !== 0) return;
  event.preventDefault();
  ui.seek.focus();
  ui.seek.setPointerCapture(event.pointerId);
  pressingSeek = true;
});
ui.seek.addEventListener("pointerup", event => {
  if (!pressingSeek) return;
  pressingSeek = false;
  const box = ui.seek.getBoundingClientRect();
  const ratio = Math.max(0, Math.min(1, (event.clientX - box.left) / box.width));
  send(action.seek, Math.floor(ratio * state.available));
});
ui.seek.addEventListener("pointercancel", () => { pressingSeek = false; });
ui.seek.addEventListener("keydown", event => {
  const frame = { ArrowLeft: state.position - rate, ArrowRight: state.position + rate,
                  Home: 0, End: state.available }[event.key];
  if (frame === undefined) return;
  event.preventDefault();
  send(action.seek, Math.max(0, Math.min(state.available, frame)));
});
document.addEventListener("keydown", event => {
  if (event.isComposing || event.repeat || ui.about.open) return;
  const key = event.key.toLowerCase();
  const button = event.ctrlKey ? { enter: ui.generate, o: ui.open, s: ui.export }[key] :
    key === " " && !event.target.closest("textarea,input,select,button") ? ui.play : null;
  if (!button) return;
  event.preventDefault();
  button.click();
});
new ResizeObserver(draw).observe(ui.wave);
run("bundled_profile").then(path => path && selectProfile(path, true)).finally(poll);
