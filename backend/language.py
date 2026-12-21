"""Local intent classification and deterministic extraction of commerce constraints."""
import re
from functools import lru_cache

from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.pipeline import make_pipeline
from sklearn.svm import LinearSVC

from .commerce import Restrictions, combine

# Independent training phrases. Checkout and cancellation are never classifier actions.
EXAMPLES = {
    "cart": ["what is in my basket", "show my cart", "read my shopping cart", "view basket", "cart total"],
    "track": ["where is my food", "check the status", "track my order", "has it arrived", "delivery update"],
    "preview": ["checkout", "review my order", "show the bill", "preview the order", "ready to pay"],
    "menu": ["show menu", "list their dishes", "open the menu", "what do they serve"],
    "search": ["find some noodles", "recommend a meal", "show me restaurants", "suggest breakfast",
               "what can I eat", "looking for pizza", "I feel like rice", "dinner ideas", "hungry"],
}


@lru_cache(maxsize=1)
def classifier():
    samples = [(phrase, intent) for intent, phrases in EXAMPLES.items() for phrase in phrases]
    model = make_pipeline(TfidfVectorizer(analyzer="char_wb", ngram_range=(3, 5)),
                          LinearSVC(random_state=0))
    return model.fit(*zip(*samples))


def intent(message):
    if re.match(r"^(?:please )?(?:order|add|find|get|recommend|suggest)\b", message):
        return "search"
    if re.search(r"\b(menu|basket|cart|preview|checkout|track|status)\b", message):
        if "checkout" in message or "preview" in message:
            return "preview"
        if "menu" in message:
            return "menu"
        if re.search(r"\b(track|status)\b", message):
            return "track"
        if not re.search(r"\b(add|put)\b", message):
            return "cart"
    model = classifier()
    scores = model.decision_function([message])[0]
    return str(model.classes_[scores.argmax()]) if scores.max() > -0.15 else "search"


NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
COUNT = r"\d+|" + "|".join(NUMBERS)
ALLERGEN = r"peanuts?|tree[ _-]?nuts?|dairy|milk|gluten|soy|shellfish|eggs?|nuts?"
LIMIT = r"(?:under|below|within|up to|max(?:imum)?|budget(?: of)?|less than|at most)\s*(?:₹|rs\.?|inr)?\s*(\d+)\b"
TIME = r"(?:in|within|under|arrives in|delivered in)?\s*(\d+)\s*min(?:ute)?s?\b"


def number(word):
    return int(word) if word.isdigit() else NUMBERS[word]


def extract(message, previous):
    """Return MCP search slots and any restrictions to retain for this order."""
    text = message.replace("biryanis", "biryani").replace("dosas", "dosa")
    eta = re.search(TIME, text)
    text = re.sub(TIME, " ", text)
    limit = re.search(LIMIT, text)
    budget = int(limit[1]) if limit else None
    if budget is not None and not 0 < budget <= 2147483647:
        raise ValueError("What positive budget in rupees should I use?")
    text = re.sub(LIMIT, " ", text)
    diet = None
    for term, label in (("jain", "jain"), ("veg(?:etarian)?", "veg"), ("eggetarian", "eggetarian")):
        if re.search(r"\b" + term + r"\b", text):
            diet = label
            break
    avoid = set()
    for part in re.findall(r"(?:without|no |avoid |allergic to |allergy to |exclude )[^,.]+|"
                           r"(?:" + ALLERGEN + r")[ -]free", text):
        for item in re.findall(r"\b(?:" + ALLERGEN + r")\b", part):
            if item.startswith("nut"):
                avoid.update(["peanut", "tree_nut"])
            else:
                avoid.add("tree_nut" if item.startswith("tree") else
                          "dairy" if item == "milk" else item.rstrip("s"))
    rules = combine(Restrictions(**previous), Restrictions(diet=diet, allergens=sorted(avoid), budget=budget))
    slots = {"restrictions": rules.model_dump(exclude_none=True)}
    if eta:
        slots["max_eta_minutes"] = int(eta[1])
    if re.search(r"\b(mild|not spicy|low spice)\b", text):
        slots["max_spice"] = 2
    elif "spicy" in text:
        slots["min_spice"] = 4
    named = re.search(r"\bfrom (.+?)(?:,|$)", text)
    qty = re.search(r"\b(" + COUNT + r")\b", text[:named.start()] if named else text)
    slots["quantity"] = number(qty[1]) if qty else 1
    if not 1 <= slots["quantity"] <= 10000:
        raise ValueError("How many servings would you like?")
    if named:
        slots["query"] = named[1].strip()
        return slots
    text = re.sub(r"\b(?:no|without|avoid|allergic to|allergy to|exclude)\s+(?:" + ALLERGEN +
                  r")\b|\b(?:" + ALLERGEN + r")[ -]free\b", " ", text)
    text = re.sub(r"\b(?:for the office|to my cart|i am|i'm|i want|i'd like|can you|not spicy|"
                  r"low spice|show me|find|recommend|suggest|please|order|add|get|bring|me|my|some|"
                  r"something|anything|nice|good|a|an|the|for|of|and|with|that|food|dishes|dish|"
                  r"servings?|portions?|lunch|dinner|meal|breakfast|spicy|mild|vegetarian|veg|jain|"
                  r"eggetarian|rupees|rs|inr|" + COUNT + r")\b", " ", text)
    query = " ".join(re.findall(r"[a-z0-9]+", text))
    slots["query"] = {"light": "healthy", "dessert": "desserts"}.get(query, query)
    return slots
