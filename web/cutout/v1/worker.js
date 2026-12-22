/* Seamly background removal: runs the IS-Net model in the visitor's browser (ONNX Runtime Web, WebAssembly).
   In:  { id, x: Float32Array 3×1024×1024 }   Out: { id, progress } while the model downloads, then { id, mask } or { id, error }. */
importScripts('ort.wasm.min.js');
const N = 1024, PARTS = ['isnet.bin.0', 'isnet.bin.1'], BYTES = 46740136;
ort.env.wasm.wasmPaths = new URL('./', self.location.href).href;

async function model(progress) {
  const all = new Uint8Array(BYTES);
  let done = 0;
  for (const part of PARTS) {                  // in parts: one file on Cloudflare is 25 MiB at most
    const r = await fetch(part);
    if (!r.ok) throw new Error('model download: ' + r.status);
    const reader = r.body.getReader();
    for (let c; !(c = await reader.read()).done;) {
      all.set(c.value, done); done += c.value.length;
      progress(done / BYTES);
    }
  }
  if (done !== BYTES) throw new Error('model download is incomplete');
  // weights are stored as int8 and unpacked to float once, at load
  return ort.InferenceSession.create(all, { extra: { session: { disable_quant_qdq: '1' } } });
}

let session = null, queue = Promise.resolve();
onmessage = ({ data: { id, x } }) => {
  queue = queue.then(async () => {
    try {
      session = session || model(p => postMessage({ id, progress: p }));
      const s = await session;
      postMessage({ id, progress: 1 });
      const out = await s.run({ [s.inputNames[0]]: new ort.Tensor('float32', x, [1, 3, N, N]) });
      const mask = new Float32Array(out[s.outputNames[0]].data);
      postMessage({ id, mask }, [mask.buffer]);
    } catch (e) { session = null; postMessage({ id, error: String(e && e.message || e) }); }
  });
};
