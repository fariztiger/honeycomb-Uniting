import pytest

from app.security.targets import parse_target
from app.tools.base import ToolInputError
from app.tools.nmap import PROFILES, NmapTool


def tool():
    return NmapTool()


def test_plan_places_validated_target_last_and_never_leaks_user_flags():
    target = parse_target("10.0.0.5", max_cidr_hosts=256)
    plan = tool().plan(target, "quick", "/tmp/out")
    assert plan.args[-1] == "10.0.0.5"
    assert "-oX" in plan.args and "/tmp/out/nmap.xml" in plan.args
    assert all(not arg.startswith("--script") for arg in plan.args)


def test_url_targets_are_reduced_to_host_for_nmap():
    target = parse_target("https://app.example.com:8443/admin", max_cidr_hosts=256)
    plan = tool().plan(target, "top1000", "/tmp/out")
    assert plan.args[-1] == "app.example.com"


@pytest.mark.parametrize("profile", sorted(PROFILES))
def test_every_profile_builds(profile):
    target = parse_target("10.0.0.0/30", max_cidr_hosts=256)
    plan = tool().plan(target, profile, "/tmp/out")
    assert plan.args[-1] == "10.0.0.0/30"


def test_unknown_profile_is_rejected():
    target = parse_target("10.0.0.5", max_cidr_hosts=256)
    with pytest.raises(ToolInputError):
        tool().plan(target, "--script=exploit", "/tmp/out")


def test_profile_keys_are_fixed_presets():
    assert set(PROFILES) == {"quick", "top1000", "aggressive_os", "udp"}
    assert PROFILES["udp"].requires_privilege and PROFILES["aggressive_os"].requires_privilege


def test_summary_parses_open_ports_and_flags_notable_services(tmp_path):
    (tmp_path / "nmap.xml").write_text(
        """<?xml version="1.0"?><nmaprun><host><status state="up"/>
        <address addr="10.0.0.5" addrtype="ipv4"/><ports>
        <port protocol="tcp" portid="22"><state state="open"/><service name="ssh" product="OpenSSH"/></port>
        <port protocol="tcp" portid="2375"><state state="open"/><service name="docker"/></port>
        <port protocol="tcp" portid="81"><state state="filtered"/></port>
        </ports></host></nmaprun>""",
        encoding="utf-8",
    )
    summary = tool().summarize(tmp_path)
    assert summary["hosts_up"] == 1
    assert summary["open_ports"] == 2
    assert summary["notable"][0]["port"] == 2375
    assert summary["notable"][0]["severity"] == "high"


def test_summary_rejects_xml_entity_bombs_without_crashing(tmp_path):
    (tmp_path / "nmap.xml").write_text(
        '<?xml version="1.0"?><!DOCTYPE x [<!ENTITY a "aaaa">]><nmaprun>&a;</nmaprun>',
        encoding="utf-8",
    )
    summary = tool().summarize(tmp_path)
    assert summary == {"error": "Could not parse Nmap XML output."}


def test_summary_is_none_when_no_artifact(tmp_path):
    assert tool().summarize(tmp_path) is None
