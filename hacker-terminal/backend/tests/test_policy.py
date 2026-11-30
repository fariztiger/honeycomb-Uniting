import asyncio
import ipaddress

import pytest

from app.config import DEFAULT_DENIED_NETWORKS
from app.security.policy import (
    PolicyError,
    authorize_target,
    check_resolved_addresses,
    in_scope,
    parse_scope,
)
from app.security.targets import TargetError, parse_target

DENIED = tuple(ipaddress.ip_network(n) for n in DEFAULT_DENIED_NETWORKS)


def scope_of(*entries):
    return parse_scope(entries)


def test_ip_inside_cidr_is_in_scope():
    target = parse_target("10.0.5.3", max_cidr_hosts=256)
    assert in_scope(target, scope_of("10.0.0.0/16")) is not None


def test_ip_outside_scope_is_rejected():
    target = parse_target("10.9.9.9", max_cidr_hosts=256)
    assert in_scope(target, scope_of("10.0.0.0/24", "192.168.1.1")) is None


def test_cidr_must_be_fully_contained():
    target = parse_target("10.0.0.0/23", max_cidr_hosts=512)
    assert in_scope(target, scope_of("10.0.0.0/24")) is None
    assert in_scope(target, scope_of("10.0.0.0/23")) is not None


def test_ip_entry_is_exact():
    assert in_scope(parse_target("10.0.0.5", max_cidr_hosts=256), scope_of("10.0.0.5")) is not None
    assert in_scope(parse_target("10.0.0.6", max_cidr_hosts=256), scope_of("10.0.0.5")) is None


def test_exact_domain_does_not_match_subdomains_or_lookalikes():
    scope = scope_of("example.com")
    assert in_scope(parse_target("example.com", max_cidr_hosts=256), scope) is not None
    assert in_scope(parse_target("api.example.com", max_cidr_hosts=256), scope) is None
    assert in_scope(parse_target("evilexample.com", max_cidr_hosts=256), scope) is None


def test_wildcard_matches_subdomains_but_not_apex_or_lookalikes():
    scope = scope_of("*.example.com")
    assert in_scope(parse_target("a.b.example.com", max_cidr_hosts=256), scope) is not None
    assert in_scope(parse_target("example.com", max_cidr_hosts=256), scope) is None
    assert in_scope(parse_target("example.com.attacker.net", max_cidr_hosts=256), scope) is None
    assert in_scope(parse_target("notexample.com", max_cidr_hosts=256), scope) is None


def test_domain_never_authorised_by_ip_scope():
    assert in_scope(parse_target("example.com", max_cidr_hosts=256), scope_of("10.0.0.0/8")) is None


def test_url_scope_entry_uses_host_only():
    scope = scope_of("https://app.example.com/login")
    assert in_scope(parse_target("https://app.example.com/other", max_cidr_hosts=256), scope) is not None


@pytest.mark.parametrize("bad", ["*.localhost", "10.0.0.1/33", "not_a_host!", "http://", "*"])
def test_invalid_scope_entries_are_rejected(bad):
    with pytest.raises(TargetError):
        parse_scope([bad])


def test_empty_scope_is_rejected():
    with pytest.raises(TargetError):
        parse_scope(["   "])


@pytest.mark.parametrize(
    "raw",
    ["169.254.169.254", "169.254.1.0/24", "fe80::1", "fd00:ec2::254", "224.0.0.1", "0.0.0.0", "240.0.0.1"],
)
def test_denylist_blocks_metadata_and_reserved_ranges(raw):
    # Scope is deliberately broad, so only the denylist can be what blocks the target.
    with pytest.raises(PolicyError):
        asyncio.run(authorize_target(raw, ["0.0.0.0/0", "::/0"], max_cidr_hosts=256, denied_networks=DENIED))


def test_resolved_addresses_into_denied_ranges_are_rejected():
    with pytest.raises(PolicyError):
        check_resolved_addresses(["8.8.8.8", "169.254.169.254"], DENIED)


def test_authorize_target_success_for_in_scope_ip():
    target = asyncio.run(authorize_target("10.0.0.5", ["10.0.0.0/24"], max_cidr_hosts=256, denied_networks=DENIED))
    assert target.host == "10.0.0.5"


def test_authorize_target_rejects_out_of_scope():
    with pytest.raises(PolicyError):
        asyncio.run(authorize_target("10.0.1.5", ["10.0.0.0/24"], max_cidr_hosts=256, denied_networks=DENIED))
