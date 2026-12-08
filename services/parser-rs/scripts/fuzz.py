"""Differential test: random malformed HTML through both parsers, outputs must be identical.

Usage: python scripts/fuzz.py [--n 20000] [--seed 1] [--tokens 60] [--rust CMD]

Use --tokens 2000 for documents larger than libxml2's 4000-byte read size.

Each document is parsed as an exhibit (the whole html_to_text) and as a 10-K, 10-Q, 8-K, 20-F
(rule 12) and 6-K and 40-F/A (rule 13); sections are compared with their rule 11 tables, and a
primary document's printed facts (rule 14).
Failing inputs are written to fuzz-failures/ for replay.
"""

import argparse
import json
import random
import shlex
import tempfile
from collections import Counter
from pathlib import Path

from bench import HERE, python_parse, rust_lines, rust_result

TAGS = ["html", "head", "body", "title", "p", "div", "span", "td", "th", "tr", "table", "b",
        "font", "a", "li", "ul", "h1", "h3", "script", "style", "textarea", "xmp", "iframe",
        "noscript", "br", "hr", "img", "meta", "header", "ix:header", "section", "center", "form",
        "dd", "dt", "dl", "select", "option", "frameset", "noframes", "link", "base", "caption",
        "col", "thead", "tbody", "pre", "address", "blockquote", "P", "DIV", "TD", "x}p", "i",
        "plaintext", "noembed", "Body", "HEAD", "Title", "frame", "embed", "ol", "dir",
        # rule 11: tables, rows, cells and head rows, more often
        "table", "tr", "td", "td", "th", "thead", "TR", "x}td", "tfoot",
        # rule 14: inline XBRL facts, contexts and units
        "ix:nonFraction", "ix:nonfraction", "IX:NONFRACTION", "ix2:nonFraction", "xbrli:context",
        "xbrli:unit", "xbrli:measure", "xbrli:divide", "xbrli:startDate", "xbrli:endDate",
        "xbrli:instant", "xbrldi:explicitMember", "xbrldi:typedMember", "nonfraction",
        "x}ix:nonfraction", "ix:hidden"]
ATTRS = ["", " style='display:none'", ' style="display: none"', " style=DISPLAY:NONE",
         " style", " class=x", " style='color:red' style='display:none'",
         ' http-equiv="Content-Type" content="text/html; charset=windows-1252"',
         ' charset="utf-8"', " charset=iso-8859-1", " a=&amp;b", " / ", " x='a>b'", " =y",
         ' style="display&#58;none"', " STYLE='x;display:none;y'", " style=display:none/",
         # rule 11: colspans
         " colspan=2", " colspan='3'", " COLSPAN=0", " colspan=&#52;", " colspan=x",
         " colspan=' 12px'", " colspan=99999999999999999999", " colspan", " colspan=2 colspan=5",
         # rule 14: ids, names, references and the attributes kept as written
         ' id="c1"', " id=c2", " ID='u1'", ' id="c1" id="c2"', " id", ' id=""',
         ' name="us-gaap:Revenues" contextRef="c1" unitRef="u1"', " name=x:y contextref=c2",
         ' name="" contextRef="c1"', ' NAME="a:B" CONTEXTREF="c1" unitref=u2', " name=a:B",
         ' name="a:C" contextRef="c2" scale="6" sign="-" decimals="-6"'
         ' format="ixt:num-dot-decimal"',
         ' name="a:D" contextRef="c1" scale decimals=INF', ' contextRef="c1" contextref="c2"',
         ' name="a:&amp;E" contextRef="c&#49;"', " style='display:none' name=a:F contextRef=c1"]
