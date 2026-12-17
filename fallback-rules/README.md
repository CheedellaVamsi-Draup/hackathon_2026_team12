# Fallback rules for column mapping

To try them: `python3.12 try_it.py your_file.csv`. The paths at the end are for the main project,
where these rules are already connected; here they are in `fallback_rules/`.

When the AI can't be reached, these rules decide where each source column goes. They use no AI,
key or internet, and the same file always gives the same answer.

## When they run

The app tries the AI first. It uses the rules when:

- the AI package is not installed
- AWS access is missing or has expired
- the gateway tunnel is not running
- the AI call fails or its answer can't be read

The result has `"method": "rules"`, and `method_note` says why. The screen shows both.

## How a column is decided

Each column ends as **map**, **skip** or **review** (a person decides). The first rule that fits wins:

1. **Almost empty:** under 5% of rows have a value, so skip it.
2. **Name and values:** the column name is matched to our columns, then the values are checked.

   | What we see | Score | Result |
   |---|---|---|
   | The name fits and at least half of the values fit | 0.95 | Map, high confidence |
   | The name fits, but the values don't settle it | 0.60 | Map, medium confidence |
   | The name fits, but over half of the values look wrong | 0.15 | Not mapped. Skip if rule 3 fits, otherwise review |

   A column under 30% filled never gets high confidence.
3. **Known not needed:** contact details, street and mailing addresses, admin flags, internal codes,
   helper columns and record-keeping dates are skipped.
4. **Anything else:** review.

Value types we recognise: email, link, date, ZIP code, number, phone, business name, person name, code and text.

## When several columns fit the same place

- The best one wins: a strong match first, then the same group of columns as the company, then the fullest.
- Parts are kept together, such as first name + last name, or city + state.
- A location part is skipped when it has under 30% as many values as the main one.
- The others are skipped, and the reason names the column that won.

## Special cases

- **No job title column:** use specialty, or else the licence type, with medium confidence and a warning.
- **Location:** chosen after the company, so both come from the same group (for example, both "business" columns).
- **Company repeats the person's name** in over 5% of rows: lower to medium confidence and warn.

## Checks on the whole file

These also run when the AI does the mapping, on up to 50,000 rows:

- how many names look like businesses
- rows with more or fewer values than the header
- which column, or pair of columns, is unique and could be the key
- which key columns are missing: name, job title, company or location

## Results so far

| File | Right | Wrong | For a person |
|---|---|---|---|
| Texas sample with invented people (23 columns) | 23 | 0 | 0 |
| Real Texas sample, 2,000 rows (23 columns) | 22 | 1 | 0 |
| Invented CMS-style file (22 columns) | 20 | 0 | 2 |
| Invented file with misleading names (8 columns) | 3 | 0 | 5 |

"Right" means it matches the mapping made by hand. The one difference is business ZIP: the rules
keep it and the hand-made mapping doesn't. The rules were adjusted using these files, so expect
more columns to need review on a new source.

## Limits

- They know 17 profile columns. The AI's list is longer.
- They read column names in English and flat CSV files only, not nested JSON.
- An unusual column name goes to review, even when the values are clear.

## Where to change them

| File | What it holds |
|---|---|
| `backend/app/mapping/targets/profile.json` | Our columns, the names that match them, and the skip list. Most changes go here |
| `backend/app/mapping/engine.py` | The scoring and special cases |
| `backend/app/mapping/profiler.py` | Reads the CSV and recognises value types |
| `backend/app/ai_mapping/adapter.py` | Tries the AI, then falls back to the rules |

After a change in the main project, run `make check`.
