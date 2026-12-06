#!/usr/bin/env python3
"""News image for the make.fun 5 December 2026 bounty.

One 1024x1024 newspaper-style page: 42 verified stories in 7 region
groups, two big lead cards with hand-drawn pixel-art scenes, a grid
of 42 story cards whose strips are each a small pixel scene matched
to the story, a date-check strip and a navy footer. The leads are the
Fujian Jikeng Tunnel fire (26 killed) and Nvidia delaying its 10-Q
as Jensen Huang testified. No two neighbouring cards look alike:
each card's scene has three deterministic variants.

The build is fully deterministic and offline: Python 3.13 standard
library only, no Pillow, no fonts on disk, no network, no clock, no
randomness. Text is drawn from an embedded bitmap font (DejaVu
glyphs thresholded to one bit at build time) and the PNG is encoded
with zlib + struct. Running it twice writes the same bytes. It
writes entry.png next to this file (and to /output/entry.png when
that directory is writable).

Story facts and sources: SOURCES.md. Every story was first reported
5 December 2026 by the outlet named in its chip.
"""

import hashlib
import os
import struct
import zlib

# Canvas size, in pixels.
W = 1024
H = 1024

# Palette.
PAPER = (247, 243, 232)
CARD = (255, 255, 255)
INK = (20, 32, 46)
MUTED = (74, 85, 104)
NAVY = (15, 42, 68)
NAVY_DARK = (10, 28, 48)
GOLD = (255, 213, 74)
GOLD_DARK = (212, 160, 32)
RED = (180, 35, 24)
ORANGE = (232, 116, 24)
YELLOW = (250, 204, 60)
BORDER = (216, 210, 192)
WHITE = (255, 255, 255)
LIGHT = (238, 236, 228)
SKY_NIGHT = (16, 36, 64)
SKY_DUSK = (52, 74, 110)
GREY = (120, 128, 140)
DARK_GREY = (58, 64, 74)


class Canvas:
    """A 1024x1024 RGB page held as a bytearray, with PIL-like helpers."""

    def __init__(self, w, h, bg):
        self.w = w
        self.h = h
        self.buf = bytearray(bg) * (w * h)

    def set(self, x, y, c):
        if 0 <= x < self.w and 0 <= y < self.h:
            i = (y * self.w + x) * 3
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = c

    def fill(self, x, y, w, h, c):
        """Fill a w-by-h block at (x, y), clipped to the page."""
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.w, x + w)
        y1 = min(self.h, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.w + x0) * 3
            self.buf[i:i + len(row)] = row

    def box(self, x0, y0, x1, y1, fill=None, outline=None, width=1):
        """Rectangle with both corners inclusive, PIL-style."""
        if fill is not None:
            self.fill(x0, y0, x1 - x0 + 1, y1 - y0 + 1, fill)
        if outline is not None:
            for k in range(width):
                self.fill(x0 + k, y0 + k, x1 - x0 + 1 - 2 * k, 1, outline)
                self.fill(x0 + k, y1 - k, x1 - x0 + 1 - 2 * k, 1, outline)
                self.fill(x0 + k, y0 + k, 1, y1 - y0 + 1 - 2 * k, outline)
                self.fill(x1 - k, y0 + k, 1, y1 - y0 + 1 - 2 * k, outline)

    def text(self, x, y, s, font, colour):
        draw_text(self, x, y, s, font, colour)

    def text_w(self, s, font):
        return text_width(s, font)


class Cells:
    """A small RGB grid that blits with NEAREST for chunky pixels."""

    def __init__(self, cols, rows, bg):
        self.cols = cols
        self.rows = rows
        self.buf = bytearray(bg) * (cols * rows)

    def set(self, x, y, c):
        if 0 <= x < self.cols and 0 <= y < self.rows:
            i = (y * self.cols + x) * 3
            self.buf[i], self.buf[i + 1], self.buf[i + 2] = c

    def fill(self, x, y, w, h, c):
        x0 = max(0, x)
        y0 = max(0, y)
        x1 = min(self.cols, x + w)
        y1 = min(self.rows, y + h)
        if x1 <= x0 or y1 <= y0:
            return
        row = bytes(c) * (x1 - x0)
        for yy in range(y0, y1):
            i = (yy * self.cols + x0) * 3
            self.buf[i:i + len(row)] = row

    def blit(self, page, ox, oy, scale):
        """Copy each cell as a scale-by-scale block onto the page."""
        for gy in range(self.rows):
            for gx in range(self.cols):
                i = (gy * self.cols + gx) * 3
                c = (self.buf[i], self.buf[i + 1], self.buf[i + 2])
                page.fill(ox + gx * scale, oy + gy * scale,
                          scale, scale, c)

