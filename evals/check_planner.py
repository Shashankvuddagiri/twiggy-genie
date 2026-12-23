"""Live model + authenticated Genie + MCP. Requires GENIE_LLM_URL on the server."""
import httpx

from .check_genie import BASE, say, user


def check(client):
    headers = user(client, city="Bengaluru", diet="veg", allergens=[], budget=900)

    def ask(message, reply=None):
        result = say(client, headers, message, reply)
        print(message, "->", result["planner"], result["tools"], result["message"], flush=True)
        assert result["ok"]
        return result

    found = ask("I'm longing for a crispy fermented rice crepe like they make in South India")
    assert found["planner"] == "llm" and found["tools"] == ["search_restaurants"]
    options = found["data"]["restaurants"]
    assert len(options) > 1 and all("dosa" in d["dish_name"].lower() for d in options)
    quick = ask("Of those picks, which would reach my door soonest?")
    assert quick["planner"] == "llm"
    assert quick["data"]["restaurants"][0]["eta_minutes"] == min(d["eta_minutes"] for d in options)
    assert "spice" in ask("How spicy is it?")["message"]
    original = ask("add two D0001")["data"]
    assert original["total"] == 686
    proposal = ask("Swap my dosa for something cheaper")
    assert proposal["tools"] == ["view_cart", "search_restaurants"]
    assert proposal["data"]["swap"]
    assert not ask("no", proposal["id"])["tools"]
    assert ask("show my cart")["data"] == original
    rejected = ask("replace D0001 with D0002")
    assert not rejected["data"].get("swap")
    assert ask("show my cart")["data"] == original
    mild = ask("Replace it with something less spicy")
    assert mild["tools"] == ["view_cart", "get_menu", "search_restaurants"]
    assert mild["data"]["swap"]
    assert not ask("yes")["tools"]
    assert ask("show my cart")["data"] == original
    swap = ask("Swap the dosa for something cheaper")
    assert swap["planner"] == "llm"
    changed = ask("yes", swap["id"])["data"]
    assert changed["total"] < 686 and changed["items"][0]["quantity"] == 2
    assert changed["revision"] == original["revision"] + 1
    assert not ask("yes", swap["id"])["tools"]
    assert ask("show my cart")["data"] == changed
    assert ask("checkout")["tools"] == ["preview_order"]
    assert not ask("no")["tools"]
    print("Live planner checks passed")


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=60, trust_env=False) as http:
        check(http)

