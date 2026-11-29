"""Site names are user-defined: nothing may assume 'Tower'. Uses the offline rules provider."""
from test_app import say


def _blocks(c):
    for site in ("Block A", "Block B"):
        assert c.post("/api/sites", json={"name": site}).status_code == 200
        assert c.post("/api/materials", json={"site": site, "name": "Cement", "unit": "BAG", "opening_stock": 8}).status_code == 200


def test_receipt_by_block_name_english_and_hindi(client):
    _blocks(client)
    assert say(client, "10 bags of cement received at Block A")["result"]["message"].endswith("Stock now 18 bags.")
    r = say(client, "आज ब्लॉक बी पर 5 बोरी सीमेंट आया")["result"]
    assert r["status"] == "completed" and "Block B" in r["message"]


def test_unknown_block_names_the_spoken_kind(client):
    _blocks(client)
    r = say(client, "5 bags of cement received at Block D")["result"]
    assert r["status"] == "rejected" and r["message"].startswith("Unknown site 'Block D'. Known sites: Block A, Block B")


def test_tower_still_works_when_configured(client):
    assert client.post("/api/sites", json={"name": "Tower A"}).status_code == 200
    assert client.post("/api/materials", json={"site": "Tower A", "name": "Cement", "unit": "BAG", "opening_stock": 1}).status_code == 200
    assert say(client, "टावर ए पर 2 बोरी सीमेंट आया")["result"]["status"] == "completed"


def test_any_site_word_wing_and_numbered(client):
    for site in ("Wing A", "Plot 7"):
        assert client.post("/api/sites", json={"name": site}).status_code == 200
        assert client.post("/api/materials", json={"site": site, "name": "Cement", "unit": "BAG", "opening_stock": 3}).status_code == 200
    assert say(client, "विंग ए पर 2 बोरी सीमेंट आया")["result"]["message"].startswith("2 bags of Cement received for Wing A")
    assert say(client, "2 bags of cement received at plot 7")["result"]["status"] == "completed"
    r = say(client, "2 bags of cement received at Wing Q")["result"]
    assert r["status"] == "rejected" and "Unknown site 'Wing Q'" in r["message"]