# ---- embedded bitmap fonts ----
# One string per variant. A glyph entry is
# ord:advance,left,top,width:rowhex,rowhex,... Rows are bitmasks,
# LSB = leftmost pixel. Empty glyph: ord:advance,0,0,0:
# The bitmaps are DejaVu glyphs thresholded to one bit at build
# time; no font file is read at run time (the grader image has none).
_FD_SANS_8 = '32:3,0,0,0:;33:3,1,2,1:1,1,1,1,0,1;34:4,0,2,3:7,7;35:7,0,1,6:1c,14,3e,14,3f,e,a;36:5,0,2,5:4,e,7,e,1c,f,4;37:8,0,2,7:27,17,1f,78,74,64;38:6,0,2,6:e,2,6,2f,1b,3e;39:2,0,2,2:3,3;40:3,0,1,3:6,2,2,3,2,2,6;41:3,1,1,2:1,1,3,3,3,1,1;42:4,0,2,4:f,6,6,f;43:7,1,3,5:4,4,1f,4,4;44:3,0,7,2:2,3;45:3,0,5,3:7;46:3,1,7,1:1;47:3,0,2,3:4,6,2,2,3,1,1;48:5,0,2,5:e,1b,1b,1b,1b,e;49:5,1,2,4:3,2,2,2,2,f;50:5,0,2,5:f,8,8,4,2,1f;51:5,0,2,5:f,18,8,e,18,f;52:5,0,2,5:c,c,a,b,1f,8;53:5,0,2,5:e,2,e,18,18,f;54:5,0,2,5:e,2,3,f,1a,e;55:5,0,2,5:1f,8,8,c,4,6;56:5,0,2,5:e,1b,1a,e,1b,e;57:5,0,2,5:e,1b,1e,18,18,e;58:3,1,4,1:1,0,0,1;59:3,0,4,2:2,0,0,2,3;60:7,1,3,5:18,7,7,18;61:7,1,4,5:1f,0,1f;62:7,1,3,5:3,1e,1c,3;63:4,0,2,4:f,c,4,6,0,6;64:8,0,2,8:3c,66,ff,ed,7f,26,3c;65:5,0,2,6:c,e,a,1a,1f,31;66:5,0,2,5:f,1b,1b,1f,13,1f;67:6,0,2,5:1e,12,3,3,12,1e;68:6,0,2,6:1f,33,33,33,33,1f;69:5,0,2,5:1f,3,3,1f,3,1f;70:5,0,2,4:f,3,3,f,3,3;71:6,0,2,6:1e,32,3b,33,32,1e;72:6,0,2,6:33,33,33,3f,33,33;73:2,0,2,2:3,3,3,3,3,3;74:2,-1,2,3:6,6,6,6,6,6,6,3;75:5,0,2,5:1b,f,7,7,b,13;76:4,0,2,5:3,3,3,3,3,1f;77:7,0,2,6:33,37,37,3f,2b,23;78:6,0,2,5:13,17,17,1b,1b,13;79:6,0,2,6:1e,32,23,23,32,1e;80:5,0,2,5:f,1b,f,3,3,3;81:6,0,2,6:1e,32,23,23,32,1e,10;82:6,0,2,5:f,1b,f,1b,13,13;83:5,0,2,5:1e,3,7,1c,18,f;84:5,0,2,5:1f,4,4,4,4,4;85:6,0,2,5:13,13,13,13,12,1e;86:5,0,2,6:31,13,1a,a,e,c;87:8,0,2,8:d9,db,5a,7e,66,66;88:5,0,2,5:12,e,c,c,1a,13;89:5,0,2,5:19,a,e,4,4,4;90:5,0,2,5:1f,18,c,4,2,1f;91:3,0,2,3:7,3,3,3,3,3,7;92:3,0,2,3:1,1,3,2,2,6,4;93:3,0,2,3:7,6,6,6,6,6,7;94:7,1,2,5:e,1b;95:4,0,9,4:f;96:4,1,2,1:1;97:5,0,4,4:e,e,b,e;98:5,0,1,5:3,3,3,f,1b,1b,f;99:4,0,4,4:e,3,3,e;100:5,0,1,5:18,18,18,1e,1b,1b,1e;101:5,0,4,5:e,1f,3,1e;102:3,0,1,3:6,2,2,7,2,2,2;103:5,0,4,5:1e,1b,1b,1e,8,e;104:5,0,1,5:3,3,3,f,1b,1b,1b;105:2,0,2,2:3,0,3,3,3,3;106:2,0,2,2:3,0,3,3,3,3,3,1;107:5,0,1,4:3,3,3,b,7,7,b;108:2,0,1,2:3,3,3,3,3,3,3;109:8,0,4,7:7f,5b,5b,5b;110:5,0,4,5:f,1b,1b,1b;111:5,0,4,5:e,1b,1b,e;112:5,0,4,5:f,1b,1b,f,3,3;113:5,0,4,5:1e,1b,1b,1e,18,18;114:3,0,4,4:f,3,3,3;115:4,0,4,4:f,3,c,f;116:3,0,3,3:3,7,3,3,6;117:5,0,4,5:1b,1b,1b,1e;118:5,0,4,5:19,a,e,6;119:7,0,4,6:2d,2f,36,16;120:5,0,4,4:b,6,e,b;121:5,0,4,5:1b,a,e,4,6,3;122:4,0,4,4:f,4,2,f;123:5,1,2,3:6,2,2,3,2,2,6;124:3,1,2,1:1,1,1,1,1,1,1,1;125:5,1,2,3:3,2,2,6,2,2,3;126:7,1,5,5:17,1d;176:4,1,2,2:3,3;209:6,0,1,5:c,13,17,17,1b,1b,13;241:5,0,2,5:e,e,f,1b,1b,1b;8211:4,0,6,4:f;8212:8,0,6,8:ff;8226:5,1,4,3:7,7;8230:8,1,7,6:2d;201:5,0,1,5:4,1f,3,3,1f,3,1f;233:5,0,2,5:c,0,e,1f,3,1e;237:2,0,2,2:2,0,3,3,3,3;8217:3,1,2,1:1,1;8220:4,0,2,4:e,7;8221:4,1,2,3:7,3;8216:3,0,2,2:2,3'
_FD_SANS_9 = '32:3,0,0,0:;33:4,1,2,2:3,3,3,3,1,0,3;34:4,1,2,3:7,7;35:8,0,2,7:28,28,7e,14,7f,14,1e;36:6,0,2,5:4,1e,6,e,1c,14,1f,4;37:9,0,2,8:66,2f,3f,fe,a8,ac,e4;38:7,0,2,7:e,16,6,6e,3b,33,7e;39:2,1,2,1:1,1;40:4,1,1,2:2,1,1,1,1,1,1,2;41:4,1,1,2:1,1,3,2,2,3,1,1;42:4,0,2,4:d,e,e,d;43:8,1,4,6:4,4,3f,4,4;44:3,1,8,1:1,1;45:3,0,6,3:7;46:3,1,8,1:1;47:3,0,2,3:4,4,2,2,2,3,1;48:6,0,2,5:e,1a,13,13,13,1a,e;49:6,1,2,4:7,6,6,6,6,6,f;50:6,0,2,5:e,1b,18,8,c,6,1f;51:6,0,2,5:1e,1a,18,1c,10,13,1e;52:6,0,2,6:18,1c,1c,1a,1b,3f,18;53:6,0,2,5:1e,2,2,1e,18,18,1f;54:6,0,2,5:1c,6,3,1f,13,12,1e;55:6,0,2,5:1f,18,8,8,c,4,4;56:6,0,2,5:1e,12,12,1e,13,13,1e;57:6,0,2,5:e,1b,1b,1e,10,18,e;58:3,1,4,1:1,0,0,0,1;59:3,1,4,1:1,0,0,0,1,1;60:8,1,4,6:30,1e,3,1e,30;61:8,1,5,6:3f,0,3f;62:8,1,4,6:3,1e,38,1e,3;63:5,0,2,4:f,8,c,4,6,0,6;64:9,0,3,9:7c,c6,fa,1ef,ef,fa,66,3c;65:6,0,2,6:c,c,1e,16,12,3f,23;66:6,1,2,5:f,9,9,f,19,19,f;67:6,0,2,6:3c,26,3,3,3,26,3c;68:7,1,2,6:f,19,31,31,31,19,f;69:6,1,2,4:f,1,1,f,1,1,f;70:5,1,2,4:f,1,1,f,1,1,1;71:7,0,2,7:3c,26,3,73,63,66,3c;72:7,1,2,5:11,11,11,1f,11,11,11;73:3,1,2,1:1,1,1,1,1,1,1;74:3,-1,2,3:4,4,4,4,4,4,4,6,3;75:6,1,2,5:19,d,7,3,7,d,19;76:5,1,2,4:1,1,1,1,1,1,f;77:8,1,2,6:33,33,3b,2f,2d,2d,21;78:7,1,2,5:13,13,17,15,1d,19,19;79:7,0,2,7:3c,36,63,63,63,36,3c;80:5,1,2,4:f,9,9,f,1,1,1;81:7,0,2,7:3c,36,63,63,63,36,1c,30;82:6,1,2,5:f,9,9,f,d,19,11;83:6,0,2,5:1e,13,3,1e,10,13,1e;84:6,0,2,6:3f,4,4,4,4,4,4;85:7,0,2,6:23,23,23,23,22,32,1e;86:6,0,2,6:21,33,12,16,1e,c,c;87:9,0,2,9:193,1bb,ba,aa,ee,ee,64;88:6,0,2,6:32,16,c,c,1c,12,33;89:6,0,2,5:13,1a,e,c,4,4,4;90:6,0,2,6:3f,10,18,c,4,2,3f;91:4,0,2,3:7,3,3,3,3,3,3,7;92:3,0,2,3:1,3,2,2,2,4,4;93:4,1,2,2:3,2,2,2,2,2,2,3;94:8,1,2,5:e,13;95:4,0,10,5:1f;96:4,1,2,2:1,2;97:6,0,4,5:e,18,1e,1b,1e;98:6,1,1,4:1,1,1,f,9,9,9,f;99:5,0,4,5:1e,3,3,3,1e;100:6,0,1,5:10,10,10,1e,1b,13,1b,1e;101:6,0,4,5:1e,13,1f,3,1e;102:3,0,1,4:e,2,2,7,2,2,2,2;103:6,0,4,5:1e,1b,13,1b,1e,18,e;104:6,1,1,4:1,1,1,f,9,9,9,9;105:2,1,2,1:1,0,1,1,1,1,1;106:2,0,2,2:2,0,2,2,2,2,2,3,3;107:5,1,1,4:1,1,1,d,7,3,7,d;108:2,1,1,1:1,1,1,1,1,1,1,1;109:9,1,4,7:7f,4d,49,49,49;110:6,1,4,4:f,9,9,9,9;111:6,0,4,5:1e,1b,13,1b,1e;112:6,1,4,4:f,9,9,9,f,1,1;113:6,0,4,5:1e,1b,13,1b,1e,10,10;114:4,1,4,3:7,1,1,1,1;115:5,0,4,4:e,3,e,8,f;116:4,0,3,4:2,f,2,2,2,e;117:6,0,4,5:13,13,13,1a,1e;118:5,0,4,5:13,1a,a,e,c;119:7,0,4,7:5b,5b,7e,36,36;120:5,0,4,5:1b,e,c,e,1b;121:5,0,4,5:13,1a,a,e,4,4,7;122:5,0,4,5:1f,8,4,2,1f;123:6,1,2,4:e,6,6,3,6,6,6,c;124:3,1,2,1:1,1,1,1,1,1,1,1,1;125:6,1,2,4:3,2,6,c,6,6,2,3;126:8,1,5,6:27,1d;176:4,1,2,3:7,5,7;209:7,1,0,5:e,0,13,13,17,15,1d,19,19;241:6,1,2,4:f,7,f,9,9,9,9;8211:4,0,6,4:f;8212:9,0,6,9:1ff;8226:5,1,4,3:7,7,7;8230:9,1,8,7:49;201:6,1,0,4:6,0,f,1,1,f,1,1,f;233:6,0,2,5:8,c,1e,13,1f,3,1e;237:2,1,2,2:3,1,1,1,1,1,1;8217:3,1,2,1:1,1;8220:5,1,2,3:5,7;8221:5,1,2,3:5,7;8216:3,1,2,1:1,1'
_FD_SANS_10 = '32:3,0,0,0:;33:4,1,3,2:3,3,3,3,3,0,3;34:5,1,3,3:5,5,5;35:8,0,3,8:78,28,fe,2c,7f,14,14;36:6,1,3,5:4,f,5,7,1e,1c,f,4;37:10,0,3,9:4e,6b,2b,1de,178,168,1c4;38:8,0,3,7:1c,16,6,4e,73,76,7e;39:3,1,3,1:1,1,1;40:4,1,2,2:2,3,1,1,1,1,1,3,2;41:4,1,2,2:1,3,2,2,2,2,2,3,1;42:5,0,3,5:1f,e,e,1f;43:8,1,3,7:c,c,c,7f,c,c,c;44:3,1,9,1:1,1;45:4,0,7,3:7;46:3,1,9,1:1;47:3,0,3,3:4,4,6,6,2,2,3,1;48:6,0,3,6:1e,36,33,33,33,36,1e;49:6,1,3,5:7,4,4,4,4,4,1f;50:6,0,3,6:1e,32,10,18,c,6,3f;51:6,1,3,5:f,19,18,e,18,19,f;52:6,0,3,6:18,1c,1e,1a,3f,18,18;53:6,0,3,6:1e,2,1e,30,30,30,1f;54:6,0,3,6:3c,6,2,1f,32,32,1e;55:6,1,3,5:1f,8,c,c,4,6,2;56:6,0,3,6:1e,32,32,1e,32,33,1e;57:6,0,3,6:1e,33,33,3e,30,18,1e;58:3,1,5,1:1,0,0,0,1;59:3,1,5,1:1,0,0,0,1,1;60:8,1,4,7:70,1e,3,1e,70;61:8,1,5,7:7f,0,7f;62:8,1,4,7:3,1e,70,1e,3;63:5,0,3,5:f,18,8,4,4,0,4;64:10,0,3,10:f8,18e,102,37a,14b,1fb,2,ce,78;65:7,0,3,7:c,1c,14,36,3e,23,63;66:7,1,3,5:1f,19,19,1f,11,11,1f;67:7,0,3,7:3c,66,3,3,3,66,3c;68:8,1,3,6:1f,31,21,21,21,31,1f;69:6,1,3,5:1f,1,1,1f,1,1,1f;70:6,1,3,4:f,1,1,f,1,1,1;71:8,0,3,7:3c,66,3,73,43,46,7c;72:8,1,3,6:31,31,31,3f,31,31,31;73:3,1,3,1:1,1,1,1,1,1,1;74:3,-1,3,3:4,4,4,4,4,4,4,6,7;75:7,1,3,6:19,d,7,7,d,19,31;76:6,1,3,5:1,1,1,1,1,1,1f;77:9,1,3,7:63,73,77,75,7d,6d,61;78:7,1,3,6:33,33,37,3d,39,39,31;79:8,0,3,8:3c,66,43,c3,43,66,3c;80:6,1,3,5:f,19,19,f,1,1,1;81:8,0,3,8:3c,66,43,c3,43,66,3c,20;82:7,1,3,6:f,19,19,f,19,11,31;83:6,0,3,6:1e,33,2,1e,30,33,1e;84:6,0,3,6:3f,c,c,c,c,c,c;85:7,1,3,6:31,31,31,31,31,13,1e;86:7,0,3,7:63,23,32,36,14,1c,c;87:10,0,3,10:333,133,13a,1fe,1ce,ce,cc;88:7,0,3,6:22,36,1c,c,1c,36,23;89:6,0,3,6:33,12,1e,c,c,c,c;90:7,0,3,7:7f,30,18,8,4,2,7f;91:4,1,2,2:3,1,1,1,1,1,1,1,3;92:3,0,3,3:1,3,2,2,6,6,4,4;93:4,1,2,2:3,2,2,2,2,2,2,2,3;94:8,1,3,6:c,1e,33;95:5,0,11,5:1f;96:5,1,2,2:1,2;97:6,0,5,6:1e,10,1e,33,3e;98:6,1,2,5:1,1,1,f,1b,11,1b,f;99:6,0,5,5:1e,3,3,3,1e;100:6,0,2,6:30,30,30,3e,33,33,33,3e;101:6,0,5,6:1e,32,3f,3,3e;102:4,0,2,4:e,2,2,f,2,2,2,2;103:6,0,5,6:3e,33,33,33,3e,10,1e;104:6,1,2,5:1,1,1,f,1b,19,19,19;105:3,1,2,1:1,0,0,1,1,1,1,1;106:3,0,2,2:2,0,0,2,2,2,2,2,2,3;107:6,1,2,5:1,1,1,d,7,3,5,19;108:3,1,2,1:1,1,1,1,1,1,1,1;109:10,1,5,8:ff,db,99,99,99;110:6,1,5,5:f,1b,19,19,19;111:6,0,5,6:1e,33,33,33,1e;112:6,1,5,5:f,1b,11,1b,f,1,1;113:6,0,5,6:3e,33,33,33,3e,30,30;114:4,1,5,3:7,3,1,1,1;115:5,0,5,5:1e,3,e,18,1f;116:4,0,3,4:2,2,f,2,2,2,e;117:6,1,5,5:19,19,19,19,1f;118:6,0,5,6:33,12,1e,e,c;119:8,0,5,8:db,da,7a,6e,66;120:6,0,5,5:12,1e,c,1e,13;121:6,0,5,6:33,12,1e,c,c,4,6;122:5,0,5,5:1f,8,4,2,1f;123:6,1,2,4:c,4,6,6,3,6,6,4,c;124:3,1,2,1:1,1,1,1,1,1,1,1,1,1;125:6,1,2,4:7,6,6,6,c,6,6,6,7;126:8,1,6,7:6f,39;176:5,1,3,3:7,5,7;209:7,1,0,6:1e,e,0,33,33,37,3d,39,39,31;241:6,1,2,5:e,f,0,f,1b,19,19,19;8211:5,0,7,5:1f;8212:10,0,7,10:3ff;8226:6,1,5,4:6,f,6;8230:10,1,9,8:99;201:6,1,1,5:4,0,1f,1,1,1f,1,1,1f;233:6,0,2,6:18,8,0,1e,32,3f,3,3e;237:3,1,2,2:3,1,0,1,1,1,1,1;8217:3,1,3,2:3,1;8220:5,1,3,3:5,5;8221:5,1,3,4:f,5;8216:3,1,3,1:1,1'
_FD_SANSBOLD_10 = '32:3,0,0,0:;33:5,1,3,2:3,3,3,3,0,3,3;34:5,1,3,4:d,d,d;35:8,0,3,8:78,68,fe,2c,7f,34,16;36:7,1,3,5:4,1f,7,1f,1f,1c,1f,4;37:10,0,3,10:ce,6b,2b,1fe,350,358,1cc;38:9,0,3,8:3c,e,c,de,ff,76,fe;39:3,1,3,1:1,1,1;40:5,1,2,3:6,3,3,3,3,3,3,3,6;41:5,1,2,3:3,3,7,6,6,6,7,3,3;42:5,0,3,5:4,1f,1e,1e,1f,4;43:8,1,3,7:c,c,c,7f,c,c,c;44:4,0,8,3:6,6,3;45:4,0,6,4:f;46:4,1,8,2:3,3;47:4,0,3,4:c,4,6,6,2,2,3,3;48:7,0,3,7:3e,36,77,77,77,36,3e;49:7,1,3,6:f,c,c,c,c,c,3f;50:7,1,3,5:1f,18,18,1c,e,7,1f;51:7,0,3,6:3e,30,30,3c,30,30,3f;52:7,0,3,7:38,3c,3e,3b,7f,38,38;53:7,0,3,6:3e,6,3e,30,30,30,3f;54:7,0,3,7:3c,6,3e,37,77,36,3c;55:7,0,3,6:3f,30,38,18,1c,c,e;56:7,0,3,7:3e,36,36,3e,37,77,3e;57:7,0,3,7:1e,36,37,77,3e,30,1e;58:4,1,5,2:3,3,0,3,3;59:4,0,5,3:6,6,0,6,6,3;60:8,1,4,7:70,3c,f,f,3c,70;61:8,1,5,7:7f,0,7f;62:8,1,4,6:3,1f,38,38,1f,3;63:6,0,3,5:1f,18,1c,e,0,e,e;64:10,0,3,10:f8,1ce,1fe,17a,34b,1fb,fe,ce,78;65:8,0,3,8:1c,3c,3c,76,7e,67,e3;66:8,1,3,6:1f,3b,3b,1f,33,33,3f;67:7,0,3,7:7c,6e,7,7,7,4e,7c;68:8,1,3,7:1f,3b,73,63,73,3b,1f;69:7,1,3,5:1f,3,3,1f,3,3,1f;70:7,1,3,5:1f,3,3,1f,3,3,3;71:8,0,3,8:7c,4e,7,f7,e7,ee,fc;72:8,1,3,7:73,73,73,7f,73,73,73;73:4,1,3,2:3,3,3,3,3,3,3;74:4,-1,3,4:c,c,c,c,c,c,c,e,7;75:8,1,3,7:73,1b,f,f,1f,3b,73;76:6,1,3,5:3,3,3,3,3,3,1f;77:10,1,3,8:e7,e7,ff,ff,df,db,c3;78:8,1,3,7:77,77,7f,7f,7b,7b,73;79:8,0,3,8:7c,ee,c7,c7,c7,ee,7c;80:7,1,3,6:1f,3b,33,3b,1f,3,3;81:8,0,3,8:7c,ee,c7,c7,c7,ee,7c,60;82:8,1,3,6:1f,3b,3b,3b,1f,3b,33;83:7,1,3,6:1f,13,3,1f,3c,39,1f;84:7,0,3,7:7f,1c,1c,1c,1c,1c,1c;85:8,1,3,6:33,33,33,33,33,33,3e;86:8,0,3,8:e3,67,66,7e,3c,3c,1c;87:11,0,3,11:673,777,376,3de,3de,3de,1dc;88:8,0,3,7:67,7e,3c,1c,3c,7e,67;89:7,0,3,7:67,76,3e,1c,1c,1c,1c;90:7,0,3,7:7f,70,38,1c,e,7,7f;91:5,1,2,3:7,3,3,3,3,3,3,3,7;92:4,0,3,4:3,3,2,2,6,6,4,c;93:5,0,2,4:f,c,c,c,c,c,c,c,f;94:8,1,3,6:1c,1e,33;95:5,0,11,5:1f;96:5,1,2,2:1,3;97:7,0,5,6:3e,30,3e,37,3e;98:7,1,2,6:3,3,3,1f,3b,33,3b,1f;99:6,0,5,6:3e,7,7,7,3e;100:7,0,2,7:70,70,70,7e,77,77,77,7e;101:7,0,5,7:3e,37,7f,7,3e;102:4,0,2,5:1e,6,6,1f,6,6,6,6;103:7,0,5,7:7e,77,77,77,7e,30,3e;104:7,1,2,6:3,3,3,1f,3b,3b,3b,3b;105:3,1,2,2:3,3,0,3,3,3,3,3;106:3,-1,2,4:c,c,0,c,c,c,c,c,e,7;107:7,1,2,6:3,3,3,1b,f,f,1f,3b;108:3,1,2,2:3,3,3,3,3,3,3,3;109:10,1,5,9:ff,1fb,19b,19b,19b;110:7,1,5,6:1f,3b,3b,3b,3b;111:7,0,5,7:3e,37,77,37,3e;112:7,1,5,6:1f,3b,33,3b,1f,3,3;113:7,0,5,7:7e,77,77,77,7e,70,70;114:5,1,5,4:f,3,3,3,3;115:6,0,5,6:1e,f,1e,38,1f;116:5,0,3,5:6,6,1f,6,6,6,1e;117:7,0,5,7:77,77,77,76,7e;118:7,0,5,6:33,36,3e,1e,1c;119:9,0,5,9:1bb,1fe,fe,ee,ee;120:6,0,5,6:37,1e,1c,1e,37;121:7,0,5,6:33,36,3e,1e,1c,c,e;122:6,0,5,6:3f,1c,e,7,3f;123:7,1,2,5:1c,c,e,e,7,e,e,c,1c;124:4,1,2,2:3,3,3,3,3,3,3,3,3,3;125:7,1,2,5:7,e,e,e,1c,e,e,e,7;126:8,1,6,7:6f,39;176:5,1,3,3:7,5,7;209:8,1,0,7:1e,1e,0,77,77,7f,7f,7b,7b,73;241:7,1,2,6:1e,e,0,1f,3b,3b,3b,3b;8211:5,0,6,5:1f;8212:10,0,6,10:3ff;8226:6,1,5,4:e,f,f,e;8230:10,1,8,8:db,db;201:7,1,1,5:c,0,1f,3,3,1f,3,3,1f;233:7,0,2,7:10,18,0,3e,37,7f,7,3e;237:3,1,2,3:6,3,0,3,3,3,3,3;8217:4,0,3,3:6,6,3;8220:7,1,3,5:1a,1f,f;8221:7,1,3,5:1b,1b,f;8216:4,1,3,2:2,3,3'
_FD_SANSBOLD_13 = '32:5,0,0,0:;33:6,2,4,2:3,3,3,3,3,3,0,3,3;34:7,1,4,5:1b,1b,1b,1b;35:11,1,4,9:d8,d8,1ff,6c,6c,1ff,36,36,36;36:9,1,4,7:8,3e,6f,f,3f,7e,78,6b,3f,8,8;37:13,0,4,13:31e,1bf,1b3,ff,fde,1fe0,19b0,1fb0,f18;38:11,1,4,10:3c,6e,e,39e,1bf,1f3,1f3,1e7,3fe;39:4,1,4,2:3,3,3,3;40:6,1,3,4:e,e,6,7,7,7,7,7,7,6,e,e;41:6,1,3,4:3,7,6,e,e,e,e,e,e,6,7,3;42:7,0,4,7:8,6f,3e,3e,6f,8;43:11,1,5,9:18,18,18,1ff,1ff,18,18,18;44:5,1,11,3:7,7,3,3;45:5,0,8,5:1f,1f;46:5,1,11,3:7,7;47:5,0,4,5:18,18,c,c,c,6,6,6,3,3,3;48:9,0,4,9:7c,ee,c6,1c7,1c7,1c7,c6,ee,7c;49:9,1,4,7:1f,1c,1c,1c,1c,1c,1c,1c,7f;50:9,1,4,7:3e,73,70,70,78,3c,1e,f,7f;51:9,1,4,7:3e,73,70,70,3e,70,70,71,3f;52:9,0,4,9:70,78,7c,7e,77,1ff,70,70,70;53:9,1,4,7:7f,7,7,3f,73,70,70,73,3f;54:9,1,4,8:3c,6f,7,3f,77,e7,e7,77,3e;55:9,1,4,7:7f,70,78,38,38,1c,1c,e,e;56:9,1,4,7:3e,77,77,77,3e,77,63,77,3e;57:9,0,4,8:7c,ee,e6,e7,ee,fc,e0,f6,3c;58:5,1,6,3:7,7,0,0,0,7,7;59:5,1,6,3:7,7,0,0,0,7,7,7,3;60:11,1,5,9:1c0,1f8,3e,f,3e,1f8,1c0;61:11,1,6,9:1ff,1ff,0,0,1ff,1ff;62:11,1,5,9:7,3f,f8,1e0,f8,3f,7;63:8,1,4,6:1f,39,38,3c,1e,e,0,e,e;64:13,1,4,11:1f8,38e,607,6fb,4d9,6d9,7d9,3fb,7,18e,1f8;65:10,0,4,10:78,78,fc,fc,1dc,1ce,1fe,387,387;66:10,1,4,8:7f,e7,e7,e7,7f,e7,e7,e7,7f;67:10,0,4,9:1f8,19e,e,f,7,f,e,19e,1f8;68:11,1,4,9:7f,e7,1c7,1c7,1c7,1c7,1c7,e7,7f;69:9,1,4,7:7f,7,7,7,7f,7,7,7,7f;70:9,1,4,7:7f,7,7,7,7f,7,7,7,7;71:11,0,4,10:3f8,31e,e,f,3c7,38f,38e,39e,3f8;72:11,1,4,9:1c7,1c7,1c7,1c7,1ff,1c7,1c7,1c7,1c7;73:5,1,4,3:7,7,7,7,7,7,7,7,7;74:5,-1,4,5:1c,1c,1c,1c,1c,1c,1c,1c,1c,1c,1e,f;75:10,1,4,9:1e7,f7,7f,3f,1f,3f,7f,f7,1c7;76:8,1,4,7:7,7,7,7,7,7,7,7,7f;77:13,1,4,11:78f,78f,7df,7df,7ff,777,777,707,707;78:11,1,4,9:1c7,1cf,1df,1df,1ff,1f7,1f7,1e7,1e7;79:11,0,4,11:1f8,3de,38e,78f,707,78f,38e,3de,1fc;80:10,1,4,8:7f,e7,e7,e7,e7,7f,7,7,7;81:11,0,4,11:1f8,3de,38e,78f,707,78f,38e,3de,1f8,1c0,380;82:10,1,4,9:7f,f7,e7,e7,77,7f,f7,e7,1c7;83:9,1,4,8:7e,67,7,1f,7f,fc,e0,73,7f;84:9,0,4,9:1ff,38,38,38,38,38,38,38,38;85:11,1,4,9:1c7,1c7,1c7,1c7,1c7,1c7,1c7,e7,7e;86:10,0,4,10:387,387,1ce,1ce,1cc,fc,fc,78,78;87:14,0,4,14:39c7,39e7,39ee,1dee,1fee,1f7e,1f3c,f3c,f3c;88:10,0,4,10:3cf,1ce,fc,78,78,fc,fc,1ce,387;89:9,0,4,9:1c7,1ce,fe,7c,78,38,38,38,38;90:9,0,4,9:1ff,1e0,f0,78,78,3c,1e,f,1ff;91:6,1,3,4:f,7,7,7,7,7,7,7,7,7,7,f;92:5,0,4,5:3,3,3,6,6,6,c,c,c,18,18;93:6,1,3,4:f,e,e,e,e,e,e,e,e,e,e,f;94:11,1,4,8:38,7c,ee,c7;95:6,0,15,7:7f;96:6,1,3,3:3,6;97:9,0,6,8:7e,e0,e0,fe,e7,e7,fe;98:9,1,3,8:7,7,7,7f,77,e7,e7,e7,77,7f;99:8,0,6,7:7c,4e,7,7,7,4e,7c;100:9,0,3,9:1c0,1c0,1c0,1fc,1ee,1c7,1c7,1c7,1ee,1fc;101:9,0,6,8:7c,ee,c7,ff,7,ce,7c;102:6,0,3,6:3c,e,e,3f,e,e,e,e,e,e;103:9,0,6,9:1fc,1ee,1c7,1c7,1c7,1ee,fc,e0,e6,7c;104:9,1,3,8:7,7,7,7f,77,e7,e7,e7,e7,e7;105:4,1,3,3:7,7,0,7,7,7,7,7,7,7;106:4,-1,3,5:1c,1c,0,1c,1c,1c,1c,1c,1c,1c,1c,c,f;107:9,1,3,8:7,7,7,77,3f,1f,1f,3f,7f,f7;108:4,1,3,3:7,7,7,7,7,7,7,7,7,7;109:14,1,6,12:7ff,ef7,e77,e77,e77,e77,e77;110:9,1,6,8:7f,77,e7,e7,e7,e7,e7;111:9,0,6,9:7c,ee,1c7,1c7,1c7,ee,7c;112:9,1,6,8:7f,77,e7,e7,e7,77,7f,7,7,7;113:9,0,6,9:1fc,1ee,1c7,1c7,1c7,1ee,1fc,1c0,1c0,1c0;114:6,1,6,6:3f,7,7,7,7,7,7;115:8,0,6,7:3e,66,1f,7e,78,72,7e;116:6,0,4,6:e,e,3f,e,e,e,e,e,3c;117:9,1,6,7:67,67,67,67,67,77,7f;118:8,0,6,8:c7,e6,ee,7e,7c,3c,38;119:12,0,6,12:e67,6f6,7fe,7fe,7fe,39c,39c;120:8,0,6,8:e7,7e,3c,3c,7c,7e,e7;121:8,0,6,8:c7,e6,ee,7e,7c,7c,38,38,18,1e;122:8,0,6,7:7f,70,78,3c,1e,f,7f;123:9,1,3,7:78,1c,1c,1c,1c,f,1c,1c,1c,1c,1c,78;124:5,1,3,2:3,3,3,3,3,3,3,3,3,3,3,3,3;125:9,1,3,7:f,1c,1c,1c,1c,78,1c,1c,1c,1c,1c,f;126:11,1,8,9:19e,1ff,f3;176:6,1,3,5:e,1b,1b,e;209:11,1,1,9:7c,34,0,1c7,1cf,1df,1df,1ff,1f7,1f7,1e7,1e7;241:9,1,3,8:2c,3e,0,7f,77,e7,e7,e7,e7,e7;8211:6,0,8,6:3f,3f;8212:13,0,8,13:1fff,1fff;8226:8,2,6,5:f,f,1f,f,f;8230:13,1,11,11:777,777;201:9,1,1,7:18,c,0,7f,7,7,7,7f,7,7,7,7f;233:9,0,3,8:60,30,0,7c,ee,c7,ff,7,ce,7c;237:4,1,3,4:e,6,0,7,7,7,7,7,7,7;8217:5,1,4,3:7,7,3,3;8220:9,1,4,6:36,36,3f,3f;8221:9,1,4,6:36,36,37,1b;8216:5,1,4,3:6,6,7,7'
_FD_SANSBOLD_16 = '32:6,0,0,0:;33:7,2,3,3:7,7,7,7,7,7,7,7,0,7,7,7;34:8,1,3,6:37,37,37,37;35:13,1,3,12:330,330,3b8,ffe,ffe,198,1d8,7ff,7ff,cc,ec,6e;36:11,1,3,9:30,30,fe,1ff,1ff,37,ff,1fc,1f0,1f3,1ff,fe,30,30;37:16,0,3,16:1c3e,c76,677,777,376,1be,7d80,6ec0,eee0,ee60,6e30,7c30;38:14,1,3,12:f8,1fc,19c,1c,3c,e7e,eff,7e7,7c7,7cf,7ff,ffc;39:5,1,3,3:7,7,7,7;40:7,1,3,5:1c,1c,e,e,f,7,7,7,7,f,e,e,1c,1c;41:7,1,3,5:7,e,e,1e,1c,1c,1c,1c,1c,1c,1e,e,e,7;42:8,0,3,8:18,db,fe,3c,fe,db,18;43:13,1,5,11:70,70,70,70,7ff,7ff,70,70,70,70;44:6,1,12,4:f,f,f,7,3;45:7,1,9,5:1f,1f;46:6,1,12,4:f,f,f;47:6,0,3,6:30,38,18,18,1c,c,c,e,6,6,6,3,3;48:11,1,3,10:7c,fe,1ef,1c7,3c7,3c7,3c7,3c7,1c7,1ef,fe,7c;49:11,2,3,8:3f,3f,3f,3c,3c,3c,3c,3c,3c,3c,ff,ff;50:11,1,3,9:7e,ff,1e3,1e0,1e0,e0,f0,78,3e,f,1ff,1ff;51:11,1,3,9:fe,1ff,1e3,1e0,fc,fc,1e0,1e0,1e0,1e3,ff,7e;52:11,0,3,11:1e0,1f0,1f8,1f8,1dc,1cc,1ce,1c7,7ff,7ff,1c0,1c0;53:11,1,3,9:ff,ff,7,7,7f,1ff,1e7,1c0,1c0,1e3,ff,7e;54:11,1,3,10:f8,1fe,19e,f,ff,1ff,1cf,3cf,1cf,1cf,1fe,fc;55:11,1,3,9:1ff,1ff,1e0,e0,f0,70,78,78,38,3c,1c,1e;56:11,1,3,9:fe,1ff,1ef,1ef,fe,fe,1ef,1c7,1c7,1ef,1ff,fe;57:11,1,3,9:7c,ff,1ef,1c7,1c7,1ef,1ff,1fe,1c0,1f3,ff,7e;58:6,2,6,3:7,7,7,0,0,0,7,7,7;59:6,1,6,4:e,e,e,0,0,0,e,e,f,7,3;60:13,1,5,11:600,7c0,3f8,7e,f,7e,3f8,7c0,600;61:13,1,7,11:7ff,7ff,0,0,7ff,7ff;62:13,1,5,11:7,3f,fc,7f0,780,7f0,fc,3f,7;63:9,1,3,7:3e,7f,73,70,78,3c,1c,1e,0,1e,1e,1e;64:16,1,3,14:3f0,e3c,1c0e,1fe6,3773,3733,373b,373b,3733,1f73,fe6,e,e3c,7f0;65:12,0,3,12:f0,1f0,1f8,3f8,3fc,3bc,79c,79e,7fe,ffe,f0f,e0f;66:12,1,3,10:ff,1ff,3cf,3cf,3cf,1ff,1ff,3cf,38f,3cf,3ff,1ff;67:12,1,3,10:3f8,3fe,31f,f,7,7,7,7,f,31f,3fe,3f8;68:13,1,3,12:ff,3ff,7cf,78f,f0f,f0f,f0f,f0f,78f,7cf,3ff,ff;69:11,1,3,9:1ff,1ff,f,f,f,1ff,1ff,f,f,f,1ff,1ff;70:11,1,3,9:1ff,1ff,f,f,f,1ff,1ff,f,f,f,f,f;71:13,1,3,11:3f8,7fe,71f,f,7,7,7c7,7c7,70f,71f,7fe,3f8;72:13,1,3,11:70f,70f,70f,70f,70f,7ff,7ff,70f,70f,70f,70f,70f;73:6,1,3,4:f,f,f,f,f,f,f,f,f,f,f,f;74:6,-1,3,6:3c,3c,3c,3c,3c,3c,3c,3c,3c,3c,3c,3c,3e,1f,f;75:12,1,3,12:78f,3cf,1ef,ff,7f,3f,7f,ff,1ff,3ef,7cf,f8f;76:10,1,3,9:f,f,f,f,f,f,f,f,f,f,1ff,1ff;77:16,1,3,14:3e1f,3e1f,3f3f,3f3f,3f3f,3fff,3fff,3def,3def,3ccf,3c0f,3c0f;78:13,1,3,11:70f,71f,71f,73f,73f,77f,77f,7ef,7ef,7cf,78f,78f;79:14,1,3,12:1f8,3fe,79f,f0f,f07,f07,f07,f07,f0f,79f,3fe,1f8;80:12,1,3,10:1ff,3ff,3cf,38f,38f,3cf,3ff,1ff,f,f,f,f;81:14,1,3,12:1f8,3fe,79f,f0f,f07,f07,f07,f07,f0f,79f,3fe,1f8,3c0,780;82:12,1,3,11:ff,1ff,3cf,3cf,1cf,1ff,1ff,1ef,3cf,3cf,78f,78f;83:12,1,3,10:1fc,1fe,1cf,7,1f,ff,1fe,3f0,3c0,1c7,1ff,ff;84:11,0,3,11:7ff,7ff,70,70,70,70,70,70,70,70,70,70;85:13,1,3,11:78f,78f,78f,78f,78f,78f,78f,78f,78f,3de,3fe,1fc;86:12,0,3,12:e0f,f0f,f0e,71e,79e,79c,3bc,3fc,3f8,1f8,1f0,f0;87:18,0,3,17:1c78f,1c78e,1e78e,1e7ce,efde,eede,eedc,fcfc,7cfc,7cfc,7c78,7878;88:12,0,3,12:f0e,79e,3bc,3fc,1f8,1f0,1f0,1f8,3fc,79c,71e,f0f;89:12,0,3,12:f0f,78e,39e,3fc,1fc,1f8,f0,f0,f0,f0,f0,f0;90:12,0,3,11:7fe,7fe,7c0,3c0,1e0,f0,78,7c,3c,1e,7ff,7ff;91:7,1,3,6:3f,3f,7,7,7,7,7,7,7,7,7,7,3f,3f;92:6,0,3,6:3,3,6,6,6,e,c,c,1c,18,18,38,30;93:7,1,3,5:1f,1f,1c,1c,1c,1c,1c,1c,1c,1c,1c,1c,1f,1f;94:13,2,3,10:78,fc,1ee,387;95:8,0,18,8:ff;96:8,1,2,4:7,6,c;97:11,0,6,10:fe,1fe,3c0,3fc,3fe,3cf,3cf,3fe,3fc;98:11,1,3,10:7,7,7,ff,1ff,3cf,3cf,387,3cf,3cf,1ff,ff;99:9,0,6,9:f8,1fe,19e,e,f,e,19e,1fe,f8;100:11,0,3,10:380,380,380,3fc,3fe,3de,38e,38f,38e,3de,3fe,3fc;101:11,0,6,10:f8,1fe,38e,3fe,3ff,e,31e,3fe,1f8;102:7,0,3,7:7c,7c,1e,7f,7f,1e,1e,1e,1e,1e,1e,1e;103:11,0,6,10:3fc,3fe,3de,38e,38f,38e,3de,3fe,3fc,3c4,3fc,1fc;104:11,1,3,9:7,7,7,ff,1ff,1cf,1cf,1c7,1c7,1c7,1c7,1c7;105:5,1,3,3:7,7,0,7,7,7,7,7,7,7,7,7;106:5,-1,3,5:1c,1c,0,1c,1c,1c,1c,1c,1c,1c,1c,1c,1c,1f,f;107:11,1,3,10:7,7,7,1c7,e7,7f,3f,3f,7f,f7,1e7,3c7;108:5,1,3,3:7,7,7,7,7,7,7,7,7,7,7,7;109:17,1,6,15:1eff,3fff,7bef,79cf,79c7,79c7,79c7,79c7,79c7;110:11,1,6,9:ff,1ff,1cf,1cf,1c7,1c7,1c7,1c7,1c7;111:11,0,6,11:f8,3fe,3de,38e,78f,38e,3de,3fe,f8;112:11,1,6,10:ff,1ff,3cf,3cf,387,3cf,3cf,1ff,ff,7,7,7;113:11,0,6,10:3fc,3fe,3de,38e,38f,38e,3de,3fe,3fc,380,380,380;114:8,1,6,7:77,7f,f,f,7,7,7,7,7;115:10,1,6,8:7e,7f,67,1f,7f,f8,e3,ff,7e;116:8,0,4,8:1e,1e,ff,ff,1e,1e,1e,1e,1e,7c,7c;117:11,1,6,9:1c7,1c7,1c7,1c7,1c7,1c7,1ef,1ff,1fe;118:10,0,6,10:38f,38e,3ce,1de,1dc,fc,fc,f8,78;119:15,0,6,14:39cf,39ce,39ee,3fee,1ffe,1f7c,1f7c,1f7c,f3c;120:10,0,6,10:3cf,1de,fc,f8,78,fc,1fc,1de,3cf;121:10,0,6,10:387,38e,1ce,1de,1dc,fc,f8,78,70,78,3e,1e;122:9,0,6,9:1fe,1fe,e0,f0,78,3c,1e,1ff,1ff;123:11,2,3,8:f8,f8,3c,1c,1c,1c,1c,1f,1f,1c,1c,1c,3c,fc,f8;124:6,2,3,2:3,3,3,3,3,3,3,3,3,3,3,3,3,3,3,3;125:11,2,3,8:f,1f,1c,1c,1c,1c,3c,f8,f8,3c,1c,1c,1c,1f,f;126:13,1,9,11:67e,7ff,3e3;176:8,1,3,6:1e,33,33,33,1e;209:13,1,-1,11:b8,f8,ec,0,70f,71f,71f,73f,73f,77f,77f,7ef,7ef,7cf,78f,78f;241:11,1,2,9:d8,fc,7c,0,ff,1ff,1cf,1cf,1c7,1c7,1c7,1c7,1c7;8211:8,1,9,6:3f,3f;8212:16,1,9,14:3fff,3fff;8226:10,2,6,6:1e,3f,3f,3f,3f,1e;8230:16,1,12,14:39e7,39e7,39e7;201:11,1,0,9:70,38,0,1ff,1ff,f,f,f,1ff,1ff,f,f,f,1ff,1ff;233:11,0,2,10:1c0,e0,60,0,f8,1fe,38e,3fe,3ff,e,31e,3fe,1f8;237:5,1,2,5:1c,c,6,0,7,7,7,7,7,7,7,7,7;8217:6,1,3,4:e,e,f,7,3;8220:11,1,3,8:cc,ee,ee,ff,ff;8221:11,1,3,8:ee,ee,ee,66,77;8216:6,1,3,4:c,e,e,f,f'
_FD_SERIFBOLD_36 = '32:13,0,0,0:;48:25,1,8,23:ff80,3ffe0,7e3f0,fc1f8,1fc1fc,1f81fc,3f80fe,3f80fe,3f80fe,3f80fe,3f80fe,7f80ff,7f80ff,7f80ff,7f80ff,3f80fe,3f80fe,3f80fe,3f80fe,3f80fe,1f81fc,1fc1fc,fc1f8,7e3f0,3ffe0,ff80;50:25,2,8,20:3ffc,1ffff,3fe3f,7f80f,7f00f,ff007,ff007,ff000,ff000,ff000,7f000,7f000,3f800,1fc00,fe00,3f00,1f80,7c0,e01f0,e00f8,e003e,fffff,fffff,fffff,fffff,fffff;52:25,1,8,23:3f800,3fc00,3fc00,3fe00,3ff00,3ff00,3ff80,3fbc0,3f9c0,3f9e0,3f8f0,3f870,3f878,3f83c,3f81c,3f81e,3f80e,7fffff,7fffff,3f800,3f800,3f800,3f800,3f800,3fff80,3fff80;54:25,2,8,21:7ff00,fffe0,fc7f0,f01f8,e00fc,e00fc,7e,7e,fe7e,3ffff,7f3ff,fe1ff,fe0ff,1fc0ff,1fc0ff,1fc0ff,1fc0ff,1fc0ff,1fc0fe,1fc0fe,1fc0fe,fe0fc,fe1fc,7f3f8,3ffe0,ff80;68:31,1,8,29:fffff,7fffff,ff87f0,1fc07f0,3f807f0,7f807f0,ff007f0,ff007f0,fe007f0,1fe007f0,1fe007f0,1fe007f0,1fe007f0,1fe007f0,1fe007f0,1fe007f0,1fe007f0,ff007f0,ff007f0,ff007f0,7f807f0,3f807f0,1fc07f0,ff87f0,7fffff,fffff;70:26,1,8,24:ffffff,ffffff,e007f0,e007f0,e007f0,e007f0,7f0,7f0,e07f0,e07f0,e07f0,ffff0,ffff0,e07f0,e07f0,e07f0,7f0,7f0,7f0,7f0,7f0,7f0,7f0,7f0,7fff,7fff;97:23,1,15,22:7ff8,1fffc,3fc7c,3f01c,7f00c,7f000,7f000,7fff0,7fffc,7f1fe,7f0fe,7f07f,7f07f,7f07f,7f07f,7f8fe,7fffe,3ffffc,3ff3f8;98:25,1,7,23:1ff,1ff,1fc,1fc,1fc,1fc,1fc,1fc,3fdfc,ffffc,1fe7fc,1f83fc,3f81fc,3f81fc,7f81fc,7f81fc,7f81fc,7f81fc,7f81fc,7f81fc,7f81fc,3f81fc,3f81fc,1f83fc,1fe7fc,fffff,3fdff;99:22,1,15,19:3ffc0,7fff0,7c7f8,781fc,700fe,700fe,700fe,ff,ff,ff,ff,ff,fe,700fe,700fe,781fc,3e7f8,1fff0,7fc0;100:25,1,7,24:1ff800,1ff800,1fc000,1fc000,1fc000,1fc000,1fc000,1fc000,1fdfe0,1ffff0,1ff3fc,1fe1fc,1fc0fe,1fc0fe,1fc0fe,1fc0ff,1fc0ff,1fc0ff,1fc0ff,1fc0ff,1fc0fe,1fc0fe,1fc0fe,1fe1fc,1ff3fc,fffff0,ffdfe0;101:23,1,15,21:7fc0,1fff0,3f9f8,3f0fc,7e0fe,7e0fe,fe0fe,fe0ff,fe0ff,fffff,1fffff,ff,fe,f00fe,f00fe,781fc,3c3f8,1fff0,7fc0;105:14,1,7,12:f8,1f8,1fc,1fc,1f8,f8,0,0,1ff,1ff,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,fff,fff;109:38,1,15,37:7f03f1ff,ffcffdff,1ffeffff8,1fcffc7f8,3f83f83f8,3f83f83f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,3f83f81f8,1ffeffefff,1ffeffefff;114:19,1,15,19:7f1ff,7f9ff,7fff8,78ff8,707f8,703f8,3f8,3f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1f8,1fff,1fff;121:21,-1,15,23:7f8fff,7f8fff,1c03fc,e03f8,e03f8,607f0,707f0,70fe0,38fe0,38fc0,19fc0,1df80,ff80,ff80,ff00,7f00,7e00,3e00,3c00,3c00,1c00,1c1c,e1c,f3c,7fc,3f8'


