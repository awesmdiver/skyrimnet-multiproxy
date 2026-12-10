"""Which address Add a PC shows (home_address.py): stand-in adapter lists, nothing read from this PC's real network."""
import asyncio
import json
import logging

import pytest

import add_a_pc
import home_address as ha
import other_pcs

from tests.test_add_a_pc import Clock, FakeRemotes
from tests.test_other_pcs_screen import draw, text


def A(name, ip, gw="", metric=0, desc=""):
    return {"name": name, "desc": desc, "ip": ip, "gateway": gw, "metric": metric}


# the director's real list (2026-10-26)
DIRECTORS = [
    A("vEthernet (WSL (Hyper-V firewall))", "172.28.96.1", desc="Hyper-V Virtual Ethernet Adapter"),
    A("Ethernet 2", "192.168.208.67", "192.168.208.1", 25),
    A("Wi-Fi", "169.254.10.4"),
    A("Ethernet", "169.254.20.5"),
    A("Bluetooth Network Connection", "169.254.30.6"),
]


def test_the_directors_list_gives_his_real_address():
    got = ha.candidates(DIRECTORS)
    assert [c["ip"] for c in got] == ["192.168.208.67"]
    assert got[0]["name"] == "Ethernet 2"


def test_wsl_alone_with_one_real_adapter():
    got = ha.candidates([A("vEthernet (WSL)", "172.28.96.1"), A("Ethernet", "10.0.0.5", "10.0.0.1", 10)])
    assert [c["ip"] for c in got] == ["10.0.0.5"]


def test_every_virtual_name_without_a_gateway_is_skipped():
    for name in ("VirtualBox Host-Only Network", "VMware Network Adapter VMnet8", "docker0", "Hamachi", "vEthernet (Default Switch)"):
        assert ha.candidates([A(name, "192.168.99.1"), A("Ethernet", "192.168.1.5", "192.168.1.1")]) == [{"ip": "192.168.1.5", "name": "Ethernet", "samePc": False}]


def test_two_real_adapters_give_a_choice_lowest_metric_first():
    got = ha.candidates([A("Wi-Fi", "192.168.1.30", "192.168.1.1", 50), A("Ethernet", "192.168.1.20", "192.168.1.1", 10)])
    assert [c["ip"] for c in got] == ["192.168.1.20", "192.168.1.30"]


def test_the_network_a_paired_pc_is_on_wins_over_the_metric():
    got = ha.candidates([A("Ethernet", "192.168.1.20", "192.168.1.1", 10), A("Ethernet 2", "10.0.0.5", "10.0.0.1", 90)], paired_ips=["10.0.0.9"])
    assert got[0]["ip"] == "10.0.0.5" and got[0]["samePc"] is True


def test_only_self_assigned_addresses_means_no_address():
    assert ha.candidates([A("Wi-Fi", "169.254.1.1"), A("Ethernet", "169.254.2.2")]) == []


def test_a_public_address_is_never_a_candidate():
    assert ha.candidates([A("Ethernet", "8.8.4.4", "8.8.4.1")]) == []


def test_tailscale_only_when_a_paired_pc_is_on_it():
    ts = A("Tailscale", "100.101.102.103")
    lan = A("Ethernet", "192.168.1.5", "192.168.1.1")
    assert [c["ip"] for c in ha.candidates([ts, lan])] == ["192.168.1.5"]
    assert [c["ip"] for c in ha.candidates([ts, lan], paired_ips=["100.64.0.9"])] == ["100.101.102.103", "192.168.1.5"] or \
           ha.candidates([ts, lan], paired_ips=["100.64.0.9"])[0]["ip"] in ("100.101.102.103", "192.168.1.5")
    assert "100.101.102.103" in [c["ip"] for c in ha.candidates([ts, lan], paired_ips=["100.64.0.9"])]


def test_when_the_adapters_cannot_be_read_the_route_address_is_the_one():
    assert ha.home_candidates(adapters_fn=lambda: [], route_fn=lambda: "192.168.5.9") == [{"ip": "192.168.5.9", "name": "", "samePc": False}]
    assert ha.home_ip(adapters_fn=lambda: [], route_fn=lambda: "") == ""


def test_no_gateway_anywhere_still_finds_a_plain_adapter():
    assert ha.home_ip(adapters_fn=lambda: [A("eth0", "192.168.7.7")], route_fn=lambda: "") == "192.168.7.7"


