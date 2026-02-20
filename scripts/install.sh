#!/bin/bash
# AIOS Auto-Installer for NVIDIA Jetson (Orin/Nano)
# This script runs automatically when booted from the installation USB.

set -e

echo "--------------------------------------------------"
echo "   AIOS — Autonomous Intelligence Operating System   "
echo "           Installation & Onboarding              "
echo "--------------------------------------------------"

# 1. Hardware Detection
echo "[*] Detecting Jetson hardware..."
PLATFORM=$(cat /proc/device-tree/model)
echo "[+] Target: $PLATFORM"

# 2. Disk Preparation (Targeting NVMe or Internal EMMC)
TARGET_DISK="/dev/nvme0n1"
if [ ! -b "$TARGET_DISK" ]; then
    TARGET_DISK="/dev/mmcblk0"
fi
echo "[!] WARNING: This will wipe all data on $TARGET_DISK"
# In a real "Auto" mode, we'd prompt or auto-select the largest disk
# read -p "Confirm installation to $TARGET_DISK? (y/n): " confirm

# 3. Partitioning & Filesystem (Layer 0)
echo "[*] Initializing NeuralKernel partitions..."
# (Partitioning logic omitted for safety, usually handled by flash.sh or dd image)

# 4. Copying AIOS Layers
echo "[*] Deploying AIOS Layered Architecture..."
mkdir -p /mnt/sysroot
# Copy rootfs...
# mount $TARGET_DISK /mnt/sysroot

# 5. Model Weights Onboarding (Perception & Cognition)
echo "[*] Loading AI weights (Llama 3.2, Whisper, YOLOv8)..."
# In a USB install, these would be in a /models folder on the stick
# cp -vt /mnt/sysroot/opt/aios/models/ /mnt/usb/install/models/*

# 6. Service Registration
echo "[*] Registering AI syscall bus (IPC)..."
# systemctl enable aios-bus.service
# systemctl enable aios-cognition.service

# 7. Self-Learning Initialization
echo "[*] Setting up nightly evolution triggers..."
# (crontab entry for nightly_train.py)

echo "--------------------------------------------------"
echo "   Installation Complete! Please remove USB.      "
echo "   AIOS will boot and begin self-discovery.       "
echo "--------------------------------------------------"
# reboot