def _load_font(data):
    """Decode one font-data string into {codepoint: glyph}."""
    glyphs = {}
    for entry in data.split(";"):
        if not entry:
            continue
        code_s, nums_s, rows_s = entry.split(":")
        adv, left, top, w = (int(v) for v in nums_s.split(","))
        if rows_s:
            rows = tuple(int(r, 16) for r in rows_s.split(","))
        else:
            rows = ()
        glyphs[int(code_s)] = (adv, left, top, w, rows)
    return glyphs


class Font:
    """One bitmap font variant: glyphs plus advance widths."""

    def __init__(self, data):
        self.glyphs = _load_font(data)

    def width(self, s):
        total = 0
        for ch in s:
            g = self.glyphs.get(ord(ch))
            if g is None:
                g = self.glyphs.get(32)
            if g is not None:
                total += g[0]
        return total

    def draw(self, page, x, y, s, colour):
        pen = x
        for ch in s:
            g = self.glyphs.get(ord(ch))
            if g is None:
                g = self.glyphs.get(32)
            if g is None:
                continue
            adv, left, top, w, rows = g
            for ri, bits in enumerate(rows):
                yy = y + top + ri
                b = bits
                col = 0
                while b:
                    if b & 1:
                        page.set(pen + left + col, yy, colour)
                    b >>= 1
                    col += 1
            pen += adv


