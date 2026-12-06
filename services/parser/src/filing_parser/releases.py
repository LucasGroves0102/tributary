"""Quarterly figures of a foreign filer's results release (a 6-K's own tables; migration 165).

A company filing 20-F or 40-F reports its quarters only in 6-K results releases, which Tributary
stores (095: ops.results_release) and the parsers split into a "6-K" section and its EX-99.x
exhibits, tables in silver.filing_tables (rule 11). This reader takes a release's headline figures
from those stored tables, independently of any XBRL, for gold to read where no XBRL figure of the
metric ends near the period (gold.usable_facts, 165: after every tag, checked against the
company's own 20-F/40-F). Pure: no I/O (index.py reads the tables and writes
silver.release_figures). Reuses statements.py's cells, numbers, dates and words: a change there is
a change here too. The rules; bump READER with any change (the catch-up kind 'releases' then
re-reads every stored 6-K):

1. Cells and numbers: statements.py rule 1. A data row's label is its first non-empty cell.
2. Periods. A period cell is a head cell naming a date (statements.py's, or one with a Spanish month
   English doesn't share, abbreviated or in full: "Ene.", "Abr.", "Ago.", "Set.", "Dic.",
   "diciembre", as SQM's "For the twelve months ended Dic. 31," and América Móvil's "Sep'16 |
   Dic'15"; a numeric one only when it reads one way: "9/30/2026", "30.09.2026", "2026-09-30"; a
   cell of a month and two digits alone, "Sep 26", "Dec-21", "Mar '22", that month's end in that
   year, unless the year is after the release's: then the digits are the month's day, its year a
   head row's below: "December 31" over "2015 | 2014" is no December 2031), one year, or a quarter,
   half or nine months by label ("Q3 2026", "3Q26", "Q3'26", "Q3 FY26", "third quarter 2026", "H1
   2026", "1H26", "first half 2026", "9M26"; a quarter in Roman numerals too, "IIIQ 18"); head cells
   above it naming at most one year complete it (statements.py rule 2); in a head whose period cells
   are bare years ("2026", "2024 (1)"; not "FQ1 2027"), the period a short line among the 3 before
   the table states ("For the years ended September 30", "For the six and three-month period ended
   June 30") ends its one-year cells (CGI's and Ambev's "2026 | 2025"), unless one of the 3 names a
   part of the company: a segment, "our X business", "our (proportionate) results for" or "for X
   operations for the" (Brookfield Renewable's "our results for corporate for the three months ended
   March 31:"). Its length: statements.py's words, a quarter label 3, "half year" or a half label 6,
   a nine-month label 9, "full year" / "FY26" / "twelve months" 12; with no word of its own, a head
   naming one year by the line before's when it names one ("For the years ended": 12; "For the three
   and six months ended": none). "Year to date" or "YTD" is the months from the fiscal year's start
   to the period's end (Fortis' "Year-to-Date" at June 30: 6), never twelve, and "the same periods
   of previous fiscal years" names no length (BBVA Argentina's "COMPARATIVE WITH THE SAME PERIODS OF
   PREVIOUS FISCAL YEARS" over its June columns: not read, no_length). Columns a head marks as a
   change, a percentage, a variance, constant currency or a convenience translation (Dr. Reddy's
   U.S.$ column) hold no figure. A row whose other numbers aren't each under a period isn't read
   (misaligned), unless it has exactly as many numbers as periods (read in order).
3. Current. The release's period is its period of report, unless no table of figures states a period
   ending within 7 days of it (a 6-K dated by its filing): then the latest such period ending on or
   before it, within 135 days. A 6-K with no period of report, or one after its filing date
   (BrasilAgro's release of 2020-05-07 says 2020-09-30), is dated by its filing. Only periods ending
   within 7 days of the release's period are read: comparatives are other releases' figures. A label
   ends at its fiscal quarter's end (the company's fiscal year end month; "Q3 FY26" of a March year
   is December 2025) or at its calendar quarter's (a March year's "Q3 2025" as September 2025),
   whichever is the release's; in a table where one label is the release's period by its fiscal
   quarter, another is not by its calendar one (CAE's "Q4-2022 | Q3-2022 | Q2-2022 | Q1-2022" of a
   March year: Q4-2022 is January-March 2022, Q1-2022 isn't). A head inside a table (a row and the
   rows below it before the next data row, read as the table's head is) naming another length or
   period over a current column ends the table (CAE's "FY2022 | FY2021" below its "Q4-2022 |
   Q4-2021" rows: the rows below are the year's; GreenPower's "June 30, | March 31, | ..." over
   "2019 | 2019 | ..." below its 2020 quarters), and so does one under a heading row naming another
   length ("FISCAL 2022 YEAR TO DATE" over "Q3-2022 | Q3-2021": nine months). A figure read at a
   label's month end takes the date the release's other figures give that period, within 7 days
   (ATS's "Q2 2025" is September 29, 2024, a 52-53 week quarter), and gives way to the same metric
   read at that date if they agree.
4. Scale, from the table's head, the 8 short lines before it, a heading or units row inside it
   ("Financial position (billions of Canadian dollars)", "Balance sheet | £bn | £bn" scale the rows
   below), the row's own label ("Revenue ($ millions)", "Revenue – R million") or a units cell
   between the row's label and its numbers ("Revenue | M$ | 861.6", "Revenue | Rm | 2,963.1"):
   statements.py rule 4's words; "million(s)" / "thousand(s)" / "billion(s)" / "m" / "bn" /
   "'000(s)" after a currency ("NT$ million", "RMB'000", "€m", "$000s", "€ in '000s", "(in $’000)",
   "(Unit: NT$ million)", "in € millions", "$ United States millions", "in USD and thousands") or
   before one ("in million USD", "millions of $", "millions of Canadian $", "in million pesos", "in
   million euros"); "(million)"; "figures in million(s)"; "in '000", "in 000" ("(in 000, except per
   share amounts)"); "Th" or "K" (thousands) and "MM" (millions) before "$", "US$", "Ch$", "€" or
   "£" ("ThUS$", "ThCh$", "k€", "MM$", "MMCh$"); "M" before "$", "€" or "£" ("M$", "(M$)", "M€")
   millions, except in a release whose tables or the text before them name Chilean pesos (Ch$, CLP),
   where "M$" (not "M€" or "M£") is Chile's thousands (miles) and isn't read ("MUS$" and "MCh$" are
   read nowhere: SQM's MUS$ are millions, Chile's M thousands). A scale of shares, tonnes, customers
   or the like alone isn't money's (ASKs, orders, active clients, a number of cards, a volume); one
   money shares with shares, or money's beside the shares' own, is ("US dollars and shares in
   thousands", "dollar and share amounts in thousands", "$ and shares in millions", "millions of
   U.S. dollars and thousands of shares", "$ in millions and shares in thousands" and "(unaudited;
   millions of Canadian dollars; number of shares in millions)" are millions), and so is one with
   shares only after "except", "other than" or "or on a per share basis" ("other than per share
   amounts, in millions", "In millions of Canadian dollars or on a per share basis unless otherwise
   noted"). With no scale named a figure is read as printed and flagged (scale_named): gold reads it
   only where its size checks out against the company's 20-F/40-F, the check every release's revenue
   and total assets pass.
5. Currency: the one the scale's own text names; else, for a scale a row's label, units cell,
   heading or units row names, the one the table's scale named; else, whether or not the table
   names a scale, one named in the table's head (Orion's "Revenue (million)" under "In EUR (except
   where noted)") when it names one (Materialise's "U.S.$ | € | € | € | €" names none), and where
   the head names none or a bare "$", the nearest of the short lines before the table stating one
   (for "$", one written with "$") and naming nothing else but amounts, figures, expressed,
   presented, stated or reported in, unaudited or a scale, once a tail "except ...", "unless ..."
   or "in accordance with ..." is dropped: in a parenthetical holding no number ("(Expressed in
   Canadian Dollars)", Sigma's "(Expressed in thousands of" / "Canadian dollars)"), after
   "expressed, presented, stated or reported in" or "are in", or the whole line ("U.S. dollars");
   never a line printing an amount ("US$0.6 million"), prose or a name holding a currency's word
   ("could be converted into U.S. dollars", "The Real Brokerage Inc.", "CAD/USD average exchange
   rate") nor a convenience translation's line. A currency is an ISO code or a currency word or
   sign (NT$ TWD, US$ USD, RMB CNY, € EUR, £ GBP, C$ CAD, R$ BRL, Ch$ CLP, R ZAR, ...). A bare
   "$" or "dollars" is "$"; ¥ alone (yen or yuan) and none named are None. Gold reads "$" as the
   company's currency only when that is a dollar currency, None as the company's currency.
6. Lines, by label (statements.py's label_key; dashes read alike; a printed scale, "reported" and a
   footnote digit run into the last word dropped):
     revenue           (total) (net) (operating) revenue(s) / sales (, net) / turnover; revenue(s)
                       from (contracts with) customers; total revenues and other income; (total)
                       net sales and revenues; sales and other operating revenues
     net_income        (net) income / earnings / profit / loss, either way round with "(loss)",
                       for the period / quarter / year, and comprehensive income (loss),
                       attributable to the owners, shareholders, stockholders or equity holders
                       (of the company, the parent ...) or to the parent company (BBVA's "Profit
                       attributable to parent company"); or a row naming them or the parent
                       company under an "attributable to" heading that follows net income (never
                       comprehensive income, nor a heading naming what a label never may:
                       Kinross's "Net earnings (loss) from continuing operations attributable
                       to:"); in a release whose rows name no preferred (or preference)
                       dividends or holders' share, net income attributable to common shares,
                       shareholders, stockholders or equity holders (of the company, by name),
                       and a row naming them under that heading, are the owners' (TELUS's "Net
                       income attributable to Common Shares", Kinross's "Common shareholders"),
                       where the release proves it: a whole net income it prints for the period
                       less the line is nothing or a number printed on a non-controlling
                       interests' row (TELUS's 437 less 428, its statement's 9; United
                       Maritime's (3,507) less (3,501), its "(6)"), or another owners' line
                       prints it alike; unproven, it isn't read (common_unproven: Seanergy's
                       25,565 after its 26,243 with nothing printed between, its preferred
                       dividends; Hydro One's highlights printing only the common line); never
                       "available to" them, nor an owners' line below a line, between it and net
                       income, naming dividends, or preferred or preference shares but not what is
                       attributable to them, and printing a number in its column (after_dividends:
                       Aspen's "Dividends paid on preference shares", GDS's "Cumulative dividend on
                       redeemable preferred shares", then their ordinary shareholders' line; not
                       UBS's "Net profit attributable to preferred noteholders", nor Weibo's
                       "Accretion to redeemable non-controlling interests")
     operating_income  operating income / profit / loss, income / profit / loss from operations,
                       results from operating activities
     total_assets      total assets
   Never a label naming adjusted, underlying, core, non-GAAP or non-IFRS, normalised, recurring, pro
   forma, excluding, before, per share, margin, %, segment, continuing or discontinued operations,
   minority or non-controlling interests, preferred or preference, class, common or average holders,
   "available to", or a joint venture ("JV"), nor one starting "other" (NatWest's "Other owners"
   under "Attributable to:", its preference and other equity holders). Signs: a label naming only a
   loss ("net loss", "total operating loss"), or an owners' row under a heading naming only one
   (Platinum Group Metals' "Loss attributable to: | Shareholders of ..."), reads every number as a
   loss; a row printing one both ways is left out (sign). An owners' row under a heading naming a
   loss before its opposite in parentheses (NexGen's "Loss (profit) attributable to:") reads a plain
   number as a loss and one in parentheses as a profit; a label naming them so reads as printed
   (Edenor's "Operating loss (profit) | (41,125)", Maxeon's "Net loss (income) attributable to the
   stockholders | (1,509)": losses). A number whose parentheses are cells of their own beside it,
   the opening one alone or with a currency sign, is negative (MakeMyTrip's "($ | 34,498.0 | )").
   Revenue and total assets are never zero or less (not_positive). A revenue line followed only by
   other revenue lines ("other revenue(s)", "other sales", "other operating revenue(s)") and then by
   a revenue line is a part of that total: the total is read in the periods it gives, as the 20-F's
   revenue is (STMicroelectronics' "Net sales | Other revenues | Net revenues", Coca-Cola FEMSA's
   "Net revenues | Other operating revenues | Total revenues", Alcon's "Net sales | Other revenues |
   Net sales and other revenues"). A line between naming anything else leaves both (Equinor's
   "Revenues | Net income from equity accounted investments | Other income | Total revenues and
   other income").
7. Tables not read: a part of the company (a parent's, separate or stand-alone statements,
   guarantors, issuers, subsidiaries, segments, joint ventures, associates; "intercompany" rows; a
   row "attributable to parent company" is the owners' line, rule 6, not a parent's statement:
   STMicroelectronics' "Net income (loss) attributable to parent company stockholders"), adjusted,
   pro forma or reconciliation views, and movements (opening and closing balances), by the table's
   head, its short lines before or, for a part of the company by name, anywhere in the 600
   characters before it. A head cell marking a comparative restated is not an adjusted view, unless
   it is over a current column: "(Adjusted, Note 1)", "(Adjusted*)", "IIIQ 17 (adjusted)", "Adjusted
   Three months ended 31 October 2017" (Westport's, Summit's, IRSA's statements); a bare "Adjusted"
   column is one. Nor a table of variances: a head row's label naming an increase and decrease
   ("Increase (decrease) in components of profit or loss:", Hudbay's variance analysis) or
   "Variance" (a head column of changes beside the periods' is rule 2's, CAE's "Variance %"). Nor
   the rows below a heading row (that text alone) or a head row (naming periods) inside a table that
   names a non-GAAP or non-IFRS view ("non-U.S. GAAP" too; never a margin row: PagSeguro's "% Margin
   (non-GAAP)"): STMicroelectronics' "Non-U.S. GAAP (US$ m, except per share data) | Q2 2026 | ..."
   below its U.S. GAAP rows, Thomson Reuters' "Non-IFRS Financial Measures" above its segments'
   revenue. A joint venture's or a share basis's figures too ("Nevada Gold Mines (61.5% basis)",
   Brookfield Renewable's "HYDROELECTRIC OPERATIONS ON PROPORTIONATE BASIS" in the head or a short
   line; "the financial results of the JV ... on a 100% basis" in any of the 3 lines just before the
   table, whatever their length; and the rows below a heading row naming one, "Asanko Gold Mine
   (100% basis)", "AGM JV"). Another entity's figures too: a table whose head or 3 lines before name
   the results, statements, financial information, or assets, liabilities, revenue and expenses of
   an entity the release calls a joint venture, an associate, equity-accounted or part-owned
   ("Cummins Westport Inc. ("CWI") joint venture", "our 50% interest in CWI": "a summary of the
   financial results of CWI", "Selected CWI Statements of Operations Data"), or "summarised
   financial information of" another, or its tenants' sales (IRSA's "Quarterly and cumulative
   tenants' sales": its malls' "Total sales"); and a table under a numbered note on an investment in
   another entity, with no statement title after it ("7. INVESTMENT IN CAUCHARI-OLAROZ PROJECT", "8.
   Long-term investments", "6. SAL DE LA PUNA JOINT VENTURE"). A table titled a convenience
   translation is not read either (Harmony's "(CONVENIENCE TRANSLATION)" US$ statements beside its
   rand ones). An entity's name is also its initials (all its words' first letters, for a name of 2
   to 5 words), which a release may print where it defines them nowhere the tables' text reaches
   (Galiano's "Asanko Gold Mine": "selected financial information of the AGM"). A reconciliation of
   reported amounts to adjusted ones, a head naming one current period with an "As recorded" (or "As
   reported", "Reported") column and an "Adjusted" one (Azul's "4Q24 Non-recurring Adjustments | As
   recorded | Adjustments | Adjusted"), makes any table printing one of its lines' adjusted number,
   and not its reported one, an adjusted view: that table's figures are left out (adjusted) and each
   line the reconciliation gives (revenue, net income, operating income) is read from its "As
   recorded" column instead, in each figure's scale, currency and title (Azul's income statement
   "adjusted for non-recurring items": its operating income is the reconciliation's 1,121.5, not
   1,238.6). A line with nil adjustments keeps its number (revenue 5,545.5).
8. One figure per metric and period (end, length). Net income and operating income only from a table
   that gives the period's revenue as read (a segment's or a subsidiary's table gives another), else
   printed alike in two tables or more (for net income, its whole or its owners' lines alike, the
   two differing by the non-controlling interests: those tables'), a table printed cell for cell as
   an earlier one counting as that one (Brookfield Renewable's Corporate table in EX-99.1 and
   EX-99.3, Suncor's segments' "Financial Highlights"); else none (unanchored). Then net income
   attributable to the parent's owners over the period's other net income figures, but not one under
   a thousandth of the whole its column prints (Galiano's "Net (loss) income attributable to common
   shareholders | (0.02)", a per-share amount, below its "(4,759)" thousand), and a titled table (a
   statement of income, operations, profit or loss, comprehensive income, financial position or
   condition; a balance sheet; an income or earnings statement; "consolidated results", "financial
   highlights") over the rest when it has candidates, and of agreeing ones in a table, one under the
   consolidated columns over one under the parent company's (Telefônica Brasil's "Company |
   Consolidated": its total assets of 101,547,561 thousand, not the parent's 101,259,856, 0.3%
   apart). Candidates agree when every two are within 0.5% of the largest or the coarser one's last
   printed digit (the largest less the smallest: their order doesn't matter; one figure in two
   scales: the most precise is read). Disagreeing ones are left out (ambiguous), as are ones in two
   currencies, but for none named or a bare "$" beside one currency (for "$", one written with "$":
   US, Canadian... dollars, reais, pesos): that one is read (NexGen's "$000s" quarterly table beside
   its "thousands of Canadian dollars" statements), and a bare "$" beside none named, which is read
   as "$" (Genius Sports' statements "in thousands" beside its results of operations "(dollars, in
   thousands)"). Net income or operating income read with no scale named beside the period's revenue
   read with one is left out (unscaled_beside_scaled), unless its own table prints that revenue as
   read (a statement in whole units), and so is one with no scale named where no revenue is read but
   other candidates name one and its table prints none of them as read (Stellantis' owners' lines
   "(179)" beside its statements' (179) million): its scale is unknown.

Every figure keeps where it came from: section, table, row, the cell's column, its label as
printed, the scale and currency read. `left` counts what was left out, by reason. Measured against
the XBRL that ~470 companies' 6-Ks carry, and the 20-F/40-F years of those that carry none:
migration 165's header.
"""

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import date, timedelta
from decimal import Decimal

