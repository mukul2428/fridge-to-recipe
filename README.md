# 🥕 Fridge to Recipe

Upload a photo of your fridge or ingredients and get recipes you can cook with what you have.
Built in Python with [Streamlit](https://streamlit.io) (the web page) and Claude (the AI that reads the photo).

## How it works

```
photo ──► prepare_image()  ──► Claude (vision + structured output) ──► FridgeResult ──► web page
          shrink + JPEG         "list ingredients, suggest recipes"     Python object
```

| File | What it does | Python ideas to learn from it |
|---|---|---|
| `recipe_ai.py` | Shrinks the photo, calls Claude, returns a checked result | functions, type hints, classes, `try/except`, `if __name__ == "__main__"` |
| `app.py` | The web page: upload, settings, results | Streamlit, caching, session state, reading secrets |
| `requirements.txt` | Libraries the app needs | packaging |

**Structured output** is the key AI idea here. Instead of asking Claude for free text and hoping to parse it,
`recipe_ai.py` defines Pydantic classes (`Ingredient`, `Recipe`, `FridgeResult`) and passes `output_format=FridgeResult`.
Claude's reply is guaranteed to fit that shape, so the UI can do `recipe.steps` safely.

## Run it on your computer

```bash
cd fridge-to-recipe
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

cp .streamlit/secrets.toml.example .streamlit/secrets.toml
# open .streamlit/secrets.toml and paste your Claude API key

streamlit run app.py
```

Get an API key at [platform.claude.com](https://platform.claude.com) → API Keys. Each photo costs roughly a cent or two.

Test the AI part without the web page:

```bash
python recipe_ai.py my_fridge.jpg
```

## Deploy it and share the link (free)

1. Push this folder to a GitHub repository (the `.gitignore` keeps your key out of it).
2. Go to [share.streamlit.io](https://share.streamlit.io), sign in with GitHub, click **Create app**.
3. Pick your repo, branch `main`, main file `app.py`.
4. Open **Advanced settings → Secrets** and paste:
   ```toml
   ANTHROPIC_API_KEY = "sk-ant-..."
   APP_PASSWORD = "something-you-share-with-friends"
   ```
5. Click **Deploy**. You get a link like `https://your-app.streamlit.app` to send to anyone.

Every visitor's photo is paid for with **your** key. Setting `APP_PASSWORD` means only people you give the password to can use it.
You can also set a monthly spend limit in the Claude Console.

## Ideas to extend it (good Python practice)

- Save favourite recipes to a file with `json` or a database with `sqlite3`.
- Add a "shopping list" button that collects every `missing_ingredients` item.
- Let the user upload several photos (fridge + pantry) and send them all in one request.
- Write tests for `prepare_image()` and `build_request_text()` with `pytest`.
