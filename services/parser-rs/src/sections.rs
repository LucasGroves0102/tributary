//! Rules 2-9 of the spec in services/parser/src/filing_parser/sections.py. Offsets and lengths
//! count characters, as Python's str does.

use std::collections::{HashMap, HashSet};

use serde::Serialize;

use crate::Error;
use crate::html::{PrintedFact, Row, Table, extract, extract_all};
use crate::pystr::{
    CharIndex, char_len, fold_letter, is_decimal, is_space, is_word, py_strip, upper,
};

pub const PARSER_VERSION: &str = "rust-12"; // 12: a 20-F's 3.D heading after an en or em space, or
// run in ("3.DRisk Factors"), read (rule 12), Item 7 by reference from no MD&A line of the contents
// (rule 7), a sentence wrapped onto an Item line no heading of the body (rule 24); 11: the form's
// first item, unlisted in the contents, right before rule 3's first repeat starts the body (rule 3:
// "PART I Item 1. Business" contents lines), Item 1 written "ITEM I.", "ITEM l.", "ITEM1." read
// (rule 18c), a 10-K's Item 1 placed by its body's Part I heading (rule 15); 10: 8-K item numbers
// outside 8-Ks dropped (rule 22; they still end an untitled heading's span, rule 5), lettered items
// "Item 1(a)" read (rule 23), running page headers of an item skipped (rule 4), "Items 1. and 2."
// read (rule 18b), 8-K item headings without "Item " (rule 16), 8-K cross-references read as none
// (rule 19), a backward cross-reference Part heading skipped and a page header naming the items'
// Part (rule 4), a Part line reading as a sentence dropped (rule 20), no repeat for an item's own
// next heading in its Part (the body starts there when the first item's repeats later), a 10-Q's
// Part-less contents items as Part I and no 8-K contents (rule 3), a 10-K's statements headed "Item
// 1" dropped with their Part I heading (rule 17), Item headings run into their title or combined
// ("Items 1 and 2") read (rule 18), an Item after a Part heading's numeral read (rule 21, then rule
// 23), Part I items 1 and 2 placed by the body's Part I heading or their titles too (rule 15); 9:
// printed facts beside the text (rule 14; the text is 8's), a 10-Q's Part I items 1 and 2 placed by
// its contents (rule 15); 8: 20-F items with 3.D and sub-item headings dropped (rule 12), 6-K /
// 40-F whole documents (rule 13); 7: tables beside the text (rule 11; the text is 6's); 6: "Item
// 7.01Regulation" is 7.01 (rule 2); 5: clean titles (rule 10); 4: title headings (rule 9); 3: MD&A
// by reference, exhibits, SGML envelope

#[derive(Debug, Clone, PartialEq, Eq, Serialize)]
pub struct Section {
    pub key: String,          // 10-K: "1A"; 10-Q: "II-1A"; 8-K: "2.02"
    pub part: Option<String>, // "I", "II", ... when known
    pub item: String,
    pub title: String,
    pub text: String,
    pub char_start: usize, // offsets into html_to_text(document)
    pub char_end: usize,
    pub tables: Vec<Table>, // rule 11
}

pub fn parse(raw: &[u8], form: &str) -> Result<Vec<Section>, Error> {
    Ok(parse_document(raw, form)?.0)
}

/// A primary document's sections (rules 1-13, 15, with rule 11's tables) and printed facts
/// (rule 14).
pub fn parse_document(raw: &[u8], form: &str) -> Result<(Vec<Section>, Vec<PrintedFact>), Error> {
    let (text, tables, mut facts) = extract_all(raw)?;
    let sections: Vec<Section> = find_sections(&text, form)?
        .into_iter()
        .map(|s| with_tables(s, &tables))
        .collect();
    let bounds: Vec<(usize, usize)> = sections
        .iter()
        .map(|s| (s.char_start, s.char_start + char_len(&s.text)))
        .collect();
    for f in &mut facts {
        // rule 14c: the first section whose text holds the fact's characters
        let (a, b) = (f.char_start, f.char_end);
        f.section = sections
            .iter()
            .zip(&bounds)
            .find(|&(_, &(lo, hi))| lo <= a && b <= hi)
            .map(|(s, _)| s.key.clone());
    }
    Ok((sections, facts))
}

/// Rule 8 (and rule 11's tables).
pub fn exhibit_section(
    exhibit_type: &str,
    description: Option<&str>,
    raw: &[u8],
) -> Result<Section, Error> {
    let (text, tables) = extract(raw)?;
    let item = exhibit_type.strip_prefix("EX-").unwrap_or(exhibit_type);
    let section = Section {
        key: exhibit_type.to_string(),
        part: None,
        item: item.to_string(),
        title: match description {
            Some(d) if !d.is_empty() => d.to_string(),
            _ => format!("Exhibit {item}"),
        },
        char_end: char_len(&text),
        text,
        char_start: 0,
        tables: Vec::new(),
    };
    Ok(with_tables(section, &tables))
}

/// Rule 11c: the rows of each table that lie within the section's text, offsets into it; a
/// table with at least two.
fn with_tables(mut section: Section, tables: &[Table]) -> Section {
    let lo = section.char_start;
    let hi = lo + char_len(&section.text);
    for t in tables {
        let rows: Vec<Row> = t
            .rows
            .iter()
            .filter(|r| r.start >= lo && r.end <= hi)
            .map(|r| Row {
                start: r.start - lo,
                end: r.end - lo,
                ..r.clone()
            })
            .collect();
        if rows.len() >= 2 {
            let start = rows.iter().map(|r| r.start).min().unwrap_or(0);
            let end = rows.iter().map(|r| r.end).max().unwrap_or(0);
            section.tables.push(Table { start, end, rows });
        }
    }
    section
}

#[derive(Debug, Clone)]
struct Heading {
    start: usize,  // byte offset
    cstart: usize, // character offset
    part: Option<String>,
    item: Option<String>, // None for a Part heading
    title: String,
    inline_title: String,
    key: String,
    span: usize,
    title_part: Option<&'static str>, // rule 9 title heading: the Part its title belongs to
    xref: bool,       // Part heading followed by ",": "Part I, Item 2" (rule 9 ignores it)
    sentence: bool,   // rule 20: a Part line that reads as a sentence
    title_end: usize, // rule 10: byte offset where the title's line ends ('\n' or the text's end)
    sub: bool,        // rule 12a: an item number followed by ".<letter>" ("Item 3.D")
    cross: bool,      // rule 24: a sentence wrapped onto a line starting "Item"
}

pub fn find_sections(text: &str, form: &str) -> Result<Vec<Section>, Error> {
    if form.starts_with("6-K") || form.starts_with("40-F") {
        return whole(text, form); // rule 13
    }
    let mut headings = headings(text);
    let decimal = |h: &Heading| h.item.as_ref().is_some_and(|i| i.contains('.'));
    // rule 22's headings' character starts: they still end rule 5's spans
    let mut dropped: Vec<usize> = Vec::new();
    if (form.starts_with("10-K") || form.starts_with("10-Q") || form.starts_with("20-F"))
        && headings.iter().any(|h| h.item.is_some() && !decimal(h))
    {
        dropped = headings
            .iter()
            .filter(|&h| decimal(h))
            .map(|h| h.cstart)
            .collect();
        headings.retain(|h| !decimal(h)); // rule 22
    }
    if form.starts_with("10-K") || form.starts_with("10-Q") {
        for h in &mut headings {
            lettered(text, h, form); // rule 23
        }
        headings.retain(|h| !h.sentence); // rule 20
        for i in 0..headings.len() {
            // rule 24: no heading of the body (rule 4)
            let prev = i.checked_sub(1).and_then(|j| headings.get(j));
            let cross = xref_item(text, &headings[i], form, prev);
            headings[i].cross = cross;
        }
        // rule 24: its Part line ("Refer to" / "Part II," / "Item 5,"; "Part" / "II," too)
        let part_lines: Vec<bool> = headings
            .windows(2)
            .map(|w| {
                let m = match_heading(&text[w[0].start..]);
                let end = m.map(|m| w[0].start + m.end);
                w[0].xref && w[1].cross && end.is_some_and(|e| e + 1 == w[1].start)
            })
            .collect();
        for (h, part_line) in headings.iter_mut().zip(part_lines) {
            h.cross |= part_line;
        }
    }
    if form.starts_with("8-K") {
        headings.retain(|h| !xref_8k(h)); // rule 19
    }
    if form.starts_with("10-K") || form.starts_with("10-Q") {
        let read = headings.iter().any(|h| h.item.is_some());
        let unread = unread_headings(text, form, read); // rule 18
        if !unread.is_empty() {
            headings.extend(unread);
            headings.sort_by_key(|h| h.start);
        }
    }
    if form.starts_with("10-K") {
        headings = without_statements_item_1(headings); // rule 17
    }
    if (form.starts_with("10-K") || form.starts_with("10-Q")) && contents_end(&headings, form) == 0
    {
        let mut items = part_line_items(text, &headings); // rule 21
        for h in &mut items {
            lettered(text, h, form); // rule 23 too
        }
        if !items.is_empty() {
            headings.extend(items);
            headings.sort_by_key(|h| h.start);
        }
    }
    if form.starts_with("8-K") && headings.iter().all(|h| h.item.is_none()) {
        let mut items = items_8k(text); // rule 16
        items.retain(|h| !xref_8k(h)); // rule 19
        if !items.is_empty() {
            headings.extend(items);
            headings.sort_by_key(|h| h.start);
        }
    }
    if form.starts_with("20-F") {
        headings.retain(|h| !sub_item_20f(h)); // rule 12a
        if headings.iter().all(|h| h.item.is_none()) {
            return whole(text, form); // rule 12c
        }
    }
    if (form.starts_with("10-K") || form.starts_with("10-Q"))
        && headings.iter().all(|h| h.item.is_none())
    {
        // rule 9
        let titles = title_headings(text, form);
        if !titles.is_empty() {
            let mut merged: Vec<Heading> = headings.iter().filter(|h| !h.xref).cloned().collect();
            merged.extend(titles);
            merged.sort_by_key(|h| h.start);
            let body = body(merged, form, text);
            if body.iter().any(|h| h.item.is_some()) {
                return Ok(sections(text, body, form, &dropped, None, &[]));
            }
        }
    }
    let start = contents_end(&headings, form);
    // rule 5: rule 24's headings (their character starts) still end a heading's span
    let cuts: Vec<usize> = headings
        .iter()
        .filter(|h| h.cross)
        .map(|h| h.cstart)
        .collect();
    // rule 7: from the contents' first heading to the body's, or to a rule 24 heading before
    // it, when rule 3 found contents
    let toc = (start > 0).then(|| {
        let cross = headings[..start].iter().find(|h| h.cross);
        (
            headings[0].start,
            cross.map_or(headings[start].start, |h| h.start),
        )
    });
    let mut body = body_from(&headings, form, start, text, &dropped, &cuts);
    if body.is_empty() {
        return Err(Error::NoHeadings);
    }
    if start == 0 && !cuts.is_empty() {
        let first = repeat(&headings, form, true);
        if first > 0 {
            body = titled_body(body, form, headings[first].cstart); // rule 3: no contents (rule 24)
        }
    }
    if form.starts_with("10-K") || form.starts_with("10-Q") {
        body = contents_items(text, &headings[..start], body, form); // rule 15
    }
    Ok(sections(text, body, form, &dropped, toc, &cuts))
}

/// Rule 15: Part I items 1 and 2 the body has no heading for, placed by their entries in the
/// table of contents (`contents`: rule 2's headings before the body's start); a 10-K's item 1 by
/// the body's Part I heading only.
fn contents_items(
    text: &str,
    contents: &[Heading],
    mut body: Vec<Heading>,
    form: &str,
) -> Vec<Heading> {
    if contents.is_empty() || !body.iter().any(|h| h.item.is_some()) {
        return body;
    }
    let ten_k = form.starts_with("10-K");
    let items: &[&str] = if ten_k { &["1"] } else { &["1", "2"] };
    let missing: Vec<&str> = items
        .iter()
        .copied()
        .filter(|n| {
            let want = key(form, Some("I"), n);
            !body.iter().any(|h| h.item.is_some() && h.key == want)
        })
        .collect();
    if missing.is_empty() {
        return body;
    }
    // each contents heading's Part, as rule 3 tracks it
    let mut parts: Vec<Option<&str>> = Vec::with_capacity(contents.len());
    let mut part: Option<&str> = None;
    for h in contents {
        if h.item.is_none() {
            part = h.part.as_deref();
        }
        parts.push(part);
    }
    // a Part heading after the contents' last Item heading is the body's (rule 24's aside)
    let Some(last) = contents.iter().rposition(|h| h.item.is_some() && !h.cross) else {
        return body;
    };
    let gap = contents[last].title_end;
    let stop = body[0].start;
    if gap >= stop {
        return body;
    }
    let mut added: Vec<Heading> = Vec::new();
    for n in missing {
        let Some(i) = contents
            .iter()
            .zip(&parts)
            .position(|(h, p)| h.item.as_deref() == Some(n) && matches!(p, None | Some("I")))
        else {
            continue;
        };
        let toc = &contents[i];
        let next = contents.get(i + 1).map_or(gap, |h| h.start);
        let entries = if ten_k {
            Vec::new()
        } else {
            entries(text, toc.title_end, next)
        };
        let taken: Vec<usize> = added.iter().map(|h| h.start).collect();
        let mut at = entry_line(text, gap, stop, &entries, &taken);
        if at.is_none() && n == "1" {
            // the body's Part I heading over its statements (Arrow's)
            at = contents[last + 1..]
                .iter()
                .find(|h| h.item.is_none() && h.part.as_deref() == Some("I") && !h.xref)
                .map(|h| h.start);
        }
        if at.is_none() && entries.is_empty() && !ten_k {
            // its title as its entry (Arrow's MD&A)
            let title: String = title_core(&toc.title).chars().map(fold_title).collect();
            let titles: Vec<String> = if title.is_empty() {
                Vec::new()
            } else {
                vec![title]
            };
            at = entry_line(text, gap, stop, &titles, &taken);
        }
        if let Some(at) = at {
            let mut h = toc.clone();
            h.start = at;
            h.cstart = char_len(&text[..at]);
            h.part = Some("I".to_string());
            h.key = key(form, Some("I"), n);
            h.span = 0;
            added.push(h);
        }
    }
    if added.is_empty() {
        return body;
    }
    body.extend(added);
    body.sort_by_key(|h| h.start);
    body
}

