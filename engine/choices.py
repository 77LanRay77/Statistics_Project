"""Shuffling the options of a single-choice item, shared by the diagnosis and the learning loop."""


def shuffle_choices(item, rng):
    """A copy of a single-choice item with its options in random order (answer and distractors
    relabelled), so the right answer is not always in the same place. `original` maps each
    shown letter back to the letter in the data file, for the usage log."""
    if not item.get("choices"):
        return item
    keys = list(item["choices"])
    order = keys[:]
    rng.shuffle(order)
    relabel = dict(zip(order, keys))  # old key -> new key
    out = dict(item)
    out["choices"] = dict(sorted((relabel[k], item["choices"][k]) for k in order))
    out["answer"] = relabel[item["answer"]]
    out["distractors"] = {relabel[k]: v for k, v in (item.get("distractors") or {}).items()}
    out["original"] = {new: old for old, new in relabel.items()}
    return out


# Offered under every single-choice question, so a student who doesn't know need not guess:
# a lucky guess in the diagnosis marks the node and all its prerequisites as known.
# The engines treat it like any other wrong answer (no distractor, so no points_to).
DONT_KNOW = "?"
DONT_KNOW_LABEL = "不知道"
