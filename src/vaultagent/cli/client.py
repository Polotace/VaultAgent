"""vault-agent-cli — thin HTTP client for VaultAgent server."""
import argparse
import json
import sys
import urllib.request
import urllib.error
from vaultagent.config import load_config


def _server_url(config) -> str:
    return f"http://{config.server_host}:{config.server_port}"


def _get(config, path: str) -> dict:
    url = f"{_server_url(config)}{path}"
    try:
        with urllib.request.urlopen(url) as resp:
            return json.loads(resp.read())
    except urllib.error.URLError:
        print(f"Error: VaultAgent server not running on {_server_url(config)}")
        sys.exit(1)


def _post(config, path: str, body: dict | None = None) -> dict:
    url = f"{_server_url(config)}{path}"
    data = json.dumps(body).encode("utf-8") if body else None
    req = urllib.request.Request(
        url, data=data,
        headers={"Content-Type": "application/json"} if data else {},
    )
    try:
        with urllib.request.urlopen(req) as resp:
            return json.loads(resp.read())
    except urllib.error.URLError:
        print(f"Error: VaultAgent server not running on {_server_url(config)}")
        sys.exit(1)
    except urllib.error.HTTPError as e:
        error_body = {}
        try:
            error_body = json.loads(e.read())
        except Exception:
            pass
        print(f"Error: {error_body.get('error', str(e))}")
        sys.exit(1)


def cmd_ask(args):
    config = load_config(cli_overrides={
        "server_host": args.host,
        "server_port": args.port,
    })
    resp = _post(config, "/ask", {"query": args.query, "top_k": args.top_k})
    print(resp.get("answer", ""))
    if resp.get("draft_id"):
        print(f"\n[Draft: {resp['draft_id']}]")


def cmd_draft(args):
    config = load_config(cli_overrides={
        "server_host": args.host,
        "server_port": args.port,
    })
    if args.action == "list":
        resp = _get(config, "/drafts")
        drafts = resp.get("drafts", [])
        if drafts:
            for d in drafts:
                print(d)
        else:
            print("No pending drafts.")
    elif args.action == "apply":
        resp = _post(config, f"/draft/{args.id}")
        print(f"Draft {resp.get('draft_id', args.id)}: {resp.get('status', 'applied')}")


def cmd_runs(args):
    config = load_config(cli_overrides={
        "server_host": args.host,
        "server_port": args.port,
    })
    if args.run_id:
        resp = _get(config, f"/runs/{args.run_id}")
        print(json.dumps(resp, indent=2, ensure_ascii=False))
    else:
        resp = _get(config, f"/runs?limit={args.limit}")
        for r in resp.get("runs", []):
            print(f"{r['created_at']} | {r['query'][:60]} | kept={r['kept']} | {r['elapsed_ms']}ms")


def main():
    parser = argparse.ArgumentParser(description="VaultAgent CLI Client")
    sub = parser.add_subparsers(dest="command")

    ask_p = sub.add_parser("ask", help="Ask a question")
    ask_p.add_argument("--query", "-q", required=True, help="Question to ask")
    ask_p.add_argument("--top-k", "-k", type=int, default=5, help="Number of results")
    ask_p.add_argument("--host", default=None, help="Server host")
    ask_p.add_argument("--port", type=int, default=None, help="Server port")

    draft_p = sub.add_parser("draft", help="Manage AI drafts")
    draft_sub = draft_p.add_subparsers(dest="action")
    draft_sub.add_parser("list", help="List pending drafts")
    apply_p = draft_sub.add_parser("apply", help="Apply a draft")
    apply_p.add_argument("id", help="Draft ID")
    draft_p.add_argument("--host", default=None, help="Server host")
    draft_p.add_argument("--port", type=int, default=None, help="Server port")

    runs_p = sub.add_parser("runs", help="Query retrieval history")
    runs_p.add_argument("run_id", nargs="?", default=None, help="Specific run ID")
    runs_p.add_argument("--limit", "-n", type=int, default=20, help="Max results")
    runs_p.add_argument("--host", default=None, help="Server host")
    runs_p.add_argument("--port", type=int, default=None, help="Server port")

    args = parser.parse_args()

    if args.command == "ask":
        cmd_ask(args)
    elif args.command == "draft":
        cmd_draft(args)
    elif args.command == "runs":
        cmd_runs(args)
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
