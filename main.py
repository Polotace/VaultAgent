"""VaultAgent — backward-compat entry point. Use vault-agent-server instead."""
from vaultagent.cli.server import main

if __name__ == "__main__":
    raise SystemExit(main())
