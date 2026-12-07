-- A 40-F's exhibit typed by the Form 40-F General Instruction it answers is a section key (finding
-- 99, the owner's decision 26(c), 2026-12-07). CIBC types its 40-F's annual information form,
-- statements, MD&A and other pages of its annual report "EX-99.B3(A)" to "EX-99.B3(D)"
-- (Instruction B.(3)), its certifications "EX-99.B6(A)(1)" and "(2)" (B.(6)(a)) and its auditor's
-- consent "EX-99.D9" (D.(9)). doc-fetcher's index.FORTY_F took none of them, so CIBC's 12 stored
-- 40-Fs (2015-2026) held their cover alone: on hermes on 2026-12-07, after the owner's 40-F check
-- and exhibits back-fill (write-up item 26 (a) and (b); 358 exhibits of 107 40-Fs stored since
-- 2026-12-06), 12 of the 14 cover_only findings left are CIBC's, the other two Orion Digital's and
-- BriaCell's 2021 40-Fs (certifications and consents only, as the filings say). index.FORTY_F now
-- keeps such a type, but B.(6)(a) and D.(9), as it keeps out EX-31, EX-32 and EX-23; the parser
-- keys each exhibit by its type (rule 8: "EX-99.B3(A)", item "99.B3(A)"), so no parser version.
--
-- ops.section_key_valid takes the type as an exhibit key: "EX-99." and a paragraph (a letter and 1-2
-- digits) with up to two one-character subparagraphs. Without it, ops.check_sections would write an
-- invalid_key error on each CIBC 40-F that gains them. Its twin is services/parser invariants.py's
-- EXHIBIT (test_invariants reads the latest migration replacing the function: this one). No stored
-- section has such a key (on hermes, 2026-12-07: 0 sections keyed EX- outside 095's pattern), so no
-- stored finding changes: ops.check_sections_version() stays 95, as in 199, 210 and 211. Each 40-F
-- that gains exhibits is re-parsed and re-checked (section-index).
--
-- Of the 1,335 stored 40-Fs and 40-F/As and 16,903 6-Ks, only CIBC's 12 40-F covers cite their
-- exhibits by General Instruction ("Exhibit B.3(a)") or as "Exhibit 99.<letter>" (their stored
-- text, 2026-12-07). EDGAR's index pages are not stored, so an index typed so that its cover
-- doesn't cite is not counted here; doc-fetcher logs and counts each exhibit it leaves out
-- (index.note_left_out).
--
-- Locks on hermes: CREATE OR REPLACE of a function (catalog only). No backout guards it. Undo:
-- 095's ops.section_key_valid.

SET LOCAL lock_timeout = '3s';

-- 095's body, the exhibit pattern widened (261)
CREATE OR REPLACE FUNCTION ops.section_key_valid(p_form text, p_key text) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN p_key ~ '^EX-' THEN p_key ~ '^EX-([0-9]{1,3}(\.[0-9]{1,3})?[A-Z]?|99\.[A-Z][0-9]{1,2}(\([A-Z0-9]\)){0,2})$'
        WHEN p_form ~ '^8-K' THEN p_key ~ '^(1\.0[1-5]|2\.0[1-6]|3\.0[1-3]|4\.0[12]|5\.0[1-8]|6\.(0[1-9]|10)|7\.01|8\.01|9\.01)$'
        WHEN p_form ~ '^10-K' THEN p_key ~ '^(1|1A|1B|1C|2|3|4|4A|5|6|7|7A|8|9|9A|9B|9C|10|11|12|13|14|15|16)$'
        WHEN p_form ~ '^10-Q' THEN p_key ~ '^(I-[1-4]|II-(1|1A|2|3|4|5|6))$'
        WHEN p_form ~ '^20-F' THEN p_key ~ '^(1|2|3|3\.D|4|4A|5|6|7|8|9|10|11|12|13|14|15|16|16[A-K]|17|18|19|20-F)$'
        WHEN p_form ~ '^40-F' THEN p_key ~ '^40-F$'
        WHEN p_form ~ '^6-K' THEN p_key ~ '^6-K$'
        ELSE true END
$$;
