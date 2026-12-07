"""Unit tests for the Discord bot using Arrange, Act, Assert structure."""

import asyncio
import gc
import os
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.setdefault("DISCORD_TOKEN", "test-token")
os.environ.setdefault("GUILD_ID", "123456789")

import bot
import database
from match_views import MatchSetupView


class CapturedResponse:
    """Capture Discord response calls for assertions."""

    def __init__(self):
        self.messages = []

    async def send_message(self, *args, **kwargs):
        self.messages.append(("send", args, kwargs))

    async def edit_message(self, *args, **kwargs):
        self.messages.append(("edit", args, kwargs))


class CapturedMessage:
    """Capture edits to the original interaction response."""

    def __init__(self):
        self.edited_view = None

    async def edit(self, *, view):
        self.edited_view = view


class CapturedInteraction:
    """Minimal Discord interaction used by unit tests."""

    def __init__(self, discord_id=101, display_name="Alice"):
        self.user = SimpleNamespace(
            id=discord_id,
            display_name=display_name
        )
        self.response = CapturedResponse()
        self.original_message = CapturedMessage()

    async def original_response(self):
        return self.original_message


class DatabaseTests(unittest.TestCase):
    """Test database operations with an isolated SQLite database."""

    def setUp(self):
        self.original_database_path = database.DATABASE_PATH
        self.temp_directory = tempfile.TemporaryDirectory()
        database.DATABASE_PATH = (
            Path(self.temp_directory.name) / "test_commander.db"
        )
        database.initialize_database()

    def tearDown(self):
        database.DATABASE_PATH = self.original_database_path
        gc.collect()
        self.temp_directory.cleanup()

    def test_add_deck_registers_player_and_deck(self):
        # Arrange
        # Database is initialized with no players or decks.

        # Act
        added = database.add_deck(
            "101", "Alice", "Atraxa", "Atraxa"
        )
        decks = database.get_player_decks("101")

        # Assert
        self.assertTrue(added)
        self.assertEqual(len(decks), 1)
        self.assertEqual(decks[0]["deck_name"], "Atraxa")
        self.assertEqual(decks[0]["commander"], "Atraxa")

    def test_add_deck_rejects_duplicate_name(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")

        # Act
        duplicate_added = database.add_deck(
            "101", "Alice", "Atraxa", "Karn"
        )

        # Assert
        self.assertFalse(duplicate_added)
        self.assertEqual(len(database.get_player_decks("101")), 1)

    def test_update_and_delete_deck(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")

        # Act
        updated = database.update_deck(
            "101",
            "Atraxa",
            new_name="Superfriends",
            new_commander="Teferi"
        )
        updated_deck = database.get_player_deck(
            "101", "Superfriends"
        )
        deleted = database.delete_deck("101", "Superfriends")
        missing_deck = database.get_player_deck(
            "101", "Superfriends"
        )

        # Assert
        self.assertTrue(updated)
        self.assertEqual(updated_deck["commander"], "Teferi")
        self.assertTrue(deleted)
        self.assertIsNone(missing_deck)

    def test_create_match_records_participants_and_statistics(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        database.add_deck("202", "Bob", "Mardu", "Edgar Markov")
        alice_deck = database.get_player_decks("101")[0]
        bob_deck = database.get_player_decks("202")[0]

        # Act
        match_id = database.create_match([
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": True
            },
            {
                "player_id": "202",
                "deck_id": bob_deck["deck_id"],
                "is_winner": False
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ], notes="Test match")

        participants = database.get_match(match_id)
        history = database.get_match_history()
        alice_stats = database.get_player_stats("101")
        alice_deck_stats = database.get_deck_stats(
            "101", alice_deck["deck_id"]
        )

        # Assert
        self.assertEqual(len(participants), 3)
        self.assertEqual(history[0]["match_id"], match_id)
        self.assertEqual(alice_stats["games_played"], 1)
        self.assertEqual(alice_stats["wins"], 1)
        self.assertEqual(alice_deck_stats["wins"], 1)

    def test_create_match_requires_exactly_one_winner(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        alice_deck = database.get_player_decks("101")[0]
        participants = [
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": False
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ]

        # Act
        # The act and assertion are combined for exception behavior.
        with self.assertRaises(ValueError) as context:
            database.create_match(participants)

        # Assert
        self.assertEqual(
            str(context.exception),
            "A match must have exactly one winner."
        )

    def test_create_match_rejects_duplicate_registered_player(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        alice_deck = database.get_player_decks("101")[0]
        participants = [
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": True
            },
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": False
            }
        ]

        # Act
        with self.assertRaises(ValueError) as context:
            database.create_match(participants)

        # Assert
        self.assertEqual(
            str(context.exception),
            "A player can only participate once per match."
        )

    def test_create_match_rejects_more_than_four_participants(self):
        # Arrange
        participants = [
            {"guest_name": f"Guest {number}", "is_winner": number == 1}
            for number in range(1, 6)
        ]

        # Act
        with self.assertRaises(ValueError) as context:
            database.create_match(participants)

        # Assert
        self.assertEqual(
            str(context.exception),
            "A match cannot have more than four participants."
        )

    def test_create_match_rejects_deck_owned_by_another_player(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        database.add_deck("202", "Bob", "Mardu", "Edgar Markov")
        bobs_deck = database.get_player_decks("202")[0]
        participants = [
            {
                "player_id": "101",
                "deck_id": bobs_deck["deck_id"],
                "is_winner": True
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ]

        # Act
        with self.assertRaises(ValueError) as context:
            database.create_match(participants)

        # Assert
        self.assertEqual(
            str(context.exception),
            "The selected deck does not belong to that player."
        )

    def test_create_match_rejects_empty_guest_name(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        alice_deck = database.get_player_decks("101")[0]
        participants = [
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": True
            },
            {"guest_name": "", "is_winner": False}
        ]

        # Act
        with self.assertRaises(ValueError) as context:
            database.create_match(participants)

        # Assert
        self.assertEqual(
            str(context.exception),
            "Anonymous players must have a name."
        )

    def test_player_and_leaderboard_queries(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        alice_deck = database.get_player_decks("101")[0]
        database.create_match([
            {
                "player_id": "101",
                "deck_id": alice_deck["deck_id"],
                "is_winner": True
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ])

        # Act
        player_stats = database.get_player_stats("101")
        leaderboard = database.get_player_leaderboard(limit=10)
        registered_players = (
            database.get_registered_players_with_decks()
        )

        # Assert
        self.assertEqual(player_stats["username"], "Alice")
        self.assertEqual(leaderboard[0]["discord_id"], "101")
        self.assertEqual(len(registered_players), 1)
        self.assertEqual(
            registered_players[0]["discord_id"], "101"
        )


class CommandTests(unittest.TestCase):
    """Test slash command handlers with captured interactions."""

    def setUp(self):
        self.original_database_path = database.DATABASE_PATH
        self.temp_directory = tempfile.TemporaryDirectory()
        database.DATABASE_PATH = (
            Path(self.temp_directory.name) / "test_commands.db"
        )
        database.initialize_database()

    def tearDown(self):
        database.DATABASE_PATH = self.original_database_path
        gc.collect()
        self.temp_directory.cleanup()

    def test_ping_command(self):
        # Arrange
        interaction = CapturedInteraction()

        # Act
        asyncio.run(bot.ping.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("Pong", response[1][0])

    def test_about_command(self):
        # Arrange
        interaction = CapturedInteraction()

        # Act
        asyncio.run(bot.about.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("Commander Companion", response[1][0])

    def test_deck_add_command(self):
        # Arrange
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("add")

        # Act
        asyncio.run(
            command.callback(interaction, "Atraxa", "Atraxa")
        )
        stored_deck = database.get_player_deck(
            "101", "Atraxa"
        )

        # Assert
        self.assertIsNotNone(stored_deck)

    def test_deck_add_command_rejects_duplicate_name(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("add")

        # Act
        asyncio.run(
            command.callback(interaction, "Atraxa", "Atraxa")
        )
        response = interaction.response.messages[0]

        # Assert
        self.assertTrue(response[2].get("ephemeral"))
        self.assertIn("already", response[1][0])

    def test_deck_list_command(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("list")

        # Act
        asyncio.run(command.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("embed", response[2])

    def test_deck_view_command(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        deck = database.get_player_decks("101")[0]
        database.create_match([
            {
                "player_id": "101",
                "deck_id": deck["deck_id"],
                "is_winner": True
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ])
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("view")

        # Act
        asyncio.run(command.callback(interaction, "Atraxa"))
        response = interaction.response.messages[0]
        embed = response[2]["embed"]
        field_names = [field.name for field in embed.fields]
        field_values = {
            field.name: field.value
            for field in embed.fields
        }

        # Assert
        self.assertIn("embed", response[2])
        self.assertNotIn("Deck ID", field_names)
        self.assertIn("Games Played", field_names)
        self.assertIn("W/L", field_names)
        self.assertIn("Win Percentage", field_names)
        self.assertIn("Deck Creator", field_names)
        self.assertEqual(field_values["Games Played"], "1")
        self.assertEqual(field_values["W/L"], "1/0")
        self.assertEqual(field_values["Win Percentage"], "100.0%")
        self.assertEqual(field_values["Deck Creator"], "Alice")

    def test_deck_edit_command_requires_new_value(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("edit")

        # Act
        asyncio.run(command.callback(interaction, "Atraxa"))
        response = interaction.response.messages[0]

        # Assert
        self.assertTrue(response[2].get("ephemeral"))

    def test_deck_edit_command_updates_deck(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("edit")

        # Act
        asyncio.run(command.callback(
            interaction,
            "Atraxa",
            new_name="Superfriends"
        ))
        updated_deck = database.get_player_deck(
            "101", "Superfriends"
        )

        # Assert
        self.assertIsNotNone(updated_deck)

    def test_deck_delete_command(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.deck_group.get_command("delete")

        # Act
        asyncio.run(command.callback(interaction, "Atraxa"))
        deleted_deck = database.get_player_deck(
            "101", "Atraxa"
        )

        # Assert
        self.assertIsNone(deleted_deck)

    def test_match_record_requires_registered_deck(self):
        # Arrange
        interaction = CapturedInteraction()
        command = bot.match_group.get_command("record")

        # Act
        asyncio.run(command.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertTrue(response[2].get("ephemeral"))
        self.assertIn("register a deck", response[1][0])

    def test_match_record_starts_view_when_deck_exists(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.match_group.get_command("record")

        # Act
        asyncio.run(command.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("view", response[2])
        self.assertTrue(response[2].get("ephemeral"))
        self.assertIs(
            response[2]["view"].message,
            interaction.original_message
        )

    def test_match_history_displays_recorded_match(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        deck = database.get_player_decks("101")[0]
        database.create_match([
            {
                "player_id": "101",
                "deck_id": deck["deck_id"],
                "is_winner": True
            },
            {
                "guest_name": "Random Player 1",
                "is_winner": False
            }
        ])
        interaction = CapturedInteraction()
        command = bot.match_group.get_command("history")

        # Act
        asyncio.run(command.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("embed", response[2])
        self.assertTrue(response[2].get("ephemeral"))

    def test_stats_player_handles_missing_player(self):
        # Arrange
        interaction = CapturedInteraction()
        command = bot.stats_group.get_command("player")

        # Act
        asyncio.run(command.callback(interaction, "101"))
        response = interaction.response.messages[0]

        # Assert
        self.assertTrue(response[2].get("ephemeral"))
        self.assertIn("could not be found", response[1][0])

    def test_stats_player_displays_embed(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.stats_group.get_command("player")

        # Act
        asyncio.run(command.callback(interaction, "101"))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("embed", response[2])

    def test_stats_autocomplete_filters_registered_players(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()

        # Act
        choices = asyncio.run(
            bot.stats_player_autocomplete(interaction, "ali")
        )

        # Assert
        self.assertEqual(len(choices), 1)
        self.assertEqual(choices[0].value, "101")

    def test_stats_leaderboard_displays_embed(self):
        # Arrange
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")
        interaction = CapturedInteraction()
        command = bot.stats_group.get_command("leaderboard")

        # Act
        asyncio.run(command.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn("embed", response[2])


class MatchViewTests(unittest.TestCase):
    """Test match setup view stages and status output."""

    def setUp(self):
        self.original_database_path = database.DATABASE_PATH
        self.temp_directory = tempfile.TemporaryDirectory()
        database.DATABASE_PATH = (
            Path(self.temp_directory.name) / "test_views.db"
        )
        database.initialize_database()
        database.add_deck("101", "Alice", "Atraxa", "Atraxa")

    def tearDown(self):
        database.DATABASE_PATH = self.original_database_path
        gc.collect()
        self.temp_directory.cleanup()

    def test_initial_view_and_status(self):
        # Arrange
        # A registered deck and owner are provided by setUp.

        # Act
        view = MatchSetupView("101", "Alice")
        status = view.get_status()

        # Assert
        self.assertEqual(view.stage, "recorder_deck")
        self.assertIn("Select your deck", status)
        self.assertGreaterEqual(len(view.children), 1)

    def test_timeout_disables_controls_and_edits_message(self):
        # Arrange
        view = MatchSetupView("101", "Alice")
        message = CapturedMessage()
        view.message = message

        # Act
        asyncio.run(view.on_timeout())

        # Assert
        self.assertTrue(all(item.disabled for item in view.children))
        self.assertIs(message.edited_view, view)

    def test_participant_options_exclude_players_without_decks(self):
        # Arrange
        database.add_deck("202", "Bob", "Mardu", "Edgar Markov")
        with database.get_connection() as connection:
            connection.execute(
                "INSERT INTO players (discord_id, username) VALUES (?, ?)",
                ("303", "Casey")
            )

        view = MatchSetupView("101", "Alice")
        view.participants = [
            {
                "player_id": "101",
                "display_name": "Alice",
                "is_winner": False
            }
        ]
        view.stage = "add_participants"

        # Act
        view.refresh()
        player_select = next(
            item for item in view.children
            if hasattr(item, "options")
        )
        option_values = {option.value for option in player_select.options}

        # Assert
        self.assertIn("202", option_values)
        self.assertNotIn("101", option_values)
        self.assertNotIn("303", option_values)

    def test_confirm_reports_database_error(self):
        # Arrange
        view = MatchSetupView("101", "Alice")
        view.participants = [
            {"display_name": "Alice", "is_winner": True}
        ]
        view.stage = "confirm"
        view.refresh()
        confirm_button = view.children[0]
        interaction = CapturedInteraction()

        # Act
        with patch(
            "match_views.database.create_match",
            side_effect=sqlite3.OperationalError("database unavailable")
        ):
            asyncio.run(confirm_button.callback(interaction))
        response = interaction.response.messages[0]

        # Assert
        self.assertIn(
            "A database error occurred while saving the match.",
            response[1][0]
        )
        self.assertTrue(response[2].get("ephemeral"))


if __name__ == "__main__":
    unittest.main()
