"""Regenerate app/components_lock.json: pinned download URLs and SHA-256 for the on-demand components.

Run with the bundled runtime from the project root:  runtime\\python.exe -I tools\\make_lock.py
Edit the version pins below, run, commit the new lock file.
"""
import json
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]

# Python packages for transcription (faster-whisper and its runtime dependencies), Python 3.12 / win_amd64.
TRANSCRIPTION = {
    "faster-whisper": "1.2.1", "ctranslate2": "4.6.3", "onnxruntime": "1.32.0", "av": "15.1.0",
    "numpy": "2.5.4", "tokenizers": "0.23.3", "huggingface-hub": "2.4.0", "hf-xet": "1.8.0",
    "httpx2": "2.16.0", "httpcore2": "2.16.0", "h11": "0.16.0", "anyio": "4.16.0", "idna": "3.20",
    "truststore": "0.10.5", "click": "8.5.1", "colorama": "0.4.6", "filelock": "4.2.10",
    "fsspec": "2026.9.0", "packaging": "26.3", "pyyaml": "6.0.3", "tqdm": "4.70.1",
    "typing-extensions": "4.16.0", "flatbuffers": "25.12.19", "protobuf": "7.36.2", "setuptools": "84.2.1",
}
# NVIDIA runtime libraries used by CTranslate2 on the GPU (only the DLLs are kept).
GPU = {"nvidia-cublas-cu12": "12.9.1.4", "nvidia-cudnn-cu12": "9.29.0.40"}
MODEL_REPO = "mobiuslabsgmbh/faster-whisper-large-v3-turbo"
MODEL_FILES = ["config.json", "model.bin", "preprocessor_config.json", "tokenizer.json", "vocabulary.json"]


def get_json(url):
    request = urllib.request.Request(url, headers={"User-Agent": "fita-make-lock"})
    with urllib.request.urlopen(request, timeout=60) as response:
        return json.load(response)


def wheel(name, version):
    files = get_json(f"https://pypi.org/pypi/{name}/{version}/json")["urls"]

    def score(item):
        tags = item["filename"][:-4].split("-")[-3:]
        python, abi, platform = tags
        if platform not in ("win_amd64", "any"):
            return None
        if "cp312" in python:
            return 0
        if abi == "abi3":
            return 1
        if python.startswith("py3") or python.startswith("py2.py3"):
            return 2
        return None

    ranked = sorted((score(f), f) for f in files if f["packagetype"] == "bdist_wheel" and score(f) is not None)
    if not ranked:
        raise SystemExit(f"No Windows wheel for {name} {version}")
    chosen = ranked[0][1]
    return {"name": name, "version": version, "url": chosen["url"], "sha256": chosen["digests"]["sha256"],
            "size": chosen["size"]}


def model():
    tree = {item["path"]: item for item in get_json(f"https://huggingface.co/api/models/{MODEL_REPO}/tree/main")}
    files = []
    for name in MODEL_FILES:
        item = tree[name]
        sha = item.get("lfs", {}).get("oid")
        files.append({"name": name, "url": f"https://huggingface.co/{MODEL_REPO}/resolve/main/{name}",
                      "sha256": sha, "size": item["size"]})
    return files


lock = {
    "transcription": [wheel(n, v) for n, v in TRANSCRIPTION.items()],
    "model": {"repo": MODEL_REPO, "files": model()},
    "gpu": [wheel(n, v) for n, v in GPU.items()],
}
target = ROOT / "app" / "components_lock.json"
target.write_text(json.dumps(lock, indent=1) + "\n", encoding="utf-8")
total = lambda items: sum(i["size"] for i in items) / 1e6
print(f"transcription {total(lock['transcription']):.0f} MB, model {total(lock['model']['files']):.0f} MB, "
      f"gpu {total(lock['gpu']):.0f} MB -> {target}")
