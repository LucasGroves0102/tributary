//! The Python parser's tests (services/parser/tests/test_sections.py), against the Rust parser.

use std::io::Read;
use std::path::Path;

use filing_parser::{
    PrintedFact, Section, exhibit_section, find_sections, html_to_text, parse, parse_document,
};

fn fixture(form: &str) -> Vec<u8> {
    named_fixture(&format!("nvda-{form}"))
}

fn named_fixture(name: &str) -> Vec<u8> {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join(format!("../parser/tests/fixtures/{name}.htm.gz"));
    let mut out = Vec::new();
    flate2::read::GzDecoder::new(std::fs::File::open(path).unwrap())
        .read_to_end(&mut out)
        .unwrap();
    out
}

fn keys(sections: &[Section]) -> Vec<&str> {
    sections.iter().map(|s| s.key.as_str()).collect()
}

fn section<'a>(sections: &'a [Section], key: &str) -> &'a Section {
    sections.iter().find(|s| s.key == key).unwrap()
}

fn chars(text: &str, start: usize, end: usize) -> String {
    text.chars().skip(start).take(end - start).collect()
}

fn char_len(s: &Section) -> usize {
    s.text.chars().count()
}

#[test]
fn ten_k() {
    let raw = fixture("10-K");
    let sections = parse(&raw, "10-K").unwrap();
    assert_eq!(
        keys(&sections),
        [
            "1", "1A", "1B", "1C", "2", "3", "4", "5", "6", "7", "7A", "8", "9", "9A", "9B", "9C",
            "10", "11", "12", "13", "14", "15", "16"
        ]
    );

    // the body, not the table of contents
    let risk = section(&sections, "1A");
    assert_eq!(risk.title, "Risk Factors");
    assert!(risk.text.chars().count() > 100_000);
    assert_eq!(risk.part.as_deref(), Some("I"));
    let mdna = section(&sections, "7");
    assert_eq!(mdna.part.as_deref(), Some("II"));
    let head: String = mdna.text.chars().take(500).collect();
    assert!(head.to_lowercase().contains("results of operations"));

    // offsets point into the extracted text
    let text = html_to_text(&raw).unwrap();
    for s in &sections {
        assert_eq!(chars(&text, s.char_start, s.char_end).trim(), s.text);
    }
}

#[test]
fn ten_q_keys_include_part() {
    let sections = parse(&fixture("10-Q"), "10-Q").unwrap();
    assert_eq!(
        keys(&sections),
        [
            "I-1", "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-5", "II-6"
        ]
    );
}

#[test]
fn eight_k_decimal_items() {
    let sections = parse(&fixture("8-K"), "8-K").unwrap();
    assert_eq!(keys(&sections), ["8.01", "9.01"]);
    assert_eq!(sections[0].title, "Other Events.");
}

/// Rule 2: "Item 7.01Regulation FD Disclosure" (no space) was keyed 7 in production; a decimal
/// item ends before anything but a digit. "Item 7.012" stays item 7. (sections.py's
/// test_a_decimal_item_run_into_its_title_keeps_its_number.)
#[test]
fn a_decimal_item_run_into_its_title_keeps_its_number() {
    let body = "Text. ".repeat(20);
    let text = [
        "Item 2.02Results of Operations and Financial Condition",
        &body,
        "Item 7.01Regulation FD Disclosure",
        &body,
        "ITEM 9.01FINANCIAL STATEMENTS AND EXHIBITS",
        &body,
    ]
    .join("\n");
    let s = find_sections(&text, "8-K").unwrap();
    let got: Vec<(&str, &str, &str)> = s
        .iter()
        .map(|x| (x.key.as_str(), x.item.as_str(), x.title.as_str()))
        .collect();
    assert_eq!(
        got,
        [
            (
                "2.02",
                "2.02",
                "Results of Operations and Financial Condition"
            ),
            ("7.01", "7.01", "Regulation FD Disclosure"),
            ("9.01", "9.01", "FINANCIAL STATEMENTS AND EXHIBITS"),
        ]
    );
    let text = ["Item 7.012 Other", &body].join("\n");
    assert_eq!(keys(&find_sections(&text, "8-K").unwrap()), ["7"]);
}

fn items(name: &str) -> Option<Vec<Section>> {
    parse(&named_fixture(&format!("items/{name}")), "8-K").ok()
}

/// Rule 16: stored 8-Ks that had no sections until version 10 (recorded from hermes 2026-12-03):
/// Red River's "Item. 2.02", Cullinan's "Item2.02", Valvoline's "Items 5.02", Hawkins' bare
/// "5.02." with its title on the next line. (sections.py's
/// test_8k_item_headings_written_otherwise.)
#[test]
fn eight_k_item_headings_written_otherwise() {
    let results = "Results of Operations and Financial Condition";
    let departure = "Departure of Directors or Certain Officers; Election of Directors; \
                     Appointment of Certain Officers; Compensatory Arrangements of Certain \
                     Officers.";
    let s = items("rrbi-8-K-item-dot").unwrap();
    assert_eq!(keys(&s), ["2.02", "9.01"]);
    assert_eq!(s[0].title, format!("{results}."));
    let s = items("cgem-8-K-no-space").unwrap();
    assert_eq!(keys(&s), ["2.02", "9.01"]);
    assert_eq!(s[0].title, results);
    let s = items("vvv-8-K-items").unwrap();
    assert_eq!(keys(&s), ["5.02"]);
    assert_eq!(s[0].title, departure);
    let s = items("hwkn-8-K-bare").unwrap();
    assert_eq!(keys(&s), ["5.02"]);
    assert_eq!(s[0].title, departure);
}

/// Murphy Oil's release prints "9.01" above "8.02" in a table; Mega Matrix's 8-K wraps a sentence
/// onto "1.05x as required by Section 6.15.3": neither is an item heading.
#[test]
fn a_bare_number_that_is_no_heading_stays_none() {
    assert!(items("mur-8-K-table").is_none());
    assert!(items("mpu-8-K-sentence").is_none());
}

/// Rule 19 (recorded from hermes 2026-12-03): ESCO's 8-K wraps "... Item 2.02 and" / "Item 7.01,
/// including Exhibit 99.1, shall not be deemed ..." and ABVC's the same; S&P Global's "Item 2.02
/// and 7.01. Results", Virtu's "Item 2.02 results of operations" and TOP Financial's "Item 3.02,
/// Unregistered Sales" are headings. (sections.py's test_an_8k_cross_reference_is_no_heading.)
#[test]
fn an_8k_cross_reference_is_no_heading() {
    let cases: [(&str, &[&str]); 5] = [
        ("esco-8-K-xref", &["2.02", "5.02", "7.01", "9.01"]),
        (
            "abvc-8-K-xref",
            &["1.01", "1.02", "2.03", "3.02", "5.07", "7.01", "9.01"],
        ),
        ("spgi-8-K-combined", &["2.02", "9.01"]),
        ("virt-8-K-lower-title", &["2.02", "8.01", "9.01"]),
        ("top-8-K-comma-title", &["3.02", "7.01", "9.01"]),
    ];
    for (name, want) in cases {
        let s = items(name).unwrap();
        assert_eq!(keys(&s), want, "{name}");
        for x in &s {
            assert!(!x.text.starts_with("Item 7.01,"), "{name}");
            assert!(!x.text.starts_with("Item 7.01 of"), "{name}");
        }
    }
}

/// Rules 3 and 19 (recorded from hermes 2026-12-03): each 8-K's items as EDGAR lists them. Rule 3
/// cut Oncotelic's at "See" / "Item 1.01. The issuance", Transglobal's at a repeated item,
/// Katapult's at "Item 9.01(a) will be filed" and Kenvue's at ", Item 3.01, Item 5.01 and Item
/// 5.03 of this Current Report". (sections.py's test_an_8k_has_no_table_of_contents.)
#[test]
fn an_8k_has_no_table_of_contents() {
    let kvue = [
        "1.02", "2.01", "3.01", "3.03", "5.01", "5.02", "5.03", "8.01", "9.01",
    ];
    let cases: [(&str, &[&str]); 4] = [
        ("onct-8-K-see-item", &["1.01", "2.03", "3.02", "9.01"]),
        (
            "tmgi-8-K-repeat",
            &["1.01", "3.02", "3.03", "5.01", "5.02", "5.03", "9.01"],
        ),
        (
            "kplt-8-K-label",
            &[
                "1.01", "2.01", "2.03", "3.02", "5.01", "5.02", "8.01", "9.01",
            ],
        ),
        ("kvue-8-K-item-list", &kvue),
    ];
    for (name, want) in cases {
        assert_eq!(keys(&items(name).unwrap()), want, "{name}");
    }
}

/// Peoples Bancorp's 8-K has an INDEX: rule 5 keeps the body's headings, as rule 3 did.
/// (sections.py's test_an_8k_index_is_left_out_by_rule_5.)
#[test]
fn an_8k_index_is_left_out_by_rule_5() {
    let s = items("pebk-8-K-index").unwrap();
    assert_eq!(keys(&s), ["2.02", "9.01"]);
    assert!(s[0].text.starts_with("Item 2.02. Results of Operations"));
}

/// An 8-K of these lines, each followed by a paragraph: its section keys.
fn eight_k_keys(lines: &[&str]) -> Vec<String> {
    let body = "Text. ".repeat(20);
    let text: Vec<&str> = lines.iter().flat_map(|l| [*l, body.as_str()]).collect();
    let s = find_sections(&text.join("\n"), "8-K").unwrap();
    s.into_iter().map(|x| x.key).collect()
}

/// sections.py's test_rule_19_cases.
#[test]
fn rule_19_cases() {
    let lines = [
        "Item 2.02 Results of Operations",
        "Item 2.02 of this Current Report is",
        "Item 9.01 Financial Statements",
    ];
    assert_eq!(eight_k_keys(&lines), ["2.02", "9.01"]);
    let lines = [
        "Item 7.01, including Exhibit 99.1, shall not",
        "Item 8.01 Other Events",
    ];
    assert_eq!(eight_k_keys(&lines), ["8.01"]);
    let lines = [
        "Item 2.02 and Item 7.01 of this report",
        "Item 8.01 other events",
    ];
    assert_eq!(eight_k_keys(&lines), ["8.01"]);
    let lines = [
        "Item 5.05 amendment to the code",
        "Item 1A of our Annual Report",
    ];
    assert_eq!(eight_k_keys(&lines), ["5.05"]);
    // none left: rule 16 reads the bare number
    let lines = [
        "Item 1.01 above is incorporated",
        "2.03 Creation of a Direct Obligation",
    ];
    assert_eq!(eight_k_keys(&lines), ["2.03"]);
    // a list of items, a label, a parenthesis
    let lines = [
        "Item 2.01 Completion of Acquisition",
        "Item 2.01, Item 3.01, Item 5.01 and Item 5.03 of this Current Report",
        "Item 9.01(a) will be filed",
        "Item 7.01 (including Exhibit 99.1), shall not",
        "Item 9.01(d) Exhibits",
    ];
    assert_eq!(eight_k_keys(&lines), ["2.01", "9.01"]);
    let lines = [
        "Item 2.02 and Item 7.01. Results",
        "Item 8.01; 9.01 other events",
    ];
    assert_eq!(eight_k_keys(&lines), ["2.02", "8.01"]);
}

#[test]
fn rule_16_only_without_an_item_heading() {
    let text = [
        "Item 2.02 Results of Operations",
        &"Revenue grew. ".repeat(5),
        "5.02 Departure of Directors",
        &"A director left. ".repeat(5),
    ]
    .join("\n");
    assert_eq!(keys(&find_sections(&text, "8-K").unwrap()), ["2.02"]);
    let bare = text.strip_prefix("Item ").unwrap();
    let s = find_sections(bare, "8-K").unwrap();
    assert_eq!(keys(&s), ["2.02", "5.02"]);
    let text = "2.02 Results\nRevenue.\n5.02x\nNo.";
    assert_eq!(keys(&find_sections(text, "8-K").unwrap()), ["2.02"]);
}

/// Rule 4: Stereotaxis' Q3 2026 10-Q (0001493152-26-052157). Its Part II Item 1 ends "...
/// included in" and the next line begins "Part I, Item 1 of this report", which set Part I until
/// version 10. (sections.py's test_a_cross_reference_to_part_i_inside_part_ii_keeps_part_ii.)
#[test]
fn a_cross_reference_to_part_i_inside_part_ii_keeps_part_ii() {
    let sections = parse(&named_fixture("stxs-10-Q"), "10-Q").unwrap();
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let legal = section(&sections, "II-1").text.replace('\n', " ");
    assert!(legal.contains("Part I, Item 1 of this"));
    let risk = &section(&sections, "II-1A").text;
    assert!(risk.starts_with("ITEM\n1A. RISK FACTORS\nExcept"));
}

#[test]
fn a_backward_part_heading_that_is_no_cross_reference_still_counts() {
    let text = [
        "PART I",
        "Item 2. MD&A",
        &"Revenue grew. ".repeat(20),
        "PART II",
        "Item 1A. Risk Factors",
        &"Risky. ".repeat(20),
        "Part I, Item 1A of our Annual Report lists them.", // a cross-reference: skipped
        "Item 6. Exhibits",
        "31.1 Certification",
        "PART I", // a Part heading: kept
        "Item 4. Controls",
        &"Effective. ".repeat(20),
    ]
    .join("\n");
    assert_eq!(
        keys(&find_sections(&text, "10-Q").unwrap()),
        ["I-2", "II-1A", "II-6", "I-4"]
    );
}

/// Rules 3 and 17 on recorded filings (sections.py's test_an_items_own_next_heading_is_no_repeat,
/// test_a_10q_contents_before_any_part_heading_are_part_i and
/// test_a_10k_statements_headed_item_1_stay_in_item_8).
fn contents(name: &str, form: &str) -> Vec<Section> {
    let raw = named_fixture(&format!("contents/{name}"));
    parse(&raw, form).unwrap()
}

#[test]
fn an_items_own_next_heading_is_no_repeat() {
    let sections = contents("car-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15 16"
    );
    let business = &section(&sections, "1").text;
    let start = "ITEM 1. BUSINESS\nExcept as expressly indicated";
    assert!(business.starts_with(start));
    assert_eq!(business.chars().count(), 42235);
}

#[test]
fn an_item_repeated_after_another_still_ends_the_contents() {
    let text = [
        "Item 1. Business",
        "Item 1A. Risk Factors",
        "Item 7. MD&A",
        "Item 1. Business",
        &"We sell. ".repeat(20),
        "Item 1A. Risk Factors",
        &"Risky. ".repeat(20),
        "Item 7. MD&A",
        "Item 7. Results of Operations",
        &"Revenue grew. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert_eq!(keys(&sections), ["1", "1A", "7"]);
}

/// Rule 3 (sections.py's
/// test_the_first_items_own_next_heading_starts_the_body_when_its_key_repeats_later): Lifetime
/// Brands' 10-K/A and Caesars' 10-K/A start their bodies at the first item's own next heading.
#[test]
fn the_first_items_own_next_heading_starts_the_body_when_its_key_repeats_later() {
    let sections = contents("lcut-10-KA", "10-K/A");
    let found: Vec<(&str, usize, usize)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start, s.char_end))
        .collect();
    assert_eq!(found, [("8", 23259, 123151), ("15", 123151, 124646)]);
    let start = "Item 8 \u{2013} Financial Statements and Supplementary Data.";
    assert!(sections[0].text.starts_with(start));
    let sections = contents("czr-10-KA", "10-K/A");
    let found: Vec<(&str, usize, usize)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start, s.char_end))
        .collect();
    assert_eq!(found, [("9A", 4516, 14300), ("15", 14300, 16209)]);
    let start = "Item 9A. Controls and Procedures.\nEvaluation";
    assert!(sections[0].text.starts_with(start));
    // an own next heading whose key doesn't repeat later is still no repeat: no contents
    let text = [
        "Item 9A. Controls and Procedures",
        &"Effective. ".repeat(20),
        "Item 9A. Controls and Procedures (continued)",
        &"Still effective. ".repeat(20),
        "Item 15. Exhibits",
        &"Exhibit list. ".repeat(20),
    ]
    .join("\n");
    let found: Vec<(String, usize)> = find_sections(&text, "10-K/A")
        .unwrap()
        .into_iter()
        .map(|s| (s.key, s.char_start))
        .collect();
    assert_eq!(found, [("9A".to_string(), 0), ("15".to_string(), 640)]);
}

/// Rule 3 (sections.py's test_an_items_own_next_heading_after_another_parts_heading_is_a_repeat):
/// Cyanotech's 10-K/A lists "Item 8." and "PART IV 15." over its body's "Item 8.".
#[test]
fn an_items_own_next_heading_after_another_parts_heading_is_a_repeat() {
    let sections = contents("cyan-10-KA", "10-K/A");
    let found: Vec<(&str, usize, usize)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start, s.char_end))
        .collect();
    assert_eq!(found, [("8", 5467, 76359), ("15", 76367, 80367)]);
    let text = [
        "Item 8. Financial Statements",
        "PART IV",
        "Item 15. Exhibits",
        "Item 8. Financial Statements",
        &"Revenue. ".repeat(20),
        "PART IV",
        "Item 15. Exhibits",
        &"Exhibit list. ".repeat(20),
    ]
    .join("\n");
    let found: Vec<(String, usize)> = find_sections(&text, "10-K/A")
        .unwrap()
        .into_iter()
        .map(|s| (s.key, s.char_start))
        .collect();
    assert_eq!(found, [("8".to_string(), 55), ("15".to_string(), 273)]);
    // a page header naming the item's own Part changes nothing (ResMed's "Part I")
    let text = [
        "Item 1. Business",
        &"We sell. ".repeat(20),
        "PART I",
        "Item 1. Business",
        &"More. ".repeat(20),
        "Item 7. MD&A",
        &"We grew. ".repeat(20),
    ]
    .join("\n");
    let found: Vec<(String, usize, usize)> = find_sections(&text, "10-K")
        .unwrap()
        .into_iter()
        .map(|s| (s.key, s.char_start, s.char_end))
        .collect();
    assert_eq!(
        found,
        [("1".to_string(), 0, 343), ("7".to_string(), 343, 536)]
    );
}