/// Where the line holding byte `p` ends: its '\n', or the text's end.
fn line_end(text: &str, p: usize) -> usize {
    text[p..].find('\n').map_or(text.len(), |i| p + i)
}

/// Rule 15: (start, line) for each line that starts after `p` and before `stop`.
fn lines_after(text: &str, p: usize, stop: usize) -> impl Iterator<Item = (usize, &str)> + '_ {
    let mut q = p + 1;
    std::iter::from_fn(move || {
        if q >= stop {
            return None;
        }
        let end = line_end(text, q);
        let at = q;
        q = end + 1;
        Some((at, &text[at..end]))
    })
}

/// Rule 15: a contents heading's entries, as rule 9 cores, folded.
fn entries(text: &str, title_end: usize, stop: usize) -> Vec<String> {
    lines_after(text, title_end, stop)
        .filter(|(_, line)| !line.chars().all(|c| c.is_ascii_digit() || c == ' '))
        .map(|(_, line)| title_core(line).chars().map(fold_title).collect::<String>())
        .filter(|core| core != "page")
        .collect()
}

/// Rule 15: where the first gap line that matches an entry starts.
fn entry_line(
    text: &str,
    gap: usize,
    stop: usize,
    entries: &[String],
    taken: &[usize],
) -> Option<usize> {
    if entries.is_empty() {
        return None;
    }
    for (at, line) in lines_after(text, gap, stop) {
        if char_len(line) > 120 || taken.contains(&at) {
            continue;
        }
        let core: String = title_core(line).chars().map(fold_title).collect();
        if core.is_empty() {
            continue;
        }
        let words = core.split(is_space).filter(|w| !w.is_empty()).count();
        let prefix = format!("{core} ");
        if entries.contains(&core) || (words >= 2 && entries.iter().any(|e| e.starts_with(&prefix)))
        {
            return Some(at);
        }
    }
    None
}

/// Rules 5-7 on the body's headings (`dropped`: the character starts of the headings rule 22
/// dropped; `toc`: where rule 3's table of contents runs, rule 7; `cuts`: rule 24's headings'
/// character starts, rule 5).
fn sections(
    text: &str,
    mut body: Vec<Heading>,
    form: &str,
    dropped: &[usize],
    toc: Option<(usize, usize)>,
    cuts: &[usize],
) -> Vec<Section> {
    let total = char_len(text);
    let best = best(text, &mut body, form, dropped, cuts);
    let mut kept: Vec<&Heading> = best.values().map(|&i| &body[i]).collect();
    kept.sort_by_key(|h| h.start);
    let part_starts: Vec<(usize, usize)> = body
        .iter()
        .filter(|h| h.item.is_none())
        .map(|h| (h.start, h.cstart))
        .collect();

    let mut sections = Vec::with_capacity(kept.len());
    let mut ranges = Vec::with_capacity(kept.len()); // each section's byte range in the text
    for (i, h) in kept.iter().enumerate() {
        let mut end = kept
            .get(i + 1)
            .map_or((text.len(), total), |n| (n.start, n.cstart));
        if let Some(&p) = part_starts.iter().find(|p| h.start < p.0 && p.0 < end.0) {
            end = p;
        }
        ranges.push((h.start, end.0));
        sections.push(Section {
            key: h.key.clone(),
            part: h.part.clone(),
            item: h.item.clone().unwrap_or_default(),
            title: section_title(h, text, form),
            text: py_strip(&text[h.start..end.0]).to_string(),
            char_start: h.cstart,
            char_end: end.1,
            tables: Vec::new(),
        });
    }
    if form.starts_with("10-K") {
        // rule 7: a section that ends Item 7's text, its heading titled for its item and itself a
        // reference (under 2,000 characters) or no MD&A
        let stops: Vec<bool> = kept
            .iter()
            .zip(&sections)
            .map(|(h, s)| {
                let title = h.title.trim_start_matches(['|', '/', ' ']);
                let item = h.item.as_deref().unwrap_or("");
                let short = char_len(&s.text) < REFERENCE;
                let mdna = s.text.to_ascii_lowercase().contains(MDNA_WORDS);
                titled(title, item, TITLES_10K) && (short || !mdna)
            })
            .collect();
        if let Some(i) = sections.iter().position(|s| s.key == "7")
            && let Some(item7) = mdna_by_reference(text, &sections, i, &stops, &ranges, toc)
        {
            sections[i] = item7;
        }
    }
    if form.starts_with("20-F") {
        split_3d(text, &mut sections, &ranges, form);
    }
    sections
}

/// Rule 5: for each key the index of the body heading with the longest span (`dropped`: rule 22's
/// headings' character starts, which end an untitled heading's span; `cuts`: rule 24's, which end
/// any heading's span): `_best`.
fn best(
    text: &str,
    body: &mut [Heading],
    form: &str,
    dropped: &[usize],
    cuts: &[usize],
) -> HashMap<String, usize> {
    let total = char_len(text);
    let titles = if form.starts_with("10-Q") {
        Some(TITLES_10Q)
    } else if form.starts_with("10-K") {
        Some(TITLES_10K)
    } else {
        None
    };
    for i in 0..body.len() {
        let next = body.get(i + 1).map_or(total, |h| h.cstart);
        let h = &mut body[i];
        h.span = next - h.cstart;
        // rule 5: the first heading rule 22 dropped after h
        let first = dropped.get(dropped.partition_point(|&d| d <= h.cstart));
        if let (Some(t), Some(item), Some(&d)) = (titles, h.item.as_deref(), first)
            && d < h.cstart + h.span
            && !titled(h.title.trim_start_matches(['|', '/', ' ']), item, t)
        {
            h.span = d - h.cstart; // it ends the span of a heading not titled as its item
        }
        // rule 5: the first rule 24 heading after h
        if let Some(&c) = cuts.get(cuts.partition_point(|&x| x <= h.cstart))
            && c < h.cstart + h.span
        {
            h.span = c - h.cstart;
        }
    }
    let mut best: HashMap<String, usize> = HashMap::new();
    for (i, h) in body.iter().enumerate() {
        if h.item.is_some() {
            match best.get(&h.key) {
                Some(&j) if h.span <= body[j].span => {}
                _ => {
                    best.insert(h.key.clone(), i);
                }
            }
        }
    }
    best
}

/// Whether `t` starts with `word` (lower-case ASCII), ASCII letters compared case-insensitively.
fn starts_folded(t: &str, word: &str) -> bool {
    t.len() >= word.len() && t.as_bytes()[..word.len()].eq_ignore_ascii_case(word.as_bytes())
}

/// Rule 17: a title that is the financial statements'.
fn statements_title(title: &str) -> bool {
    let mut t = title.trim_start_matches(|c: char| !c.is_ascii_alphanumeric());
    loop {
        let Some(word) = ["consolidated ", "condensed ", "interim "]
            .into_iter()
            .find(|w| starts_folded(t, w))
        else {
            return starts_folded(t, "financial statements");
        };
        t = &t[word.len()..];
    }
}

/// Rule 17: rule 2's headings without a 10-K's Item 1 titled as the financial statements, or a
/// Part I heading right before one, at most 50 characters before it or after a Part IV heading.
fn without_statements_item_1(headings: Vec<Heading>) -> Vec<Heading> {
    let mut dropped = vec![false; headings.len()];
    let mut part_iv = false;
    for (i, h) in headings.iter().enumerate() {
        if h.item.is_none() && h.part.as_deref() == Some("IV") && !h.xref {
            part_iv = true;
        }
        if h.item.as_deref() == Some("1") && statements_title(&h.title) {
            dropped[i] = true;
            if i > 0 {
                let before = &headings[i - 1];
                if before.item.is_none()
                    && before.part.as_deref() == Some("I")
                    && (h.cstart - before.cstart <= 50 || part_iv)
                {
                    dropped[i - 1] = true;
                }
            }
        }
    }
    headings
        .into_iter()
        .zip(dropped)
        .filter_map(|(h, d)| (!d).then_some(h))
        .collect()
}

/// Rule 12a: a 20-F sub-item heading: "Item 3.D", or a lettered item number other than 4A and
/// 16A-16K ("Item 5A").
fn sub_item_20f(h: &Heading) -> bool {
    let Some(item) = h.item.as_deref() else {
        return false;
    };
    let digit = item.chars().next_back().is_some_and(is_decimal);
    h.sub || !(digit || item == "4A" || is_16_letter(item))
}

/// Items 16A-16K of a 20-F.
fn is_16_letter(item: &str) -> bool {
    match item.as_bytes() {
        [b'1', b'6', c] => (b'A'..=b'K').contains(c),
        _ => false,
    }
}

/// Rule 13: the whole text as one section keyed by the form without "/A".
fn whole(text: &str, form: &str) -> Result<Vec<Section>, Error> {
    if text.is_empty() {
        return Err(Error::NoHeadings);
    }
    let key = form.split('/').next().unwrap_or(form);
    Ok(vec![Section {
        key: key.to_string(),
        part: None,
        item: key.to_string(),
        title: format!("Form {key}"),
        text: text.to_string(),
        char_start: 0,
        char_end: char_len(text),
        tables: Vec::new(),
    }])
}

/// Rule 12b: section 3 ends at its first 3.D heading line after its first line, where "3.D"
/// starts and runs to section 3's end.
fn split_3d(text: &str, sections: &mut Vec<Section>, ranges: &[(usize, usize)], form: &str) {
    let Some(at) = sections.iter().position(|s| s.key == "3") else {
        return;
    };
    let (start, end) = ranges[at];
    let mut p = match text[start..].find('\n') {
        Some(i) => start + i + 1,
        None => end,
    };
    while p < end {
        let rest = &text[p..];
        let line = &rest[..rest.find('\n').unwrap_or(rest.len())];
        if let Some(title) = heading_3d(text, p, line, end) {
            let cp = CharIndex::new(text).at(p);
            let part = sections[at].part.clone();
            let heading = Heading {
                start: p,
                cstart: cp,
                part: part.clone(),
                item: Some("3.D".to_string()),
                title,
                inline_title: String::new(),
                key: "3.D".to_string(),
                span: 0,
                title_part: None,
                xref: false,
                sentence: false,
                title_end: p + line.len(),
                sub: false,
                cross: false,
            };
            let risk = Section {
                key: "3.D".to_string(),
                part,
                item: "3.D".to_string(),
                title: section_title(&heading, text, form),
                text: py_strip(&text[p..end]).to_string(),
                char_start: cp,
                char_end: sections[at].char_end,
                tables: Vec::new(),
            };
            sections[at].text = py_strip(&text[start..p]).to_string();
            sections[at].char_end = cp;
            sections.insert(at + 1, risk);
            return;
        }
        p += line.len() + 1;
    }
}

/// Rule 12b: the 3.D heading whose first line is `line`, at `p`: the line, or it joined with the
/// next one, two or three short lines before `end`, the last of them alone not one.
fn heading_3d(text: &str, p: usize, line: &str, end: usize) -> Option<String> {
    if is_3d_heading(line) {
        return Some(line.to_string());
    }
    if char_len(line) > JOINED_3D {
        return None;
    }
    let mut joined = line.to_string();
    let mut q = p + line.len() + 1;
    for _ in 0..3 {
        if q >= end {
            return None;
        }
        let rest = &text[q..];
        let next = &rest[..rest.find('\n').unwrap_or(rest.len())];
        if char_len(next) > JOINED_3D || q + next.len() > end {
            return None;
        }
        joined = format!("{joined} {next}");
        q += next.len() + 1;
        if is_3d_heading(&joined) {
            return (!is_3d_heading(next)).then_some(joined);
        }
    }
    None
}

/// Rule 12b: a line of a 3.D heading split over lines has at most this many characters.
const JOINED_3D: usize = 20;

