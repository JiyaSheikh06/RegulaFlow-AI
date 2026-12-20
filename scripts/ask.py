"""Ask a question from the terminal.

  python -m scripts.ask "your question"
  python -m scripts.ask "your question" --jurisdiction Punjab --jurisdiction Federal
  python -m scripts.ask "your question" --retrieval-only     # shows passages + distances, no Groq
"""
import argparse
import sys

from rag.answer import ask
from rag.config import MAX_DISTANCE
from rag.retrieve import retrieve


def main() -> None:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    parser = argparse.ArgumentParser()
    parser.add_argument("question")
    parser.add_argument("--jurisdiction", action="append", help="Repeat to allow several")
    parser.add_argument("--retrieval-only", action="store_true")
    args = parser.parse_args()

    if args.retrieval_only:
        result = retrieve(args.question, jurisdictions=args.jurisdiction, max_distance=2.0)
        print(f"status={result.status} | current cut-off (MAX_DISTANCE)={MAX_DISTANCE}\n")
        for i, c in enumerate(result.chunks, start=1):
            m = c.metadata
            flag = "WITHIN cut-off" if c.distance <= MAX_DISTANCE else "beyond cut-off"
            print(f"[{i}] distance={c.distance:.3f} ({flag}) | {m['title']} | page {m['page']} | {m['jurisdiction']}")
            print("    " + c.text[:220].replace("\n", " ") + "\n")
        return

    answer = ask(args.question, jurisdictions=args.jurisdiction)
    print(f"[status: {answer.status}]\n")
    print(answer.text)
    if answer.sources:
        print("\nSources:")
        for s in answer.sources:
            mark = "cited" if s.cited else "retrieved"
            print(f"  [{s.label}] ({mark}) {s.title} | {s.department} | {s.jurisdiction} | page {s.page}")
            print(f"       URL: {s.source_url}")
            print(f"       published: {s.publication_date} | effective: {s.effective_date} | "
                  f"verified on: {s.verification_date} | version: {s.version}")
            print(f"       passage: {s.snippet.replace(chr(10), ' ')}")
    print(f"\n{answer.disclaimer}")


if __name__ == "__main__":
    main()