#[test]
fn a_10q_contents_before_any_part_heading_are_part_i() {
    let sections = contents("elan-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let mdna = section(&sections, "I-2");
    let start = "ITEM 2. MANAGEMENT\u{2019}S DISCUSSION AND ANALYSIS";
    assert!(mdna.text.starts_with(start));
    let len = mdna.text.chars().count();
    assert_eq!((mdna.char_start, len), (61055, 32014));
}

/// Rule 4 (sections.py's test_a_page_header_naming_the_items_part_ends_no_item).
#[test]
fn a_page_header_naming_the_items_part_ends_no_item() {
    let sections = contents("now-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15 16"
    );
    let (business, risks) = (&sections[0], &sections[1]);
    let len = business.text.chars().count();
    assert_eq!(
        (business.char_start, len, risks.char_start),
        (7431, 50860, 58292)
    );
    let header = "2025 Annual Report 1\nTable of Contents\nPart I\nimplementing AI-enabled";
    assert!(business.text.contains(header));
    let sections = contents("dgica-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let (statements, mdna) = (&sections[0], &sections[1]);
    let len = statements.text.chars().count();
    assert_eq!(
        (statements.char_start, len, mdna.char_start),
        (3605, 66845, 70451)
    );
    assert!(
        statements
            .text
            .starts_with("Item 1.\nFinancial Statements\nPART I. FINANCIAL")
    );
}

/// Rule 21 (sections.py's test_an_item_after_a_part_headings_numeral_is_read).
#[test]
fn an_item_after_a_part_headings_numeral_is_read() {
    let sections = contents("expe-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-5 II-6"
    );
    let (statements, mdna) = (&sections[0], &sections[1]);
    let measured = (
        statements.char_start,
        statements.text.chars().count(),
        mdna.char_start,
        mdna.text.chars().count(),
    );
    assert_eq!(measured, (3961, 66614, 70576, 54438));
    let start = "Item 1. Consolidated Financial Statements\nEXPEDIA GROUP";
    assert!(statements.text.starts_with(start));
    let text = [
        "PART I - FINANCIAL INFORMATION",
        "Item 1. Financial Statements",
        "Item 2. MD&A",
        "PART II - OTHER INFORMATION",
        "Item 1A. Risk Factors",
        "PART I - ITEM 1. FINANCIAL STATEMENTS",
        &"Revenue. ".repeat(20),
        &"Part I, Item 1A of our Annual Report describes risks. ".repeat(3),
        "Part I. Item 2. Management's Discussion",
        &"We grew. ".repeat(20),
        "PART II - ITEM 1A. RISK FACTORS",
        &"Risks. ".repeat(20),
        "Part II. Item 1.01 Entry into an agreement",
        &"More. ".repeat(5),
    ]
    .join("\n");
    let synthetic = find_sections(&text, "10-Q").unwrap();
    let found: Vec<(&str, &str)> = synthetic
        .iter()
        .map(|s| (s.key.as_str(), s.title.as_str()))
        .collect();
    let want = [
        ("I-1", "FINANCIAL STATEMENTS"),
        ("I-2", "Management's Discussion"),
        ("II-1A", "RISK FACTORS"),
    ];
    assert_eq!(found, want);
    // with a table of contents found nothing changes
    let text = [
        "Part I - Item 1. Financial Statements",
        "Part II - Item 6. Exhibits",
        "Item 1. Financial Statements",
        "Item 6. Exhibits",
        "Item 1. Financial Statements",
        &"Revenue. ".repeat(20),
        "Item 6. Exhibits",
        &"Exhibit. ".repeat(20),
    ]
    .join("\n");
    let amended = find_sections(&text, "10-Q/A").unwrap();
    let found: Vec<(&str, usize)> = amended
        .iter()
        .map(|s| (s.key.as_str(), s.char_start))
        .collect();
    assert_eq!(found, [("I-1", 111), ("I-6", 321)]);
    // nor without a capital: an index entry or a page header
    let text = [
        "PART I - ITEM 1. FINANCIAL STATEMENTS",
        &"Revenue. ".repeat(20),
        "Part I Item 1A and 1B",
        &"More revenue. ".repeat(20),
        "Part II Item 5",
        "EXHIBITS",
        &"Text. ".repeat(20),
        "Part II. Item 7. 1",
        &"Page. ".repeat(20),
    ]
    .join("\n");
    let untitled = find_sections(&text, "10-Q").unwrap();
    let found: Vec<(&str, usize, usize)> = untitled
        .iter()
        .map(|s| (s.key.as_str(), s.char_start, s.char_end))
        .collect();
    assert_eq!(found, [("I-1", 9, 522)]);
    let statements = &untitled[0].text;
    assert!(statements.contains("Part I Item 1A and 1B\nMore revenue."));
}

/// Rule 21 then 23 (sections.py's test_rule_21s_items_are_read_by_rule_23): AVITA Medical's
/// 10-K/A lists "Part II: Item 9.A – CONTROLS AND PROCEDURES".
#[test]
fn rule_21s_items_are_read_by_rule_23() {
    let sections = contents("rcel-10-KA", "10-K/A");
    let found: Vec<(&str, usize, usize)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start, s.char_end))
        .collect();
    assert_eq!(found, [("9A", 5421, 9776), ("15", 9784, 11203)]);
    let start = "Item 9A. CONTROLS AND PROCEDURES\nEvaluation";
    assert!(sections[0].text.starts_with(start));
}

