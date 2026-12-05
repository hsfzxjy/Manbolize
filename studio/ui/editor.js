"use strict";

const {
    Compartment, Decoration, EditorState, EditorView, StateEffect, StateField,
    history, historyKeymap, insertNewline, keymap, placeholder, standardKeymap,
} = StudioEditorCore;

const setSegmentMarks = StateEffect.define();
const segmentMarks = StateField.define({
    create: () => Decoration.none,
    update(marks, transaction) {
        for (const effect of transaction.effects) {
            if (effect.is(setSegmentMarks)) return effect.value;
        }
        return marks.map(transaction.changes);
    },
    provide: field => EditorView.decorations.from(field),
});

class ScriptEditor {
    constructor(parent, { onChange, onSelection, onComposition }) {
        this.lock = new Compartment();
        this.readOnly = true;
        let compositionEnd;
        this.extensions = [
            history(), keymap.of([
                { key: "Enter", run: insertNewline, shift: insertNewline },
                ...historyKeymap, ...standardKeymap,
            ]),
            EditorView.lineWrapping, segmentMarks,
            placeholder("输入或粘贴要朗读的中文文稿…"),
            EditorView.cspNonce.of(document.getElementById("editor-style-nonce").nonce),
            EditorView.contentAttributes.of({ "aria-labelledby": "editor-title", spellcheck: "false" }),
            EditorView.updateListener.of(update => {
                if (update.docChanged) onChange(update);
                else if (update.selectionSet) onSelection();
            }),
            EditorView.domEventHandlers({
                compositionstart() {
                    clearTimeout(compositionEnd);
                    onComposition(true);
                },
                compositionend() {
                    compositionEnd = setTimeout(() => onComposition(false), 0);
                },
            }),
        ];
        this.view = new EditorView({ parent, state: this.state("") });
    }

    state(doc) {
        return EditorState.create({
            doc,
            extensions: [...this.extensions, this.lock.of(EditorState.readOnly.of(this.readOnly))],
        });
    }

    get text() { return this.view.state.doc.toString(); }
    get length() { return this.view.state.doc.length; }
    get selection() { return this.view.state.selection.main; }
    get focused() { return this.view.hasFocus; }

    focus() { this.view.focus(); }

    reset(text) {
        this.view.setState(this.state(text));
        this.view.scrollDOM.scrollTop = 0;
    }

    setReadOnly(readOnly) {
        if (this.readOnly === readOnly) return;
        this.readOnly = readOnly;
        this.view.dispatch({ effects: this.lock.reconfigure(EditorState.readOnly.of(readOnly)) });
    }

    select(from = 0, to = this.length, scrollIntoView = false) {
        this.view.dispatch({ selection: { anchor: from, head: to }, scrollIntoView });
    }

    replace(text) {
        this.view.dispatch({
            changes: { from: 0, to: this.length, insert: text },
            selection: { anchor: text.length },
            scrollIntoView: true,
            userEvent: "input.paste",
        });
    }

    decorate(segments, selection, generating, playing) {
        const marks = segments.map(({ id, start, end, odd, stale }) => {
            const classes = [
                "segment-text",
                odd ? "segment-odd" : "segment-even",
                stale && "segment-stale",
                generating.has(id) && "segment-generating",
                selection.has(id) && "segment-selection",
                id === playing && "segment-playing",
            ].filter(Boolean).join(" ");
            return Decoration.mark({ class: classes, attributes: { "data-segment": id } }).range(start, end);
        });
        this.view.dispatch({ effects: setSegmentMarks.of(Decoration.set(marks)) });
    }
}