TEXT = ["Item 7.", "Item 1A", "ITEM 2.02 Results", "PART II", "Part I", "Item 8. Financial",
        "Management’s discussion and analysis", "Management's Discussion and Analysis of x",
        "Report of Independent Registered Public Accounting Firm", "Item\n7", "Part\tIV.",
        "Revenue grew.", "x" * 60, "&amp;", "&amp", "&notin;", "&notit;", "&#65;", "&#x41",
        "&#150;", "&#0;", "&#xD800;", "&#99999999;", "&;", "&#;", "&#x;", "&nbsp", "&copy=",
        "&AMP;", "&lt", "&#x7f;", " ", "  ", "\t", "\r\n", "\r", "\n",
        "\xa0", "​", " ", "　", "é", "’", "İtem 3", "\x00",
        "a < b", "<3", "< x", "</ >", "</3>", "<!x>", "<!-- c -->", "<!--->", "<!-->",
        "<!-- a --!>", "<?pi?>", "<!DOCTYPE x>", "</p>", "</body>", "</html>", "</td>",
        "<p/>", "<div/>", "<br/>", "</table>", "</div>",
        "<script><!-- <script> </script> --> x</script>", "<!--<script>", "Item \u0663.",
        "Part\nII", "Item 1.\nItem 1.\n", "Item 2.\nRisk\n", "Item 7. MD&A\n" * 2,
        "Management’s discussion and analysis " + "y" * 100, "\u212aey", "ıtem 4", "ſ",
        "<ix:header>Item 9</ix:header>", "<title>Item 5</title>", "\x85", "\ufeff",
        "http-equiv content charset=koi8-r ", "<!-- HTTP-EQUIV CONTENT CHARSET=iso-8859-2 -->",
        "y" * 3000,
        # rule 9: item titles without numbers, their core (punctuation, parenthetical) and fold
        "\nRISK FACTORS\n", "\nLegal Proceedings.\n", "\nExhibits:\n", "\nBusiness\n",
        "\nControls and Procedures (Unaudited)\n", "\nOther Information ()\n",
        "\nMANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF"
        " OPERATIONS (“MD&A”)\n", "\nPart I, Item 2\n", "\nPART II—OTHER INFORMATION\n",
        "\nRİSK FACTORS\n", "\nFORM 10-K SUMMARY\n", "\nUnregistered Sales of Equity Securities"
        " and Use of Proceeds (a list longer than twenty)\n", "\nExhibits (a))\n", "Risk Factors",
        # rule 16: 8-K item headings without "Item " (and numbers that are none); rule 4: a
        # backward cross-reference Part heading
        "\nItem. 2.02 Results\n", "\nItem2.02\n", "\nItems 5.02 x\n", "\n5.02. Departure\n",
        "\n9.01\n8.02\n", "\n1.05x as\n", "\nITEM:\n7.01\n", "\n6.10 Alt\n", "\n6.07 -\n",
        "\nİtems 8.01\n", "\nItemſ 1.01\n", "\n2.02\u2014Results\n", "\n4.02(a)\n",
        "\nPart I, Item 1A of\n", "\nPART I,\n", "\nPart II, Item 1\n", "\nPart IV , x\n",
        # rule 3: an item's own next heading, Part-less 10-Q contents; rule 17: a 10-K's
        # statements headed "Item 1" (and titles that are none)
        "\nITEM 15. EXHIBITS\nITEM 15(A)(1)\n", "\nItem 1.\nItem 2.\nPART I\nItem 1.\n",
        "\nPART I\nItem 1. Financial Statements\n", "\nItem 1 CONSOLIDATED  FINANCIAL STATEMENTS\n",
        "\nItem 1 - Interim condensed financial statements\n", "\nItem 1 Financial statementſ\n",
        "\nItem 1 \u212aonsolidated Financial Statements\n", "\nItem 1 Notes to Financial\n",
        # rule 18: Item headings run into their title, combined items (and lines that are none)
        "\nITEM 8FINANCIAL STATEMENTS\n", "\nITEM 9ACONTROLS\n", "\nITEM 1BUSINESS. \n",
        "\nItem 2Management\u2019s Discussion\n", "\nITEM 6[RESERVED]\n", "\nItem 1Ax\n",
        "\nITEM 4\u212aMINE\n", "\nITEM 7XRISK\n", "\nItem\n1Business\n",
        "\nItem 1\u0661Business\n",
        "\nItems 1 and 2. Business\n", "\nITEMS 1 & 2\nBUSINESS\n", "\nItems 1, 2 Risk\n",
        "\nItems 1and 2 Business\n", "\nItems 1A and 1B Risk\n", "\nİtems 2 AND 3. Management\n",
        "\nItems 10, 11 and 12 of\n", "\nItems 1 \u212and 2 Business\n", "\nItems 1 & 2.02 x\n",
        # rule 19: 8-K cross-references, combined items, lower-case titles (and traps)
        "\nItem 7.01, including\n", "\nItem 2.02 and 7.01. Results\n", "\nItem 2.02 result of\n",
        "\nItem 2.02 and Item 7.01 of\n", "\nItem 2.02 results\n", "\nItem 3.02, Unregistered\n",
        "\nItem 1A of our\n", "\nItem 5.05 amendment\n", "\nItem 8.01 & Item\u017f 9.01; other\n",
        "\nItem 2.02 ANDitems:7.0\u0661 of\n", "\nItem 7.01 \u00e9xhibit\n", "\n2.02 of this\n",
        "\nItem 7.01 ,; regulations\n", "\nItem 6.07 changes\n", "\nItem 9.01 and\n",
        "\nItem 4.02 non-reliance\n", "\nItem 2.01, Item 3.01 and Item 5.03 of\n",
        "\nItem 9.01(a) will\n", "\nItem 9.01(d) Exhibits\n", "\nItem 7.01 (including\n",
        "\nItem 2.01(abcd) of\n", "\nSee\nItem 1.01. The\n", "\nItem 8.01 (1) x\n",
        "\nItem 2.01 ;and item 3.0\u0661, of\n", "\nItem 5.02(\u00e9) of\n",
        # rule 11: table fragments (rows, cells, spans, head rows, nesting, spacer cells)
        "<table><tr><td>Revenue</td><td>$</td><td>1,234</td></tr><tr><td> </td></tr>",
        "<tr><td>a</td><td colspan=2> b  c </td></tr>", "<tr><th>x</th><th></th></tr>",
        "<thead><tr><td></td><td colspan='3'>Three Months Ended</td></tr></thead>",
        "<td>\xa0</td>", "<td>$\xa0 1,100 </td>", "<td><p>Net</p><p>sales</p></td>", "</td><td>",
        "</tr><tr>", "<table><tr><td>in<table><tr><td>ner</td></tr></table></td></tr></table>",
        # rule 12: 20-F items, sub-item headings and the 3.D risk factors line
        "\nItem 3. Key Information\n", "\nD. Risk Factors\n", "\n3.D RISK FACTORS\n", "Item 3.D",
        "\nItem 3.D. Risk factors\n", "Item 5.A", "ITEM 4.B.", "Item 3.Dividends", "Item 4A",
        "Item 5A",
        "Item 16F", "\nItem 18. Financial Statements\n", "\n3.D\u2014Risk Factors (continued)\n",
        "\nİtem 3.d - Rİsk factors\n", "\nD Risk Factors.\n", "Item 2.02.A", "\ndRisk Factors\n",
        # rules 12b and 10d: hard-wrapped 3.D headings and 20-F titles
        "\nD.\nRISK\nFACTORS\n", "\n3.\nD.\nRisk\nFactors\n", "\n(D) RISK FACTORS\n", "\nRisk\n",
        "\nFactors\n", "\nItem 4. Information on\nthe Company\n", "\nITEM 5. OPERATING\nAND\n",
        # rule 14: a header's contexts and units, and facts (whole, so many land in the text)
        '<div style="display:none"><ix:header><xbrli:context id="c1"><xbrli:period>'
        "<xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate> 2026-03-31 </xbrli:endDate>"
        '</xbrli:period></xbrli:context><xbrli:context id="c2"><xbrli:period><xbrli:instant>'
        '2026-03-31</xbrli:instant></xbrli:period></xbrli:context><xbrli:unit id="u1">'
        '<xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit><xbrli:unit id="u2"><xbrli:divide>'
        "<xbrli:measure>iso4217:EUR</xbrli:measure><xbrli:measure>xbrli:shares</xbrli:measure>"
        "</xbrli:divide></xbrli:unit></ix:header></div>",
        '<xbrli:context id="c3"><xbrli:segment><xbrldi:explicitMember>m</xbrldi:explicitMember>'
        "</xbrli:segment><xbrli:instant>2026-03-31</xbrli:instant></xbrli:context>",
        '<xbrli:context id="c1"><xbrli:instant></xbrli:instant><xbrli:enddate>x</xbrli:enddate>'
        "</xbrli:context>", '<xbrli:unit id="u1"><xbrli:measure>a:b:c</xbrli:measure></xbrli:unit>',
        '<ix:nonFraction name="us-gaap:Revenues" contextRef="c1" unitRef="u1" scale="6">1,234'
        "</ix:nonFraction>", '<ix:nonFraction name="us-gaap:Cash" contextRef="c2" unitRef="u2"'
        ' sign="-">5<ix:nonFraction name="a:N" contextRef="c2"> 6 </ix:nonFraction>'
        "</ix:nonFraction>",
        '<td><ix:nonFraction name="a:T" contextRef="c1">\xa0 7\n</ix:nonFraction></td>',
        '<ix:nonFraction name="a:Z" contextRef="c3">8</ix:nonFraction>',
        '<ix:nonFraction name="a:E" contextRef="c1"></ix:nonFraction>', "\n12\nPage\n",
        # rule 15: a 10-Q's contents listing items 1 and 2 with entries, and a gap holding them
        "\nPart I\nItem 1.\nFinancial Statements\nConsolidated balance sheets as of June 30\n3\n"
        "Item 2.\nManagement's Discussion\nConsolidated Financial Highlights\n4\nItem 3. Risk\n"
        "Part II\nItem 1. Legal\nItem 3. Defaults\n",
        "\nCONSOLIDATED BALANCE SHEETS\n", "\nConsolidated financial highlights (unaudited)\n",
        "\nItem 3. Quantitative\n", "\nPart II\nItem 1. Legal Proceedings\n", "\nOperations\n",
        # rule 4: a page header naming the Part of the items before any Part heading; rule 20:
        # Part lines that read as a sentence (and headings that stay)
        "\nItem 1. Business\nPart I\nItem 1A.\n", "\nItem 9A\nPart II\n", "\nItem 15\nPART IV\n",
        "\nPart II, Item 1A of this Quarterly Report\n", "\nPart II of the study\n",
        "\nPart I Our\n", "\nPart III, “Item 10”\n", "\nPart II \"x\"\n", "\nPart I ofthis\n",
        "\nPart II—THIS\n", "\nPart IV: of\n", "\npart Ii other information\n", "\nPart I x7our\n",
        "\nPart II ours\n", "\nPart I ﬀ this\n", "\nPart II, OTHER INFORMATION\n",
        # rule 21: an Item after a Part heading's numeral (titled, untitled, lower-case, 8-K-like)
        "\nPart I. Item 1. Consolidated Financial Statements\n", "\nPART II - ITEM 1A. RISK\n",
        "\nPart II Item 5\nEXHIBITS\n", "\nPart II. Item 7. 1\n", "\nPart I Item 1A and 1B\n",
        "\nPart II. Item 1.01 Entry\n", "\nPart I—Item 2: Management\n", "\nPart I Item 3É\n",
        "\nPart I. Item\n4. Controls\n", "\nPart III, Item 10. Directors\n",
        # rule 18b: "." or ":" after the first combined number
        "\nItems 1. and 2. Business\n", "\nItems 7: & 7A Management\n", "\nItems 1.and 2\n",
        # rule 22: 8-K item numbers in a 10-K's item; rule 23: lettered items written with a mark
        # (titled, untitled, run on, two spaces, outside ASCII, outside the form's letters)
        "\nItem 9B. Other\nItem 5.02. Departure\n", "\nItem 9.01 Exhibits\n", "\nItem 16.10-K\n",
        "\nITEM 1 (A). RISK FACTORS\n", "\nItem 1(a) | Risk Factors\n", "\nItem 1.A. Risk\n",
        "\nItem 1(b) Financial\n", "\nItem 1(a)Risk\n", "\nItem 1  (a) Risk\n",
        "\nItem 1(\u0130) Risk\n", "\nItem 4.A. Executive\n", "\nItem 4(a) Information\n",
        "\nItem 12(a). Security\n", "\nItem 7 (A)\nQuantitative\n", "\nItem 9.a:\n",
        "\nItem 1\u0661(a) Risk Factors\n", "\nItem 1(a) |Risk\n", "\nİtem 9(c) Disclosure\n",
        # rule 5: rule 22's headings end an untitled heading's span
        "\nExhibit\nItem\n2.1\nDeed\nExhibit\nItem\n4.10\n", "\nItem 2 |  Properties\n",
        "\nITEM 2. BUSINESS DESCRIPTION\nItem 2.01. Business\n", "\nItem 9B. Other\n",
        "\nItem 2 / x\n",
        # rule 4: running page headers ("|", "/", continued titles, page numbers), none after a kept
        # Part heading
        "\nItem 7 | Management\u2019s Discussion\n", "\nITEM 7 | Executive Summary\n",
        "\nItem 7 / Results\n", "\nItem 7. MD&A\n", "\nItem 7. MD&A - Results\n",
        "\nITEM 7. MD&A (Continued)\n", "\nItem 7. MD&A \u2013 x\n", "\nItem 7. md&a 34\n",
        "\nItem 7. MD&A 3\u0664\n", "\nItem 7. MD&A -\n", "\nItem 7. MD&A \u2014 \n",
        "\nItem 1. Business\nItem 1 | Business\n", "\nItem 7. \u212aey (x\n", "\nItem 7. Key\n",
        "\nITEM 15 | Exhibits,\nPart IV\nITEM 15 | Exhibits, Financial\n",
        # rule 3: the first item's own next heading when its key repeats later, a Part heading of
        # another Part between an item's two headings; rule 21's items read by rule 23; rule 15:
        # the gap after the contents' last Item heading, the body's Part I heading, an item's title
        "\nItem 15.\nItem 15\nItem 8 \u2013 x\nItem 15(a)\n", "\nItem 9A on Form\nItem 9A.\n",
        "\nItem 8.\nPART IV\n15.\nItem 8.\n", "\nPart II, Item 8\nItem 8.\n",
        "\nPart II: Item 9.A \u2013 CONTROLS AND PROCEDURES\n", "\nPart IV: Item 15 - EXHIBITS\n",
        "\nItem 1. Financial Statements\n3\nItem 2. Management's Discussion\n31\n"
        "Item 6. Exhibits\n",
        "\nPART I - Financial Information\n", "\nMANAGEMENT'S DISCUSSION\n",
        "\nPart I, Item 2. Management's\n", "\nFINANCIAL STATEMENTS\n",
        # rule 17: a Part I heading over the statements after Part IV
        "\nPART IV\nItem 15.\nPART I - FINANCIAL INFORMATION\nREPORT\n"
        "Item 1. Financial Statements\n",
        # rule 18c: Item 1 written otherwise (and lines that are none); rule 3: the form's first
        # item right before the first repeat; rule 15: a 10-K's item 1 by its Part I heading
        "\nITEM I. BUSINESS\n", "\nITEM l. BUSINESS (Continued)\n", "\nITEM1. BUSINESS\n",
        "\nItem\nI. Financial Statements\n", "\nItems 1.Business\n", "\nITEM. 1 BUSINESS\n",
        "\nITEM - 1. Business\n", "\nItem Il\n", "\nItemized\n", "\nItem I, Part\n",
        "\n\u0130tem I. Business\n", "\nITEM I\u00a0\u2013 Business\n", "\nItem\u017f I.\n",
        "\nItem I1\n", "\nITEM I.\nBUSINESS\n", "\nItem l. Reserved\n",
        "\nPART I Item 1. Business\nItem 1A. Risk\nPART I\nItem 1. Business.\nItem 1A. Risk\n",
        "\nPART I.\nBusiness\nItem 7. MD&A\nItem 1. Business.\nItem 7. MD&A\n",
        "\nItem 1. Business\nItem 1A.\nPART I\nBUSINESS\nItem 1A. Risk\n",
        "\nPART I. BUSINESS\n",
        # rule 18c's list of items; rule 3 never back onto Item 1's own contents entry
        "\nItems 1. Legal Proceedings, 3. Defaults and 4. Mine Safety\n",
        "\nITEM I. BUSINESS OVERVIEW, 1A. RISK\n", "\nITEM I. BUSINESS OVERVIEW,\u00a02025\n",
        "\nItem 1. Business\nItem 1. Business\nItem 1A. Risk\nItem 1. Business more\n",
        # rule 24: sentences wrapped onto an Item line (read on, a quoted title, a title then a
        # line going on, a label, an answer, a name), the Part line before one; rule 7: MD&A
        # lines; rule 12: 3.D after an en or em space or run in, a sub-item run in
        "\nSee\nItem 1A of this Report.\n",
        "\nrefer to\nItem 5,\n\u201cMarket for\u201d for more\n",
        "\nItem 10 is incorporated by reference\n", "\nsee\nItem 1A. Risk Factors\nfor more\n",
        "\nItem 4. Controls\na. Disclosure\n", "\nItem 1B. none.\n",
        "\nInformation\nItem 1. Consolidated\ntheMaven, Inc.\n",
        "\nRefer\nto\nPart\nII,\nItem\n5,\n",
        "\nItem 7. \u201cManagement\u2019s Discussion,\u201d of this\n", "\nItem 1 eBay\n",
        "\nManagement's Discussion and Analysis\n",
        "\nManagement\u2019s report on internal control\n",
        "\nItem 3.D.\u2002Risk Factors\n", "\nItem 3.DRisk Factors\n", "\n3.DRISK FACTORS\n",
        "\nItem 3.dRisk Factors\n", "\n(D)RISK FACTORS\n", "\nItem 4.BBusiness Overview\n",
        "\nItem 5.ADSs\n", "\nItem 3.D.\u3000 Risk Factors\n",
        # 12's review: a list after a quoted title, a quotation closed inside the line, a page
        # header or an answer before a title whose next line starts lower-case
        "\nPart I,\nItem 1.\n\u201cBusiness\u201d; (b)\n",
        "\nItem 1. Business\u201d above. In addition\n",
        "\nTable of Contents\nITEM 6. SELECTED FINANCIAL DATA\nin thousands\n",
        "\nNone\nItem 6. Exhibits\nand Reports\n", "\nSee\nItem 1A. Risk Factors\nfor\n",
        # 12's second review: a heading's line before (Madison's lower-case Part line), a
        # misnumbered item's title, a sentence closing a parenthesis, a running header after a
        # sentence, the contents' MD&A line beside one of the body's
        "\npart\nI \u2013 financial information\nItem\n1. Financial Statements.\ninterim\n",
        "\nITEM 17. form 10-k summary\n", "\n(Part III,\nItem 14) to update\n",
        "\nItem\n2 \u2013 Management\u2019s Discussion\n",
        "\nItem 2 contains forward-looking statements\n",
        "\nMANAGEMENT\u2019S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION\n",
        # 12's third review: rule 7's stops (a titled reference, one mentioning the MD&A), an
        # untitled heading before a sentence, a 10-Q's item of another Part, a sentence after a
        # Part heading or a heading rule 5 does not keep
        "\nItem 7A. Quantitative and Qualitative Disclosures About Market Risk\nNot applicable.\n",
        "\nSee Management\u2019s Discussion and Analysis herein.\n", "\nItem 7A\nGENERAL\n",
        "\nItem 8 \u2013 Note 7 to the statements.\n", "\nItem 2. Unregistered Sales\n",
        "\nPart II\npresents,\nPart II,\nItem 7, \u201cManagement\u2019s Discussion\u201d in\n",
        "\nItem 8 of the 2015 Annual Report) are shown net\n",
        # 12's fourth: an MD&A line before Item 7, Item 7's own index line, a later contents'
        "\nManagement\u2019s Discussion and Analysis section of our Annual Report, which is\n",
        "\nManagement\u2019s Discussion and Analysis of Financial Condition\n3-14\n",
        "\nFINANCIAL SECTION TABLE OF CONTENTS\nManagement\u2019s Discussion and Analysis\n",
        "\nManagement\u2019s Report on Internal Control over Financial Reporting 101\n"]