/// Rule 12b's 3.D heading: "D. Risk Factors", "3.D RISK FACTORS", "Item 3.D. Risk factors" or
/// "Risk Factors" (rule 9's core, folded).
fn is_3d_heading(line: &str) -> bool {
    if char_len(line) > 120 {
        return false;
    }
    let core: String = title_core(line).chars().map(fold_title).collect();
    let Some(head) = core.strip_suffix("risk factors") else {
        return false;
    };
    if head.is_empty() {
        return true;
    }
    // 12: an en or em space too ("Item 3.D.\u{2002}Risk Factors")
    let bare = head.trim_end_matches(|c: char| {
        is_space(c) || matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}')
    });
    if bare.len() == head.len() {
        // run in only as written "DR" (12: "Item 3.DRisk Factors"), never "dRisk", "(D)RISK"
        let n = head.chars().count();
        if !line.chars().skip(n - 1).take(2).eq("DR".chars()) {
            return false;
        }
    }
    let joined: String = bare.split(is_space).collect();
    RISK_PREFIXES.contains(&joined.as_str())
}

/// Rule 12b: what may come before "risk factors", its separators and whitespace taken out.
const RISK_PREFIXES: [&str; 6] = ["d", "3d", "3.d", "item3d", "item3.d", "(d)"];

/// Rule 7 on section `i`, Item 7 (`stops`: whether each section ends Item 7's text; `ranges`:
/// each section's byte range; `toc`: from rule 3's first heading to its body's, when it found
/// contents): Item 7 as rule 7 makes it, or None when unchanged (`_mdna_by_reference`).
fn mdna_by_reference(
    text: &str,
    sections: &[Section],
    i: usize,
    stops: &[bool],
    ranges: &[(usize, usize)],
    toc: Option<(usize, usize)>,
) -> Option<Section> {
    let item7 = &sections[i];
    let mdna_words = item7.text.to_ascii_lowercase().contains(MDNA_WORDS);
    if char_len(&item7.text) >= REFERENCE || !mdna_words {
        return None;
    }
    let mut ends = Vec::new();
    let mut mdna = Vec::new();
    for start in line_starts(text) {
        let line = &text[start..];
        let line = &line[..line.find('\n').unwrap_or(line.len())];
        if MDNA_END.iter().any(|p| match_words(line, p).is_some()) {
            ends.push(start);
        }
        if match_words(line, MDNA).is_some() && char_len(line) <= 120 {
            mdna.push(start);
        }
    }
    // closing end line (or len(text)) -> MD&A lines, in first-seen order
    let mut stretches: Vec<(usize, Vec<usize>)> = Vec::new();
    for start in mdna {
        let close = ends
            .iter()
            .copied()
            .find(|&e| e > start)
            .unwrap_or(text.len());
        match stretches.iter_mut().find(|(c, _)| *c == close) {
            Some((_, lines)) => lines.push(start),
            None => stretches.push((close, vec![start])),
        }
    }
    let (close, lines) = stretches
        .into_iter()
        .max_by(|a, b| a.1.len().cmp(&b.1.len()).then(b.0.cmp(&a.0)))?;
    if lines.len() < MDNA_LINES {
        return None;
    }
    let (mut start, mut end) = (lines[0], close);
    // 12: with a line of the table of contents in the stretch, Item 7 starts at the first line
    // outside it from Item 7's start on (a line before is another item's cross-reference), from
    // its end on when stopped (its own lines are its reference; its MD&A is elsewhere); none:
    // Item 7 stays its own. At its own start while its text goes on past its end (no stop starts
    // right there: Lifetime Brands' MD&A under a cross-reference "Item 7A"), and with its own line
    // the only one, from its start to the first stop after it (AmBase's, Southern's MD&A). Under
    // 2,000 characters it is no MD&A (FedEx's financial section's contents): Item 7 stays its own
    let outside: Vec<usize> = lines
        .iter()
        .copied()
        .filter(|&p| !toc.is_some_and(|(a, b)| (a..b).contains(&p)))
        .collect();
    if outside.len() < lines.len() {
        let own = ranges[i]; // Item 7's byte range
        let next = sections.get(i + 1);
        let stopped = next.is_some_and(|n| n.char_start == item7.char_end) && stops[i + 1];
        let from = if stopped { own.1 } else { own.0 };
        let outside: Vec<usize> = outside.into_iter().filter(|&p| p >= from).collect();
        start = *outside.first()?;
        if start >= own.1 && !stopped {
            start = own.0;
        } else if outside.len() == 1 && start < own.1 {
            start = own.0;
            end = (i + 1..sections.len())
                .filter(|&j| stops[j] && sections[j].char_start >= item7.char_end)
                .map(|j| ranges[j].0)
                .fold(close, usize::min);
        }
        if char_len(py_strip(&text[start..end])) < REFERENCE {
            return None;
        }
    }
    let mut idx = CharIndex::new(text);
    let mut out = item7.clone();
    out.char_start = idx.at(start);
    out.char_end = idx.at(end);
    out.text = py_strip(&text[start..end]).to_string();
    Some(out)
}

/// Rule 7: the fewest MD&A lines of the stretch Item 7 becomes.
const MDNA_LINES: usize = 2;
/// Rule 7: an Item 7 shorter than this (in characters) is a reference (a stop's text too, 12).
const REFERENCE: usize = 2000;
/// Rule 7: what a reference to the MD&A holds (case insensitive).
const MDNA_WORDS: &str = "discussion and analysis";

/// `^management[’']s discussion and analysis\b`, IGNORECASE.
const MDNA: &str = "management's discussion and analysis";
/// `^(?:management[’']s report on internal control|report of independent registered public
/// accounting firm)\b`, IGNORECASE.
const MDNA_END: [&str; 2] = [
    "management's report on internal control",
    "report of independent registered public accounting firm",
];

/// Match `pattern` then `\b` at the start of `s`: letters ignore case, `'` is either apostrophe.
fn match_words(s: &str, pattern: &str) -> Option<usize> {
    let mut chars = s.char_indices();
    for p in pattern.chars() {
        let (_, c) = chars.next()?;
        let ok = match p {
            'a'..='z' => fold_letter(c) == Some(p),
            '\'' => c == '\'' || c == '\u{2019}',
            _ => c == p,
        };
        if !ok {
            return None;
        }
    }
    match chars.next() {
        Some((_, c)) if is_word(c) => None,
        Some((i, _)) => Some(i),
        None => Some(s.len()),
    }
}

fn line_starts(text: &str) -> impl Iterator<Item = usize> + '_ {
    std::iter::once(0).chain(text.match_indices('\n').map(|(i, _)| i + 1))
}

/// Rule 2: `_HEADING.finditer(text)`.
fn headings(text: &str) -> Vec<Heading> {
    let mut out = Vec::new();
    let mut idx = CharIndex::new(text);
    let mut resume = 0;
    for start in line_starts(text) {
        if start < resume {
            continue;
        }
        let Some(m) = match_heading(&text[start..]) else {
            continue;
        };
        let end = start + m.end;
        resume = end;
        let cstart = idx.at(start);
        let heading = match m.number {
            Number::Part(numeral) => Heading {
                start,
                cstart,
                part: Some(upper(numeral)),
                item: None,
                title: String::new(),
                inline_title: String::new(),
                key: String::new(),
                span: 0,
                title_part: None,
                xref: m.rest.starts_with(','),
                sentence: sentence(m.rest),
                title_end: 0,
                sub: false,
                cross: false,
            },
            Number::Item(item) => item_heading(text, (start, cstart, end), item, m.rest, m.sub),
        };
        out.push(heading);
    }
    out
}

/// An Item heading at byte `start` (character `cstart`) whose match ends at byte `end`: its title
/// is the rest of its line, else the next line (rule 2).
fn item_heading(
    text: &str,
    (start, cstart, end): (usize, usize, usize),
    item: &str,
    rest: &str,
    sub: bool,
) -> Heading {
    let inline = py_strip(rest).to_string();
    let mut title = inline.as_str();
    let mut title_end = end;
    if title.is_empty() && end < text.len() {
        // title on the next line, as in many tables of contents
        let next = &text[end + 1..];
        let line = next.find('\n').unwrap_or(next.len());
        title = py_strip(&next[..line]);
        title_end = end + 1 + line;
    }
    let title = match title.char_indices().nth(200) {
        Some((i, _)) => title[..i].to_string(),
        None => title.to_string(),
    };
    Heading {
        start,
        cstart,
        part: None,
        item: Some(upper(item)),
        title,
        inline_title: inline,
        key: String::new(),
        span: 0,
        title_part: None,
        xref: false,
        sentence: false,
        title_end,
        sub,
        cross: false,
    }
}

/// Rule 23: the lettered items of a 10-K and of a 10-Q (`_LETTERED_ITEMS`).
const LETTERED_10K: [&str; 8] = ["1A", "1B", "1C", "4A", "7A", "9A", "9B", "9C"];
const LETTERED_10Q: [&str; 1] = ["1A"];

/// Rule 23: "Item 1(a).", "ITEM 1 (B).", "Item 1.A." as the form's lettered item, when titled as
/// it (`_lettered` in sections.py).
fn lettered(text: &str, h: &mut Heading, form: &str) {
    if let Some(read) = lettered_item(text, h, form) {
        *h = read;
    }
}

/// Rule 23: the lettered item's heading `h` is, if any.
fn lettered_item(text: &str, h: &Heading, form: &str) -> Option<Heading> {
    let item = h.item.as_deref()?;
    if item.is_empty() || !item.chars().all(is_decimal) {
        return None;
    }
    let (letter, rest, end) = match_lettered(&text[h.start..])?;
    let item = format!("{item}{}", letter.to_ascii_uppercase());
    let (items, titles) = if form.starts_with("10-Q") {
        (LETTERED_10Q.as_slice(), TITLES_10Q)
    } else {
        (LETTERED_10K.as_slice(), TITLES_10K)
    };
    if !items.contains(&item.as_str()) {
        return None;
    }
    let read = item_heading(text, (h.start, h.cstart, h.start + end), &item, rest, h.sub);
    let title = read.title.trim_start_matches('|'); // "Item 1(a) | Risk Factors"
    let first = title_words(py_strip(title)).into_iter().next();
    let executive = matches!(first.as_deref(), Some("executive" | "information"));
    // "Item 1(b) Financial Information About Operating Segments" stays item 1
    let keep = titled(title, &item, titles) || (item == "4A" && executive);
    keep.then_some(read)
}

/// Rule 23: `item\s+\d{1,2}(?: ?\((?-i:[A-Za-z])\)|\.(?-i:[A-Za-z]))(?=[.:|\s]|\Z)[ .:\-–—]*
/// (?P<rest>.*)$`, IGNORECASE, at the start of `s`: the letter, the rest of the line and the
/// match's end.
fn match_lettered(s: &str) -> Option<(char, &str, usize)> {
    let n = word_then_spaces(s, "item")?;
    let a = Ahead::new(&s[n..]);
    let digits = (0..2).take_while(|&k| a.is(k, is_decimal)).count();
    if digits == 0 {
        return None;
    }
    let at = n + a.offset(digits);
    let ascii_letter = |t: &str| t.chars().next().filter(char::is_ascii_alphabetic);
    let (letter, end) = if let Some(r) = s[at..].strip_prefix('.') {
        (ascii_letter(r)?, at + 2) // ".A"
    } else {
        let space = usize::from(s[at..].starts_with(' '));
        let r = s[at + space..].strip_prefix('(')?;
        let letter = ascii_letter(r)?;
        if !r[1..].starts_with(')') {
            return None;
        }
        (letter, at + space + 3) // " (a)", "(a)"
    };
    let next = s[end..].chars().next();
    if next.is_some_and(|c| !matches!(c, '.' | ':' | '|') && !is_space(c)) {
        return None;
    }
    let tail = &s[end..];
    let punct = tail
        .char_indices()
        .find(|&(_, c)| !matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}'))
        .map_or(tail.len(), |(i, _)| i);
    let rest = &tail[punct..];
    let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
    Some((letter, rest, end + punct + rest.len()))
}

/// Rule 18: Item headings rule 2 doesn't read ("ITEM 8FINANCIAL STATEMENTS", "Items 1 and 2.
/// Business and Properties", "ITEM I. BUSINESS"), when titled as their item (`read`: rule 2's
/// headings hold an Item heading): `_unread_headings` in sections.py.
fn unread_headings(text: &str, form: &str, read: bool) -> Vec<Heading> {
    let titles = if form.starts_with("10-Q") {
        TITLES_10Q
    } else {
        TITLES_10K
    };
    let mut out = Vec::new();
    let mut idx = CharIndex::new(text);
    let mut resume = 0;
    for start in line_starts(text) {
        if start < resume {
            continue;
        }
        let s = &text[start..];
        let Some((num, rest, end)) = match_run_on(s) else {
            continue;
        };
        resume = start + end;
        if match_heading(s).is_some() {
            continue; // rule 2's ("Item 1A Risk Factors")
        }
        let lettered = format!("{num}{}", rest[..1].to_ascii_uppercase());
        for (item, title) in [(lettered.as_str(), &rest[1..]), (num, rest)] {
            if !titled(title, item, titles) {
                continue;
            }
            let title = py_strip(title);
            let short = match title.char_indices().nth(200) {
                Some((i, _)) => &title[..i],
                None => title,
            };
            out.push(Heading {
                start,
                cstart: idx.at(start),
                part: None,
                item: Some(item.to_string()),
                title: short.to_string(),
                inline_title: title.to_string(),
                key: String::new(),
                span: 0,
                title_part: None,
                xref: false,
                sentence: false,
                title_end: start + end,
                sub: false,
                cross: false,
            });
            break;
        }
    }
    let mut idx = CharIndex::new(text);
    let mut resume = 0;
    for start in line_starts(text) {
        if start < resume {
            continue;
        }
        let Some((item, rest, end)) = match_combined(&text[start..]) else {
            continue;
        };
        resume = start + end;
        let cstart = idx.at(start);
        let h = item_heading(text, (start, cstart, start + end), item, rest, false);
        if titled(&h.title, &upper(item), titles) {
            out.push(h);
        }
    }
    if !read && out.is_empty() {
        return out; // rule 18c only beside an Item heading: rule 9's documents keep theirs
    }
    let mut idx = CharIndex::new(text);
    let mut resume = 0;
    for start in line_starts(text) {
        if start < resume {
            continue;
        }
        let s = &text[start..];
        let Some((rest, end)) = match_item_one(s) else {
            continue;
        };
        resume = start + end;
        if match_heading(s).is_some() {
            continue; // rule 2's ("Item 1. Business")
        }
        if lists_another_item(rest) {
            continue; // a list of items ("Items 1. Legal Proceedings, 3. Defaults ...")
        }
        let cstart = idx.at(start);
        let h = item_heading(text, (start, cstart, start + end), "1", rest, false);
        if titled(&h.title, "1", titles) {
            out.push(h);
        }
    }
    out
}