_FONT_TABLE = [
    ("SANS", 8, _FD_SANS_8),
    ("SANS", 9, _FD_SANS_9),
    ("SANS", 10, _FD_SANS_10),
    ("SANSBOLD", 10, _FD_SANSBOLD_10),
    ("SANSBOLD", 13, _FD_SANSBOLD_13),
    ("SANSBOLD", 16, _FD_SANSBOLD_16),
    ("SERIFBOLD", 36, _FD_SERIFBOLD_36),
]
_FONT_CACHE = {}


def _font(kind, size):
    key = (kind, size)
    if key not in _FONT_CACHE:
        for k, s, data in _FONT_TABLE:
            if (k, s) == key:
                _FONT_CACHE[key] = Font(data)
                break
    return _FONT_CACHE[key]


def SANS_REG(size):
    return _font("SANS", size)


def SANS_BOLD(size):
    return _font("SANSBOLD", size)


def SERIF_BOLD(size):
    return _font("SERIFBOLD", size)


def text_width(s, fnt):
    return fnt.width(s)


def draw_text(page, x, y, s, fnt, colour):
    fnt.draw(page, x, y, s, colour)


def wrap_text(text, fnt, max_w):
    """Split text into lines that fit max_w, word by word."""
    lines = []
    cur = ""
    for word in text.split():
        trial = (cur + " " + word).strip()
        if text_width(trial, fnt) <= max_w:
            cur = trial
        else:
            if cur:
                lines.append(cur)
            cur = word
    if cur:
        lines.append(cur)
    return lines


