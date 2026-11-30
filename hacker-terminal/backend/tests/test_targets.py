import pytest

from app.security.targets import TargetError, TargetKind, parse_target

LIMIT = 256


@pytest.mark.parametrize(
    "raw, kind, host",
    [
        ("10.0.0.1", TargetKind.IP, "10.0.0.1"),
        ("2001:db8::1", TargetKind.IP, "2001:db8::1"),
        ("10.0.0.0/24", TargetKind.CIDR, "10.0.0.0/24"),
        ("Example.COM.", TargetKind.DOMAIN, "example.com"),
        ("https://App.Example.com:8443/a?b=1", TargetKind.URL, "app.example.com"),
        ("http://[2001:db8::5]/x", TargetKind.URL, "2001:db8::5"),
    ],
)
def test_accepts_supported_shapes(raw, kind, host):
    target = parse_target(raw, max_cidr_hosts=LIMIT)
    assert target.kind is kind
    assert target.host == host


@pytest.mark.parametrize(
    "raw",
    [
        "",
        "   ",
        "-oX /tmp/x",  # argument injection
        "--script=evil",
        "10.0.0.1;rm -rf /",  # shell metacharacters
        "10.0.0.1 && id",
        "$(id).example.com",
        "a b.example.com",
        "10.0.0.5/24",  # host bits set
        "10.0.0.0/8",  # larger than the configured limit
        "ftp://example.com",
        "file:///etc/passwd",
        "javascript:alert(1)",
        "http://user:pass@example.com",
        "http://example.com:99999",
        "localhost",  # no TLD
        "1.2.3",  # not an IP and not a valid TLD
        "*.example.com",  # wildcards are scope entries, not targets
        "x" * 2049,
    ],
)
def test_rejects_unsafe_or_malformed(raw):
    with pytest.raises(TargetError):
        parse_target(raw, max_cidr_hosts=LIMIT)


def test_url_canonical_form_drops_fragment_and_lowercases_host():
    target = parse_target("HTTPS://Example.com/path?q=1#frag", max_cidr_hosts=LIMIT)
    assert target.canonical == "https://example.com/path?q=1"
    assert target.url == target.canonical
