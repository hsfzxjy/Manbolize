import { readFile, readdir, writeFile } from "node:fs/promises";
import { join, relative, resolve } from "node:path";
import { fileURLToPath } from "node:url";
import { build } from "esbuild";

const root = fileURLToPath(new URL(".", import.meta.url));
const bundle = resolve(root, "../ui/codemirror.js");
const notices = resolve(root, "../licenses/editor-notices.txt");
const result = await build({
    absWorkingDir: root,
    entryPoints: ["entry.js"],
    outfile: bundle,
    bundle: true,
    minify: true,
    format: "iife",
    globalName: "StudioEditorCore",
    target: "es2022",
    banner: { js: "/* CodeMirror for Manbolize Studio. Rebuild with studio/editor/build.mjs. */" },
    metafile: true,
    write: false,
});

const packages = new Set();
for (const path of Object.keys(result.metafile.inputs)) {
    const match = path.match(/(?:^|\/)node_modules\/((?:@[^/]+\/)?[^/]+)/);
    if (match) packages.add(match[1]);
}
const texts = ["Manbolize Studio — bundled editor notices"];
for (const name of [...packages].sort()) {
    const directory = join(root, "node_modules", name);
    const pkg = JSON.parse(await readFile(join(directory, "package.json"), "utf8"));
    const files = (await readdir(directory)).filter(file => /^(license|copying|notice)([.-]|$)/i.test(file)).sort();
    if (!files.length) throw new Error(`Missing license for ${name}`);
    const licenses = await Promise.all(files.map(file => readFile(join(directory, file), "utf8")));
    texts.push("", `${name} ${pkg.version} (${pkg.license})`, ...licenses.map(text => text.trim().replaceAll("\r\n", "\n")));
}

for (const [path, content] of [[bundle, result.outputFiles[0].contents], [notices, Buffer.from(texts.join("\n") + "\n")]]) {
    if (process.argv.includes("--check")) {
        if (!(await readFile(path)).equals(content)) throw new Error(`Rebuild ${relative(root, path)}`);
    } else {
        await writeFile(path, content);
    }
}
