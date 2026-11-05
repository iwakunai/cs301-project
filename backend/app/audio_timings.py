"""Only native timestamps whose text occurs exactly in the canonical transcript."""
import math


def native_segments(results, text, duration):
    candidates = results.get("audio_segments")
    if not isinstance(candidates, list) or not candidates:
        candidates = []
        items = results.get("items", [])
        if not isinstance(items, list) or len(items) > 20000:
            return []
        for item in items:
            if not isinstance(item, dict):
                return []
            alternatives = item.get("alternatives")
            if not isinstance(alternatives, list) or not alternatives or not isinstance(alternatives[0], dict):
                return []
            content = alternatives[0].get("content")
            if not isinstance(content, str) or not content.strip():
                return []
            if item.get("type") == "punctuation" and candidates and isinstance(content, str):
                candidates[-1]["transcript"] += content
            elif item.get("type") == "pronunciation":
                candidates.append({"start_time": item.get("start_time"), "end_time": item.get("end_time"), "transcript": content})
    if not isinstance(candidates, list) or len(candidates) > 2000:
        return []
    segments, cursor, last = [], 0, 0.0
    for item in candidates:
        try:
            start, end = float(item["start_time"]), float(item["end_time"])
            content = item["transcript"]
            if (not isinstance(content, str) or not content.strip() or not all(math.isfinite(v) for v in (start, end))
                    or not 0 <= last <= start < end <= duration + 0.5):
                return []
            at = text.find(content, cursor)
            if at < 0 or text[cursor:at].strip():
                return []
            segments.append({"startSeconds": start, "endSeconds": end, "text": content})
            cursor, last = at + len(content), end
        except (KeyError, TypeError, ValueError, OverflowError):
            return []
    return segments if not text[cursor:].strip() else []
