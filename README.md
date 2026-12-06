
# Wavelog Award Sync

An open-source synchronisation and award-management service for Wavelog.

## Planned integrations

- Wavelog ADIF retrieval
- WWFF / VKFF
- POTA
- SOTA
- On The Air API

## Design goals

- Reliable ADIF parsing and reconciliation
- Duplicate submission prevention
- Independent tracking for each award
- Separate activator and hunter workflows
- Manual ADIF exports where required
- Automated POTA submission
- Web dashboard
- No modifications to Wavelog core files

## Development status

Early development. Initial milestone is read-only
Wavelog retrieval, ADIF parsing and local reconciliation.

## Development setup

Requires Python 3.11 or newer.

```powershell
python -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -e ".[dev]"
pytest
```

## Security

Never commit API keys, credentials, databases or live configuration files.
