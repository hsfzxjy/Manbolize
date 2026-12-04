"use strict";

// Schedule at most the current and next decoded segment. A missing next take
// holds the cursor at the boundary while the originating workspace is generating.
class SegmentPlayback {
    constructor({ audio, resolve, generating, gap, update, error }) {
        Object.assign(this, { audio, resolve, generating, gap, update, error });
        this.epoch = 0;
        this.state = "stopped";
    }

    start(ids, offset = 0, alternate = null) {
        this.stop();
        if (!ids.length) return;
        this.context ??= new AudioContext({ sampleRate: 32000 });
        this.context.resume().catch(this.error);
        this.ids = ids;
        this.firstOffset = offset;
        this.alternate = alternate;
        this.index = 0;
        this.state = "waiting";
        this.update();
        this.tick();
    }

    pause() {
        if (this.state === "paused") {
            this.state = this.current ? "playing" : "waiting";
            this.context.resume().catch(this.error);
            this.tick();
        } else if (this.active) {
            this.state = "paused";
            this.context.suspend().catch(this.error);
        }
        this.update();
    }

    stop(state = "stopped") {
        this.last = state === "stopped" ? null : this.cursor;
        this.epoch += 1;
        for (const clip of [this.current, this.next]) {
            if (clip) {
                clip.source.stop();
                clip.source.disconnect();
            }
        }
        clearTimeout(this.timer);
        this.current = this.next = null;
        this.loading = null;
        this.state = state;
        this.update();
    }

    get active() {
        return ["playing", "waiting", "paused"].includes(this.state);
    }

    get cursor() {
        if (!this.active) return this.last;
        if (!this.current) return { id: this.ids[this.index], seconds: 0 };
        const { id, at, offset, duration } = this.current;
        return {
            id,
            seconds: Math.min(duration, offset + Math.max(0, this.context.currentTime - at)),
        };
    }

    async prepare(index, at, next) {
        const id = this.ids[index];
        const take = this.resolve(id, index === 0 ? this.alternate : null);
        if (!take || this.loading) return;
        const epoch = this.epoch;
        this.loading = id;
        try {
            const raw = await this.audio(take);
            if (epoch !== this.epoch) return;
            const buffer = await this.context.decodeAudioData(raw);
            if (epoch !== this.epoch) return;
            if (this.resolve(id, index === 0 ? this.alternate : null) !== take) return;
            const source = this.context.createBufferSource();
            source.buffer = buffer;
            source.connect(this.context.destination);
            const start = Math.max(at, this.context.currentTime + 0.025);
            const offset = index === 0 ? Math.min(this.firstOffset, Math.max(0, buffer.duration - 0.001)) : 0;
            source.start(start, offset);
            const clip = { id, source, at: start, offset, duration: buffer.duration, end: start + buffer.duration - offset };
            if (next) this.next = clip;
            else this.current = clip;
        } catch (error) {
            if (epoch === this.epoch) {
                this.stop();
                this.error(error);
            }
        } finally {
            if (epoch === this.epoch) this.loading = null;
        }
    }

    tick() {
        clearTimeout(this.timer);
        if (!this.active || this.state === "paused") return;
        const now = this.context.currentTime;
        if (this.next && now >= this.next.at) {
            this.current.source.disconnect();
            this.current = this.next;
            this.next = null;
            this.index += 1;
        }
        if (this.current) {
            const at = this.current.end + this.gap();
            const nextId = this.ids[this.index + 1];
            if (now >= this.current.end && !nextId) {
                this.stop("ended");
                return;
            }
            if (nextId && !this.next && !this.loading && now + 2 >= at) {
                if (this.resolve(nextId, null)) {
                    this.prepare(this.index + 1, at, true);
                } else if (now >= at && !this.generating()) {
                    this.stop("gap");
                    return;
                }
            }
            this.state = now >= this.current.end ? "waiting" : "playing";
        } else if (!this.loading) {
            const id = this.ids[this.index];
            if (this.resolve(id, this.alternate)) this.prepare(this.index, now, false);
            else if (!this.generating()) {
                this.stop("gap");
                return;
            }
        }
        this.update();
        this.timer = setTimeout(() => this.tick(), 60);
    }
}