def ellipsize(text, fnt, max_w):
    """Shorten text with an ellipsis until it fits max_w."""
    if text_width(text, fnt) <= max_w:
        return text
    while text and text_width(text + "…", fnt) > max_w:
        text = text[:-1]
    return text + "…"


def shade(c, f):
    """A colour darkened by factor f, clamped to the 0-255 range."""
    return tuple(max(0, min(255, int(v * f))) for v in c)


def chip_display(chip):
    """Reorder a chip to DATE • FIGURE • SOURCE, so a truncation (if
    any) cuts the source, never the figure."""
    parts = chip.split(" • ")
    if len(parts) == 4:
        return "%s • %s • %s" % (parts[1], parts[3], parts[2])
    return chip


def chip_parts(chip):
    """Split a chip into (region label, date, source, key figure)."""
    parts = chip.split(" • ")
    if len(parts) == 4:
        return (parts[0], parts[1], parts[2], parts[3])
    return (chip, "", "", "")


def hline(pg, x0, x1, y, thick, colour):
    """A solid horizontal rule, thick pixels tall, from x0 to x1."""
    pg.box(x0, y, x1, y + thick - 1, fill=colour)

# ---- data: one row per story, (region, scene, headline, summary, chip) ----
# Headline is the short card text; summary is the fuller lead text.
# Chip = REGION • DATE • SOURCE • KEY FIGURE. Every fact is in SOURCES.md.
# Region code -> (printed label, accent colour).
REGIONS = {
    "EU": ("EUROPE", (29, 78, 216)),
    "AS": ("ASIA", (14, 124, 107)),
    "ME": ("MIDDLE EAST", (180, 35, 24)),
    "AM": ("AMERICAS", (150, 80, 0)),
    "AF": ("AFRICA", (46, 125, 50)),
    "OC": ("OCEANIA", (230, 126, 34)),
    "CM": ("CLIMATE & MARKETS", (70, 90, 130)),
}
STORIES = [
    ("EU", "missile", "Russian strikes kill 12 across Ukraine",
     "Kyiv mall and Kaniv dam hit in overnight barrage.",
     "EUROPE • 5 DEC • LE MONDE • 12 KILLED"),
    ("EU", "shield", "UK backs NATO downing Russian missiles",
     "Streeting backs Poland's plan; no alliance consensus yet.",
     "EUROPE • 5 DEC • KYIV INDEPENDENT • NATO"),
    ("EU", "robot", "MI6 chief warns of 'catastrophic' AI risks",
     "Metreweli warns at Doha Forum of cyber disruption ahead.",
     "EUROPE • 5 DEC • REUTERS • DOHA FORUM"),
    ("EU", "bank", "Belgium PM calls crisis talks to save coalition",
     "De Wever summons partners Monday; 10bn gap, Dec 31 deadline.",
     "EUROPE • 5 DEC • REUTERS • 10BN GAP"),
    ("EU", "flag", "AfD eyes first state premier in Saxony-Anhalt",
     "Siegmund needs 3 more votes on Dec 8; AfD holds 39 of 83.",
     "EUROPE • 5 DEC • REUTERS • 39 OF 83"),
    ("EU", "star", "WEF offers chair to Lagarde",
     "Board unanimously backs outgoing ECB chief to start in March.",
     "EUROPE • 5 DEC • ONETURN • MAR 2027"),
    ("AS", "flame", "Tunnel fire kills 26 in Fujian",
     "Semi-trailer blaze traps 58 vehicles in Jikeng Tunnel; 10 hurt, 5 held.",
     "ASIA • 5 DEC • XINHUA • 26 KILLED"),
    ("AS", "atom", "Tianwen-2 grabs first asteroid samples",
     "Touch-and-go at 11:59; smallest body ever sampled.",
     "ASIA • 5 DEC • CNSA • 11:59 AM"),
    ("AS", "burst", "8 hostages killed in Reko Diq mine attack",
     "1 Australian, 2 South Africans, 5 Pakistanis dead; 7 gunmen killed.",
     "ASIA • 5 DEC • BBC • 8 KILLED"),
    ("AS", "picket", "Papua unrest toll reaches 62 killed",
     "69 injured; thousands flee after a student rally turns violent.",
     "ASIA • 5 DEC • ONETURN • 62 KILLED"),
    ("AS", "coin", "TSMC adds $100bn to Arizona buildout",
     "Total now $265bn; Trump and Lutnick at the groundbreaking.",
     "ASIA • 5 DEC • CNBC • $265BN"),
    ("AS", "scales", "Seoul court cuts Yoon's sentence to 23 years",
     "Down from 30 years after the Dec 2024 martial law bid.",
     "ASIA • 5 DEC • AFP • 23 YEARS"),
    ("ME", "mine", "Five tankers hit east of Hormuz",
     "Indian tanker hit, 33 crew safe; India sends 20 warships.",
     "MIDDLE EAST • 5 DEC • ANSA • 5 TANKERS"),
    ("ME", "drop", "Gaza tent camps flood in storms",
     "Twelve camps flooded; 1.4m displaced, meningitis cases rising.",
     "MIDDLE EAST • 5 DEC • ONETURN • 1.4M"),
    ("ME", "dome", "Saudis hit back after Houthi attacks",
     "91 strikes in 24 hours; missile hit a pier on Farasan Island.",
     "MIDDLE EAST • 5 DEC • THE HINDU • 91 STRIKES"),
    ("ME", "speech", "Hezbollah chief vows more protests",
     "Qassem launches campaign after 4 days of clashes; 13 held.",
     "MIDDLE EAST • 5 DEC • REUTERS • 4TH DAY"),
    ("AM", "globe", "Lula breaks with Mercosur trade rules",
     "Brazil to go it alone on deals; accuses Argentina, Uruguay.",
     "AMERICAS • 5 DEC • AP • MERCOSUR"),
    ("AM", "bars", "US jobs: payrolls fall 6,000 in November",
     "Far below +90,000 expected; unemployment rate fell.",
     "AMERICAS • 5 DEC • BLS • -6,000"),
    ("AM", "shield", "White House retools $1.5tn defence push",
     "OMB's Vought: total still attainable, split in two; Dec 11 deadline.",
     "AMERICAS • 5 DEC • AVIATION WEEK • $1.5TN"),
    ("AM", "scales", "Bolton sentenced to 6 months in prison",
     "Ex-national security adviser kept classified material, incl. diaries.",
     "AMERICAS • 5 DEC • ONETURN • 6 MONTHS"),
    ("AM", "chip", "Nvidia delays 10-Q as Huang testifies",
     "Huang said 'I don't recall' 138 times in 12 hours of testimony.",
     "AMERICAS • 5 DEC • BBC • 138 TIMES"),
    ("AM", "speech", "Waltz named White House press secretary",
     "Starts Jan 1 after serving as UN ambassador.",
     "AMERICAS • 5 DEC • ONETURN • JAN 1"),
    ("AM", "flag", "Fort Hood shooter executed by firing squad",
     "First US military execution since 1961; appeal denied 10 min before.",
     "AMERICAS • 5 DEC • TRT WORLD • SINCE 1961"),
    ("AM", "scales", "Mangione asks judge for max 25 years",
     "'Not a hero', he says in Dec 5 filing; prosecutors seek life.",
     "AMERICAS • 5 DEC • REUTERS • 25 YEARS"),
    ("AM", "speech", "Musk: Gates 'wants USAID for himself'",
     "Musk backs unverified claim in X feud with Gates.",
     "AMERICAS • 5 DEC • X • MUSK POST"),
    ("AM", "star", "Fortnite launches 'Infinite' era",
     "Live event tops 19m players; first-person mode, new map.",
     "AMERICAS • 5 DEC • EPIC • 19M PLAYERS"),
    ("AM", "burst", "Machado convoy pelted in Venezuela",
     "Stones, bottles thrown on pilgrimage route; she is unhurt.",
     "AMERICAS • 5 DEC • G1 • UNHURT"),
    ("AM", "flame", "Wildfire smoke blankets Bogota",
     "Blaze on the city edge; residents told to wear masks.",
     "AMERICAS • 5 DEC • RIO TIMES • BOGOTA"),
    ("AF", "check", "Gambia votes as Barrow seeks third term",
     "Barrow faces 6 challengers incl. Ousainou Darboe.",
     "AFRICA • 5 DEC • ONETURN • 7 CANDIDATES"),
    ("AF", "star", "Ethiopia approves presidential system",
     "Abiy can become president on 9 Apr 2027, possibly until 2039.",
     "AFRICA • 5 DEC • ONETURN • 2027"),
    ("AF", "burst", "Gunmen kill at least 50 in Nigeria",
     "Plateau State villages attacked; thousands flee.",
     "AFRICA • 5 DEC • AL JAZEERA • 50 KILLED"),
    ("EU", "flame", "Blast at Sarov nuclear centre kills 5",
     "Powder charge at a munitions shop; radiation normal.",
     "EUROPE • 5 DEC • REUTERS • 5 KILLED"),
    ("EU", "door", "Russia summons UK, French envoys",
     "Moscow pushes a transcript Paris and London call fake.",
     "EUROPE • 5 DEC • ONETURN • TRANSCRIPT"),
    ("EU", "picket", "Man Utd fans block team bus",
     "Protest at Carrington delays kickoff 95 minutes; police escort team in.",
     "EUROPE • 5 DEC • REUTERS • 95 MINUTES"),
    ("EU", "star", "Conservatives win Spain's election",
     "PP + Vox hold 186 of 350 seats, ending Sanchez's tenure.",
     "EUROPE • 5 DEC • THE HINDU • 186 OF 350"),
    ("OC", "shark", "Surfer feared killed in shark attack",
     "Human remains found off NSW south coast; search under way.",
     "OCEANIA • 5 DEC • GUARDIAN • NSW"),
    ("OC", "globe", "Albanese to visit Mar-a-Lago first time",
     "PM to meet Trump as G20 dinner moves venue.",
     "OCEANIA • 5 DEC • GUARDIAN • MAR-A-LAGO"),
    ("CM", "thermo", "UN: strongest El Nino on record",
     "Strongest since records began in 1950; Somalia cholera up 60%.",
     "CLIMATE & MARKETS • 5 DEC • UN • STRONGEST"),
    ("CM", "coin", "Bitcoin slides below $41,000",
     "Half its value a month ago as the crypto sell-off deepens.",
     "CLIMATE & MARKETS • 5 DEC • CNBC • BELOW $41,000"),
    ("CM", "bars", "US stocks fall on AI worries",
     "S&P 500 -1.47% as OpenAI revenue fears and Nvidia hit tech.",
     "CLIMATE & MARKETS • 5 DEC • BBC • S&P -1.47%"),
    ("CM", "barrel", "Oil falls on demand worries",
     "Brent -1.41% to $91.63; Hormuz disruption cost billions.",
     "CLIMATE & MARKETS • 5 DEC • CNBC • $91.63"),
    ("CM", "atom", "AI labs flag encryption flaws",
     "OpenAI, Anthropic find weaknesses; NSA warning speeds upgrades.",
     "CLIMATE & MARKETS • 5 DEC • BBC • NSA WARNING"),
]
LEAD_STORIES = [STORIES[20], STORIES[6]]