/// Rule 21: "Part I. Item 1. Business" is Part I's heading and Item 1's (`_part_line_items`).
fn part_line_items(text: &str, headings: &[Heading]) -> Vec<Heading> {
    let mut out = Vec::new();
    let mut idx = CharIndex::new(text);
    for h in headings.iter().filter(|h| h.item.is_none() && !h.xref) {
        let Some(m) = match_heading(&text[h.start..]) else {
            continue;
        };
        let start = h.start + m.end - m.rest.len();
        let Some(i) = match_heading(&text[start..]) else {
            continue;
        };
        let Number::Item(item) = i.number else {
            continue;
        };
        if item.contains('.') || !i.rest.starts_with(|c: char| c.is_ascii_uppercase()) {
            continue;
        }
        let cstart = idx.at(start);
        let end = start + i.end;
        let heading = item_heading(text, (start, cstart, end), item, i.rest, false);
        out.push(heading);
    }
    out
}

/// Rule 18: whether a title's first word is the first word of a rule 9 title of the item, or
/// "reserved" when the table has the item (`_titled`).
fn titled(title: &str, item: &str, titles: &[(&str, &str, &str)]) -> bool {
    let words = title_words(py_strip(title));
    let firsts: Vec<&str> = titles
        .iter()
        .filter(|t| t.2 == item)
        .filter_map(|t| t.0.split(' ').next())
        .collect();
    let Some(first) = words.first() else {
        return false;
    };
    if firsts.is_empty() {
        return false;
    }
    let first = first.trim_end_matches(['.', ':']);
    firsts.contains(&first) || first == "reserved" || first == "[reserved]"
}

/// Rule 18a: `^item\s+(?P<num>\d{1,2})(?P<rest>(?-i:[A-Za-z]).*)$`, IGNORECASE, at the start of
/// `s`: the number, the rest of the line and the match's end.
fn match_run_on(s: &str) -> Option<(&str, &str, usize)> {
    let n = word_then_spaces(s, "item")?;
    let a = Ahead::new(&s[n..]);
    let digits = (0..2).take_while(|&k| a.is(k, is_decimal)).count();
    if digits == 0 || !a.is(digits, |c| c.is_ascii_alphabetic()) {
        return None;
    }
    let at = n + a.offset(digits);
    let rest = &s[at..];
    let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
    Some((&s[n..at], rest, at + rest.len()))
}

/// Rule 18b: `^items\s+(?P<item>\d{1,2}[a-z]?)[.:]?\s*(?:,|and|&)\s*\d{1,2}[a-z]?\b[ .:\-–—]*
/// (?P<rest>.*)$`, IGNORECASE, at the start of `s`: the first item, the rest of the line and the
/// match's end. Without its "." or ":" the joined number never follows, so skipping it is all
/// the backtracking there is.
fn match_combined(s: &str) -> Option<(&str, &str, usize)> {
    let n = word_then_spaces(s, "items")?;
    let a = Ahead::new(&s[n..]);
    let digits = (0..2).take_while(|&k| a.is(k, is_decimal)).count();
    for d in (1..=digits).rev() {
        for len in [d + 1, d] {
            if len > d && a.letter(d).is_none() {
                continue;
            }
            let at = n + a.offset(len);
            let mark = at + usize::from(s[at..].starts_with(['.', ':'])); // "Items 1. and 2."
            let Some(joined) = joined_number(&s[mark..]) else {
                continue;
            };
            let tail = &s[mark + joined..];
            let punct = tail
                .char_indices()
                .find(|&(_, c)| !matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}'))
                .map_or(tail.len(), |(i, _)| i);
            let rest = &tail[punct..];
            let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
            return Some((&s[n..at], rest, mark + joined + punct + rest.len()));
        }
    }
    None
}

/// Rule 18c: `^items?[\s.:\-–—]*(?P<item>(?-i:[1Iil]))(?!(?-i:[A-Za-z0-9]))[ .:\-–—]*`
/// `(?P<rest>.*)$`, IGNORECASE, at the start of `s`: the rest of the line and the match's end.
/// Neither "s", the separators nor the item's character can stand for another: nothing
/// backtracks.
fn match_item_one(s: &str) -> Option<(&str, usize)> {
    let t = strip_folded(s, "item")?;
    let t = t
        .strip_prefix(|c: char| fold_letter(c) == Some('s'))
        .unwrap_or(t);
    let t = t.trim_start_matches(|c: char| is_space(c) || separator(c));
    let after = t.strip_prefix(['1', 'I', 'i', 'l'])?;
    if after.starts_with(|c: char| c.is_ascii_alphanumeric()) {
        return None;
    }
    let punct = after
        .char_indices()
        .find(|&(_, c)| !separator(c))
        .map_or(after.len(), |(i, _)| i);
    let rest = &after[punct..];
    let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
    Some((rest, s.len() - after.len() + punct + rest.len()))
}

/// Rule 18c: `,\s*[0-9]{1,2}[A-Za-z]?\.` found in `rest` (`_ITEM_LISTED`): another item number
/// after a comma.
fn lists_another_item(rest: &str) -> bool {
    rest.match_indices(',').any(|(i, _)| {
        let t = rest[i + 1..].trim_start_matches(is_space);
        let after = t.trim_start_matches(|c: char| c.is_ascii_digit());
        let n = t.len() - after.len();
        let after = after
            .strip_prefix(|c: char| c.is_ascii_alphabetic())
            .unwrap_or(after);
        (1..=2).contains(&n) && after.starts_with('.')
    })
}

/// Rule 18b: `\s*(?:,|and|&)\s*\d{1,2}[a-z]?\b`, IGNORECASE, at the start of `s`: its length.
fn joined_number(s: &str) -> Option<usize> {
    let t = s.trim_start_matches(is_space);
    let t = if let Some(t) = t.strip_prefix([',', '&']) {
        t
    } else {
        strip_folded(t, "and")?
    };
    let t = t.trim_start_matches(is_space);
    Some(s.len() - t.len() + number_letter(t)?)
}

/// `word` (lower-case ASCII) at the start of `s`, its letters matched as `re.IGNORECASE` does:
/// the rest of `s`.
fn strip_folded<'a>(s: &'a str, word: &str) -> Option<&'a str> {
    let mut chars = s.chars();
    for w in word.chars() {
        if chars.next().and_then(fold_letter) != Some(w) {
            return None;
        }
    }
    Some(chars.as_str())
}

/// Rule 16: `_ITEM_8K.finditer(text)`, a bare number kept only when a separator or the line's
/// end follows it and its title starts with an ASCII letter.
fn items_8k(text: &str) -> Vec<Heading> {
    let mut out = Vec::new();
    let mut idx = CharIndex::new(text);
    let mut resume = 0;
    for start in line_starts(text) {
        if start < resume {
            continue;
        }
        let Some(m) = match_item_8k(&text[start..]) else {
            continue;
        };
        let end = start + m.end;
        resume = end;
        let h = item_heading(text, (start, idx.at(start), end), m.item, m.rest, false);
        let first = h.title.chars().next();
        let lettered = first.is_some_and(|c| c.is_ascii_alphabetic());
        if m.word || ((m.separated || m.rest.is_empty()) && lettered) {
            out.push(h);
        }
    }
    out
}

/// Rule 19: the first word of each 8-K item's title (Form 8-K): `FIRST_WORDS_8K` in sections.py.
const FIRST_WORDS_8K: [(&str, &str); 34] = [
    ("1.01", "entry"),
    ("1.02", "termination"),
    ("1.03", "bankruptcy"),
    ("1.04", "mine"),
    ("1.05", "material"),
    ("2.01", "completion"),
    ("2.02", "results"),
    ("2.03", "creation"),
    ("2.04", "triggering"),
    ("2.05", "costs"),
    ("2.06", "material"),
    ("3.01", "notice"),
    ("3.02", "unregistered"),
    ("3.03", "material"),
    ("4.01", "changes"),
    ("4.02", "non"),
    ("5.01", "changes"),
    ("5.02", "departure"),
    ("5.03", "amendments"),
    ("5.04", "temporary"),
    ("5.05", "amendments"),
    ("5.06", "change"),
    ("5.07", "submission"),
    ("5.08", "shareholder"),
    ("6.01", "abs"),
    ("6.02", "change"),
    ("6.03", "change"),
    ("6.04", "failure"),
    ("6.05", "securities"),
    ("6.06", "static"),
    ("6.10", "alternative"),
    ("7.01", "regulation"),
    ("8.01", "other"),
    ("9.01", "financial"),
];

/// Rule 19: an 8-K Item heading that is a sentence's cross-reference ("Item 7.01, including
/// Exhibit 99.1, shall not be deemed", "Item 2.05 of this Current Report").
fn xref_8k(h: &Heading) -> bool {
    let Some(item) = h.item.as_deref() else {
        return false;
    };
    let mut rest = &h.inline_title[combined_8k(&h.inline_title)..];
    if let Some(n) = label(rest) {
        rest = &rest[n..];
    }
    let rest = rest.trim_start_matches([',', ';', '(', ' ']);
    if !rest.starts_with(|c: char| c.is_ascii_lowercase()) {
        return false;
    }
    let word: String = rest
        .chars()
        .take_while(|c| c.is_ascii_alphabetic())
        .map(|c| c.to_ascii_lowercase())
        .collect();
    let word = word.strip_suffix('s').unwrap_or(&word);
    match FIRST_WORDS_8K.iter().find(|&&(i, _)| i == item) {
        Some(&(_, title)) => word != title.strip_suffix('s').unwrap_or(title),
        None => true,
    }
}

/// Rule 24: a 10-K's or 10-Q's Item heading that is a sentence wrapped onto a line starting
/// "Item" ("Item 1A of this Report.", "Item 1 “Business” in this Report."; `prev`: the heading
/// before it): `_xref_item`.
fn xref_item(text: &str, h: &Heading, form: &str, prev: Option<&Heading>) -> bool {
    let Some(item) = h.item.as_deref() else {
        return false;
    };
    let titles = if form.starts_with("10-Q") {
        TITLES_10Q
    } else {
        TITLES_10K
    };
    let rest = h.inline_title.as_str();
    let at = (h.title_end + 1).min(text.len()); // where the text after the title's line starts
    let (next, after) = if rest.is_empty() {
        (h.title.as_str(), at) // rule 2's title: the next line
    } else {
        let t = &text[at..];
        let n = t.find('\n').unwrap_or(t.len());
        (&t[..n], (at + n + 1).min(text.len())) // the next line, and the text after it
    };
    let read = &rest[xref_skip(rest)..];
    if !read.is_empty() {
        if reads_on(read, &more(text, at), titles) {
            return true; // 24-1
        }
        let core: String = title_core(read).chars().map(fold_title).collect();
        if !titles.iter().any(|&(t, _, i)| t == core && i == item) {
            return false; // a heading: 24-2 reads on only after the item's own whole title
        }
    }
    // the line before the heading's, up to the character before it
    let before = match text[..h.start].char_indices().next_back() {
        Some((end, _)) => &text[text[..end].rfind('\n').map_or(0, |i| i + 1)..end],
        None => "",
    };
    // its run of ASCII letters at the end: none upper-case, or "See" ("Table of Contents", "None")
    let word = &before[before
        .trim_end_matches(|c: char| c.is_ascii_alphabetic())
        .len()..];
    let lower =
        !word.is_empty() && (!word.contains(|c: char| c.is_ascii_uppercase()) || word == "See");
    if !(before.ends_with(',') || lower) {
        return false; // 24-2: the line before ends no sentence
    }
    // 24-2: the line before is a heading's ("part" / "I – financial information")
    if let Some(p) = prev
        && line_of(text, p) + 1 == h.start
        && !(if p.item.is_none() { p.xref } else { p.cross })
    {
        return false;
    }
    reads_on(next, &more(text, after), titles) // 24-2: the next line goes on
}

/// Where a heading's line ends (a byte offset): a Part heading's rule 2 match, an Item heading's
/// title line (rule 10's title_end): `_line_of`.
fn line_of(text: &str, h: &Heading) -> usize {
    if h.item.is_some() {
        return h.title_end;
    }
    let m = match_heading(&text[h.start..]);
    m.map_or(h.start, |m| h.start + m.end)
}

