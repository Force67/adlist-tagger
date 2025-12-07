# AdGuard per‑client list tagging

AdGuard Home does not let you attach a filter list to specific clients, but it *does* honor `$ctag` modifiers. This repo rewrites “master” lists with the tags you use in AdGuard, and keeps the rewritten lists here so you can subscribe to them directly.

## How it works
- Define upstream lists (name -> URL) and clients in `config/clients.yaml`.
- CI watches for changes to `masterlists/`, `config/`, or the rewriting script. When something changes it regenerates tagged lists under `dist/` and commits them back to the repo.

## Files
- `config/clients.yaml` – defines upstream list URLs and client/tag mappings (tags must match those in AdGuard Home).
- `scripts/rewrite_lists.py` – fetches configured lists, merges and deduplicates, and writes two network-wide files: `dist/block.txt` and `dist/allow.txt`. Per-client rules are gated with AdGuard’s `$client='<name>'` modifier.
- `dist/` – generated, ready-to-use lists.

## Config example (`config/clients.yaml`)
```yaml
lists:
  adguard-dns-filter: https://adguardteam.github.io/AdGuardSDNSFilter/Filters/filter.txt
  adaway: https://adaway.org/hosts.txt
  hagezi-normal-list: https://adguardteam.github.io/HostlistsRegistry/assets/filter_34.txt
  doh-vpn-proxy-bypass: https://raw.githubusercontent.com/hagezi/dns-blocklists/main/wildcard/doh-vpn-proxy-bypass.txt

clients:
  - name: "all"                 # special: lists applied to every client output
    tags: []                    # ignored in combined mode
    block_lists: [adguard-dns-filter, adaway, hagezi-normal-list]
    allow_lists: []             # common allowlists (optional)
  - name: something           # actual client
    tags: []                    # ignored; we gate with $client instead
    block_lists: [hagezi-ultimate]
    allow_lists: []             # client-specific allowlists
```
