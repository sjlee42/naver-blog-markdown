#!/usr/bin/env python3
"""md2naver: turn a Markdown file into a paste payload for Naver SmartEditor ONE.

Only markup is translated. The words of the post are never reworded,
reordered, corrected or dropped. Two things are left out of the paste and
reported in "warnings" instead, because the editor cannot take them by paste:
  - YAML frontmatter (note metadata, not part of the post)
  - images (must be inserted with the editor's photo button)

Usage:
  python3 md2naver.py INPUT.md -o /tmp/naver_payload.json
  python3 md2naver.py INPUT.md --summary      # human-readable check

Output JSON keys:
  html            HTML to paste (keyboard.paste({text, html}))
  text            plain-text fallback for the clipboard
  expected_text   every visible character of the post, in order (for verification)
  expected_bold   text of every <b> outside tables, in order (for verification)
  headings        [{level, text}] lines to convert to the 소제목 style
  quotes          [[line, ...], ...] blockquote paragraphs, to convert to 인용구
  title_candidate text of a leading "# H1", or null
  warnings        things that were not pasted or need a manual step
"""
import argparse
import html as htmllib
import json
import re
import sys

FENCE = re.compile(r"^(\s*)(`{3,}|~{3,})(.*)$")
HEADING = re.compile(r"^\s{0,3}(#{1,6})\s+(.*?)(?:\s+#+)?\s*$")
HR = re.compile(r"^\s{0,3}((\*\s*){3,}|(-\s*){3,}|(_\s*){3,})$")
LIST = re.compile(r"^(\s*)([-*+]|\d{1,9}[.)])\s+(.*)$")
QUOTE = re.compile(r"^\s{0,3}>\s?(.*)$")
TABLE_SEP = re.compile(r"^\s*\|?\s*:?-+:?\s*(\|\s*:?-+:?\s*)*\|?\s*$")
SETEXT1 = re.compile(r"^\s{0,3}=+\s*$")
SETEXT2 = re.compile(r"^\s{0,3}-+\s*$")
IMAGE = re.compile(r"!\[([^\]]*)\]\(([^)]*)\)")


def esc(s):
    return htmllib.escape(s, quote=False)


def plain(h):
    return htmllib.unescape(re.sub(r"<[^>]+>", "", h.replace("<br>", "\n")))


