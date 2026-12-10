// Attach Photoshop Type Tool descriptors to the exporter's matching pixel caches.
const fs = require('node:fs');
const { initializeCanvas, readPsd, writePsdBuffer } = require('./vendor/ag-psd.js');

initializeCanvas(() => { throw Error('Unexpected canvas allocation'); },
  (width, height) => ({ width, height, data: new Uint8ClampedArray(width * height * 4) }));
const [input, output] = process.argv.slice(2);
const records = JSON.parse(fs.readFileSync(0, 'utf8'));
const doc = readPsd(fs.readFileSync(input), { useImageData: true });
if (records.length !== doc.children.length) throw Error('Layer count changed during type export');
const flatLayers = doc.children;
doc.children = [];
for (const [i, layer] of flatLayers.entries()) {
  const record = records[i];
  if (layer.name !== record.name) throw Error('Layer order changed during type export');
  // Only reuse the last sibling group. Reopening an earlier group would move
  // intervening layers and change the visible overlap.
  let siblings = doc.children;
  for (const name of record.group) {
    let folder = siblings[siblings.length - 1];
    if (!folder || !folder.children || folder.name !== name) {
      folder = { name, children: [], opened: false, blendMode: 'pass through' };
      siblings.push(folder);
    }
    siblings = folder.children;
  }
  siblings.push(layer);
  if (!record.text) continue;
  layer.text = record.text;
  layer.text.index = i;
  if (record.opacity < 1) {
    layer.opacity = record.opacity;
    const pixels = layer.imageData.data;
    for (let j = 3; j < pixels.length; j += 4) pixels[j] = Math.round(pixels[j] / record.opacity);
  }
}
fs.writeFileSync(output, writePsdBuffer(doc));
