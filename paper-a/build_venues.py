"""Paper A, one manuscript to every venue's LaTeX (docs/venue-plan.md: submitted sequentially, one at a time).

    python paper-a/build_venues.py [VENUE ...]          venues: pvldb sigmod sisap (default: all)

Reads `paper-a/manuscript.md` and `paper-a/references.bib`; writes `paper-a/venues/VENUE/main.tex` with a copy of the
bibliography. Markdown is converted by Paper B's converter (`research/longeval/paper/md2lncs.py`), with what paper A
adds: `[@key]` citations (BibTeX keys), arXiv or DOI links that match a bibliography entry turned into citations, other
web links into footnotes, and links to internal documents reduced to their text (listed as warnings: a submission
cannot point into the research repository). Every version is anonymous.

PVLDB uses the official template (github.com/vldbproceedings/VLDB-Template: acmart.cls v2.19, pvldb.sty and the
ACM bibliography style), copied into `venues/pvldb/` from PVLDB_TEMPLATE (default: `w1/third-party/VLDB-Template`)
and never committed. PVLDB is single-blind, so its version names the author; SIGMOD's and SISAP's are anonymous.
Set PVLDB_ARTIFACT_URL below to the archival deposit's DOI before submitting.
Compile with XeLaTeX, for example `tectonic main.tex` inside the venue folder.
"""
from __future__ import annotations

import importlib.util
import os
import re
import shutil
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
_spec = importlib.util.spec_from_file_location('md2lncs', ROOT / 'research/longeval/paper/md2lncs.py')
md2lncs = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(md2lncs)

PVLDB_TEMPLATE = Path(os.environ.get('PVLDB_TEMPLATE', ROOT.parent / 'third-party' / 'VLDB-Template'))
PVLDB_TEMPLATE_FILES = ('acmart.cls', 'pvldb.sty', 'ACM-Reference-Format.bst')
# PVLDB is single-blind: the author block is real. No e-mail is printed (acmart does not require one, and the
# institutional address would expose the PACE login in this public repository). The artifact URL stays a visible
# placeholder until the archival deposit (paper-a/package_artifact.py, then Zenodo) has its DOI.
PVLDB_AUTHOR = 'Lajat Manekar'
PVLDB_AFFILIATION = 'Georgia Institute of Technology'
PVLDB_CITY = 'Atlanta'
PVLDB_STATE = 'Georgia'
PVLDB_COUNTRY = 'USA'
PVLDB_ARTIFACT_URL = 'https://doi.org/ARCHIVAL-DEPOSIT-TO-BE-CREATED'

VENUES = {
    'pvldb': {'limit': 'PVLDB vol. 20: regular research, 12 pages excluding references (appendices count)', 'pages': 12},
    'sigmod': {'limit': 'SIGMOD 2028: 12 pages plus references (check the call)', 'pages': 12},
    'sisap': {'limit': 'SISAP 2027: LNCS, long-paper limit to be read from the call', 'pages': None},
}


def bib_index(bib: str) -> dict[str, str]:
    """{arXiv id or DOI: key} from the bibliography's notes and doi fields."""
    index = {}
    for key, body in re.findall(r'@\w+\{(\w+),(.*?)\n\}', bib, flags=re.S):
        for arxiv in re.findall(r'arXiv:(\d{4}\.\d{4,5})', body):
            index[arxiv] = key
        for doi in re.findall(r'doi\s*=\s*\{([^}]+)\}', body):
            index[doi.lower()] = key
    return index