class Converter:
    def __init__(self):
        self.warnings = []
        self.blocks = []  # {kind, html, plain, sep}
        self.headings = []
        self.quotes = []
        self.pending_blank = False

    # ---------- inline ----------
    def inline(self, s):
        tokens = []

        def keep(h):
            tokens.append(h)
            return f"\x00{len(tokens) - 1}\x00"

        def img(m):
            self.warnings.append({
                "type": "image_not_pasted",
                "alt": m.group(1),
                "src": m.group(2),
                "after_text": self._last_text(),
            })
            return keep("")

        s = IMAGE.sub(img, s)
        s = re.sub(r"(`+)(.+?)\1", lambda m: keep("<code>" + esc(m.group(2)) + "</code>"), s)
        s = re.sub(r"\\([\\`*_{}\[\]()#+\-.!~>|=])", lambda m: keep(esc(m.group(1))), s)
        s = re.sub(r"<(https?://[^>\s]+)>",
                   lambda m: keep(f'<a href="{esc(m.group(1))}">{esc(m.group(1))}</a>'), s)
        s = esc(s)
        s = re.sub(r'\[([^\]]+)\]\(([^)\s]+)(?:\s+"[^"]*")?\)',
                   lambda m: f'<a href="{m.group(2).replace(chr(34), "%22")}">{m.group(1)}</a>', s)
        s = re.sub(r"\*\*(?=\S)(.+?)(?<=\S)\*\*", r"<b>\1</b>", s)
        s = re.sub(r"(?<!\w)__(?=\S)(.+?)(?<=\S)__(?!\w)", r"<b>\1</b>", s)
        s = re.sub(r"~~(?=\S)(.+?)(?<=\S)~~", r"<s>\1</s>", s)
        s = re.sub(r"==(?=\S)(.+?)(?<=\S)==", r"<mark>\1</mark>", s)
        s = re.sub(r"(?<!\*)\*(?=[^\s*])(.+?)(?<=[^\s*])\*(?!\*)", r"<i>\1</i>", s)
        s = re.sub(r"(?<!\w)_(?=\S)(.+?)(?<=\S)_(?!\w)", r"<i>\1</i>", s)
        s = re.sub(r"\x00(\d+)\x00", lambda m: tokens[int(m.group(1))], s)
        return s

    def _last_text(self):
        for b in reversed(self.blocks):
            if b["plain"].strip():
                return b["plain"].strip()[-40:]
        return ""

    def add(self, kind, h, p):
        self.blocks.append({"kind": kind, "html": h, "plain": p, "sep": self.pending_blank})
        self.pending_blank = False

    # ---------- blocks ----------
    def para_html(self, lines):
        parts = []
        for ln in lines:
            ln = ln.rstrip()
            if ln.endswith("\\"):
                ln = ln[:-1]
            parts.append(self.inline(ln.strip()))
        return "<br>".join(parts)

    def flush_para(self, para):
        if not para:
            return
        inner = self.para_html(para)
        p = plain(inner)
        if not p.strip():
            return  # paragraph held only images; already reported
        self.add("p", f"<p>{inner}</p>", p)

    def add_heading(self, level, raw):
        inner = self.inline(raw.strip())
        p = plain(inner)
        self.headings.append({"level": level, "text": p})
        self.add("h", f"<p>{inner}</p>", p)

    def split_row(self, line):
        line = line.strip()
        if line.startswith("|"):
            line = line[1:]
        if line.endswith("|") and not line.endswith("\\|"):
            line = line[:-1]
        cells, cur, i = [], "", 0
        while i < len(line):
            if line[i] == "\\" and i + 1 < len(line) and line[i + 1] == "|":
                cur += "\\|"
                i += 2
                continue
            if line[i] == "|":
                cells.append(cur)
                cur = ""
            else:
                cur += line[i]
            i += 1
        cells.append(cur)
        return [c.strip() for c in cells]

    def add_table(self, rows):
        head, body = rows[0], rows[1:]
        hh = "".join(f"<th>{self.inline(c)}</th>" for c in head)
        bh = "".join("<tr>" + "".join(f"<td>{self.inline(c)}</td>" for c in r) + "</tr>" for r in body)
        h = f'<table border="1"><thead><tr>{hh}</tr></thead><tbody>{bh}</tbody></table>'
        self.add("table", h, plain(h))

    def add_list(self, items):
        out, stack = "", []
        for indent, ordered, content in items:
            tag = "ol" if ordered else "ul"
            if not stack or indent > stack[-1][0]:
                out += f"<{tag}>"
                stack.append((indent, tag))
            else:
                while len(stack) > 1 and indent < stack[-1][0]:
                    out += f"</li></{stack[-1][1]}>"
                    stack.pop()
                out += "</li>"
            out += f"<li>{content}"
        while stack:
            out += f"</li></{stack[-1][1]}>"
            stack.pop()
        self.add("list", out, plain(out))

    def add_quote(self, qlines):
        paras, cur = [], []
        for ln in qlines:
            if ln.strip() == "":
                if cur:
                    paras.append(cur)
                    cur = []
            else:
                cur.append(ln)
        if cur:
            paras.append(cur)
        htmls, texts = [], []
        for pl in paras:
            inner = self.para_html(pl)
            htmls.append(f"<p>{inner}</p>")
            texts.append(plain(inner))
        if not texts:
            return
        self.quotes.append(texts)
        self.add("quote", "".join(htmls), "".join(texts))

    def add_code(self, code_lines, info):
        ps = []
        for ln in code_lines:
            ln = ln.replace("\t", "    ")
            lead = len(ln) - len(ln.lstrip(" "))
            ps.append("<p>" + ("&nbsp;" * lead) + esc(ln.lstrip(" ")) + ("" if ln.strip() else "<br>") + "</p>")
        self.warnings.append({
            "type": "code_block_as_text",
            "lang": info.strip(),
            "first_line": code_lines[0] if code_lines else "",
        })
        self.add("code", "".join(ps), "".join(code_lines))

    # ---------- driver ----------
    def convert(self, md):
        lines = md.replace("\r\n", "\n").replace("\r", "\n").split("\n")
        if lines and lines[0].strip() == "---":
            for j in range(1, len(lines)):
                if lines[j].strip() in ("---", "..."):
                    self.warnings.append({"type": "frontmatter_skipped", "lines": j + 1})
                    lines = lines[j + 1:]
                    break

        i, n, para = 0, len(lines), []
        while i < n:
            line = lines[i].replace("\t", "    ")

            if line.strip() == "":
                self.flush_para(para)
                para = []
                self.pending_blank = True
                i += 1
                continue

            m = FENCE.match(line)
            if m:
                self.flush_para(para)
                para = []
                fence, code = m.group(2), []
                i += 1
                while i < n and not lines[i].strip().startswith(fence[0] * len(fence)):
                    code.append(lines[i])
                    i += 1
                i += 1
                self.add_code(code, m.group(3))
                continue

            if para and SETEXT1.match(line):
                self.add_heading(1, " ".join(x.strip() for x in para))
                para = []
                i += 1
                continue
            if para and SETEXT2.match(line):
                self.add_heading(2, " ".join(x.strip() for x in para))
                para = []
                i += 1
                continue

            m = HEADING.match(line)
            if m:
                self.flush_para(para)
                para = []
                self.add_heading(len(m.group(1)), m.group(2))
                i += 1
                continue

            if HR.match(line):
                self.flush_para(para)
                para = []
                self.add("hr", "<hr>", "")
                i += 1
                continue

            if "|" in line and i + 1 < n and "-" in lines[i + 1] and TABLE_SEP.match(lines[i + 1]):
                self.flush_para(para)
                para = []
                rows = [self.split_row(line)]
                i += 2
                while i < n and "|" in lines[i] and lines[i].strip():
                    rows.append(self.split_row(lines[i]))
                    i += 1
                self.add_table(rows)
                continue

            if QUOTE.match(line):
                self.flush_para(para)
                para = []
                q = []
                while i < n and QUOTE.match(lines[i]):
                    q.append(QUOTE.match(lines[i]).group(1))
                    i += 1
                self.add_quote(q)
                continue

            m = LIST.match(line)
            if m:
                self.flush_para(para)
                para = []
                items = []
                while i < n:
                    ln = lines[i].replace("\t", "    ")
                    lm = LIST.match(ln)
                    if lm:
                        indent = len(lm.group(1))
                        ordered = lm.group(2)[0].isdigit()
                        base = items[0] if items else None
                        if base and indent <= base[0] and ordered != base[1]:
                            break  # bullet list followed by numbered list: separate lists
                        items.append([indent, ordered, self.inline(lm.group(3).strip())])
                        i += 1
                        continue
                    if ln.strip() == "":
                        k = i + 1
                        while k < n and lines[k].strip() == "":
                            k += 1
                        if k < n and (LIST.match(lines[k].replace("\t", "    "))
                                      or lines[k].startswith(("  ", "\t"))):
                            i = k
                            continue
                        break
                    if ln.startswith("  ") and items:
                        items[-1][2] += "<br>" + self.inline(ln.strip())
                        i += 1
                        continue
                    break
                self.add_list([tuple(x) for x in items])
                continue

            para.append(line)
            i += 1
        self.flush_para(para)
        return self.result()

    def result(self):
        out = []
        for k, b in enumerate(self.blocks):
            if k > 0 and b["sep"] and self.blocks[k - 1]["kind"] != "h":
                out.append("<p><br></p>")
            out.append(b["html"])
        h = "".join(out)

        text_parts = []
        for b in self.blocks:
            if b["kind"] == "table":
                rows = re.findall(r"<tr>(.*?)</tr>", b["html"])
                for r in rows:
                    cells = re.findall(r"<t[hd]>(.*?)</t[hd]>", r)
                    text_parts.append("\t".join(plain(c) for c in cells))
            elif b["kind"] == "list":
                for li in re.split(r"<li>", b["html"])[1:]:
                    text_parts.append(plain(li.split("<ul>")[0].split("<ol>")[0]))
            elif b["kind"] != "hr":
                text_parts.append(b["plain"])
        bold = []
        for b in self.blocks:
            if b["kind"] != "table":
                bold += [plain(x) for x in re.findall(r"<b>(.*?)</b>", b["html"])]

        title = None
        if self.blocks and self.blocks[0]["kind"] == "h" and self.headings and self.headings[0]["level"] == 1:
            title = self.headings[0]["text"]
        if any(b["kind"] == "hr" for b in self.blocks):
            self.warnings.append({"type": "hr_check", "note": "check that --- became a divider"})

        return {
            "html": h,
            "text": "\n".join(text_parts),
            "expected_text": "".join(b["plain"] for b in self.blocks),
            "expected_bold": bold,
            "headings": self.headings,
            "quotes": self.quotes,
            "title_candidate": title,
            "warnings": self.warnings,
            "stats": {k: sum(1 for b in self.blocks if b["kind"] == k)
                      for k in ("p", "h", "list", "table", "quote", "code", "hr")},
        }


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("input")
    ap.add_argument("-o", "--output")
    ap.add_argument("--summary", action="store_true")
    a = ap.parse_args()
    with open(a.input, encoding="utf-8") as f:
        res = Converter().convert(f.read())
    if a.output:
        with open(a.output, "w", encoding="utf-8") as f:
            json.dump(res, f, ensure_ascii=False)
    if a.summary or not a.output:
        print(json.dumps({k: res[k] for k in ("title_candidate", "headings", "quotes", "stats", "warnings")},
                         ensure_ascii=False, indent=1))
        print("expected_bold:", res["expected_bold"])


if __name__ == "__main__":
    main()