from filing_parser import statements
from filing_parser.statements import (
    _MONTHS,
    _Cell,
    _cells,
    _date,
    _dates,
    _head,
    _months,
    label_key,
    number,
)

READER = "releases-4"  # rule 2's year to date, Roman quarters, parent company columns and the
#                         period line before a head of years (never one naming a part of the
#                         company); rule 6's common shares (no preferred or preference line printed,
#                         never under a continuing-operations heading, proven by the release's whole
#                         and minority), no owners' line after dividends, owners' rows under a loss
#                         heading (or a loss before its profit), parentheses in cells of their own;
#                         rule 7's restated comparatives, variance tables, initials, tenants' sales
#                         and reconciliations (as recorded); rule 8's owners' lines alike, a reprint
#                         one table, never a per-share amount under the owners' words nor unscaled
#                         beside a scaled line (237: releases-3)

METRICS = ("revenue", "net_income", "operating_income", "total_assets")
INSTANT = frozenset({"total_assets"})
ANCHORED = frozenset({"net_income", "operating_income"})
CURRENT_DAYS = 7
AGREE = Decimal("0.005")
TITLE_LINES, TITLE_CHARS = 8, 150

_YEAR4 = r"(?:19|20)\d{2}"
_YEARS = re.compile(rf"(?<![\d,.$])({_YEAR4})(?![\d,])")
_YEAR2 = r"(?:'|’)?((?:19|20)\d{2}|\d{2})"
_ORDINAL = {"first": 1, "second": 2, "third": 3, "fourth": 4, "1st": 1, "2nd": 2, "3rd": 3,
            "4th": 4}
_QUARTER_LABEL = re.compile(
    r"(?<![a-z0-9])(?:q([1-4])|([1-4])q)(?:\s*(?:fy|f)?\s*" + _YEAR2 + r")?(?![a-z0-9])", re.I)
# ... and in Roman numerals ("IIIQ 18", "IVQ17": IRSA's and Cresud's)
_ROMAN_QUARTER = re.compile(r"(?<![a-z0-9])(i{1,3}|iv)q(?:\s*" + _YEAR2 + r")?(?![a-z0-9])", re.I)
_ROMAN = {"i": 1, "ii": 2, "iii": 3, "iv": 4}
_QUARTER_WORDS = re.compile(
    r"\b(first|second|third|fourth|1st|2nd|3rd|4th)\s+(?:fiscal\s+)?quarter"
    r"(?:\s+(?:of\s+)?(?:fiscal\s+(?:year\s+)?)?(" + _YEAR4 + r"))?", re.I)
_HALF_LABEL = re.compile(
    r"(?<![a-z0-9])(?:h([12])|([12])h)(?:\s*(?:fy)?\s*" + _YEAR2 + r")?(?![a-z0-9])", re.I)
_HALF_WORDS = re.compile(r"\b(first|second|1st|2nd)\s+half(?:[\s-]+year)?"
                         r"(?:\s+(?:of\s+)?(?:fiscal\s+)?(" + _YEAR4 + r"))?", re.I)
_NINE_LABEL = re.compile(r"(?<![a-z0-9])9\s*m(?:\s*" + _YEAR2 + r")?(?![a-z0-9])", re.I)
_LENGTH = re.compile(r"\b(?:half[\s-]?year(?:ly)?|semi[\s-]?annual|interim\s+period)\b", re.I)
_FULL_YEAR = re.compile(r"\b(?:full[\s-]year|fy\s*'?\d{2,4}|twelve\s+months|12\s+months)\b", re.I)
_NOT_PERIOD = re.compile(r"\bvs\.?\b|\bversus\b|change|variance|\bgrowth\b|%", re.I)

# Scale (rule 4): statements.py's words, and "million(s)" etc. after a currency
_RAND = r"r(?=\s*(?:'000|m\b|mn\b|million|bn\b|billion|thousand))"  # "R million": rand
_CUR = (rf"(?:{_RAND}|nt\$|us\$|u\.s\.\s*\$|hk\$|c\$|a\$|r\$|s\$|nz\$|rmb|cny|eur|gbp|usd|cad|"
        r"aud|chf|jpy|"
        r"twd|hkd|inr|krw|brl|mxn|sek|nok|dkk|zar|ils|nis|try|sgd|php|idr|clp|cop|pen|ars|"
        r"rub|pln|huf|czk|nzd|thb|myr|egp|ngn|sar|aed|qar|kzt|uah|vnd|\$|€|£|¥|₹|rs\.?|ps\.?)")
_SCALE_WORD = {"thousand": 1_000, "000": 1_000, "k": 1_000, "th": 1_000,
               "million": 1_000_000, "mn": 1_000_000, "mm": 1_000_000, "m": 1_000_000,
               "billion": 1_000_000_000, "bn": 1_000_000_000}
_WORDS = (r"(?:dollars|euros?|pounds|yen|yuan|renminbi|won|rupees|reais|reals|pesos|francs|krona|"
          r"kronor|kroner|rand|shekels|lira|ringgit|baht|rupiah|rubles|zloty|soles|tenge)")
_SCALE_MORE = re.compile(
    r"(?<![a-z])" + _CUR + r"\s*(?:(?:united\s+states|u\.\s?s\.|canadian|australian)\s+)?"
    r"(?:in\s+)?['’‘]?(thousands?|millions?|billions?|000(?:['’]?s)?|mn|mm|bn|m|k)(?![a-z])"
    r"|\b(thousands?|millions?|billions?)\s+of\s+(?:[a-z.]+\s+){0,2}" + _WORDS + r"\b"
    r"|\b(thousands?|millions?|billions?)\s+of\s+(?:[a-z.]+\s+){0,2}" + _CUR + r"(?![a-z])"
    r"|\bin\s+" + _CUR + r"\s*(?:and\s+)?(thousands?|millions?|billions?|000|mn|bn|m)(?![a-z])"
    r"|\b(?:unit|units|amounts?|figures)\s*:\s*" + _CUR + r"?\s*(thousands?|millions?|billions?)\b"
    r"|\bin\s+(thousands?|millions?|billions?)\s+(?:of\s+)?" + _CUR + r"(?![a-z])"  # in million USD
    r"|\bin\s+(thousands?|millions?|billions?)\s+(?:of\s+)?(?:[a-z.]+\s+){0,2}" + _WORDS +
    r"\b"                                                                     # in million pesos
    r"|\bfigures\s+(?:are\s+)?(?:expressed\s+)?in\s+(thousands?|millions?|billions?)\b"
    r"|\(\s*(thousand|million|billion)\s*\)"                                       # (million)
    r"|\bin\s+['’‘]?(000)(?:['’]?s)?(?!\d|,\d)"                                 # in '000, in 000
    r"|(?<![a-z0-9])(th|k|mm)\s?(?:us\s?|ch\s?)?[$€£](?![a-z0-9])",          # ThUS$, ThCh$, k€, MM$
    re.I)
