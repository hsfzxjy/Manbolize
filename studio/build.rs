fn main() {
    let root = std::path::Path::new(env!("CARGO_MANIFEST_DIR"));
    println!("cargo:rerun-if-env-changed=MANBOLIZE_NATIVE_DIR");
    println!("cargo:rerun-if-env-changed=MANBOLIZE_VERSION");
    let native = std::env::var_os("MANBOLIZE_NATIVE_DIR")
        .map(std::path::PathBuf::from)
        .unwrap_or_else(|| root.join("../build/Release"));
    println!(
        "cargo:rerun-if-changed={}",
        native.join("ManbolizeCore.lib").display()
    );
    println!("cargo:rustc-link-search=native={}", native.display());
    println!("cargo:rustc-link-lib=dylib=ManbolizeCore");
    let manifest = include_str!("../src/Manbolize.manifest")
        .replace("Manbolize.LocalSpeech", "Manbolize.Studio");
    let icon = root.join("icons/manbolize.ico");
    println!("cargo:rerun-if-changed={}", icon.display());
    let windows = tauri_build::WindowsAttributes::new()
        .app_manifest(manifest)
        .window_icon_path(icon);
    tauri_build::try_build(tauri_build::Attributes::new().windows_attributes(windows))
        .expect("failed to prepare Studio assets");
}
