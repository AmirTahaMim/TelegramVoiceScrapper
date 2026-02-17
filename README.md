# Telegram Voice Scraper

A production-ready, async Python tool for bulk downloading voice messages from Telegram channels with automatic resume support.

Built with [Telethon](https://github.com/LonamiWebs/Telethon) for efficient MTProto operations on channels with 100k+ messages.

---

## Table of Contents

- [Features](#features)
- [Requirements](#requirements)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [How Resume Works](#how-resume-works)
- [Architecture](#architecture)
- [Project Structure](#project-structure)
- [Error Handling](#error-handling)
- [Performance](#performance)
- [Limitations](#limitations)
- [Security Considerations](#security-considerations)
- [Future Improvements](#future-improvements)
- [License](#license)

---

## Features

- **Voice-only filtering** — Downloads only voice notes, excludes audio files and video notes
- **Automatic resume** — Scans existing files and continues from where it stopped
- **Restart-safe** — Session persistence allows reconnection without re-authentication
- **Chronological ordering** — Downloads oldest messages first (`reverse=True`)
- **FloodWait handling** — Automatic backoff when Telegram rate-limits requests
- **Atomic downloads** — Uses temp files to prevent corruption on interruption
- **Memory efficient** — Generator-based pagination, O(1) memory regardless of channel size
- **Cross-platform filenames** — Uses underscores/hyphens instead of colons
- **Dual logging** — Console output and persistent log file
- **Private channel support** — Works with any channel you have access to

---

## Requirements

- Python 3.9+
- Telegram API credentials ([obtain here](https://my.telegram.org/apps))
- Access to the target channel (member or subscriber)

---

## Installation

```bash
# Clone the repository
git clone https://github.com/yourusername/TelegramVoiceScrapper.git
cd TelegramVoiceScrapper

# Create virtual environment (recommended)
python -m venv venv
source venv/bin/activate  # Linux/macOS
# or
venv\Scripts\activate     # Windows

# Install dependencies
pip install -r requirements.txt
```

### Dependencies

| Package | Purpose |
|---------|---------|
| `telethon>=1.36.0` | Telegram MTProto client |
| `python-dotenv>=1.0.0` | Environment variable management |
| `cryptg>=0.4.0` | Optional: faster cryptography operations |

---

## Configuration

### 1. Environment Variables

Copy the example file and add your credentials:

```bash
cp .env.example .env
```

Edit `.env`:

```env
# Required
API_ID=12345678
API_HASH=your_32_character_api_hash_here

# Optional
SESSION_NAME=voice_scraper_session
MAX_RETRIES=3
RETRY_DELAY_BASE=2.0
```

| Variable | Required | Default | Description |
|----------|----------|---------|-------------|
| `API_ID` | Yes | — | Telegram API ID from my.telegram.org |
| `API_HASH` | Yes | — | Telegram API Hash (32 characters) |
| `SESSION_NAME` | No | `voice_scraper_session` | Session file name for persistence |
| `MAX_RETRIES` | No | `3` | Download retry attempts per file |
| `RETRY_DELAY_BASE` | No | `2.0` | Base delay for exponential backoff |

### 2. Script Variables

Edit `voice_scraper.py` (lines 51-54):

```python
# Set your target channel ID here
CHANNEL_ID: int = -1001234567890  # <-- CHANGE THIS

# Download directory for voice messages
DOWNLOAD_DIR: str = "voice_messages"  # <-- CHANGE THIS IF NEEDED
```

**Finding your channel ID:**
- Forward a message from the channel to [@userinfobot](https://t.me/userinfobot)
- Or use [this method](https://gist.github.com/mraaroncruz/e76d19f7d61d59419002db54030ebe35)
- Supergroups/channels typically have IDs like `-1001234567890`

---

## Usage

```bash
python voice_scraper.py
```

### First Run

On first execution, Telethon will prompt for authentication:

```
Please enter your phone number: +1234567890
Please enter the code you received: 12345
```

A session file (`voice_scraper_session.session`) is created for future runs.

### Output

Voice messages are saved to the configured directory with this naming format:

```
{message_id}_{YYYY-MM-DD}_{HH-MM-SS}.ogg
```

Example: `12345_2024-01-25_14-32-18.ogg`

### Console Output

```
2024-01-25 14:30:00 | INFO     | Download directory: /path/to/voice_messages
2024-01-25 14:30:00 | INFO     | Found 150 existing voice messages, will resume
2024-01-25 14:30:01 | INFO     | Connected as: John (@johndoe)
2024-01-25 14:30:01 | INFO     | Starting scrape of channel: -1001234567890
2024-01-25 14:30:02 | INFO     | Channel resolved: My Voice Channel
2024-01-25 14:30:03 | INFO     | Downloading: ID=12346, Date=2024-01-25 14:32:18
2024-01-25 14:30:04 | INFO     | Saved: 12346_2024-01-25_14-32-18.ogg
```

### Graceful Shutdown

Press `Ctrl+C` to stop. The script handles interruption gracefully and can resume on next run.

---

## How Resume Works

The scraper implements restart-safe resume through filesystem scanning:

1. **On startup**, `FileManager.scan_existing_files()` reads the download directory
2. **Extracts message IDs** from filenames using regex pattern matching
3. **Validates integrity** by checking file size (minimum 100 bytes)
4. **Corrupted files** (too small) are automatically deleted and re-queued
5. **During iteration**, each message ID is checked against the downloaded set
6. **Already downloaded** messages are skipped with O(1) lookup

This approach requires no database and survives script restarts, system reboots, or crashes.

---

## Architecture

```
┌─────────────────────────────────────────────────────────────┐
│                        main()                                │
│                    Entry point, async                        │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    VoiceScraper                              │
│  - Telegram client management                                │
│  - Message iteration (generator-based)                       │
│  - Voice message filtering                                   │
│  - Download orchestration                                    │
└─────────────────────────┬───────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                    FileManager                               │
│  - Resume support (scan existing files)                      │
│  - Atomic downloads (temp file → rename)                     │
│  - Filename generation                                       │
│  - Integrity verification                                    │
└─────────────────────────────────────────────────────────────┘
                          │
┌─────────────────────────▼───────────────────────────────────┐
│                 Config / ScrapeStats                         │
│  - Environment loading                                       │
│  - Statistics tracking                                       │
└─────────────────────────────────────────────────────────────┘
```

### Concurrency Model

- **Single-threaded async** using `asyncio`
- **Sequential downloads** to avoid rate limits
- **Generator-based iteration** via `iter_messages()` — never loads all messages into memory
- **1-second delay** between message batches (`wait_time=1`)

### Why Telethon?

| Feature | Telethon |
|---------|----------|
| `iter_messages(reverse=True)` | Optimized for chronological iteration |
| Pagination | Generator-based, O(1) memory |
| FloodWait | Native exception with exact wait time |
| Large channels | Battle-tested for 100k+ messages |
| MTProto | Direct protocol, no HTTP overhead |

---

## Project Structure

```
TelegramVoiceScrapper/
├── voice_scraper.py      # Main script (all logic)
├── requirements.txt      # Python dependencies
├── .env.example          # Environment template
├── .gitignore            # Git ignore rules
├── README.md             # This file
├── CONTRIBUTING.md       # Contribution guidelines
└── voice_messages/       # Default download directory (created automatically)
```

---

## Error Handling

| Error | Handling |
|-------|----------|
| `FloodWaitError` | Automatic sleep for the required duration, then retry |
| `FileReferenceExpiredError` | Skip message, will retry on next run |
| `ChannelPrivateError` | Log error and exit gracefully |
| `ChannelInvalidError` | Log error and exit gracefully |
| Download failure | Exponential backoff (`2^attempt` seconds), max 3 retries |
| Corrupted download | File deleted, will re-download on next run |
| `KeyboardInterrupt` | Graceful shutdown, progress preserved |

---

## Performance

### Memory Usage

- **Constant O(1)** regardless of channel size
- No message list in memory — uses async generators
- Downloaded IDs stored in `set()` for O(1) lookup

### Tested Scale

- Designed for channels with 100k+ messages
- Progress logged every 1,000 messages scanned

### Optimization Tips

1. Install `cryptg` for faster encryption: `pip install cryptg`
2. Use SSD storage for download directory
3. Stable internet connection reduces retry overhead

---

## Limitations

- **Sequential downloads only** — no concurrent file downloads (intentional, to avoid rate limits)
- **Voice messages only** — does not download audio files, video notes, or other media
- **No message text** — only downloads the voice file, not associated text
- **Single channel** — processes one channel per run (edit `CHANNEL_ID` to change)
- **No date filtering** — downloads all voice messages (oldest to newest)
- **OGG format only** — Telegram voice messages are always OGG/Opus

---

## Security Considerations

### Credentials

- **Never commit `.env`** — it's in `.gitignore`
- Store `API_ID` and `API_HASH` securely
- Session files (`.session`) contain authentication tokens — treat as secrets

### Session Files

- `*.session` files allow access to your Telegram account
- Do not share or commit them
- Delete session files to force re-authentication

### Channel Access

- The script can only access channels you're a member of
- Private channel access requires proper permissions
- Respects Telegram's access control

---

## Future Improvements

Potential enhancements based on current architecture:

- [ ] CLI argument support (`--channel-id`, `--output-dir`)
- [ ] Date range filtering (`--from-date`, `--to-date`)
- [ ] Progress bar with `tqdm`
- [ ] Docker container support
- [ ] Multiple channel support (config file)
- [ ] Export metadata to JSON/CSV
- [ ] Unit and integration tests
- [ ] CI/CD pipeline
- [ ] Concurrent downloads with semaphore (careful with rate limits)

---

## License

MIT License — see source file header.

---

## Acknowledgments

- [Telethon](https://github.com/LonamiWebs/Telethon) — Telegram MTProto library
- [python-dotenv](https://github.com/theskumar/python-dotenv) — Environment management
