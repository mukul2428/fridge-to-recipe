"""
app.py — the web page, built with Streamlit.

Streamlit's trick: the whole script re-runs from top to bottom every time the
user clicks or types something. Each st.something() call draws a piece of the page.
No HTML, CSS or JavaScript needed.

Run it:   streamlit run app.py
"""

import os

import streamlit as st

from recipe_ai import FridgeResult, RecipeError, get_recipes

st.set_page_config(page_title="Fridge to Recipe", page_icon="🥕", layout="centered")


# ---------------------------------------------------------------------------
# Settings / secrets
# ---------------------------------------------------------------------------
# Locally the key can come from an environment variable or .streamlit/secrets.toml.
# On Streamlit Community Cloud you paste it into the app's "Secrets" box.
def read_secret(name: str) -> str | None:
    try:
        if name in st.secrets:
            return st.secrets[name]
    except FileNotFoundError:  # no secrets.toml at all
        pass
    return os.environ.get(name)


API_KEY = read_secret("ANTHROPIC_API_KEY")
APP_PASSWORD = read_secret("APP_PASSWORD")  # optional: stops strangers spending your credits


# ---------------------------------------------------------------------------
# Optional password gate
# ---------------------------------------------------------------------------
# st.session_state is a dict that survives the re-runs, for the same visitor.
if APP_PASSWORD and not st.session_state.get("unlocked"):
    st.title("🥕 Fridge to Recipe")
    entered = st.text_input("Enter the app password", type="password")
    if entered:
        if entered == APP_PASSWORD:
            st.session_state.unlocked = True
            st.rerun()
        else:
            st.error("Wrong password.")
    st.stop()  # nothing below this line runs until unlocked


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------
st.title("🥕 Fridge to Recipe")
st.caption("Snap your fridge, get dinner ideas. Powered by Claude.")

if not API_KEY:
    st.error("No ANTHROPIC_API_KEY found. Add it to .streamlit/secrets.toml (see README).")
    st.stop()

with st.sidebar:
    st.header("Preferences")
    diet = st.selectbox(
        "Diet",
        ["no restrictions", "vegetarian", "vegan", "eggetarian", "gluten-free", "high-protein", "low-carb"],
    )
    max_minutes = st.slider("Max cooking time (minutes)", 10, 120, 45, step=5)
    num_recipes = st.slider("Number of recipes", 1, 5, 3)
    staples = st.text_input("Pantry staples you have", "salt, pepper, oil, butter, onion, garlic")
    extra = st.text_area("Anything else?", placeholder="e.g. Indian food, kid-friendly, no oven")

source = st.radio("Photo source", ["Upload a photo", "Use camera"], horizontal=True)
if source == "Upload a photo":
    photo = st.file_uploader("Photo of your fridge or ingredients", type=["jpg", "jpeg", "png", "webp"])
else:
    photo = st.camera_input("Take a photo")

if photo is not None:
    st.image(photo, width="stretch")


# st.cache_data remembers results: same photo + same settings = no second API call.
@st.cache_data(show_spinner=False, max_entries=50)
def cached_recipes(image_bytes: bytes, diet: str, max_minutes: int, num_recipes: int, staples: str, extra: str):
    return get_recipes(
        image_bytes,
        diet=diet,
        max_minutes=max_minutes,
        num_recipes=num_recipes,
        staples=staples,
        extra=extra,
        api_key=API_KEY,
    )


def show_result(result: FridgeResult) -> None:
    if result.note:
        st.info(result.note)

    if result.ingredients:
        st.subheader("🧺 What I can see")
        icons = {"high": "🟢", "medium": "🟡", "low": "🟠"}
        cols = st.columns(2)
        for i, ing in enumerate(result.ingredients):
            cols[i % 2].write(f"{icons[ing.confidence]} **{ing.name}** — {ing.quantity_guess}")
        st.caption("🟢 sure · 🟡 fairly sure · 🟠 guess")

    if result.recipes:
        st.subheader("🍳 You could cook")
        for recipe in result.recipes:
            with st.expander(f"**{recipe.title}** · {recipe.total_minutes} min · {recipe.difficulty}"):
                st.write(recipe.description)
                st.caption(f"{recipe.cuisine} · serves {recipe.servings}")
                st.markdown("**Uses:** " + ", ".join(recipe.uses_from_photo))
                if recipe.missing_ingredients:
                    st.markdown("**You'll also need:** " + ", ".join(recipe.missing_ingredients))
                else:
                    st.markdown("**Nothing extra to buy ✅**")
                st.markdown("**Steps**")
                st.markdown("\n".join(f"{n}. {step}" for n, step in enumerate(recipe.steps, start=1)))
                st.success(f"💡 {recipe.tip}")


if st.button("Find recipes", type="primary", disabled=photo is None, width="stretch"):
    with st.spinner("Looking in your fridge…"):
        try:
            result = cached_recipes(photo.getvalue(), diet, max_minutes, num_recipes, staples, extra)
        except RecipeError as e:
            st.error(str(e))
        else:
            show_result(result)
