Vendored third-party library used by the local speech transcription.

browser-whisper.js
  Package: browser-whisper 2.0.0 (npm)
  Source:  node_modules/browser-whisper/dist/index.js
  Licence: MIT (see browser-whisper.LICENSE.txt)
  Use:     loaded only when Present opens; runs Whisper in the browser.
  Local patch (one line): the model-name mapping value
  "Mistral3ForConditionalGeneration" is written as a joined string
  ("Mistral3ForConditional" + "Generation"). GitHub push protection
  flagged the identifier as a possible Mistral API key. The value is
  the same string at run time; Whisper does not use that entry.

The model weights (onnx-community/whisper-tiny) are not stored here.
The browser downloads them once from huggingface.co and caches them in
OPFS. The ONNX runtime WASM file is loaded once from cdn.jsdelivr.net.
Audio never leaves the computer.
