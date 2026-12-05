# Venue plan for papers A and B (sequential)

Decided 5 December 2026: each paper has one version per venue, but **only one version is under
review at a time**. The next venue's version is prepared in advance and submitted only after a
rejection (or withdrawal) at the current one. Dates below were read from the official pages on
5 December 2026; check them again two weeks before each deadline.

## Paper A: arrival-cohort retrievability (systems)

| Order | Venue | Format | Deadline | Decision |
| --- | --- | --- | --- | --- |
| 1 | PVLDB vol. 20 (VLDB 2027, Athens), regular research | official template (acmart v2.19 + pvldb.sty), 12 pages excluding references; appendices count | abstract 25 Feb 2027, paper 1 Mar 2027, 5 pm Pacific | usually the 15th of the next month (about 15 Apr): accept, revise or reject |
| 2 | SIGMOD 2028 | ACM `sigconf`, double-blind, 12 pages + references | rounds not yet announced (SIGMOD 2027's: Jan, Apr, Jul, Oct) | per round |
| 3 | SISAP 2027 | Springer LNCS | not yet announced (2026's: 12 June) | per call |

**Corrected 5 December 2026, from the official submission guidelines:** a paper PVLDB rejects cannot be resubmitted
to PVLDB within one year (and withdrawing after a revision decision counts as a rejection), so PVLDB vol. 21 is
**not** a fallback for paper A; it was removed. Other rules that shape the version:
- **Single-blind.** Author names and affiliations are required on the first page. The PVLDB version therefore names
  the author while the SIGMOD and SISAP versions stay anonymous. Because the reviewers will see that the author also
  wrote Epzero, the paper should keep presenting Epzero as one implementation among several (as it does) and declare
  the relationship where the venue asks for conflicts of interest.
- **Mandatory blocks.** The PVLDB reference format, licence footer and artifact availability block come from the
  template's `\vldbtopmatter`; leaving them out risks desk rejection. `paper-a/build_venues.py` keeps them.
- **Artifacts.** Supplemental material must be in a public archival repository with a URL given at submission
  (personal web pages are not accepted; a Zenodo or similar deposit of the code, aggregates and runbooks fits), or
  the submission must explain why not.
- **Revision.** One revision is allowed, within 2.5 months. A1's query-level replication and the complete cost grid
  can answer reviewers in a revision if they are not back before 1 March.
- **No concurrent review** elsewhere while under PVLDB review, and related concurrent submissions (for example paper
  B, if it overlaps) must be cited as "under submission" and declared.
- Two submissions per author per month, twelve per year.

Sources: [PVLDB vol. 20 / VLDB 2027 submission guidelines](https://www.vldb.org/2027/submission-guidelines.html),
[formatting guidelines](https://www.vldb.org/2027/formatting-guidelines.html),
[official template](https://github.com/vldbproceedings/VLDB-Template),
[VLDB 2027 important dates](https://www.vldb.org/2027/important-dates.html).

**Gates before version 1 is submitted** (from `plan-paper-a.md`): the complete real-stream cost grid
(1 of 9 cells returned), the final CleanANN public-prefix replay, removal of the draft-scope hedges, plain-text math
and internal links, the author block and an archival artifact deposit for the PVLDB version. Done 5 December: a
verified bibliography with citations, and venue builds from the one manuscript (`paper-a/build_venues.py`; PVLDB with
the official template, 6 pages so far).

## Paper B: LongEval (index history in longitudinal dense retrieval)

| Order | Venue | Format | Deadline | Decision |
| --- | --- | --- | --- | --- |
| 1 | SIGIR 2027 Reproducibility and Replicability track | ACM `sigconf` anonymous, at most 9 pages + references | abstract 4 Feb 2027, paper 11 Feb 2027 (AoE) | 5 Apr 2027 |
| 2 | CLEF 2027 conference (Bucharest, 14–17 Sep 2027) | Springer LNCS | call not yet published (CLEF 2026's: 15 May 2026) | per call |

Sources: [SIGIR 2027 tracks](https://sigir2027.org/pages/submit-tracks.html),
[SIGIR 2027 reproducibility call](https://sigir2027.org/pages/submit-reproducibility.html),
[CLEF 2027](https://clef2027.clef-initiative.eu/). SIGIR's preprint and anonymity policy page says
"TBA" as of 5 December 2026: do not post a preprint of paper B until it is published, and keep the
public research repository from identifying the submission during review (its PDFs and manuscript
are in the clear under the author's account).

The two versions share `research/longeval/paper/paper_body.tex`. Because they are never under review
together, sharing the body is allowed; the CLEF version is submitted only after a SIGIR rejection on
5 April 2027, which leaves about six weeks before a mid-May CLEF deadline if 2027 follows 2026. CLEF
LongEval *lab working notes* are a separate, non-archival route; if used alongside SIGIR, check both
venues' rules first and record the decision here.
