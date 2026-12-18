import re
from collections import Counter

STOP_WORDS = set(
    [
        "i",
        "me",
        "my",
        "myself",
        "we",
        "our",
        "ours",
        "ourselves",
        "you",
        "your",
        "yours",
        "yourself",
        "yourselves",
        "he",
        "him",
        "his",
        "himself",
        "she",
        "her",
        "hers",
        "herself",
        "it",
        "its",
        "itself",
        "they",
        "them",
        "their",
        "theirs",
        "themselves",
        "what",
        "which",
        "who",
        "whom",
        "this",
        "that",
        "these",
        "those",
        "am",
        "is",
        "are",
        "was",
        "were",
        "be",
        "been",
        "being",
        "have",
        "has",
        "had",
        "having",
        "do",
        "does",
        "did",
        "doing",
        "a",
        "an",
        "the",
        "and",
        "but",
        "if",
        "or",
        "because",
        "as",
        "until",
        "while",
        "of",
        "at",
        "by",
        "for",
        "with",
        "about",
        "against",
        "between",
        "into",
        "through",
        "during",
        "before",
        "after",
        "above",
        "below",
        "to",
        "from",
        "up",
        "down",
        "in",
        "out",
        "on",
        "off",
        "over",
        "under",
        "again",
        "further",
        "then",
        "once",
        "here",
        "there",
        "when",
        "where",
        "why",
        "how",
        "all",
        "any",
        "both",
        "each",
        "few",
        "more",
        "most",
        "other",
        "some",
        "such",
        "no",
        "nor",
        "not",
        "only",
        "own",
        "same",
        "so",
        "than",
        "too",
        "very",
        "s",
        "t",
        "can",
        "will",
        "just",
        "don",
        "should",
        "now",
        "image",
        "photo",
        "picture",
        "shows",
        "depicts",
        "style",
        "lighting",
        "composition",
    ]
)


TAG_NORMALIZATION_MAP = {
    "automobile": "car",
    "vehicle": "car",
    "motorbike": "motorcycle",
    "person": "person",
    "man": "person",
    "woman": "person",
    "child": "person",
}


def extract_gemini_keywords(text_content: str, num_keywords=5) -> list:
    try:
        cleaned_text = re.sub(r"[^\w\s]", "", text_content.lower())
        words = [word for word in cleaned_text.split() if word not in STOP_WORDS and len(word) > 2]
        common_tags = [word for word, count in Counter(words).most_common(num_keywords)]
        return common_tags
    except Exception as e:
        print(f"[ERROR] Could not extract Gemini keywords: {e}")
        return []


def normalize_and_merge_tags(tags_list: list[dict]) -> list[dict]:
    merged_tags = {}
    for tag in tags_list:
        try:
            name = tag["name"].lower().strip()
            name = TAG_NORMALIZATION_MAP.get(name, name)
            tag["name"] = name
            if name not in merged_tags:
                merged_tags[name] = tag
            else:
                existing_tag = merged_tags[name]
                new_conf = tag.get("confidence") or 0
                existing_conf = existing_tag.get("confidence") or 0
                if new_conf > existing_conf:
                    merged_tags[name] = tag
                elif (
                    new_conf == existing_conf
                    and tag["source"] == "YOLO"
                    and existing_tag["source"] != "YOLO"
                ):
                    merged_tags[name] = tag
        except Exception as e:
            print(f"[ERROR] Could not normalize tag: {tag} - {e}")
    return list(merged_tags.values())
