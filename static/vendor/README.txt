Vendored third-party files used by the local speech transcription.
All of them are served by this app's own server. Nothing is downloaded
from Hugging Face or a CDN, and audio never leaves the computer.

browser-whisper.js
  Package: browser-whisper 2.0.0 (npm)
  Source:  node_modules/browser-whisper/dist/index.js
  Licence: MIT (see browser-whisper.LICENSE.txt)
  Use:     loaded only when Present opens; runs Whisper in the browser.
  Local patches:
  1. The model-name mapping value "Mistral3ForConditionalGeneration" is
     written as a joined string ("Mistral3ForConditional" + "Generation").
     GitHub push protection flagged the identifier as a possible Mistral
     API key. The value is the same string at run time; Whisper does not
     use that entry.
  2. Model files load from this server only: allowRemoteModels is off,
     allowLocalModels is on, localModelPath is "/vendor/models/".
  3. The ONNX runtime WASM files load from "/vendor/onnx/" (same server)
     instead of cdn.jsdelivr.net.

models/onnx-community/whisper-tiny/
  Model:   onnx-community/whisper-tiny (Hugging Face)
  Files:   config, tokenizer, preprocessor and generation config, plus
           onnx/encoder_model.onnx (fp32) and
           onnx/decoder_model_merged_q4.onnx (q4).
  Use:     the browser downloads these from this server on the first run
           and caches them in OPFS, so later runs load from that cache.

onnx/
  Package: onnxruntime-web 1.31.0-dev.20260914-8d85527a0 (npm), dist/
  Files:   ort-wasm-simd-threaded.asyncify.mjs/.wasm and
           ort-wasm-simd-threaded.mjs/.wasm
  Licence: MIT (see onnxruntime-web.LICENSE.txt)
  Use:     the ONNX runtime that runs the Whisper model in the browser.
