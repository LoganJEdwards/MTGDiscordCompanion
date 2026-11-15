
import os
import discord

from discord.ext import commands
from dotenv import load_dotenv

# Load environment variables from .env
load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

# Check that configuration exists
if not TOKEN:
    raise ValueError("Missing DISCORD_TOKEN in .env file")

if not GUILD_ID:
    raise ValueError("Missing GUILD_ID in .env file")

# Development server
GUILD = discord.Object(id=int(GUILD_ID))

# Configure bot
intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)


# Runs when the bot connects to Discord
@bot.event
async def on_ready():
    await bot.tree.sync(guild=GUILD)

    print(f"Logged in as {bot.user}")
    print("Commander Companion is online!")
    print("Slash commands synchronized.")


# /ping command
@bot.tree.command(
    name="ping",
    description="Check if Commander Companion is online",
    guild=GUILD
)
async def ping(interaction: discord.Interaction):
    await interaction.response.send_message(
        "Pong! Commander Companion is online."
    )


# /hello command
@bot.tree.command(
    name="hello",
    description="Say hello to Commander Companion",
    guild=GUILD
)
async def hello(interaction: discord.Interaction):
    await interaction.response.send_message(
        f"Hello, {interaction.user.mention}! "
        "Welcome to Commander Companion."
    )


# /about command
@bot.tree.command(
    name="about",
    description="Learn about Commander Companion",
    guild=GUILD
)
async def about(interaction: discord.Interaction):
    await interaction.response.send_message(
        "**Commander Companion**\n"
        "A Magic: The Gathering Commander game tracker.\n\n"
        "Future features include:\n"
        "- Commander deck management\n"
        "- Match recording\n"
        "- Player statistics\n"
        "- Deck performance tracking"
    )


# Start the bot
bot.run(TOKEN)
