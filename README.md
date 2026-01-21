# Maxwell Python

Cross-platform floating Maxwell that monitors Claude Code sessions.

## Features

- Floating animated Maxwell GIF that stays on top of all windows
- Draggable window with hover controls (resize, settings, close)
- Monitors local Claude Code sessions for pending tool approvals
- Monitors remote SSH servers for Claude sessions
- Speech bubbles showing current operations
- Finished session notifications
- Bouncing animation when Claude is waiting for approval

## Installation

### Linux (Ubuntu/Debian)

```bash
sudo apt install python3-pyqt6
pip install -r requirements.txt
```

### Linux (Fedora)

```bash
sudo dnf install python3-qt6
pip install -r requirements.txt
```

### Windows

```bash
pip install -r requirements.txt
```

### macOS

```bash
pip install -r requirements.txt
```

## Usage

```bash
python maxwell.py
```

Or make it executable:

```bash
chmod +x maxwell.py
./maxwell.py
```

## Controls

- **Drag**: Click and drag Maxwell to move
- **Click**: Single click triggers a small jump
- **Hover**: Shows control buttons
  - ⚙️ Settings - Configure remote SSH servers
  - − Shrink
  - + Grow
  - ✕ Close

## Claude Hook Setup

For Maxwell to detect Claude operations, you need to set up a Claude hook.

Create `~/.claude/settings.json` (or add to existing):

```json
{
  "hooks": {
    "PreToolUse": [
      {
        "matcher": "Bash|Edit|Write|Read|Task",
        "hooks": [
          {
            "type": "command",
            "command": "mkdir -p /tmp/maxwell_claude && echo '{\"tool\":\"$CLAUDE_TOOL_NAME\",\"cmd\":\"$CLAUDE_TOOL_INPUT\",\"cwd\":\"$PWD\",\"time\":'$(date +%s)',\"session\":\"$CLAUDE_SESSION_ID\"}' > /tmp/maxwell_claude/$CLAUDE_SESSION_ID.json"
          }
        ]
      }
    ],
    "PostToolUse": [
      {
        "matcher": ".*",
        "hooks": [
          {
            "type": "command",
            "command": "rm -f /tmp/maxwell_claude/$CLAUDE_SESSION_ID.json 2>/dev/null || true"
          }
        ]
      }
    ]
  }
}
```

For Windows, use `%TEMP%\maxwell_claude` instead of `/tmp/maxwell_claude`.

## Remote Servers

Click the ⚙️ button to configure remote SSH servers. Maxwell will SSH into enabled servers every 2 seconds to check for pending Claude operations.

## Configuration

Settings are stored in:
- Linux/macOS: `~/.maxwell/`
- Windows: `%APPDATA%/.maxwell/`

Files:
- `config.json` - Remote server configurations
- `settings.json` - Window position and scale
