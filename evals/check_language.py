"""Live English and Hinglish follow-up checks. Creates local eval accounts."""
import httpx

from .check_genie import BASE, say, user


def check(http):
    def account():
        return user(http, city="Bengaluru", diet="veg", allergens=[], budget=1500)

    headers = account()

    def ask(message, reply=None):
        result = say(http, headers, message, reply)
        print(message, "->", result["message"], flush=True)
        assert result["ok"]
        return result

    assert not ask("Hi Genie!")["tools"]
    result = ask("Hey Genie, could you find me a couple of dosas under ₹1,000 please?")
    rows = result["data"]["restaurants"]
    assert len(rows) >= 2 and result["data"]["quantity"] == 2
    assert all("dosa" in d["dish_name"].lower() and 2*d["price"] <= 1000 for d in rows)
    for question, field in [("Which one is the cheapest?", "price"), ("Fastest one", "eta_minutes")]:
        choice = ask(question)["data"]["restaurants"][0]
        assert choice[field] == min(r[field] for r in rows)
    assert ask("the second one")["data"]["restaurants"][0] == rows[1]
    assert "allergen" in ask("Does it contain dairy?")["message"].lower()
    added = ask("Add the second one to my cart")["data"]["items"]
    assert added[0]["dish_id"] == rows[1]["dish_id"] and added[0]["quantity"] == 2
    shown = ask("I'm ready to check out")
    assert shown["tools"] == ["preview_order"]
    assert not ask("Wait, don't place it", shown["id"])["tools"]
    assert not ask("yes", shown["id"])["tools"]
    assert not ask("Remove it please")["data"]["items"]

    headers = account()
    first = ask("Mujhe dosa 400 ke andar dikhao")["data"]["restaurants"][0]
    cheaper = ask("Something cheaper")["data"]["restaurants"][0]
    assert cheaper["price"] < first["price"] <= 400
    assert "dosa" in cheaper["dish_name"].lower()
    filtered = ask("Also no peanuts, dairy or gluten")["data"]["restaurants"]
    assert all(not set(r["allergens"]) & {"peanut","dairy","gluten"} for r in filtered)
    assert all("dosa" in r["dish_name"].lower() for r in filtered)
    headers = account()
    assert not ask("add the second one")["tools"]
    exact = ask("I'm craving a masala dosa from Chaat Hub 1")["data"]["restaurants"]
    assert len(exact) == 1 and exact[0]["restaurant_id"] == "R001"
    assert "masala dosa" in exact[0]["dish_name"].lower()
    assert ask("Show me their menu")["data"]["restaurant_id"] == "R001"
    print("Language checks passed")


if __name__ == "__main__":
    with httpx.Client(base_url=BASE, timeout=60) as client:
        check(client)
