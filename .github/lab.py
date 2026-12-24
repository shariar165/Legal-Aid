import json, re, sys, unicodedata
from pathlib import Path
import librosa, numpy as np, onnxruntime as ort, torch
from faster_whisper import WhisperModel
from transformers import Wav2Vec2CTCTokenizer, Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC
LETTERS, WORDS = "arijitx/wav2vec2-xls-r-300m-bengali", "OmiKhan/bangla-asr-whisper-medium-ct2"
SAME = str.maketrans({"ণ": "ন", "ষ": "শ", "স": "শ", "ী": "ি", "ূ": "ু", "ঈ": "ই", "ঊ": "উ", "ঙ": "ং", "য": "জ", "ৎ": "ত", "ঃ": None, "ঁ": None, "়": None})
SR = 22050
VARIANTS = {  # name: (scales, prefix, cut the prefix off)
    "base": ((0.667, 1, 1), "", False), "calm": ((0.4, 1, 0.7), "", False), "flat": ((0.2, 1, 0.4), "", False),
    "slow": ((0.667, 1.15, 1), "", False), "calmslow": ((0.4, 1.15, 0.7), "", False), "slower": ((0.4, 1.3, 0.7), "", False),
    "comma": ((0.667, 1, 1), ", ", False), "danda": ((0.667, 1, 1), "। ", False),
    "carrier": ((0.667, 1, 1), "শুনুন। ", True), "carrierslow": ((0.4, 1.15, 0.7), "শুনুন। ", True)}
def sound(t):
    t = unicodedata.normalize("NFC", t).replace("ড়", "র").replace("ঢ়", "র").replace("য়", "অ").translate(SAME)
    return re.sub(r"[^\u0980-\u09ff]", "", t)
def apart(a, b):
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1): last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return round(row[-1] / max(1, len(a)), 3)
def polish(w):
    q = np.abs(w).max() * 0.015; on = np.nonzero(np.abs(w) >= q)[0]; e = int(SR * 0.04); a, b = max(0, on[0] - e), min(len(w), on[-1] + e)
    w = w[a:b] * min(0.15 / np.sqrt(np.mean(w[on[0]:on[-1] + 1] ** 2)), 0.95 / np.abs(w).max()); n = len(w); i = np.arange(n)
    w = w * np.minimum(1, np.minimum(i * 4 / e, (n - i) * 4 / e)); return np.concatenate([np.zeros(SR // 10), w, np.zeros(int(SR * 0.4))]).astype(np.float32)
def cut_first(w):
    """after the first rest of 0.12 s or more that follows the first sound"""
    f = np.sqrt(np.mean(w[: len(w) // 220 * 220].reshape(-1, 220) ** 2, axis=1)); loud = f > np.abs(w).max() * 0.02; i = int(np.argmax(loud)); rest = 0
    for k in range(i, len(f)):
        rest = 0 if loud[k] else rest + 1
        if rest >= 12: return w[(k - 5) * 220:]
    return w
d = json.loads(Path("sets.json").read_text(encoding="utf-8")); name = sys.argv[1]; scales, prefix, cut = VARIANTS[name]
s = ort.InferenceSession("bn-vits.onnx", providers=["CPUExecutionProvider"])
fe, tok, ctc = Wav2Vec2FeatureExtractor.from_pretrained(LETTERS), Wav2Vec2CTCTokenizer.from_pretrained(LETTERS), Wav2Vec2ForCTC.from_pretrained(LETTERS).eval()
letters = {i: " " if c == "|" else c for c, i in tok.get_vocab().items() if c[0] not in "[<"}
whisper = WhisperModel(WORDS, device="cpu", compute_type="int8"); whisper.max_length = 880
def hear(w):
    w = librosa.resample(w, orig_sr=SR, target_sr=16000)
    with torch.inference_mode(): ids = ctc(fe(w, sampling_rate=16000, return_tensors="pt").input_values).logits.argmax(-1)[0].tolist()
    one = "".join(letters.get(i, "") for i, b in zip(ids, [-1, *ids]) if i != b)
    parts, _ = whisper.transcribe(w, language="bn", beam_size=1, temperature=0.0, without_timestamps=True, condition_on_previous_text=False)
    return one, " ".join(p.text.strip() for p in parts)
out = []
for group, takes in (("short", 4), ("long", 1)):
    for x in d["sets"][group]:
        for take in range(takes):
            ids = (d["pre"][prefix][:-1] + x["ids"]) if prefix else x["ids"]
            w = s.run(None, {"input": np.array([ids], np.int64), "input_lengths": np.array([len(ids)], np.int64), "scales": np.array(scales, np.float32)})[0].ravel()
            if cut: w = cut_first(w)
            w = polish(w); one, two = hear(w)
            out.append(dict(variant=name, group=group, text=x["text"], take=take, seconds=round(len(w) / SR, 2), letters=one, l=apart(sound(x["text"]), sound(one)), words=two, w=apart(sound(x["text"]), sound(two))))
Path(f"out-{name}.json").write_text(json.dumps(out, ensure_ascii=False, indent=0), encoding="utf-8")
for g in ("short", "long"):
    r = [o for o in out if o["group"] == g]; print(name, g, "letters", round(np.mean([o["l"] for o in r]), 3), "words", round(np.mean([o["w"] for o in r]), 3), "lower", round(np.mean([min(o["l"], o["w"]) for o in r]), 3))
