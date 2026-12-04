fn main() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    let native = root.join("../build/Release");
    println!(
        "cargo:rerun-if-changed={}",
        native.join("EasyManboCore.lib").display()
    );
    println!("cargo:rustc-link-search=native={}", native.display());
    println!("cargo:rustc-link-lib=dylib=EasyManboCore");
    let manifest = include_str!("../src/EasyManbo.manifest")
        .replace("EasyManbo.LocalSpeech", "EasyManbo.Studio");
    let windows = tauri_build::WindowsAttributes::new().app_manifest(manifest);
    tauri_build::try_build(tauri_build::Attributes::new().windows_attributes(windows))
        .expect("failed to prepare Studio assets");
}
