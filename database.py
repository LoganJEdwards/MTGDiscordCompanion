
import sqlite3
from pathlib import Path

# Store the database beside this file.
DATABASE_PATH = Path(__file__).parent / "commander_companion.db"


def get_connection():
    """Create and return a database connection."""
    connection = sqlite3.connect(DATABASE_PATH)
    connection.row_factory = sqlite3.Row
    connection.execute("PRAGMA foreign_keys = ON")
    return connection


def initialize_database():
    """Create tables and migrate match participants for anonymous guests."""
    with get_connection() as connection:
        connection.executescript("""
            CREATE TABLE IF NOT EXISTS players (
                discord_id TEXT PRIMARY KEY,
                username TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
            );

            CREATE TABLE IF NOT EXISTS decks (
                deck_id INTEGER PRIMARY KEY AUTOINCREMENT,
                owner_id TEXT NOT NULL,
                deck_name TEXT NOT NULL,
                commander TEXT NOT NULL,
                created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (owner_id) REFERENCES players(discord_id),
                UNIQUE (owner_id, deck_name)
            );

            CREATE TABLE IF NOT EXISTS matches (
                match_id INTEGER PRIMARY KEY AUTOINCREMENT,
                played_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
                notes TEXT
            );
        """)

        columns = connection.execute(
            "PRAGMA table_info(match_participants)"
        ).fetchall()

        if not columns:
            connection.execute("""
                CREATE TABLE match_participants (
                    match_id INTEGER NOT NULL,
                    player_id TEXT,
                    deck_id INTEGER,
                    guest_name TEXT,
                    is_winner INTEGER NOT NULL DEFAULT 0,

                    CHECK (
                        (player_id IS NOT NULL AND deck_id IS NOT NULL
                         AND guest_name IS NULL)
                        OR
                        (player_id IS NULL AND deck_id IS NULL
                         AND guest_name IS NOT NULL)
                    ),

                    FOREIGN KEY (match_id)
                        REFERENCES matches(match_id) ON DELETE CASCADE,
                    FOREIGN KEY (player_id)
                        REFERENCES players(discord_id),
                    FOREIGN KEY (deck_id)
                        REFERENCES decks(deck_id)
                )
            """)
        else:
            column_names = {column["name"] for column in columns}

            if "guest_name" not in column_names:
                connection.execute("""
                    CREATE TABLE match_participants_new (
                        match_id INTEGER NOT NULL,
                        player_id TEXT,
                        deck_id INTEGER,
                        guest_name TEXT,
                        is_winner INTEGER NOT NULL DEFAULT 0,

                        CHECK (
                            (player_id IS NOT NULL AND deck_id IS NOT NULL
                             AND guest_name IS NULL)
                            OR
                            (player_id IS NULL AND deck_id IS NULL
                             AND guest_name IS NOT NULL)
                        ),

                        FOREIGN KEY (match_id)
                            REFERENCES matches(match_id) ON DELETE CASCADE,
                        FOREIGN KEY (player_id)
                            REFERENCES players(discord_id),
                        FOREIGN KEY (deck_id)
                            REFERENCES decks(deck_id)
                    )
                """)

                connection.execute("""
                    INSERT INTO match_participants_new (
                        match_id, player_id, deck_id, guest_name, is_winner
                    )
                    SELECT match_id, player_id, deck_id, NULL, is_winner
                    FROM match_participants
                """)

                connection.execute("DROP TABLE match_participants")
                connection.execute("""
                    ALTER TABLE match_participants_new
                    RENAME TO match_participants
                """)


def add_deck(discord_id, username, deck_name, commander):
    """Register a player's deck. Returns False if the name is already used."""
    with get_connection() as connection:
        connection.execute("""
            INSERT INTO players (discord_id, username)
            VALUES (?, ?)
            ON CONFLICT(discord_id)
            DO UPDATE SET username = excluded.username
        """, (str(discord_id), username))

        try:
            connection.execute("""
                INSERT INTO decks (owner_id, deck_name, commander)
                VALUES (?, ?, ?)
            """, (str(discord_id), deck_name, commander))
            return True
        except sqlite3.IntegrityError:
            return False

def get_player_decks(discord_id):
    """Return all decks registered to a player."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT deck_id, deck_name, commander
            FROM decks
            WHERE owner_id = ?
            ORDER BY deck_name COLLATE NOCASE
        """, (str(discord_id),)).fetchall()


def get_player_deck(discord_id, deck_name):
    """Return one specific deck belonging to a player."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT deck_id, deck_name, commander
            FROM decks
            WHERE owner_id = ? AND deck_name = ?
        """, (str(discord_id), deck_name)).fetchone()


