"""Makes bn-vits.onnx, the voice Jukti speaks Bangla with (spec 39), from the published model. Needed once: the result is
in the repository. Run it from web/, in a virtual environment of its own (about 1 GB of packages and a 1 GB download):

  pip install -r voice/requirements.txt
  python voice/export.py                          # or: python voice/export.py <folder with config.json and pytorch_model.pth>

The published file holds everything that training needs. This keeps the 29 million numbers that speak, as 16-bit ones, which
makes 57 MB of 998 and fits GitHub's limit of 100 MB a file. The checks at the end compare it with the original.
"""

import sys
from pathlib import Path

import numpy as np
import onnx
import onnxruntime
import torch
from huggingface_hub import hf_hub_download
from onnx import TensorProto, helper, numpy_helper
from TTS.tts.configs.vits_config import VitsConfig
from TTS.tts.models.vits import Vits

REPO = "EMTIAZZ/bangladeshi-bangla-tts-vits"
OUT = Path(__file__).with_name("bn-vits.onnx")


def files() -> tuple[str, str]:
    if len(sys.argv) > 1:
        return str(Path(sys.argv[1]) / "config.json"), str(Path(sys.argv[1]) / "pytorch_model.pth")
    return hf_hub_download(REPO, "config.json"), hf_hub_download(REPO, "pytorch_model.pth")


def load(config_file: str, weights_file: str) -> Vits:
    config = VitsConfig()
    config.load_json(config_file)
    model = Vits.init_from_config(config)
    # weights_only: a checkpoint is a pickle, and a pickle from the internet must not run code here
    model.load_state_dict(torch.load(weights_file, map_location="cpu", mmap=True, weights_only=True)["model"])
    return model.eval()


def tell_lengths(graph: onnx.GraphProto) -> None:
    """A second result, `lengths`: how many frames of 256 samples each character lasts, so that the lead-in can be cut off."""
    rounded, = (n for n in graph.node if n.op_type == "Ceil")
    graph.node.append(helper.make_node("Identity", [rounded.output[0]], ["lengths"]))
    graph.output.append(helper.make_tensor_value_info("lengths", TensorProto.FLOAT, [1, 1, "characters"]))


def halve(graph: onnx.GraphProto) -> None:
    """Every large table of numbers as 16-bit ones, turned back into 32-bit ones when the file is loaded."""
    back = []
    for t in graph.initializer:
        if t.data_type == TensorProto.FLOAT and np.prod(t.dims) > 256:
            name = t.name
            t.CopyFrom(numpy_helper.from_array(numpy_helper.to_array(t).astype(np.float16), f"{name}.half"))
            back.append(helper.make_node("Cast", [t.name], [name], to=TensorProto.FLOAT))
    nodes = [*back, *graph.node]
    del graph.node[:]
    graph.node.extend(nodes)


def say(file: Path, ids: list[int]) -> np.ndarray:
    """The sentence without the model's chance variation, so that two files can be compared."""
    session = onnxruntime.InferenceSession(str(file), providers=["CPUExecutionProvider"])
    return session.run(None, {"input": np.array([ids]), "input_lengths": np.array([len(ids)]), "scales": np.array([0, 1, 0], np.float32)})[0].ravel()


def main() -> None:
    model = load(*files())
    alphabet = model.tokenizer.characters
    ids = [alphabet.char_to_id("<BLNK>")]
    for c in "আপনার পাসপোর্ট সবসময় নিজের কাছে রাখুন।".replace("\u09af\u09bc", "\u09df"):
        ids += [alphabet.char_to_id(c), alphabet.char_to_id("<BLNK>")]
    model.inference_noise_scale = model.inference_noise_scale_dp = 0
    with torch.no_grad():
        original = model.inference(torch.tensor([ids]))["model_outputs"].numpy().ravel()

    full = OUT.with_suffix(".full.onnx")
    model.export_onnx(str(full), verbose=False)
    onnx_model = onnx.load(str(full))
    tell_lengths(onnx_model.graph)
    halve(onnx_model.graph)
    onnx_model.doc_string = f"{REPO} by Emtiaz Uddin Ahmed, Apache-2.0. Changed: exported to ONNX without its training parts, weights stored as 16-bit numbers."
    onnx.checker.check_model(onnx_model)
    onnx.save(onnx_model, str(OUT))

    for name, file in (("exported", full), ("with 16-bit numbers", OUT)):
        wave = say(file, ids)
        longer = len(wave) - len(original)
        if longer:  # a rounded number can move the end of a sound by a frame, and then the waves can't be laid side by side
            print(f"{name}: {file.stat().st_size / 1e6:.0f} MB, {longer / 22.05:+.0f} ms longer than the original")
            assert file is OUT and abs(longer) <= 1024, "this is another voice than the original"
            continue
        noise = np.sqrt(np.mean((wave - original) ** 2) / np.mean(original**2))
        print(f"{name}: {file.stat().st_size / 1e6:.0f} MB, differs from the original by {noise:.2%}")
        assert noise < 0.05, "this is another voice than the original"
    full.unlink()


if __name__ == "__main__":
    main()
