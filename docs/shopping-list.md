# Shopping list: what the best apps do and what Fuelweek does

Benchmarked December 2026 against AnyList, Paprika 3, Plan to Eat, Samsung Food, Prepear, eMeals,
FoodiePrep, Listonic and the Woolworths and Coles apps. (Mealime closed on 21 October 2026.)

| Feature | Best in market | Fuelweek |
|---|---|---|
| List made from the week's meals | All meal planners | Yes, with as-bought amounts (raw chicken, dry rice, whole mango) |
| Merge the same food across meals | Most (Plan to Eat "not always") | Yes, one line per food per shop |
| Grouped by aisle | All | Yes, 13 aisles |
| Aisle order per store | AnyList, Plan to Eat | Yes, saved per store |
| Freshness: when to buy | Nobody | Main shop + dated top-up shops, fewest trips; freeze notes for meat and fish |
| Tick off, kept between sessions | All | Yes, saved on the server, ticked items sink to the bottom, hide/clear ticked |
| Household sharing, live | AnyList, Plan to Eat, FoodiePrep, Samsung Food | Yes: invite code, one list for the house built from **every member's plan**, ticks show "Ticked by" within 5 s |
| Works offline | AnyList | Yes: last list cached on the phone, ticks and edits queued and sent when back online, safe to resend |
| Add your own items | All | Yes, free text: "2 L milk", "a dozen eggs", "2 x 400g cans tomatoes" |
| Merge own items with plan items, convert units | Paprika, AnyList (same unit) | Yes: "500 g chicken" adds to the plan's chicken line; g/kg and mL/L convert |
| Edit amount, add a note, move aisle, remove, put back | AnyList, Paprika | Yes |
| Pantry: things you already have | FoodiePrep, Prepear (staples), Paprika (manual) | Yes: staples never listed; amounts you have come off the list, earliest meal first, only while still fresh |
| "Already have it" | Mealime | Yes, and it goes into the pantry so later weeks know |
| Leftovers from a bigger pack | Nobody | Yes: tick with "bought 1 kg", the unused part goes to the pantry for next week (if it keeps) |
| Re-plan mid-week keeps your list | Rare | Yes: ticks, notes and own items survive; if the new plan needs more of something bought, a "more" line appears |
| Prices and a cost estimate | Woolworths/Coles apps (their own prices) | Your own prices (what you paid), remembered per food and per store. No legal price feed exists (see below) |
| Find the item at the supermarket | Woolworths/Coles apps | "Find at Woolworths / Coles" opens the store's own search for that item |
| Send to a supermarket cart | US apps via Instacart/Walmart/Kroger | **Not possible in Australia yet** (see below) |
| Share as text (Messages, WhatsApp, Notes, Reminders) | Most | Yes, the phone's share sheet |
| Share link for people without the app, print | Plan to Eat (email/print) | Yes: a web link anyone can tick and add to, printable, can be turned off or replaced |
| Free | AnyList, Listonic free tiers | The list, pantry, household and sharing are free; Plus fills it from your weekly plan |

## Why there's no "add to cart" or live prices

- Woolworths and Coles publish no cart or price API for other apps. Coles adds recipes to carts
  through Northfork (a paid B2B deal). Woolworths' own assistant (Olive, on Google Gemini) fills
  carts only inside the Woolworths app. Both are partnership conversations for later.
- The ACCC recommended in March 2025 that the big supermarkets be made to publish live prices
  through APIs. As of December 2026 that hasn't been required, so the only honest price source is
  what the household paid.
- Unofficial cart fillers and price scrapers break often and likely breach the stores' terms. Not used.

## Not in this version

- Voice (Siri/Alexa) and Apple Watch.
- Scanning a barcode to add an item to the list (barcode lookup exists for tracking).
- Push notifications when someone in the household changes the list (the app checks every 5 s while open).
- Accounts are still a device token; the share link and household work without email sign-in.
