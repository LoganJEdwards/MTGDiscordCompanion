"""Discord bot entry point for the MTG Commander Companion."""

import os

import discord
from discord import app_commands
from discord.ext import commands
from dotenv import load_dotenv

import database
from match_views import MatchSetupView

# Load configuration values from the local environment.
load_dotenv()

TOKEN = os.getenv("DISCORD_TOKEN")
GUILD_ID = os.getenv("GUILD_ID")

# Fail fast when required configuration is missing.
if not TOKEN:
    raise ValueError("Missing DISCORD_TOKEN in .env file")

if not GUILD_ID:
    raise ValueError("Missing GUILD_ID in .env file")

# Limit application commands to the configured development server.
GUILD = discord.Object(id=int(GUILD_ID))

# Configure the bot and command groups.
intents = discord.Intents.default()

bot = commands.Bot(
    command_prefix="!",
    intents=intents
)

deck_group = app_commands.Group(
    name="deck",
    description="Manage your Commander decks"
)

match_group = app_commands.Group(
    name="match",
    description="Record and review Commander matches"
)

stats_group = app_commands.Group(
    name="stats",
    description="View Commander player and deck statistics"
)


# ---------------------------------------------------------------------------
# Bot lifecycle and general commands
# ---------------------------------------------------------------------------


@bot.event
async def on_ready():
    """Initialize the database and synchronize guild commands."""
    database.initialize_database()

    synced = await bot.tree.sync(guild=GUILD)

    print(f"Logged in as {bot.user}")
    print("Commander Companion is online!")
    print("Database initialized.")
    print("Synchronized commands:")

    for command in synced:
        print(f"- /{command.name}")


@bot.tree.command(
    name="ping",
    description="Check if Commander Companion is online",
    guild=GUILD
)
async def ping(interaction: discord.Interaction):
    """Report whether the bot is available."""
    await interaction.response.send_message(
        "Pong! Commander Companion is online."
    )


@bot.tree.command(
    name="about",
    description="Learn about Commander Companion",
    guild=GUILD
)
async def about(interaction: discord.Interaction):
    """Describe the bot's available features."""
    await interaction.response.send_message(
        "**Commander Companion**\n"
        "A Magic: The Gathering Commander game tracker.\n\n"
        "Available features:\n"
        "- Commander deck registration, listing, editing, and deletion\n"
        "- Interactive match recording\n"
        "- Match history\n"
        "- Player and deck statistics\n"
        "- Player leaderboard"
    )


# ---------------------------------------------------------------------------
# Deck commands
# ---------------------------------------------------------------------------


@deck_group.command(
    name="add",
    description="Register one of your Commander decks"
)
@app_commands.describe(
    deck_name="The name you want to give your deck",
    commander="The commander used by this deck"
)
async def deck_add(
    interaction: discord.Interaction,
    deck_name: str,
    commander: str
):
    """Register a new deck for the interacting user."""
    success = database.add_deck(
        discord_id=interaction.user.id,
        username=interaction.user.display_name,
        deck_name=deck_name,
        commander=commander
    )

    if success:
        await interaction.response.send_message(
            f"**Deck registered successfully!**\n"
            f"**Deck:** {deck_name}\n"
            f"**Commander:** {commander}"
        )
    else:
        await interaction.response.send_message(
            f"You already have a deck named **{deck_name}**. "
            "Choose a different name.",
            ephemeral=True
        )


@deck_group.command(
    name="list",
    description="View your registered Commander decks"
)
async def deck_list(interaction: discord.Interaction):
    """List all decks registered to the interacting user."""
    decks = database.get_player_decks(interaction.user.id)

    if not decks:
        await interaction.response.send_message(
            "You haven't registered any decks yet. "
            "Use `/deck add` to register your first deck.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title=f"{interaction.user.display_name}'s Commander Decks",
        color=discord.Color.blue()
    )

    for deck in decks:
        embed.add_field(
            name=deck["deck_name"],
            value=f"**Commander:** {deck['commander']}",
            inline=False
        )

    await interaction.response.send_message(embed=embed)


