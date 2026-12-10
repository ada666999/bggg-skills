// macOS Vision, no compiler needed: osascript -l JavaScript mac_vision.js IMAGE OUTDIR WANT_SUBJECT
// Prints {"ocr":[{text,score,x,y,w,h}...], "subjects":N}. OCR boxes are normalized with a
// bottom-left origin (Vision convention). Subject masks go to OUTDIR/subject_<i>.png and
// OUTDIR/subject_all.png (macOS 14+).
ObjC.import('Foundation'); ObjC.import('Vision'); ObjC.import('CoreImage'); ObjC.import('AppKit');

function savePNG(buffer, path) {
  const rep = $.NSBitmapImageRep.alloc.initWithCIImage($.CIImage.imageWithCVPixelBuffer(buffer));
  rep.representationUsingTypeProperties($.NSBitmapImageFileTypePNG, $({}))
     .writeToURLAtomically($.NSURL.fileURLWithPath(path), true);
}

function run(argv) {
  const [src, out, wantSubject] = argv;
  const handler = $.VNImageRequestHandler.alloc.initWithURLOptions($.NSURL.fileURLWithPath(src), $());
  const err = $();
  const ocr = $.VNRecognizeTextRequest.alloc.init;
  ocr.recognitionLevel = 0;  // accurate
  ocr.recognitionLanguages = $(['zh-Hans', 'en-US']);
  ocr.usesLanguageCorrection = true;
  const requests = [ocr];
  let fg = null;
  if (wantSubject === '1' && typeof $.VNGenerateForegroundInstanceMaskRequest !== 'undefined') {
    fg = $.VNGenerateForegroundInstanceMaskRequest.alloc.init;
    requests.push(fg);
  }
  if (!handler.performRequestsError($(requests), err)) {
    throw new Error('Vision failed: ' + ObjC.unwrap(err.localizedDescription));
  }
  const lines = [];
  const results = ocr.results;
  for (let i = 0; i < results.count; i++) {
    const obs = results.objectAtIndex(i);
    const top = obs.topCandidates(1);
    if (!top.count) continue;
    const best = top.objectAtIndex(0);
    const b = obs.boundingBox;
    lines.push({text: best.string.js, score: best.confidence,
                x: b.origin.x, y: b.origin.y, w: b.size.width, h: b.size.height});
  }
  let subjects = 0;
  if (fg && fg.results && fg.results.count > 0) {
    const obs = fg.results.objectAtIndex(0);
    const all = obs.allInstances;
    all.enumerateIndexesUsingBlock((idx, stop) => {
      savePNG(obs.generateScaledMaskForImageForInstancesFromRequestHandlerError(
        $.NSIndexSet.indexSetWithIndex(idx), handler, err), out + '/subject_' + subjects + '.png');
      subjects++;
    });
    if (subjects > 0) {
      savePNG(obs.generateScaledMaskForImageForInstancesFromRequestHandlerError(all, handler, err),
              out + '/subject_all.png');
    }
  }
  return JSON.stringify({ocr: lines, subjects: subjects});
}
