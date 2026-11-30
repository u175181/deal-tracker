# Holiday Deal Tracker — Legacy Wood Works & Beyond

Tracks deals at **Amazon, Costco, BJ's and Walmart** for:
- **Laser engraving (xTool S1):** basswood/walnut sheets, slate & cork coasters, acrylic, metal cards, transfer tape, S1 accessories
- **Woodworking & charcuterie:** hardwood, mineral oil, board butter, Titebond III, sanders, discs, clamps, router bits, epoxy, handles/feet
- **3D printing (Bambu P2S):** PLA, PETG HF, silk PLA, AMS, nozzles, PEI plates, dryers, the P2S itself
- **Anything else you add** from the page (new categories are created automatically)

## Why it costs zero Claude usage
Updates run on **GitHub Actions** (free) using a plain Python script. No AI is involved after setup.
Every 3 hours it:
1. Reads Slickdeals' public deal feeds for each item's search words and keeps only deals at the 4 stores.
2. Checks the price on any product links you've added and saves a daily price history.
3. Saves everything to `data.json`, which the page reads.

## One-time setup (about 10 minutes)
1. Make a free account at github.com if you don't have one.
2. Create a **new public repository** named `deal-tracker` (GitHub Pages is only free for public repos; the watchlist will be visible to anyone with the link, nothing personal is in it).
3. Upload every file in this folder, keeping the `.github` and `scripts` folders. (On the repo page: **Add file → Upload files**, drag the whole folder in.)
4. **Settings → Pages →** Source: *Deploy from a branch*, Branch: `main`, folder `/ (root)` → Save.
5. **Settings → Actions → General →** Workflow permissions: *Read and write permissions* → Save.
6. **Actions** tab → enable workflows if asked → **Update deals → Run workflow** for the first refresh.
7. Open `https://<your-username>.github.io/deal-tracker/` and bookmark it (on a phone: *Add to Home Screen*).

## Using it
- **Track an item:** press *+ Track an item*, fill it in, press *Save to tracker*. A pre-filled GitHub issue opens: press **Create**. About a minute later the item is on the list. Only you (the repo owner) can change the list.
- **Get price history:** edit an item and paste product links from any of the 4 stores.
- **Target price:** items at or under target get a red **DEAL** stamp and float to the top.
- **Remove an item:** tap *Remove* on its card twice, then **Create** on the issue.
- **Remove a category:** pick the category's chip at the top, tap the red *Remove "…" category* button twice, then **Create**. This also removes every item in that category.
- Tap any store box to open that product (or a store search) live.

## Honest limitations
- Stores fight bots. Costco and BJ's often block automatic price checks, and Amazon/Walmart sometimes do. Those boxes show *check live*; the Slickdeals feed still catches posted deals there.
- Costco and BJ's in-warehouse prices aren't online, so they only appear when someone posts them.
- GitHub runs scheduled jobs "about" on time; delays of 10–30 minutes are normal.
- Always confirm the price at checkout.

## Files
| File | What it does |
|---|---|
| `index.html` | The tracker page |
| `watchlist.json` | Items, categories, target prices, links (edit by hand too, if you like) |
| `data.json` | Latest deals and prices, written by the robot |
| `scripts/update.py` | Fetches deals and prices |
| `scripts/manage_watchlist.py` | Applies add/edit/remove requests |
| `.github/workflows/` | The schedule and the add/remove automation |
