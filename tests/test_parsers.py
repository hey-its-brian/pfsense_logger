"""Parser-level unit tests. Exercise pure parse helpers against fixtures;
no DB needed."""
from __future__ import annotations

from pathlib import Path

import pytest

from app.parsers.dhcpd import _parse as parse_dhcpd
from app.parsers.filterlog import _parse_fields as parse_filter
from app.parsers.unbound import _parse as parse_unbound

FIX = Path(__file__).parent / "fixtures"


def _lines(name: str) -> list[str]:
    return [ln for ln in (FIX / name).read_text().splitlines() if ln.strip()]


def test_filterlog_ipv4_tcp_block():
    rec = parse_filter(_lines("filterlog.txt")[0])
    assert rec is not None
    assert rec["action"] == "block"
    assert rec["direction"] == "in"
    assert rec["protocol"] == "tcp"
    assert rec["src_ip"] == "203.0.113.5"
    assert rec["dst_ip"] == "192.168.1.10"
    assert rec["src_port"] == 43210
    assert rec["dst_port"] == 22
    assert rec["ip_version"] == 4


def test_filterlog_ipv4_udp_pass():
    rec = parse_filter(_lines("filterlog.txt")[1])
    assert rec is not None
    assert rec["action"] == "pass"
    assert rec["protocol"] == "udp"
    assert rec["src_ip"] == "192.168.1.42"
    assert rec["dst_ip"] == "8.8.8.8"
    assert rec["dst_port"] == 53


def test_filterlog_ipv6_tcp():
    rec = parse_filter(_lines("filterlog.txt")[2])
    assert rec is not None
    assert rec["ip_version"] == 6
    assert rec["src_ip"] == "2001:db8::1"
    assert rec["dst_ip"] == "2001:db8::2"
    assert rec["protocol"] == "tcp"


def test_filterlog_malformed():
    assert parse_filter("not,enough,fields") is None


@pytest.mark.parametrize(
    "idx,event_type,mac,ip,hostname",
    [
        (0, "DISCOVER", "aa:bb:cc:11:22:33", None, None),
        (1, "OFFER",    "aa:bb:cc:11:22:33", "192.168.1.42", None),
        (2, "REQUEST",  "aa:bb:cc:11:22:33", "192.168.1.42", "my-laptop"),
        (3, "ACK",      "aa:bb:cc:11:22:33", "192.168.1.42", "my-laptop"),
        (4, "RELEASE",  "aa:bb:cc:11:22:33", "192.168.1.42", None),
        (5, "NAK",      "aa:bb:cc:11:22:33", "192.168.1.42", None),
        (6, "EXPIRE",   "aa:bb:cc:11:22:33", "192.168.1.42", None),
    ],
)
def test_dhcpd_events(idx, event_type, mac, ip, hostname):
    rec = parse_dhcpd(_lines("dhcpd.txt")[idx])
    assert rec is not None
    assert rec["event_type"] == event_type
    assert rec["mac"] == mac
    assert rec["ip"] == ip
    assert rec["hostname"] == hostname


def test_dhcpd_unrecognized():
    assert parse_dhcpd("random dhcpd noise not matching anything") is None


def test_unbound_basic_query():
    rec = parse_unbound(_lines("unbound.txt")[0])
    assert rec is not None
    assert rec["client_ip"] == "192.168.1.42"
    assert rec["qname"] == "example.com"
    assert rec["qtype"] == "A"
    assert rec["qclass"] == "IN"


def test_unbound_with_rcode():
    rec = parse_unbound(_lines("unbound.txt")[1])
    assert rec is not None
    assert rec["qname"] == "sub.example.com"
    assert rec["rcode"] == "NOERROR"


def test_unbound_aaaa_query():
    rec = parse_unbound(_lines("unbound.txt")[2])
    assert rec is not None
    assert rec["qtype"] == "AAAA"
    assert rec["qname"] == "somehost.lan"


def test_unbound_unrecognized():
    assert parse_unbound("not a real unbound log line") is None
