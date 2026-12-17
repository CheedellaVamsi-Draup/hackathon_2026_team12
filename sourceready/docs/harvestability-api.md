# Harvestability API

Send a link to a profile source. The API says whether we can collect it, how much work it is,
and why. It is for profile sources only.

## Start it

You need Python 3.12.

```bash
make setup
```

```bash
make backend
```

`make setup` also installs the dashboard, which needs Node 22.12 or newer. The API runs at
http://localhost:8000. You can try it in the browser at http://localhost:8000/docs. It needs no key.

## Check a link

`POST /api/harvestability`

```bash
curl -s -H 'Content-Type: application/json' -d '{"url":"https://www.tdlr.texas.gov/dbproduction2/ltlicfile.csv"}' http://localhost:8000/api/harvestability
```

It opens the link live. Most checks take 2 to 10 seconds, and a slow site can take a minute, so
show a loading message.

```json
{
  "url": "https://www.tdlr.texas.gov/dbproduction2/ltlicfile.csv",
  "kind": "file",
  "result": "easy",
  "needs_approval": true,
  "reason": "One file holds the data, so no harvesting is needed. The site asks bots not to fetch it, so a person must approve it first.",
  "facts": [{ "label": "Size", "value": "191 MB" }, { "label": "Effort", "value": "One download" }],
  "checks": [{ "name": "File or API", "status": "pass", "detail": "Direct CSV download." }],
  "checked_at": "2026-12-17T05:36:03.907159Z"
}
```

This example is shortened. There are always six checks, in the same order.

## What to show

| Field | Values | What to do with it |
|---|---|---|
| `result` | `easy` | It can be collected |
| | `medium` | It can probably be collected, but it needs a browser or a person's look |
| | `blocked` | Stop. The site has a login or a block, or does not allow bots |
| | `unknown` | We could not open it. Offer "Try again", and don't call it blocked |
| `already_collected` | `true` or `false` | When `true`, Draup already has this source. The result is always `easy`. Show "Can harvest" and "Already in Draup" |
| `needs_approval` | `true` or `false` | When `true`, show "Needs approval" next to the result and stop until a person approves |
| `kind` | `file` or `page` | For a file, the next step is uploading a sample in column mapping |
| `reason` | text | Show it under the result |
| `facts` | list of `label` and `value` | Show as headline numbers. The list can be empty |
| `checks` | `pass`, `warn`, `fail`, `not_checked` | Show as a list with an icon for each |

Show the text as it is. Use `result`, `status` and `needs_approval` in your code, not the wording,
because the wording may change.

## Errors

| Status | When | What you get |
|---|---|---|
| 422 | The link is not valid or points to a private address | `detail` is a message you can show |
| 422 | `url` is missing or empty | `detail` is a list, so show your own message |

A site that is down is not an error. It returns 200 with `"result": "unknown"`.

## Build without the internet

`GET /api/harvestability/examples` returns four saved results: Texas licences, Google Scholar, a
public directory and LinkedIn. Each has `name`, `invented` and `result`, where `result` has the shape above. The public
directory is invented (`"invented": true`), so label it that way. Use these for the demo if the
network fails.

## In our dashboard

The screen is `frontend/src/pages/HarvestPage.tsx`, and it is the home page. The functions and types are ready in `frontend/src/lib/api.ts` and `types.ts`:

```ts
const result = await api.checkHarvestability(url)
const examples = await api.harvestabilityExamples()
```

A page on another local port can also call the API directly.

## What it does and doesn't do

- It reads `robots.txt` first, and opens at most three pages with a one-second pause between requests.
- It knows the sources Draup already collects (Doximity, Google Scholar, Healthgrades and CMS) and never
  calls them blocked. What the site said still shows as a warning. The list is in
  `backend/app/harvest/known.py`.
- It never logs in, solves a CAPTCHA or gets around a block.
- It doesn't open a real browser. When a page needs one, it says so, and the time is a rough estimate.
- It finds fields by their labels, so it can miss fields on pages without labels. Those come back as
  `medium` for a person to check.
- It doesn't read the site's terms of use. A person still has to.

Run `make check` to test it on made-up sites.