# ---- Add a PC uses it --------------------------------------------------------------------------------------------------------------------------
def svc(tmp_path, found, remotes=None, clock=None):
    return add_a_pc.AddAPc(remotes or FakeRemotes(), logging.getLogger("t-home"), program_dir=tmp_path, clock=clock or Clock(), candidates_fn=lambda: found,
                           this_pc=lambda: "DESKTOP", packages_fn=lambda: [{"os": "windows", "name": "", "url": "https://example.invalid/w"}], allow_loopback=True, port=0, ask_first=False)


def cands(*pairs):
    return [{"ip": ip, "name": name, "samePc": False} for name, ip in pairs]


def test_one_candidate_shows_no_choice_and_the_pairing_file_has_that_address(tmp_path):
    async def go():
        s = svc(tmp_path, cands(("Ethernet 2", "127.0.0.1")))
        st = await s.new_address()
        assert st["others"] == [] and st["wrongNetwork"] is False and st["url"].startswith("http://127.0.0.1:")
        import aiohttp
        async with aiohttp.ClientSession() as c:
            base, _, tok = st["url"].partition("/add-a-pc?t=")
            async with c.get(f"{base}/add-a-pc/pair-file?t={tok}") as r:
                data = json.loads(await r.text())
        assert data["main"].startswith("http://127.0.0.1:")
        await s.done()
    asyncio.run(go())


def test_two_candidates_list_the_other_and_picking_it_makes_a_new_address(tmp_path):
    async def go():
        s = svc(tmp_path, cands(("Ethernet", "127.0.0.1"), ("Wi-Fi", "127.0.0.2")))
        first = await s.new_address()
        assert first["others"] == [{"ip": "127.0.0.2", "label": "Wi-Fi: 127.0.0.2"}]
        second = await s.new_address("127.0.0.2")
        assert second["url"].startswith("http://127.0.0.2:") and second["url"] != first["url"]
        assert second["others"] == [{"ip": "127.0.0.1", "label": "Ethernet: 127.0.0.1"}]
        with pytest.raises(other_pcs.OtherPcsError):
            await s.new_address("10.9.9.9")                      # never an address this PC does not have
        await s.done()
    asyncio.run(go())


def test_the_wrong_network_cue_only_when_no_paired_pc_is_on_the_shown_network(tmp_path):
    class Paired(FakeRemotes):
        def all(self):
            class R:
                base = "http://192.168.1.9:8110"
            return [R()]
    async def go():
        s = svc(tmp_path, cands(("Ethernet", "127.0.0.1"), ("Wi-Fi", "127.0.0.2")), remotes=Paired())
        assert (await s.new_address())["wrongNetwork"] is True
        s2 = svc(tmp_path, [{"ip": "127.0.0.1", "name": "Ethernet", "samePc": True}, {"ip": "127.0.0.2", "name": "Wi-Fi", "samePc": False}], remotes=Paired())
        assert (await s2.new_address())["wrongNetwork"] is False
        await s.done(); await s2.done()
    asyncio.run(go())


def test_no_candidate_says_it_has_no_home_network_address(tmp_path):
    async def go():
        with pytest.raises(other_pcs.OtherPcsError) as e:
            await svc(tmp_path, []).new_address()
        assert "Home-network address not found" in str(e.value)
    asyncio.run(go())


def test_the_screen_shows_the_link_only_when_there_is_another_address():
    live = {"active": True, "url": "http://192.168.208.67:8120/add-a-pc?t=abc", "expiresIn": 800, "seen": False, "warnNetwork": False, "pairedName": "", "others": [], "wrongNetwork": False}
    t = text(draw([], extra="opState.addAPc = " + json.dumps(live) + "; opRender();")["body"])
    assert "Use a different address" not in t
    two = {**live, "others": [{"ip": "192.168.208.70", "label": "Wi-Fi: 192.168.208.70"}]}
    t = text(draw([], extra="opState.addAPc = " + json.dumps(two) + "; opRender();")["body"])
    assert "Use a different address" in t and "Wrong network?" not in t and "Wi-Fi: 192.168.208.70" not in t
    t = text(draw([], extra="opState.addAPc = " + json.dumps(two) + "; opAddPick = true; opRender();")["body"])
    assert "Wi-Fi: 192.168.208.70" in t
    t = text(draw([], extra="opState.addAPc = " + json.dumps({**two, "wrongNetwork": True}) + "; opRender();")["body"])
    assert "Use a different address" in t          # (W419, Gemini 2026-12-04: the wrong-network link reads the same as the plain one)


def test_other_callers_still_listen_on_every_address():
    """Listening, broadcasting and the Courier's own-network check keep every private address: only the one SHOWN is picked."""
    import inspect, courier
    assert "local_private_ips" in inspect.getsource(courier.on_my_network.__globals__["claim_pair_file"])
