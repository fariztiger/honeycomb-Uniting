"""Stand-in for nmap used by integration tests. The target string selects a behaviour."""

import itertools
import sys
import time

args = sys.argv[1:]
assert not args[-1].startswith("-"), "target must not look like a flag"
target = args[-1]
xml_path = args[args.index("-oX") + 1]

print("Starting Nmap (fake)", flush=True)
print("banner: \x1b]0;pwned\x07\x1b[31mred\x1b[0m", flush=True)  # escape sequences must be stripped

if target == "10.0.0.97":  # failure path
    print("QUITTING!", file=sys.stderr, flush=True)
    sys.exit(1)
if target == "10.0.0.98":  # output flood
    for _ in range(20000):
        print("A" * 1000, flush=True)
    sys.exit(0)
if target == "10.0.0.99":  # long-running: runs until stopped
    for i in itertools.count():
        print(f"Stats: {i}", flush=True)
        time.sleep(0.1)

XML = """<?xml version="1.0"?>
<nmaprun scanner="nmap"><host><status state="up"/>
<address addr="10.0.0.5" addrtype="ipv4"/>
<ports>
<port protocol="tcp" portid="22"><state state="open"/><service name="ssh" product="OpenSSH" version="8.9"/></port>
<port protocol="tcp" portid="6379"><state state="open"/><service name="redis"/></port>
<port protocol="tcp" portid="80"><state state="closed"/><service name="http"/></port>
</ports></host></nmaprun>
"""
with open(xml_path, "w", encoding="utf-8") as handle:
    handle.write(XML)
print("Nmap done: 1 IP address (1 host up) scanned", flush=True)