/// Rule 24: the text after a line, MORE characters from `at`, each '\n' read as ' ': `_more`.
fn more(text: &str, at: usize) -> String {
    text[at..]
        .chars()
        .take(MORE)
        .map(|c| if c == '\n' { ' ' } else { c })
        .collect()
}

/// Rule 24: the characters after a line read for a sentence going on.
const MORE: usize = 200;

/// Rule 24a-c: whether a line's text read after an Item number goes on as a sentence (`more`: the
/// text after the line, where a quotation may close and the sentence go on): `_reads_on`.
fn reads_on(read: &str, more: &str, titles: &[(&str, &str, &str)]) -> bool {
    if read.starts_with(|c: char| c.is_ascii_lowercase()) {
        if matches!(read.as_bytes().get(1), Some(b'.' | b')')) {
            return false; // a label ("a. Disclosure Controls", "a) General")
        }
        let word = letters(read);
        if word.contains(|c: char| c.is_ascii_uppercase()) {
            return false; // a name ("eBay", "theMaven"), no word of a sentence
        }
        let word = word.strip_suffix('s').unwrap_or(word);
        // 12: any item's title (a misnumbered "Item 17. form 10-k summary")
        let titled = titles.iter().any(|&(t, _, _)| {
            let first = letters(t);
            first.strip_suffix('s').unwrap_or(first) == word
        });
        return !titled && !ANSWERS.contains(&word);
    }
    let quote = match read.chars().next() {
        Some('"') => Some('"'),
        Some('\u{201c}') => Some('\u{201d}'),
        _ => None,
    };
    if let Some(quote) = quote {
        // (b) a quoted title, then the sentence goes on
        let quoted = &read[read.chars().next().map_or(0, char::len_utf8)..];
        if let Some(i) = quoted.find(quote) {
            let after = &quoted[i + quote.len_utf8()..];
            if listed(after) {
                return true; // 12: a list going on ("“Business”; (b) “Risk Factors”")
            }
            let tail = past(after);
            return goes_on(if tail.is_empty() { more } else { tail });
        }
        let close = more.find(quote).map(|i| i + quote.len_utf8());
        return close.is_some_and(|i| goes_on(&more[i..]));
    }
    // (c) it closes a quotation opened before the line (12: anywhere on it, "Item 1. Business”
    // above.")
    let Some(close) = read.find('\u{201d}') else {
        return false;
    };
    if read[..close].contains('\u{201c}') {
        return false;
    }
    let tail = &read[close + '\u{201d}'.len_utf8()..];
    if listed(tail) {
        return true;
    }
    let rest = tail.trim_start_matches([',', ';', '.', ' ']);
    goes_on(if rest.is_empty() { more } else { tail })
}

/// Rule 24: whether `s`, past any of "," and " ", starts with ";" (12: a list going on).
fn listed(s: &str) -> bool {
    s.trim_start_matches([',', ' ']).starts_with(';')
}

/// Rule 24: `s` without its leading characters of ",", ";" and " ".
fn past(s: &str) -> &str {
    s.trim_start_matches([',', ';', ' '])
}

/// Rule 24: whether `s`, past any of ",", ";" and " ", starts with an ASCII lower-case letter.
fn goes_on(s: &str) -> bool {
    past(s).starts_with(|c: char| c.is_ascii_lowercase())
}

/// The run of ASCII letters `s` starts with.
fn letters(s: &str) -> &str {
    &s[..s
        .find(|c: char| !c.is_ascii_alphabetic())
        .unwrap_or(s.len())]
}

/// Rule 24: "Item 1B. none", "Item 4 - not applicable", "Item 6. reserved" answer the item.
const ANSWERS: [&str; 3] = ["none", "not", "reserved"];

/// Rule 24: `(?:\s|[,;&.:\-–—”’]|(?:[Aa][Nn][Dd]|[Oo][Rr]|[Ii][Tt][Ee][Mm][Ss]?)(?![A-Za-z])
/// |[0-9]{1,2}[A-Za-z]?(?![A-Za-z0-9])|\([A-Za-z0-9]{1,3}\)|[A-Za-z][.)])*` at the start of `s`
/// (`_XREF_SKIP`): the byte offset after it.
fn xref_skip(s: &str) -> usize {
    let mut at = 0;
    while let Some(c) = s[at..].chars().next() {
        let t = &s[at..];
        let b = t.as_bytes();
        let punct = matches!(
            c,
            ',' | ';' | '&' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}' | '\u{201d}' | '\u{2019}'
        );
        let n = if is_space(c) || punct {
            c.len_utf8()
        } else if let Some(n) = xref_word(b) {
            n
        } else if let Some(n) = xref_number(b) {
            n
        } else if let Some(n) = label(t) {
            n
        } else if b.len() >= 2 && b[0].is_ascii_alphabetic() && matches!(b[1], b'.' | b')') {
            2
        } else {
            break;
        };
        at += n;
    }
    at
}

/// Rule 24: "and", "or", "items" or "item" (ASCII letters in any case) not followed by an ASCII
/// letter, at the start of `b`: its length.
fn xref_word(b: &[u8]) -> Option<usize> {
    let letter = |i: usize| b.get(i).is_some_and(u8::is_ascii_alphabetic);
    let word = |w: &str| b.len() >= w.len() && b[..w.len()].eq_ignore_ascii_case(w.as_bytes());
    for w in ["and", "or"] {
        if word(w) && !letter(w.len()) {
            return Some(w.len());
        }
    }
    if word("items") && !letter(5) {
        return Some(5);
    }
    (word("item") && !letter(4)).then_some(4)
}

/// Rule 24: `[0-9]{1,2}[A-Za-z]?(?![A-Za-z0-9])` at the start of `b`: its length.
fn xref_number(b: &[u8]) -> Option<usize> {
    let digits = b.iter().take(2).take_while(|c| c.is_ascii_digit()).count();
    let alnum = |i: usize| b.get(i).is_some_and(u8::is_ascii_alphanumeric);
    for d in (1..=digits).rev() {
        if b.get(d).is_some_and(u8::is_ascii_alphabetic) && !alnum(d + 1) {
            return Some(d + 1);
        }
        if !alnum(d) {
            return Some(d);
        }
    }
    None
}

/// Rule 19: `(?:(?:,|;|and|&)\s*(?:items?\s*[.:]?\s*)?\d{1,2}\.\d{2}(?!\d)[ .:\-–—]*)*`,
/// IGNORECASE, at the start of `s`: the byte offset after it (0: none).
fn combined_8k(s: &str) -> usize {
    let mut at = 0;
    while let Some(n) = combined_item(&s[at..]) {
        at += n;
    }
    at
}

/// One of rule 19's combined items at the start of `s`: the byte offset after it.
fn combined_item(s: &str) -> Option<usize> {
    let t = match s.strip_prefix([',', ';', '&']) {
        Some(t) => t,
        None => strip_folded(s, "and")?,
    };
    let t = t.trim_start_matches(is_space);
    let t = match item_word(t) {
        Some(n) if decimal_item(&t[n..]).is_some() => &t[n..],
        _ => t,
    };
    let t = &t[decimal_item(t)?..];
    let t = t.trim_start_matches(separator);
    Some(s.len() - t.len())
}

/// Rule 19: `\([A-Za-z0-9]{1,3}\)` at the start of `s`: the byte offset after it.
fn label(s: &str) -> Option<usize> {
    let inner = s.strip_prefix('(')?;
    let n = inner.bytes().take_while(u8::is_ascii_alphanumeric).count();
    ((1..=3).contains(&n) && inner[n..].starts_with(')')).then_some(n + 2)
}

/// One of " .:-–—", what rule 2 skips after a number.
fn separator(c: char) -> bool {
    matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}')
}

/// Rule 16's item numbers.
const ITEMS_8K: [&str; 37] = [
    "1.01", "1.02", "1.03", "1.04", "1.05", "2.01", "2.02", "2.03", "2.04", "2.05", "2.06", "3.01",
    "3.02", "3.03", "4.01", "4.02", "5.01", "5.02", "5.03", "5.04", "5.05", "5.06", "5.07", "5.08",
    "6.01", "6.02", "6.03", "6.04", "6.05", "6.06", "6.07", "6.08", "6.09", "6.10", "7.01", "8.01",
    "9.01",
];

struct Item8kMatch<'a> {
    item: &'a str,
    rest: &'a str,
    end: usize,
    word: bool,      // "Item" or "Items" before the number
    separated: bool, // one of " .:-–—" after the number
}

/// `^(?P<word>items?\s*[.:]?\s*)?(?P<item>...)(?!\d)[ .:\-–—]*(?P<rest>.*)$`, IGNORECASE, at the
/// start of `s` (rule 16).
fn match_item_8k(s: &str) -> Option<Item8kMatch<'_>> {
    let (word, at) = match item_word(s) {
        Some(n) if item_8k(&s[n..]) => (true, n),
        _ => (false, 0),
    };
    if !item_8k(&s[at..]) {
        return None;
    }
    let tail = &s[at + 4..];
    let punct = tail
        .char_indices()
        .find(|&(_, c)| !matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}'))
        .map_or(tail.len(), |(i, _)| i);
    let rest = &tail[punct..];
    let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
    Some(Item8kMatch {
        item: &s[at..at + 4],
        rest,
        end: at + 4 + punct + rest.len(),
        word,
        separated: punct > 0,
    })
}

/// `items?\s*[.:]?\s*`, IGNORECASE: the byte offset after it.
fn item_word(s: &str) -> Option<usize> {
    let mut chars = s.char_indices().peekable();
    for w in "item".chars() {
        let (_, c) = chars.next()?;
        if fold_letter(c) != Some(w) {
            return None;
        }
    }
    let _ = chars.next_if(|&(_, c)| fold_letter(c) == Some('s'));
    while chars.next_if(|&(_, c)| is_space(c)).is_some() {}
    let _ = chars.next_if(|&(_, c)| matches!(c, '.' | ':'));
    while chars.next_if(|&(_, c)| is_space(c)).is_some() {}
    Some(chars.peek().map_or(s.len(), |&(i, _)| i))
}

/// An 8-K item number at the start of `s` not followed by a digit.
fn item_8k(s: &str) -> bool {
    s.get(..4).is_some_and(|item| ITEMS_8K.contains(&item))
        && !s[4..].chars().next().is_some_and(is_decimal)
}

enum Number<'a> {
    Part(&'a str),
    Item(&'a str),
}

struct HeadingMatch<'a> {
    number: Number<'a>,
    rest: &'a str,
    end: usize,
    sub: bool, // rule 12a
}

/// `^(?:part\s+(?P<part>iv|i{1,3})\b|item\s+(?P<item>\d{1,2}\.\d{2}(?!\d)|\d{1,2}[a-z]?\b))
/// [ .:\-–—]*(?P<rest>.*)$`, IGNORECASE, at the start of `s`.
fn match_heading(s: &str) -> Option<HeadingMatch<'_>> {
    let (number, after) = if let Some(n) = word_then_spaces(s, "part") {
        let len = roman(&s[n..])?;
        (Number::Part(&s[n..n + len]), n + len)
    } else {
        let n = word_then_spaces(s, "item")?;
        let len = item_number(&s[n..])?;
        (Number::Item(&s[n..n + len]), n + len)
    };
    let tail = &s[after..];
    let sub = matches!(number, Number::Item(item) if !item.contains('.')) && sub_item(tail);
    let punct = tail
        .char_indices()
        .find(|&(_, c)| !matches!(c, ' ' | '.' | ':' | '-' | '\u{2013}' | '\u{2014}'))
        .map_or(tail.len(), |(i, _)| i);
    let rest = &tail[punct..];
    let rest = &rest[..rest.find('\n').unwrap_or(rest.len())];
    Some(HeadingMatch {
        number,
        end: after + punct + rest.len(),
        rest,
        sub,
    })
}

/// Rule 20: a Part line's text after its numeral reads as a sentence: it starts with the word
/// "of", or holds "this" or "our" (any case) or a double quotation mark.
fn sentence(rest: &str) -> bool {
    let word_end = |r: &str| !r.starts_with(|c: char| c.is_ascii_alphanumeric());
    let of = rest.strip_prefix("of").is_some_and(word_end);
    let quoted = rest.contains(['\u{201c}', '\u{201d}', '"']);
    of || quoted || has_word(rest, "this") || has_word(rest, "our")
}

/// Rule 20: `word` (ASCII letters, any case) not between ASCII letters or digits.
fn has_word(s: &str, word: &str) -> bool {
    let bytes = s.as_bytes();
    bytes.windows(word.len()).enumerate().any(|(i, w)| {
        w.eq_ignore_ascii_case(word.as_bytes())
            && (i == 0 || !bytes[i - 1].is_ascii_alphanumeric())
            && bytes
                .get(i + word.len())
                .is_none_or(|b| !b.is_ascii_alphanumeric())
    })
}

/// Rule 12a: `\.(?:[A-Za-z](?!\w)|[A-Z](?=[A-Z][a-z]))` at the start of `s`: a sub-item letter,
/// or one run into its title ("Item 3.DRisk Factors").
fn sub_item(s: &str) -> bool {
    let mut chars = s.chars();
    if chars.next() != Some('.') {
        return false;
    }
    let Some(letter) = chars.next().filter(char::is_ascii_alphabetic) else {
        return false;
    };
    let next = chars.next();
    !next.is_some_and(is_word)
        || (letter.is_ascii_uppercase()
            && next.is_some_and(|c| c.is_ascii_uppercase())
            && chars.next().is_some_and(|c| c.is_ascii_lowercase()))
}

