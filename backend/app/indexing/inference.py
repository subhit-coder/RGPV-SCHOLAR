"""Isolated local inference process. No secrets, network requests or database access."""

import json
import sys
from pathlib import Path

if __name__ == "__main__" and sys.flags.isolated:
    sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from app.indexing.chunks import LimitError, plan
from app.indexing.encoder import BATCH, Encoder, LocalE5


def encode(sections: list[dict], model: Encoder) -> list[dict]:
    spans = plan(sections, model.count)
    output = []
    for i in range(0, len(spans), BATCH):
        group = spans[i : i + BATCH]
        vectors = model.embed_passages([s.body for s in group])
        for span, vector in zip(group, vectors, strict=True):
            output.append(
                dict(
                    section_number=span.section_number,
                    start_char=span.start_char,
                    end_char=span.end_char,
                    tokens=span.tokens,
                    vector=vector,
                )
            )
    return output


if __name__ == "__main__":
    try:
        data = json.loads(sys.stdin.buffer.read(3 * 1024 * 1024))
        output = encode(data, LocalE5(Path(sys.argv[1])))
        sys.stdout.buffer.write(json.dumps(output, allow_nan=False, separators=(",", ":")).encode())
    except LimitError:
        raise SystemExit(2) from None
    except Exception:
        raise SystemExit(1) from None
