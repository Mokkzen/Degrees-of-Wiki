# Degrees of Wiki

A local-running Discord slash-command bot that searches two public game-guide sources.
It does **not** use AI or an AI API.

## Commands

- `/wiki query` — search Degrees of Lewdity Wiki
- `/blog query` — search Vrelnir's Blog
- `/search query` — search both sources
- `/page title` — open a Wiki page by title
- `/help` — show command help

Search results remain in English and include source links.

## 1. Requirements

- Python 3.10 or newer
- A Discord account
- A Discord server where you can add an application/bot

## 2. Create the Discord application

1. Open the [Discord Developer Portal](https://discord.com/developers/applications).
2. Choose **New Application** and name it `Degrees of Wiki`.
3. In **Bot**, create/reset the bot token and copy it.
4. Keep the token private. Never paste it into a public channel or commit it to Git.
5. In **Installation** (or OAuth2 URL Generator), enable the `bot` and `applications.commands` scopes.
6. Give it the `Send Messages` and `Embed Links` permissions, then use the generated install link to add it to your server.
7. The bot avatar can be uploaded in the application settings at any time; it is optional for development.

## 3. Install and configure

Unzip this folder, open a terminal in the folder, then run:

### Windows

```powershell
py -m venv .venv
.venv\Scripts\activate
py -m pip install -r requirements.txt
copy .env.example .env
```

Open `.env` in Notepad and replace `PASTE_YOUR_BOT_TOKEN_HERE` with your bot token.

### macOS / Linux

```bash
python3 -m venv .venv
source .venv/bin/activate
python -m pip install -r requirements.txt
cp .env.example .env
```

Then edit `.env` and add the token.

## 4. Start the bot

```bash
python bot.py
```

Keep that terminal window open while you want the bot online. Closing the terminal or shutting down the computer takes the bot offline.

## 5. Faster command updates while testing (recommended)

In Discord, enable Developer Mode, right-click your test server and copy its Server ID.
Put that number in `GUILD_ID` in `.env`, then restart the bot. Slash commands should sync to that server quickly.

When you are ready to use it more widely, leave `GUILD_ID` blank and restart to sync globally.

## Notes and limitations in this first version

- The Wiki is searched through the public MediaWiki Action API.
- The Blog is searched through its public Blogger RSS feed (up to the 100 most recent feed entries), then likely matches are checked against their public article pages. This means very old posts may not appear in this first version.
- Search ranking is simple keyword matching, not AI.
- The bot makes a small number of requests per search and uses a descriptive User-Agent.
- If either website changes its API, feed format, or page layout, its connector may need maintenance.
- The bot only reads public pages; it does not log in, edit pages, or bypass access controls.

## Privacy and security

The bot token is equivalent to a password. Store it only in `.env`, do not share it, and reset it in the Developer Portal immediately if it is exposed.
