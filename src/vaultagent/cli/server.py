"""vault-agent-server entry point."""
import argparse
import uvicorn
from vaultagent.config import load_config, _expand_path
from vaultagent.logging_config import setup_logging


def run_server():
    parser = argparse.ArgumentParser(description="VaultAgent Server")
    parser.add_argument("--vault", help="Path to Obsidian Vault")
    parser.add_argument("--port", type=int, help="Server port")
    parser.add_argument("--host", help="Server host")
    parser.add_argument("--debug", action="store_true", help="Enable debug logging")
    parser.add_argument("--install", action="store_true", help="Install as Windows service")
    parser.add_argument("--uninstall", action="store_true", help="Remove Windows service")
    args = parser.parse_args()

    cli_overrides = {
        "vault_path": args.vault,
        "server_port": args.port,
        "server_host": args.host,
    }

    config = load_config(cli_overrides=cli_overrides)

    if args.install:
        try:
            from vaultagent.service import install_service
            install_service()
        except ImportError:
            print("Error: pywin32 is required. Install with: pip install vaultagent[win-service]")
        return 0
    if args.uninstall:
        try:
            from vaultagent.service import uninstall_service
            uninstall_service()
        except ImportError:
            print("Error: pywin32 is required. Install with: pip install vaultagent[win-service]")
        return 0

    log_level = "debug" if args.debug else config.log_level
    setup_logging(_expand_path(config.log_dir), log_level)

    if not config.vault_path:
        print("Error: VAULT_PATH is required. Set it in .env or via --vault")
        return 1

    from vaultagent.server import create_app
    app = create_app(config)

    uvicorn.run(app, host=config.server_host, port=config.server_port, log_level="info")
    return 0


def main():
    return run_server()


if __name__ == "__main__":
    raise SystemExit(main())
