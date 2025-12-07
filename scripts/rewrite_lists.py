#!/usr/bin/env python3
"""
Rewrite lists defined in config by appending per‑client AdGuard client selectors.

Inputs (configurable via env vars):
  CONFIG_FILE       Path to YAML config (default: config/clients.yaml)
  OUTPUT_DIR        Destination for rewritten lists  (default: dist)
  OUTPUT_BLOCK_NAME Filename for block list (default: block.txt)
  OUTPUT_ALLOW_NAME Filename for allow list (default: allow.txt)
"""
from __future__ import annotations

import datetime as _dt
import os
import re
import shutil
from pathlib import Path
from typing import Iterable, List, Mapping, Dict

import yaml
import requests


CONFIG_FILE = Path(os.getenv("CONFIG_FILE", "config/clients.yaml"))
OUTPUT_DIR = Path(os.getenv("OUTPUT_DIR", "dist"))
OUTPUT_BLOCK_NAME = os.getenv("OUTPUT_BLOCK_NAME", "block.txt")
OUTPUT_ALLOW_NAME = os.getenv("OUTPUT_ALLOW_NAME", "allow.txt")


def load_config(config_path: Path) -> tuple[List[Mapping], Dict[str, str]]:
    if not config_path.exists():
        raise FileNotFoundError(f"Config file not found: {config_path}")
    data = yaml.safe_load(config_path.read_text()) or {}

    lists = data.get("lists") or {}
    if not isinstance(lists, dict) or not lists:
        raise ValueError("Config must define 'lists' as a mapping of name -> url")

    clients = data.get("clients")
    if not clients:
        raise ValueError("No clients defined in config (key: clients)")
    for client in clients:
        if "name" not in client or "tags" not in client:
            raise ValueError("Each client needs 'name' and 'tags'")
        if not isinstance(client["tags"], Iterable):
            raise ValueError(f"Client {client['name']} tags must be a list")
        client.setdefault("block_lists", [])
        client.setdefault("allow_lists", [])
        for list_name in client["block_lists"] + client["allow_lists"]:
            if list_name not in lists:
                raise ValueError(f"Client {client['name']} references undefined list '{list_name}'")
    return clients, lists


def fetch_list(url: str) -> List[str]:
    resp = requests.get(url, timeout=60)
    resp.raise_for_status()
    return resp.text.splitlines()


def append_client_selector(rule: str, client: str | None) -> str:
    """Append/merge $client='<name>' modifier for AdGuard."""
    rule = rule.rstrip()
    if not client:
        return rule

    # Skip comments and blank lines
    if not rule or rule.lstrip().startswith(("!", "#", "//")):
        return rule

    client_opt = f"client='{client}'"

    # If rule already has options, inject client into the option list
    if "$" in rule:
        prefix, _, opts = rule.partition("$")
        if "client=" in opts:
            return rule  # already constrained
        joiner = "," if opts else ""
        return f"{prefix}${opts}{joiner}{client_opt}"

    return f"{rule}${client_opt}"


def clean_output_dir(path: Path) -> None:
    if path.exists():
        shutil.rmtree(path)
    path.mkdir(parents=True, exist_ok=True)


def main() -> None:
    clients, lists = load_config(CONFIG_FILE)
    if not lists:
        raise SystemExit("No lists defined.")

    # Separate global (applies to all clients) from per-client entries
    global_block: List[str] = []
    global_allow: List[str] = []
    real_clients: List[Mapping] = []
    for client in clients:
        if str(client["name"]).lower() == "all":
            global_block = client.get("block_lists") or []
            global_allow = client.get("allow_lists") or []
        else:
            real_clients.append(client)
    clients = real_clients

    clean_output_dir(OUTPUT_DIR)

    # Fetch each list once
    cached_lists: Dict[str, List[str]] = {}
    for name, url in lists.items():
        cached_lists[name] = fetch_list(url)

    def gather(selected_names: List[str]) -> List[str]:
        lines: List[str] = []
        for name in selected_names:
            if name not in cached_lists:
                raise ValueError(f"List '{name}' is not defined in config 'lists'")
            lines.extend(cached_lists[name])
        return lines

    block_lines_global = gather(global_block)
    allow_lines_global = gather(global_allow)

    block_out: List[str] = []
    allow_out: List[str] = []
    seen_block = set()
    seen_allow = set()

    now = _dt.datetime.now(_dt.timezone.utc)
    header_block = [
        f"! Generated { now.isoformat(timespec='seconds') }",
        "! Type: BLOCK",
        "! Combined for entire network; per-client rules gated via $client selector",
    ]
    header_allow = [
        f"! Generated { now.isoformat(timespec='seconds') }",
        "! Type: ALLOW",
        "! Combined for entire network; per-client rules gated via $client selector",
    ]

    # First, global rules (no client selector)
    for line in block_lines_global:
        if not line.strip() or line.lstrip().startswith(("!", "#", "//")):
            continue
        if line not in seen_block:
            seen_block.add(line)
            block_out.append(line)
    for line in allow_lines_global:
        if not line.strip() or line.lstrip().startswith(("!", "#", "//")):
            continue
        if line not in seen_allow:
            seen_allow.add(line)
            allow_out.append(line)

    # Then per-client rules with $client='<name>'
    for client in clients:
        cname = client["name"]
        block_lists = client.get("block_lists") or []
        allow_lists = client.get("allow_lists") or []
        # empty block_lists means all lists
        if not block_lists:
            block_lists = list(lists.keys())

        block_lines = gather(block_lists)
        for line in block_lines:
            if not line.strip() or line.lstrip().startswith(("!", "#", "//")):
                continue
            wrapped = append_client_selector(line, cname)
            if wrapped not in seen_block:
                seen_block.add(wrapped)
                block_out.append(wrapped)

        allow_lines = gather(allow_lists)
        for line in allow_lines:
            if not line.strip() or line.lstrip().startswith(("!", "#", "//")):
                continue
            wrapped = append_client_selector(line, cname)
            if wrapped not in seen_allow:
                seen_allow.add(wrapped)
                allow_out.append(wrapped)

    # Write single combined files
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    (OUTPUT_DIR / OUTPUT_BLOCK_NAME).write_text("\n".join(header_block + block_out) + "\n")
    (OUTPUT_DIR / OUTPUT_ALLOW_NAME).write_text("\n".join(header_allow + allow_out) + "\n")


if __name__ == "__main__":
    main()
