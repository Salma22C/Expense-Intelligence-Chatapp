from pathlib import Path
from PIL import Image, ImageDraw, ImageFont


BASE_DIR = Path(__file__).resolve().parent

OUTPUT_PATH = (
    BASE_DIR
    / "tests"
    / "fixtures"
    / "receipt_demo.png"
)

OUTPUT_PATH.parent.mkdir(
    parents=True,
    exist_ok=True,
)

image = Image.new(
    "RGB",
    (800, 600),
    "white",
)

draw = ImageDraw.Draw(image)

font = ImageFont.truetype("arial.ttf", 32)

receipt_text = (
    "DEMO FUEL STATION\n\n"
    "Receipt No: 00125\n"
    "Date: 28/12/2026\n\n"
    "Fuel: 250.50 EGP\n\n"
    "TOTAL: 250.50 EGP\n\n"
    "SYNTHETIC TEST RECEIPT"
)

draw.multiline_text(
    (50, 40),
    receipt_text,
    fill="black",
    font=font,
    spacing=12,
)

image.save(OUTPUT_PATH)

print(f"Receipt generated: {OUTPUT_PATH}")