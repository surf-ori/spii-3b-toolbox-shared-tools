"""python -m spii_check ADDRESS: the report as JSON on standard output."""

import json
import sys

from spii_check import check

address = sys.argv[1] if len(sys.argv) > 1 else "https://surf-ori.github.io/eosc-services-catalog/"
json.dump(check(address), sys.stdout, indent=2, ensure_ascii=False)
print()
