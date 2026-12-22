"""
recipe_ai.py — the "brain" of the app.

This file knows nothing about web pages. It does three things:
  1. Describes the shape of the answer we want (Pydantic models).
  2. Shrinks the photo so it is cheap and fast to send.
  3. Sends the photo + instructions to Claude and gets back a checked Python object.

Keeping the AI logic separate from the UI (app.py) means you can test it from a
plain Python shell, or reuse it later in a different app (a Telegram bot, an API...).
"""

from __future__ import annotations

import base64
import io
from typing import Literal

import anthropic
from PIL import Image, ImageOps
from pydantic import BaseModel, Field

MODEL = "claude-opus-5-5"

# ---------------------------------------------------------------------------
# 1. The shape of the answer
# ---------------------------------------------------------------------------
# A Pydantic model is a Python class that describes data. Claude is told to
# answer in exactly this shape (structured output), and Pydantic checks it.
# The result is a real Python object: result.recipes[0].title, not raw text.


class Ingredient(BaseModel):
    name: str = Field(description="Common name, e.g. 'eggs', 'red bell pepper'")
    quantity_guess: str = Field(description="Rough amount seen, e.g. 'about 6', 'half a bottle'")
    confidence: Literal["high", "medium", "low"]


class Recipe(BaseModel):
    title: str
    description: str = Field(description="One appetising sentence")
    cuisine: str
    total_minutes: int
    difficulty: Literal["easy", "medium", "hard"]
    servings: int
    uses_from_photo: list[str] = Field(description="Ingredients from the photo this recipe uses")
    missing_ingredients: list[str] = Field(
        description="Things to buy that are not in the photo or the pantry staples. Empty if none."
    )
    steps: list[str]
    tip: str = Field(description="One practical cooking tip")


class FridgeResult(BaseModel):
    ingredients: list[Ingredient]
    recipes: list[Recipe]
    note: str = Field(description="Short note to the cook, e.g. if the photo was unclear. Empty if nothing to say.")


# ---------------------------------------------------------------------------
# 2. Preparing the photo
# ---------------------------------------------------------------------------
# Phone photos are often 4000px+ and several MB. Claude doesn't need that much
# detail to spot a carrot, and big images cost more tokens. We shrink to at most
# 1568px on the long side and re-save as JPEG.

MAX_SIDE = 1568


def prepare_image(raw_bytes: bytes) -> tuple[str, str]:
    """Return (base64_data, media_type) ready to send to Claude."""
    img = Image.open(io.BytesIO(raw_bytes))
    img = ImageOps.exif_transpose(img)  # respect phone rotation
    img = img.convert("RGB")  # PNGs with transparency -> plain RGB for JPEG
    img.thumbnail((MAX_SIDE, MAX_SIDE))  # keeps aspect ratio, only shrinks

    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=85)
    data = base64.standard_b64encode(buffer.getvalue()).decode("utf-8")
    return data, "image/jpeg"


# ---------------------------------------------------------------------------
# 3. Asking Claude
# ---------------------------------------------------------------------------

SYSTEM_PROMPT = """You are a friendly home-cooking assistant.
You look at a photo of someone's fridge, pantry or countertop, list the food you can see,
and suggest recipes they can realistically cook with it.

Rules:
- Only list ingredients you can actually see. If a label is unreadable, make your best guess and mark confidence low.
- Prefer recipes that use what is in the photo and need little or nothing extra.
- Assume the cook has the pantry staples they list; don't count those as missing.
- Steps should be clear enough for a beginner, one action per step.
- If the photo shows no food, return no ingredients and no recipes, and explain in the note."""


def build_request_text(diet: str, max_minutes: int, num_recipes: int, staples: str, extra: str) -> str:
    lines = [
        f"Suggest {num_recipes} recipes.",
        f"Diet: {diet}.",
        f"Each recipe should take at most {max_minutes} minutes in total.",
        f"Pantry staples I already have: {staples or 'none'}.",
    ]
    if extra.strip():
        lines.append(f"Other wishes: {extra.strip()}")
    return "\n".join(lines)


class RecipeError(Exception):
    """A friendly error message we can show directly in the UI."""


def get_recipes(
    image_bytes: bytes,
    *,
    diet: str = "no restrictions",
    max_minutes: int = 45,
    num_recipes: int = 3,
    staples: str = "salt, pepper, oil, butter",
    extra: str = "",
    api_key: str | None = None,
) -> FridgeResult:
    # With api_key=None the SDK reads ANTHROPIC_API_KEY from the environment.
    client = anthropic.Anthropic(api_key=api_key) if api_key else anthropic.Anthropic()
    image_data, media_type = prepare_image(image_bytes)

    try:
        response = client.beta.messages.parse(
            model=MODEL,
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            messages=[
                {
                    "role": "user",
                    "content": [
                        # The image goes first, then the text that refers to it.
                        {"type": "image", "source": {"type": "base64", "media_type": media_type, "data": image_data}},
                        {"type": "text", "text": build_request_text(diet, max_minutes, num_recipes, staples, extra)},
                    ],
                }
            ],
            output_format=FridgeResult,  # <- structured output: the answer must match FridgeResult
            output_config={"effort": "medium"},  # how hard Claude thinks; medium is plenty for recipes
            # If a safety check declines the request, let the API retry it on a suitable model.
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
        )
    except anthropic.AuthenticationError:
        raise RecipeError("The API key is missing or invalid. Check ANTHROPIC_API_KEY.")
    except anthropic.RateLimitError:
        raise RecipeError("Too many requests right now. Wait a minute and try again.")
    except anthropic.BadRequestError as e:
        raise RecipeError(f"Claude couldn't process that request: {e.message}")
    except anthropic.APIStatusError as e:
        raise RecipeError(f"Claude API error ({e.status_code}). Try again shortly.")
    except anthropic.APIConnectionError:
        raise RecipeError("Couldn't reach the Claude API. Check your internet connection.")

    # Always check why Claude stopped before trusting the content.
    if response.stop_reason == "refusal":
        raise RecipeError("Claude declined to answer for this photo. Try a different picture.")
    if response.stop_reason == "max_tokens":
        raise RecipeError("The answer was cut off. Try asking for fewer recipes.")
    if response.parsed_output is None:
        raise RecipeError("Claude's answer didn't match the expected format. Please try again.")

    return response.parsed_output


# Run this file directly to test without the web UI:
#   python recipe_ai.py path/to/fridge.jpg
if __name__ == "__main__":
    import sys

    if len(sys.argv) != 2:
        sys.exit("usage: python recipe_ai.py <photo>")
    with open(sys.argv[1], "rb") as f:
        result = get_recipes(f.read())
    print(result.model_dump_json(indent=2))
