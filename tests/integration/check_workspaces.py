"""Drive the real Studio WebView2, engine, workspace files and loopback service."""

import argparse
import json
import os
import subprocess
import time
import uuid
import wave
from contextlib import contextmanager
from pathlib import Path

import psutil
import win32gui

from tests.integration.check_gui import u, wait, windows
from tests.integration.check_http import measure, payload, request
from tests.integration.check_long import MANUSCRIPT
from tests.integration.check_stream import TEXT
from tests.integration.check_studio import WebView, free_port, page


@contextmanager
def launch(exe, out, data):
    debug = free_port()
    env = dict(
        os.environ,
        PATH=str(Path(os.environ["WINDIR"]) / "System32"),
        MANBOLIZE_WORKSPACES_DIR=str(data),
        WEBVIEW2_USER_DATA_FOLDER=str(out / "webview"),
        WEBVIEW2_ADDITIONAL_BROWSER_ARGUMENTS=(
            f"--remote-debugging-port={debug} --remote-debugging-address=127.0.0.1"
        ),
    )
    with subprocess.Popen([exe], cwd=out, env=env) as proc:
        web = None
        try:
            web = WebView(wait(lambda: page(debug), 35))
            hwnd = wait(
                lambda: next(
                    (
                        h
                        for h, _ in windows(proc.pid)
                        if win32gui.GetWindowText(h) == "曼波话 Studio"
                    ),
                    None,
                )
            )
            yield web, proc, hwnd
        finally:
            if web:
                web.socket.close()
            if proc.poll() is None:
                proc.terminate()


def assembly(path, directory, view, gap):
    with wave.open(str(path), "rb") as exported:
        assert (exported.getnchannels(), exported.getsampwidth(), exported.getframerate()) == (
            1,
            2,
            32000,
        )
        frames = 0
        for index, segment in enumerate(view["segments"]):
            if index:
                assert exported.readframes(gap) == bytes(gap * 2)
                frames += gap
            with wave.open(str(directory / f"{segment['selected']}.wav"), "rb") as take:
                count = take.getnframes()
                assert exported.readframes(count) == take.readframes(count)
                frames += count
        assert exported.readframes(1) == b""
    return frames


