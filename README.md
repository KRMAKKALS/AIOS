# AIOS — Autonomous Intelligence Operating System

**Self-learning AI OS for NVIDIA Jetson platforms.**

AIOS is designed to be a "Zero-Config" intelligence layer. Once installed on a Jetson (Thor/Nano/Orin), it begins an autonomous discovery phase—identifying hardware, synthesizing drivers, and learning the user's habits through a continuous ReAct loop.

## 🧪 Testing the OS

### 1. Logical Simulation (On your PC)
You don't need a Jetson to test the "Intelligence" logic. I've included a simulator that runs the IPC bus, the HAL daemon, and the Driver Oracle on your host machine.

```bash
# Install dependencies
pip install pyyaml  # required for config reading
# Run the simulator
python simulator.py
```
**What will happen:**
*   The **IPC Bus** starts.
*   The **HAL Daemon** simulates a "USB Sound System" connection.
*   The **Driver Oracle** will automatically run its research/synthesis pipeline.
*   The **Perception Bridge** will switch outputs and "speak" a confirmation to the console.

### 2. Virtual Machine Testing (QEMU)
VirtualBox is primarily for x86 architecture. Since Jetson uses **ARM64 (AArch64)**, it won't boot directly in VirtualBox without heavy performance loss. 

To test the full boot sequence, use **QEMU**:
```bash
qemu-system-aarch64 -M virt -cpu cortex-a57 -m 4G \
  -drive if=none,file=aios_image.raw,format=raw,id=hd0 \
  -device virtio-blk-device,drive=hd0 \
  -netdev user,id=mynet -device virtio-net-device,netdev=mynet \
  -nographic
```

### 3. ISO Generation
To create a bootable `.iso` or `.raw` image for hardware:
1.  Navigate to `layers/0_kernel/`.
2.  Use the `yocto-build.sh` script (coming in next draft) or standard `dd` commands to wrap the `scripts/install.sh` onto a USB stick.
    Run the preparation script on your host machine:
    ```bash
    python scripts/prepare_usb.py E:  # Replace E: with your USB drive path
    ```
2.  **Boot Jetson**:
    Plug the USB into your Jetson Orin Nano / Thor board. Power on and hold the boot-select button (or set BIOS to Boot from USB).
3.  **Automatic Setup**:
    The `scripts/install.sh` will trigger:
    *   **NeuralKernel Flash**: Installs the stripped-down Linux base.
    *   **Weight Onboarding**: Loads the LLM, ASR, and TTS models.
    *   **Hardware Probe**: Auto-detects all peripheral buses.

## 🧠 Core Capabilities

### 1. Higher-End Hardware Adaptation
If you connect an unknown I2C/USB device, the **Driver Oracle** (Layer 3) will:
*   Probe the registers via eBPF.
*   Synthesize a C-based driver using the local Llama-3.2 model.
*   Validate the driver in a sandbox before "registering" it as a new system capability.

### 2. Interactive Self-Learning
*   **Experience Buffer**: All mistakes, corrections, and successes are logged.
*   **Nightly Evolution**: During idle hours (2 AM), AIOS uses **QLoRA** to fine-tune its own planning and recognition adapters. It literally wakes up smarter every day.

### 3. Unified Intelligence Bus (IPC)
No layer is "hard-coded" to another. Everything communicates via a high-speed Unix Socket Bus (`system/bus/ipc_bus.py`). You can swap the LLM or the TTS engine without breaking the system.

## 📂 Project Structure
*   `layers/0-5`: The layered intelligence stack.
*   `system/`: Root system management & IPC bus.
*   `scripts/`: Installation and deployment tools.

## 🛠 Status: ALPHA
This is a draft architectural implementation. Core logic for `PlanningLoop` and `DriverOracle` is in place with safety patches applied.
