use super::*;
use crate::commands::spans;

fn change(doc: &mut Document, text: &str, anchor: Option<usize>) {
    doc.reconcile(text.into(), spans(text).unwrap(), anchor);
}

fn ids(doc: &Document) -> Vec<Uuid> {
    doc.segments.iter().map(|segment| segment.id).collect()
}

#[test]
fn authoritative_utf16_ranges_and_long_sentence_boundaries() {
    let script = "。\n　𠮷鱼读 Hello 3.14。 ”\n\n明天再见！";
    let parts = spans(script).unwrap();
    let units: Vec<_> = script.encode_utf16().collect();
    assert_eq!(parts.len(), 2);
    assert_eq!(parts[0].text, "𠮷鱼读 Hello 3.14。");
    assert_eq!(parts[0].start, 3);
    for part in parts {
        assert_eq!(
            String::from_utf16(&units[part.start..part.end]).unwrap(),
            part.text
        );
    }
    let script = format!("{}，{}。下一句。", "春".repeat(31), "夏".repeat(38));
    let parts = spans(&script).unwrap();
    assert_eq!(parts.len(), 3);
    assert!(parts[0].text.ends_with('，'));
    assert_eq!(parts[2].text, "下一句。");
    assert!(spans("。\n　").unwrap().is_empty());
    let long = format!("甲，{}。下一句。", "乙".repeat(99));
    assert!(spans(&long)
        .unwrap()
        .iter()
        .all(|part| part.text.chars().count() <= 45));
}

#[test]
fn duplicate_insertion_and_removal_keep_occurrence_choices() {
    let mut doc = Document::new("mambo".into());
    change(&mut doc, "一样。一样。结尾。", None);
    let original = ids(&doc);
    change(&mut doc, "一样。一样。一样。结尾。", Some(0));
    let inserted = ids(&doc);
    assert_eq!(inserted[1..], original);
    change(&mut doc, "一样。一样。结尾。", Some(3));
    assert_eq!(ids(&doc), [inserted[0], original[1], original[2]]);
    change(&mut doc, "结尾。一样。一样。", None);
    assert_eq!(ids(&doc), [original[2], inserted[0], original[1]]);
}

#[test]
fn edits_settings_split_merge_and_undo_recover_selected_input() {
    let mut doc = Document::new("mambo".into());
    let script = "𠮷鱼读英文。今天晴朗。明天也晴。";
    change(&mut doc, script, None);
    let initial = ids(&doc);
    let take = Take::completed(
        Input {
            text: doc.segments[0].span.text.clone(),
            settings: doc.settings.clone(),
        },
        170,
        "v2025-01-01-00".into(),
    );
    doc.segments[0].add(take.clone(), &doc.settings);
    change(&mut doc, "𠮷鸟读英文。今天晴朗。明天也晴。", Some(2));
    assert_eq!(ids(&doc), initial);
    assert!(doc.segments[0].selected(&doc.settings).is_none());
    change(&mut doc, script, Some(2));
    assert_eq!(doc.segments[0].selected(&doc.settings).unwrap().id, take.id);
    doc.settings.speed = 1.25;
    assert!(doc.segments[0].selected(&doc.settings).is_none());
    doc.settings.speed = 1.0;
    change(&mut doc, "𠮷鱼读。英文。今天晴朗。明天也晴。", None);
    assert_eq!(ids(&doc)[2..], initial[1..]);
    change(&mut doc, script, None);
    assert_eq!(ids(&doc), initial);
    change(&mut doc, "𠮷鱼读英文今天晴朗。明天也晴。", None);
    assert_eq!(ids(&doc)[1], initial[2]);
    change(&mut doc, script, None);
    assert_eq!(doc.segments[0].selected(&doc.settings).unwrap().id, take.id);
}

