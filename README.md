# GameTalk Social Queue

Send a photo and a one-line description to your Telegram bot. It makes a branded card, writes a caption, and posts to Facebook and Instagram at 05:30 and 20:30 Sri Lanka time. Completely separate from your blog, Pinterest and RSS systems.

```
Telegram photo + description
   -> Make (thin trigger)  -> GitHub Actions: Gemini writes headline/tag/caption, Pillow draws the card
   -> card + caption saved in this repo (queue.json), preview sent back to you on Telegram
   -> Make "Publisher" (05:30 and 20:30): reads next.json, posts to Facebook + Instagram, marks it posted
```

## One-time setup

1. **Create a new public GitHub repo** (the card images must be public so Instagram can fetch them). Upload everything in this folder to it, keeping the `.github` folder.
2. **Logo:** a simple white "S" badge is already in `assets/sheyplaysgg-logo.png`. To use a different logo, replace that file with a square PNG of the same name.
3. **Telegram bot:** open @BotFather, send `/newbot`, copy the token.
4. **Gemini key:** create a new key in a new Google AI Studio project, so this system has its own quota.
5. **Repo secrets** (Settings > Secrets and variables > Actions > Secrets):
   - `TELEGRAM_BOT_TOKEN` : the bot token
   - `GEMINI_API_KEY` : the new Gemini key
   - Optional variable `GEMINI_MODEL` : defaults to `gemini-flash-latest`
6. **GitHub token for Make:** create a fine-grained personal access token limited to this one repo with **Contents: write** (this is the permission GitHub requires for starting the worker from outside; Make uses it for that and nothing else). Enter it in Make yourself.

## Using it

Send the bot a photo with a caption like:

`Forager Kingdoms revealed as a 3D city builder, via Rock Paper Shotgun`

You get the finished card and caption back in a few minutes. Reply `/skip 12345` (the number shown) to cancel before it posts.

Send photos as **photo**, not as file, for the smallest upload. Landscape artwork is centre-cropped to the card.

## Files
- `make_card.py` : draws the card (Montserrat Bold, tag pills, gradient source line, logo badge)
- `process.py` : the worker (Gemini, card, queue, Telegram preview)
- `prompts/caption_prompt.md` : the caption rules. Edit this to change the tone.
- `queue.json` / `next.json` / `cards/` : created automatically
- `.github/workflows/queue.yml` : the GitHub Actions workflow