@deck_group.command(
    name="view",
    description="View details about one of your Commander decks"
)
@app_commands.describe(
    deck_name="The name of the deck you want to view"
)
async def deck_view(
    interaction: discord.Interaction,
    deck_name: str
):
    """Display the details of one of the user's decks."""
    deck = database.get_player_deck(
        interaction.user.id,
        deck_name
    )

    if not deck:
        await interaction.response.send_message(
            f"You don't have a deck named **{deck_name}**.",
            ephemeral=True
        )
        return

    deck_stats = database.get_deck_stats(
        interaction.user.id,
        deck["deck_id"]
    )
    games = deck_stats["games_played"] if deck_stats else 0
    wins = deck_stats["wins"] if deck_stats else 0
    losses = deck_stats["losses"] if deck_stats else 0
    win_percentage = (wins / games * 100) if games else 0

    embed = discord.Embed(
        title=deck["deck_name"],
        description="Commander Deck Details",
        color=discord.Color.blue()
    )

    embed.add_field(
        name="Commander",
        value=deck["commander"],
        inline=False
    )

    embed.add_field(
        name="Games Played",
        value=str(games),
        inline=False
    )

    embed.add_field(
        name="W/L",
        value=f"{wins}/{losses}",
        inline=False
    )

    embed.add_field(
        name="Win Percentage",
        value=f"{win_percentage:.1f}%",
        inline=False
    )

    embed.add_field(
        name="Deck Creator",
        value=deck["deck_creator"],
        inline=False
    )

    await interaction.response.send_message(embed=embed)


@deck_group.command(
    name="edit",
    description="Edit one of your registered Commander decks"
)
@app_commands.describe(
    deck_name="The current name of the deck",
    new_name="The new name for the deck (optional)",
    new_commander="The new commander (optional)"
)
async def deck_edit(
    interaction: discord.Interaction,
    deck_name: str,
    new_name: str | None = None,
    new_commander: str | None = None
):
    """Update a deck's name, commander, or both."""
    if new_name is None and new_commander is None:
        await interaction.response.send_message(
            "You must provide a new deck name or commander.",
            ephemeral=True
        )
        return

    success = database.update_deck(
        discord_id=interaction.user.id,
        current_name=deck_name,
        new_name=new_name,
        new_commander=new_commander
    )

    if success:
        await interaction.response.send_message(
            f"**Deck updated successfully!**\n"
            f"Previous name: {deck_name}\n"
            f"New name: {new_name or deck_name}\n"
            f"New commander: {new_commander or 'Unchanged'}"
        )
    else:
        await interaction.response.send_message(
            "The deck could not be updated. "
            "Check that it exists and that the new name isn't already in use.",
            ephemeral=True
        )


# ---------------------------------------------------------------------------
# Match commands
# ---------------------------------------------------------------------------


@match_group.command(
    name="record",
    description="Record a Commander match"
)
async def match_record(interaction: discord.Interaction):
    """Open the interactive match setup for the interacting user."""

    # Make sure the recorder has at least one registered deck.
    decks = database.get_player_decks(interaction.user.id)

    if not decks:
        await interaction.response.send_message(
            "You need to register a deck before recording a match. "
            "Use `/deck add` first.",
            ephemeral=True
        )
        return

    # Create the interactive match setup.
    view = MatchSetupView(
        owner_id=interaction.user.id,
        owner_name=interaction.user.display_name
    )

    await interaction.response.send_message(
        content=view.get_status(),
        view=view,
        ephemeral=True
    )
    view.message = await interaction.original_response()


@match_group.command(
    name="history",
    description="View recent Commander matches"
)
async def match_history(interaction: discord.Interaction):
    """Display the ten most recently recorded matches."""
    matches = database.get_match_history(limit=10)

    if not matches:
        await interaction.response.send_message(
            "No Commander matches have been recorded yet.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="Recent Commander Matches",
        description="Showing the 10 most recent matches.",
        color=discord.Color.blue()
    )

    for match in matches:
        participants = database.get_match(match["match_id"])

        participant_lines = []

        for participant in participants:
            name = (
                participant["guest_name"]
                or participant["username"]
                or "Unknown Player"
            )

            if participant["guest_name"]:
                deck_info = "Random Player"
            else:
                deck_info = (
                    f'{participant["deck_name"]} '
                    f'({participant["commander"]})'
                )

            if participant["is_winner"]:
                name += " - WINNER"

            participant_lines.append(
                f"**{name}**\nDeck: {deck_info}"
            )

        match_details = "\n\n".join(participant_lines)

        notes = match["notes"] or "No notes"

        match_details += f"\n\n**Notes:** {notes}"

        embed.add_field(
            name=(
                f'Match #{match["match_id"]} '
                f'| {match["played_at"]}'
            ),
            value=match_details[:1024],
            inline=False
        )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


# ---------------------------------------------------------------------------
# Additional deck command
# ---------------------------------------------------------------------------


