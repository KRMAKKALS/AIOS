#!/usr/bin/env python3
"""
AIOS Bootstrap — One-command setup for the entire system.

This script:
1. Creates a Python virtual environment
2. Installs all pip dependencies (offline-capable if wheels are cached)
3. Downloads all AI model weights
4. Initializes the SQLite databases
5. Verifies everything is ready

Usage:
    python scripts/bootstrap.py                # Full setup (needs internet first time)
    python scripts/bootstrap.py --offline      # Install from cached wheels + models
    python scripts/bootstrap.py --verify       # Check system readiness
    python scripts/bootstrap.py --cache-offline # Package for offline USB install
"""

import os
import sys
import subprocess
import pathlib
import platform
import argparse
import json
import sqlite3
import shutil

PROJECT_ROOT = pathlib.Path(__file__).resolve().parents[1]
VENV_DIR = PROJECT_ROOT / ".venv"
WHEEL_CACHE = PROJECT_ROOT / "offline_cache" / "wheels"
MODEL_CACHE = PROJECT_ROOT / "offline_cache" / "models"


def print_step(step_num, title):
    print(f"\n{'━' * 60}")
    print(f"  Step {step_num}: {title}")
    print(f"{'━' * 60}")


def get_pip():
    """Return the path to pip — prefers venv, falls back to system."""
    if platform.system() == "Windows":
        venv_pip = VENV_DIR / "Scripts" / "pip.exe"
    else:
        venv_pip = VENV_DIR / "bin" / "pip"
    if venv_pip.exists():
        return str(venv_pip)
    # Fallback to system pip
    return sys.executable.replace("python", "pip") if "python" in sys.executable else "pip"


def get_python():
    """Return the path to python — prefers venv, falls back to system."""
    if platform.system() == "Windows":
        venv_py = VENV_DIR / "Scripts" / "python.exe"
    else:
        venv_py = VENV_DIR / "bin" / "python"
    if venv_py.exists():
        return str(venv_py)
    return sys.executable


