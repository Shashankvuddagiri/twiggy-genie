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
    if re.search(r"\b(?:menu|status|track|checkout|preview)\b", message):
        if "menu" in message:
            return "menu"
        if "checkout" in message or "preview" in message:
            return "preview"
        return "track"
    if re.match(r"^(?:please )?(?:order|add|find|get|recommend|suggest)\b", message):
        return "search"
    if re.search(r"\b(basket|cart)\b", message):
        if not re.search(r"\b(add|put)\b", message):
            return "cart"
    if re.match(r"^(?:do you have|can i get|can i have|i feel like|i fancy) ", message):
        return "search"
    model = classifier()
    scores = model.decision_function([message])[0]
    return str(model.classes_[scores.argmax()]) if scores.max() > -0.15 else "search"


NUMBERS = dict(zip("one two three four five six seven eight nine ten".split(), range(1, 11)))
COUNT = r"\d+|" + "|".join(NUMBERS)
ALLERGEN = r"peanuts?|tree[ _-]?nuts?|dairy|milk|gluten|soy(?:a)?|shellfish|eggs?|nuts?"
LIMIT = (r"(?:under|below|within|up to|max(?:imum)?|budget(?: of| is)?|less than|at most|"
         r"no more than|not more than|cheaper than|spend)\s*(?:₹|rs\.?|inr)?\s*(\d+)\b")
TIME = r"(?:in|within|under|arrives in|delivered in)?\s*(\d+)\s*min(?:ute)?s?\b"
CUISINES = {"south indian", "north indian", "chinese", "healthy", "street food", "seafood", "desserts"}


def number(word):
    return int(word) if word.isdigit() else NUMBERS[word]