def prepare(md: str, bib: str) -> tuple[str, list[str], list[str]]:
    """Markdown with citations and links replaced by tokens that survive md2lncs's escaping."""
    index, footnotes, warnings = bib_index(bib), [], []
    md = re.sub(r'\[@(\w+)\]', lambda m: f'⟦CITE{m.group(1)}⟧', md)

    def link(m):
        text, url = m.group(1), m.group(2)
        if url.startswith(('http://', 'https://')):
            arxiv = re.search(r'(\d{4}\.\d{4,5})', url)
            doi = re.search(r'(10\.\d{4,9}/\S+)', url)
            key = index.get(arxiv.group(1)) if arxiv else None
            key = key or (index.get(doi.group(1).lower()) if doi else None)
            if key:
                return f'{text} ⟦CITE{key}⟧'
            footnotes.append(url)
            return f'{text}⟦FN{len(footnotes) - 1}⟧'
        warnings.append(f'internal link dropped, text kept: [{text}]({url})')
        return text
    md = re.sub(r'\[([^\]]+)\]\(([^)\s]+)\)', link, md)
    return md, footnotes, warnings


def body_parts(latex: str) -> tuple[str, str, str]:
    """(title, abstract, body) out of md2lncs's complete LNCS document."""
    title = re.search(r'\\title\{(.*?)\}\n', latex).group(1)
    abstract = re.search(r'\\begin\{abstract\}\n(.*?)\n\\end\{abstract\}', latex, flags=re.S).group(1)
    body = re.search(r'\\end\{abstract\}\n(.*?)\n\\begin\{thebibliography\}', latex, flags=re.S).group(1)
    return title, abstract, body


def tokens_to_latex(text: str, footnotes: list[str]) -> str:
    # The manuscript numbers its headings ("## 1. Introduction", "## 6.1 ..."); LaTeX numbers them itself.
    text = re.sub(r'\\(sub)?section\{\d+(?:\.\d+)*\.?\s+', lambda m: '\\' + (m.group(1) or '') + 'section{', text)
    text = re.sub(r'\s*⟦CITE(\w+)⟧', lambda m: '~\\cite{' + m.group(1) + '}', text)
    return re.sub(r'⟦FN(\d+)⟧', lambda m: '\\footnote{\\url{' + footnotes[int(m.group(1))] + '}}', text)


def document(venue: str, title: str, abstract: str, body: str) -> str:
    if venue == 'sisap':
        return '\n'.join([
            r'\documentclass[runningheads]{llncs}', r'\usepackage{amsmath,amssymb}', r'\usepackage{booktabs}',
            r'\usepackage{graphicx}', r'\usepackage{microtype}', r'\usepackage{xurl}', r'\usepackage{fontspec}',
            r'\setmainfont{lmroman10}[Extension=.otf, UprightFont=*-regular, BoldFont=*-bold, ItalicFont=*-italic, '
            r'BoldItalicFont=*-bolditalic]', r'\setmonofont{lmmono10}[Extension=.otf, UprightFont=*-regular]',
            r'\begin{document}', r'\title{' + title + '}', r'\titlerunning{Arrival-Cohort Retrievability}',
            r'\author{Anonymous Author(s)}', r'\authorrunning{Anonymous}', r'\institute{Anonymous Institution}',
            r'\maketitle', r'\begin{abstract}', abstract, r'\end{abstract}', body,
            r'\bibliographystyle{splncs04}', r'\bibliography{references}', r'\end{document}', ''])
    # Two-column ACM-style pages: tables span both columns.
    body = body.replace(r'\begin{table}[t]', r'\begin{table*}[t]').replace(r'\end{table}', r'\end{table*}')
    body = body.replace(r'\begin{figure}[t]', r'\begin{figure*}[t]').replace(r'\end{figure}', r'\end{figure*}')
    if venue == 'sigmod':
        head = [r'\documentclass[sigconf,anonymous,review]{acmart}', r'\usepackage{booktabs}', r'\usepackage{xurl}',
                r'\setcopyright{none}', r'\settopmatter{printacmref=false}',
                r'\renewcommand\footnotetextcopyrightpermission[1]{}']
        style = 'ACM-Reference-Format'
    else:  # pvldb: the official template (acmart v2.19 + pvldb.sty), single-blind
        return '\n'.join([
            r'\documentclass[sigconf, nonacm]{acmart}',
            '%%% do not modify the following VLDB block %%', '%%% VLDB block start %%%', r'\usepackage{pvldb}',
            '%%% VLDB block end %%%', r'\usepackage{booktabs}', r'\usepackage{xurl}',
            r'\renewcommand\vldbdoi{XX.XX/XXX.XX}', r'\renewcommand\vldbpages{XXX-XXX}',
            '% PVLDB requires a public archival repository (not a personal page): set the deposit URL before submitting.',
            r'\renewcommand\vldbavailabilityurl{' + PVLDB_ARTIFACT_URL + '}',
            r'\begin{document}', r'\title{' + title + '}',
            '% PVLDB is single-blind: names and affiliations are required on the first page.',
            r'\author{' + PVLDB_AUTHOR + '}',
            r'\affiliation{\institution{' + PVLDB_AFFILIATION + r'}\city{' + PVLDB_CITY + r'}\state{' + PVLDB_STATE
            + r'}\country{' + PVLDB_COUNTRY + '}}',
            r'\begin{abstract}', abstract, r'\end{abstract}', r'\maketitle',
            '%%% do not modify the following VLDB block %%', '%%% VLDB block start %%%', r'\vldbtopmatter',
            '%%% VLDB block end %%%', body,
            r'\bibliographystyle{ACM-Reference-Format}', r'\bibliography{references}', r'\end{document}', ''])
    return '\n'.join(head + [
        r'\begin{document}', r'\title{' + title + '}', r'\author{Anonymous Author(s)}', r'\affiliation{\institution{Anonymous}}',
        r'\begin{abstract}', abstract, r'\end{abstract}', r'\maketitle', body,
        r'\bibliographystyle{' + style + '}', r'\bibliography{references}', r'\end{document}', ''])