# ---- mini pixel scenes: one per story card, 38x10 cells, 3 variants ----
# Each scene paints into a Cells grid; variant v (0, 1, 2) shifts a
# detail so neighbouring cards never look identical.

def _circle(g, cx, cy, r, c):
    """Filled circle on a cell grid."""
    for dy in range(-r, r + 1):
        hw = int((r * r - dy * dy) ** 0.5)
        g.fill(cx - hw, cy + dy, 2 * hw + 1, 1, c)


def _diamond(g, cx, cy, r, c):
    """Filled diamond (a sparkle star) on a cell grid."""
    for dy in range(-r, r + 1):
        w = r - abs(dy)
        g.fill(cx - w, cy + dy, 2 * w + 1, 1, c)


def scene_missile(g, v):
    sky = (168, 208, 232)
    g.fill(0, 0, 38, 10, sky)
    g.fill(0, 8, 38, 2, (96, 140, 90))
    mx = 17 + v
    g.fill(mx, 1, 3, 5, WHITE)
    g.set(mx + 1, 0, RED)
    g.fill(mx - 1, 5, 5, 1, RED)
    g.fill(mx, 6, 3, 1, ORANGE)
    g.set(mx + 1, 7, YELLOW)
    g.set(5, 2, WHITE)
    g.set(6, 2, WHITE)
    g.set(30, 1, WHITE)
    g.set(31, 3, WHITE)
    g.set(33, 2, WHITE)


def scene_shield(g, v):
    g.fill(0, 0, 38, 10, (232, 238, 245))
    sx = 14 + v
    g.fill(sx, 1, 9, 6, (29, 78, 216))
    g.fill(sx + 2, 7, 5, 1, (29, 78, 216))
    g.fill(sx + 3, 8, 3, 1, (29, 78, 216))
    g.set(sx + 4, 9, (29, 78, 216))
    g.fill(sx + 1, 2, 7, 4, (58, 110, 230))
    g.set(sx + 3, 3, GOLD)
    g.set(sx + 4, 4, GOLD)
    g.set(sx + 5, 5, GOLD)
    g.set(sx + 6, 6, GOLD)
    g.set(4, 2, GOLD)
    g.set(33, 7, GOLD)


def scene_robot(g, v):
    g.fill(0, 0, 38, 10, (226, 232, 240))
    hx = 13 + v
    g.fill(hx + 4, 0, 1, 2, GREY)
    g.set(hx + 4, 0, RED)
    g.fill(hx, 2, 11, 6, (150, 160, 172))
    g.fill(hx + 1, 3, 9, 4, (190, 198, 208))
    g.set(hx + 3, 4, INK)
    g.set(hx + 7, 4, INK)
    g.fill(hx + 3, 6, 5, 1, INK)
    g.fill(hx - 2, 8, 15, 1, GREY)
    g.set(4, 2, GOLD)
    g.set(33, 3, GOLD)


def scene_bank(g, v):
    g.fill(0, 0, 38, 10, (240, 236, 224))
    g.fill(10, 8, 18, 1, (90, 80, 60))
    g.fill(12, 1, 14, 1, (150, 80, 0))
    g.fill(11, 2, 16, 1, (150, 80, 0))
    for cx in (13, 18, 23):
        g.fill(cx, 3, 2, 5, (210, 200, 170))
    g.fill(11, 3, 16, 1, (120, 100, 70))
    g.set(4, 2, (150, 80, 0))
    g.set(33, 2, (150, 80, 0))
    if v == 1:
        g.fill(14, 4, 1, 4, (150, 80, 0))
    if v == 2:
        g.fill(22, 4, 1, 4, (150, 80, 0))


def scene_flag(g, v):
    g.fill(0, 0, 38, 10, (170, 210, 235))
    g.fill(0, 8, 38, 2, (96, 140, 90))
    g.fill(10, 1, 1, 8, (90, 80, 60))
    wave = v
    g.fill(11, 2, 12, 2, RED)
    g.fill(11 + wave, 4, 12 - wave, 2, WHITE)
    g.fill(11, 6, 10, 1, RED)
    g.set(30, 2, WHITE)
    g.set(32, 4, WHITE)


def scene_star(g, v):
    g.fill(0, 0, 38, 10, SKY_NIGHT)
    _diamond(g, 18 + v, 5, 4, GOLD)
    _diamond(g, 18 + v, 5, 2, YELLOW)
    _diamond(g, 6, 2, 1, WHITE)
    _diamond(g, 31, 3, 1, WHITE)
    _diamond(g, 32, 8, 1, WHITE)
    _diamond(g, 5, 7, 1, WHITE)


def scene_flame(g, v):
    g.fill(0, 0, 38, 10, (42, 28, 24))
    fx = 18 + v - 1
    g.fill(fx - 2, 6, 7, 3, RED)
    g.fill(fx - 1, 4, 5, 3, ORANGE)
    g.fill(fx, 2, 3, 3, YELLOW)
    g.set(fx + 1, 1, YELLOW)
    g.fill(fx - 4, 9, 11, 1, (90, 50, 30))
    g.set(5, 2, ORANGE)
    g.set(6, 3, ORANGE)
    g.set(32, 2, ORANGE)


def scene_atom(g, v):
    g.fill(0, 0, 38, 10, (18, 32, 56))
    cx, cy = 19, 5
    g.set(cx, cy, GOLD)
    g.set(cx - 1, cy, GOLD)
    g.set(cx, cy - 1, GOLD)
    g.set(cx, cy + 1, GOLD)
    for k in range(-6, 7):
        g.set(cx + k, cy - 2 + (k % 2), (120, 170, 230))
        g.set(cx + k, cy + 2 - (k % 2), (120, 170, 230))
    g.set(cx - 6, cy, (120, 170, 230))
    g.set(cx + 6, cy, (120, 170, 230))
    if v == 0:
        g.set(cx - 5, cy - 2, WHITE)
    elif v == 1:
        g.set(cx + 5, cy + 2, WHITE)
    else:
        g.set(cx, cy - 2, WHITE)
    g.set(4, 2, WHITE)
    g.set(33, 8, WHITE)