def step_1_create_venv():
    """Create an isolated Python virtual environment."""
    print_step(1, "Creating Virtual Environment")

    if VENV_DIR.exists():
        print(f"  [SKIP] Virtual environment already exists at {VENV_DIR}")
        return True

    print(f"  Creating venv at: {VENV_DIR}")
    result = subprocess.run(
        [sys.executable, "-m", "venv", str(VENV_DIR)],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  [ERROR] Failed to create venv: {result.stderr}")
        return False

    print("  ✓ Virtual environment created")
    return True


def step_2_install_deps(offline: bool = False):
    """Install all Python packages from requirements.txt."""
    print_step(2, "Installing Python Dependencies")

    pip = get_pip()
    req_file = str(PROJECT_ROOT / "requirements.txt")

    # Upgrade pip first
    subprocess.run([pip, "install", "--upgrade", "pip"], capture_output=True)

    if offline:
        if not WHEEL_CACHE.exists() or not any(WHEEL_CACHE.iterdir()):
            print("  [ERROR] Offline cache is empty. Run without --offline first to cache wheels.")
            return False
        print(f"  Installing from offline cache: {WHEEL_CACHE}")
        result = subprocess.run(
            [pip, "install", "--no-index", "--find-links", str(WHEEL_CACHE), "-r", req_file],
            capture_output=True, text=True
        )
    else:
        print("  Installing from PyPI...")
        result = subprocess.run(
            [pip, "install", "-r", req_file],
            capture_output=True, text=True
        )

        if result.returncode == 0:
            print(f"  Caching wheels for offline use...")
            WHEEL_CACHE.mkdir(parents=True, exist_ok=True)
            subprocess.run(
                [pip, "download", "-r", req_file, "-d", str(WHEEL_CACHE)],
                capture_output=True
            )

    if result.returncode != 0:
        print(f"  [WARNING] Some packages may have failed:")
        for line in result.stderr.split("\n"):
            if "error" in line.lower() or "failed" in line.lower():
                print(f"    {line.strip()}")
        print("  Continuing anyway — some packages are optional.")
        return True

    print("  ✓ All dependencies installed")
    return True


def step_3_download_models(offline: bool = False):
    """Download all AI model weights."""
    print_step(3, "Downloading AI Model Weights")

    if offline:
        if not MODEL_CACHE.exists():
            print("  [SKIP] No model cache found. Models must be downloaded with internet.")
            return True
        print("  Restoring models from offline cache...")
        # Copy cached models to their correct paths
        dl_script = PROJECT_ROOT / "scripts" / "download_models.py"
        if dl_script.exists():
            # Load MODELS dict from the download script
            import importlib.util
            spec = importlib.util.spec_from_file_location("dl", str(dl_script))
            dl = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(dl)
            for key, model in dl.MODELS.items():
                cache_dir = MODEL_CACHE / key
                dest = PROJECT_ROOT / model["dest"]
                if cache_dir.exists():
                    for cached_file in cache_dir.iterdir():
                        dest.parent.mkdir(parents=True, exist_ok=True)
                        if not dest.exists():
                            shutil.copy2(cached_file, dest)
                            print(f"    Restored: {model['name']}")
        print("  ✓ Models restored from cache")
        return True

    python = get_python()
    dl_script = str(PROJECT_ROOT / "scripts" / "download_models.py")

    print("  Launching model downloader...")
    result = subprocess.run(
        [python, dl_script, "--required-only"],
        cwd=str(PROJECT_ROOT)
    )
    return result.returncode == 0


def step_4_init_databases():
    """Initialize all SQLite databases used by AIOS — directly, no subprocess."""
    print_step(4, "Initializing Databases")

    db_schemas = {
        "Knowledge Graph": {
            "path": PROJECT_ROOT / "layers" / "2_cognition" / "memory" / "knowledge.db",
            "tables": [
                """CREATE TABLE IF NOT EXISTS nodes (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL, label TEXT NOT NULL,
                    properties TEXT DEFAULT '{}', confidence REAL DEFAULT 0.5,
                    created_at REAL, last_accessed REAL
                )""",
                """CREATE TABLE IF NOT EXISTS edges (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    source_id INTEGER, target_id INTEGER,
                    relation TEXT NOT NULL, weight REAL DEFAULT 1.0, created_at REAL
                )""",
                """CREATE TABLE IF NOT EXISTS patterns (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    trigger TEXT NOT NULL, action TEXT NOT NULL,
                    frequency INTEGER DEFAULT 1, last_seen REAL, auto_approved INTEGER DEFAULT 0
                )""",
            ]
        },
        "Experience Buffer": {
            "path": PROJECT_ROOT / "layers" / "5_evolution" / "experience.db",
            "tables": [
                """CREATE TABLE IF NOT EXISTS experiences (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    type TEXT NOT NULL, payload TEXT NOT NULL,
                    reward REAL DEFAULT 0.0, used_in_training INTEGER DEFAULT 0,
                    timestamp REAL NOT NULL
                )""",
            ]
        },
        "Performance Metrics": {
            "path": PROJECT_ROOT / "layers" / "5_evolution" / "metrics.db",
            "tables": [
                """CREATE TABLE IF NOT EXISTS task_metrics (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    task_type TEXT, success INTEGER, duration_ms REAL,
                    retries INTEGER DEFAULT 0, user_satisfaction TEXT DEFAULT 'unknown',
                    confidence_before REAL, confidence_after REAL, timestamp REAL
                )""",
                """CREATE TABLE IF NOT EXISTS system_health (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    metric_name TEXT, value REAL, timestamp REAL
                )""",
            ]
        },
        "Driver Cache": {
            "path": PROJECT_ROOT / "layers" / "3_hardware" / "driver_cache.db",
            "tables": [
                """CREATE TABLE IF NOT EXISTS drivers (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    vid TEXT NOT NULL, pid TEXT NOT NULL,
                    device_class TEXT, code TEXT NOT NULL,
                    validated INTEGER DEFAULT 0,
                    created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
                )""",
            ]
        },
    }

    for name, schema in db_schemas.items():
        db_path = schema["path"]
        db_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            conn = sqlite3.connect(str(db_path))
            for table_sql in schema["tables"]:
                conn.execute(table_sql)
            conn.commit()
            conn.close()
            print(f"  [OK] {name} -> {db_path.relative_to(PROJECT_ROOT)}")
        except Exception as e:
            print(f"  [WARN] {name}: {e}")

    print("  ✓ All databases initialized")
    return True


def step_5_create_dirs():
    """Ensure all required directories exist."""
    print_step(5, "Creating Directory Structure")

    dirs = [
        "layers/0_kernel",
        "layers/1_perception/asr/checkpoints",
        "layers/1_perception/tts/voices",
        "layers/1_perception/vision/checkpoints",
        "layers/2_cognition/brain/checkpoints",
        "layers/2_cognition/memory/embeddings",
        "layers/2_cognition/agent",
        "layers/3_hardware/generation",
        "layers/3_hardware/templates",
        "layers/4_interface",
        "layers/5_evolution",
        "system/bus",
        "scripts",
        "tmp",
        "logs",
        "offline_cache/wheels",
        "offline_cache/models",
    ]

    for d in dirs:
        path = PROJECT_ROOT / d
        path.mkdir(parents=True, exist_ok=True)

    print(f"  ✓ {len(dirs)} directories ensured")
    return True


def step_6_verify():
    """Run verification checks."""
    print_step(6, "System Verification")

    checks = []

    # Check Python version
    py_ver = f"{sys.version_info.major}.{sys.version_info.minor}"
    ok = sys.version_info >= (3, 10)
    checks.append(("Python >= 3.10", ok, f"v{py_ver}"))

    # Check venv
    checks.append(("Virtual Environment", VENV_DIR.exists(), str(VENV_DIR)))

    # Check requirements.txt
    checks.append(("requirements.txt", (PROJECT_ROOT / "requirements.txt").exists(), ""))

    # Check key model files
    llm_path = PROJECT_ROOT / "layers/2_cognition/brain/checkpoints/llama3_2_3b.gguf"
    checks.append(("LLM Model (Llama 3.2)", llm_path.exists(),
                    f"{llm_path.stat().st_size / 1e9:.1f} GB" if llm_path.exists() else "NOT DOWNLOADED"))

    whisper_path = PROJECT_ROOT / "layers/1_perception/asr/checkpoints/whisper_small.pt"
    checks.append(("ASR Model (Whisper)", whisper_path.exists(),
                    "Ready" if whisper_path.exists() else "NOT DOWNLOADED"))

    tts_path = PROJECT_ROOT / "layers/1_perception/tts/voices/en_US-lessac-medium.onnx"
    checks.append(("TTS Voice (Piper)", tts_path.exists(),
                    "Ready" if tts_path.exists() else "NOT DOWNLOADED"))

    # Check databases
    for db_name, db_path in [
        ("Knowledge Graph DB", "layers/2_cognition/memory/knowledge.db"),
        ("Experience Buffer DB", "layers/5_evolution/experience.db"),
        ("Metrics DB", "layers/5_evolution/metrics.db"),
        ("Driver Cache DB", "layers/3_hardware/driver_cache.db"),
    ]:
        exists = (PROJECT_ROOT / db_path).exists()
        checks.append((db_name, exists, "Ready" if exists else "Missing"))

    # Print results
    all_ok = True
    for name, ok, detail in checks:
        icon = "✓" if ok else "✗"
        print(f"  {icon} {name:<30} {detail}")
        if not ok:
            all_ok = False

    print()
    if all_ok:
        print("  🎉 AIOS is fully configured and ready for offline operation!")
    else:
        print("  ⚠ Some components are missing. Run bootstrap again or download models.")

    return all_ok


def cache_for_offline():
    """Package everything needed for offline USB installation."""
    print_step("*", "Creating Offline Package")

    cache_dir = PROJECT_ROOT / "offline_cache"
    cache_dir.mkdir(exist_ok=True)

    # Cache pip wheels — use system pip since venv may not exist
    print("  Caching Python wheels...")
    WHEEL_CACHE.mkdir(parents=True, exist_ok=True)
    pip = get_pip()
    req_file = str(PROJECT_ROOT / "requirements.txt")
    result = subprocess.run(
        [sys.executable, "-m", "pip", "download", "-r", req_file, "-d", str(WHEEL_CACHE)],
        capture_output=True, text=True
    )
    if result.returncode != 0:
        print(f"  [WARNING] Some wheels failed to cache (may need internet):")
        for line in result.stderr.split("\n"):
            if "error" in line.lower():
                print(f"    {line.strip()}")
    else:
        wheel_count = len(list(WHEEL_CACHE.glob("*")))
        print(f"  ✓ {wheel_count} wheel packages cached")

    # Copy model files to cache
    print("  Caching model weights...")
    MODEL_CACHE.mkdir(parents=True, exist_ok=True)
    dl_script = PROJECT_ROOT / "scripts" / "download_models.py"
    if dl_script.exists():
        import importlib.util
        spec = importlib.util.spec_from_file_location("dl", str(dl_script))
        dl = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(dl)
        cached_count = 0
        for key, model in dl.MODELS.items():
            src = PROJECT_ROOT / model["dest"]
            if src.exists():
                dst = MODEL_CACHE / key / src.name
                dst.parent.mkdir(parents=True, exist_ok=True)
                if not dst.exists():
                    shutil.copy2(src, dst)
                    print(f"    Cached: {model['name']}")
                    cached_count += 1
                else:
                    print(f"    [SKIP] {model['name']} — already cached")
            else:
                print(f"    [MISS] {model['name']} — not downloaded, skipping")
        print(f"  ✓ {cached_count} models cached")
    else:
        print("  [WARN] download_models.py not found")

    # Summary
    total_size = sum(f.stat().st_size for f in cache_dir.rglob("*") if f.is_file())
    print(f"\n  ✓ Offline package ready at: offline_cache/")
    print(f"    Total cache size: {total_size / 1e9:.2f} GB")
    print("  Copy this folder to your USB for offline installation.")


def main():
    parser = argparse.ArgumentParser(
        description="AIOS Bootstrap — Complete system setup"
    )
    parser.add_argument("--offline", action="store_true",
                        help="Install from cached wheels/models (no internet)")
    parser.add_argument("--verify", action="store_true",
                        help="Only verify system readiness")
    parser.add_argument("--skip-models", action="store_true",
                        help="Skip model downloads (install deps only)")
    parser.add_argument("--cache-offline", action="store_true",
                        help="Package everything for offline USB")
    args = parser.parse_args()

    print("=" * 60)
    print("   AIOS — Autonomous Intelligence Operating System")
    print("   Bootstrap & Installation")
    print("=" * 60)
    print(f"   Platform: {platform.system()} {platform.machine()}")
    print(f"   Python:   {sys.version.split()[0]}")
    print(f"   Root:     {PROJECT_ROOT}")

    if args.verify:
        step_6_verify()
        return

    if args.cache_offline:
        cache_for_offline()
        return

    # Full bootstrap
    ok = True
    ok = step_5_create_dirs() and ok
    ok = step_1_create_venv() and ok
    ok = step_2_install_deps(offline=args.offline) and ok
    ok = step_4_init_databases() and ok

    if not args.skip_models:
        ok = step_3_download_models(offline=args.offline) and ok

    step_6_verify()

    if ok:
        print("\n  ✅ Bootstrap complete!")
        if platform.system() == "Windows":
            print(f"  Activate venv: .venv\\Scripts\\activate")
        else:
            print(f"  Activate venv: source .venv/bin/activate")
        print(f"  Run simulator:  python simulator.py")
        print(f"  Run tests:      python -m pytest tests/")


if __name__ == "__main__":
    main()