def build(venue: str) -> list[str]:
    md = (HERE / 'manuscript.md').read_text(encoding='utf-8')
    bib = (HERE / 'references.bib').read_text(encoding='utf-8')
    prepared, footnotes, warnings = prepare(md, bib)
    title, abstract, body = body_parts(md2lncs.convert(prepared, anonymous=True))
    abstract, body = tokens_to_latex(abstract, footnotes), tokens_to_latex(body, footnotes)
    if '⟦' in abstract + body:
        raise ValueError('an unconverted citation or footnote token is left')
    out = HERE / 'venues' / venue
    out.mkdir(parents=True, exist_ok=True)
    (out / 'main.tex').write_text(document(venue, title, abstract, body), encoding='utf-8', newline='\n')
    shutil.copy2(HERE / 'references.bib', out / 'references.bib')
    if venue == 'pvldb':
        missing = [f for f in PVLDB_TEMPLATE_FILES if not (PVLDB_TEMPLATE / f).is_file()]
        if missing:
            warnings.append(f'pvldb: template files {missing} not found in {PVLDB_TEMPLATE}: clone '
                            'https://github.com/vldbproceedings/VLDB-Template there')
        for f in PVLDB_TEMPLATE_FILES:
            if (PVLDB_TEMPLATE / f).is_file():
                shutil.copy2(PVLDB_TEMPLATE / f, out / f)
        if 'TO-BE-CREATED' in PVLDB_ARTIFACT_URL:
            warnings.append('pvldb: the artifact URL is a placeholder until the archival deposit has its DOI')
    return warnings


def main():
    venues = sys.argv[1:] or list(VENUES)
    for v in venues:
        if v not in VENUES:
            raise SystemExit(f'unknown venue {v}; known: {", ".join(VENUES)}')
        warnings = build(v)
        print(f'{v}: paper-a/venues/{v}/main.tex ({VENUES[v]["limit"]})')
        for w in warnings:
            print(f'  warning: {w}')


if __name__ == '__main__':
    main()