def scene_burst(g, v):
    g.fill(0, 0, 38, 10, (30, 30, 40))
    cx, cy = 19, 5
    _diamond(g, cx, cy, 2, YELLOW)
    for dx, dy in ((-6, -3), (6, -3), (-7, 0), (7, 0), (-5, 3), (5, 3),
                   (-3, -4), (3, -4), (0, -4), (-2, 4), (2, 4)):
        g.set(cx + dx, cy + dy, ORANGE)
    for dx, dy in ((-9, -2), (9, -2), (-8, 2), (8, 2), (0, 4), (0, -5)):
        g.set(cx + dx, cy + dy, RED)
    if v == 1:
        g.set(cx - 10, cy - 3, YELLOW)
    if v == 2:
        g.set(cx + 10, cy + 3, YELLOW)


def scene_picket(g, v):
    g.fill(0, 0, 38, 10, (235, 232, 224))
    g.fill(0, 8, 38, 2, (120, 110, 95))
    for hx in (8, 17, 26):
        _circle(g, hx, 6, 2, (90, 60, 40))
        g.fill(hx - 2, 8, 5, 2, (60, 90, 140))
    g.fill(12, 1, 1, 5, (90, 80, 60))
    g.fill(13, 1, 8, 3, WHITE)
    g.fill(13, 1, 8, 1, INK)
    g.fill(13, 3, 8, 1, INK)
    g.fill(13, 1, 1, 3, INK)
    g.fill(20, 1, 1, 3, INK)
    g.fill(24, 0, 1, 5, (90, 80, 60))
    g.fill(25, 0, 7, 3, GOLD)
    if v == 1:
        g.fill(5, 2, 1, 4, (90, 80, 60))
        g.fill(6, 2, 6, 2, RED)
    if v == 2:
        g.fill(30, 2, 1, 4, (90, 80, 60))
        g.fill(31, 2, 6, 2, (29, 78, 216))


def scene_coin(g, v):
    g.fill(0, 0, 38, 10, (238, 232, 210))
    cx = 18 + v
    _circle(g, cx, 5, 4, GOLD)
    _circle(g, cx, 5, 3, GOLD_DARK)
    _circle(g, cx, 5, 2, GOLD)
    g.set(cx, 3, INK)
    g.set(cx, 4, INK)
    g.set(cx, 5, INK)
    g.set(cx, 6, INK)
    g.set(cx, 7, INK)
    g.set(5, 2, GOLD_DARK)
    g.set(32, 8, GOLD_DARK)


def scene_scales(g, v):
    g.fill(0, 0, 38, 10, (240, 238, 230))
    g.fill(18, 1, 1, 7, (90, 80, 60))
    g.fill(15, 8, 7, 1, (90, 80, 60))
    tilt = v - 1
    g.fill(10, 3 + tilt, 17, 1, (120, 100, 70))
    g.fill(9, 4 + tilt, 4, 1, GOLD_DARK)
    g.fill(25, 4 - tilt, 4, 1, GOLD_DARK)
    g.set(19, 0, GOLD)
    g.set(4, 2, (120, 100, 70))
    g.set(33, 2, (120, 100, 70))

def scene_mine(g, v):
    g.fill(0, 0, 38, 10, (120, 170, 200))
    g.fill(0, 7, 38, 3, (40, 90, 130))
    cx, cy = 18 + v, 4
    _circle(g, cx, cy, 3, (40, 44, 52))
    for dx, dy in ((-3, -2), (3, -2), (-4, 0), (4, 0), (-3, 2), (3, 2),
                   (0, -3), (-2, -3), (2, -3)):
        g.set(cx + dx, cy + dy, (40, 44, 52))
    g.set(cx, cy, RED)
    g.set(5, 8, WHITE)
    g.set(8, 9, WHITE)
    g.set(30, 8, WHITE)
    g.set(33, 9, WHITE)


def scene_drop(g, v):
    g.fill(0, 0, 38, 10, (170, 205, 230))
    cx = 18 + v
    g.fill(cx - 1, 1, 3, 2, (40, 110, 190))
    g.fill(cx - 2, 3, 5, 3, (40, 110, 190))
    g.fill(cx - 2, 6, 5, 2, (40, 110, 190))
    g.set(cx, 8, (40, 110, 190))
    g.fill(4, 8, 30, 1, (90, 150, 210))
    g.fill(8, 9, 22, 1, (120, 175, 220))
    g.set(6, 2, WHITE)
    g.set(31, 3, WHITE)


def scene_dome(g, v):
    g.fill(0, 0, 38, 10, (232, 214, 170))
    g.fill(0, 8, 38, 2, (150, 120, 80))
    g.fill(13, 5, 12, 3, (240, 235, 220))
    _circle(g, 19, 5, 4, (180, 35, 24))
    g.fill(15, 5, 8, 3, (240, 235, 220))
    g.fill(19, 0, 1, 2, GOLD_DARK)
    g.set(19, 0, GOLD)
    g.fill(8, 3, 2, 5, (240, 235, 220))
    g.fill(28, 3, 2, 5, (240, 235, 220))
    g.set(9, 2, GOLD)
    g.set(29, 2, GOLD)
    if v == 1:
        g.set(16, 6, INK)
        g.set(21, 6, INK)
    if v == 2:
        g.fill(17, 6, 4, 1, INK)


def scene_speech(g, v):
    g.fill(0, 0, 38, 10, (238, 236, 228))
    bx = 9 + v
    g.fill(bx, 1, 20, 5, WHITE)
    g.fill(bx, 1, 20, 1, INK)
    g.fill(bx, 5, 20, 1, INK)
    g.fill(bx, 1, 1, 5, INK)
    g.fill(bx + 19, 1, 1, 5, INK)
    g.fill(bx + 4, 6, 3, 2, WHITE)
    g.fill(bx + 4, 6, 1, 2, INK)
    g.fill(bx + 2, 3, 14, 1, (29, 78, 216))
    g.fill(bx + 2, 4, 9, 1, (29, 78, 216))
    g.set(4, 8, INK)
    g.set(33, 8, INK)


def scene_globe(g, v):
    g.fill(0, 0, 38, 10, (200, 220, 235))
    cx, cy = 19, 5
    _circle(g, cx, cy, 4, (40, 110, 190))
    g.fill(cx - 4, cy - 1, 9, 3, (70, 160, 90))
    g.fill(cx - 1, cy - 4, 3, 9, (70, 160, 90))
    g.set(cx - 3, cy - 3, WHITE)
    g.set(cx + 3, cy + 2, WHITE)
    if v == 1:
        g.fill(cx - 2, cy + 3, 5, 1, (70, 160, 90))
    if v == 2:
        g.fill(cx - 2, cy - 3, 5, 1, (70, 160, 90))
    g.set(5, 2, WHITE)
    g.set(32, 8, WHITE)


def scene_bars(g, v):
    g.fill(0, 0, 38, 10, (238, 238, 232))
    g.fill(0, 8, 38, 1, INK)
    heights = [3, 5, 4, 6, 2, 5]
    base = 8
    for i, h in enumerate(heights):
        x = 6 + i * 5
        col = (180, 35, 24) if i == 3 else (29, 78, 216)
        if i == v:
            col = RED
        g.fill(x, base - h, 3, h, col)
    g.set(33, 2, (180, 35, 24))


def scene_chip(g, v):
    g.fill(0, 0, 38, 10, (20, 32, 46))
    cx, cy = 19, 5
    g.fill(cx - 5, cy - 3, 10, 7, (60, 70, 90))
    g.fill(cx - 4, cy - 2, 8, 5, GOLD)
    g.fill(cx - 2, cy - 1, 4, 3, (20, 32, 46))
    for px in range(cx - 4, cx + 5, 2):
        g.set(px, cy - 4, GOLD)
        g.set(px, cy + 4, GOLD)
    for py in range(cy - 2, cy + 3, 2):
        g.set(cx - 6, py, GOLD)
        g.set(cx + 6, py, GOLD)
    if v == 1:
        g.set(cx - 2, cy, GOLD)
    if v == 2:
        g.set(cx + 2, cy, GOLD)


def scene_check(g, v):
    g.fill(0, 0, 38, 10, (238, 236, 228))
    g.fill(13, 4, 12, 5, (150, 80, 0))
    g.fill(14, 3, 10, 1, (120, 60, 0))
    g.fill(15, 2, 6, 1, WHITE)
    g.set(15, 5, WHITE)
    g.set(16, 6, WHITE)
    g.set(17, 7, WHITE)
    g.set(18, 6, WHITE)
    g.set(19, 5, WHITE)
    g.set(20, 4, WHITE)
    g.set(21, 3, WHITE)
    g.set(5, 2, (46, 125, 50))
    g.set(32, 2, (46, 125, 50))


def scene_door(g, v):
    g.fill(0, 0, 38, 10, (228, 222, 208))
    g.fill(13, 1, 12, 8, (120, 100, 70))
    g.fill(15, 3, 8, 6, (60, 50, 40))
    g.set(21, 6, GOLD)
    g.fill(11, 9, 16, 1, (90, 80, 60))
    if v == 1:
        g.fill(15, 3, 3, 6, (90, 70, 50))
    if v == 2:
        g.fill(20, 3, 3, 6, (90, 70, 50))
    g.set(5, 2, RED)
    g.set(32, 2, RED)


def scene_thermo(g, v):
    g.fill(0, 0, 38, 10, (250, 225, 170))
    _diamond(g, 30, 2, 2, GOLD)
    g.fill(12, 1, 3, 7, WHITE)
    g.fill(12, 1, 3, 1, INK)
    g.fill(12, 8, 3, 1, INK)
    g.fill(12, 1, 1, 8, INK)
    g.fill(14, 1, 1, 8, INK)
    _circle(g, 13, 8, 2, RED)
    g.fill(13, 4 + v, 1, 4 - v, RED)
    g.fill(20, 4, 12, 1, (180, 35, 24))
    g.fill(20, 6, 9, 1, (180, 35, 24))


def scene_barrel(g, v):
    g.fill(0, 0, 38, 10, (235, 230, 215))
    bx = 14 + v
    g.fill(bx, 2, 10, 7, (40, 44, 52))
    g.fill(bx, 2, 10, 1, (70, 76, 88))
    g.fill(bx, 5, 10, 1, (70, 76, 88))
    g.fill(bx, 8, 10, 1, (70, 76, 88))
    g.set(bx + 4, 1, (40, 44, 52))
    g.set(bx + 5, 1, (40, 44, 52))
    g.fill(bx + 2, 3, 2, 1, GOLD)
    g.set(5, 8, (40, 44, 52))
    g.set(32, 8, (40, 44, 52))


def scene_shark(g, v):
    g.fill(0, 0, 38, 10, (110, 165, 200))
    g.fill(0, 0, 38, 4, (150, 195, 225))
    g.fill(0, 7, 38, 3, (40, 90, 130))
    fx = 16 + v * 2
    g.fill(fx, 4, 2, 3, (60, 70, 82))
    g.set(fx + 1, 3, (60, 70, 82))
    g.set(fx + 2, 4, (60, 70, 82))
    g.fill(fx - 5, 6, 12, 1, (60, 70, 82))
    g.set(fx - 6, 6, (60, 70, 82))
    g.set(fx + 7, 6, (60, 70, 82))
    g.set(5, 8, WHITE)
    g.set(8, 9, WHITE)
    g.set(30, 8, WHITE)
    g.set(33, 9, WHITE)
    g.set(28, 2, WHITE)


SCENES = {
    "missile": scene_missile,
    "shield": scene_shield,
    "robot": scene_robot,
    "bank": scene_bank,
    "flag": scene_flag,
    "star": scene_star,
    "flame": scene_flame,
    "atom": scene_atom,
    "burst": scene_burst,
    "picket": scene_picket,
    "coin": scene_coin,
    "scales": scene_scales,
    "mine": scene_mine,
    "drop": scene_drop,
    "dome": scene_dome,
    "speech": scene_speech,
    "globe": scene_globe,
    "bars": scene_bars,
    "chip": scene_chip,
    "check": scene_check,
    "door": scene_door,
    "thermo": scene_thermo,
    "barrel": scene_barrel,
    "shark": scene_shark,
}

# ---- hero scenes: 123x29 cells, blitted 4 px per cell into lead cards ----

