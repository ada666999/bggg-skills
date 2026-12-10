// Print a PSD's layer tree as JSON (top layer first, like the Layers panel): node read_psd.cjs file.psd
const fs = require('node:fs');
const { readPsd } = require('./vendor/ag-psd.js');

const psd = readPsd(fs.readFileSync(process.argv[2]), { skipLayerImageData: true, skipCompositeImageData: true, skipThumbnail: true });
function walk(layers) {
  return (layers || []).slice().reverse().map((l) => {
    if (l.children) return { name: l.name, children: walk(l.children) };
    const node = { name: l.name };
    if (l.text) {
      const style = l.text.style || {};
      node.text = l.text.text;
      node.font = style.font && style.font.name;
      node.size = style.fontSize && Math.round(style.fontSize * ((l.text.transform && Math.abs(l.text.transform[3])) || 1));
    }
    return node;
  });
}
process.stdout.write(JSON.stringify({ width: psd.width, height: psd.height, layers: walk(psd.children) }));