#[test]
fn late_take_keeps_current_selected_at_retention_limit() {
    let mut doc = Document::new("mambo".into());
    change(&mut doc, "好久不见。", None);
    let current = Input {
        text: doc.script.clone(),
        settings: doc.settings.clone(),
    };
    let take = Take::completed(current.clone(), 100, "old".into());
    let segment = &mut doc.segments[0];
    segment.add(take.clone(), &doc.settings);
    let mut alternate = current;
    alternate.settings.speed = 1.25;
    for _ in 0..10 {
        segment.add(
            Take::completed(alternate.clone(), 100, "new".into()),
            &doc.settings,
        );
    }
    assert_eq!(segment.takes.len(), TAKES);
    assert_eq!(segment.selected(&doc.settings).unwrap().id, take.id);
}

struct TestFolder(PathBuf);

impl Drop for TestFolder {
    fn drop(&mut self) {
        let _ = fs::remove_dir_all(&self.0);
    }
}

#[test]
fn long_script_local_edit_timing() {
    use std::time::Instant;

    let folder =
        TestFolder(std::env::temp_dir().join(format!("manbolize-timing-{}", Uuid::new_v4())));
    let mut store = Store::open(folder.0.clone()).unwrap();
    let mut doc = Document::new("mambo".into());
    let script = "清晨，我推开窗。河边的雾散了，远处传来渡船的汽笛声。\n\n".repeat(3600);
    change(&mut doc, &script, None);
    let original = ids(&doc);
    let edited = script.replacen("清晨", "黄昏", 1);
    let begin = Instant::now();
    let segments = spans(&edited).unwrap();
    let segmented = Instant::now();
    doc.reconcile(edited, segments, Some(0));
    let reconciled = Instant::now();
    assert_eq!(ids(&doc), original);
    assert_eq!(doc.segments[0].span.text, "黄昏，我推开窗。");
    let id = doc.id;
    fs::create_dir_all(store.folder(id).join("audio")).unwrap();
    store.commit(doc, false).unwrap();
    let written = Instant::now();
    assert!(read_document(&store.folder(id).join("workspace.json"), id).is_some());
    println!(
        "{} UTF-16 units, {} segments; split {:.2?}, reconcile {:.2?}, persist {:.2?}, reopen {:.2?}",
        script.encode_utf16().count(), original.len(), segmented - begin, reconciled - segmented,
        written - reconciled, written.elapsed()
    );
}

#[test]
fn interrupted_write_and_unsupported_format_leave_other_documents_available() {
    let folder =
        TestFolder(std::env::temp_dir().join(format!("manbolize-test-{}", Uuid::new_v4())));
    let root = &folder.0;
    let mut store = Store::open(root.clone()).unwrap();
    let first = store.create("mambo".into()).unwrap().id;
    let second = store.create("unavailable".into()).unwrap().id;
    let third = store.create("mambo".into()).unwrap().id;
    let script = "前一版本的文稿。";
    let mut unknown = serde_json::json!({
        "schema": 1, "id": second, "script": script, "unknown": 42,
        "settings": {"voice": "unavailable", "speed": 17.0}
    });
    save_json(&store.folder(second).join("workspace.json"), &unknown).unwrap();
    unknown["schema"] = 99.into();
    unknown["id"] = third.to_string().into();
    save_json(&store.folder(third).join("workspace.json"), &unknown).unwrap();
    let temp = store
        .folder(first)
        .join(format!(".manbolize-{}.tmp", Uuid::new_v4()));
    fs::write(&temp, "{unfinished").unwrap();
    store.activate(second).unwrap();
    // Restore the older optional-field fixture after writing the active ID.
    unknown["id"] = second.to_string().into();
    unknown["schema"] = 1.into();
    save_json(&store.folder(second).join("workspace.json"), &unknown).unwrap();
    assert!(Store::open(root.clone()).is_err());
    drop(store);
    let mut restored = Store::open(root.clone()).unwrap();
    assert!(!temp.exists());
    assert_eq!(restored.warnings, 1);
    assert_eq!(restored.active, Some(second));
    let view = restored.activate(second).unwrap();
    assert_eq!(view.script, script);
    assert_eq!(view.segments.len(), 1);
    assert_eq!(view.settings.speed, 17.0);
    assert!(restored
        .targets(second, view.revision, "all", &[], "mambo")
        .is_err());
    assert!(restored.doc(third).is_err());
    assert!(restored.folder(third).join("workspace.json").exists());
    assert!(restored.activate(first).is_ok());
}
