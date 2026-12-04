// Render the canonical SVG into committed Windows, Tauri and NSIS assets.
const fs = require('node:fs');
const path = require('node:path');

const [renderer, mode] = process.argv.slice(2);
if (!renderer || (mode && mode !== '--check')) {
  throw new Error('Usage: node tools/build/brand_icons.cjs RESVG_MODULE_PATH [--check]');
}

const { Resvg } = require(path.resolve(renderer));
const root = path.resolve(__dirname, '../..');
const svg = fs.readFileSync(path.join(root, 'studio/ui/manbolize.svg'));
const sizes = [16, 24, 32, 48, 64, 128, 256];
const frames = sizes.map(size =>
  new Resvg(svg, { fitTo: { mode: 'width', value: size } }).render().asPng()
);

// ICO header and directory entries, followed by native PNG icon frames.
const directory = Buffer.alloc(6 + 16 * sizes.length);
directory.writeUInt16LE(1, 2);
directory.writeUInt16LE(sizes.length, 4);
let offset = directory.length;
for (const [i, size] of sizes.entries()) {
  const entry = 6 + i * 16;
  directory[entry] = size % 256;
  directory[entry + 1] = size % 256;
  directory.writeUInt16LE(1, entry + 4);
  directory.writeUInt16LE(32, entry + 6);
  directory.writeUInt32LE(frames[i].length, entry + 8);
  directory.writeUInt32LE(offset, entry + 12);
  offset += frames[i].length;
}

// NSIS Modern UI expects a 164 x 314, 24-bit BMP for its welcome and finish pages.
const wizardWidth = 164;
const wizardHeight = 314;
const iconSize = 112;
const background = 246;
const wizardIcon = new Resvg(svg, {
  fitTo: { mode: 'width', value: iconSize },
  background: '#f6f6f6',
}).render().pixels;
const bitmapHeader = Buffer.alloc(54);
const bitmapPixels = Buffer.alloc(wizardWidth * wizardHeight * 3, background);
bitmapHeader.write('BM');
bitmapHeader.writeUInt32LE(bitmapHeader.length + bitmapPixels.length, 2);
bitmapHeader.writeUInt32LE(bitmapHeader.length, 10);
bitmapHeader.writeUInt32LE(40, 14);
bitmapHeader.writeInt32LE(wizardWidth, 18);
bitmapHeader.writeInt32LE(wizardHeight, 22);
bitmapHeader.writeUInt16LE(1, 26);
bitmapHeader.writeUInt16LE(24, 28);
const left = (wizardWidth - iconSize) / 2;
const top = (wizardHeight - iconSize) / 2;
for (let y = 0; y < iconSize; y++) {
  for (let x = 0; x < iconSize; x++) {
    const from = (y * iconSize + x) * 4;
    const to = ((wizardHeight - 1 - top - y) * wizardWidth + left + x) * 3;
    bitmapPixels[to] = wizardIcon[from + 2];
    bitmapPixels[to + 1] = wizardIcon[from + 1];
    bitmapPixels[to + 2] = wizardIcon[from];
  }
}

const outputs = [
  ['studio/icons/manbolize.ico', Buffer.concat([directory, ...frames])],
  ['studio/icons/manbolize.png', frames.at(-1)],
  ['packaging/manbolize-wizard.bmp', Buffer.concat([bitmapHeader, bitmapPixels])],
];
for (const [name, bytes] of outputs) {
  const file = path.join(root, name);
  if (mode === '--check') {
    if (!fs.readFileSync(file).equals(bytes)) throw new Error(`${name} is out of date`);
  } else {
    fs.mkdirSync(path.dirname(file), { recursive: true });
    fs.writeFileSync(file, bytes);
  }
}
