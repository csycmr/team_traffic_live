"""Flag similar story ideas without suppressing follow-up reporting."""
from newsroom.semantic import semantic_scores

DUPLICATE_THRESHOLD = 0.85


def idea_text(idea):
    return " ".join(str(idea.get(key) or "") for key in ("title", "angle")).strip()


def annotate_duplicates(ideas, saved):
    previous = [item for item in saved if idea_text(item)]
    for idea in ideas:
        candidates = [item for item in previous if idea_text(item)]
        scores = semantic_scores(idea_text(idea), [idea_text(item) for item in candidates])
        if scores is None:
            idea["duplicate_check"] = {"status": "NOT_EVALUATED", "matches": []}
        else:
            matches = [
                {"id": item.get("id"), "title": item.get("title"),
                 "similarity": round(float(score), 4)}
                for item, score in zip(candidates, scores)
                if score >= DUPLICATE_THRESHOLD
            ]
            matches.sort(key=lambda item: item["similarity"], reverse=True)
            idea["duplicate_check"] = {
                "status": "REVIEW" if matches else "NO_MATCH",
                "matches": matches[:3],
            }
        previous.append(idea)
    return ideas
