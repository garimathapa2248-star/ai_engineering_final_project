# retriever.py

import re
import numpy as np
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity


class GlitchRetriever:
    def __init__(self, kb_path: str = "data/glitch_knowledge_base.txt"):
        self.bugs = self._load_knowledge_base(kb_path)
        self.vectorizer, self.matrix = self._build_index()

    def retrieve(self, query: str, top_k: int = 3, min_score: float = 0.05) -> list[dict]:
        if not self.bugs or self.matrix is None:
            return []

        query_vec = self.vectorizer.transform([query])
        scores = cosine_similarity(query_vec, self.matrix)[0]

        top_indices = np.argsort(scores)[::-1][:top_k]
        results = []

        for idx in top_indices:
            if scores[idx] >= min_score:
                entry = self.bugs[idx].copy()
                entry["score"] = round(float(scores[idx]), 3)
                results.append(entry)

        return results

    def _load_knowledge_base(self, path: str) -> list[dict]:
        try:
            with open(path, "r", encoding="utf-8") as f:
                content = f.read()
        except FileNotFoundError:
            print(f"[retriever] WARNING: Knowledge base not found at '{path}'.")
            return []

        bugs = []
        raw_entries = re.split(r"\[BUG_\d+\]", content)

        for raw in raw_entries:
            raw = raw.strip()

            if not raw or raw.startswith("#"):
                continue

            bug = {}

            for line in raw.splitlines():
                line = line.strip()

                if not line or line.startswith("#"):
                    continue

                if ":" in line:
                    key, _, value = line.partition(":")
                    bug[key.strip().lower()] = value.strip()

            if "title" in bug:
                bugs.append(bug)

        return bugs

    def _build_index(self) -> tuple:
        if not self.bugs:
            return TfidfVectorizer(), None

        docs = []

        for bug in self.bugs:
            searchable = " ".join([
                bug.get("title", ""),
                bug.get("title", ""),
                bug.get("symptoms", ""),
                bug.get("cause", ""),
                bug.get("solution", ""),
                bug.get("tags", ""),
            ])
            docs.append(searchable)

        vectorizer = TfidfVectorizer(stop_words="english", ngram_range=(1, 2))
        matrix = vectorizer.fit_transform(docs)

        return vectorizer, matrix