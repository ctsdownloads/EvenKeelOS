#!/usr/bin/python3 -I
"""Build check: each file named is well-formed XML (our own polkit policies, before polkit reads them)."""
import sys
import xml.dom.minidom
from xml.parsers.expat import ExpatError


def main(paths):
    for path in paths:
        try:
            xml.dom.minidom.parse(path)
        except ExpatError as e:
            return f"ERROR: {path} is not valid XML: {e}"
    print(f"XML: all {len(paths)} files are well formed")
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