BYTES = [b"\xff", b"\x80", b"\xe2\x80", b"\xc3\xa9"]
RARE = [b"\x0c", b"\x01", b"&#12;", b"&#xFFFE;", b"\xef\xbf\xbe"]  # lxml rejects them in tails
PREFIXES = [b"", b"<?xml version='1.0' encoding='ASCII'?>", b"<html>", b"<!DOCTYPE html>",
            b"\xef\xbb\xbf<html>", b"  \n<HTML><HEAD><TITLE>t</TITLE></HEAD>",
            b"<DOCUMENT>\n<TYPE>EX-99.1\n<TEXT>\n", b"<!-- lead -->\n<html><body>",
            b"<?xml version='1.0'?><html><body><div>",
            # rule 14: a header first, so the facts that follow have contexts and units
            b'<html><body><div style="display:none"><ix:header><xbrli:context id="c1"><x:period>'
            b"<xbrli:startDate>2026-01-01</xbrli:startDate><xbrli:endDate>2026-03-31</xbrli:endDate>"
            b'</x:period></xbrli:context><xbrli:context id="c2"><xbrli:instant>2026-03-31'
            b'</xbrli:instant></xbrli:context><xbrli:unit id="u1"><xbrli:measure>iso4217:USD'
            b"</xbrli:measure></xbrli:unit></ix:header></div>"]
