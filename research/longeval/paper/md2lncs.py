r"""Convert manuscript-clef2027.md to LNCS LaTeX (Springer `llncs` class), for measuring and submitting.

    python research/longeval/paper/md2lncs.py [MANUSCRIPT.md] [OUTPUT.tex] [--anonymous]

Handles the manuscript's subset of Markdown: `#` title, `##`/`###` sections, **bold**, *italic*,
`code`, inline `$math$`, fenced display math `$$ ... $$`, pipe tables introduced by a bold
"Table N." caption line, bullet lists, the numbered reference list (with breakable `\url{...}`),
and figure captions ("**Figure N** (`figures/x.pdf`). caption"), each placed as a float after
the paragraph that first cites it. The draft notes under the title are omitted. Compile with
XeLaTeX (for example `tectonic`), which reads Unicode directly.
"""
from __future__ import annotations

import argparse
import re
from pathlib import Path

HERE = Path(__file__).resolve().parent
SPECIAL = {'&': r'\&', '%': r'\%', '$': r'\$', '#': r'\#', '_': r'\_', '{': r'\{', '}': r'\}',
           '~': r'\textasciitilde{}', '^': r'\textasciicircum{}', '\\': r'\textbackslash{}'}


def escape(text: str) -> str:
    return ''.join(SPECIAL.get(c, c) for c in text)


def inline(text: str, allow_urls: bool = False) -> str:
    """Bold, italic, code spans, inline $math$, and optional bare URLs, with everything else escaped."""
    pattern = (
        r'\*\*(.+?)\*\*|`([^`]+)`|\$([^$\n]+?)\$'
        r'|(?<![\w*])\*(?!\s)(.+?)(?<!\s)\*(?![\w*])'
        + (r'|(https?://\S+)' if allow_urls else '')
    )
    out, pos = [], 0
    for m in re.finditer(pattern, text):
        out.append(escape(text[pos:m.start()]))
        if m.group(1) is not None:
            out.append(r'\textbf{' + inline(m.group(1), allow_urls=allow_urls) + '}')
        elif m.group(2) is not None:
            out.append(r'\texttt{' + escape(m.group(2)) + '}')
        elif m.group(3) is not None:
            out.append('$' + m.group(3) + '$')
        elif m.group(4) is not None:
            out.append(r'\emph{' + inline(m.group(4), allow_urls=allow_urls) + '}')
        else:
            url = m.group(5).rstrip('.,;)')
            trail = m.group(5)[len(url):]
            out.append(r'\url{' + url + '}' + escape(trail))
        pos = m.end()
    out.append(escape(text[pos:]))
    return ''.join(out)


def table(lines: list[str], caption: str, label: str) -> str:
    rows = [[c.strip() for c in line.strip().strip('|').split('|')] for line in lines]
    header, body = rows[0], rows[2:]
    spec = 'l' + 'c' * (len(header) - 1)
    out = [r'\begin{table}[t]', r'\centering', r'\caption{' + inline(caption) + '}', r'\label{' + label + '}',
           r'\resizebox{\textwidth}{!}{%', r'\begin{tabular}{' + spec + '}', r'\toprule',
           ' & '.join(inline(c) for c in header) + r' \\', r'\midrule']
    out += [' & '.join(inline(c) for c in row) + r' \\' for row in body]
    out += [r'\bottomrule', r'\end{tabular}}', r'\end{table}']
    return '\n'.join(out)