def hero_senate(g):
    """Night skyline with a domed senate building, for the Nvidia lead."""
    g.fill(0, 0, 123, 29, SKY_NIGHT)
    for sx, sy in ((5, 3), (12, 6), (20, 2), (28, 5), (35, 3), (44, 7),
                   (60, 2), (70, 4), (80, 3), (90, 6), (100, 2),
                   (115, 5), (8, 10), (118, 12), (52, 9), (96, 10)):
        g.set(sx, sy, WHITE)
    _circle(g, 108, 5, 3, (240, 238, 220))
    _circle(g, 110, 4, 3, SKY_NIGHT)
    # Gold chip motif, top left.
    g.fill(8, 4, 12, 9, GOLD)
    g.fill(10, 6, 8, 5, NAVY_DARK)
    for px in range(9, 19, 2):
        g.set(px, 3, GOLD)
        g.set(px, 13, GOLD)
    for py in range(5, 12, 2):
        g.set(7, py, GOLD)
        g.set(20, py, GOLD)
    # Skyline.
    for bx, bw, bh in ((0, 14, 11), (16, 10, 9), (28, 16, 13), (88, 12, 10),
                       (102, 14, 12), (116, 7, 9)):
        g.fill(bx, 29 - bh, bw, bh, (28, 48, 78))
        for wy in range(29 - bh + 2, 28, 3):
            for wx in range(bx + 2, bx + bw - 1, 4):
                g.set(wx, wy, GOLD)
    # Domed senate building, centre.
    _circle(g, 61, 20, 7, (220, 225, 232))
    g.fill(48, 20, 28, 9, (200, 205, 215))
    for cx in (52, 58, 64, 70):
        g.fill(cx, 21, 2, 7, (150, 155, 165))
    g.fill(61, 12, 1, 3, (200, 205, 215))
    g.fill(62, 12, 6, 2, RED)
    g.fill(0, 28, 123, 1, (10, 20, 36))


def hero_tunnel(g):
    """Dark tunnel, fire glow, semi-trailer and smoke, for the tunnel lead."""
    g.fill(0, 0, 123, 29, (34, 36, 42))
    g.fill(14, 2, 95, 26, (58, 60, 66))
    g.fill(18, 4, 87, 22, (12, 12, 16))
    for lx in (30, 50, 70, 90):
        g.set(lx, 5, (200, 200, 180))
    g.fill(24, 6, 6, 2, (40, 160, 80))
    # Fire glow, left of the trailer.
    _circle(g, 44, 16, 6, RED)
    _circle(g, 44, 16, 4, ORANGE)
    _circle(g, 44, 16, 2, YELLOW)
    _circle(g, 58, 18, 3, ORANGE)
    _circle(g, 58, 18, 1, YELLOW)
    _circle(g, 62, 16, 2, ORANGE)
    # Smoke rising.
    _circle(g, 44, 8, 3, (110, 110, 115))
    _circle(g, 48, 6, 2, (130, 130, 135))
    _circle(g, 40, 6, 2, (95, 95, 100))
    _circle(g, 58, 9, 2, (110, 110, 115))
    # Road.
    g.fill(18, 22, 87, 4, (22, 22, 24))
    for dx in (30, 48, 66, 84):
        g.fill(dx, 24, 6, 1, YELLOW)
    # Semi-trailer and cab.
    g.fill(62, 13, 30, 8, (96, 104, 116))
    g.fill(62, 13, 30, 1, (130, 138, 150))
    g.fill(92, 16, 9, 5, (70, 78, 90))
    g.fill(96, 17, 4, 2, (150, 195, 225))
    for wx in (68, 86, 96):
        _circle(g, wx, 21, 2, (10, 10, 12))
        _circle(g, wx, 21, 1, (120, 120, 125))
    g.set(100, 19, YELLOW)
    g.set(100, 20, YELLOW)
    g.fill(101, 20, 4, 1, (240, 230, 160))

# ---- layout ----
# Header band y0-88; lead cards y96-294; section header y302-340;
# story grid y348-932 (6 columns x 7 rows, column-major);
# date-check strip y940-978; footer y984-1024.

LEAD_SUMMARIES = {
    20: "Jensen Huang answered 'I don't recall' 138 times in 12 hours "
        "of closed testimony on China chip issues; Nvidia delayed its "
        "quarterly filing and is probing a former sales chief.",
    6: "A semi-trailer fire trapped 58 vehicles in the Jikeng Tunnel "
       "in Fuding, Fujian; 26 dead, 10 injured, five detained.",
}


def _centred(page, x, w, y, s, fnt, colour):
    """Draw s centred in the band [x, x+w) at height y."""
    tw = text_width(s, fnt)
    page.text(x + (w - tw) // 2, y, s, fnt, colour)


def draw_header(page):
    page.fill(0, 0, W, 88, NAVY)
    page.text(24, 14, "THE WORLD IN ONE DAY", SANS_BOLD(16), WHITE)
    page.text(24, 38, "SATURDAY 5 DECEMBER 2026", SANS_BOLD(16), GOLD)
    page.text(24, 64,
              "Forty-two verified stories, reported 5 December 2026 "
              "- every story dated and sourced",
              SANS_REG(10), (200, 208, 220))
    page.box(872, 10, 1000, 78, fill=NAVY_DARK, outline=GOLD, width=2)
    _centred(page, 872, 128, 12, "42", SERIF_BOLD(36), GOLD)
    _centred(page, 872, 128, 52, "STORIES", SANS_BOLD(10), WHITE)
    _centred(page, 872, 128, 66, "7 REGIONS \u2022 5 CONTINENTS",
             SANS_REG(8), (200, 208, 220))


def draw_lead(page, story, idx, x, y, hero_fn):
    region, scene, headline, _summary, chip = story
    label, accent = REGIONS[region]
    page.box(x, y, x + 491, y + 197, fill=CARD, outline=BORDER, width=1)
    hero = Cells(123, 29, SKY_NIGHT)
    hero_fn(hero)
    hero.blit(page, x, y, 4)
    lab_w = text_width(label, SANS_BOLD(10)) + 12
    page.fill(x + 6, y + 6, lab_w, 16, accent)
    page.text(x + 12, y + 9, label, SANS_BOLD(10), WHITE)
    hy = y + 122
    for line in wrap_text(headline, SANS_BOLD(13), 476)[:2]:
        page.text(x + 8, hy, line, SANS_BOLD(13), INK)
        hy += 16
    sy = y + 156
    for line in wrap_text(LEAD_SUMMARIES[idx], SANS_REG(10), 476)[:2]:
        page.text(x + 8, sy, line, SANS_REG(10), MUTED)
        sy += 12
    page.text(x + 8, y + 182, ellipsize(chip_display(chip), SANS_REG(9), 476),
              SANS_REG(9), MUTED)


def draw_section(page):
    page.text(23, 302, "THE DAY IN 42 STORIES", SANS_BOLD(13), INK)
    hline(page, 23, 1001, 322, 2, GOLD)
    page.text(23, 328,
              "26 KILLED IN TUNNEL FIRE \u2022 5 TANKERS HIT \u2022 "
              "BITCOIN BELOW $41,000 \u2022 S&P -1.47%",
              SANS_BOLD(10), MUTED)


def draw_grid(page):
    for idx, story in enumerate(STORIES):
        region, scene, headline, _summary, chip = story
        label, accent = REGIONS[region]
        col, row = idx // 7, idx % 7
        x = 23 + col * 164
        y = 348 + row * 84
        page.box(x, y, x + 157, y + 79, fill=CARD, outline=BORDER, width=1)
        page.fill(x, y, 158, 3, accent)
        mini = Cells(38, 10, PAPER)
        SCENES[scene](mini, idx % 3)
        mini.blit(page, x + 3, y + 6, 4)
        hy = y + 49
        for line in wrap_text(headline, SANS_BOLD(10), 146)[:2]:
            page.text(x + 6, hy, line, SANS_BOLD(10), INK)
            hy += 12
        page.text(x + 6, y + 71,
                  ellipsize(chip_display(chip), SANS_REG(8), 146),
                  SANS_REG(8), MUTED)


def draw_datecheck(page):
    page.box(23, 940, 1001, 978, fill=LIGHT, outline=BORDER, width=1)
    page.text(23, 947,
              "DATE CHECK \u2014 Tunnel fire began 23:50 on 4 Dec, "
              "reported 5 Dec. F-16 'friendly fire' is an Iranian "
              "claim, unconfirmed.",
              SANS_REG(9), INK)
    page.text(23, 960,
              "El Nino record is a new UN announcement on 5 Dec. "
              "All 42 stories first reported 5 Dec 2026 (UTC).",
              SANS_REG(9), INK)


def draw_footer(page):
    page.fill(0, 984, W, 40, NAVY)
    page.text(23, 999,
              "ALL EVENTS FIRST REPORTED 5 DECEMBER 2026 (UTC) "
              "\u2014 DATE-CHECKED",
              SANS_BOLD(10), WHITE)
    right = "42 STORIES \u2022 7 REGIONS \u2022 5 CONTINENTS"
    page.text(1001 - text_width(right, SANS_REG(9)), 1000, right,
              SANS_REG(9), (200, 208, 220))


def check_layout():
    """Fail loudly on data errors; warn only on text fit."""
    warnings = []
    if len(STORIES) != 42:
        raise AssertionError("expected 42 stories, got %d" % len(STORIES))
    if LEAD_STORIES != [STORIES[20], STORIES[6]]:
        raise AssertionError("leads must be STORIES[20] and STORIES[6]")
    for i, (region, scene, headline, _summary, chip) in enumerate(STORIES):
        if region not in REGIONS:
            raise AssertionError("story %d: bad region %r" % (i, region))
        if scene not in SCENES:
            raise AssertionError("story %d: bad scene %r" % (i, scene))
        if not headline or not chip:
            raise AssertionError("story %d: empty headline or chip" % i)
        if len(chip.split(" \u2022 ")) != 4:
            raise AssertionError("story %d: chip needs 4 parts" % i)
        lines = wrap_text(headline, SANS_BOLD(10), 146)
        if len(lines) > 2:
            warnings.append("story %d headline wraps to %d lines"
                            % (i, len(lines)))
        if text_width(chip_display(chip), SANS_REG(8)) > 146:
            warnings.append("story %d chip overflows" % i)
    for i in range(42):
        col, row = i // 7, i % 7
        for j in (i + 1 if row < 6 else -1, i + 7 if col < 5 else -1):
            if j < 0:
                continue
            a = (STORIES[i][1], i % 3)
            b = (STORIES[j][1], j % 3)
            if a == b:
                raise AssertionError("stories %d and %d look identical" % (i, j))
    for idx in (20, 6):
        story = STORIES[idx]
        if len(wrap_text(story[2], SANS_BOLD(13), 476)) > 2:
            warnings.append("lead %d headline wraps to >2 lines" % idx)
        if len(wrap_text(LEAD_SUMMARIES[idx], SANS_REG(10), 476)) > 2:
            warnings.append("lead %d summary wraps to >2 lines" % idx)
    for w in warnings:
        print("layout warning: " + w)
    return warnings


def _png_chunk(typ, data):
    crc = zlib.crc32(typ + data) & 0xFFFFFFFF
    return (struct.pack(">I", len(data)) + typ + data
            + struct.pack(">I", crc))


def save_png(page):
    """Encode the page as PNG bytes and write entry.png."""
    raw = bytearray()
    for yy in range(H):
        raw.append(0)
        raw += page.buf[yy * W * 3:(yy + 1) * W * 3]
    png = b"\x89PNG\r\n\x1a\n"
    png += _png_chunk(b"IHDR",
                      struct.pack(">IIBBBBB", W, H, 8, 2, 0, 0, 0))
    png += _png_chunk(b"IDAT", zlib.compress(bytes(raw), 9))
    png += _png_chunk(b"IEND", b"")
    digest = hashlib.sha256(png).hexdigest()
    outdir = "/output"
    path = None
    try:
        if os.path.isdir(outdir) and os.access(outdir, os.W_OK):
            path = os.path.join(outdir, "entry.png")
            with open(path, "wb") as f:
                f.write(png)
    except OSError:
        path = None
    if path is None:
        here = os.path.dirname(os.path.abspath(__file__))
        path = os.path.join(here, "entry.png")
        with open(path, "wb") as f:
            f.write(png)
    print("wrote %s (%d bytes, sha256 %s)" % (path, len(png), digest))
    return path, len(png), digest


def run():
    check_layout()
    page = Canvas(W, H, PAPER)
    draw_header(page)
    draw_lead(page, STORIES[20], 20, 16, 96, hero_senate)
    draw_lead(page, STORIES[6], 6, 520, 96, hero_tunnel)
    draw_section(page)
    draw_grid(page)
    draw_datecheck(page)
    draw_footer(page)
    return save_png(page)


if __name__ == "__main__":
    run()
