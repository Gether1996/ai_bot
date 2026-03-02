"""
Image Processing Utilities
Automatické prispôsobenie fotiek pre Instagram
"""
from PIL import Image
import io
import logging
from pathlib import Path

logger = logging.getLogger(__name__)


class InstagramImageProcessor:
    """
    Automatické prispôsobenie fotiek na Instagram aspect ratio
    
    Instagram PRÍSNE povoľuje:
    - Portrait: 4:5 (0.80) - napr. 1080x1350
    - Square: 1:1 (1.00) - napr. 1080x1080  
    - Landscape: 1.91:1 (1.91) - napr. 1080x565
    
    AKÝKOĽVEK ratio mimo 0.80 - 1.91 bude ODMIETNUTÝ!
    """
    
    # Instagram KRITICKÉ limity s bezpečnostným bufferom
    MIN_ASPECT_RATIO = 0.80    # 4:5 portrait (PRESNE Instagram minimum)
    MAX_ASPECT_RATIO = 1.91    # 1.91:1 landscape (PRESNE Instagram maximum)
    SAFE_MIN_RATIO = 0.81      # O trochu viac pre istotu
    SAFE_MAX_RATIO = 1.90      # O trochu menej pre istotu
    OPTIMAL_WIDTH = 1080       # Instagram optimálna šírka
    MAX_WIDTH = 1080           # Instagram maximum (väčšie sa zbytočne uploadujú)
    
    @classmethod
    def process_for_instagram(cls, image_path: str, output_path: str = None) -> str:
        """
        Prispôsobí fotku na Instagram aspect ratio - GARANTOVANE!
        
        Args:
            image_path: Cesta k originálnej fotke
            output_path: Kam uložiť upravenú fotku (None = prepíše originál)
            
        Returns:
            Cesta k upravenej fotke
            
        Raises:
            ValueError: Ak sa nepodarí dosiahnuť validný ratio
        """
        logger.info(f"🎨 Processing image for Instagram: {image_path}")
        
        try:
            # Load image
            img = Image.open(image_path)
            original_size = img.size
            
            # Convert to RGB if needed (Instagram REQUIRES RGB!)
            if img.mode != 'RGB':
                logger.info(f"🔄 Converting image from {img.mode} to RGB")
                rgb_img = Image.new('RGB', img.size, (255, 255, 255))
                if img.mode == 'RGBA':
                    rgb_img.paste(img, mask=img.split()[3])  # Alpha channel
                else:
                    rgb_img.paste(img)
                img = rgb_img
            
            # Calculate current aspect ratio
            width, height = img.size
            current_ratio = width / height
            
            logger.info(f"📐 Original: {width}x{height}, ratio: {current_ratio:.3f}")
            logger.info(f"📋 Instagram limits: {cls.MIN_ASPECT_RATIO:.2f} - {cls.MAX_ASPECT_RATIO:.2f}")
            
            # VŽDY upravíme na bezpečný ratio
            if current_ratio < cls.SAFE_MIN_RATIO:
                # TOO TALL - force to 4:5 portrait
                logger.info(f"⚠️  TOO TALL ({current_ratio:.3f}) - forcing to 4:5 portrait")
                processed_img = cls._force_crop_to_portrait(img)
                
            elif current_ratio > cls.SAFE_MAX_RATIO:
                # TOO WIDE - force to 1.91:1 landscape
                logger.info(f"⚠️  TOO WIDE ({current_ratio:.3f}) - forcing to 1.91:1 landscape")
                processed_img = cls._force_crop_to_landscape(img)
                
            elif cls.SAFE_MIN_RATIO <= current_ratio <= cls.SAFE_MAX_RATIO:
                # SAFE ZONE - just resize
                logger.info(f"✅ Ratio OK ({current_ratio:.3f}) - just resizing")
                processed_img = cls._resize_to_optimal(img)
                
            else:
                # Edge case - force to square as fallback
                logger.warning(f"⚠️  Edge case ratio {current_ratio:.3f} - forcing to square")
                processed_img = cls._force_crop_to_square(img)
            
            # CRITICAL: Validate final aspect ratio
            final_width, final_height = processed_img.size
            final_ratio = final_width / final_height
            
            if not (cls.MIN_ASPECT_RATIO <= final_ratio <= cls.MAX_ASPECT_RATIO):
                raise ValueError(
                    f"FAILED: Final ratio {final_ratio:.3f} outside Instagram limits "
                    f"({cls.MIN_ASPECT_RATIO}-{cls.MAX_ASPECT_RATIO})"
                )
            
            # Save with high quality
            output_path = output_path or image_path
            processed_img.save(output_path, 'JPEG', quality=95, optimize=True)
            
            logger.info(f"✅ SUCCESS: {original_size} → {processed_img.size}")
            logger.info(f"✅ Final ratio: {final_ratio:.3f} (VALID for Instagram)")
            
            return output_path
            
        except Exception as e:
            logger.error(f"❌ Error processing image: {e}")
            raise
    
    @classmethod
    def _force_crop_to_portrait(cls, img: Image) -> Image:
        """
        PRÍSNE vycroppuje na 4:5 portrait (0.8) - BEZPEČNE pod Instagram limitom
        """
        width, height = img.size
        target_ratio = cls.SAFE_MIN_RATIO  # 0.81 - bezpečná hodnota
        
        # Calculate new dimensions maintaining target ratio
        if width / height > target_ratio:
            # Too wide - crop width
            target_height = height
            target_width = int(target_height * target_ratio)
        else:
            # Too tall - crop height
            target_width = width
            target_height = int(target_width / target_ratio)
        
        # Center crop
        left = (width - target_width) // 2
        top = (height - target_height) // 2
        right = left + target_width
        bottom = top + target_height
        
        cropped = img.crop((left, top, right, bottom))
        
        # Resize to optimal width
        return cls._resize_to_optimal(cropped)
    
    @classmethod
    def _force_crop_to_landscape(cls, img: Image) -> Image:
        """
        PRÍSNE vycroppuje na 1.90:1 landscape - BEZPEČNE pod Instagram limitom
        """
        width, height = img.size
        target_ratio = cls.SAFE_MAX_RATIO  # 1.90 - bezpečná hodnota
        
        # Calculate new dimensions maintaining target ratio
        if width / height > target_ratio:
            # Too wide - crop width
            target_height = height
            target_width = int(target_height * target_ratio)
        else:
            # Too tall - crop height
            target_width = width
            target_height = int(target_width / target_ratio)
        
        # Center crop
        left = (width - target_width) // 2
        top = (height - target_height) // 2
        right = left + target_width
        bottom = top + target_height
        
        cropped = img.crop((left, top, right, bottom))
        
        # Resize to optimal width
        return cls._resize_to_optimal(cropped)
    
    @classmethod
    def _force_crop_to_square(cls, img: Image) -> Image:
        """
        PRÍSNE vycroppuje na square 1:1 - VŽDY bezpečné pre Instagram
        """
        width, height = img.size
        
        # Use smaller dimension as target
        target_size = min(width, height)
        
        # Center crop to square
        left = (width - target_size) // 2
        top = (height - target_size) // 2
        right = left + target_size
        bottom = top + target_size
        
        cropped = img.crop((left, top, right, bottom))
        
        # Resize to optimal width
        return cls._resize_to_optimal(cropped)
    
    @classmethod
    def _resize_to_optimal(cls, img: Image) -> Image:
        """Resize na Instagram optimálnu šírku (1080px) zachovávajúc aspect ratio"""
        width, height = img.size
        
        # Enforce MAX_WIDTH for Instagram
        if width > cls.MAX_WIDTH:
            ratio = cls.MAX_WIDTH / width
            new_width = cls.MAX_WIDTH
            new_height = int(height * ratio)
            
            logger.info(f"📏 Resizing to {new_width}x{new_height}")
            return img.resize((new_width, new_height), Image.Resampling.LANCZOS)
        
        return img
    
    @classmethod
    def get_image_info(cls, image_path: str) -> dict:
        """Vráti info o fotke"""
        try:
            img = Image.open(image_path)
            width, height = img.size
            ratio = width / height
            
            return {
                'width': width,
                'height': height,
                'aspect_ratio': ratio,
                'mode': img.mode,
                'format': img.format,
                'needs_adjustment': not (cls.MIN_ASPECT_RATIO <= ratio <= cls.MAX_ASPECT_RATIO)
            }
        except Exception as e:
            logger.error(f"Error getting image info: {e}")
            return None


# Quick test function
if __name__ == '__main__':
    import sys
    if len(sys.argv) > 1:
        processor = InstagramImageProcessor()
        info = processor.get_image_info(sys.argv[1])
        print(f"Image info: {info}")
        
        if info and info['needs_adjustment']:
            print("Processing for Instagram...")
            processor.process_for_instagram(sys.argv[1])
            print("Done!")
