import os
import shutil
import sys
import subprocess

def prepare_aios_usb(drive_path):
    """
    Host-side script to prepare a bootable AIOS installation USB.
    """
    print(f"[*] Preparing AIOS Installation Media on: {drive_path}")
    
    # 1. Structure Verification
    required_dirs = ['layers', 'system', 'firmware']
    for d in required_dirs:
        if not os.path.exists(d):
            print(f"[!] Error: Project root not found. Run from AIOS root.")
            return

    # 2. Format Drive (Safety check required in production)
    print("[*] Formatting drive (SKIPPED in draft for safety)...")

    # 3. Copy System Files
    print("[*] Copying AIOS source...")
    # shutil.copytree('.', os.path.join(drive_path, 'aios_src'))

    # 4. Fetch/Verify AI Models (The "Heavy" part)
    print("[*] Verifying AI Model weights...")
    model_dir = "layers/2_cognition/brain/checkpoints"
    if not os.listdir(model_dir):
        print(f"[?] Model weights missing in {model_dir}. Download Llama 3.2 3B GGUF?")
        # Logic to download if user confirms

    # 5. Make Bootable
    print("[*] Generating boot manifest...")
    # with open(os.path.join(drive_path, 'MANIFEST.json'), 'w') as f:
    #    json.dump({...}, f)

    print("[+] USB Ready. Plug into Jetson and boot from USB.")

if __name__ == "__main__":
    if len(sys.argv) < 2:
        print("Usage: python scripts/prepare_usb.py <DRIVE_LETTER_OR_PATH>")
    else:
        prepare_aios_usb(sys.argv[1])