def normalize(message):
    message = message.strip().strip('“”‘’"\'').strip()
    text = " ".join(message.casefold().replace("’", "'").split()).strip(".!? ")
    text = re.sub(r"(?<=\d),(?=\d{3}\b)", "", text)
    text = re.sub(r"^(?:(?:hey|hi|hello)(?: genie)?|genie|please|could you|would you|can you|kindly)[, ]+", "", text)
    text = re.sub(r"^(?:please|could you|would you|can you|kindly)[, ]+", "", text)
    text = re.sub(r"[, ]+(?:please|thanks|thank you)$", "", text)
    text = re.sub(r"\b(?:half an hour|half hour|30 mins?)\b", "30 minutes", text)
    text = re.sub(r"\b(?:biryani|biriyani|briyani|biryaani)s?\b", "biryani", text)
    text = re.sub(r"\b(?:dosas?|dosai|dosey)\b", "dosa", text)
    text = re.sub(r"\b(?:a couple of|a pair of)\b", "two", text)
    text = re.sub(r"\b(?:idlis|parathas|samosas|salads|thalis)\b", lambda m: m[0][:-1], text)
    text = re.sub(r"\b(?:panner|panir)\b", "paneer", text)
    text = re.sub(r"^(?:bhai|yaar|genie)[, ]+", "", text)
    text = re.sub(r"\b(?:zara|thoda|thodi|yaar)\b", " ", text)
    text = re.sub(r"\b(?:mat|nahi|nahin|nhi)\b", "do not", text)
    text = re.sub(r"\b(?:se kam|ke neeche|ke andar)\b", "ke andar", text)
    text = re.sub(r"\b(?:dikha do|dikha de|dikhana|mil sakta hai|khana hai)\b", " ", text)
    text = re.sub(r"\b(?:cart|basket) (?:mein|me|mai) (?:daal|dal|add) (?:do|karo|kar do)\b", "add", text)
    text = re.sub(r"\b(?:add kar do|add karo|daal do|dal do)\b", "add", text)
    text = re.sub(r"\b(?:pehla|pehli|pahla)\b", "first", text)
    text = re.sub(r"\b(?:dusra|doosra|dusri|doosri)\b", "second", text)
    text = re.sub(r"\b(?:teesra|teesri)\b", "third", text)
    text = re.sub(r"\b(?:wala|wali|waala)\b", "one", text)
    text = re.sub(r"\b(?:isko|ise|yeh|ye|usko|yahi|wahi)\b", "it", text)
    # Hindi "do" is also an English verb and a Hindi imperative.
    text = re.sub(r"\bdo (?=plates?\b|servings?\b|kar\b|portions?\b|dosa\b|idli\b|paratha\b)", "two ", text)
    hindi_numbers = {"ek":"one","teen":"three","chaar":"four","char":"four","paanch":"five"}
    text = re.sub(r"\b(ek|teen|chaar|char|paanch)\b", lambda m: hindi_numbers[m[1]], text)
    text = re.sub(r"\b(?:plates?|servings?) kar do$", "kar do", text)
    text = re.sub(r"\b(?:sabse|sab se) (?:sasta|sasti|cheap)\b", "cheapest", text)
    text = re.sub(r"\b(?:sasta|sasti|kam daam)\b", "cheaper", text)
    text = re.sub(r"\b(?:sabse |sab se )?(?:jaldi|fast) (?:aayega|ayega|milegi|milega|delivery)\b", "fastest", text)
    text = re.sub(r"\b(?:peanuts?|dairy|gluten|soy|eggs?|nuts?) ke bina\b",
                  lambda m: "without " + m[0].split()[0], text)
    text = re.sub(r"\b(?:kam teekha|kam tikha)\b", "mild", text)
    text = re.sub(r"\b(?:mujhe|dikhao|chahiye|batao|kuch)\b", " ", text)
    text = re.sub(r"\b(\d+)\s*(?:rs|rupees)?\s*ke (?:andar|neeche)\b", r"under \1", text)
    text = re.sub(r"\b(?:teekha|tikha)\b", "spicy", text)
    text = re.sub(r"\b(?:bina|without any)\b", "without", text)
    text = re.sub(r"\b(?:i'm|i am) (?:really )?(?:hungry for|in the mood for|craving)\b", "", text)
    text = re.sub(r"^(?:i'd like to|i want to|let's) ", "", text)
    text = " ".join(text.split())
    text = re.sub(r"^(?:mera |meri |my )?(?:cart|basket)(?: kya hai| mein kya hai| me kya hai)?$", "show my cart", text)
    text = re.sub(r"^(?:it |quantity )?(one|two|three|four|five) kar do$", r"make it \1", text)
    text = re.sub(r"^(it|(?:first|second|third|cheapest|fastest)(?: one)?) add$", r"add \1", text)
    text = re.sub(r"^(?:kaun sa |kaunsa |konsa |which one )?(cheapest|fastest|cheaper)(?: one)?(?: kaunsa| konsa| kaun sa)?(?: hai| aayega| ayega)?$", r"\1", text)
    text = re.sub(r"^(?:it |cart se )?(?:hata do|remove karo)$", "remove it", text)
    text = re.sub(r"^(?:iska |it |iski )?(?:price|daam|kitne ka hai|kitna hai|price kya hai)$", "how much", text)
    text = re.sub(r"^(?:kitni der|kitna time)(?: lagega| lagegi)?$", "how long", text)
    text = re.sub(r"^(?:is it|how) (?:hot|spicy)(?: is it)?$", "how spicy", text)
    text = re.sub(r"^(?:what about |how about |can i see )(?:the )?(first|second|third|last)(?: one)?$", r"\1", text)
    text = re.sub(r"^(?:put|add) (?:that|this|it)(?: one)? (?:in|into|to) (?:the |my )?(?:basket|cart)$", "add it", text)
    text = re.sub(r"^(?:which|what) (?:one |option )?(?:costs the least|is least expensive)$", "cheapest", text)
    text = re.sub(r"^(?:which|what) (?:one |option )?(?:gets here|arrives|comes) (?:first|soonest|earliest)$", "fastest", text)
    text = re.sub(r"^(?:i'll go with|go with|put) (?:the )?(first|second|third|last|cheapest|fastest)(?: one)?(?: in my cart)?$", r"add \1", text)
    text = re.sub(r"^(?:make that|change (?:the )?quantity to|can we make it) (\w+)$", r"make it \1", text)
    return text


def exclusions(text):
    avoid = set()

    def collect(match):
        for item in re.findall(r"\b(?:" + ALLERGEN + r")\b", match[0]):
            if item.startswith("nut"):
                avoid.update(["peanut", "tree_nut"])
            elif item.startswith("tree"):
                avoid.add("tree_nut")
            else:
                avoid.add({"milk":"dairy", "soya":"soy"}.get(item, item.rstrip("s")))
        return " "

    item = r"(?:" + ALLERGEN + r")\b"
    group = item + r"(?:\s*(?:,|and|or|&|/)\s*(?:and\s+)?" + item + r")*"
    text = re.sub(r"\b(?:(?:without|no|avoid|allergic to|allergy to|exclude|free of|skip|"
                  r"can't eat|cannot eat)\s+(?:any )?" + group + r"|" + group +
                  r"(?:[ -]free| allergies?| allergy))\b", collect, text)
    return text, sorted(avoid)