@deck_group.command(
    name="delete",
    description="Delete one of your registered Commander decks"
)
@app_commands.describe(
    deck_name="The name of the deck you want to delete"
)
async def deck_delete(
    interaction: discord.Interaction,
    deck_name: str
):
    """Delete a deck registered to the interacting user."""
    success = database.delete_deck(
        discord_id=interaction.user.id,
        deck_name=deck_name
    )

    if success:
        await interaction.response.send_message(
            f"**Deck deleted successfully!**\n"
            f"Removed: {deck_name}"
        )
    else:
        await interaction.response.send_message(
            "The deck could not be deleted. "
            "It may not exist or may be associated with recorded matches.",
            ephemeral=True
        )


# ---------------------------------------------------------------------------
# Statistics commands
# ---------------------------------------------------------------------------


@stats_group.command(
    name="player",
    description="View a registered player's Commander statistics"
)
@app_commands.describe(player="Choose a registered player")
async def stats_player(
    interaction: discord.Interaction,
    player: str
):
    """Display overall and per-deck statistics for a registered player."""
    stats = database.get_player_stats(player)

    if stats is None:
        await interaction.response.send_message(
            "That player could not be found.",
            ephemeral=True
        )
        return

    decks = database.get_player_decks(player)

    if not decks:
        await interaction.response.send_message(
            "That player has no registered decks.",
            ephemeral=True
        )
        return

    games = stats["games_played"]
    wins = stats["wins"]
    losses = stats["losses"]
    win_rate = (wins / games * 100) if games else 0

    embed = discord.Embed(
        title=f"{stats['username']}'s Commander Statistics",
        color=discord.Color.blue()
    )

    embed.description = (
        f"**Overall Record**\n"
        f"Games Played: {games}\n"
        f"Wins: {wins}\n"
        f"Losses: {losses}\n"
        f"Win Rate: {win_rate:.1f}%"
    )

    embed.add_field(
        name="Registered Decks",
        value=f"Total decks: {len(decks)}",
        inline=False
    )

    for deck in decks[:23]:
        deck_stats = database.get_deck_stats(
            player,
            deck["deck_id"]
        )

        deck_games = deck_stats["games_played"]
        deck_wins = deck_stats["wins"]
        deck_losses = deck_stats["losses"]
        deck_win_rate = (
            deck_wins / deck_games * 100
            if deck_games else 0
        )

        embed.add_field(
            name=deck["deck_name"],
            value=(
                f"Commander: {deck['commander']}\n"
                f"Games: {deck_games} | "
                f"W: {deck_wins} | L: {deck_losses}\n"
                f"Win Rate: {deck_win_rate:.1f}%"
            ),
            inline=False
        )

    if len(decks) > 23:
        embed.add_field(
            name="Additional Decks",
            value=f"{len(decks) - 23} more decks not shown.",
            inline=False
        )

    await interaction.response.send_message(
        embed=embed,
        ephemeral=True
    )


@stats_player.autocomplete("player")
async def stats_player_autocomplete(
    _interaction: discord.Interaction,
    current: str
):
    """Suggest registered players whose names match the typed text."""
    # Retain the required Discord callback parameter even though this
    # autocomplete routine only needs the user's current text.
    _ = _interaction
    players = database.get_registered_players_with_decks()

    return [
        app_commands.Choice(
            name=player["username"][:100],
            value=player["discord_id"]
        )
        for player in players
        if current.casefold() in player["username"].casefold()
    ][:25]


@stats_group.command(
    name="leaderboard",
    description="View the Commander player leaderboard"
)
async def stats_leaderboard(interaction: discord.Interaction):
    """Display the player leaderboard ordered by wins and win rate."""
    players = database.get_player_leaderboard(limit=10)

    if not players:
        await interaction.response.send_message(
            "No registered players with decks were found.",
            ephemeral=True
        )
        return

    embed = discord.Embed(
        title="Commander Player Leaderboard",
        description="Ranked by wins, then win rate, then games played.",
        color=discord.Color.gold()
    )

    leaderboard_lines = []

    for rank, player in enumerate(players, start=1):
        games = player["games_played"]
        wins = player["wins"]
        losses = player["losses"]

        win_rate = (
            wins / games * 100
            if games else 0
        )

        leaderboard_lines.append(
            f"**{rank}. {player['username']}**\n"
            f"Wins: {wins} | Losses: {losses} | "
            f"Games: {games} | Win Rate: {win_rate:.1f}%"
        )

    embed.description = "\n\n".join(leaderboard_lines)

    await interaction.response.send_message(
        embed=embed
    )


# Register command groups for the development server
bot.tree.add_command(deck_group, guild=GUILD)
bot.tree.add_command(match_group, guild=GUILD)
bot.tree.add_command(stats_group, guild=GUILD)

# Start the bot only when this file is executed directly.
if __name__ == "__main__":
    bot.run(TOKEN)