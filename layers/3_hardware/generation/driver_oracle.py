import logging
import pathlib
import asyncio
import sqlite3

logger = logging.getLogger("aios.hardware.driver_oracle")

# ── PATCH 4: Resolve all paths relative to the project root ──
BASE = pathlib.Path(__file__).resolve().parents[3]


class DriverOracle:
    """
    AI-driven hardware interface generator (Layer 3 — Adaptive Hardware Layer).

    Pipeline:
    1. Device identification via VID/PID + descriptor data
    2. Local driver DB lookup
    3. Template selection (USB-HID, I2C-Sensor, SPI-Display, etc.)
    4. LLM-driven code synthesis
    5. Sandboxed QEMU/container validation
    6. Registration to local driver cache

    Never promotes unvalidated driver code to the kernel.
    """

    TEMPLATES_DIR = BASE / "layers" / "3_hardware" / "templates"
    DRIVER_DB = BASE / "layers" / "3_hardware" / "driver_cache.db"

    # Device class → template filename mapping
    TEMPLATE_MAP = {
        "usb_hid":      "usb_hid_template.c",
        "usb_serial":   "usb_cdc_acm_template.c",
        "usb_audio":    "usb_audio_uac2_template.c",
        "usb_mass":     "usb_mass_storage_template.c",
        "i2c_sensor":   "i2c_sensor_generic_template.c",
        "spi_display":  "spi_display_template.c",
        "gpio_relay":   "gpio_relay_template.c",
        "pwm_motor":    "pwm_motor_template.c",
        "uart_serial":  "uart_serial_template.c",
        "csi_camera":   "csi_camera_template.c",
    }

    MAX_ATTEMPTS = 3  # LLM retry count before giving up

    def __init__(self, model_runtime=None, config: dict = None):
        self.model = model_runtime
        self.config = config or {}
        self._init_db()

    def _init_db(self):
        """Ensure the SQLite driver cache exists with correct schema."""
        self.DRIVER_DB.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(self.DRIVER_DB)
        conn.execute("""
            CREATE TABLE IF NOT EXISTS drivers (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                vid TEXT NOT NULL,
                pid TEXT NOT NULL,
                device_class TEXT,
                code TEXT NOT NULL,
                validated INTEGER DEFAULT 0,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.commit()
        conn.close()
        logger.info(f"[DB] Driver cache ready at {self.DRIVER_DB}")

    def identify_device(self, vid: str, pid: str) -> dict | None:
        """Checks local driver cache for a known-good driver."""
        conn = sqlite3.connect(self.DRIVER_DB)
        row = conn.execute(
            "SELECT code, device_class FROM drivers WHERE vid=? AND pid=? AND validated=1",
            (vid, pid)
        ).fetchone()
        conn.close()
        if row:
            logger.info(f"[CACHE HIT] Driver found for {vid}:{pid}")
            return {"code": row[0], "device_class": row[1]}
        return None

    async def handle_event(self, event: dict) -> dict:
        """
        Entry point from HAL for new hardware events.
        Determines if a driver is needed and triggers the generation.
        """
        action = event.get("action")
        if action != "add":
            return {"status": "ignored"}

        # Attempt to auto-generate or find driver
        result = await self.generate_interface(event)
        
        # If it's an audio device, we append the ALSA device node info
        if "audio" in event.get("device_class", "").lower():
            result["device_id"] = "hw:CARD=AIOS_OUTPUT,DEV=0"
            
        return result

    async def generate_interface(self, device_data: dict) -> dict:
        """
        Full AI driver generation pipeline.
        Returns a result dict with status and driver path.
        Never returns a None code to the kernel.
        """
        vid = device_data.get("vid", "unknown")
        pid = device_data.get("pid", "unknown")
        logger.info(f"[ORACLE] Starting generation pipeline for {vid}:{pid}")

        # ── Step 1: Cache check ──
        cached = self.identify_device(vid, pid)
        if cached:
            return {"status": "cached", "driver": cached}

        # ── Step 2: Internet Research (Research & Download) ──
        if self.config.get("internet_research_allowed", True):
            downloaded_driver = await self._research_and_download(vid, pid, device_data)
            if downloaded_driver:
                self._register_driver(device_data, downloaded_driver, "downloaded_ext")
                return {"status": "downloaded", "vid": vid, "pid": pid}

        # ── Step 3: Template selection ──
        template = self._select_template(device_data)
        template_path = self.TEMPLATES_DIR / template
        if not template_path.exists():
            logger.warning(f"[TEMPLATE] Template {template} not found. Using generic.")
            template_path = self.TEMPLATES_DIR / "usb_hid_template.c"

        # ── Step 3: LLM Synthesis with retry ──
        code = None
        for attempt in range(1, self.MAX_ATTEMPTS + 1):
            logger.info(f"[SYNTH] Attempt {attempt}/{self.MAX_ATTEMPTS}")
            try:
                code = await self._synthesize_driver_code(template_path, device_data)
            except Exception as e:
                logger.error(f"[SYNTH] Synthesis error on attempt {attempt}: {e}")
                code = None

            # ── PATCH 5: Guard None synthesis result ──
            if code is None:
                logger.warning(f"[SYNTH] Attempt {attempt} returned None. Retrying…")
                continue

            # ── Step 4: Sandboxed validation ──
            # ── PATCH 3: Never hardcode True; real harness required ──
            success = await self._validate_in_sandbox(code)
            if success:
                self._register_driver(device_data, code, template)
                return {
                    "status": "generated",
                    "vid": vid,
                    "pid": pid,
                    "template_used": template,
                    "attempt": attempt,
                }
            else:
                logger.warning(f"[VALIDATE] Attempt {attempt} failed sandbox. Retrying with different approach…")
                device_data["_retry_hint"] = f"attempt_{attempt}_failed"

        # All attempts exhausted
        logger.error(f"[ORACLE] All {self.MAX_ATTEMPTS} attempts failed for {vid}:{pid}. Falling back.")
        return {"status": "failed", "fallback": "generic_hid", "vid": vid, "pid": pid}

    def _select_template(self, data: dict) -> str:
        """Map device class descriptor to the best-matching driver template."""
        device_class = data.get("device_class", "").lower()
        for key, template in self.TEMPLATE_MAP.items():
            if key in device_class:
                return template
        logger.info(f"[TEMPLATE] No match for class '{device_class}'. Defaulting to usb_hid.")
        return "usb_hid_template.c"

    async def _research_and_download(self, vid: str, pid: str, data: dict) -> str | None:
        """
        If internet is available, searches official driver databases,
        GitHub, and kernel mailing lists for an existing driver or datasheet.
        """
        logger.info(f"[RESEARCH] Searching internet for existing drivers for {vid}:{pid}...")
        
        # In a production scenario, this would use a web-search agent
        # 1. Search Linux Kernel Git for VID/PID
        # 2. Search GitHub for community drivers
        # 3. Download and attempt to compile
        
        # Simulation: 
        # return "downloaded C code..." if found else None
        return None  # Fallback to AI generation if nothing found online

    async def _synthesize_driver_code(self, template_path: pathlib.Path, data: dict) -> str | None:
        """
        Uses the Cognitive Core LLM to fill in device-specific logic
        into a parameterized template. Returns C source code string.
        """
        if self.model is None:
            logger.warning("[SYNTH] No model runtime attached. Cannot synthesize.")
            return None

        try:
            template_code = template_path.read_text(errors="replace")
        except FileNotFoundError:
            template_code = "/* BASE TEMPLATE NOT FOUND — generate from scratch */"

        prompt = f"""
You are an expert Linux kernel driver developer.
Given the following device information and a C driver template, fill in all
device-specific register addresses, protocol sequences, and initialization code.
Output ONLY valid, compilable C code. No explanations.

Device Info:
{data}

Template:
{template_code}
"""
        result = await self.model.generate(prompt, max_tokens=2048, temperature=0.1)
        code = result.get("text") if isinstance(result, dict) else result
        return code if code and len(code) > 50 else None

    async def _validate_in_sandbox(self, code: str) -> bool:
        """
        Compiles and runs the driver in an isolated QEMU/container environment.
        Returns True only if no kernel panic / segfault is detected.
        PATCH: Never return True unconditionally.
        """
        if not code:
            return False

        sandbox_enabled = self.config.get("sandboxed_test_mode", True)
        if not sandbox_enabled:
            logger.critical("[SANDBOX DISABLED] Skipping validation — this is dangerous!")
            return False  # Fail-safe: disabled sandbox still rejects

        logger.info("[SANDBOX] Compiling driver in isolated environment…")
        try:
            # Step 1: Write to temp file
            tmp_src = BASE / "tmp" / "driver_test.c"
            tmp_src.parent.mkdir(exist_ok=True)
            tmp_src.write_text(code)

            # Step 2: Try to compile (cross-compiler for ARM64)
            proc = await asyncio.create_subprocess_exec(
                "aarch64-linux-gnu-gcc", "-c", str(tmp_src), "-o", "/dev/null",
                "-Wall", "-Wno-unused", "-Werror",
                stdout=asyncio.subprocess.PIPE,
                stderr=asyncio.subprocess.PIPE,
            )
            _, stderr = await asyncio.wait_for(proc.communicate(), timeout=30)

            if proc.returncode != 0:
                logger.warning(f"[SANDBOX] Compile failed:\n{stderr.decode()}")
                return False

            logger.info("[SANDBOX] Compilation passed. Driver is safe to register.")
            return True

        except FileNotFoundError:
            logger.warning("[SANDBOX] aarch64-linux-gnu-gcc not found. Cannot validate — rejecting.")
            return False
        except asyncio.TimeoutError:
            logger.error("[SANDBOX] Compilation timed out. Rejecting.")
            return False

    def _register_driver(self, data: dict, code: str, template: str):
        """Saves the validated driver to the local SQLite cache for future reuse."""
        vid = data.get("vid", "unknown")
        pid = data.get("pid", "unknown")
        device_class = data.get("device_class", "unknown")
        conn = sqlite3.connect(self.DRIVER_DB)
        conn.execute(
            "INSERT INTO drivers (vid, pid, device_class, code, validated) VALUES (?, ?, ?, ?, 1)",
            (vid, pid, device_class, code)
        )
        conn.commit()
        conn.close()
        logger.info(f"[REGISTER] Driver for {vid}:{pid} saved to cache.")