/// Rule 20 (sections.py's test_a_part_line_that_reads_as_a_sentence_is_no_heading).
#[test]
fn a_part_line_that_reads_as_a_sentence_is_no_heading() {
    let sections = contents("cpmv-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let mdna = &sections[1];
    let len = mdna.text.chars().count();
    assert_eq!((mdna.char_start, len), (46132, 16369));
    assert!(
        mdna.text
            .contains("Please see\nPart II, Item 1A. Risk Factors for a discussion")
    );
    assert!(
        sections[2]
            .text
            .starts_with("Item 3.\nQuantitative and Qualitative Disclosures")
    );
    let text = [
        "PART I, FINANCIAL INFORMATION",
        "Item 2. MD&A",
        &"We grew. ".repeat(20),
        "Part II of the SERENITY III study was designed to test the dose.",
        "part Ii other information",
        "Item 1. Legal Proceedings",
        &"None. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(keys(&sections), ["I-2", "II-1"]);
    assert!(sections[0].text.contains("SERENITY"));
}

#[test]
fn a_later_part_heading_still_ends_the_items_before_any_part() {
    let text = [
        "Item 1. Business",
        "Item 7. MD&A",
        "Item 1. Business",
        &"We sell. ".repeat(20),
        "PART I",
        &"More selling. ".repeat(20),
        "PART II",
        "Item 7. MD&A",
        &"Revenue grew. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let got: Vec<(&str, Option<&str>)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.part.as_deref()))
        .collect();
    assert_eq!(got, [("1", None), ("7", Some("II"))]);
    assert!(sections[0].text.contains("More selling.") && !sections[0].text.contains("PART II"));
}

#[test]
fn a_10k_statements_headed_item_1_stay_in_item_8() {
    let sections = contents("blue-line-10-K", "10-K");
    assert_eq!(keys(&sections)[..2], ["1", "1A"]);
    let business = &section(&sections, "1").text;
    let start = "ITEM 1.\nBUSINESS\nCorporate\nHistory";
    assert!(business.starts_with(start));
    let statements = section(&sections, "8");
    let len = statements.text.chars().count();
    assert_eq!((statements.char_start, len), (34169, 26227));
    let dropped = "F-1\nPART\nI FINANCIAL INFORMATION\nItem\n1. Financial Statements\nBlue";
    assert!(statements.text.contains(dropped));
}

#[test]
fn a_10k_statements_after_part_iv_lose_their_part_i_heading_too() {
    let sections = contents("adtx-10-K", "10-K");
    assert_eq!(keys(&sections)[..2], ["1", "1A"]);
    let start = "Item 1. Business.\nOverview and Mission";
    assert!(sections[0].text.starts_with(start));
    let last = sections.last().unwrap();
    let found = (last.key.as_str(), last.char_start, last.char_end);
    assert_eq!(found, ("15", 303873, 585408));
    let part_i = "F-1\nPART I - FINANCIAL INFORMATION\nREPORT OF";
    assert!(last.text.contains(part_i));
    let item_1 = "F-2\nItem 1. Financial Statements\nADITXT, INC.";
    assert!(last.text.contains(item_1));
    for (part, end) in [("PART IV", 1338), ("PART III", 673)] {
        // only after Part IV
        let business = "We sell. ".repeat(40);
        let exhibits = "3.1 Charter. ".repeat(20);
        let report = "Report of Independent Registered Public Accounting Firm. ".repeat(5);
        let statements = "Balance sheets. ".repeat(20);
        let text = [
            "PART I",
            "Item 1. Business",
            &business,
            part,
            "Item 15. Exhibits",
            &exhibits,
            "PART I - FINANCIAL INFORMATION",
            &report,
            "Item 1. Financial Statements",
            &statements,
        ]
        .join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let found: Vec<(&str, usize)> = sections
            .iter()
            .map(|s| (s.key.as_str(), s.char_end))
            .collect();
        assert_eq!(found, [("1", 385), ("15", end)]);
    }
}

#[test]
fn rule_17_titles() {
    for (title, statements) in [
        ("Financial Statements.", true),
        ("FINANCIAL STATEMENTS (CONT\u{2019}D)", true),
        ("Consolidated Financial Statements", true),
        ("- condensed consolidated financial statements", true),
        ("Interim Condensed Financial Statements", true),
        ("Business", false),
        ("Financial Statement Schedules", false),
        ("Notes to Financial Statements", false),
        ("Consolidated  Financial Statements", false),
        ("Financial statements\u{130}", true),
    ] {
        let text = [
            "Item 1. Business",
            &"We sell. ".repeat(20),
            "Item 8. Financial Statements",
            &"See below. ".repeat(20),
            &format!("Item 1 {title}"),
            &"Balance sheet. ".repeat(40),
        ]
        .join("\n");
        // dropped, or a repeat of item 1 that ends rule 3's contents
        let want: &[&str] = if statements { &["1", "8"] } else { &["1"] };
        let sections = find_sections(&text, "10-K").unwrap();
        assert_eq!(keys(&sections), want, "{title}");
    }
}

#[test]
fn item_headings_run_into_their_titles_are_read() {
    let sections = contents("crc-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-5 II-6"
    );
    let mdna = section(&sections, "I-2");
    let start = "Item 2Management\u{2019}s Discussion and Analysis";
    assert!(mdna.text.starts_with(start));
    let len = mdna.text.chars().count();
    assert_eq!((mdna.char_start, len), (89157, 55683));
    let title = "Management\u{2019}s Discussion and Analysis";
    assert!(mdna.title.starts_with(title));
}

#[test]
fn combined_items_are_read_as_the_first() {
    let sections = contents("emr-10-Q", "10-Q");
    assert_eq!(keys(&sections), ["I-1", "I-2", "I-4", "II-2", "II-6"]);
    let mdna = section(&sections, "I-2");
    let start = "Items 2 and 3.\nManagement's Discussion and Analysis";
    assert!(mdna.text.starts_with(start));
    let len = mdna.text.chars().count();
    assert_eq!((mdna.char_start, len), (28692, 20711));
    assert_eq!(section(&sections, "I-1").text.chars().count(), 25711);
}

/// Rule 12b and 10d on Tian'an Technology's hard-wrapped 20-F (0001493152-26-024881).
#[test]
fn hard_wrapped_20f_reads_its_risk_factors_and_whole_titles() {
    let sections = contents("tian-an-20-F", "20-F");
    assert_eq!(keys(&sections)[..6], ["1", "2", "3", "3.D", "4", "4A"]);
    let item3 = section(&sections, "3");
    assert_eq!(item3.text.chars().count(), 151);
    assert_eq!(item3.title, "KEY INFORMATION");
    let risk = section(&sections, "3.D");
    assert_eq!(risk.title, "D. Risk Factors");
    let len = risk.text.chars().count();
    assert_eq!((risk.char_start, len), (15870, 91051));
    let start = "D.\nRisk\nFactors\nAn\ninvestment in our capital stock";
    assert!(risk.text.starts_with(start));
    let titles: Vec<&str> = ["1", "5", "6"]
        .iter()
        .map(|k| section(&sections, k).title.as_str())
        .collect();
    let want = [
        "IDENTITY OF DIRECTORS, SENIOR MANAGEMENT AND ADVISERS",
        "OPERATING AND FINANCIAL REVIEW AND PROSPECTS",
        "DIRECTORS, SENIOR MANAGEMENT AND EMPLOYEES",
    ];
    assert_eq!(titles, want);
}

/// Rule 12b: a 3.D heading split over up to four lines of at most 20 characters.
#[test]
fn rule_12b_reads_3d_headings_split_over_short_lines() {
    let cases = [
        ("D.\nRISK\nFACTORS", Some(("D. RISK FACTORS", "D.\n"))),
        ("D. RISK\nFACTORS", Some(("D. RISK FACTORS", "D. "))),
        ("3.D.\nRisk\nFactors", Some(("3.D. Risk Factors", "3.D."))),
        (
            "Item 3.D\nRisk\nFactors",
            Some(("Item 3.D Risk Factors", "Item")),
        ),
        ("3.\nD.\nRisk\nFactors", Some(("3. D. Risk Factors", "3."))),
        (
            "Item\n3.\nD.\nRisk\nFactors",
            Some(("3. D. Risk Factors", "3.")),
        ),
        (
            "D.\nRISK\nFACTORS\n(continued)",
            Some(("D. RISK FACTORS", "D.")),
        ),
        ("(D) RISK FACTORS", Some(("(D) RISK FACTORS", "(D)"))),
        ("D.\nRisk Factors", Some(("Risk Factors", "Risk"))),
        ("D.\nRisk\nFactors of ours", None),
        ("D.\nRisk\nFFFFFFFFFFFFFFFFFFFFF", None),
    ];
    for (block, want) in cases {
        let text = format!(
            "PART I\nItem 3. Key Information\nA. Selected data\nNone.\n{block}\nOur risks.\n\
             Item 4. Information on\nthe Company\nWe make chips.\nItem 5. OPERATING\n\
             AND FINANCIAL REVIEW AND\nPROSPECTS\nRevenue."
        );
        let sections = find_sections(&text, "20-F").unwrap();
        let risk = sections.iter().find(|s| s.key == "3.D");
        match want {
            Some((title, start)) => {
                let risk = risk.unwrap();
                assert_eq!(risk.title, title, "{block}");
                assert!(risk.text.starts_with(start), "{block}");
            }
            None => assert!(risk.is_none(), "{block}"),
        }
        let titles: Vec<&str> = sections[sections.len() - 2..]
            .iter()
            .map(|s| s.title.as_str())
            .collect();
        let want = [
            "Information on the Company",
            "OPERATING AND FINANCIAL REVIEW AND PROSPECTS",
        ];
        assert_eq!(titles, want, "{block}");
    }
}

#[test]
fn rule_18_lines() {
    for (line, key) in [
        ("ITEM 9ACONTROLS AND PROCEDURES", Some("9A")),
        ("ITEM 1BUSINESS", Some("1")),
        ("ITEM 1BUSINESS. ", Some("1")),
        ("ITEM 6RESERVED", Some("6")),
        ("ITEM 6[RESERVED]", Some("6")),
        ("ITEM 10DIRECTORS, EXECUTIVE", Some("10")),
        ("ITEM 1ARISK FACTORS", Some("1A")),
        ("Items 1 and 2. Business and Properties", Some("1")),
        ("ITEMS 1 & 2", Some("1")),
        ("Items 1, 2 Business", Some("1")),
        ("ITEM 7QUARTERLY RESULTS", None),
        ("ITEM 7XRISK", None),
        ("Items 10, 11, 12, 13 and 14 of Part III", None),
        ("Item 1Ax", None),
        ("ITEM 4\u{212a}MINE", None),
        ("ITEM 123BUSINESS", None),
        ("Items 1. and 2. Business and Properties", Some("1")),
        ("Items 1:& 2 Business", Some("1")),
        ("Items 1.and 2 Business", Some("1")),
        ("Items 7.01 and 9.01 Business", None),
    ] {
        let title = if line == "ITEMS 1 & 2" {
            "BUSINESS AND PROPERTIES"
        } else {
            ""
        };
        let text = [
            "Item 3. Legal Proceedings",
            &"None. ".repeat(20),
            line,
            title,
            &"Text. ".repeat(20),
            "Item 15. Exhibits",
            &"Exhibit list. ".repeat(20),
        ]
        .join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let want: Vec<&str> = ["3"].into_iter().chain(key).chain(["15"]).collect();
        assert_eq!(keys(&sections), want, "{line}");
    }
}

#[test]
fn rule_18_leaves_rule_2s_lines_and_other_forms_alone() {
    let text = [
        "Item 1A Risk Factors",
        &"Risky. ".repeat(20),
        "Item 7. MD&A",
        &"Sales. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert_eq!(keys(&sections), ["1A", "7"]); // once, not twice
    let eight_k = [
        "Item 2.02 Results",
        &"Results. ".repeat(20),
        "Item 9Financial Statements",
        &"Exhibits. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&eight_k, "8-K").unwrap();
    assert_eq!(keys(&sections), ["2.02"]);
}

/// Rule 18b on Freeport-McMoRan's 10-K for 2025 (0000831259-26-000012): "Items 1. and 2.".
#[test]
fn combined_items_with_a_period_after_the_first_number() {
    let sections = contents("fcx-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 3 4 5 6 7 8 9 9A 9B 9C 10 11 12 13 14 15 16"
    );
    let (business, mdna) = (&sections[0], &sections[8]);
    let start = "Items 1. and 2. Business and Properties.\n";
    assert!(business.text.starts_with(start));
    let start = "Items 7. and 7A. Management\u{2019}s Discussion and Analysis";
    assert!(mdna.text.starts_with(start));
    let got = (business.char_start, char_len(business));
    assert_eq!(got, (5477, 165116));
    assert_eq!((mdna.char_start, char_len(mdna)), (332215, 149513));
    assert_eq!(char_len(&sections[7]), 38); // Item 6, "Reserved."
}

/// Rules 22 and 23 on ICE's 10-K for 2025 (0001571949-26-000004): "ITEM 1(A).", "Item 5.02."
/// inside Item 9B.
#[test]
fn lettered_items_and_8k_numbers_on_ices_10k() {
    let sections = contents("ice-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15 16"
    );
    let (business, risks) = (&sections[0], &sections[1]);
    assert_eq!((business.char_start, char_len(business)), (14532, 67135));
    assert!(risks.text.starts_with("ITEM 1(A). RISK FACTORS\n"));
    assert_eq!(risks.title, "RISK FACTORS");
    assert_eq!((risks.char_start, char_len(risks)), (81668, 122439));
    let other = section(&sections, "9B");
    assert!(other.text.starts_with("ITEM 9 (B). OTHER INFORMATION"));
    assert!(other.text.contains("Item 5.02"));
}

/// Rules 23 and 4 on Halliburton's 10-K for 2025 (0000045012-26-000015): "Item 1(a). Risk
/// Factors." and "Item 1 | Business" atop its pages.
#[test]
fn lettered_items_and_running_headers_on_halliburtons_10k() {
    let sections = contents("hal-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15 16"
    );
    let (business, risks) = (&sections[0], &sections[1]);
    assert_eq!((business.char_start, char_len(business)), (5920, 28565));
    assert!(business.text.starts_with("Item 1. Business.\n"));
    assert!(business.text.contains("Item 1 | Business"));
    assert!(risks.text.starts_with("Item 1(a). Risk Factors."));
    assert_eq!(risks.title, "Risk Factors.");
    let ownership = &section(&sections, "12").title;
    assert!(ownership.starts_with("(a). Security Ownership"));
}

/// Rule 4 on AIG's Q3 2025 10-Q (0000005272-25-000160), "ITEM 1 | Notes to ..." atop its pages,
/// and Delta's 10-K for 2025 (0000027904-26-000013), "Item 7. MD&A - Results of Operations".
#[test]
fn running_page_headers_on_aigs_10q_and_deltas_10k() {
    let sections = contents("aig-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-5 II-6"
    );
    let (statements, mdna) = (&sections[0], &sections[1]);
    let got = (statements.char_start, char_len(statements));
    assert_eq!(got, (4375, 182388));
    assert_eq!((mdna.char_start, char_len(mdna)), (186764, 150829));
    let start = "Item 1. | Financial Statements\n";
    assert!(statements.text.starts_with(start));
    let start = "ITEM 2 | Management\u{2019}s Discussion and Analysis";
    assert!(mdna.text.starts_with(start));
    let sections = contents("dal-10-K", "10-K");
    assert_eq!(sections.len(), 23);
    let (reserved, mdna) = (&sections[8], &sections[9]);
    assert_eq!((reserved.key.as_str(), char_len(reserved)), ("6", 73));
    let got = (mdna.key.as_str(), mdna.char_start, char_len(mdna));
    assert_eq!(got, ("7", 135796, 61695));
    let start = "ITEM 7. MANAGEMENT'S DISCUSSION AND ANALYSIS";
    assert!(mdna.text.starts_with(start));
    let header = "\nItem 7. MD&A - Critical Accounting Estimates\n";
    assert!(mdna.text.contains(header));
}

#[test]
fn rule_4_running_page_headers() {
    let bar = "Item 7 | Management's Discussion and Analysis";
    let slash = "ITEM 7 / MANAGEMENT'S DISCUSSION";
    let plain = "Item 7. Management's Discussion and Analysis";
    let mgmt = "Item 7. Management's Discussion";
    let mdna = "Item 7. MD&A";
    let summary = "Item 7 | Executive Summary";
    for (first, header, skipped) in [
        // a: under a same-line title starting "|" or "/", any not titled as the item
        (bar, summary, true),
        (slash, "Item 7 / Results", true),
        (bar, mgmt, false),
        // b: "|" or "/" first under a heading titled as the item
        (plain, summary, true),
        ("Item 7. Overview", summary, false),
        // c: a kept same-line title, then " (", " - ", " – ", " — " and more, or a page number
        (mdna, "Item 7. MD&A - Results of Operations", true),
        (mdna, "ITEM 7. MD&A (Continued)", true),
        (mdna, "Item 7. MD&A \u{2013} Liquidity", true),
        (mdna, "Item 7. MD&A \u{2014} Liquidity", true),
        (mdna, "Item 7. MD&A 34", true),
        (mdna, "Item 7. MD&A -", false),
        (mdna, "Item 7. MD&A 34a", false),
        (mdna, "Item 7. MD&A-Results", false),
        (mdna, "Item 7. MD&Accounting", false),
        (mdna, "Item 7. MD&A \u{ff13}\u{ff14}", false), // page numbers are ASCII digits
        (mgmt, "Item 7. MD&A - Results", false),
    ] {
        let text = [
            "Item 1. Business",
            &"We sell. ".repeat(20),
            first,
            &"Sales grew. ".repeat(20),
            header,
            &"Costs fell. ".repeat(40),
            "Item 8. Financial Statements",
            &"Numbers. ".repeat(20),
        ]
        .join("\n");
        let at = |s: &str| text[..text.find(s).unwrap()].chars().count();
        let want = if skipped { at(first) } else { at(header) };
        let sections = find_sections(&text, "10-K").unwrap();
        assert_eq!(section(&sections, "7").char_start, want, "{header}");
        // 10-Ks and 10-Qs only: rule 5 still picks the longer span elsewhere
        let twenty_f = text.replace("Item 8.", "Item 18.");
        let sections = find_sections(&twenty_f, "20-F").unwrap();
        assert_eq!(section(&sections, "7").char_start, at(header), "{header}");
    }
}

/// The first same-key heading a cross-reference: the item's own heading still wins rule 5, and
/// the headers under it are skipped.
#[test]
fn rule_4_running_headers_keep_a_line_leading_cross_reference_apart() {
    let text = [
        "Item 1. Business",
        &"We sell. ".repeat(20),
        "Item 7 of this report discusses our results.",
        &"More business. ".repeat(30),
        "Item 7. MD&A",
        &"Sales grew. ".repeat(20),
        "Item 7. MD&A - Results",
        &"Costs fell. ".repeat(40),
        "Item 8. Financial Statements",
        &"Numbers. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let starts: Vec<(&str, usize)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start))
        .collect();
    let mdna = text.find("Item 7. MD&A").unwrap(); // ASCII: bytes are characters
    let statements = text.find("Item 8.").unwrap();
    assert_eq!(starts, [("1", 0), ("7", mdna), ("8", statements)]);
    assert!(sections[1].text.contains("Item 7. MD&A - Results"));
}

/// AIG's page header of Item 15, "Part IV", then Item 15's own heading: after a kept Part heading
/// rule 4's running header tests don't apply, and rule 5 picks.
#[test]
fn rule_4_running_header_tests_stop_at_a_kept_part_heading() {
    let text = [
        "PART III",
        "Item 14. Principal Accountant Fees and Services",
        &"Fees. ".repeat(20),
        "ITEM 15 | Exhibits,",
        "Financial Statement Schedules | AIG",
        "Part IV",
        "ITEM 15 | Exhibits, Financial Statement Schedules",
        &"Exhibits. ".repeat(40),
    ]
    .join("\n");
    let at = |s: &str| text.find(s).unwrap(); // ASCII: bytes are characters
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("14", at("Item 14.")),
        ("15", at("ITEM 15 | Exhibits, Financial")),
    ];
    assert_eq!(starts(&sections), want);
    assert_eq!(sections[0].char_end, at("Part IV"));
    let no_part = text.replace("Part IV\n", ""); // test a skips the second heading
    let sections = find_sections(&no_part, "10-K").unwrap();
    let start = no_part.find("ITEM 15 | Exhibits,").unwrap();
    let got = (sections[1].char_start, sections[1].char_end);
    assert_eq!(got, (start, no_part.len()));
}

/// Rule 4 on AIG's 2016 10-K/A (0001193125-17-143255): "ITEM 15 | Exhibits," atop the page, then
/// "Part IV" and Item 15's own "ITEM 15 | Exhibits, Financial".
#[test]
fn rule_4_after_a_part_heading_on_aigs_10ka() {
    let sections = contents("aig-10-KA", "10-K/A");
    let want = [
        ("10", 5781),
        ("11", 40888),
        ("12", 197577),
        ("13", 207060),
        ("14", 214071),
        ("15", 217784),
    ];
    assert_eq!(starts(&sections), want);
    let (fees, exhibits) = (&sections[4], &sections[5]);
    assert_eq!(fees.char_end, 217776);
    assert!(fees.text.ends_with("Financial Statement Schedules | AIG"));
    assert_eq!((exhibits.char_end, char_len(exhibits)), (237783, 19999));
    let start = "ITEM 15 | Exhibits, Financial\nStatement Schedules\n";
    assert!(exhibits.text.starts_with(start));
    assert_eq!(exhibits.title, "Exhibits, Financial Statement Schedules");
}

#[test]
fn rule_23_lines() {
    for (line, key) in [
        ("ITEM 1 (A). RISK FACTORS", "1A"),
        ("Item 1(a) | Risk Factors", "1A"),
        ("Item 1.A. Risk Factors", "1A"),
        ("Item 1.a Risk Factors", "1A"),
        ("Item 7(a). Quantitative and Qualitative", "7A"),
        ("Item 9 (B). OTHER INFORMATION", "9B"),
        ("Item 9(c): Disclosure Regarding Foreign", "9C"),
        ("Item 4.A. Executive Officers", "4A"),
        ("Item 4(a) Information about our Executive", "4A"),
        // not lettered: another title (Regulation S-K 101(b), a BDC's 1(c)), no mark, a mark
        // run into its title, two spaces, a letter outside ASCII, an item without letters
        ("Item 1(b) Financial Information About Segments", "1"),
        ("Item 1(c). Description of Business", "1"),
        ("Item 4(a) Submission of Matters", "4"),
        ("Item 1.Business", "1"),
        ("Item 1(a)Risk Factors", "1"),
        ("Item 1  (a) Risk Factors", "1"),
        ("Item 7(\u{130}) Market Risk", "7"),
        ("Item 12(a). Security Ownership", "12"),
        ("Item 2(a). Properties", "2"),
    ] {
        let text = [
            "Item 3. Legal Proceedings",
            &"None. ".repeat(20),
            line,
            &"Text. ".repeat(20),
            "Item 15. Exhibits",
            &"Exhibit list. ".repeat(20),
        ]
        .join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        assert_eq!(keys(&sections), ["3", key, "15"], "{line}");
    }
}

#[test]
fn rule_23_in_a_10q_and_rule_22() {
    let text = [
        "PART II",
        "Item 1. Legal Proceedings",
        &"None. ".repeat(20),
        "Item 1(a). Risk Factors",
        &"Risks. ".repeat(20),
        "Item 2(a). Unregistered Sales",
        &"Sales. ".repeat(20),
        "Item 6. Exhibits",
        &"Exhibit list. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(keys(&sections), ["II-1", "II-1A", "II-2", "II-6"]);
    // rule 22: an 8-K's item number inside a 10-K's item stays in its text
    let text = [
        "Item 9A. Controls and Procedures",
        &"Controls. ".repeat(20),
        "Item 9B. Other Information",
        &"Other. ".repeat(10),
        "Item 5.02. Departure of Directors",
        &"Our CFO resigned. ".repeat(10),
        "Item 10. Directors",
        &"Board. ".repeat(20),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert_eq!(keys(&sections), ["9A", "9B", "10"]);
    assert!(sections[1].text.contains("Item 5.02. Departure"));
    let sections = find_sections(&text, "8-K").unwrap();
    assert_eq!(keys(&sections), ["9A", "9B", "5.02", "10"]);
    // a 10-K/A that is an 8-K's report keeps its numbers
    let amendment = ["Item 9.01 Exhibits", &"Exhibits. ".repeat(20)].join("\n");
    let sections = find_sections(&amendment, "10-K/A").unwrap();
    assert_eq!(keys(&sections), ["9.01"]);
}

fn starts(sections: &[Section]) -> Vec<(&str, usize)> {
    sections
        .iter()
        .map(|s| (s.key.as_str(), s.char_start))
        .collect()
}

/// Rule 5 on Next Group Holdings' (then Pleasant Kids') 10-K for fiscal 2015
/// (0001469709-16-000697): "ITEM 2. BUSINESS DESCRIPTION" then "Item 2.01." inside Item 1.
#[test]
fn rule_22_headings_still_end_an_untitled_headings_span_on_next_groups_10k() {
    let sections = contents("nxgh-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 2 3 4 5 6 7 7A 8 9 9A 9B 10 11 12 13 14 15"
    );
    let (business, unresolved, properties) = (&sections[0], &sections[2], &sections[3]);
    assert_eq!((business.char_start, business.char_end), (6050, 21011));
    let misnumbered = "\nITEM 2. BUSINESS DESCRIPTION\nItem 2.01. Business Description\n";
    assert!(business.text.contains(misnumbered));
    assert_eq!((unresolved.char_end, char_len(unresolved)), (59752, 41));
    assert_eq!((properties.char_start, properties.char_end), (59752, 59985));
    assert!(properties.text.starts_with("ITEM 2. PROPERTIES.\n"));
    assert_eq!(properties.title, "PROPERTIES.");
}

/// Iron Mountain's exhibit index ("Exhibit" / "Item" over "2.1", read as Item 2 titled "1",
/// and over "4.10" a page on): rule 5 cuts the heading's span at the dropped 4.10, in 10-Ks and
/// 10-Qs only.
#[test]
fn rule_22_headings_end_an_exhibit_index_headings_span() {
    let text = [
        "Item 1B. Unresolved Staff Comments",
        "Item 2. Properties",
        "Item 3. Legal Proceedings",
        "Item 15. Exhibits",
        "Item 1B. Unresolved Staff Comments.",
        "None.",
        "Item 2. Properties.",
        &"We lease offices. ".repeat(20),
        "Item 3. Legal Proceedings.",
        &"None. ".repeat(10),
        "Item 15. Exhibits and Financial Statements.",
        &"Statements. ".repeat(10),
        "INDEX TO EXHIBITS",
        "Exhibit",
        "Item",
        "2.1",
        &"Scheme Implementation Deed. ".repeat(5),
        "Exhibit",
        "Item",
        "4.10",
        &"Senior Indenture. ".repeat(40),
    ]
    .join("\n");
    let at = |s: &str| text.find(s).unwrap(); // ASCII: bytes are characters
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1B", at("Item 1B. Unresolved Staff Comments.")),
        ("2", at("Item 2. Properties.")),
        ("3", at("Item 3. Legal Proceedings.")),
        ("15", at("Item 15. Exhibits and")),
    ];
    assert_eq!(starts(&sections), want);
    assert_eq!(sections[3].char_end, text.len());
    assert!(sections[3].text.contains("\nItem\n4.10\n"));
    let sections = find_sections(&text, "20-F").unwrap();
    assert_eq!(section(&sections, "2").char_start, at("Item\n2.1"));
}

/// RBI's "Item 9B. Other Information" reports "Item 5.02." at once: titled as 9B, its span still
/// runs to Item 10 and beats the cross-reference's ("Item 9B of this report").
#[test]
fn rule_22_headings_leave_a_titled_headings_span_alone() {
    let text = [
        "Item 9A. Controls and Procedures",
        &"Controls. ".repeat(20),
        "Item 9B of this report describes our director's departure.",
        &"Controls. ".repeat(30),
        "Item 9B. Other Information",
        "Item 5.02. Departure of Directors",
        &"Our director resigned. ".repeat(30),
        "Item 10. Directors",
        &"Board. ".repeat(20),
    ]
    .join("\n");
    let at = |s: &str| text.find(s).unwrap(); // ASCII: bytes are characters
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("9A", 0),
        ("9B", at("Item 9B. Other")),
        ("10", at("Item 10.")),
    ];
    assert_eq!(starts(&sections), want);
    assert!(sections[1].text.contains("Item 5.02. Departure"));
    assert!(sections[0].text.contains("Item 9B of"));
}

#[test]
fn rule_17_drops_a_part_i_heading_only_within_50_characters() {
    let near: &[&str] = &["PART I", "Item 1 Financial Statements"];
    let far: &[&str] = &[
        "PART I",
        "Balance sheets of the company and its subsidiaries follow.",
        "Item 1 Financial Statements",
    ];
    let tail = "Balance sheet. ".repeat(40);
    for (lines, is_near) in [(near, true), (far, false)] {
        let head = [
            "PART I",
            "Item 1. Business",
            &"We sell. ".repeat(20),
            "PART II",
            "Item 8. Financial Statements",
            &"See below. ".repeat(20),
        ]
        .join("\n");
        let text = format!("{head}\n{}\n{tail}", lines.join("\n"));
        let sections = find_sections(&text, "10-K").unwrap();
        assert_eq!(keys(&sections), ["1", "8"]);
        // a Part I heading more than 50 characters before the dropped Item 1 stays, and ends Item 8
        let statements = &section(&sections, "8").text;
        assert_eq!(statements.contains("Balance sheet."), is_near);
    }
    // only in a 10-K: a 10-Q's Item 1 is its statements
    let text = format!("PART I\nItem 1 Financial Statements\n{tail}");
    assert_eq!(keys(&find_sections(&text, "10-Q").unwrap()), ["I-1"]);
}

#[test]
fn hidden_inline_xbrl_header_is_dropped() {
    let raw = b"<html><body><div style='display: none'><ix:header>Item 1. Hidden</ix:header></div>\
                <p>Visible</p></body></html>";
    assert_eq!(html_to_text(raw).unwrap(), "Visible");
}

#[test]
fn cross_reference_does_not_steal_section() {
    let text = [
        "Item 1. Business",
        "Item 7. MD&A", // table of contents
        "Item 1. Business",
        &"We make chips. ".repeat(20),
        "Item 7 of this report discusses results.", // line-leading cross-reference
        &"More business text. ".repeat(5),
        "Item 7. MD&A",
        &"Revenue grew. ".repeat(50),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert!(
        section(&sections, "7")
            .text
            .starts_with("Item 7. MD&A\nRevenue grew.")
    );
}

#[test]
fn title_on_next_line() {
    let text = format!("Item 1A.\nRisk Factors\n{}", "Risky. ".repeat(10));
    assert_eq!(
        find_sections(&text, "10-K").unwrap()[0].title,
        "Risk Factors"
    );
}

#[test]
fn running_page_headers_are_ignored() {
    let page = "PART II\nItem 7\n";
    let text = [
        "PART I",
        "Item 1. Business",
        "PART II",
        "Item 7. MD&A", // table of contents
        "PART I",
        "Item 1. Business",
        &"We make chips. ".repeat(20),
        "PART II",
        "Item 7. MD&A",
        &"Page one. ".repeat(30),
        &(page.to_string() + &"Page two. ".repeat(30)),
        &(page.to_string() + &"Page three. ".repeat(30)),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let mdna = section(&sections, "7");
    assert!(mdna.text.contains("Page one.") && mdna.text.contains("Page three."));
}

#[test]
fn ten_q_body_without_part_one_heading() {
    let text = [
        "Part I",
        "Item 1.",
        "Item 2.",
        "Part II",
        "Item 1A.",
        "Item 2.", // table of contents
        "Item 2. Management's Discussion",
        &"Revenue grew. ".repeat(30), // body: no "Part I"
        "PART II",
        "Item 1A. Risk Factors",
        &"Risky. ".repeat(30),
    ]
    .join("\n");
    assert_eq!(
        keys(&find_sections(&text, "10-Q").unwrap()),
        ["I-2", "II-1A"]
    );
}

fn mdna_10k(body_lines: &[&str]) -> String {
    let mut lines = vec![
        "Part II",
        "Item 7. Management’s Discussion and Analysis of Financial Condition",
        "Item 8. Financial Statements",
        "Part II",
        "Item 7. Management’s Discussion and Analysis of Financial Condition",
        "Reference is made to Management’s discussion and analysis in the Financial Section.",
        "Item 8. Financial Statements",
        "See the Financial Section.",
        "FINANCIAL SECTION",
        "Management’s discussion and analysis",
    ];
    lines.extend(body_lines);
    lines.join("\n")
}

#[test]
fn mdna_incorporated_by_reference_is_found() {
    let text = mdna_10k(&[
        "Management’s report on internal control over financial reporting", // contents
        "Management’s discussion and analysis",
        "Revenue grew on strong demand.",
        "Management’s discussion and analysis",
        "Liquidity remained strong.",
        "Report of Independent Registered Public Accounting Firm",
        "We have audited ...",
    ]);
    let sections = find_sections(&text, "10-K").unwrap();
    let mdna = section(&sections, "7");
    assert!(
        mdna.text
            .starts_with("Management’s discussion and analysis\nRevenue grew")
    );
    assert!(mdna.text.ends_with("Liquidity remained strong."));
    assert_eq!(
        chars(&text, mdna.char_start, mdna.char_end).trim(),
        mdna.text
    );
    assert!(mdna.title.starts_with("Management’s Discussion"));
}

#[test]
fn mdna_needs_a_run_of_headings() {
    let text = mdna_10k(&[
        "Revenue grew.",
        "Report of Independent Registered Public Accounting Firm",
        "We audited.",
    ]);
    let sections = find_sections(&text, "10-K").unwrap();
    // one MD&A line is not enough: Item 7 unchanged
    assert!(section(&sections, "7").text.starts_with("Item 7."));
}

/// Rule 7 (sections.py's _mdna_contents_10k): a 10-K whose contents list Item 7's title on its own
/// line (Deere's shape), Item 7 a reference to the MD&A that follows Item 8.
fn mdna_contents_10k(body_lines: &[&str]) -> String {
    let business = "We make chips. ".repeat(30);
    let mut lines = vec![
        "PART I",
        "Item 1. Business 3",
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 30",
        "PART I",
        "Item 1. Business",
        &business,
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
        "See the information under the caption “Management’s Discussion and Analysis.”",
        "Item 8. Financial Statements",
        "See the Financial Section.",
    ];
    lines.extend(body_lines);
    lines.join("\n")
}

/// Rule 7 (sections.py's test_rule_7_reads_no_mdna_line_of_the_contents): version 11 counted the
/// contents' line among the MD&A lines; with Item 7's own title line it made a stretch of two.
#[test]
fn rule_7_reads_no_mdna_line_of_the_contents() {
    let revenue = "Revenue grew. ".repeat(30);
    let text = mdna_contents_10k(&[&revenue]);
    let sections = find_sections(&text, "10-K").unwrap();
    // one MD&A line: Item 7 its own
    let mdna = section(&sections, "7");
    assert!(mdna.text.starts_with("Item 7.\nManagement’s Discussion"));
    assert_eq!(
        mdna.char_end,
        at(&text, "Item 8. Financial Statements\nSee")
    );
    // Item 7's own lines still count (Citigroup's MD&A starts at its own Item 7 title line)
    let grew = "Revenue grew. ".repeat(100);
    let liquidity = "Liquidity. ".repeat(100);
    let text = mdna_contents_10k(&[
        "Management’s discussion and analysis",
        &grew,
        "Management’s discussion and analysis",
        &liquidity,
        "Report of Independent Registered Public Accounting Firm",
        "We audited.",
    ]);
    let sections = find_sections(&text, "10-K").unwrap();
    let mdna = section(&sections, "7");
    let title = "Management’s Discussion and Analysis of Financial Condition and Results of \
                 Operations\nSee";
    assert_eq!(mdna.char_start, at(&text, title));
    assert!(mdna.text.ends_with("Liquidity."));
}

/// Rule 7 (sections.py's test_rule_7_a_contents_line_counts_where_the_body_has_one): the
/// contents' MD&A line and the annual report's make the stretch; Item 7, stopped by its titled
/// reference "Item 7A", starts at the annual report's, the first outside the contents.
#[test]
fn rule_7_a_contents_line_counts_where_the_body_has_one() {
    let chips = "We make chips. ".repeat(30);
    let grew = "Revenue grew. ".repeat(150);
    let text = [
        "PART I",
        "Item 1. Business 3",
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 30",
        "PART I",
        "Item 1. Business",
        &chips,
        "PART II",
        "Item 7. Management’s Discussion and Analysis of Financial Condition and Results of \
         Operations",
        "The information under “Management’s Discussion and Analysis” in our Annual Report is \
         incorporated by reference.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
        "See page 40.",
        "Item 8. Financial Statements",
        "See the Annual Report.",
        "ANNUAL REPORT",
        "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
        &grew,
        "Report of Independent Registered Public Accounting Firm",
        "We audited.",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let mdna = sections.iter().find(|s| s.key == "7").unwrap();
    let want = (
        at(&text, "MANAGEMENT’S DISCUSSION AND ANALYSIS OF"),
        at(&text, "Report of Independent"),
    );
    assert_eq!((mdna.char_start, mdna.char_end), want);
}

/// Rule 7 (sections.py's test_rule_7_without_contents_reads_every_mdna_line): Intel's 10-K lists
/// its own sections, no Item, before its MD&A; rule 3 reads no contents, so every line counts.
#[test]
fn rule_7_without_contents_reads_every_mdna_line() {
    let revenue = "Revenue grew. ".repeat(30);
    let text = [
        "Contents",
        "Management’s Discussion and Analysis",
        "Results 14",
        "Management’s Discussion and Analysis",
        &revenue,
        "Report of Independent Registered Public Accounting Firm",
        "We audited.",
        "PART II",
        "Item 7. Management’s Discussion and Analysis",
        "Pages 13-27",
        "Item 8. Financial Statements",
        "Pages 60-90",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert_eq!(section(&sections, "7").char_start, "Contents\n".len());
}

#[test]
fn exhibit() {
    let raw =
        b"<html><body><p>NVIDIA Announces Results</p><p>Revenue of $46.7 billion</p></body></html>";
    let s = exhibit_section("EX-99.1", None, raw).unwrap();
    assert_eq!(
        (s.key.as_str(), s.item.as_str(), s.title.as_str(), s.part),
        ("EX-99.1", "99.1", "Exhibit 99.1", None)
    );
    assert_eq!(s.text, "NVIDIA Announces Results\nRevenue of $46.7 billion");
    assert_eq!((s.char_start, s.char_end), (0, s.text.len()));
}

#[test]
fn edgar_envelope_and_title_are_dropped() {
    let raw = b"<DOCUMENT>\n<TYPE>EX-99.1\n<SEQUENCE>2\n<FILENAME>pr.htm\n<DESCRIPTION>EX-99.1\n\
                <TEXT>\n<HTML><HEAD><TITLE>pr</TITLE></HEAD><BODY><P>Results</P></BODY></HTML>\n\
                </TEXT>\n</DOCUMENT>";
    assert_eq!(html_to_text(raw).unwrap(), "Results");
}

// rule 9: filings whose items are titled but not numbered (real Q3 2026 10-Qs)

fn titled(name: &str) -> (String, Vec<Section>) {
    let path = Path::new(env!("CARGO_MANIFEST_DIR"))
        .join(format!("../parser/tests/fixtures/{name}-10-Q.htm.gz"));
    let mut raw = Vec::new();
    flate2::read::GzDecoder::new(std::fs::File::open(path).unwrap())
        .read_to_end(&mut raw)
        .unwrap();
    (html_to_text(&raw).unwrap(), parse(&raw, "10-Q").unwrap())
}

fn check_offsets(text: &str, sections: &[Section]) {
    for s in sections {
        assert_eq!(chars(text, s.char_start, s.char_end).trim(), s.text);
    }
}

#[test]
fn titles_with_part_headings() {
    // Molina: "PART I—FINANCIAL INFORMATION", then "RISK FACTORS"; no Item 1 or 6 title
    let (text, sections) = titled("moh");
    assert_eq!(
        keys(&sections),
        ["I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-5"]
    );
    let mdna = section(&sections, "I-2");
    assert!(
        mdna.title
            .starts_with("MANAGEMENT’S DISCUSSION AND ANALYSIS")
    );
    assert_eq!(mdna.part.as_deref(), Some("I"));
    assert!(mdna.text.chars().count() > 50_000);
    assert!(
        section(&sections, "II-1A")
            .text
            .starts_with("RISK FACTORS\nCertain risks may have a material adverse")
    );
    // the "Legal Proceedings" note in Part I's financial statements is not Part II, Item 1
    assert!(
        section(&sections, "II-1")
            .text
            .starts_with("LEGAL PROCEEDINGS\nFor information regarding legal")
    );
    check_offsets(&text, &sections);
}

#[test]
fn titles_without_part_headings() {
    // Edison: titles only, in the body and in a table of contents with "Part I, Item 2" lines
    let (text, sections) = titled("eix");
    assert_eq!(
        keys(&sections),
        ["I-2", "I-3", "I-1", "I-4", "II-1", "II-2", "II-5", "II-6"]
    );
    let mdna = section(&sections, "I-2");
    assert!(mdna.text.starts_with(
        "MANAGEMENT'S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF \
         OPERATIONS\nMANAGEMENT OVERVIEW\nHighlights"
    ));
    assert!(mdna.text.chars().count() > 50_000);
    check_offsets(&text, &sections);
}

#[test]
fn titles_with_cross_reference_index() {
    // TriNet: index lines "Part I, Item 2. 7" are not Part headings; running page headers
    let (text, sections) = titled("tnet");
    assert_eq!(
        keys(&sections),
        [
            "I-2", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-3", "II-4", "II-5", "II-6"
        ]
    );
    assert!(section(&sections, "I-2").text.starts_with(
        "Management’s Discussion and Analysis of Financial Condition and Results of \
         Operations\nExecutive Summary"
    ));
    assert!(
        section(&sections, "II-1A")
            .text
            .starts_with("Risk Factors\nThere have been no material changes")
    );
    check_offsets(&text, &sections);
}

#[test]
fn titles_ignored_when_items_are_numbered() {
    let text = [
        "Item 1A. Risk Factors",
        &"Risky. ".repeat(30),
        "LEGAL PROCEEDINGS",
        &"None. ".repeat(30),
    ]
    .join("\n");
    assert_eq!(keys(&find_sections(&text, "10-K").unwrap()), ["1A"]);
    // rule 9 is for 10-K and 10-Q only
    assert!(find_sections(&text.replace("Item 1A. ", ""), "8-K").is_err());
}

#[test]
fn title_core_and_part() {
    let text = [
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
        "Part II, Item 2. 7", // contents; a cross-reference, not a Part heading
        "PART I",
        "Management's Discussion and Analysis of Results of Operations and Financial Condition \
         (MD&A):",
        &"Revenue grew. ".repeat(30),
        "Legal proceedings", // Part II title inside Part I: skipped
        &"More revenue. ".repeat(30),
        "PART II",
        "Risk Factors.",
        &"Risky. ".repeat(30),
        "RISK FACTORS", // repeat of the current section: running header
        &"Still risky. ".repeat(30),
        "Exhibits (a list of more than twenty characters)", // not a title
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let got: Vec<(&str, Option<&str>)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.part.as_deref()))
        .collect();
    assert_eq!(got, [("I-2", Some("I")), ("II-1A", Some("II"))]);
    assert!(sections[0].text.contains("More revenue."));
    assert!(sections[1].text.contains("Still risky."));
    assert!(sections[0].title.ends_with("(MD&A):"));
}

#[test]
fn titles_10k() {
    let text = [
        "BUSINESS",
        &"We make chips. ".repeat(30),
        "ITEM-LESS RISK FACTORS",
        "Risk factors",
        &"Risky. ".repeat(30),
        "Form 10-K Summary",
        "None.",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let got: Vec<(&str, Option<&str>)> = sections
        .iter()
        .map(|s| (s.key.as_str(), s.part.as_deref()))
        .collect();
    assert_eq!(
        got,
        [("1", Some("I")), ("1A", Some("I")), ("16", Some("IV"))]
    );
}

#[test]
fn no_titles_keeps_previous_result() {
    assert!(
        find_sections("PART I\nNothing numbered or titled here.", "10-Q")
            .unwrap()
            .is_empty()
    );
    assert!(find_sections("No headings at all.", "10-Q").is_err());
}

#[test]
fn rule_10_leading_punctuation_and_quotes() {
    let body = "Text. ".repeat(20);
    let text = [
        "Item 2.02, \"Results of Operations and Financial Condition\"",
        &body,
        "Item 7.01 \u{2011} \u{2002}Regulation FD Disclosure",
        &body,
        "Item 8.01\u{200e} Other Events.",
        &body,
        "Item 9.01 , \u{201c}Financial Statements and Exhibits.\u{201d} and more",
        &body,
    ]
    .join("\n");
    let s = find_sections(&text, "8-K").unwrap();
    assert_eq!(
        section(&s, "2.02").title,
        "Results of Operations and Financial Condition"
    );
    assert_eq!(section(&s, "7.01").title, "Regulation FD Disclosure");
    assert_eq!(section(&s, "8.01").title, "Other Events.");
    assert_eq!(
        section(&s, "9.01").title,
        "Financial Statements and Exhibits."
    );
    let text = [
        "Item 1. | Business",
        &body,
        "Item 1A. \u{201c}Risk",
        &body,
        "Item 6. [Reserved]",
        &body,
        "Item 9A. \u{2026}..CONTROLS AND PROCEDURES\u{2026}..",
        &body,
        "Item 9B. ,",
        &body,
    ]
    .join("\n");
    let s = find_sections(&text, "10-K").unwrap();
    assert_eq!(section(&s, "1").title, "Business");
    assert_eq!(section(&s, "1A").title, "Risk");
    assert_eq!(section(&s, "6").title, "[Reserved]");
    assert_eq!(section(&s, "9A").title, "CONTROLS AND PROCEDURES");
    assert_eq!(section(&s, "9B").title, "");
}

#[test]
fn rule_10_cross_reference_title_is_the_quoted_one() {
    let heading = "Item 7, \u{201c}Management\u{2019}s Discussion and Analysis of Financial \
                   Condition and Results of Operations,\u{201d}";
    let text = format!("{heading}\n{}", "Report. ".repeat(30));
    let s = find_sections(&text, "10-K").unwrap();
    let mdna = "Management\u{2019}s Discussion and Analysis of Financial Condition and Results \
                of Operations";
    assert_eq!(section(&s, "7").title, mdna);
}

/// Rule 24 (sections.py's test_rule_24_a_quoted_title_read_on_in_lower_case_is_a_sentence):
/// Deckers' 10-K, whose cross-reference version 11 kept by rule 5 (the longer span).
#[test]
fn rule_24_a_quoted_title_read_on_in_lower_case_is_a_sentence() {
    let refer = "The following discussion should be read together with our financial statements. \
                 For 2024, refer to Part II,";
    let quoted = "Item 7, “Management’s Discussion and Analysis of Financial Condition and \
                  Results of Operations,” of our Annual";
    let revenue = "Revenue grew. ".repeat(30);
    let rates = "Rates. ".repeat(30);
    let text = [
        "ITEM 7. MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL",
        "CONDITION AND RESULTS OF OPERATIONS",
        refer,
        quoted,
        "Report on Form 10-K for the fiscal year ended March 31, 2025.",
        &revenue,
        "ITEM 7A. QUANTITATIVE AND QUALITATIVE DISCLOSURES ABOUT MARKET RISK",
        &rates,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [("7", 0), ("7A", at(&text, "ITEM 7A"))];
    assert_eq!(starts(&sections), want);
    let title = "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF \
                 OPERATIONS";
    assert_eq!(sections[0].title, title);
}

/// Rule 24 (sections.py's test_rule_24_a_sentence_wrapped_onto_an_item_line_is_no_heading):
/// Geron's shape, "... in Part I," / "Item 1A of this Report." inside Item 1.
#[test]
fn rule_24_a_sentence_wrapped_onto_an_item_line_is_no_heading() {
    let drugs = "We develop drugs. ".repeat(20);
    let sell = "We sell drugs. ".repeat(60);
    let risky = "Risky. ".repeat(30);
    let offices = "We lease offices. ".repeat(20);
    let text = [
        "Item 1. Business",
        &drugs,
        "Our risks are described in Part I,",
        "Item 1A of this Report. Our approval may be delayed.",
        &sell,
        "Item 1A. Risk Factors",
        &risky,
        "Item 1B. none.",
        "Item 2. Properties",
        &offices,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1", 0),
        ("1A", at(&text, "Item 1A. Risk")),
        ("1B", at(&text, "Item 1B.")),
        ("2", at(&text, "Item 2.")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 24 (sections.py's test_rule_24_a_part_line_over_a_cross_reference_is_none): Popular's
/// "Refer to" / "Part II," / "Item 5," / "“Market for" ... inside Item 1; First BanCorp's, where
/// the Part heading wraps too ("Part" / "II,").
#[test]
fn rule_24_a_part_line_over_a_cross_reference_is_none() {
    let popular = [
        "Refer to",
        "Part II,",
        "Item 5,",
        "“Market for",
        "Registrant’s Common",
        "Equity” for further information.",
    ];
    let first_bancorp = [
        "Refer",
        "to",
        "Part",
        "II,",
        "Item",
        "5,",
        "“Market for Registrant’s Common Equity” of this",
        "Form 10-K for further information.",
    ];
    let bank = "We are a bank. ".repeat(30);
    let lend = "We lend. ".repeat(30);
    let risky = "Risky. ".repeat(30);
    let stock = "Our stock trades. ".repeat(20);
    for refer in [&popular[..], &first_bancorp[..]] {
        let mut lines = vec![
            "PART I",
            "Item 1. Business 3",
            "Item 1A. Risk Factors 9",
            "PART II",
            "Item 5. Market 20",
            "PART I",
            "Item 1. Business",
            &bank,
        ];
        lines.extend_from_slice(refer);
        lines.extend_from_slice(&[
            lend.as_str(),
            "Item 1A. Risk Factors",
            &risky,
            "PART II",
            "Item 5. Market for Registrant’s Common Equity",
            &stock,
        ]);
        let text = lines.join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let want = [
            ("1", at(&text, "Item 1. Business\n")),
            ("1A", at(&text, "Item 1A. Risk Factors\n")),
            ("5", at(&text, "Item 5. Market for")),
        ];
        assert_eq!(starts(&sections), want, "{}", refer[0]);
        // the Part line no longer ends Item 1
        assert_eq!(sections[0].char_end, sections[1].char_start);
    }
}

/// Rule 24 (sections.py's test_rule_24_capital_city_statements_keep_item_1): Capital City Bank
/// Group's 10-Qs; reading only "Item 1A Risk Factors" as a sentence left "Part I," / "Item 1." /
/// "“Business”; (b)" as I-1, and rule 4 took the statements' own "Item 1." for its running header.
#[test]
fn rule_24_capital_city_statements_keep_item_1() {
    let sheet = "Balance sheet. ".repeat(40);
    let grew = "Revenue grew. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion 30",
        "PART II",
        "Item 1A. Risk Factors 40",
        "Item 6. Exhibits 41",
        "FORWARD-LOOKING STATEMENTS",
        "See the following sections of our Annual Report:",
        "(a) “Introductory Note” in",
        "Part I,",
        "Item 1.",
        "“Business”; (b)",
        "“Risk Factors” in Part I,",
        "Item 1A, as",
        "updated in our quarterly reports; and (c)",
        "Part II, Item 7, as well as:",
        "our ability to grow.",
        "Other factors besides those listed in",
        "Item 1A Risk Factors",
        "or discussed in this Form 10-Q also could affect us.",
        "PART",
        "I.",
        "FINANCIAL INFORMATION",
        "Item 1.",
        "CAPITAL CITY BANK",
        &sheet,
        "Item 2. Management’s Discussion and Analysis",
        &grew,
        "PART II",
        "Item 1A. Risk Factors",
        "None.",
        "Item 6. Exhibits",
        "31.1",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let found = starts(&sections);
    let start_of = |key: &str| found.iter().find(|(k, _)| *k == key).map(|&(_, p)| p);
    assert_eq!(start_of("I-1"), Some(at(&text, "Item 1.\nCAPITAL")));
    let mdna = at(&text, "Item 2. Management’s Discussion and");
    assert_eq!(start_of("I-2"), Some(mdna));
    // "Item 1A, as" right after the kept "Item 1." stays, as in version 11: a sentence's text never
    // joins one of rule 24's kept headings
    assert_eq!(start_of("I-1A"), Some(at(&text, "Item 1A, as")));
}

/// Rule 24 (sections.py's test_rule_24_a_heading_line_before_is_no_sentence): Madison's 10-Q/A,
/// "part" / "I – financial information" / "Item" / "1. Financial Statements." / "interim": the
/// line before the Item heading is a heading's.
#[test]
fn rule_24_a_heading_line_before_is_no_sentence() {
    let assets = "Assets. ".repeat(40);
    let grew = "Revenue grew. ".repeat(30);
    let text = [
        "part",
        "I – financial information",
        "Item",
        "1. Financial Statements.",
        "interim",
        "Consolidated Balance Sheets",
        &assets,
        "Item",
        "2. Management’s Discussion and Analysis",
        &grew,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-1", at(&text, "Item\n1.")),
        ("I-2", at(&text, "Item\n2.")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 3 (sections.py's test_rule_3_a_sentence_still_repeats_a_key): Saker's "Item 2 contains
/// forward-looking statements ..." is rule 3's first repeat, as in version 11.
#[test]
fn rule_3_a_sentence_still_repeats_a_key() {
    let assets = "Assets. ".repeat(40);
    let grew = "Revenue grew. ".repeat(40);
    let text = [
        "Index",
        "PART I - FINANCIAL INFORMATION",
        "ITEM 1. FINANCIAL STATEMENTS",
        "Balance Sheets",
        "1",
        "ITEM 2. MANAGEMENT’S DISCUSSION AND ANALYSIS 7",
        "PART II - OTHER INFORMATION",
        "ITEM 6. EXHIBITS 12",
        "BALANCE SHEETS",
        &assets,
        "Item 2 - Management’s Discussion and Analysis of Financial",
        "Condition and Results",
        "Item 2 contains forward-looking statements that involve risks.",
        &grew,
        "Item 3 – Quantitative and Qualitative Disclosures about",
        "Market Risk",
        "None.",
        "PART II – OTHER INFORMATION",
        "Item 6. Exhibits",
        "31.1",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-2", at(&text, "Item 2 contains")),
        ("I-3", at(&text, "Item 3 –")),
        ("II-6", at(&text, "Item 6. Exhibits\n31.1")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 24 (sections.py's test_rule_24_with_no_item_left_every_sentence_stays): a 10-Q whose only
/// Item heading is a sentence with a key no 10-Q has.
#[test]
fn rule_24_with_no_item_left_every_sentence_stays() {
    let words = "Words. ".repeat(40);
    let text = [
        "Quarterly report",
        "Our risks are described in Part I,",
        "Item 1A of our Annual Report on Form 10-K for 2016.",
        &words,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(starts(&sections), [("I-1A", at(&text, "Item 1A of"))]);
}

/// A 10-K whose contents set Item 7's title on its own line, Item 7 a reference with its own
/// title line and the lines `seven_a` after it, then Item 8, titled and a reference
/// (sections.py's `_mdna_7a_10k`).
fn mdna_7a_10k(seven_a: &[&str]) -> String {
    let power = "We make power. ".repeat(30);
    let balance = "Balance sheet. ".repeat(30);
    let mut lines = vec![
        "PART I",
        "Item 1. Business 3",
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 50",
        "PART I",
        "Item 1. Business",
        &power,
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
        "The registrant’s discussion and analysis follows.",
    ];
    lines.extend(seven_a);
    lines.extend([
        "Item 8. Financial Statements and Supplementary Data",
        "See page F-1.",
        &balance,
    ]);
    lines.join("\n")
}

/// Rule 7 (sections.py's test_rule_7_an_item_7_whose_mdna_follows_it_runs_to_a_stop): Southern
/// Company's shape, its MD&A under "Item 7A", no stop: Item 7 runs from its start to Item 8, the
/// first stop; with the section after Item 7 a stop, Item 7 is its own.
#[test]
fn rule_7_an_item_7_whose_mdna_follows_it_runs_to_a_stop() {
    let revenue = "Revenue grew. ".repeat(200);
    let market = "Item 7A. Quantitative and Qualitative Disclosures About Market Risk";
    let text = mdna_7a_10k(&[
        market,
        "See Management’s Discussion and Analysis – Market Price Risk herein.",
        &revenue,
    ]);
    let sections = find_sections(&text, "10-K").unwrap();
    let seven = section(&sections, "7");
    let title = "Item 7.\nManagement’s Discussion and Analysis of Financial Condition and Results \
                 of Operations\nThe";
    assert_eq!(seven.char_start, at(&text, title));
    assert_eq!(
        seven.char_end,
        at(&text, "Item 8. Financial Statements and")
    );
    let seven_a = section(&sections, "7A");
    assert_eq!(seven_a.char_start, at(&text, &format!("{market}\nSee")));
    // the section after Item 7 a stop (a reference titled for its item): its MD&A is elsewhere
    let text = mdna_7a_10k(&[market, "Not applicable."]);
    let sections = find_sections(&text, "10-K").unwrap();
    let seven = section(&sections, "7");
    assert_eq!(seven.char_end, at(&text, &format!("{market}\nNot")));
}

/// Rule 7 (sections.py's test_rule_7_an_mdna_after_a_section_no_stop_keeps_item_7s_start):
/// Lifetime Brands' shape, the MD&A after an "Item 7A" that is no stop: Item 7 starts at its own
/// start and ends at the stretch's end.
#[test]
fn rule_7_an_mdna_after_a_section_no_stop_keeps_item_7s_start() {
    let knives = "We make knives. ".repeat(30);
    let revenue = "Revenue grew. ".repeat(150);
    let balance = "Balance sheet. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Business 3",
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Financial Condition and Results of Operations 20",
        "Item 8. Financial Statements 50",
        "PART I",
        "Item 1. Business",
        &knives,
        "PART II",
        "Item 7. Management’s Discussion and Analysis of Financial Condition and Results of \
         Operations",
        "The discussion and analysis follows below.",
        "Item 7A. Market risk",
        "The Company undertakes no hedging.",
        "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
        &revenue,
        "Report of Independent Registered Public Accounting Firm",
        "We audited.",
        "Item 8. Financial Statements",
        &balance,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let seven = section(&sections, "7");
    assert_eq!(seven.char_start, at(&text, "Item 7. Management’s"));
    assert_eq!(seven.char_end, at(&text, "Report of Independent"));
}

/// Rule 7 (sections.py's test_rule_7_an_mdna_under_a_reference_long_keeps_item_7): FedEx's shape,
/// the one MD&A line outside the contents in its financial section's own table of contents, an
/// end line a few lines on: Item 7 keeps its own reference.
#[test]
fn rule_7_an_mdna_under_a_reference_long_keeps_item_7() {
    let parcels = "We ship parcels. ".repeat(30);
    let revenue = "Revenue grew. ".repeat(100);
    let text = [
        "PART I",
        "Item 1. Business 3",
        "PART II",
        "Item 7.",
        "Management’s Discussion and Analysis of Results of Operations and Financial Condition 31",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk 31",
        "Item 8. Financial Statements 32",
        "PART I",
        "Item 1. Business",
        &parcels,
        "PART II",
        "Item 7. Management’s Discussion and Analysis of Results of Operations and Financial \
         Condition",
        "The information required is in the Financial Section.",
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
        "The information required is in the Financial Section.",
        "Item 8. Financial Statements and Supplementary Data",
        "The information required is in the Financial Section.",
        "FINANCIAL SECTION TABLE OF CONTENTS",
        "Management’s Discussion and Analysis of Results of Operations and Financial Condition",
        "Overview 33",
        "Management’s Report on Internal Control over Financial Reporting 101",
        &revenue,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let seven = section(&sections, "7");
    assert_eq!(seven.char_start, at(&text, "Item 7. Management’s"));
    assert_eq!(
        seven.char_end,
        at(
            &text,
            "Item 7A. Quantitative and Qualitative Disclosures About Market Risk\nThe"
        )
    );
}

/// Rule 7 (sections.py's test_rule_7_no_line_before_item_7_nor_its_own_when_stopped): a line
/// before Item 7 is another item's cross-reference; with Item 7 stopped its own lines are its
/// reference. Both leave Item 7 its own.
#[test]
fn rule_7_no_line_before_item_7_nor_its_own_when_stopped() {
    fn ten_k(item_1: &str, seven: &[&str]) -> String {
        let lend = "We lend. ".repeat(30);
        let balance = "Balance sheet. ".repeat(200);
        let head = [
            "PART I",
            "Item 1. Business 3",
            "PART II",
            "Item 7.",
            "Management’s Discussion and Analysis of Financial Condition and Results of Operations \
             20",
            "Item 8. Financial Statements 30",
            "PART I",
            "Item 1. Business",
            &lend,
            item_1,
            &lend,
            "PART II",
        ];
        let tail = [
            "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
            "Not required for smaller reporting companies.",
            "Item 8. Financial Statements",
            "See the Annual Report.",
            &balance,
            "Report of Independent Registered Public Accounting Firm",
            "We audited.",
        ];
        [&head[..], seven, &tail[..]].concat().join("\n")
    }
    let before = ten_k(
        "Management’s Discussion and Analysis section of our Annual Report, which is part of the \
         material",
        &[
            "Item 7. Management’s Discussion and Analysis of Financial Condition and Results of \
             Operations",
            "Incorporated by reference to the Annual Report.",
        ],
    );
    let own = ten_k(
        "We borrow.",
        &[
            "ITEM 7.",
            "MANAGEMENT’S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS OF OPERATIONS",
            "Management’s Discussion and Analysis of Financial Condition and Results of Operations",
            "3-14",
        ],
    );
    for (text, heading) in [
        (&before, "Item 7. Management’s"),
        (&own, "ITEM 7.\nMANAGEMENT"),
    ] {
        let sections = find_sections(text, "10-K").unwrap();
        let seven = section(&sections, "7");
        assert_eq!(seven.char_start, at(text, heading));
        assert_eq!(seven.char_end, section(&sections, "7A").char_start);
    }
}

/// Rule 3 (sections.py's test_rule_3_no_contents_an_untitled_heading_before_leaves_the_body):
/// InnSuites' shape, "Item 7A" / "GENERAL" over its MD&A before the first sentence, no contents:
/// left out, 7A is "Item 7A. Quantitative ...".
#[test]
fn rule_3_no_contents_an_untitled_heading_before_leaves_the_body() {
    let hotels = "We own hotels. ".repeat(30);
    let revenue = "Revenue grew. ".repeat(30);
    let rooms = "Rooms. ".repeat(30);
    let balance = "Balance sheet. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Business",
        &hotels,
        "PART II",
        "Item 7. Management’s Discussion and Analysis",
        "Overview.",
        "Item 7A",
        "GENERAL",
        &revenue,
        "SEASONALITY",
        "See",
        "Item 1 for related discussion of seasonality.",
        &rooms,
        "Item 7A. Quantitative and Qualitative Disclosures About Market Risk",
        "Not applicable.",
        "Item 8. Financial Statements",
        &balance,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1", at(&text, "Item 1. Business")),
        ("7", at(&text, "Item 7.")),
        ("7A", at(&text, "Item 7A. Quantitative")),
        ("8", at(&text, "Item 8.")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 24 (sections.py's test_rule_24_a_10q_item_of_another_part_keeps_the_sentences): First
/// BanCorp's shape, Part I's MD&A heading read as II-2: not titled for Part II's item 2 while
/// "Item 2. Unregistered Sales" is, it keeps II-2's sentences, as version 11 did.
#[test]
fn rule_24_a_10q_item_of_another_part_keeps_the_sentences() {
    let assets = "Assets. ".repeat(40);
    let revenue = "Revenue grew. ".repeat(30);
    let risks = "Risks. ".repeat(100);
    let none = "None. ".repeat(5);
    let text = [
        "PART I",
        "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20",
        "PART II",
        "Item 1A. Risk Factors 40",
        "Item 2. Unregistered Sales of Equity Securities 41",
        "Item 6. Exhibits 42",
        "PART I",
        "Item 1. Financial Statements",
        &assets,
        "PART II",
        "Item 2. Management’s Discussion and Analysis",
        &revenue,
        "Item 1A. Risk Factors",
        "Our risks are described in",
        "Item 2, “Management’s Discussion and Analysis” of our Annual Report.",
        &risks,
        "Item 2. Unregistered Sales of Equity Securities",
        &none,
        "Item 6. Exhibits",
        "31.1",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-1", at(&text, "Item 1. Financial Statements\nAssets")),
        ("II-1A", at(&text, "Item 1A. Risk Factors\nOur")),
        ("II-2", at(&text, "Item 2, “")),
        ("II-6", at(&text, "Item 6. Exhibits\n31.1")),
    ];
    assert_eq!(starts(&sections), want);
    assert!(sections[2].text.contains("Item 2. Unregistered Sales"));
}

/// Rule 24 (sections.py's test_rule_24_a_sentence_after_a_part_heading_stays): First BanCorp's
/// "Part II" / "presents ..." then "Part II," / "Item 7, ...": left out after a Part heading,
/// the sentence's text would be in no section; kept, as in version 11.
#[test]
fn rule_24_a_sentence_after_a_part_heading_stays() {
    let assets = "Assets. ".repeat(40);
    let revenue = "Revenue grew. ".repeat(30);
    let describes = "describes them. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Financial Statements",
        &assets,
        "Item 2. Management’s Discussion and Analysis",
        &revenue,
        "Our 2021 Annual Report, in",
        "Part II",
        "presents our policies, and",
        "Part II,",
        "Item 7, “Management’s Discussion and Analysis” in the 2021 Annual Report,",
        &describes,
        "PART II",
        "Item 6. Exhibits",
        "31.1",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-1", 7),
        ("I-2", at(&text, "Item 2.")),
        ("II-7", at(&text, "Item 7, “")),
        ("II-6", at(&text, "Item 6.")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 24 (sections.py's test_rule_24_a_sentence_whose_text_no_section_holds_stays): Pure
/// Cycle's shape, "Item 8 of the 2015 Annual Report) ..." after an Item 1 heading rule 5 does not
/// keep: left out, its text would be in no section; no heading of its key is kept, so it stays.
#[test]
fn rule_24_a_sentence_whose_text_no_section_holds_stays() {
    let assets = "Assets. ".repeat(5);
    let statements = "Statements. ".repeat(100);
    let revenue = "Revenue grew. ".repeat(30);
    let water = "Water. ".repeat(200);
    let text = [
        "PART I",
        "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20",
        "Item 4. Controls and Procedures 30",
        "PART I",
        "Item 1. Financial Statements",
        &assets,
        "Royalties (described in Part I,",
        "Item 8 of the 2015 Annual Report) are shown net of the royalties to the Land Board.",
        &statements,
        "Item 2. Management’s Discussion and Analysis",
        &revenue,
        "Item 1. Financial Statements (continued)",
        &water,
        "Item 4. Controls and Procedures",
        "Effective.",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-8", at(&text, "Item 8 of")),
        (
            "I-2",
            at(
                &text,
                "Item 2. Management’s Discussion and Analysis\nRevenue",
            ),
        ),
        ("I-1", at(&text, "Item 1. Financial Statements (")),
        (
            "I-4",
            at(&text, "Item 4. Controls and Procedures\nEffective"),
        ),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 5 (sections.py's test_rule_5_a_sentence_still_ends_a_span): a 10-K/A whose contents'
/// "Item 15" entry is a body heading; the sentence after it still ends its span, so Item 15 is
/// its own "Item 15(a)(3)".
#[test]
fn rule_5_a_sentence_still_ends_a_span() {
    let words = "Words. ".repeat(400);
    let things = "We sell things. ".repeat(200);
    let risky = "Risky. ".repeat(200);
    let fees = "Fees. ".repeat(100);
    let exhibits = "31.1 Certification. ".repeat(120);
    let text = [
        "EXPLANATORY NOTE",
        "This amendment amends Part III (Part III,",
        "Item 14) to update the fees billed by our auditors.",
        "PART I",
        "Item 1.",
        "Business",
        "7",
        "Item 1A.",
        "Risk Factors",
        "29",
        "PART III",
        "Item 14.",
        "Principal Accountant Fees and Services",
        "96",
        "PART IV",
        "Item 15",
        "Exhibits and Financial Statement Schedules",
        "97",
        "Signatures",
        "103",
        "FORWARD-LOOKING STATEMENTS",
        "Our results may differ, as described in Part I,",
        "Item 1A under the heading “Risk Factors.” The risks are many.",
        &words,
        "PART I",
        "Item 1.",
        "BUSINESS",
        &things,
        "Item 1A.",
        "RISK FACTORS",
        &risky,
        "PART III",
        "Item 14. PRINCIPAL ACCOUNTANT FEES AND SERVICES",
        &fees,
        "PART IV",
        "Item 15. EXHIBITS AND FINANCIAL STATEMENT SCHEDULES",
        "Item 15(a).",
        "The following documents are filed:",
        "Item 15(a)(3)",
        "Exhibits",
        &exhibits,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K/A").unwrap();
    let want = [
        ("1", at(&text, "Item 1.\nBUSINESS")),
        ("1A", at(&text, "Item 1A.\nRISK")),
        ("14", at(&text, "Item 14. PRINCIPAL")),
        ("15", at(&text, "Item 15(a)(3)")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 4 (sections.py's test_rule_4_a_sentence_left_out_still_ends_the_item_before): an MD&A
/// heading repeated on every page, a sentence after the first; left out, the sentence still ends
/// the item before for running headers and rule 5's spans, so I-2 is version 11's.
#[test]
fn rule_4_a_sentence_left_out_still_ends_the_item_before() {
    let assets = "Assets. ".repeat(300);
    let looking = "Forward-looking statements. ".repeat(20);
    let words = "Words. ".repeat(100);
    let grew = "Revenue grew. ".repeat(200);
    let fell = "Costs fell. ".repeat(100);
    let effective = "Effective. ".repeat(20);
    let text = [
        "PART I",
        "Item 1. Financial Statements 3",
        "Item 2. Management’s Discussion and Analysis 20",
        "Item 3. Quantitative and Qualitative Disclosures About Market Risk 30",
        "Item 4. Controls and Procedures 31",
        "PART I",
        "Item 1. Financial Statements",
        &assets,
        "Item",
        "2 – Management’s Discussion and Analysis",
        &looking,
        "These risks are described in Part II,",
        "Item 1A in this Form 10-Q. We have no obligation to update them.",
        &words,
        "Item",
        "2 – Management’s Discussion and Analysis",
        &grew,
        "Item",
        "2 – Management’s Discussion and Analysis",
        &fell,
        "Item",
        "3 – Quantitative and Qualitative Disclosures About Market Risk",
        "None.",
        "Item",
        "4 – Controls and Procedures",
        &effective,
    ]
    .join("\n");
    let after = text.find("Item 1A in").unwrap();
    let second = after + text[after..].find("Item\n2 –").unwrap();
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        ("I-1", at(&text, "Item 1. Financial Statements\nAssets")),
        ("I-2", text[..second].chars().count()),
        ("I-3", at(&text, "Item\n3 –")),
        ("I-4", at(&text, "Item\n4 –")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 3 (sections.py's test_rule_24_a_sentence_repeats_no_key_for_rule_3): InnSuites' "See" /
/// "Item 1 for related discussion of seasonality." inside Item 7 was the first repeat.
#[test]
fn rule_24_a_sentence_repeats_no_key_for_rule_3() {
    let hotels = "We own hotels. ".repeat(30);
    let grew = "Revenue grew. ".repeat(30);
    let rooms = "Rooms. ".repeat(30);
    let sheet = "Balance sheet. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Business",
        &hotels,
        "PART II",
        "Item 7. Management’s Discussion and Analysis",
        &grew,
        "SEASONALITY",
        "See",
        "Item 1 for related discussion of seasonality.",
        &rooms,
        "Item 8. Financial Statements",
        &sheet,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1", at(&text, "Item 1. Business")),
        ("7", at(&text, "Item 7.")),
        ("8", at(&text, "Item 8.")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 15 (sections.py's test_rule_24_a_sentence_before_the_body_is_no_contents_entry): a
/// 10-Q's "Please see Other Information in Part II," / "Item 5 of this Form 10-Q." before its
/// MD&A, with no body heading for Item 1.
#[test]
fn rule_24_a_sentence_before_the_body_is_no_contents_entry() {
    let assets = "Assets. ".repeat(40);
    let grew = "Revenue grew. ".repeat(30);
    let text = [
        "PART I",
        "Item 1. Financial Statements",
        "Condensed Consolidated Balance Sheets 3",
        "Item 2. Management’s Discussion and Analysis 20",
        "PART II",
        "Item 2. Unregistered Sales of Equity Securities 29",
        "Item 5. Other Information 30",
        "Item 6. Exhibits 31",
        "Condensed Consolidated Balance Sheets",
        &assets,
        "Please see Other Information in Part II,",
        "Item 5 of this Form 10-Q.",
        "Item 2. Management’s Discussion and Analysis",
        &grew,
        "Item 5. Other Information",
        "None.",
        "Item 6. Exhibits",
        "31.1",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let want = [
        (
            "I-1",
            at(&text, "Condensed Consolidated Balance Sheets\nAssets"),
        ),
        (
            "I-2",
            at(
                &text,
                "Item 2. Management’s Discussion and Analysis\nRevenue",
            ),
        ),
    ];
    assert_eq!(starts(&sections)[..2], want[..]);
}

#[test]
fn rule_10_wrapped_titles_are_completed() {
    let text = [
        "Item 7. MANAGEMENT\u{2019}S",
        "DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND",
        "RESULTS OF OPERATIONS",
        &"Revenue grew. ".repeat(30),
        "Item 7A. Quantitative and Qualitative Disclosures",
        "about Market Risk.",
        &"Rates. ".repeat(30),
        // the filer's own short title: the next line doesn't continue it, so it stays
        "Item 9. Changes in and Disagreements",
        "None.",
        "Item 9A. Controls",
        &"Our controls work. ".repeat(10),
    ]
    .join("\n");
    let s = find_sections(&text, "10-K").unwrap();
    let mdna = "MANAGEMENT\u{2019}S DISCUSSION AND ANALYSIS OF FINANCIAL CONDITION AND RESULTS \
                OF OPERATIONS";
    assert_eq!(section(&s, "7").title, mdna);
    let risk = "Quantitative and Qualitative Disclosures about Market Risk.";
    assert_eq!(section(&s, "7A").title, risk);
    assert_eq!(section(&s, "9").title, "Changes in and Disagreements");
    assert_eq!(section(&s, "9A").title, "Controls");
    // a 10-Q's title by its Part: Part I item 2 is MD&A, never Part II item 2's title
    let text = [
        "PART I",
        "Item 2. Management\u{2019}s Discussion and Analysis",
        "of Financial Condition and Results of Operations",
        &"Sales. ".repeat(30),
        "PART II",
        "Item 2. Unregistered Sales of Equity Securities",
        "and Use of Proceeds",
        &"None. ".repeat(5),
    ]
    .join("\n");
    let s = find_sections(&text, "10-Q").unwrap();
    let mdna = "Management\u{2019}s Discussion and Analysis of Financial Condition and Results \
                of Operations";
    assert_eq!(section(&s, "I-2").title, mdna);
    let sales = "Unregistered Sales of Equity Securities and Use of Proceeds";
    assert_eq!(section(&s, "II-2").title, sales);
}

#[test]
fn rule_10_wrapping_stops_after_three_lines_and_at_long_lines() {
    let text = [
        "Item 7. Management's",
        "Discussion",
        "and",
        "Analysis",
        "of Financial Condition",
        &"Body. ".repeat(30),
    ]
    .join("\n");
    let s = find_sections(&text, "10-K").unwrap();
    let three = "Management's Discussion and Analysis";
    assert_eq!(section(&s, "7").title, three);
    let text = [
        "Item 7. Management's Discussion and Analysis of",
        &format!("Financial {}", "x".repeat(120)),
        &"Body. ".repeat(30),
    ]
    .join("\n");
    let s = find_sections(&text, "10-K").unwrap();
    let cut = "Management's Discussion and Analysis of";
    assert_eq!(section(&s, "7").title, cut);
}

#[test]
fn rule_10_changes_titles_only() {
    let sections = parse(&fixture("10-K"), "10-K").unwrap();
    let titles: Vec<&str> = sections.iter().take(3).map(|s| s.title.as_str()).collect();
    assert_eq!(
        titles,
        ["Business", "Risk Factors", "Unresolved Staff Comments"]
    );
}

// --- rule 11: tables beside the text (sections.py's test_tables_*) ---------------------------

/// Each table's rows as "cell|cell" joined by " / ", tables joined by " // ".
fn grid(s: &Section) -> String {
    let tables: Vec<String> = s
        .tables
        .iter()
        .map(|t| {
            let rows: Vec<String> = t
                .rows
                .iter()
                .map(|r| {
                    let cells: Vec<&str> = r.cells.iter().map(|c| c.text.as_str()).collect();
                    cells.join("|")
                })
                .collect();
            rows.join(" / ")
        })
        .collect();
    tables.join(" // ")
}

#[test]
fn tables_rows_cells_spans_and_offsets() {
    let raw = b"<html><body><p>Item 2.02 Results</p><p>Intro.</p>\
                <table><thead><tr><td></td><td colspan='3'>Three Months Ended</td></tr></thead>\
                <tr><td></td><td>2026</td><td></td><td>2025</td></tr>\
                <tr><td><p>Net   sales</p></td><td>$</td><td>1,234</td><td>$&nbsp; 1,100 </td></tr>\
                <tr><td> </td><td></td></tr>\
                <tr><th>Margin</th><th>45.1</th><td> % </td></tr>\
                </table><p>After.</p></body></html>";
    let s = parse(raw, "8-K").unwrap();
    assert_eq!(s.len(), 1);
    let text = [
        "Item 2.02 Results",
        "Intro.",
        "Three Months Ended",
        "2026 2025",
        "Net sales",
        "$ 1,234 $ 1,100",
        "Margin 45.1 %",
        "After.",
    ]
    .join("\n");
    assert_eq!(s[0].text, text);
    let want = "|Three Months Ended / |2026||2025 / Net sales|$|1,234|$ 1,100 / Margin|45.1|%";
    assert_eq!(grid(&s[0]), want);
    let t = &s[0].tables[0];
    let spans: Vec<u32> = t.rows[0].cells.iter().map(|c| c.span).collect();
    assert_eq!(spans, [1, 3]);
    let heads: Vec<bool> = t.rows.iter().map(|r| r.head).collect();
    assert_eq!(heads, [true, false, false, false]);
    let lines: Vec<String> = t
        .rows
        .iter()
        .map(|r| chars(&s[0].text, r.start, r.end))
        .collect();
    assert_eq!(
        lines,
        [
            "Three Months Ended",
            "2026 2025",
            "Net sales\n$ 1,234 $ 1,100",
            "Margin 45.1 %",
        ]
    );
    assert_eq!((t.start, t.end), (t.rows[0].start, t.rows[3].end));
}

#[test]
fn tables_head_rows_of_th_cells_nested_tables_and_cells_outside_rows() {
    let raw = b"<div>Item 8.01 Other</div><table>\
                <tr><th>Metric</th><th></th><th>Low</th></tr>\
                <tr><td>Revenue<table><tr><td>inner</td><td>x</td></tr><tr><td>y</td></tr></table>\
                </td><td>2.5</td></tr><td>loose cell</td></table>";
    let s = parse(raw, "8-K").unwrap();
    let want = "Metric||Low / Revenueinner x y|2.5 // inner|x / y";
    assert_eq!(grid(&s[0]), want);
    let heads: Vec<bool> = s[0].tables[0].rows.iter().map(|r| r.head).collect();
    assert_eq!(heads, [true, false]);
}

#[test]
fn tables_colspan_values() {
    const A: &str = "<p>Item 8.01 Other</p><table><tr>";
    const B: &str = "<tr><td>b</td></tr></table>";
    let span = |v: &str| {
        let raw = format!("{A}<td colspan{v}>a</td></tr>{B}");
        let s = parse(raw.as_bytes(), "8-K").unwrap();
        s[0].tables[0].rows[0].cells[0].span
    };
    let values = [
        "=2",
        "='\n 3'",
        "=4px",
        "=0",
        "=x",
        "",
        "=999999999999",
        "=&#53;",
        "='+2'",
    ];
    let spans: Vec<u32> = values.iter().map(|&v| span(v)).collect();
    assert_eq!(spans, [2, 3, 4, 1, 1, 1, 100, 5, 1]);
}

#[test]
fn tables_keep_only_rows_inside_the_section() {
    let raw = b"<p>Item 1.01 Agreement</p><table><tr><td>a</td><td>1</td></tr>\
                <tr><td>b</td><td>2</td></tr><tr><td>Item 2.03 Obligation</td></tr>\
                <tr><td>c</td><td>3</td></tr></table><p>Text.</p>";
    let s = parse(raw, "8-K").unwrap();
    assert_eq!(grid(&s[0]), "a|1 / b|2");
    assert_eq!(s[1].key, "2.03");
    assert_eq!(grid(&s[1]), "Item 2.03 Obligation / c|3");
    let one_row = b"<p>Item 1.01 A</p><table><tr><td>a</td><td>1</td></tr></table><p>x</p>";
    assert!(parse(one_row, "8-K").unwrap()[0].tables.is_empty());
}

#[test]
fn tables_of_an_exhibit_and_hidden_ones() {
    let raw = b"<html><body><p>Outlook</p><table><tr><td>Revenue</td><td>$2.5 billion</td></tr>\
                <tr><td>Margin</td><td>20%</td></tr></table>\
                <table style='display:none'><tr><td>h</td></tr><tr><td>i</td></tr></table>\
                </body></html>";
    let s = exhibit_section("EX-99.1", Some("Release"), raw).unwrap();
    assert_eq!(grid(&s), "Revenue|$2.5 billion / Margin|20%");
    assert_eq!(s.tables[0].start, "Outlook\n".len());
}

#[test]
fn tables_on_real_filings() {
    for (name, form, least) in [
        ("10-K", "10-K", 600),
        ("10-Q", "10-Q", 300),
        ("8-K", "8-K", 6),
    ] {
        let raw = fixture(name);
        let sections = parse(&raw, form).unwrap();
        let text = html_to_text(&raw).unwrap();
        let plain = find_sections(&text, form).unwrap();
        assert_eq!(sections.len(), plain.len());
        let mut rows = 0;
        for (s, p) in sections.iter().zip(&plain) {
            assert_eq!(
                (&s.key, &s.text, s.char_start),
                (&p.key, &p.text, p.char_start)
            );
            let mut last = 0;
            for t in &s.tables {
                assert!(last <= t.start && t.start < t.end && t.rows.len() >= 2);
                assert!(t.end <= s.text.chars().count());
                for r in &t.rows {
                    rows += 1;
                    let cells: Vec<&str> = r
                        .cells
                        .iter()
                        .filter(|c| !c.text.is_empty())
                        .map(|c| c.text.as_str())
                        .collect();
                    let line = chars(&s.text, r.start, r.end).replace('\n', " ");
                    assert_eq!(line, cells.join(" "));
                }
                last = t.start;
            }
        }
        assert!(rows >= least, "{name}: {rows} rows");
    }
}

/// Rules 12 and 13: a 20-F's items with 3.D and its sub-items kept in their item; a 6-K's or
/// 40-F's primary document as one section (sections.py's test_20f_items_with_3d_and_sub_items_
/// kept_in_their_item and test_6k_and_40f_primary_documents_are_one_section_with_their_tables).
#[test]
fn twenty_f_items_and_whole_documents() {
    let raw = concat!(
        "<html><body><p>FORM 20-F</p><p>TABLE OF CONTENTS</p><table>",
        "<tr><td>PART I</td></tr>",
        "<tr><td>Item 1.</td><td>Identity of Directors, Senior Management and Advisers</td></tr>",
        "<tr><td>Item 3.</td><td>Key Information</td></tr>",
        "<tr><td>Item 3.D.</td><td>Risk Factors</td></tr>",
        "<tr><td>Item 4.</td><td>Information on the Company</td></tr>",
        "<tr><td>Item 4A.</td><td>Unresolved Staff Comments</td></tr>",
        "<tr><td>Item 5.</td><td>Operating and Financial Review and Prospects</td></tr>",
        "<tr><td>PART III</td></tr>",
        "<tr><td>Item 18.</td><td>Financial Statements</td></tr>",
        "<tr><td>Item 19.</td><td>Exhibits</td></tr></table>",
        "<p>PART I</p>",
        "<p>ITEM 1. IDENTITY OF DIRECTORS, SENIOR MANAGEMENT AND ADVISERS</p>",
        "<p>Not applicable.</p>",
        "<p>ITEM 3. KEY INFORMATION</p><p>3.A. [Reserved]</p><p>3.B. Capitalization and",
        " Indebtedness</p><p>Not applicable.</p>",
        "<p>3.D. RISK FACTORS</p><p>Risks Relating to Our Business</p>",
        "<p>Demand for our wafers may fall.</p>",
        "<p>ITEM 4. INFORMATION ON THE COMPANY</p><p>4.A. History and Development</p>",
        "<p>We were founded in 1987.</p><p>Item 4.B. Business Overview</p><p>We make chips.</p>",
        "<p>ITEM 4A. UNRESOLVED STAFF COMMENTS</p><p>None.</p>",
        "<p>ITEM 5. OPERATING AND FINANCIAL REVIEW AND PROSPECTS</p>",
        "<p>Item 5.A. Operating Results</p><p>Net revenue rose 31.6%.</p>",
        "<p>Item 5.B. Liquidity and Capital Resources</p><p>Cash was NT$2.1 trillion.</p>",
        "<p>PART III</p>",
        "<p>ITEM 18. FINANCIAL STATEMENTS</p><p>See pages F-1 through F-90.</p>",
        "<p>ITEM 19. EXHIBITS</p><p>1.1 Articles of Incorporation</p>",
        "</body></html>",
    );
    let sections = parse(raw.as_bytes(), "20-F").unwrap();
    let kept = keys(&sections);
    assert_eq!(kept, ["1", "3", "3.D", "4", "4A", "5", "18", "19"]);
    let risk = section(&sections, "3.D");
    assert_eq!(risk.title, "3.D. RISK FACTORS");
    assert_eq!(risk.part.as_deref(), Some("I"));
    assert!(risk.text.ends_with("Demand for our wafers may fall."));
    assert_eq!(section(&sections, "3").char_end, risk.char_start);
    let item4 = &section(&sections, "4").text;
    assert!(item4.contains("Business Overview\nWe make chips."));
    let item5 = &section(&sections, "5").text;
    assert!(item5.ends_with("Cash was NT$2.1 trillion."));
    let text = html_to_text(raw.as_bytes()).unwrap();
    for s in &sections {
        assert_eq!(chars(&text, s.char_start, s.char_end).trim(), s.text);
    }

    let release = concat!(
        "<html><body><p>TSMC Reports Third Quarter EPS of NT$17.44</p><p>Item 2. x</p>",
        "<table><tr><td>Net revenue</td><td>989.92</td></tr>",
        "<tr><td>Gross margin</td><td>59.5%</td></tr></table></body></html>",
    );
    for (form, key) in [("6-K", "6-K"), ("40-F", "40-F"), ("40-F/A", "40-F")] {
        let sections = parse(release.as_bytes(), form).unwrap();
        assert_eq!(keys(&sections), [key]);
        assert_eq!(sections[0].title, format!("Form {key}"));
        assert_eq!(sections[0].char_start, 0);
        assert_eq!(sections[0].tables[0].rows.len(), 2);
    }
    assert!(parse(b"<html><body><p> </p></body></html>", "6-K").is_err());
    let lettered = concat!(
        "PART I\nItem 5. Operating Review\nItem 5A. Operating Results\nRevenue.\nPART II\n",
        "Item 16A. Audit Committee\nx\nItem 16F. Change in Accountant\nNone.\nItem 16L. y\nz",
    );
    let found = find_sections(lettered, "20-F").unwrap();
    assert_eq!(keys(&found), ["5", "16A", "16F"]);
    assert!(found[2].text.ends_with("Item 16L. y\nz"));
    let plain = "Annual Report and Form 20-F 2025\nRisk factors\nOur risks.";
    assert_eq!(keys(&find_sections(plain, "20-F/A").unwrap()), ["20-F"]);
}

// Rule 14: printed facts (test_sections.py's test_printed_facts_*)

const IX_HEADER: &str = concat!(
    "<div style=\"display:none\"><ix:header><ix:resources>",
    "<xbrli:context id=\"q\"><xbrli:entity><xbrli:identifier>1</xbrli:identifier></xbrli:entity>",
    "<xbrli:period><xbrli:startDate>2026-04-27</xbrli:startDate>",
    "<xbrli:endDate>2026-07-26</xbrli:endDate></xbrli:period></xbrli:context>",
    "<xbrli:context id=\"i\"><xbrli:period><xbrli:instant> 2026-07-26 </xbrli:instant>",
    "</xbrli:period></xbrli:context>",
    "<xbrli:context id=\"d\"><xbrli:entity><xbrli:segment><xbrldi:explicitMember dimension=\"a\">",
    "x:M</xbrldi:explicitMember></xbrli:segment></xbrli:entity><xbrli:period>",
    "<xbrli:instant>2026-07-26</xbrli:instant></xbrli:period></xbrli:context>",
    "<xbrli:context id=\"q\"><xbrli:period><xbrli:instant>1999-01-01</xbrli:instant>",
    "</xbrli:period></xbrli:context>",
    "<xbrli:context id=\"f\"><xbrli:period><xbrli:forever/></xbrli:period></xbrli:context>",
    "<xbrli:unit id=\"usd\"><xbrli:measure>iso4217:USD</xbrli:measure></xbrli:unit>",
    "<xbrli:unit id=\"eps\"><xbrli:divide><xbrli:unitNumerator><xbrli:measure>iso4217:USD",
    "</xbrli:measure></xbrli:unitNumerator><xbrli:unitDenominator><xbrli:measure>xbrli:shares",
    "</xbrli:measure></xbrli:unitDenominator></xbrli:divide></xbrli:unit>",
    "</ix:resources><ix:hidden>",
    "<ix:nonFraction name=\"dei:Hidden\" contextRef=\"i\" unitRef=\"usd\">5</ix:nonFraction>",
    "</ix:hidden></ix:header></div>",
);

const IX_BODY: &str = concat!(
    "<p>Shares outstanding: <ix:nonFraction name=\"dei:Shares\" contextRef=\"i\" unitRef=\"sh\">",
    "24.1</ix:nonFraction> billion</p>",
    "<p>Item 1. Financial Statements</p>",
    "<table><tr><td>Revenue</td><td>$</td><td>",
    "<ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"q\" unitRef=\"usd\" scale=\"6\"",
    " decimals=\"-6\" format=\"ixt:num-dot-decimal\">96,221</ix:nonFraction></td></tr>",
    "<tr><td>EPS</td><td><ix:nonFraction name=\"us-gaap:EarningsPerShareDiluted\" contextRef=\"q\"",
    " unitRef=\"eps\" decimals=\"2\">3.91</ix:nonFraction></td></tr>",
    "<tr><td>Cash</td><td>(<ix:nonFraction name=\"us-gaap:Cash\" contextRef=\"i\" unitRef=\"usd\"",
    " sign=\"-\" scale Decimals=\"-3\" decimals=\"-6\">1,2 34</ix:nonFraction>)</td></tr>",
    "<tr><td>Segment</td><td><ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"d\"",
    " unitRef=\"usd\">7</ix:nonFraction></td></tr>",
    "<tr><td>Unknown</td><td><ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"zz\"",
    " unitRef=\"usd\">8</ix:nonFraction><ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"f\"",
    " unitRef=\"usd\">9</ix:nonFraction><ix:nonFraction name=\"\" contextRef=\"q\">10",
    "</ix:nonFraction></td></tr>",
    "<tr><td>Nil</td><td><ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"q\" unitRef=\"usd\"",
    " xsi:nil=\"true\"></ix:nonFraction></td></tr></table>",
    "<p>Item 2. Management's Discussion</p><p>Revenue was $",
    "<ix:nonFraction name=\"us-gaap:Revenues\" contextRef=\"q\" unitRef=\"usd\" scale=\"9\"",
    " decimals=\"-8\">96.2</ix:nonFraction> billion.</p>",
);

fn fact_row(f: &PrintedFact) -> [Option<&str>; 12] {
    [
        f.section.as_deref(),
        Some(f.concept.as_str()),
        Some(f.context.as_str()),
        f.unit_ref.as_deref(),
        f.unit.as_deref(),
        f.start.as_deref(),
        Some(f.end.as_str()),
        f.scale.as_deref(),
        f.sign.as_deref(),
        f.decimals.as_deref(),
        f.format.as_deref(),
        Some(f.text.as_str()),
    ]
}

#[test]
fn printed_facts_with_their_contexts_units_and_sections() {
    let raw = format!("<html><body>{IX_HEADER}{IX_BODY}</body></html>");
    let (sections, facts) = parse_document(raw.as_bytes(), "10-Q").unwrap();
    let text = html_to_text(raw.as_bytes()).unwrap();
    assert_eq!(keys(&sections), ["I-1", "I-2"]);
    let rows: Vec<[Option<&str>; 12]> = facts.iter().map(fact_row).collect();
    let q = (Some("2026-04-27"), Some("2026-07-26"));
    assert_eq!(
        rows,
        [
            [
                None,
                Some("dei:Shares"),
                Some("i"),
                Some("sh"),
                None,
                None,
                Some("2026-07-26"),
                None,
                None,
                None,
                None,
                Some("24.1")
            ],
            [
                Some("I-1"),
                Some("us-gaap:Revenues"),
                Some("q"),
                Some("usd"),
                Some("USD"),
                q.0,
                q.1,
                Some("6"),
                None,
                Some("-6"),
                Some("ixt:num-dot-decimal"),
                Some("96,221")
            ],
            [
                Some("I-1"),
                Some("us-gaap:EarningsPerShareDiluted"),
                Some("q"),
                Some("eps"),
                Some("USD/shares"),
                q.0,
                q.1,
                None,
                None,
                Some("2"),
                None,
                Some("3.91")
            ],
            [
                Some("I-1"),
                Some("us-gaap:Cash"),
                Some("i"),
                Some("usd"),
                Some("USD"),
                None,
                Some("2026-07-26"),
                Some(""),
                Some("-"),
                Some("-3"),
                None,
                Some("1,2 34")
            ],
            [
                Some("I-2"),
                Some("us-gaap:Revenues"),
                Some("q"),
                Some("usd"),
                Some("USD"),
                q.0,
                q.1,
                Some("9"),
                None,
                Some("-8"),
                None,
                Some("96.2")
            ],
        ]
    );
    for f in &facts {
        assert_eq!(chars(&text, f.char_start, f.char_end), f.text);
    }
    assert_eq!(parse(raw.as_bytes(), "10-Q").unwrap(), sections);
    let exhibit = exhibit_section("EX-99.1", None, raw.as_bytes()).unwrap();
    assert_eq!(exhibit.text, text);
    assert!(parse_document(&fixture("8-K"), "8-K").unwrap().1.is_empty());
}

#[test]
fn printed_facts_on_real_filings() {
    for (name, form, count, key) in [
        ("nvda-10-Q", "10-Q", 513, "I-1"),
        ("nvda-10-K", "10-K", 671, "15"),
        ("jpm-10-Q", "10-Q", 241, "I-1"),
    ] {
        let raw = named_fixture(name);
        let (sections, found) = parse_document(&raw, form).unwrap();
        let text = html_to_text(&raw).unwrap();
        assert_eq!(found.len(), count, "{name}");
        let in_key = found
            .iter()
            .filter(|f| f.section.as_deref() == Some(key))
            .count();
        assert!(in_key > count / 2, "{name}");
        for f in &found {
            assert_eq!(
                chars(&text, f.char_start, f.char_end).replace('\n', " "),
                f.text
            );
            if let Some(k) = &f.section {
                let s = section(&sections, k);
                let at = f.char_start - s.char_start;
                assert_eq!(chars(&s.text, at, at + f.char_end - f.char_start), f.text);
            }
        }
    }
    let (_, found) = parse_document(&fixture("10-Q"), "10-Q").unwrap();
    let revenue = found
        .iter()
        .find(|f| f.concept == "us-gaap:Revenues")
        .unwrap();
    assert_eq!(revenue.section.as_deref(), Some("I-1"));
    assert_eq!(revenue.text, "96,221");
    assert_eq!(revenue.start.as_deref(), Some("2026-04-27"));
    assert_eq!(revenue.unit.as_deref(), Some("USD"));
}

// Rule 15: a 10-Q's Part I items 1 and 2 placed by its contents

const CONTENTS_10Q: &str = concat!(
    "FORM 10-Q\nTABLE OF CONTENTS\nPart I - Financial information\nPage\nItem 1.\n",
    "Financial Statements\n",
    "Consolidated statements of income (unaudited) for the three months ended June 30\n92\n",
    "Notes to Consolidated Financial Statements (unaudited)\n97\nPage\nItem 2.\n",
    "Management's Discussion and Analysis of Financial Condition and Results of Operations.\n",
    "Consolidated Financial Highlights\n3\nIntroduction\n4\nItem 3.\n",
    "Quantitative and Qualitative Disclosures About Market Risk.\n202\n",
    "Part II - Other information\nItem 1. Legal Proceedings.\n202\n",
    "Item 3. Defaults Upon Senior Securities.\n203\n2",
);

fn body() -> String {
    "Words of the body. ".repeat(30)
}

#[test]
fn contents_place_items_1_and_2_jpmorgan_style() {
    let body = body();
    let b = body.as_str();
    let text = [
        CONTENTS_10Q,
        "JPMorgan Chase & Co.",
        "Consolidated financial highlights (unaudited)",
        b,
        "Introduction",
        b,
        "91",
        "Consolidated statements of income (unaudited)",
        b,
        "NOTES TO CONSOLIDATED FINANCIAL STATEMENTS (unaudited)",
        b,
        "Item 3. Quantitative and Qualitative Disclosures About Market Risk.",
        b,
        "Part II - Other Information",
        "Item 1. Legal Proceedings.",
        b,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    let found: Vec<(&str, Option<&str>, &str, &str)> = sections
        .iter()
        .map(|s| {
            (
                s.key.as_str(),
                s.part.as_deref(),
                s.item.as_str(),
                s.title.as_str(),
            )
        })
        .collect();
    assert_eq!(
        found,
        [
            (
                "I-2",
                Some("I"),
                "2",
                "Management's Discussion and Analysis of Financial Condition and Results of \
                 Operations."
            ),
            ("I-1", Some("I"), "1", "Financial Statements"),
            (
                "I-3",
                Some("I"),
                "3",
                "Quantitative and Qualitative Disclosures About Market Risk."
            ),
            ("II-1", Some("II"), "1", "Legal Proceedings."),
        ]
    );
    assert!(
        sections[0]
            .text
            .starts_with("Consolidated financial highlights (unaudited)")
    );
    assert!(
        sections[1]
            .text
            .starts_with("Consolidated statements of income (unaudited)")
    );
    assert!(sections[1].text.contains("NOTES TO"));
    for s in &sections {
        assert_eq!(chars(&text, s.char_start, s.char_end).trim(), s.text);
    }
    let ten_k = find_sections(&text, "10-K").unwrap();
    assert!(!ten_k.iter().any(|s| {
        s.text.starts_with("Consolidated statements")
            || s.text.starts_with("Consolidated financial")
    }));
}

#[test]
fn contents_place_item_1_the_body_keys_under_the_last_part() {
    let body = body();
    let b = body.as_str();
    let mdna = "Item 2. Management's Discussion and Analysis of Financial Condition and Results of \
                Operations";
    let text = [
        "Part I - Financial Information",
        "Item 1. Financial Statements",
        "Consolidated Balance Sheets - June 30, 2026 (unaudited) and December 31, 2025",
        "3",
        mdna,
        "20",
        "Part II - Other Information",
        "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds",
        "34",
        "Item 6. Exhibits",
        "35",
        "Item 1. Financial Statements",
        "BRT APARTMENTS CORP.",
        "CONSOLIDATED BALANCE SHEETS",
        "(Unaudited)",
        b,
        mdna,
        b,
        "Part II - Other Information",
        "Item 2. Unregistered Sales of Equity Securities and Use of Proceeds",
        b,
        "Item 6. Exhibits",
        b,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(keys(&sections), ["I-1", "I-2", "II-2", "II-6"]);
    assert!(sections[0].text.starts_with("CONSOLIDATED BALANCE SHEETS"));
    assert_eq!(sections[0].title, "Financial Statements");
}

#[test]
fn contents_entries_page_numbers_and_short_lines() {
    let body = body();
    let b = body.as_str();
    let contents = concat!(
        "Part I\nItem 1.\nFinancial Statements\nPage\n12 \nOperations\nItem 2.\n",
        "Management's Discussion\nOperations\nItem 3. Market Risk\n4\nItem 4. Controls\n5",
    );
    let text = [
        contents,
        "Page",
        "12",
        "operations.",
        b,
        "Item 3. Market Risk",
        b,
        "Item 4. Controls",
        b,
    ]
    .join("\n");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(keys(&sections), ["I-1", "I-3", "I-4"]);
    let at = text[..text.find("operations.").unwrap()].chars().count();
    assert_eq!(sections[0].char_start, at);
    let one_word = text.replace("operations.", "Statements");
    assert_eq!(
        keys(&find_sections(&one_word, "10-Q").unwrap()),
        ["I-3", "I-4"]
    );
}

#[test]
fn contents_items_on_jpmorgans_10q() {
    let sections = parse(&named_fixture("jpm-10-Q"), "10-Q").unwrap();
    assert_eq!(
        keys(&sections),
        [
            "I-2", "I-1", "I-3", "I-4", "II-1", "II-1A", "II-2", "II-3", "II-4", "II-5", "II-6"
        ]
    );
    let mdna = section(&sections, "I-2");
    assert!(
        mdna.text
            .starts_with("Consolidated financial highlights (unaudited)")
    );
    let statements = section(&sections, "I-1");
    assert!(
        statements
            .text
            .starts_with("Consolidated statements of income (unaudited)")
    );
    assert!(statements.text.contains("Total net revenue"));
}

/// Rule 15 (sections.py's test_contents_place_items_by_the_part_i_heading_and_their_titles):
/// Arrow Financial's 10-Q heads its statements "PART I - Financial Information" and its MD&A with
/// its title only.
#[test]
fn contents_place_items_by_the_part_i_heading_and_their_titles() {
    let sections = contents("arow-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let (statements, mdna) = (&sections[0], &sections[1]);
    let found = (statements.char_start, mdna.char_start, mdna.char_end);
    assert_eq!(found, (2800, 73319, 171133));
    let start = "PART I - Financial Information\nARROW FINANCIAL";
    assert!(statements.text.starts_with(start));
    let start = "MANAGEMENT'S DISCUSSION AND ANALYSIS OF\nFINANCIAL CONDITION";
    assert!(mdna.text.starts_with(start));
    assert_eq!(statements.title, "Financial Statements");
    assert!(mdna.title.starts_with("Management's Discussio"));
    let body = body();
    let mut lines: Vec<&str> = CONTENTS_SHORT.to_vec();
    lines.extend([
        "PART I - FINANCIAL INFORMATION",
        "Balance sheets",
        &body,
        "Management's Discussion and Analysis",
        &body,
    ]);
    lines.extend(items_3_4(&body));
    let text = lines.join("\n");
    let placed = first_two(&text);
    let expected = [
        ("I-1".to_string(), at(&text, "PART I - FIN")),
        (
            "I-2".to_string(),
            at(&text, "Management's Discussion and Analysis\nWords"),
        ),
    ];
    assert_eq!(placed, expected);
}

const CONTENTS_SHORT: [&str; 13] = [
    "PART I",
    "Item 1. Financial Statements",
    "3",
    "Item 2. Management's Discussion and Analysis",
    "20",
    "Item 3. Market Risk",
    "30",
    "Item 4. Controls",
    "30",
    "PART II",
    "Item 6. Exhibits",
    "46",
    "Table of Contents",
];

fn items_3_4(body: &str) -> [&str; 4] {
    ["ITEM 3. MARKET RISK", body, "ITEM 4. CONTROLS", body]
}

fn page_header(body: &str) -> [&str; 4] {
    [
        "Part I, Item 2. Management's Discussion and Analysis",
        body,
        "ITEM 2. MANAGEMENT'S DISCUSSION AND ANALYSIS",
        body,
    ]
}

/// The character offset where `needle` first starts in `text`.
fn at(text: &str, needle: &str) -> usize {
    text[..text.find(needle).unwrap()].chars().count()
}

/// The first two sections' keys and starts.
fn first_two(text: &str) -> Vec<(String, usize)> {
    find_sections(text, "10-Q")
        .unwrap()
        .into_iter()
        .take(2)
        .map(|s| (s.key, s.char_start))
        .collect()
}

/// Rule 15 (sections.py's test_contents_gap_starts_after_the_last_item_heading): RTB Digital's
/// 10-Q, its statements unheaded after "Item 6. Exhibits", MD&A's page headed "Part I, Item 2.".
#[test]
fn contents_gap_starts_after_the_last_item_heading() {
    let body = body();
    let mut lines: Vec<&str> = vec![
        "PART I",
        "Item 1.",
        "Financial",
        "Statements",
        "Condensed",
        "Consolidated Balance Sheets",
        "3",
    ];
    lines.extend(&CONTENTS_SHORT[3..]);
    lines.extend(["CONDENSED", "CONSOLIDATED BALANCE SHEETS", &body]);
    lines.extend(page_header(&body));
    lines.extend(items_3_4(&body));
    let text = lines.join("\n");
    let expected = [
        ("I-1".to_string(), at(&text, "CONDENSED\n")),
        ("I-2".to_string(), at(&text, "ITEM 2.")),
    ];
    assert_eq!(first_two(&text), expected);
    // item 1 without entries: its title, never a cross-reference's Part heading
    let mut lines: Vec<&str> = CONTENTS_SHORT.to_vec();
    lines.extend(["Company Inc.", "FINANCIAL STATEMENTS", &body]);
    lines.extend(page_header(&body));
    lines.extend(items_3_4(&body));
    let text = lines.join("\n");
    let expected = [
        ("I-1".to_string(), at(&text, "FINANCIAL STATEMENTS")),
        ("I-2".to_string(), at(&text, "ITEM 2.")),
    ];
    assert_eq!(first_two(&text), expected);
    let text = text.replace("FINANCIAL STATEMENTS", "Balance sheets");
    let sections = find_sections(&text, "10-Q").unwrap();
    assert_eq!(keys(&sections), ["I-2", "I-3", "I-4"]);
}

// version 11: Item 1 the parser lost (finding 142: no business profile, no peers by business)

const TEN_K_KEYS: &str = "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15 16";

/// Rule 7 on Deere's FY2025 10-K (0001104659-25-122321; trimmed, its words masked; sections.py's
/// test_rule_7_deere_item_7_is_its_own): version 11 started Item 7 at the contents' MD&A line and
/// ran it over Items 1-6.
#[test]
fn rule_7_deere_item_7_is_its_own() {
    let sections = contents("de-10-K", "10-K");
    assert_eq!(keys(&sections).join(" "), TEN_K_KEYS);
    let mdna = section(&sections, "7");
    assert_eq!((mdna.char_start, mdna.char_end), (54487, 54660));
    let start = "ITEM 7.\nMANAGEMENT’S DISCUSSION AND ANALYSIS";
    assert!(mdna.text.starts_with(start));
    assert_eq!(section(&sections, "1").char_start, 4338);
    assert_eq!(section(&sections, "6").char_start, 54468);
    assert_eq!(section(&sections, "7A").char_start, 54660);
}

/// Rule 24 on Geron's FY2025 10-K (0000886744-26-000008; trimmed, its words masked; sections.py's
/// test_rule_24_geron_business_and_risk_factors): version 11 swapped Business and Risk Factors.
#[test]
fn rule_24_geron_business_and_risk_factors() {
    let sections = contents("gern-10-K", "10-K");
    assert_eq!(keys(&sections).join(" "), TEN_K_KEYS);
    let (business, risks) = (&sections[0], &sections[1]);
    assert_eq!(business.char_start, 12997);
    assert_eq!((risks.char_start, risks.char_end), (70618, 214964));
    assert!(business.text.starts_with("ITEM 1.BUSINESS\n"));
    assert!(risks.text.starts_with("ITEM 1A. RISK FACTORS\n"));
    assert_eq!(risks.title, "RISK FACTORS");
}

/// Rule 12b on POSCO Holdings' 20-F for 2023 (0001193125-24-119728; trimmed, its words masked;
/// sections.py's test_20f_3d_after_an_en_space): "Item 3.D.<en space>Risk Factors".
#[test]
fn rule_12b_3d_after_an_en_space() {
    let sections = contents("posco-20-F", "20-F");
    let want = "1 2 3 3.D 4 4A 5 6 7 8 9 10 11 12 13 14 15 16 17 18 19";
    assert_eq!(keys(&sections).join(" "), want);
    let risk = section(&sections, "3.D");
    assert_eq!((risk.char_start, risk.char_end), (6969, 25395));
    assert_eq!(risk.title, "Item 3.D.\u{2002}Risk Factors");
    assert_eq!(char_len(section(&sections, "3")), 164);
}

/// Rule 3 on recorded filings (sections.py's
/// test_the_first_item_unlisted_in_the_contents_starts_the_body): Procter & Gamble's contents
/// line "PART I Item 1. Business", Waterstone's "Item l.".
#[test]
fn the_first_item_unlisted_in_the_contents_starts_the_body() {
    let sections = contents("pg-10-K", "10-K");
    assert_eq!(keys(&sections).join(" "), TEN_K_KEYS);
    let (business, risks) = (&sections[0], &sections[1]);
    let got = (business.char_start, char_len(business));
    assert_eq!(got, (7245, 14285));
    assert_eq!(risks.char_start, 21531);
    let start = "Item 1. Business.\nThe Procter & Gamble Company";
    assert!(business.text.starts_with(start));
    assert_eq!(business.title, "Business.");
    assert_eq!(business.part.as_deref(), Some("I"));
    let sections = contents("wsbf-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1 II-1A II-2 II-3 II-4 II-5 II-6"
    );
    let (statements, mdna) = (&sections[0], &sections[1]);
    let got = (statements.char_start, char_len(statements));
    assert_eq!(got, (3790, 94819));
    assert_eq!(mdna.char_start, 98610);
    let start = "Item 1. Financial Statements\nWATERSTONE FINANCIAL";
    assert!(statements.text.starts_with(start));
}

/// Rule 3 (sections.py's test_rule_3_the_first_item_before_the_first_repeat): P&G's, Valaris'
/// and River Financial's contents, and a contents that lists Item 1.
#[test]
fn rule_3_the_first_item_before_the_first_repeat() {
    for toc in [
        &["PART I Item 1. Business 3"][..],
        &["PART I ITEM 1.", "BUSINESS 3"],
        &["PART I.", "Business 3"],
        &["Item 1. Business 3"],
    ] {
        let mut lines: Vec<String> = toc.iter().map(|s| s.to_string()).collect();
        lines.extend([
            "Item 1A. Risk Factors 9".to_string(),
            "Item 7. MD&A 20".to_string(),
            "PART I".to_string(),
            "Item 1. Business.".to_string(),
            "We make chips. ".repeat(30),
            "Item 1A. Risk Factors.".to_string(),
            "Risky. ".repeat(30),
            "PART II".to_string(),
            "Item 7. MD&A".to_string(),
            "Sales. ".repeat(30),
        ]);
        let text = lines.join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let want = [
            ("1", at(&text, "Item 1. Business.")),
            ("1A", at(&text, "Item 1A. Risk Factors.")),
            ("7", at(&text, "Item 7. MD&A\n")),
        ];
        assert_eq!(starts(&sections), want, "{toc:?}");
    }
    // not when another heading of its key comes before it (its own next heading, no repeat)
    let text = [
        "Item 1A. Risk Factors 9",
        "Item 7. MD&A 20",
        "Item 1. Business.",
        &"We make chips. ".repeat(30),
        "Item 1. Business (continued)",
        &"More. ".repeat(30),
        "Item 1A. Risk Factors.",
        &"Risky. ".repeat(30),
        "Item 7. MD&A",
        &"Sales. ".repeat(30),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1A", at(&text, "Item 1A. Risk Factors.")),
        ("7", at(&text, "Item 7. MD&A\n")),
    ];
    assert_eq!(starts(&sections), want);
}

/// Rule 18c on recorded filings (sections.py's test_item_1_written_otherwise_is_read):
/// PulteGroup's "ITEM I. BUSINESS", Herc's "ITEM l. BUSINESS" and its "(Continued)" pages.
/// Rule 3: the body's Item 1 after a contents entry of Item 1 alone (a 10-K's first two Item
/// headings, a 10-Q's first repeat) starts the body, as in version 10 (sections.py's
/// test_rule_3_no_step_back_onto_the_items_own_entry).
#[test]
fn rule_3_no_step_back_onto_the_items_own_entry() {
    let ten_k = ["Item 1. Business", "Item 1A. Risks", "Item 7. MD&A"];
    let ten_q = [
        "Item 1. Financial Statements",
        "Item 2. Management's Discussion and Analysis",
        "Item 4. Controls and Procedures",
    ];
    for (form, [first, second, last]) in [("10-K", ten_k), ("10-Q", ten_q)] {
        let text = [
            first,
            &"Contents line. ".repeat(2),
            first,
            &"Text one. ".repeat(30),
            second,
            &"Text two. ".repeat(30),
            last,
            &"Text three. ".repeat(30),
            &format!("{first} (continued)"),
            &"More. ".repeat(30),
        ]
        .join("\n");
        let sections = find_sections(&text, form).unwrap();
        let want = [
            at(&text, &format!("{first}\nText one.")),
            at(&text, second),
            at(&text, last),
        ];
        let got: Vec<usize> = sections[..3].iter().map(|s| s.char_start).collect();
        assert_eq!(got, want, "{form}");
    }
}

#[test]
fn item_1_written_otherwise_is_read() {
    let sections = contents("phm-10-K", "10-K");
    assert_eq!(keys(&sections).join(" "), TEN_K_KEYS);
    let (business, risks) = (&sections[0], &sections[1]);
    let got = (business.char_start, char_len(business));
    assert_eq!(got, (5384, 31132));
    assert_eq!(risks.char_start, 36517);
    let start = "ITEM I. BUSINESS\nPulteGroup, Inc. is a Michigan";
    assert!(business.text.starts_with(start));
    assert_eq!(business.title, "BUSINESS");
    let sections = contents("hri-10-K", "10-K");
    assert_eq!(keys(&sections).join(" "), TEN_K_KEYS);
    let (business, risks) = (&sections[0], &sections[1]);
    let got = (business.char_start, char_len(business));
    assert_eq!(got, (9191, 37739));
    assert_eq!(risks.char_start, 46931);
    let start = "ITEM l. BUSINESS\nOur Company\nHerc Holdings";
    assert!(business.text.starts_with(start));
    let header = "ITEM l. BUSINESS (Continued)";
    assert_eq!(business.text.matches(header).count(), 7); // page headers (rule 4)
}

#[test]
fn rule_18c_lines() {
    for (line, key) in [
        ("ITEM I. BUSINESS", Some("1")),
        ("ITEM l. BUSINESS", Some("1")),
        ("ITEM1. BUSINESS", Some("1")),
        ("Items 1.Business", Some("1")),
        ("ITEM. 1 BUSINESS", Some("1")),
        ("ITEM - 1. Business", Some("1")),
        ("Item\nI. Business", Some("1")),
        ("Item i. Business", Some("1")),
        ("\u{130}TEM I. BUSINESS", Some("1")),
        ("ITEM I \u{2013} BUSINESS", Some("1")),
        ("ITEM\u{2014}I. Business", Some("1")),
        ("ITEMS I. BUSINESS", Some("1")),
        ("ITEM I.BUSINESS", Some("1")),
        ("ITEM I . BUSINESS", Some("1")),
        ("ITEM I\u{a0}BUSINESS", Some("1")),
        ("ITEM\u{a0}I. BUSINESS", Some("1")),
        ("ITEM I. [RESERVED]", Some("1")),
        ("Item 1 Business", Some("1")),
        ("ITEM I. RISK FACTORS", None),
        ("Item Il", None),
        ("Itemized costs", None),
        ("Item I, Part", None),
        ("ITEM II. PROPERTIES", None),
        ("ITEM I.", None),
        ("ITEM I", None),
        ("ITEM L. BUSINESS", None),
        // a list of items (Interparfums' 10-Qs): a comma and one or two digits, a letter, "."
        (
            "Items 1. Business and Properties, 3. Legal Proceedings",
            None,
        ),
        ("ITEM I. BUSINESS OVERVIEW, 1A. RISK FACTORS", None),
        ("Item I. Business overview, 10. Directors", None),
        ("ITEM I. BUSINESS OVERVIEW,2. X", None),
        ("ITEM I. BUSINESS AND PROPERTIES, 2025", Some("1")),
        ("ITEM I. BUSINESS OVERVIEW, PRODUCTS", Some("1")),
        ("ITEM I. BUSINESS 2. PROPERTIES", Some("1")),
        ("ITEM I. BUSINESS OVERVIEW, 123. X", Some("1")),
    ] {
        let text = [
            "Item 3. Legal Proceedings",
            &"None. ".repeat(20),
            line,
            &"Text. ".repeat(20),
            "Item 15. Exhibits",
            &"Exhibit list. ".repeat(20),
        ]
        .join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let want: Vec<&str> = ["3"].into_iter().chain(key).chain(["15"]).collect();
        assert_eq!(keys(&sections), want, "{line}");
    }
}

/// A document read by its titles (rule 9: no Item heading) keeps that reading.
/// Rule 18c on Interparfums' 10-Q for Q1 2026 (0001753926-26-000771): "Items 1. Legal
/// Proceedings, 3. Defaults ..." is a list of items, no heading (sections.py's
/// test_rule_18c_reads_no_list_of_items).
#[test]
fn rule_18c_reads_no_list_of_items() {
    let sections = contents("ipar-10-Q", "10-Q");
    assert_eq!(
        keys(&sections).join(" "),
        "I-1 I-2 I-3 I-4 II-1A II-2 II-5 II-6"
    );
    let five = &sections[6];
    assert_eq!((five.char_start, char_len(five)), (73941, 479));
}

#[test]
fn rule_18c_leaves_rule_9s_documents_alone() {
    let text = [
        "BUSINESS",
        &"We make chips. ".repeat(30),
        "ITEM I. BUSINESS",
        &"More chips. ".repeat(30),
        "Risk factors",
        &"Risky. ".repeat(30),
        "Form 10-K Summary",
        "None.",
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    let want = [
        ("1", 0),
        ("1A", at(&text, "Risk factors")),
        ("16", at(&text, "Form 10-K")),
    ];
    assert_eq!(starts(&sections), want);
    let text = [
        "Item 1A. Risk Factors",
        &"Risky. ".repeat(30),
        "ITEM I. BUSINESS",
        &"Chips. ".repeat(30),
    ]
    .join("\n");
    let sections = find_sections(&text, "10-K").unwrap();
    assert_eq!(keys(&sections), ["1A", "1"]);
}

/// Rule 15 on a recorded filing (sections.py's test_a_10ks_item_1_placed_by_its_part_i_heading):
/// BioCardia's Business headed "PART I. BUSINESS".
#[test]
fn a_10ks_item_1_placed_by_its_part_i_heading() {
    let sections = contents("bcda-10-K", "10-K");
    assert_eq!(
        keys(&sections).join(" "),
        "1 1A 1B 1C 2 3 4 5 6 7 7A 8 9 9A 9B 9C 10 11 12 13 14 15"
    );
    let (business, risks) = (&sections[0], &sections[1]);
    let got = (business.char_start, char_len(business));
    assert_eq!(got, (9964, 125744));
    assert_eq!(risks.char_start, 135709);
    let start = "PART I. BUSINESS\nOverview\nWe are a clinical-stage";
    assert!(business.text.starts_with(start));
    assert_eq!(business.title, "Business");
    assert_eq!(business.part.as_deref(), Some("I"));
}

/// Rule 15 (sections.py's test_rule_15_a_10ks_item_1): a 10-K's Business headed by its Part I
/// heading alone.
#[test]
fn rule_15_a_10ks_item_1() {
    for head in [
        &["PART I", "BUSINESS"][..],
        &["PART I. BUSINESS"],
        &["Part I", "Our Business"],
        &["PART I"],
    ] {
        let mut lines = vec!["Item 1. Business", "Item 1A. Risk Factors"];
        lines.push("Item 7. MD&A");
        lines.extend(head);
        let (chips, risky, sales) = (
            "We make chips. ".repeat(30),
            "Risky. ".repeat(30),
            "Sales. ".repeat(30),
        );
        lines.extend([
            chips.as_str(),
            "Item 1A. Risk Factors.",
            &risky,
            "Item 7. MD&A.",
            &sales,
        ]);
        let text = lines.join("\n");
        let sections = find_sections(&text, "10-K").unwrap();
        let part = format!("{}\n", head[0]);
        let want = [
            ("1", at(&text, &part)),
            ("1A", at(&text, "Item 1A. Risk Factors.")),
            ("7", at(&text, "Item 7. MD&A.")),
        ];
        assert_eq!(starts(&sections), want, "{head:?}");
        assert_eq!(sections[0].title, "Business");
        assert_eq!(sections[0].part.as_deref(), Some("I"));
        // only by the Part I heading: no entries, no title
        let text = text.replace(&part, "");
        let sections = find_sections(&text, "10-K").unwrap();
        assert_eq!(keys(&sections), ["1A", "7"], "{head:?}");
    }
}
