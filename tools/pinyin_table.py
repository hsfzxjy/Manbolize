"""Encode the pinned UTF-8 table as bytes to fit MSVC's individual string literal limit."""

import re
import sys
from pathlib import Path

source, dest = map(Path, sys.argv[1:])
text = source.read_text(encoding="utf-8")
blocks = re.findall(r'R"PINYIN\((.*?)\)PINYIN"', text, re.S)
data = "".join(blocks).encode()
assert len(blocks) > 0 and b"yi1" in data
rows = [",".join(map(str, data[i : i + 32])) for i in range(0, len(data), 32)]
dest.write_text(
    '#include "genie/pinyin_table.hpp"\nnamespace genie::pinyin::detail {\n'
    "static const unsigned char bytes[] = {\n" + ",\n".join(rows) + ",0};\n"
    "const char* const kPinyinTable = reinterpret_cast<const char*>(bytes);\n}\n",
    encoding="utf-8",
)
