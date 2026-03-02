"""
Whisper speech-to-text service (offline, free).
Supports multiple languages including Slovak (sk).
"""
import os
import tempfile
import logging
from pathlib import Path
from typing import Optional

try:
    import whisper
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False

logger = logging.getLogger(__name__)


class WhisperSpeechService:
    """
    Whisper speech recognition service.
    
    Features:
    - Free and offline
    - Supports 99 languages including Slovak
    - Better accuracy than Vosk (90-95%)
    - Automatic language detection
    - Multiple model sizes (tiny, base, small, medium, large)
    
    Model sizes:
    - tiny: 39M, fastest but least accurate (~1GB RAM)
    - base: 74M, good balance (~1GB RAM)
    - small: 244M, better accuracy (~2GB RAM)
    - medium: 769M, very good accuracy (~5GB RAM)
    - large: 1550M, best accuracy (~10GB RAM)
    """
    
    def __init__(self, model_size: str = "base", language: str = "sk"):
        """
        Initialize Whisper service.
        
        Args:
            model_size: Model size (tiny, base, small, medium, large)
            language: Language code (sk for Slovak)
        """
        if not WHISPER_AVAILABLE:
            raise ImportError(
                "Whisper is not installed. Install with: pip install openai-whisper"
            )
        
        self.model_size = model_size
        self.language = language
        self.model = None
        
        logger.info(f"Initializing Whisper service with {model_size} model...")
        
    def _load_model(self):
        """Lazy load the Whisper model."""
        if self.model is None:
            logger.info(f"Loading Whisper {self.model_size} model (first time may take a while)...")
            self.model = whisper.load_model(self.model_size)
            logger.info("Whisper model loaded successfully")
    
    def transcribe_audio(self, audio_file_path: str) -> Optional[str]:
        """
        Transcribe audio file to text using Whisper.
        
        Args:
            audio_file_path: Path to audio file (any format: ogg, mp3, wav, etc.)
            
        Returns:
            Transcribed text or None on error
        """
        try:
            self._load_model()
            
            # Check if file exists
            if not os.path.exists(audio_file_path):
                logger.error(f"Audio file not found: {audio_file_path}")
                return None
            
            logger.info(f"Transcribing audio with Whisper ({self.model_size})...")
            
            # Transcribe with language hint
            result = self.model.transcribe(
                audio_file_path,
                language=self.language,
                fp16=False,  # Use FP32 for CPU
                verbose=False
            )
            
            text = result["text"].strip()
            
            # Log detected language if different from expected
            detected_lang = result.get("language", "unknown")
            if detected_lang != self.language:
                logger.warning(
                    f"Detected language '{detected_lang}' differs from expected '{self.language}'"
                )
            
            logger.info(f"Transcription successful: {text[:100]}...")
            return text
            
        except Exception as e:
            logger.error(f"Error transcribing audio with Whisper: {e}", exc_info=True)
            return None
    
    async def transcribe_audio_async(self, audio_file_path: str) -> Optional[str]:
        """
        Async wrapper for transcribe_audio.
        
        Note: Whisper transcription is CPU-intensive and blocking.
        Consider using asyncio.to_thread() or running in a separate process.
        """
        import asyncio
        return await asyncio.to_thread(self.transcribe_audio, audio_file_path)


# For backwards compatibility and easy import
SpeechService = WhisperSpeechService


def get_recommended_model_size() -> str:
    """
    Get recommended Whisper model size based on available RAM.
    
    Returns:
        Recommended model size
    """
    try:
        import psutil
        available_gb = psutil.virtual_memory().available / (1024**3)
        
        if available_gb >= 10:
            return "medium"  # Best accuracy for good hardware
        elif available_gb >= 4:
            return "small"   # Good balance
        elif available_gb >= 2:
            return "base"    # Fast and reliable
        else:
            return "tiny"    # Minimal resource usage
    except ImportError:
        return "base"  # Safe default


def test_whisper():
    """Test Whisper installation and basic functionality."""
    print("Testing Whisper installation...")
    
    if not WHISPER_AVAILABLE:
        print("❌ Whisper not installed")
        print("Install with: pip install openai-whisper")
        return False
    
    print(f"✅ Whisper is installed")
    print(f"📦 Recommended model size: {get_recommended_model_size()}")
    
    # Test model loading
    try:
        print("\nTesting tiny model loading...")
        service = WhisperSpeechService(model_size="tiny", language="sk")
        service._load_model()
        print("✅ Model loaded successfully")
        return True
    except Exception as e:
        print(f"❌ Error loading model: {e}")
        return False


if __name__ == "__main__":
    test_whisper()
