"""
Vosk Speech Recognition Service - ZADARMO!
Offline slovenská rozpoznávač reči
"""
import json
import logging
import os
from pathlib import Path
from vosk import Model, KaldiRecognizer
import wave

logger = logging.getLogger(__name__)


class VoskSpeechService:
    """Vosk offline speech recognition - úplne zadarmo"""
    
    def __init__(self, model_path=None):
        """
        Initialize Vosk model
        
        Args:
            model_path: Cesta k Vosk modelu. Ak None, použije default lokáciu
        """
        if model_path is None:
            # Default model location
            model_path = os.path.join(os.path.dirname(__file__), '..', '..', 'models', 'vosk-model-sk')
        
        self.model_path = model_path
        
        if not os.path.exists(model_path):
            logger.error(f"Vosk model not found at {model_path}")
            logger.error("Download Slovak model from: https://alphacephei.com/vosk/models")
            logger.error("Extract to: models/vosk-model-sk/")
            raise FileNotFoundError(f"Vosk model not found. Please download Slovak model.")
        
        logger.info(f"Loading Vosk model from: {model_path}")
        self.model = Model(model_path)
        logger.info("Vosk model loaded successfully!")
    
    def transcribe_audio(self, audio_path, language='sk-SK'):
        """
        Transcribe audio file to text
        
        Args:
            audio_path: Path to audio file (.wav required)
            language: Language code (ignored for Vosk, uses model language)
        
        Returns:
            Dict with 'success', 'text', 'confidence'
        """
        try:
            # Convert to WAV if needed (Vosk requires WAV)
            wav_path = self._ensure_wav_format(audio_path)
            
            # Open WAV file
            wf = wave.open(wav_path, "rb")
            
            # Check format
            if wf.getnchannels() != 1:
                logger.warning("Audio is not mono, Vosk works best with mono")
            
            if wf.getframerate() not in [8000, 16000, 32000, 48000]:
                logger.warning(f"Sample rate {wf.getframerate()} might not be optimal")
            
            # Create recognizer
            rec = KaldiRecognizer(self.model, wf.getframerate())
            rec.SetWords(True)  # Enable word-level timestamps
            
            # Process audio
            full_text = []
            while True:
                data = wf.readframes(4000)
                if len(data) == 0:
                    break
                if rec.AcceptWaveform(data):
                    result = json.loads(rec.Result())
                    if 'text' in result and result['text']:
                        full_text.append(result['text'])
            
            # Get final result
            final_result = json.loads(rec.FinalResult())
            if 'text' in final_result and final_result['text']:
                full_text.append(final_result['text'])
            
            # Combine all text
            text = ' '.join(full_text).strip()
            
            if not text:
                return {
                    'success': False,
                    'error': 'No speech detected in audio'
                }
            
            # Vosk doesn't provide confidence score, estimate based on result
            confidence = 0.80 if text else 0.0
            
            logger.info(f"Vosk transcription: {text[:50]}...")
            
            return {
                'success': True,
                'text': text,
                'confidence': confidence,
                'language': 'sk'
            }
            
        except Exception as e:
            logger.error(f"Vosk transcription error: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def _ensure_wav_format(self, audio_path):
        """
        Ensure audio is in WAV format
        Vosk requires WAV format
        """
        if audio_path.endswith('.wav'):
            return audio_path
        
        # Convert to WAV using pydub
        try:
            from pydub import AudioSegment
            
            logger.info(f"Converting {audio_path} to WAV format...")
            
            # Load audio (supports OGG, MP3, etc.)
            audio = AudioSegment.from_file(audio_path)
            
            # Convert to mono if needed
            if audio.channels > 1:
                audio = audio.set_channels(1)
            
            # Set sample rate to 16000 Hz (optimal for Vosk)
            audio = audio.set_frame_rate(16000)
            
            # Export as WAV
            wav_path = audio_path.rsplit('.', 1)[0] + '_converted.wav'
            audio.export(wav_path, format='wav')
            
            logger.info(f"Converted to WAV: {wav_path}")
            return wav_path
            
        except Exception as e:
            logger.error(f"Audio conversion error: {e}")
            raise
    
    async def transcribe_audio_async(self, audio_path, language='sk-SK'):
        """
        Async wrapper for transcribe_audio
        Compatible with existing code
        """
        return self.transcribe_audio(audio_path, language)


# Backward compatibility - can be used like other services
class SpeechToTextService:
    """Wrapper for backward compatibility"""
    
    def __init__(self, provider='vosk'):
        self.provider = provider
        
        if provider == 'vosk':
            self.service = VoskSpeechService()
        else:
            raise ValueError(f"Provider {provider} not supported in this version")
    
    async def transcribe_audio(self, file_path, language='sk-SK'):
        """Transcribe audio using Vosk"""
        return await self.service.transcribe_audio_async(file_path, language)
