# AIOS Core Architecture Specification

## 1. Adaptive Hardware Layer (Layer 3)
The most ambitious part of AIOS is the **AI Driver Generation Pipeline**.

### Discovery Engine
- Uses `eBPF` to hook into the kernel's `device_add` events.
- Extracts `VID/PID`, class descriptors, and I/O register snapshots.

### Generation Workflow
1. **Context Extraction**: LLM analyzes register patterns via bus probing.
2. **Template Matching**: Matches device to a known template (e.g., "Generic I2C Sensor").
3. **Logic Synthesis**: Generates a userspace driver (using `libusb` or `i2c-dev`) first to validate logic.
4. **Kernel Promotion**: If stable, converts to a kernel module using predefined safe primitives.
5. **Sandbox Test**: Loads the driver in a restricted VM/Container to check for panics before system-wide deployment.

## 2. Cognitive Core & Memory (Layer 2)
### Hierarchical Memory System
- **Working Memory**: KV-Cache in GPU VRAM (persistent across turns).
- **Episodic Memory**: Every action stored in a FAISS vector database.
- **Semantic Memory**: Knowledge graph built from technical manuals and user preferences (SQLite).

### Agent Loop (ReAct)
The system doesn't just respond; it plans.
`User: "Add this new I2C temperature sensor"`
`AI: [Search templates] -> [Probe registers] -> [Draft driver] -> [Compile] -> [Test] -> [Register syscall]`

## 3. Evolution Engine (Layer 5)
### Nightly Self-Improvement
- The OS tracks "Confidence Scores" for its actions.
- Failed tasks trigger an "Experience Replay" during idle hours (nightly).
- Uses **QLoRA** on the Jetson Orin's local GPU to fine-tune the planning model based on user corrections.

## 4. Perception Pipeline (Layer 1)
### Real-time Multimodal Fusion
- Audio (Whisper) + Video (YOLO) flow into a single `Context Stream`.
- The system "sees" what you are pointing at while you speak.
- Low-latency TTS using **Piper** for sub-100ms response start.
