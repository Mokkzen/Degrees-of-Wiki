import os
import re
import html
import logging
from typing import Iterable
from urllib.parse import quote

import aiohttp
import discord
from discord import app_commands
from discord.ext import commands
from bs4 import BeautifulSoup
import feedparser
from dotenv import load_dotenv

load_dotenv()

BOT_TOKEN = os.getenv("DISCORD_BOT_TOKEN", "").strip()
GUILD_ID = os.getenv("GUILD_ID", "").strip()

WIKI_API = "https://degreesoflewdity.miraheze.org/w/api.php"
WIKI_BASE = "https://degreesoflewdity.miraheze.org/wiki/"
BLOG_FEED = "https://vrelnir.blogspot.com/feeds/posts/default"
BLOG_HOME = "https://vrelnir.blogspot.com/?m=1"

USER_AGENT = "DegreesOfWiki/1.0 (personal Discord guide search bot)"
RESULT_LIMIT = 5
REQUEST_TIMEOUT = aiohttp.ClientTimeout(total=20)

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s"
)
log = logging.getLogger("degrees-of-wiki")


def clean_text(value: str) -> str:
    value = html.unescape(value or "")
    value = BeautifulSoup(value, "html.parser").get_text(" ", strip=True)
    return re.sub(r"\s+", " ", value).strip()


def split_terms(query: str) -> list[str]:
    return [term.lower() for term in re.findall(r"[A-Za-z0-9_'’-]+", query) if len(term) > 1]


def excerpt(text: str, query: str, limit: int = 360) -> str:
    text = clean_text(text)
    if len(text) <= limit:
        return text or "No preview available."
    terms = split_terms(query)
    lower = text.lower()
    positions = [lower.find(t) for t in terms if lower.find(t) >= 0]
    start = max(0, (min(positions) - 90) if positions else 0)
    end = min(len(text), start + limit)
    result = text[start:end]
    if start:
        result = "…" + result
    if end < len(text):
        result += "…"
    return result


async def get_json(session: aiohttp.ClientSession, url: str, params: dict):
    async with session.get(url, params=params, timeout=REQUEST_TIMEOUT) as response:
        response.raise_for_status()
        return await response.json()


async def search_wiki(session: aiohttp.ClientSession, query: str, limit: int = RESULT_LIMIT):
    data = await get_json(session, WIKI_API, {
        "action": "query",
        "list": "search",
        "srsearch": query,
        "srlimit": limit,
        "srprop": "snippet|timestamp",
        "format": "json",
        "formatversion": 2,
    })
    results = []
    for item in data.get("query", {}).get("search", []):
        title = item.get("title", "Untitled")
        pageid = item.get("pageid")
        url = WIKI_BASE + quote(title.replace(" ", "_"), safe="()'")
        snippet = clean_text(item.get("snippet", ""))
        results.append({
            "title": title,
            "url": url,
            "snippet": snippet or "Open the page to view the article.",
            "source": "Degrees of Lewdity Wiki",
            "pageid": pageid,
        })
    return results


async def fetch_blog_entry_text(session: aiohttp.ClientSession, url: str) -> str:
    try:
        async with session.get(url, timeout=REQUEST_TIMEOUT) as response:
            response.raise_for_status()
            raw = await response.text()
        soup = BeautifulSoup(raw, "html.parser")
        body = soup.select_one(".post-body") or soup.select_one("article") or soup.body
        return clean_text(str(body)) if body else ""
    except Exception as exc:
        log.info("Could not fetch blog article %s: %s", url, exc)
        return ""


async def search_blog(session: aiohttp.ClientSession, query: str, limit: int = RESULT_LIMIT):
    # Blogger's public Atom feed is used as the index. We inspect recent feed
    # entries and, for likely matches, fetch the public article text for a better match.
    params = {"alt": "rss", "max-results": "100"}
    async with session.get(BLOG_FEED, params=params, timeout=REQUEST_TIMEOUT) as response:
        response.raise_for_status()
        feed_data = await response.read()

    feed = feedparser.parse(feed_data)
    terms = split_terms(query)
    candidates = []

    for entry in feed.entries:
        title = clean_text(getattr(entry, "title", "Untitled"))
        link = getattr(entry, "link", BLOG_HOME)
        summary = clean_text(
            getattr(entry, "summary", "") or
            getattr(entry, "description", "") or
            getattr(entry, "content", [{}])[0].get("value", "")
        )
        haystack = f"{title} {summary}".lower()
        score = sum(3 if term in title.lower() else 1 for term in terms if term in haystack)
        if score:
            candidates.append((score, title, link, summary))

    candidates.sort(key=lambda item: item[0], reverse=True)
    results = []
    for score, title, link, summary in candidates[: min(limit * 2, 10)]:
        full_text = await fetch_blog_entry_text(session, link)
        searchable = f"{title} {summary} {full_text}".lower()
        if terms and not any(term in searchable for term in terms):
            continue
        preview_source = full_text or summary
        results.append({
            "title": title,
            "url": link,
            "snippet": excerpt(preview_source, query),
            "source": "Vrelnir's Blog",
        })
        if len(results) >= limit:
            break
    return results