# "M$" / "(M$)" / "M€": millions (TotalEnergies', Equinox's), but "M$" is Chile's thousands where a
# release names Chilean pesos (rule 4)
_M_MONEY = re.compile(r"(?<![a-z0-9])(m)\s?[$€£](?![a-z0-9])", re.I)
_M_EURO = re.compile(r"(?<![a-z0-9])(m)\s?[€£](?![a-z0-9])", re.I)
_CHILEAN = re.compile(r"ch\$|\bclp\b|chilean\s+pesos?", re.I)
_MONEY = (_CUR + r"|dollars?|euros?|pounds(?!\s+of)|yen|yuan|renminbi|won|rupees|reais|reals?|"
          r"pesos|francs|krona|kronor|kroner|rand|shekels|lira|ringgit|baht|rupiah|rubles|zloty")
# rule 4: a scale money shares with shares, or money's beside the shares' own ("US dollars and
# shares in thousands", "dollar and share amounts in thousands", "millions of U.S. dollars and
# thousands of shares"): the shares' words are dropped, money's scale stays
_AND_SHARES = re.compile(rf"(?<![a-z])({_MONEY})\s+and\s+(?:(?:thousands?|millions?|billions?)\s+"
                         r"of\s+)?(?:(?:the\s+)?number\s+of\s+)?shares?\b", re.I)
# ... and the shares' own scale after money's ("$ in millions and shares in thousands", "millions
# of Canadian dollars; number of shares in millions")
_SHARES_IN = re.compile(r"(?:,?\s+and|;)\s+(?:the\s+)?(?:number\s+of\s+)?shares?\s+"
                        r"(?:amounts?\s+)?in\s+(?:thousands?|millions?|billions?)\b", re.I)
# ... and shares only after "except", "other than" or "or on a per share basis"
_EXCEPT = re.compile(r"\b(?:except|other\s+than|or\s+on\s+a\s+per\s+share\s+basis)\b.*",
                     re.I | re.S)

# Currency (rule 5): the first match in the scale's text wins; order matters (NT$ before $)
_CURRENCIES = [
    (r"nt\$|new taiwan dollars?|\btwd\b", "TWD"),
    (r"us\$|u\.s\.\s*\$|u\.?s\.?\s+dollars?|united states dollars?|\busd\b", "USD"),
    (r"hk\$|hong kong dollars?|\bhkd\b", "HKD"),
    (r"(?<![a-z])c\$|canadian (?:dollars?|\$)|\bcad\b|\bcdn\$?", "CAD"),
    (r"(?<![a-z])a\$|australian (?:dollars?|\$)|\baud\b", "AUD"),
    (r"nz\$|new zealand dollars?|\bnzd\b", "NZD"),
    (r"(?<![a-z])s\$|singapore dollars?|\bsgd\b", "SGD"),
    (r"(?<![a-z])r\$|\breais\b|\breals?\b|\bbrl\b", "BRL"),
    (r"\brmb\b|renminbi|\bcny\b|\byuan\b", "CNY"),
    (r"€|\beuros?\b|\beur\b", "EUR"),
    (r"£|pounds? sterling|\bgbp\b|\bsterling\b", "GBP"),
    (r"\bjpy\b|\byen\b", "JPY"),
    (r"₹|\binr\b|\brupees\b|\brs\.?\s", "INR"),
    (r"\bkrw\b|\bwon\b", "KRW"),
    (r"\bmxn\b|mexican pesos?", "MXN"),
    (r"\bchf\b|swiss francs?", "CHF"),
    (r"\bsek\b|swedish kron", "SEK"),
    (r"\bnok\b|norwegian kron", "NOK"),
    (r"\bdkk\b|danish kron", "DKK"),
    (rf"\bzar\b|\brand\b|(?<![a-z]){_RAND}", "ZAR"),
    (r"\bils\b|\bnis\b|shekels?", "ILS"),
    (r"(?<![a-z])(?:mm|m|th)?ch\$|\bclp\b|chilean pesos?", "CLP"),  # before "$": "Ch$", "ThCh$"
    (r"\bcop\b|colombian pesos?", "COP"),
    (r"\bars\b|argentine pesos?", "ARS"),
    (r"\bpen\b|\bsoles\b", "PEN"),
    (r"\btry\b|turkish lira", "TRY"),
    (r"\bphp\b|philippine pesos?", "PHP"),
    (r"\bidr\b|rupiah", "IDR"),
    (r"\bpln\b|zloty", "PLN"),
    (r"\bthb\b|\bbaht\b", "THB"),
    (r"\bmyr\b|ringgit", "MYR"),
    (r"\brub\b|roubles?|rubles?", "RUB"),
    (r"\bkzt\b|tenge", "KZT"),
    (r"\$|\bdollars?\b", "$"),
]
_CURRENCY = [(re.compile(p, re.I), code) for p, code in _CURRENCIES]
_CURRENCY_OF = {code: p for p, code in _CURRENCY}
DOLLAR = "$"
# currencies written with a "$" (rule 8: a bare "$" beside one of them is that one)
_DOLLAR_SIGNED = frozenset({"TWD", "USD", "HKD", "CAD", "AUD", "NZD", "SGD", "BRL", "MXN", "CLP",
                            "COP", "ARS"})

_TITLE = re.compile(
    r"statements?\s+of\s+(?:consolidated\s+|condensed\s+|interim\s+|unaudited\s+)*"
    r"(?:operations|income|earnings|profit\s+(?:or|and)\s+loss|(?:comprehensive\s+)?income|"
    r"comprehensive\s+(?:income|loss)|financial\s+(?:position|condition)|condition|"
    r"assets\s+and\s+liabilities)"
    r"|\b(?:income|earnings|profit\s+and\s+loss)\s+statements?|balance\s+sheets?"
    r"|consolidated\s+results|financial\s+highlights", re.I)

# Rule 7: tables of a part of the company, a movement or an adjustment (head or the short lines
# before it): not read
_NOT_TABLE = re.compile(
    r"parent\s+(?:company|only|entity)|\(parent\)|\bregistrant\b|guarantor|obligor|\bissuers?\b|"
    r"consolidating|(?<!and )(?<!and its )(?<!& )subsidiar|"
    r"\bseparate\b|stand-?alone|non-?consolidated|unconsolidated|company\s+only|bank\s+only|"
    r"segment|joint\s+venture|\d\s?%\s+(?:jv\s+)?basis|proportionate\s+basis|associates?\b|"
    r"pro\s?forma|non-?gaap|"
    r"non-?ifrs|reconcil|"
    r"adjusted|underlying|\bcore\b|by\s+(?:region|geograph|business|division|product)", re.I)
# ... a joint venture's figures announced in the lines just before it, whatever their length ("the
# financial results of the JV ... presented on a 100% basis"), or a heading row naming a joint
# venture or a share basis (the rows below it are the JV's: "Asanko Gold Mine (100% basis)")
_JV_HEADING = re.compile(r"\d\s?%\s+(?:jv\s+)?basis"
                         r"|\b(?:jv|joint\s+ventures?)\s*(?:\([^)]*\))?\s*:?\s*$", re.I)
_JV_LEAD = re.compile(r"\d\s?%\s+(?:jv\s+)?basis|(?:results|statements?|information|figures)\s+"
                      r"(?:of|for)\s+the\s+(?:\w+\s+)?(?:jv|joint\s+venture)\b", re.I)
JV_LINES = 3
# ... and the rows below a head or heading row inside the table naming a non-GAAP view
# (STMicroelectronics' "Non-U.S. GAAP (US$ m, except per share data) | Q2 2026 | ...")
_NON_GAAP_HEADING = re.compile(r"non-?(?:u\.?\s?s\.?\s+)?gaap|non-?ifrs", re.I)
# a convenience translation: a table titled one in a line just before it isn't read (not a
# footnote's "* Convenience translation into US$"), a column headed one holds no figure
_CONVENIENCE = re.compile(r"\(?\s*(?:[a-z ]{0,40}\(\s*)?convenience\s+translat", re.I)
# rule 8: the parent company's columns beside the consolidated ones (Telefônica Brasil's "Company |
# Consolidated" over its statements' periods): agreeing figures are read from the consolidated
_PARENT_HEAD = re.compile(r"^\s*(?:the\s+)?(?:parent(?:\s+company)?|company|controladora"
                          r"|individual)\s*$", re.I)
_CONSOLIDATED_HEAD = re.compile(r"^\s*consolidated\s*$", re.I)
# ... another entity's figures: a table introduced as the results or statements of an entity the
# release calls a joint venture, an associate or a part-owned investee ("a summary of the financial
# results of CWI", "Selected CWI Statements of Operations Data", "Assets, liabilities, revenue and
# expenses of CWI"), or under a note on an investment in another entity ("7. INVESTMENT IN
# CAUCHARI-OLAROZ PROJECT", "8. Long-term investments", "summarised financial information of ...")
_GENERIC = (r"(?:company|group|corporation|consolidated|bank|partnership|trust|fund|registrant|"
            r"issuer|parent|entity|business|operations?)\b")
_NAME = r"([A-Z][\w&.'’-]*(?:[ \t]+(?:[A-Z][\w&.'’-]*|of|de|du|and|&))*)"
_OF_OTHER = re.compile(
    r"(?i:results|statements?\s+of\s+(?:operations|income|comprehensive\s+(?:income|loss)|"
    r"financial\s+position|cash\s+flows?)|balance\s+sheets?|financial\s+(?:information|position|"
    r"data|statements|highlights)|"
    r"assets,?\s+liabilities(?:,?\s+revenues?)?(?:,?\s+and\s+expenses)?|"
    r"revenues?\s+and\s+expenses)(?:\s+data)?\s+(?i:of)\s+(?:(?i:the)\s+)?" + _NAME)
# ... but a lead naming the company's own figures is the company's (Galiano's "Statements of
# Operations ... of the Company ... includes 100% of the results for the AGM")
_OWN_LEAD = re.compile(r"\b(?:statements?|results|information)\b[^.]{0,80}?\bof\s+(?:the\s+)?"
                       r"(?:company|group|corporation|partnership|trust|bank)\b|\bour\s+"
                       r"(?:consolidated\s+)?(?:financial\s+)?(?:results|statements)", re.I)
_SELECTED_OTHER = re.compile(
    r"(?i:selected|summary|summari[sz]ed|condensed)\s+([A-Z][A-Z&-]{1,9})\s+(?i:(?:consolidated\s+|"
    r"interim\s+)*(?:statements?\s+of|balance\s+sheets?|income\s+statements?|financial\s+"
    r"(?:information|data|statements)))")
_PART_OWNED = [
    re.compile(_NAME + r"\s*\(\s*[\"“']([A-Z][\w&-]{1,12})[\"”']\s*\)\s*(?i:joint\s+venture|jv\b)"),
    re.compile(r"(?i:\d{1,3}(?:\.\d+)?\s?%\s+(?:equity\s+|ownership\s+|economic\s+)?"
               r"(?:interest|stake|ownership)\s+in\s+(?:the\s+)?)" + _NAME),
    re.compile(r"(?i:\bown(?:s|ed)?\s+(?:an?\s+)?\d{1,3}(?:\.\d+)?\s?%\s+(?:of|in)\s+(?:the\s+)?"
               r"(?:[a-z]+\s+){0,3}?(?:of\s+(?:the\s+)?)?)" + _NAME),
    re.compile(_NAME + r"(?:\s*\([^)]{0,40}\))?,?\s+(?i:(?:is\s+)?(?:a\s+|an\s+|our\s+)?"
               r"(?:joint\s+venture|equity[- ]accounted|associate)\b)"),
]
_DEFINED = re.compile(_NAME + r"\s*\(\s*[\"“']([A-Z][\w&-]{1,12})[\"”']\s*\)")
_NOTE_HEADING = re.compile(r"^\s*(?:note\s+)?\d{1,2}[.)]\s+[a-z]", re.I)
_INVESTEE_NOTE = re.compile(
    r"^\s*(?:note\s+)?\d{1,2}[.)]\s+(?:long[- ]term\s+investments?|investments?\s+in\s+"
    rf"(?!(?:the\s+)?{_GENERIC}|subsidiar)\w|equity[- ]accounted\s+investments?|interests?\s+in\s+"
    r"(?:joint|associates|other\s+entities)|.{0,60}\b(?:joint\s+ventures?|associates?)\b)", re.I)
_SUMMARISED_OTHER = re.compile(r"summari[sz]ed\s+financial\s+(?:information|statements|data)\s+"
                               rf"(?:of|for)\s+(?!(?:the\s+)?{_GENERIC})", re.I)
# ... or the sales of its tenants, in the lines just before it (IRSA's "Quarterly and cumulative
# tenants' sales as of December 31, 2025": its shopping malls' "Total sales")
_TENANTS_SALES = re.compile(r"\btenants?['’]?\s+sales\b", re.I)