/// `word\s+`: the byte offset after the spaces.
fn word_then_spaces(s: &str, word: &str) -> Option<usize> {
    let mut chars = s.char_indices().peekable();
    for w in word.chars() {
        let (_, c) = chars.next()?;
        if fold_letter(c) != Some(w) {
            return None;
        }
    }
    let mut spaces = 0;
    while let Some(&(_, c)) = chars.peek() {
        if !is_space(c) {
            break;
        }
        spaces += 1;
        chars.next();
    }
    if spaces == 0 {
        return None;
    }
    Some(chars.peek().map_or(s.len(), |&(i, _)| i))
}

/// The first 6 characters of a string: enough for any item number and the `\b` after it.
struct Ahead<'a> {
    s: &'a str,
    cs: Vec<(usize, char)>,
}

impl<'a> Ahead<'a> {
    fn new(s: &'a str) -> Self {
        Ahead {
            s,
            cs: s.char_indices().take(6).collect(),
        }
    }

    fn is(&self, n: usize, f: impl Fn(char) -> bool) -> bool {
        self.cs.get(n).is_some_and(|&(_, c)| f(c))
    }

    fn letter(&self, n: usize) -> Option<char> {
        self.cs.get(n).and_then(|&(_, c)| fold_letter(c))
    }

    /// `\b` after `n` word characters.
    fn boundary(&self, n: usize) -> bool {
        !self.is(n, is_word)
    }

    /// Byte offset of character `n`.
    fn offset(&self, n: usize) -> usize {
        self.cs.get(n).map_or(self.s.len(), |&(i, _)| i)
    }
}

/// `(?:iv|i{1,3})\b`: the numeral's length in bytes.
fn roman(s: &str) -> Option<usize> {
    let a = Ahead::new(s);
    if a.letter(0) == Some('i') && a.letter(1) == Some('v') && a.boundary(2) {
        return Some(a.offset(2));
    }
    let run = (0..3).take_while(|&n| a.letter(n) == Some('i')).count();
    (1..=run)
        .rev()
        .find(|&n| a.boundary(n))
        .map(|n| a.offset(n))
}

/// `\d{1,2}\.\d{2}(?!\d)|\d{1,2}[a-z]?\b`: the item number's length in bytes. A decimal item ends
/// before anything but a digit, so "7.01Regulation" is 7.01 (rule 2).
fn item_number(s: &str) -> Option<usize> {
    decimal_item(s).or_else(|| number_letter(s))
}

/// `\d{1,2}\.\d{2}(?!\d)`: the item number's length in bytes.
fn decimal_item(s: &str) -> Option<usize> {
    let a = Ahead::new(s);
    let digits = (0..2).take_while(|&n| a.is(n, is_decimal)).count();
    for d in (1..=digits).rev() {
        if a.is(d, |c| c == '.')
            && a.is(d + 1, is_decimal)
            && a.is(d + 2, is_decimal)
            && !a.is(d + 3, is_decimal)
        {
            return Some(a.offset(d + 3));
        }
    }
    None
}

/// `\d{1,2}[a-z]?\b`, IGNORECASE: the number's length in bytes.
fn number_letter(s: &str) -> Option<usize> {
    let a = Ahead::new(s);
    let digits = (0..2).take_while(|&n| a.is(n, is_decimal)).count();
    for d in (1..=digits).rev() {
        if a.letter(d).is_some() && a.boundary(d + 1) {
            return Some(a.offset(d + 1));
        }
        if a.boundary(d) {
            return Some(a.offset(d));
        }
    }
    None
}

/// Headings after the table of contents (rule 3), with page headers dropped and keys assigned
/// (rule 4).
fn body(headings: Vec<Heading>, form: &str, text: &str) -> Vec<Heading> {
    let start = contents_end(&headings, form);
    body_from(&headings, form, start, text, &[], &[])
}

/// Rule 3: the index of the heading the body starts at (0: no table of contents).
fn contents_end(headings: &[Heading], form: &str) -> usize {
    if form.starts_with("8-K") {
        return 0; // an 8-K has none
    }
    if headings.iter().any(|h| h.cross) && repeat(headings, form, false) == 0 {
        return 0; // rule 24: only a sentence on an Item line repeats a key (InnSuites)
    }
    repeat(headings, form, true)
}

/// Rule 3, 12: with no table of contents only because rule 24's headings alone repeat a key
/// (`repeat`: the character start of the first of them, version 11's body), an Item heading
/// before it not titled for its key (rule 18's test, a 10-Q's by its Part) leaves the body when
/// one after it is (InnSuites' "Item 7A" / "GENERAL" over its MD&A): `_titled_body`.
fn titled_body(body: Vec<Heading>, form: &str, repeat: usize) -> Vec<Heading> {
    let keys: HashSet<String> = body
        .iter()
        .filter(|h| h.item.is_some() && !h.cross && h.cstart >= repeat && key_titled(h, form))
        .map(|h| h.key.clone())
        .collect();
    let stays = |h: &Heading| {
        h.item.is_none()
            || h.cross
            || h.cstart >= repeat
            || !keys.contains(&h.key)
            || key_titled(h, form)
    };
    body.into_iter().filter(stays).collect()
}

/// Rule 18's test of a heading's title for its key, a 10-Q's item of its Part (12: rules 3 and
/// 24; First BanCorp's Part I "ITEM 2. MANAGEMENT'S" read as II-2 is not): `_key_titled`.
fn key_titled(h: &Heading, form: &str) -> bool {
    if form.starts_with("10-Q") {
        let (part, item) = h.key.split_once('-').unwrap_or((h.key.as_str(), ""));
        let titles: Vec<(&str, &str, &str)> =
            TITLES_10Q.iter().copied().filter(|t| t.1 == part).collect();
        return titled(&h.title, item, &titles);
    }
    titled(&h.title, h.item.as_deref().unwrap_or(""), TITLES_10K)
}

/// Rule 3's first repeat (`cross`: rule 24's headings count, as any other): `_repeat`.
fn repeat(headings: &[Heading], form: &str, cross: bool) -> usize {
    let ten_q = form.starts_with("10-Q");
    let ten_k = form.starts_with("10-K");
    let mut seen = std::collections::HashSet::new();
    let mut part: Option<String> = None;
    let mut last: Option<String> = None; // a 10-K's previous Item heading's key: no repeat
    // a Part heading of another Part than the last Item heading's since it
    let mut crossed = false;
    // the first two Item headings' index and key, when they share it (a 10-K's)
    let mut first: Option<(usize, String)> = None;
    // each heading's key as read here (None: a Part heading or one skipped)
    let mut keys: Vec<Option<String>> = Vec::with_capacity(headings.len());
    let mut start = 0;
    for i in 0..headings.len() {
        let h = &headings[i];
        let Some(item) = &h.item else {
            if let Some(last) = &last
                && !h.xref
                && h.part != part_of_10k_item(form, last)
            {
                crossed = true;
            }
            part = h.part.clone();
            keys.push(None);
            continue;
        };
        if let (Some(tp), Some(p)) = (h.title_part, &part)
            && tp != p
        {
            keys.push(None);
            continue;
        }
        // a 10-Q's items before any Part heading are Part I, as in rule 4
        let in_part = h.title_part.or(part.as_deref()).or(ten_q.then_some("I"));
        let key = key(form, in_part, item);
        if h.cross && !cross && seen.contains(&key) {
            keys.push(None);
            continue; // rule 24: a sentence wrapped onto an Item line repeats no key
        }
        keys.push(Some(key.clone()));
        if seen.contains(&key) && ten_k && last.as_ref() == Some(&key) && !crossed {
            if seen.len() == 1 && first.is_none() {
                first = Some((i, key.clone()));
            }
        } else if seen.contains(&key) {
            start = match &first {
                Some((at, k)) if *k == key => *at,
                _ => i,
            };
            if (ten_k || ten_q) && first_item_before(&keys, start) {
                start -= 1; // the form's first item, unlisted in the contents
            }
            if start > 0
                && headings[start - 1].item.is_none()
                && headings[start].cstart - headings[start - 1].cstart <= 50
            {
                start -= 1;
            }
            break;
        }
        seen.insert(key.clone());
        last = Some(key);
        crossed = false;
    }
    start
}

/// Rule 3: whether heading `start - 1` is the form's first item (key "1", a 10-Q's "I-1"), of
/// another key than heading `start`'s, and the only heading before `start` with its key (`keys`:
/// each heading's, as rule 3 reads it).
fn first_item_before(keys: &[Option<String>], start: usize) -> bool {
    let Some(Some(before)) = start.checked_sub(1).map(|b| &keys[b]) else {
        return false;
    };
    let n = keys[..start]
        .iter()
        .filter(|&k| k.as_ref() == Some(before))
        .count();
    matches!(before.as_str(), "1" | "I-1") && keys[start].as_ref() != Some(before) && n == 1
}

/// Rule 4 from heading `start`, rule 24's headings left out where its rule says (`text`,
/// `dropped`, `cuts`: rule 5's spans): `_body`.
fn body_from(
    headings: &[Heading],
    form: &str,
    start: usize,
    text: &str,
    dropped: &[usize],
    cuts: &[usize],
) -> Vec<Heading> {
    if !headings[start..].iter().any(|h| h.cross) {
        return body_keys(headings, form, start, None, None, None, None);
    }
    // rule 24: a sentence on an Item line leaves the body when a heading of the body titled for
    // its item has its key, or its key is none of the form's; and stays while rule 5 would then
    // keep for its key a heading not titled for it, or one of rule 24's
    let titles = if form.starts_with("10-Q") {
        TITLES_10Q
    } else {
        TITLES_10K
    };
    let form_key = |k: &str| titles.iter().any(|&(_, p, i)| key(form, Some(p), i) == k);
    let mut keys: HashSet<String> = HashSet::new();
    for h in body_keys(headings, form, start, None, None, None, None) {
        if let Some(item) = &h.item
            && titled(&h.title, item, titles)
        {
            keys.insert(h.key);
        }
    }
    let mut asked = Vec::new();
    body_keys(
        headings,
        form,
        start,
        Some(&HashSet::new()),
        Some(&mut asked),
        None,
        None,
    );
    keys.extend(asked.into_iter().filter(|k| !form_key(k.as_str())));
    let mut stay: HashSet<usize> = HashSet::new(); // rule 24's kept as their text would be in none
    loop {
        let mut crosses = Vec::new();
        let mut body = body_keys(
            headings,
            form,
            start,
            Some(&keys),
            None,
            Some(&stay),
            Some(&mut crosses),
        );
        if body.iter().all(|h| h.item.is_none()) {
            // none left: rule 24's all stay
            return body_keys(
                headings,
                form,
                start,
                Some(&HashSet::new()),
                None,
                None,
                None,
            );
        }
        let best = best(text, &mut body, form, dropped, cuts);
        let more: Vec<usize> = orphans(&body, &best, &crosses)
            .into_iter()
            .filter(|c| !stay.contains(c))
            .collect();
        if !more.is_empty() {
            stay.extend(more);
            continue;
        }
        let mut bad: Vec<String> = Vec::new();
        for k in &keys {
            if let Some(&j) = best.get(k.as_str()) {
                let h = &body[j];
                let item = h.item.as_deref().unwrap_or("");
                // 12: a 10-Q's item of another Part (its title not its key's Part's) while a
                // heading of the key, not one of rule 24's, is titled for it
                let titled_here = body
                    .iter()
                    .any(|b| b.key == *k && !b.cross && key_titled(b, form));
                let other_part = !key_titled(h, form) && titled_here;
                let untitled = !titled(&h.title, item, titles) || other_part;
                if h.cross || form_key(k.as_str()) && untitled {
                    bad.push(k.clone());
                }
            }
        }
        if bad.is_empty() {
            return body;
        }
        for k in &bad {
            keys.remove(k);
        }
    }
}

/// Rule 24: the character starts of rule 24's headings left out of `body` whose text would be in
/// no section (rule 6: after a Part heading or none, the Item headings between not kept by rule
/// 5) and whose key rule 5 keeps no heading for (`crosses`: each of rule 24's Item headings, its
/// character start and key, in text order): `_orphans`.
fn orphans(
    body: &[Heading],
    best: &HashMap<String, usize>,
    crosses: &[(usize, String)],
) -> HashSet<usize> {
    let sections: HashSet<usize> = best.values().map(|&j| body[j].cstart).collect();
    let inside: HashSet<usize> = body.iter().map(|h| h.cstart).collect();
    let mut out = HashSet::new();
    let mut open = false;
    let mut b = 0;
    for (c, k) in crosses {
        while b < body.len() && body[b].cstart < *c {
            if body[b].item.is_none() {
                open = false;
            } else if sections.contains(&body[b].cstart) {
                open = true;
            }
            b += 1;
        }
        if !inside.contains(c) && !open && !best.contains_key(k.as_str()) {
            out.insert(*c);
        }
    }
    out
}