def make_embed(title: str, results: list[dict], query: str, colour: int):
    embed = discord.Embed(
        title=title,
        description=f"Search term: **{discord.utils.escape_markdown(query)}**",
        colour=colour,
    )
    if not results:
        embed.description += "\n\nNo matching results found in the indexed content."
        return embed

    for index, item in enumerate(results, 1):
        name = discord.utils.escape_markdown(item["title"])[:240]
        preview = discord.utils.escape_markdown(item["snippet"])[:700]
        embed.add_field(
            name=f"{index}. {name}",
            value=f"{preview}\n[Open source page]({item['url']})",
            inline=False,
        )
    embed.set_footer(text=f"{len(results)} result(s) • Original English content")
    return embed


class DegreesOfWiki(commands.Bot):
    def __init__(self):
        intents = discord.Intents.default()
        super().__init__(command_prefix="!", intents=intents)
        self.http_session = None

    async def setup_hook(self):
        self.http_session = aiohttp.ClientSession(
            headers={"User-Agent": USER_AGENT}
        )
        if GUILD_ID:
            guild = discord.Object(id=int(GUILD_ID))
            self.tree.copy_global_to(guild=guild)
            await self.tree.sync(guild=guild)
            log.info("Synced commands to test guild %s", GUILD_ID)
        else:
            await self.tree.sync()
            log.info("Synced global slash commands")

    async def close(self):
        if self.http_session and not self.http_session.closed:
            await self.http_session.close()
        await super().close()


bot = DegreesOfWiki()


@bot.event
async def on_ready():
    log.info("Logged in as %s (ID: %s)", bot.user, bot.user.id)


async def deliver_search(interaction: discord.Interaction, query: str, source: str):
    await interaction.response.defer(thinking=True)
    session = bot.http_session
    try:
        embeds = []
        if source in ("wiki", "both"):
            results = await search_wiki(session, query)
            embeds.append(make_embed("Degrees of Lewdity Wiki", results, query, 0x5865F2))
        if source in ("blog", "both"):
            results = await search_blog(session, query)
            embeds.append(make_embed("Vrelnir's Blog", results, query, 0xD4A373))
        await interaction.followup.send(embeds=embeds)
    except aiohttp.ClientResponseError as exc:
        log.exception("Source returned HTTP error")
        await interaction.followup.send(
            f"Source website returned HTTP {exc.status}. Please try again later."
        )
    except (aiohttp.ClientError, TimeoutError) as exc:
        log.exception("Network error during search")
        await interaction.followup.send(
            "I couldn't reach one of the source websites. Please try again in a moment."
        )
    except Exception:
        log.exception("Unexpected search error")
        await interaction.followup.send(
            "Something went wrong while searching. Check the bot console for details."
        )


@bot.tree.command(name="wiki", description="Search the Degrees of Lewdity Wiki")
@app_commands.describe(query="English keyword or game term")
async def wiki(interaction: discord.Interaction, query: app_commands.Range[str, 2, 100]):
    await deliver_search(interaction, query, "wiki")


@bot.tree.command(name="blog", description="Search Vrelnir's Blog")
@app_commands.describe(query="English keyword or game term")
async def blog(interaction: discord.Interaction, query: app_commands.Range[str, 2, 100]):
    await deliver_search(interaction, query, "blog")


@bot.tree.command(name="search", description="Search both game guide sources")
@app_commands.describe(query="English keyword or game term")
async def search(interaction: discord.Interaction, query: app_commands.Range[str, 2, 100]):
    await deliver_search(interaction, query, "both")


@bot.tree.command(name="page", description="Open a specific Wiki page by title")
@app_commands.describe(title="Exact or approximate English Wiki page title")
async def page(interaction: discord.Interaction, title: app_commands.Range[str, 2, 100]):
    await interaction.response.defer(thinking=True)
    try:
        data = await get_json(bot.http_session, WIKI_API, {
            "action": "query",
            "titles": title,
            "redirects": 1,
            "prop": "info",
            "inprop": "url",
            "format": "json",
            "formatversion": 2,
        })
        pages = data.get("query", {}).get("pages", [])
        if not pages or pages[0].get("missing"):
            await interaction.followup.send(f"No Wiki page found for **{discord.utils.escape_markdown(title)}**.")
            return
        item = pages[0]
        url = item.get("fullurl") or WIKI_BASE + quote(item.get("title", title).replace(" ", "_"))
        embed = discord.Embed(
            title=item.get("title", title),
            description=f"[Open Wiki page]({url})",
            colour=0x5865F2,
        )
        await interaction.followup.send(embed=embed)
    except Exception:
        log.exception("Page lookup failed")
        await interaction.followup.send("I couldn't look up that Wiki page right now.")


@bot.tree.command(name="help", description="Show Degrees of Wiki commands and sources")
async def help_command(interaction: discord.Interaction):
    embed = discord.Embed(
        title="Degrees of Wiki — Help",
        description=(
            "**/wiki** `query` — Search the game Wiki\n"
            "**/blog** `query` — Search Vrelnir's Blog\n"
            "**/search** `query` — Search both sources\n"
            "**/page** `title` — Open a Wiki page by title\n\n"
            "**Sources**\n"
            "[Degrees of Lewdity Wiki](" + WIKI_BASE + "Main_Page" + ")\n"
            "[Vrelnir's Blog](" + BLOG_HOME + ")\n\n"
            "Search results retain their original English wording. "
            "The bot is a search and reference tool, not an AI assistant."
        ),
        colour=0x5865F2,
    )
    await interaction.response.send_message(embed=embed, ephemeral=True)


if __name__ == "__main__":
    if not BOT_TOKEN:
        raise SystemExit(
            "Missing DISCORD_BOT_TOKEN. Copy .env.example to .env and add your bot token."
        )
    bot.run(BOT_TOKEN)
