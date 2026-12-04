# DataDashboard

An interactive dashboard of the DCDS monthly statistics for 2026. It has three tabs:

- **Activity**: the DCDS tab's monthly figures (digitization, accessibility, acquisitions,
  institutional repository, reference and more), with headline totals, a chart you can
  switch between bars, lines and running totals, a small chart per metric, and a data table.
- **Storage**: terabytes held at each storage location at the end of each month,
  stacked into a total or shown as one line per location.
- **Preservica**: what Preservica holds (assets, files, collections, terabytes), breakdowns
  by kind, file type, collection and storage tier, integrity checks, and any metric over time.

The figures load live from the **DCDS**, **Storage** and **Preservica** tabs of the
`DCDS_stats_2026` Google Sheet, through each tab's "Publish to web" CSV link. If the sheet
can't be reached, the dashboard falls back to a saved copy of the figures built into the
page (as of 9 November 2026).

## What's here

| Path | What it is |
| --- | --- |
| `dashboard/dcds-dashboard.html` | The complete dashboard as one self-contained page, for hosting on a website. |
| `dashboard/embed-snippet.html` | An iframe snippet for putting that page on another web page, with options for opening on one tab. |
| `libguides/piece-01-of-11.txt` … `piece-11-of-11.txt` | The same dashboard split into 11 plain-text pieces of under 8,000 characters, for LibGuides. |
| `libguides/HOW-TO-ADD-TO-LIBGUIDES.txt` | Step-by-step instructions for adding the pieces to a guide page. |
| `tools/split_for_libguides.py` | Builds the LibGuides pieces from `dashboard/dcds-dashboard.html`. |

## Using it

**On a website:** upload `dashboard/dcds-dashboard.html` and embed it with the snippet in
`dashboard/embed-snippet.html`. Add `#storage` or `#preservica` to the address to open on
that tab, or `#activity-only`, `#storage-only` or `#preservica-only` to show one tab without
the tab bar.

**In a LibGuide:** follow `libguides/HOW-TO-ADD-TO-LIBGUIDES.txt`. Each piece goes into its own
Media / Widget item; all 11 must be on the same page, and the dashboard appears where piece 1 is.
The pieces are scoped so they can't change the guide's own styles or break its jQuery.

## Keeping it up to date

- **New figures** need no changes here: they appear within a few minutes of being entered
  in the sheet (Google refreshes published links every few minutes).
- **A month counts as reported** once at least a quarter of the DCDS metrics that have figures
  show a value for it, so a single early entry doesn't make every other metric show 0.
- **Layout changes** (adding, renaming or moving rows or tabs) can need changes to
  `dashboard/dcds-dashboard.html`. After changing it, rebuild the LibGuides pieces and replace
  all of them in the guide at once, because pieces from different builds don't fit together.

## Rebuilding the LibGuides pieces

Requires Python 3 and Node.js.

```sh
npm install
npm run libguides            # writes libguides/piece-NN-of-NN.txt
# or choose a different character limit per piece:
python3 tools/split_for_libguides.py dashboard/dcds-dashboard.html libguides 6000
```

The minifier is pinned (terser 5.44.1) so that rebuilding an unchanged dashboard reproduces
the committed pieces exactly.

## Not yet done

- The Preservica tab's published CSV link isn't set, so that tab shows the saved copy until it
  is added to `LIVE_SOURCES` near the top of the script in `dashboard/dcds-dashboard.html`.
- The saved copy of the figures inside the page (the `let DATA = …` block) is a snapshot and
  isn't refreshed automatically.
