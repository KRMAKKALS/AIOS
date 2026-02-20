#!/usr/bin/env python3
"""
AIOS Model Downloader — Fetches all AI weights for offline operation.

Run this ONCE while you have internet. After that, AIOS runs fully offline.

Usage:
    python scripts/download_models.py              # Download everything
    python scripts/download_models.py --llm-only   # Only the LLM
    python scripts/download_models.py --verify      # Check what's already downloaded
"""

import os
import sys
import json
import hashlib
import argparse
import pathlib
import shutil
from urllib.request import urlretrieve
from urllib.error import URLError

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]

# ═══════════════════════════════════════════════════════════════
# MODEL REGISTRY — Everything AIOS needs to run offline
# ═══════════════════════════════════════════════════════════════

MODELS = {
    # ── Layer 2: Cognitive Core (LLM) ──
    "llama_3_2_3b": {
        "name": "Llama 3.2 3B (Q4_K_M GGUF)",
        "url": "https://huggingface.co/bartowski/Llama-3.2-3B-Instruct-GGUF/resolve/main/Llama-3.2-3B-Instruct-Q4_K_M.gguf",
        "dest": "layers/2_cognition/brain/checkpoints/llama3_2_3b.gguf",
        "size_gb": 2.0,
        "required": True,
        "layer": "Cognitive Core",
    },
    "phi_3_mini": {
        "name": "Phi-3 Mini (Q4 GGUF)",
        "url": "https://huggingface.co/microsoft/Phi-3-mini-4k-instruct-gguf/resolve/main/Phi-3-mini-4k-instruct-q4.gguf",
        "dest": "layers/2_cognition/brain/checkpoints/phi3_mini.gguf",
        "size_gb": 2.3,
        "required": False,
        "layer": "Cognitive Core (Fallback)",
    },

    # ── Layer 1: Perception — ASR ──
    "whisper_small": {
        "name": "Whisper Small (Speech Recognition)",
        "url": "https://openaipublic.azureedge.net/main/whisper/models/345ae4da62f9b3d59415adc60127b97c714f32e89e936602e85993674d08dcb1/small.pt",
        "dest": "layers/1_perception/asr/checkpoints/whisper_small.pt",
        "size_gb": 0.46,
        "required": True,
        "layer": "Perception (ASR)",
    },

    # ── Layer 1: Perception — TTS ──
    "piper_en_us": {
        "name": "Piper TTS (English US Voice)",
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx",
        "dest": "layers/1_perception/tts/voices/en_US-lessac-medium.onnx",
        "size_gb": 0.06,
        "required": True,
        "layer": "Perception (TTS)",
    },
    "piper_en_us_config": {
        "name": "Piper TTS Config",
        "url": "https://huggingface.co/rhasspy/piper-voices/resolve/main/en/en_US/lessac/medium/en_US-lessac-medium.onnx.json",
        "dest": "layers/1_perception/tts/voices/en_US-lessac-medium.onnx.json",
        "size_gb": 0.001,
        "required": True,
        "layer": "Perception (TTS)",
    },

    # ── Layer 1: Perception — VAD ──
    "silero_vad": {
        "name": "Silero VAD (Voice Activity Detection)",
        "url": "https://models.silero.ai/models/en/en_v5.jit",
        "dest": "layers/1_perception/asr/checkpoints/silero_vad_v5.jit",
        "size_gb": 0.002,
        "required": True,
        "layer": "Perception (VAD)",
    },

    # ── Layer 1: Perception — Vision ──
    "yolov8_nano": {
        "name": "YOLOv8 Nano (Object Detection)",
        "url": "https://github.com/ultralytics/assets/releases/download/v8.1.0/yolov8n.pt",
        "dest": "layers/1_perception/vision/checkpoints/yolov8n.pt",
        "size_gb": 0.006,
        "required": False,
        "layer": "Perception (Vision)",
    },

    # ── Layer 2: Embeddings for Knowledge Graph ──
    "sentence_embeddings": {
        "name": "all-MiniLM-L6 (Sentence Embeddings for FAISS)",
        "url": "HF_MODEL:sentence-transformers/all-MiniLM-L6-v2",
        "dest": "layers/2_cognition/memory/embeddings/all-MiniLM-L6-v2",
        "size_gb": 0.08,
        "required": True,
        "layer": "Cognitive Core (Memory)",
    },
}

# ═══════════════════════════════════════════════════════════════

def print_banner():
    print("=" * 60)
    print("   AIOS Model Downloader — Offline Preparation Tool")
    print("=" * 60)
    total = sum(m["size_gb"] for m in MODELS.values() if m["required"])
    optional = sum(m["size_gb"] for m in MODELS.values() if not m["required"])
    print(f"   Required: ~{total:.1f} GB | Optional: ~{optional:.1f} GB")
    print("=" * 60)


def verify_models() -> dict:
    """Check which models are already downloaded."""
    status = {}
    for key, model in MODELS.items():
        dest = PROJECT_ROOT / model["dest"]
        if dest.exists():
            size_mb = dest.stat().st_size / (1024 * 1024)
            status[key] = {"downloaded": True, "size_mb": round(size_mb, 1)}
        else:
            status[key] = {"downloaded": False}
    return status