def _norm(name: str) -> str:
    """A name as compared: lower case, a possessive's owner and trailing joining words dropped."""
    name = re.sub(r"^.*['’]s\s+", "", name.lower())
    name = re.sub(r"[^\w&]+", " ", name).strip()
    return re.sub(r"(?:\s+(?:of|de|du|and|&))+$", "", name)


def investees(text: str) -> frozenset[str]:
    """Rule 7: the entities a release calls a joint venture, an associate or a part-owned investee
    (their names and the abbreviations it defines for them), normalised."""
    names: set[str] = set()
    for p in _PART_OWNED:
        for m in p.finditer(text):
            names.update(_norm(g) for g in m.groups() if g)
    for m in _DEFINED.finditer(text):  # 'Cummins Westport Inc. ("CWI")': both, if either is one
        a, b = _norm(m.group(1)), _norm(m.group(2))
        if a in names or b in names:
            names.update((a, b))
    names = {n for n in names if n and n not in ("the", "our", "its", "this", "other")
             and not re.fullmatch(r"(?:the )?" + _GENERIC, n)}
    # ... and a name's initials, which a release may write it as where it defines them nowhere
    # its tables' text reaches (Galiano's "Asanko Gold Mine": "selected financial information of
    # the AGM")
    for n in list(names):
        words = n.split()
        if 2 <= len(words) <= 5:
            names.add("".join(w[0] for w in words))
    return frozenset(names)


def _investee_note(before: str) -> bool:
    """Rule 7: the last numbered note heading before a table, with no statement title after it,
    is a note on an investment in another entity."""
    lines = [x for x in before.split("\n") if x.strip()]
    i = next((i for i in range(len(lines) - 1, -1, -1) if _NOTE_HEADING.match(lines[i])), None)
    return i is not None and bool(_INVESTEE_NOTE.match(lines[i])) \
        and not any(_TITLE.search(x) for x in lines[i + 1:])


def _another(texts: Iterable[str], lead: Sequence[str], others: frozenset[str]) -> bool:
    """Rule 7: `texts` (a table's head and the lines just before it) naming the results or
    statements of one of `others`, where its `lead` (the lines before it) doesn't name the
    company's own."""
    if not others or _OWN_LEAD.search(" ".join(lead)):
        return False
    for t in texts:
        for p in (_OF_OTHER, _SELECTED_OTHER):
            for m in p.finditer(t):
                x = _norm(m.group(1))
                if any(x == o or x.startswith(o + " ") for o in others):
                    return True
    return False
# ... and, anywhere in the text before it or in a row's label, a part of the company by name
_PART_OF = re.compile(r"guarantor|obligor|intercompany|inter-company|parent\s+company|"
                      r"condensed\s+consolidating|issuers?\s+and|parent\s+only", re.I)
# ... but a row attributing to the parent company is the owners' line (rule 6), not a part
_TO_PARENT = re.compile(r"attributable\s+to\s+(?:the\s+)?parent\s+company", re.I)
_MOVEMENT = re.compile(r"^(?:opening|closing) balance|^balance,? (?:at|as of) (?:the )?"
                       r"(?:beginning|end)|^balance at \w+ \d", re.I)
# a scale naming a quantity other than money ("Shares (thousands)", "tonnes 000", "ASK (million)",
# "Orders (million)", "Active Clients (in '000s)", "Number of cards (million)", "Volume (thousand)")
_NOT_MONEY = re.compile(r"shares?(?!holder)|\bunits\b(?!\s*:)|tonnes?|tons?\b|ounces?|\boz\b|"
                        r"barrels?|\bboe|\bmwh|\bgwh|\bkwh|customers?|employees?|subscribers?|"
                        r"passengers?|vehicles?|stores?|square|\bsq\b|carats?|lbs?\b|pounds of|"
                        r"bushels?|\bbcf|\bmcf|cubic|hectol|litres?|liters?|gallons?|visits?|users?|"
                        r"\b(?:ask|rpk)s?\b|\borders\b|active\s+(?:consumers|clients)|"
                        r"number\s+of\b|\bmpu\b|\bvolumes?\b", re.I)
# a units row inside a table: every value cell a scale or a currency ("£bn", "US$m", "%")
_UNIT_CELL = re.compile(r"^\(?\s*(?:[a-z]{0,3}\$|[€£¥₹]|[a-z]{3})?\s*'?(?:000|m|mn|bn|k|"
                        r"thousands?|millions?|billions?)?\s*\)?$|^%$", re.I)
_CHANGE = re.compile(r"%|change|variance|\bvar\b|growth|\bvs\.?\b|versus|\bcer\b|^notes?$",
                     re.I)

_NOT_LINE = re.compile(
    r"adjust|underlying|\bcore\b|non-?gaap|non-?ifrs|normali[sz]|recurring|pro\s?forma|"
    r"excluding|\bbefore\b|per\s+(?:share|ads|unit)|margin|%|segment|continuing|discontinued|"
    r"minority|non-?controlling|available\s+to|\bebit|\bebitda|comparable|organic|constant|\bjv\b|"
    r"joint\s+venture|"
    r"guidance|outlook|forecast|budget|\bper\b|preferred|preference|\bclass\b|\bcommon\b|average|"
    r"^other\b",
    re.I)
_OWNER_WORDS = (r"(?:owners?|shareholders?|stockholders?|equity\s+holders?|holders\s+of\s+"
                r"(?:ordinary\s+)?shares|members)")
_OWNERS = (rf"(?:[a-z][\w&.'-]*\s+){{0,4}}{_OWNER_WORDS}"
           r"(?:\s+of\s+(?:the\s+)?[a-z][\w&.,' -]{0,60})?")
_LOSS_ONLY = re.compile(r"^(?:total )?(?:net |operating )?loss(?:es)?\b"
                        r"(?!.*\b(?:income|profit|earnings|gain)\b)"
                        r"|^loss from operations\b(?!.*\b(?:income|profit)\b)")
# rule 6: a heading naming a loss before its opposite in parentheses ("loss (profit) attributable
# to:")
_LOSS_FIRST = re.compile(r"^(?:net )?loss(?:es)?\s*\((?:net )?(?:income|profit|earnings)\)")
_EITHER = r"(?: ?(?:/|\(|or |and )? ?\(?(?:loss|income|profit|earnings)\)?)?"
_PATTERNS = {
    "revenue": re.compile(
        r"^(?:total )?(?:net )?(?:operating )?(?:revenues?|sales|turnover)(?:,? net)?$"
        r"|^(?:total )?(?:net )?revenues? from (?:contracts with )?customers$"
        r"|^total (?:net )?revenues? and other income$"
        r"|^(?:total )?net sales and (?:other )?(?:operating )?revenues?$"
        r"|^(?:total )?sales and other operating revenues?$"),
    "net_income": re.compile(
        r"^(?:net )?(?:income|earnings|profit|loss|\(loss\))" + _EITHER +
        r"(?: (?:for|of) the (?:period|quarter|year|half[- ]year|three months|six months|"
        r"nine months|twelve months))?"
        r"(?: and (?:total )?comprehensive (?:income|loss|\(loss\) income|income \(loss\)))?"
        rf"(?:,? attributable to (?:the )?(?:{_OWNERS}|parent company))?$"),
    "operating_income": re.compile(
        r"^(?:total )?operating (?:income|profit|loss|\(loss\))" + _EITHER + "$"
        r"|^(?:income|profit|loss|\(loss\))" + _EITHER + r" from operations$"
        r"|^results from operating activities$"),
    "total_assets": re.compile(r"^total assets$"),
}
# net income read only with a net, profit or loss word, a period or "attributable" ("income" alone
# is too wide: "Income" over a REIT's lines, a bank's "Income" subtotal)
_NET_WORD = re.compile(r"^(?:net |profit|loss|\(loss\))|(?:for|of) the |attributable")
_ATTRIBUTABLE_HEADING = re.compile(r"^(?:(?:net )?(?:income|earnings|profit|loss)\b.*\s)?"
                                   r"attributable to$")
_OWNER_ROW = re.compile(rf"^{_OWNERS}$|^(?:the )?(?:company|parent|parent company|bank|group)$")
_REPORTED = re.compile(r"\s*(?:-\s*|,\s*|\()?(?:as\s+)?reported\)?$"
                       r"|\s*\((?:ifrs|gaap|unaudited)\)$")
_ROW_SCALE = re.compile(r"\s*(?:\(|-|,)\s*(?:in\s+)?(?:[$€£¥]|[a-z]{1,3}\$?)?\s*(?:in\s+)?"
                        r"(?:thousands?|millions?|billions?|['’‘]000|000|m|mn|bn)\)?$")
_NUMBER_CELL = re.compile(r"\d")
# rule 6: a revenue line followed only by these, then a revenue line: that one is its total
# (STMicroelectronics' "Net sales | Other revenues | Net revenues")
_OTHER_REVENUE = re.compile(r"^other (?:operating )?(?:revenues?|sales)$")


@dataclass(frozen=True)
class Figure:
    metric: str
    value: Decimal              # as printed x scale, signed as rule 6 reads it
    scale: int
    precision: Decimal          # the printed last digit's worth (scale, or a tenth of it, ...)
    scale_named: bool           # False: no scale in the table, read as printed (rule 4)
    currency: str | None        # ISO code, "$" (a bare dollar) or None (rule 5)
    period_end: date
    months: int | None          # the period's length; None for an instant (total assets)
    label: str                  # as printed
    section_key: str
    table_no: int
    row_no: int
    col_no: int                 # the cell's index in its row
    titled: bool
    attributable: bool          # net income attributable to the parent's owners
    statement: int = -1         # the first table of its statement (a table continued after a page
                                # break is one statement with it: rule 8's anchor)
    labelled: bool = False      # its end a label's month end (rule 3)
    common: bool = False        # a common shares' line, proven or not by `read` (rule 6)
    parent: bool = False        # in the parent company's column beside a consolidated one (rule 8)


@dataclass
class Read:
    figures: list[Figure] = field(default_factory=list)
    left: dict[str, int] = field(default_factory=dict)  # reason -> candidates left out
    period: date | None = None  # the release's own period (rule 3)

    def leave(self, reason: str, n: int = 1) -> None:
        self.left[reason] = self.left.get(reason, 0) + n


_NUMERIC_DATE = re.compile(r"(?<![\d/.])(\d{1,2})[/.](\d{1,2})[/.]((?:19|20)?\d{2})(?![\d/.])")
_MONTH_YEAR = re.compile(r"^\s*(jan|feb|mar|apr|may|jun|jul|aug|sep|oct|nov|dec)[a-z]*\.?[\s'’-]*"
                         r"(\d{2})\s*$", re.I)
_ISO_DATE = re.compile(r"(?<!\d)((?:19|20)\d{2})-(\d{2})-(\d{2})(?!\d)")
# rule 2: the Spanish months English doesn't share, abbreviated or in full, written as English dates
# are (SQM's "For the twelve months ended Dic. 31,"); "Sept." is English's
_SPANISH = r"(ene(?:ro)?|abr(?:il)?|ago(?:sto)?|set(?:iembre)?|dic(?:iembre)?)\.?"
_SPANISH_MONTHS = {"ene": 1, "abr": 4, "ago": 8, "set": 9, "dic": 12}
_SPANISH_MDY = re.compile(
    rf"\b{_SPANISH}\s+(\d{{1,2}})(?:st|nd|rd|th)?\s*,?\s*((?:19|20)\d{{2}})\b", re.I)
_SPANISH_DMY = re.compile(rf"\b(\d{{1,2}})\s+{_SPANISH}\s*,?\s*((?:19|20)\d{{2}})\b", re.I)
_SPANISH_MONTH_YEAR = re.compile(rf"^\s*{_SPANISH}[\s'’-]*(\d{{2}})\s*$", re.I)


