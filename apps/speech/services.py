"""
Speech-to-Text Service
Supports multiple STT providers with Slovak language
"""
import logging
import os
from typing import Dict, Optional
from pathlib import Path
from django.conf import settings

logger = logging.getLogger(__name__)


class SpeechToTextService:
    """Service for converting speech to text with multiple provider support"""
    
    def __init__(self, provider: str = 'openai'):
        """
        Initialize STT service
        
        Args:
            provider: 'openai' (Whisper), 'google', or 'azure'
        """
        self.provider = provider
        
    async def transcribe_audio(self, file_path: str, language: str = 'sk-SK') -> Dict:
        """
        Transcribe audio file to text
        
        Args:
            file_path: Path to audio file
            language: Language code (default: sk-SK for Slovak)
            
        Returns:
            Dict with 'success', 'text', 'confidence', and optionally 'error'
        """
        try:
            if self.provider == 'openai':
                return await self._transcribe_openai(file_path, language)
            elif self.provider == 'google':
                return await self._transcribe_google(file_path, language)
            elif self.provider == 'azure':
                return await self._transcribe_azure(file_path, language)
            else:
                return {
                    'success': False,
                    'error': f'Unknown provider: {self.provider}'
                }
        except Exception as e:
            logger.error(f"Error transcribing audio: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _transcribe_openai(self, file_path: str, language: str) -> Dict:
        """Transcribe using OpenAI Whisper API"""
        try:
            import openai
            
            client = openai.OpenAI(api_key=settings.OPENAI_API_KEY)
            
            # Convert language code (sk-SK -> sk)
            lang_code = language.split('-')[0]
            
            with open(file_path, 'rb') as audio_file:
                transcript = client.audio.transcriptions.create(
                    model="whisper-1",
                    file=audio_file,
                    language=lang_code,
                    response_format="verbose_json"
                )
            
            # Whisper doesn't provide confidence per transcription, so we estimate
            # based on language match and response quality
            confidence = 0.9 if transcript.text else 0.0
            
            return {
                'success': True,
                'text': transcript.text,
                'confidence': confidence,
                'language': transcript.language if hasattr(transcript, 'language') else lang_code
            }
            
        except Exception as e:
            logger.error(f"OpenAI Whisper error: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _transcribe_google(self, file_path: str, language: str) -> Dict:
        """Transcribe using Google Cloud Speech-to-Text"""
        try:
            from google.cloud import speech
            import io
            
            client = speech.SpeechClient()
            
            with io.open(file_path, 'rb') as audio_file:
                content = audio_file.read()
            
            audio = speech.RecognitionAudio(content=content)
            config = speech.RecognitionConfig(
                encoding=speech.RecognitionConfig.AudioEncoding.OGG_OPUS,
                sample_rate_hertz=48000,
                language_code=language,
                enable_automatic_punctuation=True,
            )
            
            response = client.recognize(config=config, audio=audio)
            
            if not response.results:
                return {
                    'success': False,
                    'error': 'No transcription results'
                }
            
            # Get best result
            result = response.results[0]
            alternative = result.alternatives[0]
            
            return {
                'success': True,
                'text': alternative.transcript,
                'confidence': alternative.confidence,
                'language': language
            }
            
        except Exception as e:
            logger.error(f"Google Speech API error: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    async def _transcribe_azure(self, file_path: str, language: str) -> Dict:
        """Transcribe using Azure Speech Service"""
        try:
            import azure.cognitiveservices.speech as speechsdk
            
            speech_config = speechsdk.SpeechConfig(
                subscription=os.environ.get('AZURE_SPEECH_KEY'),
                region=os.environ.get('AZURE_SPEECH_REGION')
            )
            speech_config.speech_recognition_language = language
            
            audio_config = speechsdk.audio.AudioConfig(filename=file_path)
            speech_recognizer = speechsdk.SpeechRecognizer(
                speech_config=speech_config,
                audio_config=audio_config
            )
            
            result = speech_recognizer.recognize_once()
            
            if result.reason == speechsdk.ResultReason.RecognizedSpeech:
                # Azure doesn't provide direct confidence, estimate based on result quality
                confidence = 0.85
                return {
                    'success': True,
                    'text': result.text,
                    'confidence': confidence,
                    'language': language
                }
            else:
                return {
                    'success': False,
                    'error': f'Recognition failed: {result.reason}'
                }
                
        except Exception as e:
            logger.error(f"Azure Speech API error: {e}")
            return {
                'success': False,
                'error': str(e)
            }
    
    def convert_audio_format(self, input_path: str, output_path: str, target_format: str = 'wav'):
        """
        Convert audio to different format using pydub
        Useful for compatibility with different STT services
        """
        try:
            from pydub import AudioSegment
            
            audio = AudioSegment.from_file(input_path)
            audio.export(output_path, format=target_format)
            
            return True
        except Exception as e:
            logger.error(f"Audio conversion error: {e}")
            return False