/// Rule 4 from heading `start` on. Rule 24's headings: all left out (`keys` None), else those
/// whose key is in `keys` (a Part line with its Item heading, by the key that heading has with
/// the line read as no Part) and whose character start is not in `stay`; `asked` collects the
/// keys asked, `crosses` each of rule 24's Item headings' character start and key: `_body_keys`.
fn body_keys(
    headings: &[Heading],
    form: &str,
    start: usize,
    keys: Option<&HashSet<String>>,
    mut asked: Option<&mut Vec<String>>,
    stay: Option<&HashSet<usize>>,
    mut crosses: Option<&mut Vec<(usize, String)>>,
) -> Vec<Heading> {
    let ten_q = form.starts_with("10-Q");
    let mut body: Vec<Heading> = Vec::new();
    let mut part: Option<String> = None;
    // key, inline title and whether its title is titled (rule 18's test) for its item
    let mut current: Option<(String, String, bool)> = None;
    let mut implied: Option<String> = None; // the Part the items before any Part heading imply
    let titles = if ten_q {
        Some(TITLES_10Q)
    } else if form.starts_with("10-K") {
        Some(TITLES_10K)
    } else {
        None // rule 4's running page headers: 10-Ks and 10-Qs only
    };
    let mut kept: Vec<String> = Vec::new(); // the folded same-line titles kept with current's key
    let mut part_since = false; // a Part heading kept since the current heading: no header tests
    let mut keep = false; // rule 24: a Part line was kept, so is its Item heading
    for i in start..headings.len() {
        let mut h = headings[i].clone();
        // rule 24: a heading left out gives its text to the Item heading before, never to one of
        // rule 24's, a Part heading or none (it would be in no section)
        let joins = body.last().is_some_and(|b| b.item.is_some() && !b.cross);
        let stays = |c: usize| stay.is_some_and(|s| s.contains(&c));
        if h.cross && keys.is_none() {
            if h.item.is_some() {
                current = None; // rule 24: it still ends the item before for running headers
            }
            continue; // rule 24
        }
        if h.cross
            && h.item.is_none()
            && let Some(nxt) = headings.get(i + 1)
        {
            let in_part = nxt.title_part.or(part.as_deref()).or(ten_q.then_some("I"));
            let k = key(form, in_part, nxt.item.as_deref().unwrap_or(""));
            let left_out = keys.is_some_and(|ks| ks.contains(&k)) && joins && !stays(nxt.cstart);
            if let Some(a) = asked.as_deref_mut() {
                a.push(k);
            }
            if left_out {
                continue; // rule 24, with its Item heading
            }
            keep = true;
        }
        let Some(item) = h.item.clone() else {
            if part.is_none() && h.part.is_some() && h.part == implied {
                part = h.part.clone(); // a page header naming the items' Part
                continue;
            }
            if h.part == part || (h.xref && earlier(h.part.as_deref(), part.as_deref())) {
                continue;
            }
            part = h.part.clone();
            body.push(h);
            part_since = true;
            continue;
        };
        if let Some(tp) = h.title_part {
            if part.as_deref().is_some_and(|p| p != tp) {
                continue;
            }
            h.part = Some(tp.to_string());
        } else {
            h.part = part.clone().or_else(|| ten_q.then(|| "I".to_string()));
        }
        h.key = key(form, h.part.as_deref(), &item);
        if let Some(c) = crosses.as_deref_mut().filter(|_| h.cross) {
            c.push((h.cstart, h.key.clone())); // rule 24's, for orphans()
        }
        if h.cross
            && !keep
            && let Some(ks) = keys
        {
            if let Some(a) = asked.as_deref_mut() {
                a.push(h.key.clone());
            }
            if ks.contains(&h.key) && joins && !stays(h.cstart) {
                current = None; // it still ends the item before for running headers
                continue; // rule 24 (its text joins the Item heading's before)
            }
        }
        keep = false;
        let same = current.as_ref().is_some_and(|(key, _, _)| h.key == *key);
        if let Some((_, inline, is_titled)) = current.as_ref().filter(|_| same) {
            let header = |t| running_header(&h, &item, (inline.as_str(), *is_titled), &kept, t);
            let repeat = h.inline_title.is_empty() || h.inline_title == *inline;
            if repeat || (!part_since && titles.is_some_and(header)) {
                continue;
            }
        }
        if h.cross {
            body.push(h); // rule 24, kept: it opens no item, so no later heading repeats it
            continue;
        }
        if !same {
            kept.clear();
        }
        kept.push(h.inline_title.chars().map(fold_title).collect());
        let is_titled = titles.is_some_and(|t| titled(&h.title, &item, t));
        current = Some((h.key.clone(), h.inline_title.clone(), is_titled));
        part_since = false;
        if part.is_none() {
            implied = h.part.clone().or_else(|| part_of_10k_item(form, &item));
        }
        body.push(h);
    }
    body
}

/// Rule 4: what follows a kept heading's folded same-line title in a running page header's
/// ("... (Continued)", "MD&A - Results of Operations").
const CONTINUED: [&str; 4] = [" (", " - ", " \u{2013} ", " \u{2014} "];

/// Rule 4: an Item heading `h` (item `item`) with the current key is a running page header of
/// the current item (`current`: its same-line title and whether its title is titled; `kept`: the
/// folded same-line titles kept with the key): `_running_header` in sections.py.
fn running_header(
    h: &Heading,
    item: &str,
    (inline, current_titled): (&str, bool),
    kept: &[String],
    titles: &[(&str, &str, &str)],
) -> bool {
    let bar = |s: &str| s.starts_with(['|', '/']);
    if bar(inline) {
        return !titled(&h.title, item, titles); // "ITEM 7 | Executive Summary"
    }
    if bar(&h.inline_title) {
        return current_titled; // "Item 1 | Business" under "Item 1. Business."
    }
    let folded: String = h.inline_title.chars().map(fold_title).collect();
    for base in kept.iter().filter(|b| !b.is_empty()) {
        let Some(rest) = folded.strip_prefix(base.as_str()) else {
            continue;
        };
        let continued = CONTINUED
            .iter()
            .any(|c| rest.strip_prefix(*c).is_some_and(|r| !r.is_empty()));
        let page = rest
            .strip_prefix(' ')
            .is_some_and(|r| !r.is_empty() && r.bytes().all(|b| b.is_ascii_digit()));
        if continued || page {
            return true; // "... (Continued)", "Risk Factors 12"
        }
    }
    false
}

/// Rule 4: the Part a 10-K's item number belongs to (1-4 I, 5-9 II, 10-14 III, 15-16 IV).
fn part_of_10k_item(form: &str, item: &str) -> Option<String> {
    let digits: String = item.chars().take_while(|c| c.is_ascii_digit()).collect();
    if !form.starts_with("10-K") || digits.is_empty() {
        return None;
    }
    let n: u64 = digits.parse().ok()?;
    let part = match n {
        1..=4 => "I",
        5..=9 => "II",
        10..=14 => "III",
        15..=16 => "IV",
        _ => return None,
    };
    Some(part.to_string())
}

/// Rule 4: whether Part `a` comes before Part `b` (Parts run I, II, III, IV).
fn earlier(a: Option<&str>, b: Option<&str>) -> bool {
    let rank = |p: Option<&str>| ["I", "II", "III", "IV"].iter().position(|r| Some(*r) == p);
    matches!((rank(a), rank(b)), (Some(a), Some(b)) if a < b)
}

/// Rule 9: lines that are a standard item title.
fn title_headings(text: &str, form: &str) -> Vec<Heading> {
    let titles = if form.starts_with("10-Q") {
        TITLES_10Q
    } else {
        TITLES_10K
    };
    let mut out = Vec::new();
    let mut idx = CharIndex::new(text);
    for start in line_starts(text) {
        let line = &text[start..];
        let line = &line[..line.find('\n').unwrap_or(line.len())];
        if char_len(line) > 120 {
            continue;
        }
        let folded: String = title_core(line).chars().map(fold_title).collect();
        let Some(&(_, part, item)) = titles.iter().find(|(t, _, _)| *t == folded) else {
            continue;
        };
        out.push(Heading {
            start,
            cstart: idx.at(start),
            part: None,
            item: Some(item.to_string()),
            title: line.to_string(),
            inline_title: String::new(),
            key: String::new(),
            span: 0,
            title_part: Some(part),
            xref: false,
            sentence: false,
            title_end: start + line.len(),
            sub: false,
            cross: false,
        });
    }
    out
}

/// Rule 9's core of a line: without one trailing "." or ":", then without a final
/// parenthetical of 1-20 characters and one space before it.
fn title_core(line: &str) -> &str {
    let line = line
        .strip_suffix('.')
        .or_else(|| line.strip_suffix(':'))
        .unwrap_or(line);
    if let Some(inner) = line.strip_suffix(')')
        && let Some(i) = inner.rfind('(')
    {
        let between = &inner[i + 1..];
        if (1..=20).contains(&char_len(between)) && !between.contains(')') {
            let head = &line[..i];
            return head.strip_suffix(' ').unwrap_or(head);
        }
    }
    line
}

/// Rule 9's fold: `_FOLD` in sections.py.
fn fold_title(c: char) -> char {
    if c == '\u{2019}' {
        return '\'';
    }
    fold_letter(c).unwrap_or(c)
}

/// Rule 10a: `_TITLE_LEAD` in sections.py, what a title may not start with besides whitespace:
/// these, U+2010-U+2015 (hyphens and dashes) and U+200B-U+200F, U+FEFF (invisible).
const TITLE_LEAD: &str = ".,:;|-*)\\\u{b7}\u{201d}\u{2019}\u{2018}\u{2026}";

fn title_lead(c: char) -> bool {
    let dash = ('\u{2010}'..='\u{2015}').contains(&c);
    let invisible = ('\u{200b}'..='\u{200f}').contains(&c) || c == '\u{feff}';
    is_space(c) || dash || invisible || TITLE_LEAD.contains(c)
}

/// Rule 10: the section's title from its heading's.
fn section_title(h: &Heading, text: &str, form: &str) -> String {
    let mut t = h.title.trim_start_matches(title_lead).to_string();
    let quotes = [('"', '"'), ('\u{201c}', '\u{201d}')];
    if let Some(&(open, close)) = quotes.iter().find(|q| t.starts_with(q.0)) {
        let rest = &t[open.len_utf8()..];
        t = match rest.find(close) {
            Some(i) => rest[..i].trim_end_matches([',', ' ']).to_string(),
            None => rest.to_string(),
        };
    }
    if t.ends_with('\u{2026}') || t.ends_with("..") {
        t = t
            .trim_end_matches(['.', '\u{2026}'])
            .trim_end_matches(' ')
            .to_string();
    }
    let wanted = wanted_titles(h, form);
    let mut words = title_words(&t);
    let mut end = h.title_end;
    for _ in 0..3 {
        let shorter = |w: &Vec<&str>| w.len() > words.len() && starts(w, &words);
        if words.is_empty() || end >= text.len() || !wanted.iter().any(shorter) {
            break;
        }
        let rest = &text[end + 1..];
        let line = &rest[..rest.find('\n').unwrap_or(rest.len())];
        let joined = format!("{t} {line}");
        let more = title_words(&joined);
        if line.is_empty()
            || char_len(line) > 120
            || more.len() <= words.len()
            || !wanted.iter().any(|w| starts(w, &more))
        {
            break;
        }
        t = joined;
        words = more;
        end += 1 + line.len();
    }
    match t.char_indices().nth(200) {
        Some((i, _)) => t[..i].to_string(),
        None => t,
    }
}

/// Rule 10d: the words of the titles a wrapped title may be the start of: TITLES_10K with its
/// item, TITLES_10Q with its Part and item, TITLES_20F with its item; none for other forms.
fn wanted_titles(h: &Heading, form: &str) -> Vec<Vec<&'static str>> {
    let Some(item) = h.item.as_deref() else {
        return Vec::new();
    };
    if form.starts_with("20-F") {
        let titles = TITLES_20F.iter().filter(|t| t.0 == item);
        return titles.map(|t| t.1.split(' ').collect()).collect();
    }
    let q = form.starts_with("10-Q");
    if !q && !form.starts_with("10-K") {
        return Vec::new();
    }
    let part = h.part.as_deref();
    let titles = if q { TITLES_10Q } else { TITLES_10K };
    titles
        .iter()
        .filter(|t| t.2 == item && (!q || Some(t.1) == part))
        .map(|t| t.0.split(' ').collect())
        .collect()
}

/// Rule 10d: rule 9's core of a title, folded, split on whitespace (`_title_words`).
fn title_words(title: &str) -> Vec<String> {
    let folded: String = title_core(title).chars().map(fold_title).collect();
    folded
        .split(is_space)
        .filter(|w| !w.is_empty())
        .map(str::to_string)
        .collect()
}

/// Whether `words` are the start of (or all of) a title's words.
fn starts(title: &[&str], words: &[String]) -> bool {
    title.len() >= words.len() && title[..words.len()] == *words
}

const MDNA_1: &str =
    "management's discussion and analysis of financial condition and results of operations";
const MDNA_2: &str =
    "management's discussion and analysis of results of operations and financial condition";
const MARKET_RISK_1: &str = "quantitative and qualitative disclosures about market risk";
const MARKET_RISK_2: &str = "quantitative and qualitative disclosure about market risk";