PREFIXES += PREFIXES[-1:] * 3  # often


def document(rng: random.Random, tokens: int) -> bytes:
    out = [rng.choice(PREFIXES)]
    for _ in range(rng.randint(1, tokens)):
        r = rng.random()
        if r < 0.35:
            out.append(f"<{rng.choice(TAGS)}{rng.choice(ATTRS)}>".encode())
        elif r < 0.55:
            out.append(f"</{rng.choice(TAGS)}>".encode())
        elif r < 0.95:
            out.append(rng.choice(TEXT).encode())
        elif r < 0.995:
            out.append(rng.choice(BYTES))
        else:
            out.append(rng.choice(RARE))
    if rng.random() < 0.02:
        out.append(b"<span>a" * rng.randint(250, 260))
    if rng.random() < 0.3:
        out.append(rng.choice([b"<", b"</", b"<p", b"<!--", b"&", b"&#", b"<a href='x"]))
    return b"".join(out)


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--n", type=int, default=20000)
    ap.add_argument("--seed", type=int, default=1)
    ap.add_argument("--tokens", type=int, default=60, help="at most this many per document")
    ap.add_argument("--rust", default=str(HERE / "target/release/parser-rs"))
    args = ap.parse_args()
    rng = random.Random(args.seed)
    failures = Path("fuzz-failures")
    with tempfile.TemporaryDirectory() as tmp:
        manifest = Path(tmp) / "manifest.jsonl"
        entries = []
        with manifest.open("w") as f:
            for i in range(args.n):
                path = Path(tmp) / f"{i}.htm"
                path.write_bytes(document(rng, args.tokens))
                for kind in ("EX-99.1", "10-K", "10-Q", "8-K", "20-F", "6-K", "40-F/A"):
                    e = {"id": f"{i}/{kind}", "path": str(path)}
                    e |= {"exhibit_type": kind} if kind.startswith("EX") else {"form": kind}
                    entries.append(e)
                    f.write(json.dumps(e) + "\n")
        bad = 0
        outcomes: Counter[str] = Counter()
        for e, r in zip(entries, rust_lines(shlex.split(args.rust), manifest, False), strict=True):
            raw = Path(e["path"]).read_bytes()
            py = python_parse(e, raw)
            rs = rust_result(r)
            outcomes[py if isinstance(py, str) else "sections" if py["sections"]
                     else "no sections"] += 1
            if isinstance(py, str) and isinstance(rs, str) or py == rs:
                continue
            bad += 1
            failures.mkdir(exist_ok=True)
            (failures / Path(e["path"]).name).write_bytes(raw)
            if bad <= 5:
                print(f"DIFF {e['id']}: {raw[:300]!r}\n  python {py}\n  rust   {rs}")
    print(f"{args.n} documents x 7 parses: {bad} differences; python outcomes {dict(outcomes)}")
    if bad:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