def convert(md: str, anonymous: bool = False) -> str:
    lines = md.replace('\r\n', '\n').split('\n')
    title = lines[0].lstrip('# ').strip()
    figures, references = {}, []
    for line in lines:
        m = re.match(r'\*\*Figure (\d+)\*\* \(`([^`]+)`\)\. (.*)', line)
        if m:
            figures[m.group(1)] = (m.group(2), m.group(3))
    for number in list(figures):
        start = next(i for i, l in enumerate(lines) if l.startswith(f'**Figure {number}**'))
        caption = [figures[number][1]]
        for l in lines[start + 1:]:
            if not l.strip() or l.startswith('**Figure') or l.startswith('#'):
                break
            caption.append(l.strip())
        figures[number] = (figures[number][0], ' '.join(caption))

    body, placed, i = [], set(), 1
    abstract, keywords, section = [], None, None
    paragraph: list[str] = []

    def flush():
        if not paragraph:
            return
        text = ' '.join(l.strip() for l in paragraph)
        paragraph.clear()
        target = abstract if section == 'abstract' else body
        target.append(inline(text))
        for number in re.findall(r'Figure (\d+)', text):
            if number in figures and number not in placed and section != 'abstract':
                placed.add(number)
                path, caption = figures[number]
                body.append('\n'.join([r'\begin{figure}[t]', r'\centering',
                                       r'\includegraphics[width=\textwidth]{' + path + '}',
                                       r'\caption{' + inline(caption) + '}', r'\label{fig' + number + '}', r'\end{figure}']))

    while i < len(lines):
        line = lines[i]
        if section is None and not line.startswith('#'):
            i += 1
            continue
        if line.startswith('**Keywords:**'):
            flush()
            kws = [k.strip().rstrip('.') for k in line[len('**Keywords:**'):].split('·') if k.strip()]
            if len(kws) == 1:
                kws = [k.strip().rstrip('.') for k in kws[0].split(',') if k.strip()]
            keywords = r' \and '.join(inline(k) for k in kws)
            i += 1
            continue
        if line.startswith('## '):
            flush()
            name = line[3:].strip()
            if name == 'Abstract':
                section = 'abstract'
            elif name == 'References':
                section = 'references'
            else:
                section = name
                body.append(r'\section{' + inline(re.sub(r'^\d+\s+', '', name)) + '}')
            i += 1
            continue
        if line.startswith('### '):
            flush()
            body.append(r'\subsection{' + inline(re.sub(r'^[\d.]+\s+', '', line[4:].strip())) + '}')
            i += 1
            continue
        if line.startswith('**Figure '):
            flush()
            while i < len(lines) and lines[i].strip():
                i += 1
            continue
        if section == 'references':
            m = re.match(r'(\d+)\. (.*)', line)
            if m:
                references.append(m.group(2))
            i += 1
            continue
        if line.strip().startswith('$$'):
            flush()
            if line.strip().endswith('$$') and len(line.strip()) > 4:
                expr = line.strip()[2:-2].strip()
                i += 1
            else:
                math_lines = []
                i += 1
                while i < len(lines) and not lines[i].strip().startswith('$$'):
                    math_lines.append(lines[i].strip())
                    i += 1
                i += 1
                expr = ' '.join(math_lines)
            body.append(r'\[' + '\n' + expr + '\n' + r'\]')
            continue
        m = re.match(r'\*\*Table (\d+)\.\*\* (.*)', line)
        if m:
            flush()
            caption = [m.group(2)]
            i += 1
            while i < len(lines) and lines[i].strip() and not lines[i].startswith('|'):
                caption.append(lines[i].strip())
                i += 1
            while i < len(lines) and not lines[i].startswith('|'):
                i += 1
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append(lines[i])
                i += 1
            body.append(table(rows, ' '.join(caption), 'tab' + m.group(1)))
            continue
        if line.startswith('| '):
            flush()
            rows = []
            while i < len(lines) and lines[i].startswith('|'):
                rows.append(lines[i])
                i += 1
            body.append(table(rows, '', 'tab-x').replace(r'\caption{}', ''))
            continue
        if line.startswith('- '):
            flush()
            items = []
            while i < len(lines) and (lines[i].startswith('- ') or lines[i].startswith('  ')):
                if lines[i].startswith('- '):
                    items.append(lines[i][2:].strip())
                else:
                    items[-1] += ' ' + lines[i].strip()
                i += 1
            body.append('\\begin{itemize}\n' + '\n'.join(r'\item ' + inline(t) for t in items) + '\n\\end{itemize}')
            continue
        if line.startswith('  D_A = '):
            flush()
            body.append(r'\[ D_A = [\mathrm{nDCG}(A, s_3) - \mathrm{nDCG}(\mathrm{exact}, s_3)]'
                        r' - [\mathrm{nDCG}(A, s_1) - \mathrm{nDCG}(\mathrm{exact}, s_1)] \]')
            i += 1
            continue
        if not line.strip():
            flush()
        elif not line.startswith('# '):
            paragraph.append(line)
        i += 1
    flush()

    refs = '\n'.join(r'\bibitem{r' + str(n) + '} ' + inline(text, allow_urls=True)
                     for n, text in enumerate(references, 1))
    author = 'Anonymous Author(s)' if anonymous else 'Author'
    author_running = 'Anonymous' if anonymous else 'Author'
    institute = 'Anonymous Institution' if anonymous else 'Institution'
    kw_block = [r'\keywords{' + keywords + '}'] if keywords else []
    return '\n'.join([
        r'\documentclass[runningheads]{llncs}',
        r'\usepackage{amsmath,amssymb}',
        r'\usepackage{booktabs}',
        r'\usepackage{graphicx}',
        r'\usepackage{microtype}',
        r'\usepackage{xurl}',
        r'\usepackage{fontspec}',
        r'\setmainfont{lmroman10}[Extension=.otf, UprightFont=*-regular, BoldFont=*-bold, ItalicFont=*-italic, '
        r'BoldItalicFont=*-bolditalic]',
        r'\setmonofont{lmmono10}[Extension=.otf, UprightFont=*-regular]',
        r'\begin{document}',
        r'\title{' + inline(title) + '}',
        r'\titlerunning{Does the Index Matter Over Time?}',
        r'\author{' + author + '}',
        r'\authorrunning{' + author_running + '}',
        r'\institute{' + institute + '}',
        r'\maketitle',
        r'\begin{abstract}',
        '\n\n'.join(abstract),
        *kw_block,
        r'\end{abstract}',
        '\n\n'.join(body),
        r'\begin{thebibliography}{99}',
        refs,
        r'\end{thebibliography}',
        r'\end{document}',
        '',
    ])


def main():
    parser = argparse.ArgumentParser(description='Convert Paper B Markdown to Springer LNCS LaTeX.')
    parser.add_argument('source', nargs='?', default=str(HERE / 'manuscript-clef2027.md'))
    parser.add_argument('target', nargs='?', default=str(HERE / 'clef2027.tex'))
    parser.add_argument('--anonymous', action='store_true', help='Emit double-blind anonymous author/institute headers.')
    args = parser.parse_args()
    out = Path(args.target)
    out.write_text(convert(Path(args.source).read_text(encoding='utf-8'), anonymous=args.anonymous),
                   encoding='utf-8', newline='\n')
    print(out)


if __name__ == '__main__':
    main()