def _all_dates(text: str, latest: int | None = None) -> list[date]:
    """statements.py's dates, the same with a Spanish month ("Dic. 31, 2024", "31 dic 2024"), and
    numeric ones read one way only ("9/30/2026", "30.09.2026", "2026-09-30"; "6/7/2026" could be
    either and isn't read). A whole cell of a month (English or Spanish) and two digits is that
    month's end in that year, unless the year is after `latest` (the release's): then the digits
    are its day ("December 31" over "2015 | 2014" is no December 2031)."""
    out = _dates(text)
    for a, b, y in _NUMERIC_DATE.findall(text):
        year = int(y) + (2000 if len(y) == 2 else 0)
        ways = set()
        for mo, d in ((int(a), int(b)), (int(b), int(a))):
            try:
                ways.add(date(year, mo, d))
            except ValueError:
                pass
        if len(ways) == 1:
            out += list(ways)
    for y, mo, d in _ISO_DATE.findall(text):
        try:
            out.append(date(int(y), int(mo), int(d)))
        except ValueError:
            pass
    for mo, d, y in _SPANISH_MDY.findall(text):
        out += _date(int(y), _SPANISH_MONTHS[mo.lower()[:3]], int(d))
    for d, mo, y in _SPANISH_DMY.findall(text):
        out += _date(int(y), _SPANISH_MONTHS[mo.lower()[:3]], int(d))
    m = _MONTH_YEAR.match(text)  # a whole cell "Sep 26": the month's end, 2026
    if m and not out and (latest is None or 2000 + int(m.group(2)) <= latest):
        out.append(_month_end(2000 + int(m.group(2)), _MONTHS[m.group(1).lower()[:3]]))
    m = _SPANISH_MONTH_YEAR.match(text)
    if m and not out and (latest is None or 2000 + int(m.group(2)) <= latest):
        out.append(_month_end(2000 + int(m.group(2)), _SPANISH_MONTHS[m.group(1).lower()[:3]]))
    return out


@dataclass(frozen=True)
class _Period:
    first: int
    last: int
    ends: tuple[date, ...]      # the end dates it may mean (a date, or a label's two readings)
    months: int | None
    calendar: tuple[date, ...] = ()  # the ends a label reaches only by its calendar quarter
    labelled: bool = False      # read from a label ("Q1 2026"): a month's end, not a date


def _month_end(y: int, m: int) -> date:
    return date(y, 12, 31) if m == 12 else date(y, m + 1, 1) - timedelta(days=1)


