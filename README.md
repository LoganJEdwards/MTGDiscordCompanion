# MTG Discord Companion

Commander Companion is a Discord bot designed to help Magic: The Gathering Commander playgroups track their games and decks. Players can register their decks, record completed matches, review match history, and compare player and deck performance through statistics and leaderboards.

## Features

- Register, list, view, edit, and delete Commander decks.
- Record two-to-four-player matches with registered or random participants.
- Select a winner when recording a match.
- Review recent match history, including participants, decks, commanders, and winners.
- View player statistics and individual deck performance.
- View a player leaderboard ranked by wins and win rate.

## Technologies

- Python
- discord.py
- SQLite
- python-dotenv

## Database

Commander Companion uses SQLite to store player accounts, registered decks, match records, and match participants. The database is initialized automatically when the bot starts.

## Setup

1. Create a Python virtual environment:

   ```powershell
   python -m venv venv
   ```

2. Activate it:

   ```powershell
   .\venv\Scripts\Activate.ps1
   ```

3. Install dependencies:

   ```powershell
   pip install -r requirements.txt
   ```

4. Copy `.env.example` to `.env` and provide the following values:

   - `DISCORD_TOKEN`: Your Discord bot token.
   - `GUILD_ID`: The numeric ID of your Discord development server.

5. Run the bot:

   ```powershell
   python bot.py
   ```

## Commands

### General Commands

- `/ping` - Check whether the bot is responding.
- `/about` - Display information about Commander Companion.

### Deck Management

- `/deck add` - Register a Commander deck.
- `/deck list` - View your registered decks.
- `/deck view` - View information about a specific deck.
- `/deck edit` - Update a deck's information.
- `/deck delete` - Remove a registered deck.

### Match Management

- `/match record` - Record a completed Commander match.
- `/match history` - Review previous matches.

### Statistics

- `/stats player` - View a registered player's statistics and deck performance.
- `/stats leaderboard` - View the player leaderboard.

## Automated Testing

The project includes automated tests covering database operations, Discord command handlers, and match setup views.

Run the test suite from the inner project directory:

```powershell
python -m unittest discover -s tests -v
```