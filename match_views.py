
"""Interactive Discord UI for recording Commander matches."""

import sqlite3

import discord

import database


class MatchSetupView(discord.ui.View):
    """Guide a match owner through participant, winner, and save steps."""

    def __init__(self, owner_id, owner_name):
        super().__init__(timeout=300)

        self.owner_id = str(owner_id)
        self.owner_name = owner_name

        self.participants = []
        self.pending_player = None
        self.stage = "recorder_deck"

        self.refresh()

    async def on_timeout(self):
        """Disable expired controls and update the original response."""
        for item in self.children:
            item.disabled = True

        if self.message:
            try:
                await self.message.edit(view=self)
            except discord.HTTPException:
                pass

    async def interaction_check(self, interaction):
        """Allow only the user who started the setup to control it."""
        if str(interaction.user.id) != self.owner_id:
            await interaction.response.send_message(
                "Only the person who started this match can control it.",
                ephemeral=True
            )
            return False

        return True

    def refresh(self):
        """Replace the current controls with controls for the active stage."""
        self.clear_items()

        if self.stage == "recorder_deck":
            self.show_recorder_decks()

        elif self.stage == "other_deck":
            self.show_other_decks()

        elif self.stage == "add_participants":
            self.show_participant_options()

        elif self.stage == "winner":
            self.show_winner_selection()

        elif self.stage == "confirm":
            self.show_confirmation()

    def show_recorder_decks(self):
        """Show the match owner's registered decks."""
        decks = database.get_player_decks(self.owner_id)

        options = [
            discord.SelectOption(
                label=deck["deck_name"][:100],
                value=str(deck["deck_id"]),
                description=deck["commander"][:100]
            )
            for deck in decks[:25]
        ]

        select = discord.ui.Select(
            placeholder="Select your deck (Player 1)",
            options=options
        )

        async def callback(interaction):
            deck_id = int(select.values[0])

            deck = database.get_player_deck_by_id(
                self.owner_id,
                deck_id
            )

            if not deck:
                await interaction.response.send_message(
                    "That deck could not be found.",
                    ephemeral=True
                )
                return

            self.participants.append({
                "player_id": self.owner_id,
                "deck_id": deck_id,
                "is_winner": False,
                "display_name": self.owner_name,
                "deck_name": deck["deck_name"],
                "commander": deck["commander"]
            })

            self.stage = "add_participants"
            self.refresh()

            await interaction.response.edit_message(
                content=self.get_status(),
                view=self
            )

        select.callback = callback
        self.add_item(select)

    def show_other_decks(self):
        """Show the selected registered player's decks."""
        player = self.pending_player
        decks = database.get_player_decks(player["discord_id"])

        options = [
            discord.SelectOption(
                label=deck["deck_name"][:100],
                value=str(deck["deck_id"]),
                description=deck["commander"][:100]
            )
            for deck in decks[:25]
        ]

        select = discord.ui.Select(
            placeholder=f"Select {player['username']}'s deck",
            options=options
        )

        async def callback(interaction):
            deck_id = int(select.values[0])

            deck = database.get_player_deck_by_id(
                player["discord_id"],
                deck_id
            )

            if not deck:
                await interaction.response.send_message(
                    "That deck could not be found.",
                    ephemeral=True
                )
                return

            self.participants.append({
                "player_id": player["discord_id"],
                "deck_id": deck_id,
                "is_winner": False,
                "display_name": player["username"],
                "deck_name": deck["deck_name"],
                "commander": deck["commander"]
            })

            self.pending_player = None
            self.stage = "add_participants"
            self.refresh()

            await interaction.response.edit_message(
                content=self.get_status(),
                view=self
            )

        select.callback = callback
        self.add_item(select)

    def show_participant_options(self):
        """Show options for adding registered or anonymous participants."""
        if len(self.participants) >= 4:
            self.stage = "winner"
            self.refresh()
            return

        registered = database.get_registered_players_with_decks()

        existing_ids = {
            participant.get("player_id")
            for participant in self.participants
        }

        available = [
            player for player in registered
            if player["discord_id"] not in existing_ids
        ]

        if available:
            options = [
                discord.SelectOption(
                    label=player["username"][:100],
                    value=player["discord_id"]
                )
                for player in available[:25]
            ]

            select = discord.ui.Select(
                placeholder="Add a registered player",
                options=options
            )

            async def callback(interaction):
                player_id = select.values[0]

                player = next(
                    (
                        player for player in available
                        if player["discord_id"] == player_id
                    ),
                    None
                )

                if not player:
                    await interaction.response.send_message(
                        "Player not found.",
                        ephemeral=True
                    )
                    return

                self.pending_player = player
                self.stage = "other_deck"
                self.refresh()

                await interaction.response.edit_message(
                    content=f"Select a deck for **{player['username']}**.",
                    view=self
                )

            select.callback = callback
            self.add_item(select)

        random_button = discord.ui.Button(
            label="Add Random Player",
            style=discord.ButtonStyle.secondary
        )

        async def random_callback(interaction):
            used_names = {
                participant.get("guest_name")
                for participant in self.participants
            }

            number = 1

            while f"Random Player {number}" in used_names:
                number += 1

            self.participants.append({
                "guest_name": f"Random Player {number}",
                "is_winner": False,
                "display_name": f"Random Player {number}"
            })

            if len(self.participants) == 4:
                self.stage = "winner"
            else:
                self.stage = "add_participants"

            self.refresh()

            await interaction.response.edit_message(
                content=self.get_status(),
                view=self
            )

        random_button.callback = random_callback
        self.add_item(random_button)

        if len(self.participants) >= 2:
            finish_button = discord.ui.Button(
                label="Finish Adding Players",
                style=discord.ButtonStyle.primary
            )

            async def finish_callback(interaction):
                self.stage = "winner"
                self.refresh()

                await interaction.response.edit_message(
                    content=self.get_status(),
                    view=self
                )

            finish_button.callback = finish_callback
            self.add_item(finish_button)

    def show_winner_selection(self):
        """Show a selector for choosing the match winner."""
        options = []

        for index, participant in enumerate(self.participants):
            options.append(
                discord.SelectOption(
                    label=participant["display_name"][:100],
                    description=(
                        participant.get("commander", "Anonymous participant")
                    )[:100],
                    value=str(index)
                )
            )

        select = discord.ui.Select(
            placeholder="Select the match winner",
            options=options
        )

        async def callback(interaction):
            winner_index = int(select.values[0])

            for index, participant in enumerate(self.participants):
                participant["is_winner"] = index == winner_index

            self.stage = "confirm"
            self.refresh()

            await interaction.response.edit_message(
                content=self.get_status(),
                view=self
            )

        select.callback = callback
        self.add_item(select)

    def show_confirmation(self):
        """Show save and cancel controls for the completed setup."""
        confirm_button = discord.ui.Button(
            label="Confirm and Save Match",
            style=discord.ButtonStyle.success
        )

        cancel_button = discord.ui.Button(
            label="Cancel",
            style=discord.ButtonStyle.danger
        )

        async def confirm_callback(interaction):
            try:
                match_id = database.create_match(self.participants)

                self.stop()

                await interaction.response.edit_message(
                    content=(
                        f"**Match #{match_id} recorded successfully!**\n\n"
                        f"{self.get_status()}"
                    ),
                    view=None
                )

            except ValueError as error:
                await interaction.response.send_message(
                    f"Unable to save match: {error}",
                    ephemeral=True
                )
            except sqlite3.Error:
                await interaction.response.send_message(
                    "A database error occurred while saving the match.",
                    ephemeral=True
                )

        async def cancel_callback(interaction):
            self.stop()

            await interaction.response.edit_message(
                content="Match recording cancelled.",
                view=None
            )

        confirm_button.callback = confirm_callback
        cancel_button.callback = cancel_callback

        self.add_item(confirm_button)
        self.add_item(cancel_button)

    def get_status(self):
        """Return formatted status text describing the setup state."""
        lines = ["**Match Participants**"]

        for index, participant in enumerate(self.participants, start=1):
            name = participant["display_name"]

            if "deck_name" in participant:
                details = (
                    f"{participant['deck_name']} "
                    f"({participant['commander']})"
                )
            else:
                details = "Anonymous participant"

            winner = " — WINNER" if participant["is_winner"] else ""

            lines.append(
                f"**Player {index}:** {name}\n"
                f"Deck: {details}{winner}"
            )

        lines.append(
            f"\nParticipants: {len(self.participants)}/4"
        )

        if self.stage == "recorder_deck":
            lines.append("\nSelect your deck to begin.")

        elif self.stage == "add_participants":
            lines.append("\nAdd another player or finish adding participants.")

        elif self.stage == "other_deck":
            lines.append("\nSelect the player's deck.")

        elif self.stage == "winner":
            lines.append("\nSelect the winner.")

        elif self.stage == "confirm":
            lines.append("\nReview the match before saving.")

        return "\n".join(lines)
