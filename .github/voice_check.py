"""Temporary (spec 39): two Bangla speech recognisers write down every recording. One that is not understood is made again, and
the best of five stays. /tmp/heard.json holds what they heard. Run from web/."""

import json
import re
import shutil
import subprocess
import unicodedata
from pathlib import Path

import librosa
import torch
from faster_whisper import WhisperModel
from transformers import Wav2Vec2CTCTokenizer, Wav2Vec2FeatureExtractor, Wav2Vec2ForCTC

TURNS = 5
LETTERS, WORDS = "arijitx/wav2vec2-xls-r-300m-bengali", "OmiKhan/bangla-asr-whisper-medium-ct2"
# letters that sound the same in Bangla, so that a spelling is no mistake
SAME = str.maketrans({"ণ": "ন", "ষ": "শ", "স": "শ", "ী": "ি", "ূ": "ু", "ঈ": "ই", "ঊ": "উ", "ঙ": "ং", "য": "জ", "ৎ": "ত", "ঃ": None, "ঁ": None, "়": None})


def sound(text: str) -> str:
    text = unicodedata.normalize("NFC", text).replace("ড়", "র").replace("ঢ়", "র").replace("য়", "অ").translate(SAME)
    return re.sub(r"[^\u0980-\u09ff]", "", text)


def apart(a: str, b: str) -> float:
    row = list(range(len(b) + 1))
    for i, x in enumerate(a, 1):
        last, row[0] = row[0], i
        for j, y in enumerate(b, 1):
            last, row[j] = row[j], min(row[j] + 1, row[j - 1] + 1, last + (x != y))
    return round(row[-1] / max(1, len(a)), 3)


def main() -> None:
    features, tokens, ctc = Wav2Vec2FeatureExtractor.from_pretrained(LETTERS), Wav2Vec2CTCTokenizer.from_pretrained(LETTERS), Wav2Vec2ForCTC.from_pretrained(LETTERS).eval()
    letters = {i: " " if c == "|" else c for c, i in tokens.get_vocab().items() if c[0] not in "[<"}
    whisper = WhisperModel(WORDS, device="cpu", compute_type="int8")
    whisper.max_length = 880
    best, again, takes = {}, None, []
    kept = Path("/tmp/best")
    kept.mkdir()
    for turn in range(1, TURNS + 1):
        subprocess.run(["npm", "run", "voice"], check=True)
        rows = re.findall(r'/(\w+)\.mp3"></audio><br>(.*?)</p>', Path("voice/listen.html").read_text(encoding="utf-8"))
        for key, said in rows:
            if again is not None and key not in again:
                continue
            file = Path(f"public/voice/{key}.mp3")
            wave, _ = librosa.load(file, sr=16000)
            with torch.inference_mode():
                ids = ctc(features(wave, sampling_rate=16000, return_tensors="pt").input_values).logits.argmax(-1)[0].tolist()
            one = "".join(letters.get(i, "") for i, before in zip(ids, [-1, *ids]) if i != before)
            parts, _ = whisper.transcribe(wave, language="bn", beam_size=1, temperature=0.0, without_timestamps=True, condition_on_previous_text=False)
            two = " ".join(part.text.strip() for part in parts)
            take = {"key": key, "turn": turn, "said": said, "seconds": round(len(wave) / 16000, 2), "letters": one, "letters_apart": apart(sound(said), sound(one)), "words": two, "words_apart": apart(sound(said), sound(two))}
            take["score"] = round(take["words_apart"] + take["letters_apart"] / 5, 3)
            takes.append(take)
            if key not in best or take["score"] < best[key]["score"]:
                best[key] = take
                shutil.copy(file, kept)
        Path("/tmp/heard.json").write_text(json.dumps({"best": list(best.values()), "takes": takes}, ensure_ascii=False, indent=1), encoding="utf-8")
        again = {key for key, take in best.items() if take["words_apart"] > 0.04}
        print(f"turn {turn}: {len(best)} sentences, {len(again)} not understood word for word, mean {sum(t['words_apart'] for t in best.values()) / len(best):.4f}", flush=True)
        if turn < TURNS:
            for key in again:
                Path(f"public/voice/{key}.mp3").unlink()
    for file in kept.iterdir():
        shutil.copy(file, "public/voice")


if __name__ == "__main__":
    main()
