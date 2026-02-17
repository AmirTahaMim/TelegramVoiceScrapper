#!/usr/bin/env python3
"""
Telegram Voice Message Scraper

A production-ready script for downloading voice messages from Telegram channels.

Library Choice: Telethon (over Pyrogram)
Justification:
- iter_messages() with reverse=True is highly optimized for chronological iteration
- Built-in pagination that never loads all messages into memory (uses generators)
- Superior FloodWait handling with automatic retry logic
- More mature codebase with better edge-case handling for large channels
- Native async architecture with efficient event loop integration
- Better memory efficiency for 100k+ message channels

Author: Voice Scraper
License: MIT
"""

from __future__ import annotations

import asyncio
import logging
import os
import re
import sys
from dataclasses import dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import TYPE_CHECKING, Optional

from dotenv import load_dotenv
from telethon import TelegramClient
from telethon.errors import (
    ChannelInvalidError,
    ChannelPrivateError,
    FloodWaitError,
    FileReferenceExpiredError,
)
from telethon.tl.types import DocumentAttributeAudio

if TYPE_CHECKING:
    from telethon.tl.types import Message

# =============================================================================
# LOGGING CONFIGURATION
# =============================================================================

def setup_logging(log_file: str = "voice_scraper.log") -> logging.Logger:
    """
    Configure logging with both console and file handlers.

    Args:
        log_file: Path to the log file.

    Returns:
        Configured logger instance.
    """
    logger = logging.getLogger("voice_scraper")
    logger.setLevel(logging.INFO)

    # Prevent duplicate handlers on re-import
    if logger.handlers:
        return logger

    formatter = logging.Formatter(
        "%(asctime)s | %(levelname)-8s | %(message)s",
        datefmt="%Y-%m-%d %H:%M:%S"
    )

    # Console handler
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(formatter)

    # File handler
    file_handler = logging.FileHandler(log_file, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(formatter)

    logger.addHandler(console_handler)
    logger.addHandler(file_handler)

    return logger


logger = setup_logging()


# =============================================================================
# CONFIGURATION
# =============================================================================

@dataclass
class Config:
    """
    Configuration container loaded from environment variables.

    Attributes:
        api_id: Telegram API ID from my.telegram.org
        api_hash: Telegram API Hash from my.telegram.org
        session_name: Name for the session file (enables restart-safety)
        download_dir: Directory to save voice messages
        max_retries: Maximum download retry attempts per file
        retry_delay_base: Base delay for exponential backoff (seconds)
    """
    api_id: int
    api_hash: str
    session_name: str = "voice_scraper_session"
    download_dir: Path = field(default_factory=lambda: Path("voice_messages"))
    max_retries: int = 3
    retry_delay_base: float = 2.0

    @classmethod
    def from_env(cls) -> Config:
        """
        Load configuration from environment variables.

        Raises:
            ValueError: If required environment variables are missing.

        Returns:
            Populated Config instance.
        """
        load_dotenv()

        api_id_str = os.getenv("API_ID", "")
        api_hash = os.getenv("API_HASH", "")

        if not api_id_str or not api_hash:
            raise ValueError(
                "API_ID and API_HASH must be set in .env file or environment.\n"
                "Get them from https://my.telegram.org/apps"
            )

        try:
            api_id = int(api_id_str)
        except ValueError:
            raise ValueError("API_ID must be a valid integer")

        if len(api_hash) != 32:
            raise ValueError("API_HASH must be exactly 32 characters")

        return cls(
            api_id=api_id,
            api_hash=api_hash,
            session_name=os.getenv("SESSION_NAME", "voice_scraper_session"),
            download_dir=Path(os.getenv("DOWNLOAD_DIR", "voice_messages")),
            max_retries=int(os.getenv("MAX_RETRIES", "3")),
            retry_delay_base=float(os.getenv("RETRY_DELAY_BASE", "2.0")),
        )


# =============================================================================
# FILE MANAGEMENT
# =============================================================================

class FileManager:
    """
    Handles file operations, download tracking, and resume support.

    Responsible for:
    - Scanning existing downloads to enable resume
    - Generating filenames in the required format
    - Verifying download integrity
    - Atomic file operations to prevent corruption
    """

    # Pattern: messageid-YYYY-MM-DD-HH:MM:SS.ogg
    # Note: Colons in filenames may cause issues on Windows
    FILENAME_PATTERN = re.compile(
        r"^(\d+)-(\d{4})-(\d{2})-(\d{2})-(\d{2}):(\d{2}):(\d{2})\.ogg$"
    )

    # Minimum valid OGG file size (header + minimal data)
    MIN_VALID_SIZE = 100

    def __init__(self, download_dir: Path) -> None:
        """
        Initialize the file manager.

        Args:
            download_dir: Directory for downloaded voice messages.
        """
        self.download_dir = download_dir
        self._downloaded_ids: set[int] = set()

    def ensure_directory(self) -> None:
        """Create download directory if it doesn't exist."""
        self.download_dir.mkdir(parents=True, exist_ok=True)
        logger.info(f"Download directory: {self.download_dir.resolve()}")

    def scan_existing_files(self) -> set[int]:
        """
        Scan directory for existing downloads and extract message IDs.

        This enables restart-safety by detecting already downloaded files
        and resuming from where we left off.

        Returns:
            Set of message IDs that have already been downloaded.
        """
        self._downloaded_ids.clear()

        if not self.download_dir.exists():
            logger.info("Download directory doesn't exist yet, starting fresh")
            return self._downloaded_ids

        for file_path in self.download_dir.iterdir():
            if not file_path.is_file():
                continue

            match = self.FILENAME_PATTERN.match(file_path.name)
            if match:
                message_id = int(match.group(1))
                # Verify file isn't corrupted (non-zero size)
                if file_path.stat().st_size >= self.MIN_VALID_SIZE:
                    self._downloaded_ids.add(message_id)
                else:
                    logger.warning(
                        f"Found corrupted file (too small): {file_path.name}, "
                        "will re-download"
                    )
                    file_path.unlink()

        count = len(self._downloaded_ids)
        if count > 0:
            logger.info(f"Found {count} existing voice messages, will resume")
        else:
            logger.info("No existing downloads found, starting fresh")

        return self._downloaded_ids

    def is_downloaded(self, message_id: int) -> bool:
        """
        Check if a message has already been downloaded.

        Args:
            message_id: Telegram message ID to check.

        Returns:
            True if already downloaded, False otherwise.
        """
        return message_id in self._downloaded_ids

    def generate_filename(self, message_id: int, date: datetime) -> str:
        """
        Generate filename in the required format.

        Format: messageid-YYYY-MM-DD-HH:MM:SS.ogg
        Example: 12345-2024-01-25-14:32:18.ogg

        Args:
            message_id: Telegram message ID.
            date: Message datetime.

        Returns:
            Formatted filename string.
        """
        return f"{message_id}-{date.strftime('%Y-%m-%d-%H:%M:%S')}.ogg"

    def get_filepath(self, message_id: int, date: datetime) -> Path:
        """
        Get full file path for a voice message.

        Args:
            message_id: Telegram message ID.
            date: Message datetime.

        Returns:
            Complete Path object for the file.
        """
        return self.download_dir / self.generate_filename(message_id, date)

    def get_temp_filepath(self, filepath: Path) -> Path:
        """
        Get temporary file path for atomic downloads.

        Args:
            filepath: Target file path.

        Returns:
            Temporary file path with .tmp extension.
        """
        return filepath.with_suffix(".tmp")

    def mark_downloaded(self, message_id: int) -> None:
        """
        Mark a message as successfully downloaded.

        Args:
            message_id: Telegram message ID that was downloaded.
        """
        self._downloaded_ids.add(message_id)

    def verify_download(self, filepath: Path) -> bool:
        """
        Verify that a downloaded file is valid.

        Checks:
        - File exists
        - File size is above minimum threshold

        Args:
            filepath: Path to verify.

        Returns:
            True if file appears valid, False otherwise.
        """
        if not filepath.exists():
            return False
        return filepath.stat().st_size >= self.MIN_VALID_SIZE

    def atomic_move(self, src: Path, dst: Path) -> bool:
        """
        Atomically move a file from src to dst.

        Uses rename for atomic operation on same filesystem.

        Args:
            src: Source file path.
            dst: Destination file path.

        Returns:
            True if successful, False otherwise.
        """
        try:
            src.rename(dst)
            return True
        except OSError as e:
            logger.error(f"Failed to move {src} to {dst}: {e}")
            return False

    def cleanup_temp(self, temp_path: Path) -> None:
        """
        Clean up temporary file if it exists.

        Args:
            temp_path: Temporary file path to remove.
        """
        try:
            temp_path.unlink(missing_ok=True)
        except OSError:
            pass


# =============================================================================
# SCRAPER STATISTICS
# =============================================================================

@dataclass
class ScrapeStats:
    """Statistics tracking for the scraping operation."""
    total_messages: int = 0
    voice_messages: int = 0
    downloaded: int = 0
    skipped: int = 0
    errors: int = 0

    def log_progress(self, interval: int = 1000) -> None:
        """Log progress at regular intervals."""
        if self.total_messages > 0 and self.total_messages % interval == 0:
            logger.info(
                f"Progress: {self.total_messages:,} messages scanned, "
                f"{self.voice_messages:,} voice found, "
                f"{self.downloaded:,} downloaded"
            )

    def log_final(self) -> None:
        """Log final statistics summary."""
        logger.info("=" * 60)
        logger.info("SCRAPING COMPLETED")
        logger.info("=" * 60)
        logger.info(f"Total messages scanned:  {self.total_messages:,}")
        logger.info(f"Voice messages found:    {self.voice_messages:,}")
        logger.info(f"Successfully downloaded: {self.downloaded:,}")
        logger.info(f"Skipped (existing):      {self.skipped:,}")
        logger.info(f"Errors:                  {self.errors:,}")
        logger.info("=" * 60)


# =============================================================================
# VOICE MESSAGE SCRAPER
# =============================================================================

class VoiceScraper:
    """
    Main scraper class for downloading voice messages from Telegram channels.

    Features:
    - Restart-safe with automatic resume
    - FloodWait handling with automatic backoff
    - Atomic downloads to prevent corruption
    - Memory-efficient pagination
    - Chronological ordering (oldest first)
    """

    def __init__(self, config: Config) -> None:
        """
        Initialize the scraper.

        Args:
            config: Configuration instance.
        """
        self.config = config
        self.client: Optional[TelegramClient] = None
        self.file_manager = FileManager(config.download_dir)
        self.stats = ScrapeStats()

    async def connect(self) -> None:
        """
        Initialize and connect the Telegram client.

        Creates a session file for restart-safety.
        """
        self.client = TelegramClient(
            self.config.session_name,
            self.config.api_id,
            self.config.api_hash,
            # Optimize connection settings for bulk downloads
            connection_retries=5,
            auto_reconnect=True,
        )

        await self.client.start()

        me = await self.client.get_me()
        logger.info(f"Connected as: {me.first_name} (@{me.username or 'N/A'})")

    async def disconnect(self) -> None:
        """Disconnect the Telegram client gracefully."""
        if self.client and self.client.is_connected():
            await self.client.disconnect()
            logger.info("Disconnected from Telegram")

    @staticmethod
    def is_voice_message(message: Message) -> bool:
        """
        Determine if a message is a voice message (not audio file).

        Voice messages in Telegram have:
        - message.voice attribute set (Telethon shortcut)
        - DocumentAttributeAudio with voice=True

        This explicitly excludes:
        - Regular audio files (music, podcasts)
        - Video notes (round videos)

        Args:
            message: Telegram message to check.

        Returns:
            True if message is a voice note, False otherwise.
        """
        # Primary check via Telethon's voice shortcut
        if not message.voice:
            return False

        # Double-check via document attributes for accuracy
        if message.document and message.document.attributes:
            for attr in message.document.attributes:
                if isinstance(attr, DocumentAttributeAudio):
                    return bool(attr.voice)

        # Fallback: trust message.voice if no attributes found
        return True

    async def download_voice_message(
        self,
        message: Message,
        filepath: Path,
    ) -> bool:
        """
        Download a voice message with retry logic and integrity verification.

        Uses atomic download pattern:
        1. Download to temporary file
        2. Verify integrity
        3. Atomically rename to final path

        Args:
            message: Telegram message containing voice.
            filepath: Target file path.

        Returns:
            True if download successful, False otherwise.
        """
        temp_path = self.file_manager.get_temp_filepath(filepath)

        for attempt in range(1, self.config.max_retries + 1):
            try:
                # Clean up any previous failed attempt
                self.file_manager.cleanup_temp(temp_path)

                # Download to temporary file
                await self.client.download_media(
                    message,
                    file=str(temp_path),
                )

                # Verify download integrity
                if not self.file_manager.verify_download(temp_path):
                    logger.warning(
                        f"Download verification failed for message {message.id} "
                        f"(attempt {attempt}/{self.config.max_retries})"
                    )
                    self.file_manager.cleanup_temp(temp_path)
                    continue

                # Atomic rename to final destination
                if self.file_manager.atomic_move(temp_path, filepath):
                    return True

            except FloodWaitError as e:
                wait_time = e.seconds
                logger.warning(
                    f"FloodWait: sleeping {wait_time}s "
                    f"(attempt {attempt}/{self.config.max_retries})"
                )
                await asyncio.sleep(wait_time)

            except FileReferenceExpiredError:
                # File reference expired, need to refetch message
                logger.warning(
                    f"File reference expired for message {message.id}, "
                    "skipping (will retry on next run)"
                )
                self.file_manager.cleanup_temp(temp_path)
                return False

            except Exception as e:
                delay = self.config.retry_delay_base ** attempt
                logger.error(
                    f"Download error for message {message.id}: {e} "
                    f"(attempt {attempt}/{self.config.max_retries}, "
                    f"retry in {delay:.1f}s)"
                )
                await asyncio.sleep(delay)

        # Clean up on final failure
        self.file_manager.cleanup_temp(temp_path)
        return False

    async def scrape_channel(self, channel_id: int) -> None:
        """
        Scrape all voice messages from a channel.

        Features:
        - Automatic resume from last downloaded message
        - Memory-efficient pagination (never loads all messages)
        - Chronological order (oldest to newest)
        - FloodWait handling

        Args:
            channel_id: Numeric Telegram channel ID (can be negative).
        """
        # Prepare download directory and scan for existing files
        self.file_manager.ensure_directory()
        self.file_manager.scan_existing_files()

        logger.info(f"Starting scrape of channel: {channel_id}")

        # Validate channel access
        try:
            channel = await self.client.get_entity(channel_id)
            channel_title = getattr(channel, "title", str(channel_id))
            logger.info(f"Channel resolved: {channel_title}")
        except ChannelPrivateError:
            logger.error(
                "Cannot access channel: it's private and you don't have access"
            )
            return
        except ChannelInvalidError:
            logger.error("Invalid channel ID provided")
            return
        except ValueError as e:
            logger.error(f"Failed to resolve channel: {e}")
            return
        except Exception as e:
            logger.error(f"Unexpected error accessing channel: {e}")
            return

        # Iterate messages in chronological order (oldest first)
        # reverse=True is critical for proper ordering
        # limit=None processes all messages with efficient pagination
        try:
            async for message in self.client.iter_messages(
                channel,
                reverse=True,  # Oldest first (chronological)
                limit=None,    # All messages
                wait_time=1,   # Small delay between batches to avoid rate limits
            ):
                await self._process_message(message)
                self.stats.log_progress()

        except FloodWaitError as e:
            logger.error(
                f"FloodWait during iteration: {e.seconds}s. "
                "Run script again to resume."
            )
            await asyncio.sleep(e.seconds)
        except Exception as e:
            logger.error(f"Error during message iteration: {e}")

        self.stats.log_final()

    async def _process_message(self, message: Message) -> None:
        """
        Process a single message.

        Args:
            message: Telegram message to process.
        """
        self.stats.total_messages += 1

        # Skip deleted messages or messages without required attributes
        if message is None:
            return

        # Skip messages without date (shouldn't happen, but safety check)
        if message.date is None:
            logger.debug(f"Skipping message {message.id}: no date")
            return

        # Filter for voice messages only
        if not self.is_voice_message(message):
            return

        self.stats.voice_messages += 1

        # Resume support: skip already downloaded
        if self.file_manager.is_downloaded(message.id):
            self.stats.skipped += 1
            return

        # Generate target filepath
        filepath = self.file_manager.get_filepath(message.id, message.date)

        # Download with progress logging
        logger.info(
            f"Downloading: ID={message.id}, "
            f"Date={message.date.strftime('%Y-%m-%d %H:%M:%S')}"
        )

        success = await self.download_voice_message(message, filepath)

        if success:
            self.file_manager.mark_downloaded(message.id)
            self.stats.downloaded += 1
            logger.info(f"Saved: {filepath.name}")
        else:
            self.stats.errors += 1
            logger.error(f"Failed to download message {message.id}")


# =============================================================================
# MAIN ENTRY POINT
# =============================================================================

async def main(channel_id: int) -> int:
    """
    Main entry point for the voice scraper.

    Args:
        channel_id: Numeric Telegram channel ID.

    Returns:
        Exit code (0 for success, 1 for failure).
    """
    try:
        config = Config.from_env()
    except ValueError as e:
        logger.error(f"Configuration error: {e}")
        return 1

    scraper = VoiceScraper(config)

    try:
        await scraper.connect()
        await scraper.scrape_channel(channel_id)
        return 0
    except KeyboardInterrupt:
        logger.info("Interrupted by user, shutting down gracefully...")
        return 0
    except Exception as e:
        logger.exception(f"Fatal error: {e}")
        return 1
    finally:
        await scraper.disconnect()


def cli() -> None:
    """Command-line interface entry point."""
    if len(sys.argv) != 2:
        print("Telegram Voice Message Scraper")
        print()
        print("Usage: python voice_scraper.py <channel_id>")
        print()
        print("Arguments:")
        print("  channel_id    Numeric Telegram channel ID")
        print("                Example: -1001234567890")
        print()
        print("Environment variables (or .env file):")
        print("  API_ID        Telegram API ID (required)")
        print("  API_HASH      Telegram API Hash (required)")
        print("  SESSION_NAME  Session name (default: voice_scraper_session)")
        print("  DOWNLOAD_DIR  Download directory (default: voice_messages)")
        print()
        print("Get API credentials at: https://my.telegram.org/apps")
        sys.exit(1)

    try:
        channel_id = int(sys.argv[1])
    except ValueError:
        logger.error("Channel ID must be a numeric value (e.g., -1001234567890)")
        sys.exit(1)

    exit_code = asyncio.run(main(channel_id))
    sys.exit(exit_code)


if __name__ == "__main__":
    cli()
