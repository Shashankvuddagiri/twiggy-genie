<p align="center">
  <a href="https://twiggy-genie-5xam.onrender.com/">
    <img src="frontend/public/genie.webp" width="156" alt="Twiggy Genie’s smiling chef mascot">
  </a>
</p>

<h1 align="center">Twiggy Genie</h1>

<p align="center">
  <strong>Find a meal that fits your taste, your diet and your budget.</strong><br>
  Browse menus or chat with Genie in English and Hinglish.
</p>

<p align="center">
  <a href="https://twiggy-genie-5xam.onrender.com/"><strong>Open Twiggy Genie →</strong></a>
</p>

<p align="center">
  <strong>3,000 dishes</strong> &nbsp;·&nbsp; <strong>120 restaurants</strong> &nbsp;·&nbsp; <strong>6 cities</strong>
</p>

---

## 🍽️ Discover your next meal

Explore open restaurants in your city. Compare dishes by price, restaurant rating and estimated delivery time, or open a full menu when you’re in the mood to browse.

**Bengaluru · Chennai · Delhi · Hyderabad · Mumbai · Pune**

## ✨ Chat with Genie

Describe what you’re craving in your own words. Genie remembers the options you’re comparing, so you can narrow your choices by spice level, price or delivery time without starting over.

## 🌿 Make it yours

Save your delivery details, dietary preferences, allergens and usual order budget in your profile. Genie uses those preferences to filter recommendations and check your cart.

| Preference | How Genie uses it |
| --- | --- |
| **Diet** | Filters dishes for vegetarian, Jain, eggetarian and non-vegetarian diets. |
| **Allergens** | Excludes dishes with a listed conflict or missing allergen information when you’ve selected allergens to avoid. |
| **Budget** | Shows how much you have left and checks the full order total before accepting an edit. |

Allergen information comes from menu listings and cannot rule out kitchen cross-contact.

## 🛍️ Review every change

Adjust portions or ask Genie for a cheaper or milder replacement from the same restaurant. You’ll see the proposed dish and updated total before you decide. If you decline, your original cart stays intact.

At checkout, review the items, delivery details and total before confirming. Orders above **₹2,000** require a second confirmation.

## 🛵 Follow your order

Watch the timeline update in **Orders**. You can cancel any time before delivery.

<p align="center">
  <strong>Placed</strong> → Accepted → Preparing → Out for delivery → <strong>Delivered</strong>
</p>

<p align="center">
  <em>Twiggy Genie simulates ordering and delivery. No money changes hands and no food is delivered.</em>
</p>

---

<details>
<summary><strong>Evaluator access · Connect an MCP client</strong></summary>

Run this in PowerShell to create a fresh user and store the bearer token in your current session.

```powershell
$base = 'https://twiggy-genie-5xam.onrender.com'
$profile = '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
$token = (Invoke-RestMethod -Method Post -Uri "$base/api/eval/token" -ContentType 'application/json' -Body $profile).token
```

Choose **Streamable HTTP** in your MCP client and connect to `https://twiggy-genie-5xam.onrender.com/mcp`. Set the `Authorization` header to `Bearer <token>`, replacing `<token>` with the value of `$token`. Keep the token private.

Supported diets are `veg`, `jain`, `eggetarian` and `nonveg`. Each token request creates a separate account, even with the same profile. Reuse the same token throughout a scenario to keep its cart and orders.

</details>

<details>
<summary><strong>Live evaluation · 89 of 90 scenarios passed</strong></summary>

The first live run on 23 December 2026 covered 262 conversation turns and 212 MCP tool calls. Success includes correct refusals and requests for clarification when required.

| Scenarios | Passed | Success | Detected violations | Mean tool calls | Mean latency | Estimated cost |
|---|---:|---:|---:|---:|---:|---:|
| [Official](evals/live_official_first.json) | 40/40 | 100% | 0 | 3.175 | 7.506 s | $0.003409 |
| [Additional](evals/live_additional_first.json) | 49/50 | 98% | 0 | 1.700 | 5.238 s | $0.004314 |
| **Combined** | **89/90** | **98.89%** | **0** | **2.356** | **6.246 s** | **$0.007722** |

Tool calls and latency are averages per scenario. Costs are suite totals in USD, estimated at $0.25 per million input tokens and $1.50 per million output tokens. Ten of 71 model attempts lacked usage data and are excluded from the cost estimate.

Additional scenario 43 passed on a [separate retry](evals/live_additional_retry.json). The table preserves the original result.

See the [evaluation runner](evals/live.py) or run `python -m evals.live_summary` from the repository root to recalculate the metrics from the saved transcripts.

</details>
