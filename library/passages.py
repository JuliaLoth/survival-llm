"""Cutting text into the passages the library indexes (shared by build_library.py and myfiles.py)."""
import re


def trim(text, keep_indent=False):
    """Text without its surrounding blank space; keep_indent keeps the spaces that start its first line."""
    return text.strip("\n").rstrip() if keep_indent else text.strip()


def split_passages(text, target=1500, hard=3000, keep_indent=False):
    """Cut an article into ~1,500-character passages on paragraph boundaries; returns (heading, passage).
    keep_indent keeps the spaces that start a paragraph: in source code they carry meaning."""
    out, buf, size, heading, buf_heading = [], [], 0, "", ""
    for para in re.split(r"\n{2,}", text):
        para = trim(para, keep_indent)
        if not para:
            continue
        if para.startswith("#") and not keep_indent:  # in code, # starts a comment, not a heading
            if buf and size > 200:
                out.append((buf_heading, "\n\n".join(buf)))
                buf, size = [], 0
            heading = para.lstrip("#").strip()
            if not buf:
                buf_heading = heading
            buf.append(para)
            size += len(para) + 2
            continue
        pieces, start = [], 0
        while len(para) - start > hard:  # prose is cut after a sentence; code at a line break, so no line is split
            # Code takes any line break, however early: a short piece beats a split line.
            cut = para.rfind("\n" if keep_indent else ". ", start if keep_indent else start + target // 2, start + hard)
            cut = cut + (not keep_indent) if cut > start else start + hard
            pieces.append(trim(para[start:cut], keep_indent))
            start = cut
            while start < len(para) and (para[start] == "\n" if keep_indent else para[start].isspace()):
                start += 1
        pieces.append(para[start:])
        for piece in pieces:
            if buf and size + len(piece) > target:
                out.append((buf_heading, "\n\n".join(buf)))
                buf, size, buf_heading = [], 0, heading
            buf.append(piece)
            size += len(piece) + 2
    if buf:
        out.append((buf_heading, "\n\n".join(buf)))
    return out
