-- A 6-K whose cover names its results (db/DESIGN.md "183"). Found and measured on hermes and EDGAR
-- 2026-12-03, read-only.
--
-- ops.results_release (095) decides from the 6-K's own name, description and period of report.
-- Many foreign filers name every 6-K alike and date it the filing day: Alibaba's results 6-K is
-- tm2630263d1_6k.htm, "FORM 6-K", its release "EXHIBIT 99.1". Since 2015-11-17, 1,358 operating
-- foreign filers filed 213,547 6-Ks; the rule takes 17,164, and none at all of 379 filers' 29,543
-- (9,440 since 2025: Alibaba, Baidu, PDD, NetEase, Trip.com, Toyota). Those companies have no
-- release text and no quarter from a release (165). Only the 6-K's cover says what it carries:
--   Alibaba    "Exhibit 99.1 – Announcement ... of the September Quarter 2026 Results and Interim
--               Results for the Six Months Ended September 30, 2026"
--   NetEase    "Exhibit 99.1 / NetEase Announces Third Quarter 2026 Unaudited Financial Results"
--   PDD        "Exhibit 99.1—Press Release (Earnings Release)"
--   Toyota     "Material Contained in this Report: I. The registrant's Unaudited Condensed
--               Consolidated Financial Statements for the periods ended September 30, 2026 ..."
-- and beside them the notices the rule must leave: Trip.com's "Date of Audit Committee Meeting and
-- Announcement Date of Third Quarter of 2026 Results" and "... to Report Third Quarter of 2026
-- Financial Results on December 1", PDD's "Notice of Annual General Meeting", Alibaba's "Grant of
-- Awards", Toyota's "Notice Concerning the Status of the Repurchase of Shares".
--
-- Rule D, ops.results_cover(material): the cover's list of what it carries, one item a line
-- (doc-fetcher's index.cover_material reads it from a cover of at most 8,000 characters: the lines
-- after "Exhibit index", "Exhibits", "Exhibit No." or "Material contained in this report" up to the
-- signatures, a wrapped item joined into one line). A line is results when it has rule B's results
-- words and none of D's own exclusions: a notice of a date or meeting, a future "to report", a
-- call, votes and proxies, grants, dividends and buy-backs, a disclosure return, appointments,
-- offerings. B's exclusions are left out on purpose: they are for a document's name, and a cover's
-- sentence trips them (Toyota's statements are "filed with the Director of the Kanto Local Finance
-- Bureau"). Each of the covers above, recorded, is a test (services/doc-fetcher tests).
--
-- Used by the live path (a 6-K rules A-C reject costs one more request, its document: about 70 a
-- day) and doc-fetcher-covers, the owner's back-fill. The crawl's plan is unchanged: nothing is
-- re-planned. Locks: CREATE FUNCTION, CREATE TABLE (catalog only). Undo: DROP TABLE
-- ops.cover_checks; DROP FUNCTION ops.results_cover(text).

SET LOCAL lock_timeout = '3s';

CREATE FUNCTION ops.results_cover(p_material text)
RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT coalesce(bool_or(
               l ~ '(result|earning|quarter|q[1-4]|[1-4]q|interim|half.?year|semi.?annual|financial.?(statement|report|info)|fininfo|annual.?report|trading.?(update|statement)|quarterly|preliminary)'
               AND l !~ '(notice|notification|(^|[^p])dates? (of|for)|(to|will) (report|announce|release|publish|hold|host)|conference.?call|webcast|meeting|agm|egm|proxy|vote|voting|grant|award|dividend|distribution|repurchase|buy.?back|own shares|disclosure return|monthly return|appoint|resign|director.?s.? dealing|pdmr|prospectus|offering|tender|redemption|exercise|scrip|cvm.?358|bought.?deal|20-f)'),
           false)
    FROM regexp_split_to_table(lower(coalesce(p_material, '')), '\n') AS l
$$;

-- doc-fetcher-covers' record of the 6-Ks whose covers it read, so a run resumes where the last
-- stopped and never asks the SEC for one twice (results: rule D's answer). Not streamed, no
-- reader but doc-fetcher.
CREATE TABLE ops.cover_checks (
    accession_no text        PRIMARY KEY,
    results      boolean     NOT NULL,
    checked_at   timestamptz NOT NULL DEFAULT now()
);
