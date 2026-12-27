"""Index reviewed Markdown sections and search them independently of operational history."""
import argparse

from .ingestion import index


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--keywords-only", action="store_true", help="Skip calls to the embedding API")
    print(index(keywords_only=parser.parse_args().keywords_only))