def _fiscal_end(fye_month: int, fiscal_year: int, months_in: int) -> date:
    """The end of the period `months_in` months into the fiscal year named `fiscal_year` (the
    calendar year its last month, `fye_month`, falls in)."""
    k = (fiscal_year - 1) * 12 + fye_month + months_in - 1  # zero-based month index of the end
    return _month_end(k // 12, k % 12 + 1)


def _label_ends(text: str, fye_month: int, calendar: bool = True
                ) -> tuple[list[date], int | None]:
    """Rule 3: a quarter, half or nine-month label's possible ends (its fiscal quarter's, then its
    calendar quarter's unless `calendar` is False) and its length."""
    years = sorted({int(y) for y in _YEARS.findall(text)} | {d.year for d in _dates(text)})
    found: list[tuple[int, int, str | None]] = []  # (months into the year, length, year text)
    for m in _QUARTER_LABEL.finditer(text):
        found.append((3 * int(m.group(1) or m.group(2)), 3, m.group(3)))
    for m in _ROMAN_QUARTER.finditer(text):
        found.append((3 * _ROMAN[m.group(1).lower()], 3, m.group(2)))
    for m in _QUARTER_WORDS.finditer(text):
        found.append((3 * _ORDINAL[m.group(1).lower()], 3, m.group(2)))
    for m in _HALF_LABEL.finditer(text):
        found.append((6 * int(m.group(1) or m.group(2)), 6, m.group(3)))
    for m in _HALF_WORDS.finditer(text):
        found.append((6 * _ORDINAL[m.group(1).lower()], 6, m.group(2)))
    for m in _NINE_LABEL.finditer(text):
        found.append((9, 9, m.group(1)))
    if not found or len({(into, n) for into, n, _ in found}) > 1:
        return [], None  # no label, or two over one column ("Q1-Q3"): not read
    into, length, ytext = found[0]
    if ytext:
        y = int(ytext.lstrip("'’"))
        years = [y + 2000 if y < 100 else y]
    ends: list[date] = []
    for y in years:
        ends.append(_fiscal_end(fye_month, y, into))
        if calendar:
            ends.append(_month_end(y, into))
    return list(dict.fromkeys(ends)), length


_YEAR_TO_DATE = re.compile(r"\bytd\b|\byear[\s-]+to[\s-]+date\b", re.I)
# rule 2: a title comparing with "the same periods of previous fiscal years" names no length
_OTHER_YEARS = re.compile(r"\bsame\s+periods?\s+of\s+(?:the\s+)?(?:previous|prior|preceding)\s+"
                          r"(?:fiscal\s+|financial\s+)?years\b", re.I)


def _to_date(end: date, fye_month: int) -> int:
    """Rule 2: the months a year to date ending on `end` spans, from its fiscal year's start (a
    52-53 week end in a month's first week ends the month before)."""
    month = end.month if end.day > 7 else (end.month - 2) % 12 + 1
    return (month - fye_month - 1) % 12 + 1


def _length(text: str, end: date | None = None, fye_month: int = 12) -> int | None:
    """Rule 2's length named in words (statements.py's, a half year and a full year too); a year to
    date's is its fiscal year's months to `end` (None without one)."""
    if _YEAR_TO_DATE.search(text):
        return None if end is None else _to_date(end, fye_month)
    text = _OTHER_YEARS.sub(" ", text)
    if _LENGTH.search(text):
        return 6
    if _FULL_YEAR.search(text):
        return 12
    return _months(text)


# rule 3: a line just before a table naming the day its years' periods end ("For the periods ended
# December 31," over "Three Months Ended | Twelve Months Ended" / "2024 | 2023 | 2024 | 2023")
_PERIOD_LINE = re.compile(r"\b(?:ended|ending|as\s+(?:at|of))\s+(jan|feb|mar|apr|may|jun|jul|aug|"
                          r"sep|oct|nov|dec)[a-z]*\.?\s+(\d{1,2})(?![\d,]*\d)(?!\s*,?\s*(?:19|20)\d{2})",
                          re.I)


# ... but never among lines naming a part of the company: a segment, "our X business", "our
# (proportionate) results for" one, "for X operations for the" period (Brookfield Renewable's "our
# results for Corporate for the three months ended March 31:", its segments' "our proportionate
# results for wind operations for the three months ended")
_PART_LINE = re.compile(r"\bsegments?\b|\bour\s+[a-z&,' -]+?\s+business\b"
                        r"|\bour\s+(?:proportionate\s+)?results\s+for\s+(?!the\b|\d|(?:three|six|nine"
                        r"|twelve|first|second|third|fourth|full|fiscal|each|both|all)\b)"
                        r"|\bfor\s+(?!continuing\b)(?:corporate|[a-z&' -]+?\s+operations)"
                        r"\s+for\s+the\b", re.I)


# ... naming two lengths ("For the three and six months ended", "the quarter and year ended")
_TWO_LENGTHS = re.compile(r"\b(?:three|six|nine|twelve|3|6|9|12|quarters?|years?)[\s-]*(?:months?)?"
                          r"\s*(?:and|&|,)\s*(?:the\s+)?(?:three|six|nine|twelve|3|6|9|12|quarters?"
                          r"|years?)\b", re.I)


_BARE_YEAR = re.compile(r"^\s*(?:19|20)\d{2}\s*(?:\(\s*[\w*]{1,3}\s*\)|[*†‡¹²³⁴]+|\d)?\s*$")


def period_line(before: str) -> tuple[int, int, int | None] | None:
    """Rule 2: the month and day a short line among the 3 just before a table says its periods end
    on, with no year ("For the periods ended December 31,"), and the one length it names (None
    for two); or None, also among lines naming a part of the company (`_PART_LINE`)."""
    lines = [x for x in before.split("\n") if x.strip()][-JV_LINES:]
    if any(_PART_LINE.search(x) for x in lines):
        return None
    for x in reversed(lines):
        if len(x) <= TITLE_CHARS and (m := _PERIOD_LINE.search(x)):
            return (_MONTHS[m.group(1).lower()[:3]], int(m.group(2)),
                    None if _TWO_LENGTHS.search(x) else _length(x.lower()))
    return None


def _periods(head: list[list[_Cell]], fye_month: int, latest: int | None = None,
             line: tuple[int, int, int | None] | None = None) -> list[_Period]:
    """Rule 2's period cells, left to right, each with its possible ends and length; `latest`: the
    release's year (no later year is read from a month and two digits); `line`: the month and day
    a line before the table names (`period_line`), the end of a head naming years only."""
    def is_period(c: _Cell) -> bool:
        t = c.text.lower()
        if not t.strip() or _NOT_PERIOD.search(t):
            return False
        return bool(_all_dates(t, latest)) or len(set(_YEARS.findall(t))) == 1 \
            or bool(_label_ends(t, 12)[0])

    best = max(head, key=lambda g: sum(is_period(c) for c in g), default=[])
    cells = []
    for c in best:
        if not is_period(c):
            continue
        text = " ".join(h.text for g in head for h in g
                        if h.text.strip() and h.first < c.last and c.first < h.last
                        and (h is c or g is not best
                             and len(set(_YEARS.findall(h.text.lower()))) <= 1)).lower()
        cells.append((c, text, _all_dates(text, latest) or _all_dates(c.text.lower(), latest)))
    # a head naming years only (each period cell a bare year: "2026", "2024 (1)", not "FQ1 2027")
    # takes its periods' day from the line before the table
    years_only = line is not None and all(_BARE_YEAR.match(c.text) for c, _, _ in cells) \
        and not any(dates or _label_ends(text, fye_month)[0] for _, text, dates in cells)
    out = []
    for c, text, dates in cells:
        calendar: tuple[date, ...] = ()
        if years_only and line is not None and len(years := set(_YEARS.findall(text))) == 1:
            dates = _date(int(years.pop()), line[0], line[1])
        if dates:
            ends = list(dict.fromkeys(dates))
            length = _length(text, ends[0], fye_month)
            if length is None and years_only and line is not None:
                length = line[2]  # the head names none: the line's ("For the three months ended")
        else:
            ends, length = _label_ends(text, fye_month)
            fiscal = _label_ends(text, fye_month, calendar=False)[0]
            calendar = tuple(e for e in ends if e not in fiscal)
            if length is None:
                length = _length(text, ends[0] if ends else None, fye_month)
        out.append(_Period(c.first, c.last, tuple(ends), length, calendar, not dates))
    return out


def scale_and_currency(texts: Iterable[str], m_dollar: bool = True
                       ) -> tuple[int | None, str | None]:
    """Rules 4-5 over texts nearest first: the first naming a scale gives it and the currency it
    names. `m_dollar`: "M$" reads as millions (False in a release naming Chilean pesos; "M€" and
    "M£" are millions either way)."""
    for t in texts:
        t = t.replace("’", "'").replace("\xa0", " ")
        if (s := _scale(t, m_dollar)) is not None:
            return s, _currency(t)
    return None, None


def _scale(text: str, m_dollar: bool = True) -> int | None:
    text = _SHARES_IN.sub("", _AND_SHARES.sub(r"\1", text))  # rule 4: money's, shares' dropped
    if _NOT_MONEY.search(_EXCEPT.sub("", text)):
        return None  # rule 4: a scale of shares, tonnes or customers alone isn't money's
    m = _SCALE_MORE.search(text) or (_M_MONEY if m_dollar else _M_EURO).search(text)
    if m:
        word = next(g for g in m.groups() if g).lower()
        return _SCALE_WORD[word.rstrip("s").rstrip("'")]
    return statements.scale_of([text], "")


def _one_currency(named: Iterable[str | None]) -> str | None:
    """Rule 5: the one currency texts name (a bare "$" beside one written with "$" is that one);
    None when they name none or several (Materialise's head: "U.S.$ | € | € | € | €")."""
    found = {c for c in named if c}
    if len(found) == 2 and DOLLAR in found:
        found = found - {DOLLAR} if not found - {DOLLAR} - _DOLLAR_SIGNED else found
    return next(iter(found)) if len(found) == 1 else None


# rule 5: a short line before a table stating its amounts' currency, the currency with none but
# these words (all, amounts, figures, currency, expressed, presented, stated, reported, are, is, in,
# of, the, and, unaudited, a scale, a nationality: "Israeli Shekels") once a tail "except ...",
# "unless ...", "other than ...", "excluding ..." or "in accordance with ..." is dropped: in a
# parenthetical holding no number ("(Expressed in Canadian Dollars)", "(Amounts in US$, except
# otherwise indicated)", one that runs on or ends the line before's: "Canadian dollars)"; one naming
# the currency alone only at the line's end: "... Assumptions (US$)"), after "expressed, presented,
# stated or reported in" or "are/is in" ("These amounts are expressed in thousands of Canadian
# Dollars,"), or the whole line ("U.S. dollars", "in Canadian Dollars (unaudited)"). Never a line
# printing an amount ("US$0.6 million", "Conversion price (USD) $ 0.05"), a definition ('dollar
# ("AUD"), which would'), nor prose or a name holding a currency's word ("The Real Brokerage Inc.",
# "Real estate", "REAL", "CAD/USD average exchange rate", "could be converted into U.S. dollars at
# the rate indicated")
_PARENTHETICAL = re.compile(r"[(\[]([^()\[\]]*)(?:[)\]]|$)|^([^()\[\]]*)[)\]]")
_STATED_IN = re.compile(r"\b(?:expressed|presented|stated|reported|are|is)\s+in\b", re.I)
_STATED_TAIL = re.compile(r"(?:[,;]|\s[-–—])?\s*\b(?:except|unless|other\s+than|excluding|"
                          r"in\s+accordance\s+with)\b.*", re.I | re.S)
_STATED_WORDS = re.compile(r"\b(?:all|amounts?|figures|currency|expressed|presented|stated|"
                           r"reported|are|is|in|of|the|and|unaudited|thousands?|millions?|billions?|"
                           r"thous|mn|bn|m|k|th|thch|mch|new|israeli|chinese|brazilian|japanese|"
                           r"korean|indian|british|south|african)\b|['’]?\b000['’]?s?\b", re.I)
_AMOUNT = re.compile(r"\d[\d,]*\.\d|\d,\d{3}|[$€£¥₹]\s?(?!['’]?000(?:['’]?s)?\b)\d")
_DEFINITION = re.compile(r"^\s*[“\"‘']")


def _stated(text: str) -> tuple[str | None, bool]:
    """Rule 5: the currency a text states naming nothing else but rule 5's words, and whether it
    has any of those words."""
    text = _STATED_TAIL.sub("", text).lower()
    code = _currency(text)
    if code is None or code == "BRL" and not re.search(r"r\$|reais|brl|brazilian", text):
        return None, False  # "Real" alone is a name more often than the currency ("REAL")
    rest = _CURRENCY_OF[code].sub(" ", text)
    words = _STATED_WORDS.search(rest) is not None
    return (None if re.search(r"[^\W_]", _STATED_WORDS.sub(" ", rest)) else code), words


def _line_currency(text: str) -> str | None:
    """Rule 5: the currency a line before a table states for its amounts, or None."""
    if _AMOUNT.search(text):
        return None
    for m in _PARENTHETICAL.finditer(text):
        part = m.group(1) if m.group(1) is not None else m.group(2)
        if re.search(r"\d", part) or _DEFINITION.match(part):
            continue
        code, words = _stated(part)
        if code and (words or not re.search(r"[^\W_]", text[m.end():])):
            return code
    m = _STATED_IN.search(text)
    tail = re.split(r"[;(]|\.(?:\s+[A-Z]|$)", text[m.end():], maxsplit=1)[0] if m else ""
    if m and (code := _stated(tail)[0]):
        return code
    return _stated(text)[0]


def _currency(text: str) -> str | None:
    """Rule 5: the currency a text names; ¥ alone (yen or yuan) names none."""
    low = text.lower()
    return next((code for p, code in _CURRENCY if p.search(low)), None)


def key_of(label: str) -> str:
    """Rule 6's label: statements.py's label_key, dashes as one, a printed scale, "reported" and
    a footnote digit run into the last word dropped."""
    key = label_key(label.replace("–", "-").replace("—", "-"))
    key = _ROW_SCALE.sub("", key).strip()
    key = _REPORTED.sub("", key).strip()
    key = re.sub(r"(?<=[a-z)])\d{1,2}$", "", key).strip()
    return key.rstrip(":").strip()


# rule 6: net income attributable to common shares is the owners' line in a release printing no
# preferred dividends or preferred holders' share (TELUS's "Net income attributable to Common
# Shares", Kinross's "Common shareholders" under "Net earnings (loss) attributable to:", Galiano's
# "Common shareholders of the Company"; TC Energy's highlights print it, its statement "Preferred
# share dividends" above it), where `read` proves it
_TO_COMMON = re.compile(r"(?:(?<=attributable to )|^)(?:the )?common (?:shares|shareholders|"
                        r"stockholders|share ?holders|equity holders)"
                        r"(?: of (?:the )?[a-z][\w&.,' -]{0,60})?$")
_PREFERRED = re.compile(r"\b(?:preferred|preference)\b.*\b(?:dividends?|(?:share|stock)?holders?)\b"
                        r"|\bdividends?\b.*\b(?:preferred|preference)\b"
                        r"|attributable\s+to\s+(?:the\s+)?(?:preferred|preference)\b")
# rule 6: a line below net income taking dividends or a preferred share's due from it (Aspen's
# "Dividends paid on preference shares", Quoin's "Deemed dividend on warrant modification", GDS's
# "Change in redemption value of redeemable preferred shares", Webull's "Fair value of ordinary
# shares issued to preferred shareholders"); not a share of it attributed to others (UBS's "Net
# profit attributable to preferred noteholders", its subsidiaries' notes), nor Weibo's "Accretion
# to redeemable non-controlling interests", which its own net income takes
_DEDUCTED = re.compile(r"\bdividends?\b|^(?!.*\battributable\b).*\b(?:preferred|preference)\b")
# rule 6: the non-controlling interests' share of net income, the whole less the owners' line
_MINORITY = re.compile(r"\b(?:non-?\s?controlling|minority)\s+interests?\b")


def line_of(key: str, heading: str, above: str | None, common: bool = False
            ) -> tuple[str | None, bool]:
    """Rule 6: the metric a label reads as, and whether it is net income attributable to the
    parent's owners. `heading` is the label-only row above; `above` the metric of the data row
    before that heading (an "Attributable to:" under net income); `common`: the release prints no
    preferred dividends (net income attributable to common shares is then the owners')."""
    if common:
        key = _TO_COMMON.sub("shareholders", key)
    if _NOT_LINE.search(key):
        return None, False
    if _OWNER_ROW.match(key) and _ATTRIBUTABLE_HEADING.match(heading) \
            and not _NOT_LINE.search(heading) and (
            heading != "attributable to" or above == "net_income"):
        return "net_income", True
    for name, p in _PATTERNS.items():
        if p.match(key):
            if name == "net_income" and not _NET_WORD.search(key):
                return None, False
            return name, name == "net_income" and "attributable" in key
    return None, False


def _decimals(text: str) -> int:
    m = re.search(r"\.(\d+)", text)
    return len(m.group(1)) if m else 0


def _labels(grid: list[list[_Cell]], rows: Sequence[dict]) -> list[tuple[int, str] | None]:
    """statements.py rule 1's data rows: each row's label (where its cells end, its text), None
    for a head row or a row without a number after a label (a row of bare years is a head)."""
    out: list[tuple[int, str] | None] = []
    for i, cells in enumerate(grid):
        texts = [c for c in cells if c.text.strip()]
        lab = None
        if texts and number(texts[0].text) is None and not rows[i].get("head"):
            nums = [c for c in cells if c.first >= texts[0].last and number(c.text) is not None]
            if nums and not all(re.match(r"^(?:19|20)\d{2}$", c.text.strip()) for c in nums):
                lab = (texts[0].last, texts[0].text)
        out.append(lab)
    return out


def _reheads(head: list[list[_Cell]], current: list[_Period], period: date, fye_month: int,
             over: str = "") -> bool:
    """Rule 3: head rows inside a table (a row and those below it before the next data row) heading
    a current column anew with another length, or with ends none of which is the release's period
    (CAE's "FY2022 | FY2021" below its "Q4-2022 | Q4-2021" rows), or under a heading row (`over`)
    naming another length ("FISCAL 2022 YEAR TO DATE" over "Q3-2022 | Q3-2021": nine months)."""
    if _YEAR_TO_DATE.search(over):
        span: int | None = (period.month - fye_month - 1) % 12 + 1  # the fiscal year's months
    else:
        span = _length(over.lower()) if over else None
    for q in _periods(head, fye_month, period.year):
        for p in current:
            if q.first < p.last and p.first < q.last and p.months is not None and (
                    q.months is not None and q.months != p.months
                    or span is not None and span != p.months
                    or q.ends and all(abs((e - period).days) > CURRENT_DAYS for e in q.ends)):
                return True
    return False


# rule 6: a number whose parentheses sit in the cells beside it is negative: "($ | 34,498.0 | )"
_OPEN = re.compile(r"^\(\s*(?:[a-z]{0,3}\$|[€£¥₹])?$", re.I)


def _bracketed(cells: Sequence[_Cell], j: int) -> bool:
    """Rule 6: the cell before the `j`th opens a parenthesis (with a currency sign or none) that
    the cell after it closes."""
    return 0 < j < len(cells) - 1 and bool(_OPEN.match(cells[j - 1].text.strip())) \
        and cells[j + 1].text.strip().startswith(")")


def _signed(cells: Sequence[_Cell], j: int) -> Decimal | None:
    """Rule 1's number of the `j`th cell, negative where rule 6's parenthesis brackets it."""
    v = number(cells[j].text)
    return -abs(v) if v is not None and _bracketed(cells, j) else v


# rule 7: a head cell marking its column restated, not adjusted: "(Adjusted, Note 1)",
# "(Adjusted*)", "IIIQ 17 (adjusted)", "Adjusted Three months ended 31 October 2017"
_RESTATED = re.compile(r"\(\s*(?:as\s+)?adjusted\b[^()]*\)|^\s*(?:as\s+)?adjusted\b\W*"
                       r"|\W*\badjusted\W*$", re.I)


def _restated(text: str, latest: int) -> bool:
    """Rule 7: a head cell whose "adjusted" marks a restated comparative, in parentheses or beside
    a period ("2017 (Adjusted, Note 1)"; a bare "Adjusted" column is an adjusted view)."""
    if not _RESTATED.search(text):
        return False
    rest = _RESTATED.sub(" ", text).strip().lower()
    return (not rest and text.strip().startswith("(")) or bool(rest) and (
        bool(_all_dates(rest, latest)) or len(set(_YEARS.findall(rest))) == 1
        or bool(_label_ends(rest, 12)[0]) or _months(rest) is not None)


# rule 7: a table of variances: a head row's label naming an increase or decrease ("Increase
# (decrease) in components of profit or loss:"), or variances
_VARIANCE = re.compile(r"\b(?:increase\W+decrease|decrease\W+increase)\b|^\W*variances?\b", re.I)


def _titled(head_texts: Sequence[str], before: str) -> bool:
    lines = [x for x in before.split("\n") if x.strip()][-TITLE_LINES:]
    return any(_TITLE.search(x)
               for x in [*head_texts, *(x for x in lines if len(x) <= TITLE_CHARS)])


def read_table(rows: Sequence[dict], before: str, period: date, fye_month: int, *,
               section_key: str = "", table_no: int = 0, statement: int | None = None,
               read: Read | None = None, m_dollar: bool = True,
               others: frozenset[str] = frozenset(), common: bool = False) -> list[Figure]:
    """Rules 1-7 over one stored table and the text before it: its current candidates.
    `statement`: the table this one continues (else itself); `m_dollar`: rule 4's "M$" as millions
    (False in a release naming Chilean pesos); `others`: the entities the release calls part-owned
    (rule 7, `investees`); `common`: the release prints no preferred dividends (rule 6: net income
    attributable to common shares is then the owners', where `read` proves it)."""
    read = read if read is not None else Read()

    def scaled(texts: Iterable[str]) -> tuple[int | None, str | None]:
        return scale_and_currency(texts, m_dollar)

    grid = [_cells(r) for r in rows]
    labels = _labels(grid, rows)
    first_data = next((i for i, lab in enumerate(labels) if lab is not None), None)
    if first_data is None:
        return []
    head = _head(grid, rows, first_data)
    head_texts = [c.text for g in head for c in g if c.text.strip()]
    near = [x for x in before.split("\n") if x.strip()][-TITLE_LINES:]
    periods = _periods(head, fye_month, period.year, period_line(before))
    reach = {k: [e for e in p.ends if abs((e - period).days) <= CURRENT_DAYS]
             for k, p in enumerate(periods)}
    current = {k for k, ends in reach.items() if ends}
    # rule 3: a label that is the period by its fiscal quarter rules out one that is only by its
    # calendar quarter (CAE's Q4-2022 over its Q1-2022 in a March year)
    fiscal = {k for k in current if any(e not in periods[k].calendar for e in reach[k])}
    if fiscal:
        current = fiscal
    # rule 7: a head cell marking a prior period's column restated ("(Adjusted, Note 1)", "IIIQ 17
    # (adjusted)") doesn't make the table an adjusted view; one over a current column does
    restated = [c for g in head for c in g if _restated(c.text, period.year)]
    if not any(c.first < periods[k].last and periods[k].first < c.last
               for c in restated for k in current):
        head_texts = [_RESTATED.sub(" ", t) if any(t == c.text for c in restated) else t
                      for t in head_texts]
    short = [*head_texts, *(x for x in near if len(x) <= TITLE_CHARS)]
    if any(_NOT_TABLE.search(t) for t in short) or _PART_OF.search(before) \
            or any(_CONVENIENCE.match(x) for x in near[-JV_LINES:]) \
            or any(_JV_LEAD.search(x) or _SUMMARISED_OTHER.search(x) for x in near[-JV_LINES:]) \
            or _TENANTS_SALES.search(" ".join(near[-JV_LINES:])) \
            or _another([*head_texts, *near[-JV_LINES:]], near, others) \
            or _investee_note(before) \
            or any(lab and _PART_OF.search(lab[1]) and not _TO_PARENT.search(lab[1])
                   for lab in labels) \
            or any(rows[i]["cells"] and _VARIANCE.search(rows[i]["cells"][0])
                   for i in range(first_data)):
        return []  # rule 7: a part of the company, an adjusted view or a table of variances
    if any(lab and _MOVEMENT.match(label_key(lab[1])) for lab in labels):
        return []  # rule 7: a movement (opening and closing balances), not the period's figures
    # rules 4-5: a head cell over a convenience translation names neither (Sify's "Convenience
    # translation into US$ (In thousands)" beside its rupee columns)
    money_heads = [t for t in head_texts if not _CONVENIENCE.search(t)]
    table_scale = scaled([*money_heads, *reversed(near)])
    # rule 5: else the one currency the head names, else the nearest short line before the table
    # naming one (for a bare "$" in the head, one written with "$"): Integra's "(Expressed in
    # Canadian Dollars)", Sigma's "(expressed in thousands of" / "Canadian dollars)"
    head_currency = _one_currency(_currency(t) for t in money_heads)
    if head_currency in (None, DOLLAR):
        line = next((c for x in reversed(near) if len(x) <= TITLE_CHARS
                     and not _CONVENIENCE.search(x) and (c := _line_currency(x)) and c != DOLLAR),
                    None)
        if line is not None and (head_currency is None or line in _DOLLAR_SIGNED):
            head_currency = line
    if table_scale[1] is None:
        table_scale = (table_scale[0], head_currency)
    # rule 2: columns a head marks as a change or a percentage hold no figure
    changes = [(c.first, c.last) for g in head for c in g if c.text.strip()
               and _CHANGE.search(c.text) and not _dates(c.text.lower())
               and not _label_ends(c.text.lower(), 12)[0]
               and not _YEARS.search(c.text)]
    changes += [(c.first, c.last) for g in head for c in g if _CONVENIENCE.search(c.text)]
    parents = [(c.first, c.last) for g in head for c in g if _PARENT_HEAD.match(c.text)] \
        if any(_CONSOLIDATED_HEAD.match(c.text) for g in head for c in g) else []
    titled = _titled(head_texts, before)
    if not current:
        return []
    def aligned(cells: list[_Cell], lab: tuple[int, str]
                ) -> tuple[list[tuple[_Cell, Decimal, int]], list[tuple[int, _Cell, Decimal, int]]]:
        """Rule 2: a row's numbers, and each under its period (index into `periods`)."""
        nums = [(c, v, j) for j, c in enumerate(cells)
                if c.first >= lab[0] and (v := _signed(cells, j)) is not None
                and not any(a <= c.first < b for a, b in changes)]
        if len(nums) == len(periods):
            return nums, [(k, c, v, j) for k, (c, v, j) in enumerate(nums)]
        return nums, [(k, c, v, j) for c, v, j in nums for k, p in enumerate(periods)
                      if p.first <= c.first < p.last]

    out: list[Figure] = []
    heading, above, last = "", None, None  # last: the metric of the data row before
    # rule 6: the periods (indexes into `periods`) in which a line below the last net income line
    # took dividends or a preferred share's due from it (None: no net income line yet)
    deducted: set[int] | None = None
    row_scale = table_scale
    over = ""  # the heading row just above (rule 3)
    chain: tuple[int, bool] | None = None  # rule 6: a revenue row; other revenue rows below it?
    totals: list[tuple[int, int]] = []  # rule 6: (a part's row, its total's row)
    for i, (cells, lab) in enumerate(zip(grid, labels, strict=True)):
        texts = [c.text for c in cells if c.text.strip()]
        if lab is None and i >= first_data and texts and _JV_HEADING.search(texts[0]):
            break  # rule 7: a heading row naming a joint venture: the rows below are its own
        if lab is None and i >= first_data and texts and _NON_GAAP_HEADING.search(texts[0]) \
                and (len(texts) == 1 or _periods([cells], fye_month, period.year)):
            break  # rule 7: a head or heading row naming a non-GAAP view: the rows below are its
        if lab is None and i > first_data:
            # rule 3: a head inside the table (this row and the rows below it before the next data
            # row, read as the table's head is) naming another period: the rows below are its
            end = next((k for k in range(i + 1, len(labels)) if labels[k] is not None), len(labels))
            if _reheads(_head(grid[i:end], rows[i:end], end - i), [periods[k] for k in current],
                        period, fye_month, over):
                break
        over = texts[0] if lab is None and len(texts) == 1 else ""
        if lab is None and texts:
            chain = None
        if i >= first_data and len(texts) > 1 \
                and all(_UNIT_CELL.match(t.strip()) for t in texts[1:]):
            # rule 4: a units row inside the table ("Balance sheet | £bn | £bn") scales the rows
            # below it
            s, cur = scaled(texts[1:])
            if s is not None:
                row_scale = (s, cur or table_scale[1] or head_currency)
            heading, above = key_of(texts[0]), last
            continue
        if lab is None:
            if len(texts) == 1 and not _NUMBER_CELL.fullmatch(texts[0]) and (
                    i >= first_data or not (_all_dates(texts[0].lower())
                                            or _YEARS.search(texts[0]))):
                heading, above = key_of(texts[0]), last
                s, cur = scaled([texts[0]])
                if s is not None:  # rule 4: a heading row naming a scale scales the rows below
                    row_scale = (s, cur or table_scale[1] or head_currency)
            continue
        raw = lab[1]
        key = key_of(raw)
        if key == "total" and heading:  # statements.py rule 5: "Total" under "Revenues:"
            key = heading if heading.startswith("total ") else f"total {heading}"
        metric, attributable = line_of(key, heading, above, common)
        to_common = metric == "net_income" and attributable and common \
            and bool(_TO_COMMON.search(key))
        if metric == "net_income" and (deducted is None or not attributable):
            deducted = set()
        elif metric is None and deducted is not None and _DEDUCTED.search(key):
            deducted |= {k for k, _, v, _ in aligned(cells, lab)[1] if v}
        last = metric
        if metric == "revenue":
            if chain is not None and chain[1]:
                totals.append((chain[0], i))
            chain = (i, False)
        elif chain is not None and _OTHER_REVENUE.match(key):
            chain = (chain[0], True)
        else:
            chain = None
        if metric is None:
            continue
        scale, currency = row_scale
        own = scaled([raw])
        if own[0] is None:  # rule 4: a units cell between the label and the numbers ("M$")
            first = next((c.first for c in cells if c.first >= lab[0]
                          and number(c.text) is not None), None)
            own = scaled(c.text for c in cells if c.first >= lab[0] and c.text.strip()
                         and (first is None or c.first < first)
                         and not _NUMBER_CELL.search(c.text.replace("000", "")))
        if own[0] is not None:
            scale, currency = own[0], own[1] or currency or head_currency  # rule 5
        nums, hits = aligned(cells, lab)
        if len(hits) < len(nums):
            if any(h[0] in current for h in hits) or not hits:
                read.leave("misaligned")  # rule 2: a number under no period
            continue
        hits = [h for h in hits if h[0] in current]
        if attributable and deducted and (after := [h for h in hits if h[0] in deducted]):
            # rule 6: the ordinary holders' share left after them is not the owners' line
            read.leave("after_dividends", len(after))
            hits = [h for h in hits if h[0] not in deducted]
        if not hits:
            continue
        named = scale is not None
        if not named:
            scale = 1  # rule 4: as printed; gold reads it only where its size checks out
        # rule 6: an owners' row under a heading naming only a loss is one too (Platinum Group
        # Metals' "Loss attributable to: | Shareholders of Platinum Group Metals Ltd. | 542,415")
        loss_only = bool(_LOSS_ONLY.match(key) or attributable and _OWNER_ROW.match(key)
                         and _LOSS_ONLY.match(heading))
        # rule 6: and one under a heading naming a loss before its opposite in parentheses prints
        # a loss plain, a profit in parentheses (NexGen's "Loss (profit) attributable to:")
        reverse = bool(attributable and _OWNER_ROW.match(key) and _LOSS_FIRST.match(heading))
        if loss_only and len({"(" in c.text or _bracketed(cells, j)
                              for c, v, j in nums if v != 0}) > 1:
            read.leave("sign", len(hits))  # rule 6: a loss line printed both ways
            continue
        for k, c, v, j in hits:
            p = periods[k]
            months = None if metric in INSTANT else p.months
            if metric not in INSTANT and months is None:
                read.leave("no_length")
                continue
            end = next(e for e in p.ends if abs((e - period).days) <= CURRENT_DAYS)
            value = -abs(v) if loss_only else -v if reverse else v
            if metric in ("revenue", "total_assets") and value <= 0:
                read.leave("not_positive")  # rule 6: revenue and assets are never zero or less
                continue
            out.append(Figure(metric, value * scale, scale,
                              Decimal(scale) / (10 ** _decimals(c.text)), named, currency, end,
                              months,
                              raw[:500], section_key, table_no, i, j, titled, attributable,
                              table_no if statement is None else statement, p.labelled,
                              to_common, any(a <= c.first < b for a, b in parents)))
    for part, total in totals:  # rule 6: the total, not its part above it, in the periods it gives
        given = {(f.period_end, f.months) for f in out if f.row_no == total}
        out = [f for f in out if f.row_no != part or (f.period_end, f.months) not in given]
    return out


def _agree(pool: list[Figure]) -> bool:
    """Rule 8: every two within 0.5% of the largest, or within the coarser figure's last printed
    digit (the largest less the smallest, whatever the candidates' order)."""
    top = max(abs(f.value) for f in pool)
    slack = max(AGREE * top, max(f.precision for f in pool))
    return max(f.value for f in pool) - min(f.value for f in pool) <= slack


def choose(candidates: list[Figure], read: Read,
           reprints: dict[tuple[str, int], tuple[str, int]] | None = None) -> list[Figure]:
    """Rule 8: one figure per metric and period, or none. `reprints`: a table printed cell for cell
    as an earlier one, mapped to it (one witness, not two)."""
    reprints = reprints or {}
    groups: dict[tuple, list[Figure]] = {}
    revenue: dict[tuple, set[tuple[str, int]]] = {}  # (end, months) -> tables giving it
    revenue_read: dict[tuple, Figure] = {}  # (end, months) -> the revenue read
    whole: dict[tuple, set[tuple[str, int]]] = {}  # ... tables printing it as read, no scale named
    for f in candidates:
        groups.setdefault((f.metric, f.period_end, f.months), []).append(f)
    out = []
    for (metric, end, months), cands in sorted(groups.items(), key=lambda g: g[0][0] != "revenue"):
        pool = cands
        if metric in ANCHORED:
            # net income and operating income from a table giving the period's revenue as read
            # (a segment's or a subsidiary's table gives another), else printed alike in two
            # tables or more (a release without a revenue line)
            rev = revenue.get((end, months), set())
            pool = [f for f in cands if (f.section_key, f.statement) in rev]
            # (else net income's whole or its owners' lines alike, the two differing by the
            # non-controlling interests: those tables' figures)
            for alike in (cands, [f for f in cands if not f.attributable],
                          [f for f in cands if f.attributable]):
                tables = {(f.section_key, f.statement) for f in alike}
                if not pool and len({reprints.get(t, t) for t in tables}) > 1 and _agree(alike):
                    pool = [f for f in cands if (f.section_key, f.statement) in tables]
            if not pool:
                read.leave("unanchored", len(cands))
                continue
        if metric == "net_income" and any(f.attributable for f in pool):
            # the owners' line, but not one under a thousandth of the whole its column prints: a
            # per-share amount under the owners' words (Galiano's "Net (loss) income attributable
            # to common shareholders | (0.02)" below "Net (loss) income | (4,759)")
            pool = [f for f in pool if f.attributable and not any(
                not g.attributable and (g.section_key, g.table_no, g.col_no)
                == (f.section_key, f.table_no, f.col_no)
                and abs(f.value) * 1000 < abs(g.value) for g in pool)] \
                or [f for f in pool if not f.attributable]
        pool = [f for f in pool if f.titled] or pool
        currencies = {f.currency for f in pool}
        codes = currencies - {DOLLAR, None}
        if len(currencies) > 1 and len(codes) == 1 \
                and (DOLLAR not in currencies or codes <= _DOLLAR_SIGNED):
            currencies = codes  # none named, or a bare "$" beside the dollar (or peso) another
            #                     table names: that one
        elif currencies == {DOLLAR, None}:
            currencies = {DOLLAR}  # a bare "$" beside none named: "$" (gold reads both alike)
        if len(currencies) > 1 or not _agree(pool):
            read.leave("ambiguous", len(cands))
            continue
        chosen = min(pool, key=lambda f: (f.precision, not f.titled, f.parent, f.section_key,
                                          f.table_no, f.row_no, f.col_no))
        chosen = replace(chosen, currency=currencies.pop())
        rv = revenue_read.get((end, months))
        if metric in ANCHORED and not any(f.scale_named for f in pool) and (
                rv is not None and rv.scale_named
                and (chosen.section_key, chosen.statement) not in whole[(end, months)]
                or rv is None and any(f.scale_named for f in cands)
                and not any(f.scale_named and _agree([g, f]) for f in cands for g in cands
                            if (g.section_key, g.statement)
                            == (chosen.section_key, chosen.statement))):
            # no scale named beside a revenue read in a named one, and its own table doesn't
            # print that revenue as read (in the same units), or, no revenue read, beside lines
            # read in a named one and its table prints none of them (Stellantis' owners' "(179)"
            # beside its statements' (179) million): its scale is unknown
            read.leave("unscaled_beside_scaled", len(cands))
            continue
        out.append(chosen)
        if metric == "revenue":
            revenue[(end, months)] = {(f.section_key, f.statement) for f in cands
                                      if _agree([chosen, f])}
            revenue_read[(end, months)] = chosen
            whole[(end, months)] = {(f.section_key, f.statement) for f in cands
                                    if not f.scale_named and _agree([chosen, f])}
    return sorted(out, key=lambda f: (f.metric, f.period_end, f.months or 0))


def read(tables: Iterable[tuple[str, int, Sequence[dict], str]], period: date,
         fye_month: int = 12) -> Read:
    """Every table of one release, in order: (section key, table number, rows, the text before
    the table)."""
    r = Read()
    tables = list(tables)
    period = r.period = own_period(tables, period, fye_month)
    # rule 4: a release naming Chilean pesos (its tables or the text before them) writes Chile's
    # thousands as "M$"
    m_dollar = not any(_CHILEAN.search(before) or any(_CHILEAN.search(c) for row in rows
                                                      for c in row.get("cells", []))
                      for _, _, rows, before in tables)
    others = investees("\n".join(before for _, _, _, before in tables))
    # rule 6: no row of the release names preferred dividends or preferred holders' share
    common = not any(_PREFERRED.search(next((c for c in row.get("cells", []) if c.strip()),
                                            "").lower())
                     for _, _, rows, _ in tables for row in rows)
    # rule 6: the numbers its non-controlling interests' rows print
    minority = frozenset(abs(v) for _, _, rows, _ in tables for row in rows
                         if (cells := [c for c in row.get("cells", []) if c.strip()])
                         and _MINORITY.search(key_of(cells[0]))
                         for c in cells[1:] if (v := number(c)) is not None)
    candidates: list[Figure] = []
    previous: tuple[str, int, Sequence[dict]] | None = None
    statement = 0
    for key, n, rows, before in tables:
        if not (previous and previous[0] == key and _continues(previous[2], before)):
            statement = n
        candidates += read_table(rows, before, period, fye_month, section_key=key, table_no=n,
                                 statement=statement, read=r, m_dollar=m_dollar, others=others,
                                 common=common)
        previous = (key, n, rows)
    candidates = as_recorded(candidates, reconciliations(tables, period, fye_month), r)
    # rule 8: a table printed cell for cell as an earlier one (another exhibit's reprint)
    first: dict[tuple, tuple[str, int]] = {}
    reprints = {(key, no): first.setdefault(tuple(
        tuple(" ".join(c.split()).lower() for c in row.get("cells", []) if c.strip())
        for row in rows), (key, no)) for key, no, rows, _ in tables}
    # rule 6: a common shares' line stands where the release's whole net income for its period
    # less it is nothing or a number the release prints on a non-controlling interests' row, or
    # where another owners' line prints it alike
    wholes = [f for f in candidates if f.metric == "net_income" and not f.attributable]
    owners = [f for f in candidates if f.attributable and not f.common]
    kept = [f for f in candidates if not f.common or any(
        (g.period_end, g.months) == (f.period_end, f.months)
        and any(abs(abs(g.value - f.value) - n * f.scale) <= max(g.precision, f.precision)
                for n in (Decimal(0), *minority))
        for g in wholes) or any(
        (g.metric, g.period_end, g.months) == (f.metric, f.period_end, f.months)
        and abs(g.value - f.value) <= max(g.precision, f.precision) for g in owners)]
    if len(kept) < len(candidates):
        r.leave("common_unproven", len(candidates) - len(kept))
    r.figures = _dated(choose(kept, r, reprints))
    return r


# rule 7: a reconciliation of the amounts a release reports to adjusted ones ("4Q24 Non-recurring
# Adjustments | As recorded | Adjustments | Adjusted"): its reported and adjusted columns' heads
_RECORDED = re.compile(r"^(?:as\s+)?(?:recorded|reported)$", re.I)
_ADJUSTED = re.compile(r"^adjusted$", re.I)


@dataclass(frozen=True)
class Reconciled:
    """Rule 7: one line of a reconciliation, as printed: its reported and adjusted numbers."""
    recorded: Decimal
    adjusted: Decimal
    decimals: int            # the reported number's printed decimals
    label: str
    section_key: str
    table_no: int
    row_no: int
    col_no: int


def reconciliations(tables: Sequence[tuple[str, int, Sequence[dict], str]], period: date,
                    fye_month: int) -> dict[tuple, Reconciled]:
    """Rule 7: the lines (metric, end, months) of the release's reconciliations of its reported
    amounts to adjusted ones: a head naming one current period ("4Q24 Non-recurring Adjustments")
    and an "As recorded" (or "As reported", "Reported") and an "Adjusted" column."""
    out: dict[tuple, Reconciled] = {}
    for key, n, rows, _ in tables:
        grid = [_cells(r) for r in rows]
        labels = _labels(grid, rows)
        first = next((i for i, lab in enumerate(labels) if lab is not None), None)
        if first is None:
            continue
        head = _head(grid, rows, first)
        cols = [(c.first, c.last) for g in head for c in g if _RECORDED.match(label_key(c.text))]
        adj = [(c.first, c.last) for g in head for c in g if _ADJUSTED.match(label_key(c.text))]
        if len(cols) != 1 or len(adj) != 1:
            continue
        current = [p for p in _periods(head, fye_month, period.year) if p.months is not None
                   and any(abs((e - period).days) <= CURRENT_DAYS for e in p.ends)]
        if len(current) != 1:
            continue
        p = current[0]
        end = next(e for e in p.ends if abs((e - period).days) <= CURRENT_DAYS)
        for i, lab in enumerate(labels):
            metric = lab and line_of(key_of(lab[1]), "", None)[0]
            if not lab or metric not in ("revenue", *ANCHORED):
                continue
            row = grid[i]
            got = {}
            for name, (a, b) in (("recorded", cols[0]), ("adjusted", adj[0])):
                got[name] = next(((j, v) for j, c in enumerate(row) if a <= c.first < b
                                  and (v := _signed(row, j)) is not None), None)
            if got["recorded"] is None or got["adjusted"] is None:
                continue
            (j, rec), (_, adjusted) = got["recorded"], got["adjusted"]
            out.setdefault((metric, end, p.months), Reconciled(
                rec, adjusted, _decimals(row[j].text), lab[1][:500], key, n, i, j))
    return out


def as_recorded(candidates: list[Figure], lines: dict[tuple, Reconciled], read: Read
                ) -> list[Figure]:
    """Rule 7: a table printing a reconciled line's adjusted number, not its reported one, is the
    adjusted view: its figures are left out (adjusted), and each line the reconciliation gives
    stands in their place from its reported column, in each figure's own scale, currency and
    title (Azul's "Income statement (R$ million)¹", operating results "adjusted for non-recurring
    items")."""
    if not lines:
        return candidates

    def near(f: Figure, x: Decimal, r: Reconciled) -> bool:
        return abs(f.value / f.scale - x) <= max(f.precision / f.scale, Decimal(10) ** -r.decimals)

    views = {(f.section_key, f.statement) for f in candidates
             if (r := lines.get((f.metric, f.period_end, f.months))) is not None
             and near(f, r.adjusted, r) and not near(f, r.recorded, r)}
    if not views:
        return candidates
    out = []
    for f in candidates:
        if (f.section_key, f.statement) not in views:
            out.append(f)
            continue
        read.leave("adjusted")
        if (r := lines.get((f.metric, f.period_end, f.months))) is not None:
            # in the figure's own scale, currency and title: rule 8 chooses among them as before
            out.append(replace(f, value=r.recorded * f.scale,
                               precision=Decimal(f.scale) / (10 ** r.decimals), label=r.label,
                               section_key=r.section_key, table_no=r.table_no, row_no=r.row_no,
                               col_no=r.col_no, statement=r.table_no))
    return out


def _dated(figures: list[Figure]) -> list[Figure]:
    """Rule 3: a figure read at a label's month end takes the date the release's other figures give
    that period, within 7 days (ATS's "Q1 2026" beside its statements' three months ended June 29,
    2025); where the same metric is read at that date, it gives way to it if they agree."""
    dated = [f for f in figures if not f.labelled]
    out = []
    for f in figures:
        near = sorted({g.period_end for g in dated if g.period_end != f.period_end
                       and abs((g.period_end - f.period_end).days) <= CURRENT_DAYS},
                      key=lambda d: (abs((d - f.period_end).days), d)) if f.labelled else []
        same = [g for g in dated if g.metric == f.metric and g.months == f.months
                and g.period_end in near]
        if same and any(_agree([f, g]) for g in same):
            continue
        out.append(replace(f, period_end=near[0]) if near and not same else f)
    return out


_CONTINUED = re.compile(r"\((?:continued|concluded|cont'?d\.?)\)|^continued$", re.I)


def _continues(rows: Sequence[dict], before: str) -> bool:
    """Rule 8: a table continues the one before it in its section when that one ends with
    "(Continued)" or a line just before it says "(Continued)" / "(Concluded)"."""
    last = next((c for row in reversed(rows) for c in row.get("cells", []) if c.strip()), "")
    lines = [x for x in before.split("\n") if x.strip()][-TITLE_LINES:]
    return bool(_CONTINUED.search(last.strip())) or any(_CONTINUED.search(x.strip())
                                                         for x in lines)


def reading_day(period_of_report: date | None, filed: date) -> date:
    """Rule 3: the day a release is read as of: its period of report, or its filing date when it
    has none or gives a later one (a release can't report a period that hasn't ended)."""
    return filed if period_of_report is None or period_of_report > filed else period_of_report


def own_period(tables: Sequence[tuple[str, int, Sequence[dict], str]], period: date,
               fye_month: int) -> date:
    """Rule 3: the release's period. Its period of report, unless no table of figures states a
    period ending within 7 days of it (a 6-K dated by its filing): then the latest period those
    tables state ending on or before it, within 135 days."""
    ends: set[date] = set()
    for _, _, rows, before in tables:
        grid = [_cells(r) for r in rows]
        labels = _labels(grid, rows)
        if not any(lab and line_of(key_of(lab[1]), "", None)[0] for lab in labels):
            continue
        first = next((i for i, lab in enumerate(labels) if lab is not None), None)
        if first is None:
            continue
        for p in _periods(_head(grid, rows, first), fye_month, period.year, period_line(before)):
            ends.update(p.ends)
    if any(abs((e - period).days) <= CURRENT_DAYS for e in ends):
        return period
    earlier = [e for e in ends if e <= period and (period - e).days <= 135]
    return max(earlier) if earlier else period


def period_start(end: date, months: int | None) -> date | None:
    """The first day of a period `months` long ending on `end` (None for an instant): a month
    end's period starts on a month's first day ("three months ended March 31" from January 1),
    another's the day after the same day `months` months before."""
    if months is None:
        return None
    k = end.year * 12 + end.month - 1 - months  # zero-based month index `months` months before
    y, m = divmod(k, 12)
    if (end + timedelta(days=1)).day == 1:
        return _month_end(y, m + 1) + timedelta(days=1)
    day = min(end.day, _month_end(y, m + 1).day)
    return date(y, m + 1, day) + timedelta(days=1)


def fye_month(fiscal_year_end: str | None) -> int:
    """silver.companies.fiscal_year_end ('MMDD') as the month a fiscal year ends in; a 52-53 week
    year ending in a month's first week ends the month before; December when unknown."""
    if fiscal_year_end and re.match(r"^(0[1-9]|1[0-2])\d{2}$", fiscal_year_end):
        m, d = int(fiscal_year_end[:2]), int(fiscal_year_end[2:])
        return (m - 2) % 12 + 1 if d <= 7 else m
    return 12
