import hashlib
from pathlib import Path

from PIL import Image, ImageStat


def inspect_image(path):
    path = Path(path)
    with Image.open(path) as source:
        image = source.convert("RGBA")
        width, height = image.size
        pixels = width * height
        rgb = image.convert("RGB")
        luminance = rgb.convert("L")
        stats = ImageStat.Stat(luminance)
        histogram = luminance.histogram()
        alpha_histogram = image.getchannel("A").histogram()
        metrics = {
            "width": width,
            "height": height,
            "file_size": path.stat().st_size,
            "sha256": hashlib.sha256(path.read_bytes()).hexdigest(),
            "mean_luminance": round(stats.mean[0] / 255.0, 6),
            "luminance_variance": round(stats.var[0] / (255.0 * 255.0), 6),
            "black_pixel_ratio": round(sum(histogram[:5]) / pixels, 6),
            "white_pixel_ratio": round(sum(histogram[251:]) / pixels, 6),
            "alpha_coverage": round((pixels - alpha_histogram[0]) / pixels, 6),
        }
    reasons = []
    if metrics["alpha_coverage"] == 0:
        reasons.append("fully_transparent_image")
    if metrics["mean_luminance"] < 0.005:
        reasons.append("near_black_image")
    if metrics["mean_luminance"] > 0.995:
        reasons.append("near_white_image")
    if metrics["luminance_variance"] < 0.00001:
        reasons.append("low_variance_image")
    return {"valid": not reasons, "reasons": reasons, "metrics": metrics}