def check(exe, out, shots=False, long=False, require_parallel=False):
    out.mkdir(parents=True, exist_ok=False)
    data = out / "workspaces"
    u.SetProcessDPIAware()
    metrics = {}
    startup = time.perf_counter()
    with launch(exe, out, data) as (web, proc, hwnd):
        js = web.js

        def sync(expression, seconds=90):
            return wait(lambda: js(expression), seconds)

        def click(id):
            if id in ("generate", "regenerate-selected", "regenerate-all"):
                js("window.priorJob = job.id")
            js(f"ui[{json.dumps(id)}].click()")

        def shot(name):
            if shots:
                web.capture(out, name)

        def edit(text, select="editor.select()"):
            js("editor.focus(); " + select)
            web.call("Input.insertText", text=text)

        def saved():
            return sync("exact() && workspace")

        def check_palette(*tones):
            sync(
                f"""(() => {{
                const tones = {json.dumps(tones)};
                const marks = clips.map(({{segment}}, index) => ui.text.querySelector(
                    `.segment-${{tones[index]}}[data-segment="${{segment.id}}"]`
                ));
                return marks.length === tones.length && marks.every(Boolean);
            }})()""",
                10,
            )
            assert js("""(() => {
                const originalScroll = trackScroller.scrollLeft;
                const ctx = new OffscreenCanvas(1, 1).getContext('2d', {willReadFrequently: true});
                const dpi = devicePixelRatio;
                const y = Math.floor(25.5 * dpi);
                const matches = clips.every(clip => {
                    trackScroller.scrollLeft = clip.left;
                    draw();
                    const x = Math.floor((clip.left - trackScroller.scrollLeft + 4) * dpi);
                    ctx.drawImage(ui.wave, x, y, 1, 1, 0, 0, 1, 1);
                    const [r, g, b] = ctx.getImageData(0, 0, 1, 1).data;
                    const mark = ui.text.querySelector(`[data-segment="${clip.segment.id}"]`);
                    return getComputedStyle(mark).backgroundColor === `rgb(${r}, ${g}, ${b})`;
                });
                trackScroller.scrollLeft = originalScroll;
                draw();
                return matches;
            })()""")

        def generated(n):
            sync(
                f"job.id !== window.priorJob && job.phase === 'done' && job.done === {n} && !job.failed.length",
                160,
            )
            return saved()

        sync("typeof workspace !== 'undefined' && has(flags.ready)", 90)
        metrics["initial_startup_s"] = time.perf_counter() - startup
        assert js(
            "document.title === '曼波话 Studio' && ui.identity.querySelector('img').naturalWidth"
        )
        click("identity")
        assert sync("ui.about.open && ui.version.textContent")
        js("ui.about.close()")
        shot("01-empty")

        api = free_port()
        js(f"ui.port.value={api}")
        click("http")
        sync(f"state.port === {api}")
        status, _, body = request(api, "GET", "/health")
        assert status == 200 and json.loads(body)["version"] == js("ui.version.textContent")

        workspace_id = js("workspace.id")
        folder = data / f"workspace-{workspace_id}"
        edit(TEXT)
        assert js("editor.text") == TEXT
        shot("02-pasted")
        view = saved()
        assert len(view["segments"]) == 4
        check_palette("pending", "pending", "pending", "pending")
        assert js(
            "[...ui.text.querySelectorAll('span.segment-text')].every(mark => {"
            "const span = workspace.segments.find(segment => segment.id === mark.dataset.segment);"
            "return getComputedStyle(mark).backgroundColor !== 'rgba(0, 0, 0, 0)' &&"
            " mark.textContent === editor.text.slice(span.start, span.end);})"
        )
        js("editor.select(4, 14)")
        assert (
            js(
                "selected.length === 2 && editor.text.slice(editor.selection.from, editor.selection.to)"
            )
            == TEXT[4:14]
        )
        shot("03-segmented")
        started = time.perf_counter()
        click("generate")
        sync("job.phase === 'running' && job.active.length > 0")
        assert js(
            "job.done === 0 && job.active.length === 1 && job.active[0] === workspace.segments[0].id"
        )
        status, _, body = request(
            api, "POST", "/v1/audio/speech", payload("同时朗读。", js("state.profile.id"))
        )
        assert status == 429, (status, body[:300], js("job"))
        shot("04-generating")
        sync("validCount > 0")
        metrics["first_completed_take_s"] = time.perf_counter() - started
        if require_parallel:
            sync("job.active.length > 1")
            metrics["observed_active_segments"] = js("job.active.length")
        sync("job.phase === 'running' && playback.cursor?.seconds > 0")
        metrics["first_playback_clock_s"] = time.perf_counter() - started
        shot("05-playing-during-generation")
        click("play")
        cursor = sync("playback.state === 'paused' && playback.cursor.seconds")
        time.sleep(0.25)
        assert abs(js("playback.cursor.seconds") - cursor) < 0.04
        click("play")
        full = generated(4)
        metrics["initial_generation_s"] = time.perf_counter() - started
        metrics["intel"] = js(
            "({npu: state.npu_runs, gpu: state.gpu_runs, fallback: state.fallback})"
        )
        assert metrics["intel"]["npu"] > 0 and metrics["intel"]["gpu"] > 0
        assert not metrics["intel"]["fallback"]
        status, kind, body = request(
            api, "POST", "/v1/audio/speech", payload("现在可以继续朗读。", js("state.profile.id"))
        )
        assert status == 200 and kind == "audio/wav", (status, body[:300])
        metrics["studio_http_seconds"] = measure(body)["seconds"]
        metrics["peak_main_working_set_bytes"] = psutil.Process(proc.pid).memory_info().peak_wset
        metrics["sampled_webview_process_rss_bytes"] = sum(
            child.memory_info().rss
            for child in psutil.Process(proc.pid).children(recursive=True)
            if child.is_running()
        )
        click("stop")
        sync("playback.state === 'stopped' && envelope.size === 4")
        check_palette("even", "odd", "even", "odd")
        metrics["waveform_draw_ms"] = js(
            "(() => {const start = performance.now(); for (let i = 0; i < 100; ++i) draw();"
            "return (performance.now() - start) / 100;})()"
        )
        shot("06-generated")

        original = [item["selected"] for item in full["segments"]]
        click("generate")
        generated(0)
        assert js("ui.status.textContent.includes('无需生成')")
        assert js("workspace.segments.map(segment => segment.selected)") == original

        edit("岸边", "editor.select(8, 10)")
        assert saved()["segments"][1]["selected"] is None
        click("play")
        sync("playback.state === 'gap' && playback.cursor?.id === workspace.segments[0].id")
        click("stop")
        edit("河边", "editor.select(8, 10)")
        assert saved()["segments"][1]["selected"] == original[1]

        edit("黄昏", "editor.select(0, 2)")
        changed = saved()
        assert changed["segments"][0]["selected"] is None and changed["segments"][0]["stale"]
        assert [item["selected"] for item in changed["segments"][1:]] == original[1:]
        assert js("ui.export.disabled")
        check_palette("pending", "odd", "even", "odd")
        shot("07-local-edit")
        js("ui.auto.checked = false")
        began = time.perf_counter()
        click("generate")
        new = generated(1)
        metrics["local_regeneration_s"] = time.perf_counter() - began
        assert [item["selected"] for item in new["segments"][1:]] == original[1:]
        edit("清晨", "editor.select(0, 2)")
        assert saved()["segments"][0]["selected"] == original[0]

        js("editor.select(0, 1)")
        click("regenerate-selected")
        alternate = generated(1)
        segment = alternate["segments"][0]
        assert segment["selected"] != original[0] and len(segment["takes"]) == 3
        js("ui.takes.open = true")
        shot("08-takes")
        js("ui['take-list'].querySelector('button').click()")
        sync("playback.cursor?.seconds > 0")
        click("stop")
        js(
            "changeTake(workspace.segments[0], workspace.segments[0].takes.find(take => "
            f"take.id === {json.dumps(original[0])}), false)"
        )
        sync(f"workspace.segments[0].selected === {json.dumps(original[0])}")

        path = out / "assembly.wav"
        js(
            f"invoke('export_workspace', {{id: workspace.id, revision: workspace.revision, path: {json.dumps(str(path))}}})"
        )
        metrics["assembled_frames"] = assembly(path, folder / "audio", saved(), 4800)
        assert metrics["assembled_frames"] > 4 * 32000
        metrics["workspace_bytes"] = sum(
            file.stat().st_size for file in folder.rglob("*") if file.is_file()
        )

        js("editor.focus(); editor.select(0, 1)")
        click("regenerate-selected")
        sync("job.id !== window.priorJob && job.phase === 'running' && job.active.length > 0")
        edit("午后", "editor.select(0, 2)")
        late = generated(1)
        assert late["segments"][0]["selected"] is None
        assert late["segments"][0]["takes"][0]["applicable"] is False
        web.call(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key="z",
            code="KeyZ",
            modifiers=2,
            windowsVirtualKeyCode=90,
        )
        web.call(
            "Input.dispatchKeyEvent",
            type="keyUp",
            key="z",
            code="KeyZ",
            modifiers=2,
            windowsVirtualKeyCode=90,
        )
        sync(f"editor.text === {json.dumps(TEXT)}")
        assert saved()["segments"][0]["selected"] in [
            take["id"] for take in late["segments"][0]["takes"]
        ]
        web.call(
            "Input.dispatchKeyEvent",
            type="keyDown",
            key="y",
            code="KeyY",
            modifiers=2,
            windowsVirtualKeyCode=89,
        )
        web.call(
            "Input.dispatchKeyEvent",
            type="keyUp",
            key="y",
            code="KeyY",
            modifiers=2,
            windowsVirtualKeyCode=89,
        )
        sync("editor.text.startsWith('午后')")
        assert saved()["segments"][0]["selected"] is None
        edit("清晨", "editor.select(0, 2)")
        assert saved()["segments"][0]["selected"] is not None

        click("http")
        sync("!state.port")
        click("regenerate-all")
        sync("job.phase === 'running' && job.done >= 1")
        click("play")
        sync("playback.active")
        began = time.perf_counter()
        click("cancel")
        js("invoke('cancel_job')")
        sync("job.phase === 'cancelled'")
        metrics["cancel_s"] = time.perf_counter() - began
        assert js(
            "job.done >= 1 && job.done < 4 && workspace.segments.every(segment => segment.selected)"
        )
        assert js("playback.active")
        assert not list((folder / "audio").glob(".manbolize-render-*.tmp"))
        shot("09-cancelled")
        click("stop")

        click("new-workspace")
        sync(f"workspace.id !== {json.dumps(workspace_id)}")
        secondary = js("workspace.id")
        mixed_text = "𠮷鱼说：Hello, world！\n天气晴朗。"
        js(
            "editor.focus(); editor.select(); const data = new DataTransfer();"
            f"data.setData('text/plain', {json.dumps(mixed_text)});"
            "data.setData('text/html', '<b>ignored</b>');"
            "editor.view.contentDOM.dispatchEvent(new ClipboardEvent('paste', {clipboardData: data}));"
        )
        unicode = saved()
        assert js(
            "workspace.segments.map(segment => editor.text.slice(segment.start, segment.end))"
        ) == [
            "𠮷鱼说：Hello, world！",
            "天气晴朗。",
        ]
        web.call("Input.imeSetComposition", text="zhong", selectionStart=5, selectionEnd=5)
        sync("composing")
        assert js("workspace.script") == unicode["script"]
        web.call("Input.insertText", text="中文")
        sync("!composing")
        assert "中文" in saved()["script"]
        assert not js("ui.text.querySelector('b')")
        edit(MANUSCRIPT if long else MANUSCRIPT * 180)
        began = time.perf_counter()
        sync("exact() && workspace.segments.length > 25")
        metrics["large_paste_to_authoritative_segments_s"] = time.perf_counter() - began
        metrics["large_paste_code_units"] = js("editor.length")
        caret = js("editor.selection.from")
        js("editor.select(8, 22); editor.view.scrollDOM.scrollTop=0")
        shot("10-long-manuscript")
        assert js(
            "editor.selection.from === 8 && editor.selection.to === 22 && editor.view.scrollDOM.scrollTop === 0"
        )
        js(f"editor.select({caret}, {caret})")

        click("rename-workspace")
        js("ui['workspace-name'].value='混合文本测试'; ui['workspace-confirm'].click()")
        sync("workspace.title === '混合文本测试'")
        left, top, _, _ = win32gui.GetWindowRect(hwnd)
        dpi = u.GetDpiForWindow(hwnd)
        win32gui.MoveWindow(hwnd, left, top, round(612 * dpi / 96), round(570 * dpi / 96), True)
        sync("innerWidth < 700")
        sync(
            "[...ui.text.querySelectorAll('span.segment-text')].some(mark => mark.getClientRects().length > 1)"
        )
        shot("11-compact-multiple-workspaces")
        click("sidebar-toggle")
        shot("12-sidebar-collapsed")
        click("sidebar-toggle")

        js(f"document.querySelector('[data-workspace={json.dumps(workspace_id)}]').click()")
        sync(f"workspace.id === {json.dumps(workspace_id)}")
        selected = js("workspace.segments.map(segment => segment.selected)")
        click("regenerate-all")
        sync("job.phase === 'running' && job.active.length > 0")
        js(f"document.querySelector('[data-workspace={json.dumps(secondary)}]').click()")
        sync(f"workspace.id === {json.dumps(secondary)} && !changing")
        assert js(f"job.workspace === {json.dumps(workspace_id)} && validCount === 0")
        js(f"document.querySelector('[data-workspace={json.dumps(workspace_id)}]').click()")
        sync(f"workspace.id === {json.dumps(workspace_id)} && !changing")
        began = time.perf_counter()
        u.PostMessageW(hwnd, 0x10, 0, 0)
        assert proc.wait(timeout=25) == 0
        metrics["active_close_s"] = time.perf_counter() - began

    corrupt = data / f"workspace-{uuid.uuid4()}"
    corrupt.mkdir()
    (corrupt / "workspace.json").write_text("{ truncated", encoding="utf-8")
    audio_dir = folder / "audio"
    (audio_dir / "render.pending").write_bytes(b"interrupted")
    bad_asset = audio_dir / f"{selected[-1]}.wav"
    bad_asset.write_bytes(b"broken header")
    metadata = folder / "workspace.json"
    historic = json.loads(metadata.read_bytes())
    formerly_selected = next(
        take
        for take in historic["segments"][0]["takes"]
        if take["preferred"] and take["input"]["text"] == TEXT[:8]
    )
    formerly_selected.update(application="v2025-01-01-00", voice_version="v2025-01-01-00")
    formerly_selected.pop("created")
    metadata.write_text(json.dumps(historic, ensure_ascii=False), encoding="utf-8")
    with launch(exe, out, data) as (web, proc, hwnd):
        js = web.js
        began = time.perf_counter()
        wait(
            lambda: js(
                f"typeof workspace !== 'undefined' && workspace.id === {json.dumps(workspace_id)}"
            ),
            45,
        )
        metrics["restart_workspace_restoration_s"] = time.perf_counter() - began
        assert js("validCount === 3 && ui.export.disabled && catalog.warnings === 1")
        assert js("workspace.segments.slice(0, 3).every(segment => segment.selected)")
        assert not (audio_dir / "render.pending").exists()
        assert corrupt.exists()
        assert js("workspace.segments[0].takes.some(take => take.application === 'v2025-01-01-00')")
        wait(lambda: js("has(flags.ready)"), 90)
        js("ui.auto.checked=false; ui.generate.click()")
        wait(lambda: js("job.phase === 'done' && job.done === 1 && validCount === 4"), 90)
        mixed = js("workspace")
        assert mixed["segments"][0]["selected"] == formerly_selected["id"]
        assert mixed["segments"][-1]["selected"] != selected[-1]
        upgrade_export = out / "mixed-versions.wav"
        js(
            f"invoke('export_workspace', {{id: workspace.id, revision: workspace.revision, path: {json.dumps(str(upgrade_export))}}})"
        )
        metrics["mixed_version_frames"] = assembly(upgrade_export, folder / "audio", mixed, 4800)
        js(f"document.querySelector('[data-workspace={json.dumps(secondary)}]').click()")
        wait(
            lambda: js(
                f"workspace.id === {json.dumps(secondary)} && !ui['delete-workspace'].disabled"
            )
        )
        js("ui['delete-workspace'].click(); ui['workspace-confirm'].click()")
        wait(lambda: js(f"workspace.id === {json.dumps(workspace_id)}"))
        assert not (data / f"workspace-{secondary}").exists()
        u.PostMessageW(hwnd, 0x10, 0, 0)
        assert proc.wait(timeout=25) == 0
    (out / "workspace-results.json").write_text(json.dumps(metrics, indent=2), encoding="utf-8")
    print(json.dumps(metrics, indent=2), flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("exe", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--screenshots", action="store_true")
    parser.add_argument("--long", action="store_true")
    parser.add_argument("--require-parallel", action="store_true")
    args = parser.parse_args()
    check(
        args.exe.resolve(),
        args.output.resolve(),
        args.screenshots,
        args.long,
        args.require_parallel,
    )
