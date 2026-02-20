import logging
import asyncio
from aios.system.bus.ipc_client import IPCClient

logger = logging.getLogger("aios.perception.bridge")

class PerceptionBridge:
    """
    Manages the active state of ASR, TTS, and Vision.
    Dynamically switches audio/video sinks when new hardware is registered.
    """
    def __init__(self):
        self.active_audio_out = "default" # Alsa/Pulse default
        self.active_audio_in = "default"

    async def update_output(self, params: dict):
        """
        Called by HAL/DriverOracle when a new sound system is ready.
        'I notice you connected a new speaker. I'm moving my voice there now.'
        """
        new_device = params.get("device_id")
        dev_type = params.get("type")

        if dev_type == "audio":
            logger.info(f"[PERCEPTION] Switching speech synthesis output to: {new_device}")
            self.active_audio_out = new_device
            
            # Proactive Interaction: The OS explains what it did
            async with IPCClient() as client:
                await client.call("tts.speak", {
                    "text": "I have detected your new sound system and configured the drivers. I will use this for my voice from now on."
                })
        
        return {"status": "success", "active_device": self.active_audio_out}

    async def start_listening(self, params: dict):
        # Implementation for ASR start
        pass

if __name__ == "__main__":
    # In practice, this would be part of the Layer 1 service
    pass