def extract(message, previous):
    """Read only explicit constraints. The MCP server also applies saved restrictions."""
    text = message
    eta = re.search(TIME, text)
    text = re.sub(TIME, " ", text)
    text = re.sub(r"(?:₹|rs\.? |inr )?(\d+)\s*(?:rupees )?(?:or less|max|or below)\b", r"under \1", text)
    limit = re.search(LIMIT, text)
    budget = int(limit[1]) if limit else None
    if budget is not None and not 0 < budget <= 2147483647:
        raise ValueError("What positive budget in rupees should I use?")
    text = re.sub(LIMIT, " ", text)
    text, avoid = exclusions(text)
    text = re.sub(r"\bnon[ -]veg(?:etarian)?\b", "nonveg", text)
    diet = None
    for term, label in (("jain", "jain"), ("veg(?:etarian)?", "veg"), ("eggetarian", "eggetarian")):
        if re.search(r"\b" + term + r"\b", text):
            diet = label
            break
    rules = combine(Restrictions(**previous), Restrictions(diet=diet, allergens=avoid, budget=budget))
    slots = {"restrictions": rules.model_dump(exclude_none=True)}
    if eta:
        if not int(eta[1]):
            raise ValueError("How many minutes do you have for delivery?")
        slots["max_eta_minutes"] = int(eta[1])
    mild = r"\b(?:mild|not (?:too )?spicy|less spicy|low spice|no spice|non[- ]spicy)\b"
    if re.search(mild, text):
        slots["max_spice"] = 2
        text = re.sub(mild, " ", text)
    elif "spicy" in text:
        slots["min_spice"] = 4
    # Remove the destination before capturing a restaurant name and its numeric suffix.
    text = re.sub(r"\s+(?:in|into|to) (?:(?:my|the) )?(?:cart|basket)$", "", text)
    named = re.search(r"\b(?:from|at)\s+([^,]+)", text)
    if named and not re.fullmatch(r"(?:south|north|east|west) india", named[1].strip()):
        slots["restaurant"] = named[1].strip()
        text = text[:named.start()]
    qty = re.search(r"\b(" + COUNT + r")\b", text)
    slots["quantity"] = number(qty[1]) if qty else 1
    if not 1 <= slots["quantity"] <= 10000:
        raise ValueError("How many servings would you like?")
    text = re.sub(r"\b(?:for the office|(?:in|into|to) (?:my|the) (?:basket|cart)|i am|i'm|i want|i'd like|"
                  r"i feel like|in the mood for|looking for|i need|i love|craving|can i (?:get|have)|"
                  r"do you have|what about|how about|anything else|near me|nearby|around here|options?|"
                  r"restaurants?|places?|is there|any|actually|instead|also|only|keep it|make it|"
                  r"can you|show me|find|recommend|suggest|please|order|add|get|bring|me|my|some|"
                  r"something|anything|nice|good|a|an|the|for|of|and|with|that|food|dishes|dish|"
                  r"servings?|portions?|plates?|people|today|tonight|lunch|dinner|meal|breakfast|spicy|mild|vegetarian|veg|jain|"
                  r"eggetarian|rupees|rs|inr|" + COUNT + r")\b", " ", text)
    # A common description of dosa, also useful when the planner is offline.
    rice_crepe = re.search(r"\brice (?:crepes?|pancakes?)\b", text)
    query = " ".join(re.findall(r"[a-z0-9]+", text))
    if rice_crepe and ("south indian" in text or "south india" in text or "fermented" in text):
        query = "dosa"
    query = {"light":"healthy", "dessert":"desserts", "sweet":"desserts",
             "sweets":"desserts",}.get(query, query)
    if query in CUISINES:
        slots["cuisine"], query = query, ""
    slots["query"] = query
    slots["dish_only"] = bool(query) and not re.fullmatch(r"r\d{3}|.+ \d+", query)
    return slots