def download_file(url: str, dest: pathlib.Path, name: str) -> bool:
    """Download a single file with progress."""
    dest.parent.mkdir(parents=True, exist_ok=True)

    if dest.exists():
        print(f"  [SKIP] {name} — already downloaded")
        return True

    print(f"  [DOWNLOAD] {name}")
    print(f"    URL:  {url}")
    print(f"    Dest: {dest}")

    try:
        def progress(count, block_size, total_size):
            if total_size > 0:
                pct = min(100, count * block_size * 100 // total_size)
                bar = "█" * (pct // 2) + "░" * (50 - pct // 2)
                print(f"\r    [{bar}] {pct}%", end="", flush=True)

        urlretrieve(url, str(dest), reporthook=progress)
        print(f"\r    [{'█' * 50}] 100% ✓")
        return True

    except URLError as e:
        print(f"\n  [ERROR] Download failed: {e}")
        return False
    except Exception as e:
        print(f"\n  [ERROR] Unexpected error: {e}")
        if dest.exists():
            dest.unlink()
        return False


def download_hf_model(model_name: str, dest: pathlib.Path, display_name: str) -> bool:
    """Download a HuggingFace model using transformers library."""
    if dest.exists() and any(dest.iterdir()):
        print(f"  [SKIP] {display_name} — already downloaded")
        return True

    print(f"  [DOWNLOAD] {display_name} (HuggingFace)")
    try:
        from transformers import AutoTokenizer, AutoModel
        dest.mkdir(parents=True, exist_ok=True)
        print(f"    Downloading tokenizer...")
        AutoTokenizer.from_pretrained(model_name, cache_dir=str(dest))
        print(f"    Downloading model...")
        AutoModel.from_pretrained(model_name, cache_dir=str(dest))
        print(f"    ✓ Complete")
        return True
    except ImportError:
        print(f"  [ERROR] transformers not installed. Run: pip install transformers")
        return False
    except Exception as e:
        print(f"  [ERROR] HF download failed: {e}")
        return False


def download_all(required_only: bool = False, llm_only: bool = False):
    """Download all models."""
    print_banner()

    results = {"success": [], "failed": [], "skipped": []}

    for key, model in MODELS.items():
        if llm_only and "Cognitive Core" not in model["layer"]:
            continue
        if required_only and not model["required"]:
            results["skipped"].append(model["name"])
            continue

        dest = PROJECT_ROOT / model["dest"]
        url = model["url"]

        print(f"\n[{model['layer']}] {model['name']} (~{model['size_gb']} GB)")

        if url.startswith("HF_MODEL:"):
            hf_name = url.replace("HF_MODEL:", "")
            ok = download_hf_model(hf_name, dest, model["name"])
        else:
            ok = download_file(url, dest, model["name"])

        if ok:
            results["success"].append(model["name"])
        else:
            results["failed"].append(model["name"])

    # ── Summary ──
    print("\n" + "=" * 60)
    print(f"  ✓ Downloaded: {len(results['success'])}")
    print(f"  ✗ Failed:     {len(results['failed'])}")
    print(f"  ○ Skipped:    {len(results['skipped'])}")
    if results["failed"]:
        print(f"\n  Failed models: {results['failed']}")
        print("  Re-run this script to retry failed downloads.")
    else:
        print("\n  🎉 All models ready. AIOS can now run fully OFFLINE.")
    print("=" * 60)

    # Save manifest
    manifest_path = PROJECT_ROOT / "models_manifest.json"
    manifest = {}
    for key, model in MODELS.items():
        dest = PROJECT_ROOT / model["dest"]
        manifest[key] = {
            "name": model["name"],
            "path": model["dest"],
            "downloaded": dest.exists(),
            "layer": model["layer"],
        }
    with open(manifest_path, "w") as f:
        json.dump(manifest, f, indent=2)
    print(f"  Manifest saved to: {manifest_path}")


def show_status():
    """Show current download status."""
    print_banner()
    status = verify_models()
    print(f"\n{'Model':<45} {'Status':<12} {'Size'}")
    print("─" * 70)
    for key, model in MODELS.items():
        s = status[key]
        tag = "✓ Ready" if s["downloaded"] else "✗ Missing"
        size = f"{s.get('size_mb', 0)} MB" if s["downloaded"] else f"~{model['size_gb']*1024:.0f} MB needed"
        req = " [REQUIRED]" if model["required"] else ""
        print(f"  {model['name']:<43} {tag:<12} {size}{req}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="AIOS Model Downloader")
    parser.add_argument("--verify", action="store_true", help="Show download status")
    parser.add_argument("--llm-only", action="store_true", help="Download only LLM models")
    parser.add_argument("--required-only", action="store_true", help="Skip optional models")
    args = parser.parse_args()

    if args.verify:
        show_status()
    else:
        download_all(required_only=args.required_only, llm_only=args.llm_only)