/// Rule 9: `TITLES_10K` in sections.py, folded title -> (Part, item).
const TITLES_10K: &[(&str, &str, &str)] = &[
    ("business", "I", "1"),
    ("risk factors", "I", "1A"),
    ("unresolved staff comments", "I", "1B"),
    ("cybersecurity", "I", "1C"),
    ("properties", "I", "2"),
    ("legal proceedings", "I", "3"),
    ("mine safety disclosures", "I", "4"),
    (
        "market for registrant's common equity, related stockholder matters and issuer \
         purchases of equity securities",
        "II",
        "5",
    ),
    ("selected financial data", "II", "6"),
    (MDNA_1, "II", "7"),
    (MDNA_2, "II", "7"),
    (MARKET_RISK_1, "II", "7A"),
    (MARKET_RISK_2, "II", "7A"),
    ("financial statements and supplementary data", "II", "8"),
    (
        "changes in and disagreements with accountants on accounting and financial disclosure",
        "II",
        "9",
    ),
    ("controls and procedures", "II", "9A"),
    ("other information", "II", "9B"),
    (
        "disclosure regarding foreign jurisdictions that prevent inspections",
        "II",
        "9C",
    ),
    (
        "directors, executive officers and corporate governance",
        "III",
        "10",
    ),
    ("executive compensation", "III", "11"),
    (
        "security ownership of certain beneficial owners and management and related \
         stockholder matters",
        "III",
        "12",
    ),
    (
        "certain relationships and related transactions, and director independence",
        "III",
        "13",
    ),
    ("principal accountant fees and services", "III", "14"),
    ("exhibits and financial statement schedules", "IV", "15"),
    ("exhibit and financial statement schedules", "IV", "15"),
    ("exhibits, financial statement schedules", "IV", "15"),
    ("form 10-k summary", "IV", "16"),
];

/// Rule 10d: `TITLES_20F` in sections.py, (item, a wording of the Form 20-F's title, folded).
const TITLES_20F: &[(&str, &str)] = &[
    ("1", "identity of directors, senior management and advisers"),
    ("1", "identity of directors, senior management and advisors"),
    ("2", "offer statistics and expected timetable"),
    ("3", "key information"),
    ("4", "information on the company"),
    ("4A", "unresolved staff comments"),
    ("5", "operating and financial review and prospects"),
    ("6", "directors, senior management and employees"),
    ("7", "major shareholders and related party transactions"),
    ("8", "financial information"),
    ("9", "the offer and listing"),
    ("10", "additional information"),
    (
        "11",
        "quantitative and qualitative disclosures about market risk",
    ),
    (
        "11",
        "quantitative and qualitative disclosure about market risk",
    ),
    (
        "11",
        "quantitative and qualitative disclosures about market risks",
    ),
    (
        "12",
        "description of securities other than equity securities",
    ),
    ("13", "defaults, dividend arrearages and delinquencies"),
    ("13", "defaults, dividends arrearages and delinquencies"),
    (
        "14",
        "material modifications to the rights of security holders and use of proceeds",
    ),
    (
        "14",
        "material modifications to the rights of securities holders and use of proceeds",
    ),
    ("15", "controls and procedures"),
    ("16A", "audit committee financial expert"),
    ("16B", "code of ethics"),
    ("16C", "principal accountant fees and services"),
    ("16C", "principal accounting fees and services"),
    (
        "16D",
        "exemptions from the listing standards for audit committees",
    ),
    (
        "16E",
        "purchases of equity securities by the issuer and affiliated purchasers",
    ),
    (
        "16E",
        "purchase of equity securities by the issuer and affiliated purchasers",
    ),
    ("16F", "change in registrant's certifying accountant"),
    ("16F", "changes in registrant's certifying accountant"),
    ("16G", "corporate governance"),
    ("16H", "mine safety disclosure"),
    ("16H", "mine safety disclosures"),
    (
        "16I",
        "disclosure regarding foreign jurisdictions that prevent inspections",
    ),
    ("16J", "insider trading policies"),
    ("16J", "insider trading policy"),
    ("16K", "cybersecurity"),
    ("17", "financial statements"),
    ("18", "financial statements"),
    ("19", "exhibits"),
];

/// Rule 9: `TITLES_10Q` in sections.py.
const TITLES_10Q: &[(&str, &str, &str)] = &[
    ("financial statements", "I", "1"),
    ("consolidated financial statements", "I", "1"),
    ("condensed consolidated financial statements", "I", "1"),
    (
        "unaudited condensed consolidated financial statements",
        "I",
        "1",
    ),
    ("unaudited consolidated financial statements", "I", "1"),
    (MDNA_1, "I", "2"),
    (MDNA_2, "I", "2"),
    (MARKET_RISK_1, "I", "3"),
    (MARKET_RISK_2, "I", "3"),
    ("controls and procedures", "I", "4"),
    ("legal proceedings", "II", "1"),
    ("risk factors", "II", "1A"),
    (
        "unregistered sales of equity securities and use of proceeds",
        "II",
        "2",
    ),
    ("defaults upon senior securities", "II", "3"),
    ("mine safety disclosures", "II", "4"),
    ("other information", "II", "5"),
    ("exhibits", "II", "6"),
];

fn key(form: &str, part: Option<&str>, item: &str) -> String {
    // 10-Q item numbers restart in each Part; 10-K and 8-K item numbers are unique
    if form.starts_with("10-Q") {
        format!("{}-{}", part.unwrap_or("?"), item)
    } else {
        item.to_string()
    }
}

#[cfg(test)]
mod tests {
    use super::*;

    #[test]
    fn heading_patterns() {
        fn m(s: &str) -> Option<(usize, &str)> {
            match_heading(s).map(|m| (m.end, m.rest))
        }
        assert_eq!(m("Item 1A. Risk Factors"), Some((21, "Risk Factors")));
        assert_eq!(m("ITEM\n7 \u{2014} MD&A\nx"), Some((15, "MD&A")));
        assert_eq!(m("Item 2.02 Results"), Some((17, "Results")));
        // rule 2: a decimal item ends before anything but a digit (589 production rows of
        // "Item 7.01Regulation FD Disclosure" were keyed 7)
        assert_eq!(m("Item 7.01Regulation FD"), Some((22, "Regulation FD")));
        assert!(matches!(
            match_heading("ITEM 9.01Financial"),
            Some(HeadingMatch {
                number: Number::Item("9.01"),
                ..
            })
        ));
        assert!(matches!(
            match_heading("Item 7.012 x"),
            Some(HeadingMatch {
                number: Number::Item("7"),
                rest: "012 x",
                ..
            })
        ));
        assert_eq!(m("Item 123"), None);
        assert_eq!(m("Item 7of"), None);
        assert!(matches!(
            match_heading("Part IV"),
            Some(HeadingMatch {
                number: Number::Part("IV"),
                ..
            })
        ));
        assert!(matches!(
            match_heading("PART III."),
            Some(HeadingMatch {
                number: Number::Part("III"),
                ..
            })
        ));
        assert!(match_heading("Part IIII").is_none());
        assert!(match_heading("Partial").is_none());
        // rule 12a: a sub-item letter right after the item number
        let sub = |s: &str| match_heading(s).map(|m| m.sub);
        assert_eq!(sub("Item 3.D Risk Factors"), Some(true));
        assert_eq!(sub("ITEM 5.A."), Some(true));
        assert_eq!(sub("Item 3.Dividends"), Some(false));
        assert_eq!(sub("Item 4A. Unresolved"), Some(false));
        assert_eq!(sub("Item 2.02.A"), Some(false));
        // 12: run in
        assert_eq!(sub("Item 3.DRisk Factors"), Some(true));
        assert_eq!(sub("Item 4.BBusiness Overview"), Some(true));
        assert_eq!(sub("Item 4.Information on the Company"), Some(false));
        assert_eq!(sub("Item 5.ADSs"), Some(false));
        assert!(is_3d_heading("3.D. RISK FACTORS") && is_3d_heading("Risk Factors"));
        assert!(is_3d_heading("(D) RISK FACTORS") && !is_3d_heading("(E) Risk Factors"));
        assert!(!is_3d_heading("Summary of risk factors") && !is_3d_heading("dRisk Factors"));
        // 12: an en or em space, or run in ("DR" as written)
        for line in [
            "Item 3.D.\u{2002}Risk Factors",
            "D.\u{2003}RISK FACTORS",
            "Item 3.D. \u{2002}Risk Factors",
            "Item 3.DRisk Factors",
            "3.DRISK FACTORS",
        ] {
            assert!(is_3d_heading(line), "{line}");
        }
        assert!(!is_3d_heading("XDRisk Factors") && !is_3d_heading("Item 3.dRisk Factors"));
        assert!(!is_3d_heading("(D)RISK FACTORS"));
    }

    /// Rule 24 (sections.py's test_rule_24_reads_on): whether the first Item heading is a
    /// sentence wrapped onto its line.
    #[test]
    fn rule_24_reads_on() {
        let cross = [
            "is described in Part II,\nItem 7A of this Report.", // (a)
            "Item 10 is incorporated by reference to our proxy statement.",
            "see Part II,\nItem 7, “Management’s Discussion and Analysis,” of this Report.", // (b)
            "refer to\nItem 5,\n“Market for\nRegistrant’s Common\nEquity” for more.",
            "as discussed in “Part I,\nItem 3.\nLegal Proceedings,”\nis uncertain.", // (c)
            "see the Introductory Note and\nItem 1A Risk Factors\nof this Report.",  // 24-2
        ];
        let heading = [
            "Item 1A. Risk Factors\nRisky.",
            "Item 1. business overview\nWe make chips.", // its title's first word
            "Item 1B. None.\nItem 2. Properties",
            "Item 9B. a. Not applicable.",
            "Item 7. “Management’s Discussion and Analysis”\nOverview",
            "Item 4. Controls and Procedures\na. Disclosure controls.", // a label
            "Table of Contents\nItem 1A. Risk Factors\nInvestors should read this.",
            "Table of Contents\nItem 2. Unregistered Sales of Equity Securities and Use of \
             Proceeds\nItems 2(a) and 2(b) are not applicable.", // the next line: upper-case
            "Item 1A. RISK\nFACTORS",            // rule 10's wrapped title
            "Item 17. form 10-k summary\nNone.", // any item's title (a misnumbered 16)
            // a name, no sentence's word (a 10-Q of 2017)
            "Part I - Financial\nInformation\nItem 1. Consolidated Financial Statements\n\
             theMaven, Inc. and",
        ];
        for (texts, want) in [(&cross[..], true), (&heading[..], false)] {
            for text in texts {
                let h = headings(text)
                    .into_iter()
                    .find(|h| h.item.is_some())
                    .unwrap();
                assert_eq!(xref_item(text, &h, "10-K", None), want, "{text}");
            }
        }
    }

    /// Rule 24 (sections.py's test_rule_24_reads_on_after_review): a list after a quoted title, a
    /// quotation closed inside the line, "See" before the line; a page header or an answer before
    /// a heading whose next line is a name, units or its title going on.
    #[test]
    fn rule_24_reads_on_after_review() {
        let cases = [
            (
                "in Part I,\nItem 1. “Business”;\n(b) “Risk Factors”",
                "10-Q",
                true,
            ),
            (
                "“Explanatory Note” preceding “Part I -\nItem 1. Business” above. In addition, it \
                 is restated.",
                "10-K",
                true,
            ),
            (
                "See\nItem 1A. Risk Factors\nfor further discussion.",
                "10-K",
                true,
            ),
            (
                "Table of Contents\nITEM 8. FINANCIAL STATEMENTS AND SUPPLEMENTARY DATA\n\
                 lululemon athletica inc.",
                "10-K",
                false,
            ),
            (
                "Table of Contents\nITEM 6. SELECTED FINANCIAL DATA\nin thousands except per \
                 share data",
                "10-K",
                false,
            ),
            (
                "None\nItem 6. Exhibits\nand Reports on Form 8-K",
                "10-Q",
                false,
            ),
        ];
        for (text, form, want) in cases {
            let h = headings(text)
                .into_iter()
                .find(|h| h.item.is_some())
                .unwrap();
            assert_eq!(xref_item(text, &h, form, None), want, "{text}");
        }
    }

    #[test]
    fn combined_pattern() {
        // rule 18b: the first item, the rest of the line and the match's end; "." or ":" after
        // the first number
        fn c(s: &str) -> Option<(&str, &str, usize)> {
            match_combined(s)
        }
        assert_eq!(c("Items 1. and 2. Business"), Some(("1", "Business", 24)));
        assert_eq!(c("Items 7A: & 8"), Some(("7A", "", 13)));
        assert_eq!(c("Items 7.01 and 9.01"), None);
    }

    #[test]
    fn lettered_pattern() {
        // rule 23: the letter, the rest of the line and the match's end
        fn l(s: &str) -> Option<(char, &str, usize)> {
            match_lettered(s)
        }
        assert_eq!(l("ITEM 1 (A). RISK\nx"), Some(('A', "RISK", 16)));
        assert_eq!(l("Item 1(a) | Risk"), Some(('a', "| Risk", 16)));
        assert_eq!(l("Item 1.A"), Some(('A', "", 8)));
        assert_eq!(l("Item 1.Business"), None);
        assert_eq!(l("Item 1(a)(1)"), None);
        assert_eq!(l("Item 1  (a)"), None);
        assert_eq!(l("Item 1(\u{130})"), None);
    }
}