def update_deck(
    discord_id,
    current_name,
    new_name=None,
    new_commander=None
):
    """Update a player's deck name and/or commander."""
    with get_connection() as connection:
        try:
            result = connection.execute("""
                UPDATE decks
                SET
                    deck_name = COALESCE(?, deck_name),
                    commander = COALESCE(?, commander)
                WHERE owner_id = ? AND deck_name = ?
            """, (
                new_name,
                new_commander,
                str(discord_id),
                current_name
            ))

            return result.rowcount > 0

        except sqlite3.IntegrityError:
            return False


def delete_deck(discord_id, deck_name):
    """Delete a deck belonging to a player."""
    with get_connection() as connection:
        try:
            result = connection.execute("""
                DELETE FROM decks
                WHERE owner_id = ? AND deck_name = ?
            """, (str(discord_id), deck_name))

            return result.rowcount > 0

        except sqlite3.IntegrityError:
            return False


def create_match(participants, notes=None):
    """
    Create a match.

    Each participant is a dictionary:
    Registered:
        {"player_id": "123", "deck_id": 1, "is_winner": False}

    Random:
        {"guest_name": "Random Player 1", "is_winner": True}
    """
    if len(participants) < 2:
        raise ValueError("A match requires at least two participants.")

    winners = sum(
        1 for participant in participants
        if participant["is_winner"]
    )

    if winners != 1:
        raise ValueError("A match must have exactly one winner.")

    with get_connection() as connection:
        cursor = connection.execute(
            "INSERT INTO matches (notes) VALUES (?)",
            (notes,)
        )

        match_id = cursor.lastrowid

        for participant in participants:
            if "guest_name" in participant:
                connection.execute("""
                    INSERT INTO match_participants (
                        match_id, guest_name, is_winner
                    )
                    VALUES (?, ?, ?)
                """, (
                    match_id,
                    participant["guest_name"],
                    int(participant["is_winner"])
                ))
            else:
                connection.execute("""
                    INSERT INTO match_participants (
                        match_id, player_id, deck_id, is_winner
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    match_id,
                    str(participant["player_id"]),
                    participant["deck_id"],
                    int(participant["is_winner"])
                ))

        return match_id


def get_match(match_id):
    """Retrieve a match and all its participants."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT
                mp.match_id,
                mp.player_id,
                p.username,
                mp.deck_id,
                d.deck_name,
                d.commander,
                mp.guest_name,
                mp.is_winner,
                m.played_at,
                m.notes
            FROM match_participants mp
            JOIN matches m ON m.match_id = mp.match_id
            LEFT JOIN players p ON p.discord_id = mp.player_id
            LEFT JOIN decks d ON d.deck_id = mp.deck_id
            WHERE mp.match_id = ?
        """, (match_id,)).fetchall()


def get_match_history(limit=10):
    """Retrieve the most recent matches."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT match_id, played_at, notes
            FROM matches
            ORDER BY match_id DESC
            LIMIT ?
        """, (limit,)).fetchall()



def create_match(participants, notes=None):
    """
    Create a match with 2-4 total participants.

    Registered participant:
        {
            "player_id": "123",
            "deck_id": 1,
            "is_winner": False
        }

    Anonymous participant:
        {
            "guest_name": "Random Player 1",
            "is_winner": True
        }
    """

    # Validate participant count.
    if len(participants) < 2:
        raise ValueError("A match requires at least two participants.")

    if len(participants) > 4:
        raise ValueError("A match cannot have more than four participants.")

    # Validate exactly one winner.
    winners = sum(
        1 for participant in participants
        if participant["is_winner"]
    )

    if winners != 1:
        raise ValueError("A match must have exactly one winner.")

    # Prevent the same registered player from participating twice.
    player_ids = [
        str(participant["player_id"])
        for participant in participants
        if "player_id" in participant
    ]

    if len(player_ids) != len(set(player_ids)):
        raise ValueError("A player can only participate once per match.")

    # Validate participant types and registered deck ownership.
    with get_connection() as connection:

        for participant in participants:
            if "guest_name" in participant:
                if not participant["guest_name"]:
                    raise ValueError("Anonymous players must have a name.")

                if "player_id" in participant or "deck_id" in participant:
                    raise ValueError("Invalid anonymous participant.")

            elif "player_id" in participant and "deck_id" in participant:
                deck = connection.execute("""
                    SELECT deck_id
                    FROM decks
                    WHERE deck_id = ? AND owner_id = ?
                """, (
                    participant["deck_id"],
                    str(participant["player_id"])
                )).fetchone()

                if deck is None:
                    raise ValueError(
                        "The selected deck does not belong to that player."
                    )

            else:
                raise ValueError("Invalid participant information.")

        # Create the match.
        cursor = connection.execute(
            "INSERT INTO matches (notes) VALUES (?)",
            (notes,)
        )

        match_id = cursor.lastrowid

        # Save all participants.
        for participant in participants:
            if "guest_name" in participant:
                connection.execute("""
                    INSERT INTO match_participants (
                        match_id, guest_name, is_winner
                    )
                    VALUES (?, ?, ?)
                """, (
                    match_id,
                    participant["guest_name"],
                    int(participant["is_winner"])
                ))

            else:
                connection.execute("""
                    INSERT INTO match_participants (
                        match_id, player_id, deck_id, is_winner
                    )
                    VALUES (?, ?, ?, ?)
                """, (
                    match_id,
                    str(participant["player_id"]),
                    participant["deck_id"],
                    int(participant["is_winner"])
                ))

        return match_id


def get_match(match_id):
    """Retrieve a match and its participants."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT
                mp.match_id,
                mp.player_id,
                p.username,
                mp.deck_id,
                d.deck_name,
                d.commander,
                mp.guest_name,
                mp.is_winner,
                m.played_at,
                m.notes
            FROM match_participants mp
            JOIN matches m ON m.match_id = mp.match_id
            LEFT JOIN players p ON p.discord_id = mp.player_id
            LEFT JOIN decks d ON d.deck_id = mp.deck_id
            WHERE mp.match_id = ?
        """, (match_id,)).fetchall()


def get_match_history(limit=10):
    """Retrieve the most recent matches."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT match_id, played_at, notes
            FROM matches
            ORDER BY match_id DESC
            LIMIT ?
        """, (limit,)).fetchall()


def get_registered_players():
    """Return all registered players."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT discord_id, username
            FROM players
            ORDER BY username COLLATE NOCASE
        """).fetchall()


def get_player_deck_by_id(discord_id, deck_id):
    """Retrieve a specific deck belonging to a player."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT deck_id, deck_name, commander
            FROM decks
            WHERE owner_id = ? AND deck_id = ?
        """, (str(discord_id), deck_id)).fetchone()


def get_player_stats(discord_id):
    """Get match statistics for a registered player."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT
                p.discord_id,
                p.username,
                COUNT(mp.match_id) AS games_played,
                COALESCE(SUM(mp.is_winner), 0) AS wins,
                COUNT(mp.match_id) -
                    COALESCE(SUM(mp.is_winner), 0) AS losses
            FROM players p
            LEFT JOIN match_participants mp
                ON mp.player_id = p.discord_id
            WHERE p.discord_id = ?
            GROUP BY p.discord_id, p.username
        """, (str(discord_id),)).fetchone()


def get_deck_stats(discord_id, deck_id):
    """Get match statistics for one of a player's decks."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT
                d.deck_id,
                d.deck_name,
                d.commander,
                COUNT(mp.match_id) AS games_played,
                COALESCE(SUM(mp.is_winner), 0) AS wins,
                COUNT(mp.match_id) -
                    COALESCE(SUM(mp.is_winner), 0) AS losses
            FROM decks d
            LEFT JOIN match_participants mp
                ON mp.deck_id = d.deck_id
            WHERE d.owner_id = ?
              AND d.deck_id = ?
            GROUP BY d.deck_id, d.deck_name, d.commander
        """, (str(discord_id), deck_id)).fetchone()



def get_player_leaderboard(limit=10):
    """Get registered players ranked by total wins."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT
                p.discord_id,
                p.username,
                COALESCE(stats.games_played, 0) AS games_played,
                COALESCE(stats.wins, 0) AS wins,
                COALESCE(stats.games_played, 0) -
                    COALESCE(stats.wins, 0) AS losses
            FROM players p
            INNER JOIN (
                SELECT DISTINCT owner_id
                FROM decks
            ) d ON d.owner_id = p.discord_id
            LEFT JOIN (
                SELECT
                    player_id,
                    COUNT(*) AS games_played,
                    SUM(is_winner) AS wins
                FROM match_participants
                WHERE player_id IS NOT NULL
                GROUP BY player_id
            ) stats ON stats.player_id = p.discord_id
            ORDER BY
                wins DESC,
                CASE
                    WHEN games_played = 0 THEN 0
                    ELSE CAST(wins AS REAL) / games_played
                END DESC,
                games_played DESC,
                p.username COLLATE NOCASE
            LIMIT ?
        """, (limit,)).fetchall()


def get_registered_players_with_decks():
    """Return registered players who have at least one deck."""
    with get_connection() as connection:
        return connection.execute("""
            SELECT DISTINCT p.discord_id, p.username
            FROM players p
            INNER JOIN decks d
                ON d.owner_id = p.discord_id
            ORDER BY p.username COLLATE NOCASE
        """).fetchall()
