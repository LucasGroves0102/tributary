-- A 40-F exhibit typed by Form 40-F General Instruction with a dot after the paragraph's letter is a
-- section key (follow-up to 261; finding 99, the owner's decision 26(c)). CIBC's 2022-2026 40-Fs
-- type their annual report "EX-99.B3(A)" to "(D)", 261's shape; its 2015-2021 40-Fs type the same
-- exhibits "EX-99.B.3(A)" to "(D)", their certifications "EX-99.B.6(A)(1)" and "(2)" and their
-- consent "EX-99.D.9". On hermes on 2026-12-08, after 261's `doc-fetcher-exhibits --form 40-F
-- --cover-only` run (2026-12-07: CIBC's 2022-2026 40-Fs gained 4 exhibits each, 20 sections keyed
-- EX-99.B3(A) to (D), re-checked the same day), 9 cover_only findings were left: CIBC's 7 2015-2021
-- 40-Fs (no exhibit stored, covers of 7,095-16,816 characters) and Orion Digital's and BriaCell's
-- 2021 40-Fs (certifications and consents only, as the filings say). Every stored CIBC cover
-- (2015-2026) lists B.3(a) to (d) as its exhibits, B.6(a)(1) and (2) and D.9; no other stored 40-F
-- or 40-F/A (1,199 and 136) and no stored 6-K or 6-K/A (16,905 and 382) cites an exhibit by General
-- Instruction (five 6-K table cells read "Exhibit A" before a figure). EDGAR's index pages are not
-- stored, so no stored row shows the dotted types; what hermes shows is that 261's run stored no
-- exhibit of the 7 (doc-fetcher logs each type it leaves out, index.note_left_out). Were they
-- typed another way, they would stay findings and the run would log "not stored: type" again.
--
-- doc-fetcher's index.INSTRUCTION and INSTRUCTION_DROPPED take an optional dot after the letter
-- (certifications and consents stay out in both spellings). ops.section_key_valid takes the same
-- shape: 261's body, `\.?` after the paragraph's letter. Its twin is services/parser
-- invariants.EXHIBIT (test_invariants reads the newest migration replacing the function: this
-- one). The longest key it allows, "EX-99.B.10(A)(1)", is 16 characters: the Query API's, web
-- route's and agent screen context's shape (up to 16 of A-Z 0-9 . ? ( ) -) takes every one.
--
-- No stored finding changes, so ops.check_sections_version() stays 95 (as in 199, 210, 211 and
-- 261): on hermes on 2026-12-08, 0 of the 393,051 stored sections keyed EX- fail 261's pattern or
-- this one, and none of the 5,549 invalid_key findings names an EX- key. Cost: a million keys took
-- 0.99-1.15 s under 261's pattern and 1.08-1.09 s under this one (0.29 s of it making the keys).
--
-- Deploy: the owner runs `doc-fetcher-exhibits --form 40-F --cover-only` once more. It takes the 9
-- filings the finding names: 9 index requests, CIBC's 7 x 4 annual report exhibits (28) and
-- Orion Digital's and BriaCell's 10 stored exhibits again (inserts skip a stored type; both are
-- queued for re-parsing again), 47 requests in all. By CIBC's 2022-2026 exhibits (0.71-0.76 MB
-- of gzip and 0.98-1.08 million parsed characters a filing) at most about 5.3 MB stored and 7.6
-- million characters; each 40-F that gains exhibits is re-parsed and re-checked. Done when
-- cover_only names only Orion Digital's (0001564590-21-015848) and BriaCell's
-- (0001493152-21-026729) 40-Fs.
--
-- Locks on hermes: CREATE OR REPLACE of a function (catalog only). No backout guards it. Undo:
-- 261's ops.section_key_valid.

SET LOCAL lock_timeout = '3s';

-- 261's body, the instruction paragraph's letter followed by an optional dot (270)
CREATE OR REPLACE FUNCTION ops.section_key_valid(p_form text, p_key text) RETURNS boolean
LANGUAGE sql IMMUTABLE PARALLEL SAFE AS $$
    SELECT CASE
        WHEN p_key ~ '^EX-' THEN p_key ~ '^EX-([0-9]{1,3}(\.[0-9]{1,3})?[A-Z]?|99\.[A-Z]\.?[0-9]{1,2}(\([A-Z0-9]\)){0,2})$'
        WHEN p_form ~ '^8-K' THEN p_key ~ '^(1\.0[1-5]|2\.0[1-6]|3\.0[1-3]|4\.0[12]|5\.0[1-8]|6\.(0[1-9]|10)|7\.01|8\.01|9\.01)$'
        WHEN p_form ~ '^10-K' THEN p_key ~ '^(1|1A|1B|1C|2|3|4|4A|5|6|7|7A|8|9|9A|9B|9C|10|11|12|13|14|15|16)$'
        WHEN p_form ~ '^10-Q' THEN p_key ~ '^(I-[1-4]|II-(1|1A|2|3|4|5|6))$'
        WHEN p_form ~ '^20-F' THEN p_key ~ '^(1|2|3|3\.D|4|4A|5|6|7|8|9|10|11|12|13|14|15|16|16[A-K]|17|18|19|20-F)$'
        WHEN p_form ~ '^40-F' THEN p_key ~ '^40-F$'
        WHEN p_form ~ '^6-K' THEN p_key ~ '^6-K$'
        ELSE true END
$$;
