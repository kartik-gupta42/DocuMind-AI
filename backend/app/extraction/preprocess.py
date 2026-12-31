import cv2
import numpy as np
from PIL import Image, ImageOps


def read_image(path):
    with Image.open(path) as source:
        image = ImageOps.exif_transpose(source).convert("RGBA")
        canvas = Image.new("RGB", image.size, "white")
        canvas.paste(image, mask=image.getchannel("A"))
        return np.asarray(canvas.convert("L"))


def enhance(gray):
    if max(gray.shape) > 2400:
        scale = 2400 / max(gray.shape)
        gray = cv2.resize(gray, None, fx=scale, fy=scale, interpolation=cv2.INTER_AREA)
    clean = cv2.bilateralFilter(gray, 5, 30, 30)
    enhanced = cv2.createCLAHE(clipLimit=1.8, tileGridSize=(8, 8)).apply(clean)
    return cv2.cvtColor(enhanced, cv2.COLOR_GRAY2BGR)
